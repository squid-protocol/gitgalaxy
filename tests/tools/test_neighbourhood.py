# ruff: noqa: S101, S603
"""`gitgalaxy neighbourhood` (#8955): callers and callees two confident calls out, and the traversal it shares with
`function_blast_radius.py`. The fixture database is resolved and written by the engine's own resolver and recorder."""

import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.cli import main as cli_main
from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, RESOLUTION_OF_STEP, resolve_calls
from gitgalaxy.core.function_graph import attach_function_metrics, function_metrics
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.tools.sensors import neighbourhood

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests" / "tools"))

from function_blast_radius import blast_radius  # noqa: E402


def _fn(name, line, calls=(), **extra):
    return {
        "name": name,
        "start_line": line,
        "calls_out_to": list(calls),
        "calls_out_qualifiers": {c: [""] for c in calls},
        **extra,
    }


@pytest.fixture
def db(tmp_path):
    """top -> outer -> mid -> target -> leaf -> deep -> deeper, target <-> loop, module-level code -> target. `twin` has
    two definitions equally near its callers (a tie), and mid and leaf call it."""
    unsettled = _fn("leaf", 1, ["deep", "twin"])
    files = [
        {
            "path": "app/a.php",
            "lang_id": "php",
            "functions": [
                _fn("<module>", 0, ["target"], is_synthetic_slice=True),
                _fn("top", 1, ["outer"]),
                _fn("outer", 5, ["mid"]),
                _fn("mid", 9, ["target"]),
                _fn("target", 13, ["leaf", "loop"]),
                _fn("loop", 17, ["target"]),
            ],
        },
        {
            "path": "app/b.php",
            "lang_id": "php",
            "functions": [unsettled, _fn("deep", 5, ["deeper"]), _fn("deeper", 9)],
        },
        {"path": "x/t.php", "lang_id": "php", "functions": [_fn("twin", 1)]},
        {"path": "y/t.php", "lang_id": "php", "functions": [_fn("twin", 1)]},
    ]
    sites, _ = resolve_calls(files)
    attach_function_metrics(files, function_metrics(files, sites))
    path = tmp_path / "g_galaxy_master.db"
    session = {"target": "G", "git_audit": {"commit_hash": "g1", "latest_commit_date": "2026-09-23T00:00:00Z"}}
    RecordKeeper().record_mission(files, [], {}, session, str(path), fcall_sites=sites)
    return path


def _view(db, name, depth=2, **where):
    con = neighbourhood.open_scan_db(db)
    try:
        (target,) = neighbourhood.definitions(con, name, **where)
        return neighbourhood.build(con, target, depth)
    finally:
        con.close()


def _hops(rows):
    return {r["function"]: r["hops"] for r in rows}


def test_both_directions_two_hops_out(db):
    view = _view(db, "target")
    assert _hops(view["callers"]) == {"mid": 1, "loop": 1, "outer": 2}  # top is three calls away
    assert _hops(view["callees"]) == {"leaf": 1, "loop": 1, "deep": 2}  # deeper is three calls away
    assert view["called_from_top_level_of"] == ["app/a.php"]
    assert _hops(_view(db, "target", depth=3)["callers"])["top"] == 3


def test_a_row_names_the_link_it_was_reached_by(db):
    rows = {r["function"]: r for r in _view(db, "target")["callees"]}
    assert rows["leaf"]["links"] == [{"through": None, "step": "unique", "kind": "call"}]
    assert rows["deep"]["links"] == [{"through": "leaf", "step": "file", "kind": "call"}]


def test_an_unsettled_call_is_listed_and_never_followed(db):
    view = _view(db, "target")
    assert "twin" not in _hops(view["callees"])
    assert [(r["function"], r["may_call"], r["why"]) for r in view["not_followed"]["callees"]] == [
        ("leaf", "twin", "tie")  # one hop out, not only the target's own calls
    ]
    twin = _view(db, "twin", file="x/t.php")
    assert twin["callers"] == []
    assert [(r["function"], r["may_call"]) for r in twin["not_followed"]["callers"]] == [("leaf", "twin")]


def test_a_function_pointer_candidate_is_listed_and_never_followed(db):
    con = sqlite3.connect(db)
    ids = dict(con.execute("SELECT func_name, id FROM function_data"))
    con.execute(
        "INSERT INTO fcall_dispatch_candidates(src_file_id, src_func_id, callee, dst_func_id) "
        "SELECT file_id, id, 'handler', ? FROM function_data WHERE id = ?",
        (ids["target"], ids["deeper"]),
    )
    con.commit()
    con.close()
    view = _view(db, "target")
    assert "deeper" not in _hops(view["callers"])
    assert [(r["function"], r["why"]) for r in view["not_followed"]["callers"]] == [
        ("deeper", "function pointer .handler")
    ]
    out = _view(db, "deeper")["not_followed"]["callees"]
    assert [(r["may_call"], r["why"]) for r in out] == [("target", "function pointer .handler")]


