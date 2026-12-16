# ruff: noqa: S101, S314 -- S314: the XML parsed here is this tool's own SVG output
"""The graph-shape coverage pages: a pure function of the committed pool counts and the shape catalogs."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import graph_shape_coverage as gsc


def _case(cid, shape, status):
    return {"id": cid, "shape": shape, "status": status}


@pytest.fixture(autouse=True)
def _fresh_cache():
    gsc._BUILT.clear()


@pytest.fixture
def catalog(monkeypatch):
    """Two languages with hand-made catalogs, so the statuses do not depend on the real ones."""
    cases = {
        "python": [
            _case("CALL-PY-001", "call:name", "supported"),
            _case("CALL-PY-002", "call:attribute", "supported"),
            _case("CALL-PY-003", "call:attribute", "gap"),
            _case("CALL-PY-004", "call:self", "gap"),
            _case("CALL-PY-005", "call:other", "out-of-contract"),
            _case("CALL-PY-006", "call:star", "truth-bug"),
            _case("IMP-PY-001", "import:from", "supported"),
            _case("IMP-PY-002", "import:never-written", "supported"),
            {"id": "IMP-PY-003", "status": "supported", "decoy": "string"},  # a decoy has no shape
        ],
        "go": [_case("CALL-GO-001", "call:name", "supported")],
    }
    monkeypatch.setattr(gsc.graph_shapes, "load_catalog", lambda lang: cases[lang])
    monkeypatch.setattr(gsc, "catalog_langs", lambda: sorted(cases))
    return cases


def _snapshot(tmp_path):
    data = {
        "about": {"sources": "a test pool", "repositories": 3, "parser_pack": "1.24.0", "max_file_bytes": 2_000_000},
        "languages": {
            "python": {
                "files": 10,
                "repos": 3,
                "errors": 0,
                "crashed": 0,
                "skipped_large": 0,
                "shapes": {
                    "call:attribute": [500, 3, "receiver-qualified-call"],
                    "call:name": [300, 3, "bare-name-call"],
                    "call:self": [100, 2, "self-receiver-call"],
                    "call:in-lambda": [60, 1, "bare-name-call"],
                    "call:other": [20, 1, "other-call-shape"],
                    "call:star": [20, 1, "bare-name-call"],
                    "import:from": [80, 3, "bare-name"],
                    "import:dynamic": [20, 2, "bare-name"],
                },
            },
            "go": {"files": 1, "repos": 1, "errors": 0, "crashed": 0, "skipped_large": 0, "shapes": {}},
            "cobol": {"files": 5, "repos": 1, "errors": 0, "crashed": 0, "skipped_large": 0, "shapes": {}},
        },
    }
    path = tmp_path / "pool_counts.json"
    path.write_text(gsc._dump(data), encoding="utf-8")
    return path, data


@pytest.mark.usefixtures("catalog")
def test_status_rules():
    status = gsc.shape_status("python")
    assert status["call:name"] == ("supported", ["CALL-PY-001"])
    assert status["call:attribute"] == ("partial", ["CALL-PY-002", "CALL-PY-003"])
    assert status["call:self"][0] == "gap"
    assert status["call:other"][0] == "out-of-contract"
    assert status["call:star"][0] == "supported"  # truth-bug: the engine is right, a referee is wrong
    assert len(status) == 7  # the decoy carries no shape


def test_dump_round_trips_one_line_per_shape(tmp_path):
    path, data = _snapshot(tmp_path)
    assert json.loads(path.read_text()) == data
    lines = path.read_text().splitlines()
    assert sum('"call:' in line or '"import:' in line for line in lines) == 8


@pytest.mark.usefixtures("catalog")
def test_load_joins_counts_and_statuses(tmp_path):
    path, _ = _snapshot(tmp_path)
    data = gsc.load(path)
    assert sorted(data["languages"]) == ["go", "python"]  # cobol has no catalog: left out
    calls = data["languages"]["python"]["calls"]
    assert [r["key"] for r in calls["rows"]][:2] == ["call:attribute", "call:name"]
    assert calls["total"] == 1000
    assert calls["uses"]["partial"] == 500 and calls["uses"]["supported"] == 320 and calls["uses"]["untested"] == 60
    imports = data["languages"]["python"]["imports"]
    assert imports["uses"]["supported"] == 80 and imports["uses"]["untested"] == 20
    assert imports["unseen"] == ["import:never-written"]


@pytest.mark.usefixtures("catalog")
def test_pages_render_deterministically_and_parse(tmp_path):
    path, _ = _snapshot(tmp_path)
    first = gsc.build(path)
    gsc._BUILT.clear()  # build caches by input: clear it, so the second render really renders
    second = gsc.build(path)
    assert first == second
    assert (
        sorted(first)
        == sorted(gsc.page_names(path))
        == [
            "coverage.md",
            "coverage.svg",
            "cross_language.svg",
            "go.md",
            "go.svg",
            "group-01.svg",
            "priority.md",
            "python.md",
            "python.svg",
        ]
    )
    for name, text in first.items():
        if name.endswith(".svg"):
            ET.fromstring(text)  # well-formed
    md = first["coverage.md"]
    assert "| [python](python.md) |" in md
    page = first["python.md"]
    assert "`call:in-lambda`" in page  # the most-written untested shape is listed as the next case to write
    assert "Catalog shapes not seen in the mined sources: 1." in page
    assert "a test pool" in first["python.svg"]


@pytest.mark.usefixtures("catalog")
def test_a_language_with_no_uses_renders(tmp_path):
    path, _ = _snapshot(tmp_path)
    assert "not written in the mined sources" in gsc.build(path)["go.svg"]


def test_roots_skip_a_crucible_repo_the_pool_holds(tmp_path):
    pool, crucible = tmp_path / "pool", tmp_path / "crucible"
    for d in (
        pool / "DataFrames.jl",
        pool / "corpus_web" / "site",
        crucible / "data" / "julia" / "dataframes_jl",
        crucible / "data" / "julia" / "other",
    ):
        d.mkdir(parents=True)
    labels = [label for _, label in gsc._roots(pool, crucible)]
    assert labels == ["DataFrames.jl", "corpus_web/site", "language-crucible/julia/other"]


def test_the_pages_are_generated_not_committed():
    """Rendered by generated_docs.py on every push to main and published to `generated`: a PR that flips a catalog case
    commits no page, so parallel PRs cannot collide on one."""
    import generated_docs

    pages = [p for p in generated_docs.PAGES if p.startswith("docs/graph_shapes/")]
    assert "docs/graph_shapes/coverage.md" in pages
    assert "docs/graph_shapes/pool_counts.json" not in pages
    ignore = (gsc.REPO_ROOT / ".gitignore").read_text()
    assert "docs/graph_shapes/*.svg" in ignore and "docs/graph_shapes/*.md" in ignore
    assert "!docs/graph_shapes/pool_counts.json" in ignore  # the source is committed despite the *.json rule


@pytest.mark.parametrize("lang", ["python"])
def test_mine_language_counts_a_real_file(tmp_path, lang):
    pytest.importorskip("tree_sitter_language_pack")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("import os\n\ndef f():\n    g()\n    g()\n")
    (repo / "big.py").write_text("x = 1\n" * (gsc.MAX_BYTES // 6 + 1))
    marker = tmp_path / "at"
    out = gsc.mine_language(lang, [(repo, "repo")], marker=marker)
    assert out["files"] == 1 and out["skipped_large"] == 1 and out["repos"] == 1
    assert out["shapes"]["call:name"][:2] == [2, 1]
    assert marker.read_text().endswith("a.py")


def test_a_file_the_extractor_is_too_slow_on_is_skipped_and_counted(tmp_path, monkeypatch):
    import signal

    import graph_shape_miner

    if not hasattr(signal, "SIGALRM"):
        pytest.skip("no per-file limit without SIGALRM (Windows)")

    def slow(_data):
        import time

        time.sleep(5)
        return []

    monkeypatch.setitem(graph_shape_miner.EXTRACTORS, "python", ((".py",), slow))
    monkeypatch.setattr(gsc, "FILE_SECONDS", 0.2)
    (tmp_path / "a.py").write_text("x = 1\n")
    out = gsc.mine_language("python", [(tmp_path, "repo")])
    assert out["skipped_slow"] == 1 and out["files"] == 0


def test_a_platform_without_sigalrm_mines_every_file(tmp_path, monkeypatch):
    """Windows has neither SIGALRM nor setitimer; imitated here so a Linux run catches an unguarded use."""
    import signal

    import graph_shape_miner

    monkeypatch.delattr(signal, "SIGALRM", raising=False)
    monkeypatch.delattr(signal, "setitimer", raising=False)
    monkeypatch.setitem(graph_shape_miner.EXTRACTORS, "python", ((".py",), lambda _data: []))
    (tmp_path / "a.py").write_text("x = 1\n")
    out = gsc.mine_language("python", [(tmp_path, "repo")])
    assert out["files"] == 1 and out["errors"] == 0 and out["skipped_slow"] == 0


@pytest.mark.parametrize("outcome", ["parsed", "slow", "error"])
def test_mining_leaves_the_alarm_handler_as_it_found_it(tmp_path, monkeypatch, outcome):
    """mine_language also runs in-process in a test worker, where the engine's own fuse uses SIGALRM."""
    import signal
    import time

    import graph_shape_miner

    if not hasattr(signal, "SIGALRM"):
        pytest.skip("no SIGALRM (Windows)")

    def extract(_data):
        if outcome == "slow":
            time.sleep(5)
        if outcome == "error":
            raise ValueError("unparsable")
        return []

    def mine_one(handler):
        signal.signal(signal.SIGALRM, handler)
        gsc.mine_language("python", [(tmp_path, "repo")])
        return signal.getsignal(signal.SIGALRM), signal.getitimer(signal.ITIMER_REAL)

    monkeypatch.setitem(graph_shape_miner.EXTRACTORS, "python", ((".py",), extract))
    monkeypatch.setattr(gsc, "FILE_SECONDS", 0.2)
    (tmp_path / "a.py").write_text("x = 1\n")
    original = signal.getsignal(signal.SIGALRM)

    def sentinel(*_):
        pass

    try:
        assert mine_one(sentinel) == (sentinel, (0.0, 0.0))
    finally:
        signal.signal(signal.SIGALRM, original)


