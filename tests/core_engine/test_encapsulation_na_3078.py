"""#3078: `encapsulation_ratio` is not measured where the language has no `globals` rule.

The ratio is `1 - globals / (core_var_decl + globals)`. With no rule the global count is 0 by construction,
so it read 1.0 (perfect encapsulation) for files nobody measured. It is now None in telemetry and NULL in the
master DB. The frozen archetype brains were trained on 1.0, so their inputs stay 1.0.
"""

import shutil
import sqlite3
import subprocess
import sys

import pytest

from gitgalaxy.metrics.archetype_classifier import _encapsulation_input
from gitgalaxy.metrics.signal_processor import SignalProcessor
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

NO_RULE = sorted(k for k, v in LANGUAGE_DEFINITIONS.items() if (v.get("rules") or {}).get("globals") is None)
SESSION = {"target": "Repo", "git_audit": {"commit_hash": "e3078", "latest_commit_date": "2026-12-23T00:00:00Z"}}


@pytest.fixture(scope="module")
def processor():
    return SignalProcessor()


def _star(lang, **signals):
    return (
        {"path": "src/a.x", "name": "a", "lang_id": lang, "coding_loc": 50, "telemetry": {}, "functions": []},
        signals,
    )


def _ratio(processor, lang, **signals):
    meta, sig = _star(lang, **signals)
    meta["equations"] = sig
    return processor.calculate_risk_vector(meta, sig)["telemetry"]["encapsulation_ratio"]


def test_the_registry_still_has_languages_with_no_globals_rule():
    assert {"html", "bms", "json", "markdown"} <= set(NO_RULE)


@pytest.mark.parametrize("lang", NO_RULE)
def test_no_globals_rule_and_none_counted_is_not_measured(processor, lang):
    assert _ratio(processor, lang) is None


@pytest.mark.parametrize(
    "signals, expected",
    [
        ({"core_var_decl": 4}, 1.0),
        ({"core_var_decl": 3, "globals": 1}, 0.75),
        ({"globals": 2}, 0.0),
        ({}, 1.0),
    ],
)
def test_a_language_with_the_rule_is_unchanged(processor, signals, expected):
    assert _ratio(processor, "python", **signals) == expected


def test_globals_counted_in_an_embedded_language_keep_a_number(processor):
    assert _ratio(processor, "html", core_var_decl=2, globals=1) == pytest.approx(0.667, abs=0.001)


def test_an_unknown_language_is_unchanged(processor):
    assert _ratio(processor, "no-such-language") == 1.0


def test_the_bypass_paths_say_not_measured_too():
    assert SignalProcessor._unmeasured_encapsulation("HTML") == {"encapsulation_ratio": None}
    assert SignalProcessor._unmeasured_encapsulation("python") == {}


@pytest.mark.parametrize("value, expected", [(None, 1.0), (1.0, 1.0), (0.25, 0.25), (0.0, 0.0), (7, 1.0)])
def test_the_frozen_brain_input(value, expected):
    assert _encapsulation_input({"encapsulation_ratio": value}) == expected


def test_a_missing_key_stays_zero_for_the_brain():
    assert _encapsulation_input({}) == 0.0


def _record(tmp_path, ratios):
    db = tmp_path / "m.db"
    files = [
        {"path": f"f{i}.x", "lang_id": "html", "raw_imports": [], "telemetry": {"encapsulation_ratio": r}}
        for i, r in enumerate(ratios)
    ]
    RecordKeeper().record_mission(files, [], {}, SESSION, str(db))
    con = sqlite3.connect(db)
    try:
        per_file = [r[0] for r in con.execute("SELECT encapsulation_ratio FROM file_data ORDER BY file_path")]
        repo = con.execute("SELECT avg_encapsulation_ratio FROM repo_data").fetchone()[0]
    finally:
        con.close()
    return per_file, repo


def test_the_db_stores_null_and_the_repo_average_skips_it(tmp_path):
    assert _record(tmp_path, [None, 0.5, 1.0]) == ([None, 0.5, 1.0], 0.75)


def test_a_repo_with_nothing_measured_has_no_average(tmp_path):
    assert _record(tmp_path, [None, None]) == ([None, None], None)


def _git(root, *args):
    subprocess.run(  # noqa: S603
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    )


def _scan(src, out, *extra):
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--db-only", "--output", str(out), *extra],
        check=True,
        capture_output=True,
        timeout=600,
    )
    return out / f"{src.name}_galaxy_master.db"


def _column(db):
    con = sqlite3.connect(db)
    try:
        return dict(con.execute("SELECT file_path, encapsulation_ratio FROM file_data"))
    finally:
        con.close()


def test_a_delta_scan_keeps_null(tmp_path, monkeypatch):
    if shutil.which("git") is None:
        pytest.skip("git is required")
    monkeypatch.setenv("GITGALAXY_DISABLE_GIT_HISTORY", "1")
    repo = tmp_path / "estate"
    repo.mkdir()
    (repo / "page.html").write_text("<html>\n<body>\n<p>hello</p>\n</body>\n</html>\n")
    (repo / "app.py").write_text("LIMIT = 3\n\n\ndef f(a):\n    b = a + LIMIT\n    return b\n")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "baseline")
    (tmp_path / "full").mkdir()
    full_db = _scan(repo, tmp_path / "full")
    full = _column(full_db)
    assert full["page.html"] is None
    assert full["app.py"] is not None
    (repo / "app.py").write_text("def g():\n    return 2\n")
    _git(repo, "commit", "-qam", "touch the other file")
    (tmp_path / "delta").mkdir()
    delta = _column(_scan(repo, tmp_path / "delta", "--incremental", str(full_db)))
    assert delta["page.html"] is None