def test_the_view_and_the_blast_radius_tool_share_one_traversal(db):
    for depth in (1, 2):
        view = _view(db, "target", depth)
        for key, downstream in (("callers", False), ("callees", True)):
            assert [(r["path"], r["function"], r["line"], r["hops"]) for r in view[key]] == blast_radius(
                str(db), "target", depth=depth, downstream=downstream
            )


def test_hop_one_counts_match_the_engines_fan_in_and_fan_out(db):
    con = sqlite3.connect(db)
    rows = con.execute(
        "SELECT fn.func_name, f.file_path, fn.func_fan_in, fn.func_fan_out FROM function_data fn "
        "JOIN file_data f ON f.id = fn.file_id"
    ).fetchall()
    con.close()
    assert len(rows) == 10
    for name, path, fan_in, fan_out in rows:
        view = _view(db, name, 1, file=path)
        assert len(view["callers"]) + len(view["called_from_top_level_of"]) == fan_in, name
        assert len(view["callees"]) == fan_out, name


def test_the_docs_query_and_the_tools_follow_the_same_steps():
    resolver = tuple(step for step, res in RESOLUTION_OF_STEP.items() if res in CONFIDENT_RESOLUTIONS)
    assert resolver == neighbourhood.CONFIDENT_STEPS
    doc = (REPO / "docs" / "function_call_graph.md").read_text(encoding="utf-8")
    (listed,) = re.findall(r"WHERE c\.step IN \(([^)]*)\)", doc)
    assert tuple(re.findall(r"'(\w+)'", listed)) == neighbourhood.CONFIDENT_STEPS


def test_the_command_does_not_import_the_resolver():
    # it compiles the language patterns: over a second added to the start of every `gitgalaxy` command
    code = (
        "import sys\nfrom gitgalaxy.cli import main\n"
        "try:\n    main(['neighbourhood', '--help'])\nexcept SystemExit:\n    pass\n"
        "sys.exit('gitgalaxy.core.call_resolver' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True).returncode == 0


def test_the_docs_query_returns_what_the_tool_returns(db):
    doc = (REPO / "docs" / "function_call_graph.md").read_text(encoding="utf-8")
    (query,) = re.findall(r"```sql\n(WITH RECURSIVE.*?)```", doc, re.S)
    con = sqlite3.connect(db)
    got = con.execute(query.replace("parse_config", "target")).fetchall()
    con.close()
    assert sorted(got) == sorted((path, name, hops) for path, name, _, hops in blast_radius(str(db), "target"))


def test_the_command_writes_nothing_and_makes_no_claim(db, tmp_path, capsys):
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    out = tmp_path / "view.json"
    assert cli_main(["neighbourhood", str(db), "target", "--json", str(out)]) == 0
    text = capsys.readouterr().out
    assert text.startswith("neighbourhood (counts, confident links only): target  app/a.php:13\n")
    assert "Callers: 2 at hop 1, 1 at hop 2" in text
    assert "    2  app/a.php:5  outer  [file, through mid]" in text
    page = (REPO / "docs" / "wiki" / "08-30-call-neighbourhood.md").read_text(encoding="utf-8")
    for wording in (text, page):
        assert neighbourhood.HEADER in wording
        assert not re.search(r"\brisk|fragil|impact score", wording, re.I)
    assert json.loads(out.read_text(encoding="utf-8")) == _view(db, "target")
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before
    assert {p.name for p in tmp_path.iterdir()} == {db.name, out.name}  # no -wal or -shm left behind


def test_neighbours_in_other_files_are_listed_first(db, capsys):
    assert cli_main(["neighbourhood", str(db), "target"]) == 0
    text = capsys.readouterr().out
    elsewhere, here = text.split("In other files:\n")[1].split("Called from")[0].split("In this file:\n")
    assert elsewhere == (
        "  Callers: 0\n  Callees: 2\n    1  app/b.php:1  leaf  [unique]\n    2  app/b.php:5  deep  [file, through leaf]\n"
    )
    assert here.startswith("  Callers: 3\n") and "  Callees: 1\n    1  app/a.php:17  loop  [file]\n" in here


def test_a_name_with_several_definitions_is_not_guessed(db, capsys):
    assert cli_main(["neighbourhood", str(db), "twin"]) == 2
    assert (
        "2 definitions of twin match\n  --file x/t.php --line 1\n  --file y/t.php --line 1" in capsys.readouterr().err
    )
    assert cli_main(["neighbourhood", str(db), "twin", "--file", "y/t.php"]) == 0
    assert cli_main(["neighbourhood", str(db), "nowhere"]) == 2
    assert cli_main(["neighbourhood", str(db.parent / "none.db"), "target"]) == 2


def test_top_shortens_the_lists_and_says_so(db, capsys):
    assert cli_main(["neighbourhood", str(db), "target", "--top", "1"]) == 0
    assert "  ... 2 more (--top 0 lists all)" in capsys.readouterr().out
    assert cli_main(["neighbourhood", str(db), "target", "--top", "0"]) == 0
    assert "more (--top" not in capsys.readouterr().out