def test_cross_language_panel_joins_boundaries_and_renders(tmp_path, monkeypatch):
    cases = {
        "jcl": [
            {
                "id": "CALL-JCL-001",
                "shape": "call:exec-pgm",
                "status": "supported",
                "expect": ["RUN.jcl -> A.cbl [exec]"],
            },
            {
                "id": "CALL-JCL-009",
                "status": "supported",
                "decoy": "comment",
                "expect": ["RUN.jcl -> A.cbl [exec]"],
            },
        ],
        "cobol": [
            {
                "id": "CALL-COBOL-016",
                "shape": "call:cics-link+literal",
                "status": "supported",
                "expect": ["app.cbl:MAIN -> SUB.cbl:SUB"],
            },
            {
                "id": "CALL-COBOL-001",
                "shape": "call:call+literal",
                "status": "supported",
                "expect": ["app.cbl:MAIN -> SUB.cbl:SUB"],
            },
        ],
        "rexx": [
            {
                "id": "CALL-REXX-022",
                "shape": "call:host-call",
                "status": "gap",
                "expect": ["MAIN.rexx:run -> MAINPGM.cbl:MAINPGM"],
            },
        ],
        "html": [
            {
                "id": "IMP-HTML-015",
                "shape": "import:link+other-rel+relative",
                "status": "supported",
                "expect": ["index.html -> icon.svg"],
            },
        ],
    }
    monkeypatch.setattr(gsc.graph_shapes, "load_catalog", lambda lang: cases[lang])
    monkeypatch.setattr(gsc, "catalog_langs", lambda: sorted(cases))
    snap = {
        "about": {"sources": "a test pool", "repositories": 2, "parser_pack": "1.24.0", "max_file_bytes": 2_000_000},
        "languages": {
            "jcl": {
                "files": 4,
                "repos": 2,
                "errors": 0,
                "crashed": 0,
                "skipped_large": 0,
                "shapes": {"call:exec-pgm": [120, 2, "program-call"]},
            },
            "cobol": {
                "files": 3,
                "repos": 2,
                "errors": 0,
                "crashed": 0,
                "skipped_large": 0,
                "shapes": {"call:cics-link+literal": [40, 2, "cics"]},
            },
        },
    }
    path = tmp_path / "pool_counts.json"
    path.write_text(gsc._dump(snap), encoding="utf-8")

    data = gsc.load(path)
    boundaries = {r["boundary"]: r for r in data["cross_language"]}
    assert sorted(boundaries) == ["cobol -> cobol (CICS)", "jcl -> cobol", "rexx -> cobol"]
    assert boundaries["jcl -> cobol"]["case_total"] == 1  # decoy is skipped
    assert boundaries["jcl -> cobol"]["total"] == 120
    assert boundaries["cobol -> cobol (CICS)"]["total"] == 40
    assert boundaries["rexx -> cobol"]["total"] == 0 and boundaries["rexx -> cobol"]["gap_ids"] == ["CALL-REXX-022"]

    built = gsc.build(path)
    ET.fromstring(built["cross_language.svg"])
    assert "jcl -&gt; cobol" in built["cross_language.svg"]
    assert "cobol -&gt; cobol (CICS)" in built["cross_language.svg"]
    assert "## Cross-language edges" in built["coverage.md"]
    assert "Known cross-language gaps: `rexx -> cobol`: CALL-REXX-022." in built["coverage.md"]


def test_legacy_languages_and_cross_language_panel_are_published():
    names = set(gsc.page_names())
    assert "cross_language.svg" in names
    for lang in ("bms", "cobol", "csd", "hlasm", "jcl", "pli", "rexx"):
        assert f"{lang}.svg" in names
    built = gsc.build()
    ET.fromstring(built["cross_language.svg"])
    assert "| `jcl -> cobol` |" in built["coverage.md"]
    assert "| `cobol -> cobol (CICS)` |" in built["coverage.md"]
    assert "| `csd -> cobol` |" in built["coverage.md"]


def test_languages_come_in_groups_of_five_with_a_page_each():
    data = gsc.load()
    built = gsc.build()
    names = gsc.group_names(data)
    assert len(names) == -(-len(data["languages"]) // gsc.GROUP) and set(names) <= set(built)
    seen = []
    for i, name in enumerate(names):
        ET.fromstring(built[name])
        chunk = gsc.language_order(data)[i * gsc.GROUP : (i + 1) * gsc.GROUP]
        seen += chunk
        assert all(f"{lang}.md" in built and f"]({lang}.md)" in built["coverage.md"] for lang in chunk)
    assert sorted(seen) == sorted(data["languages"])
    page = built["c.md"]
    assert page.startswith("# c: call and import graph coverage") and "![c](c.svg)" in page
    assert sorted(built) == sorted(gsc.page_names())
