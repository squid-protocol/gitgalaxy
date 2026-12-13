"""Tests for gitgalaxy assess --summary-md (#5054)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from gitgalaxy.tools.readiness.assess import render_markdown


def test_render_markdown_includes_totals_eras_and_tells() -> None:
    report = {
        "schema": "readiness.v1",
        "tool_version": "2.12.2",
        "redacted": True,
        "totals": {
            "programs": 10,
            "parsed": 9,
            "unparsed": 1,
            "translation": {"whole": 5, "holes": 2, "refused": 2},
        },
        "eras": {"by_era": {"1": 2, "2": 8}, "tells": {"resp": 6, "dli": 2}},
        "rules": {"CICS_HANDLE": {"programs": 3}},
    }
    md = render_markdown(report)
    assert "Estate Readiness Summary (redacted)" in md
    assert "`5` whole, `2` with holes, `2` refused" in md
    assert "| Era 2 | 8 |" in md
    assert "| `resp` | 6 |" in md
    assert "| `CICS_HANDLE` | 3 |" in md


def test_render_markdown_handles_schema_ranked_rules() -> None:
    report: dict[str, object] = {
        "schema": "gitgalaxy-assess/1",
        "tool_version": "2.13.0",
        "redacted": True,
        "totals": {
            "programs": 4,
            "parsed": 4,
            "unparsed": 0,
            "translation": {"whole": 1, "holes": 2, "refused": 1},
        },
        "eras": {"by_era": {"2": 4}, "tells": {}},
        "rules": {
            "classes": 2,
            "ranked": [
                {
                    "rule": "EXEC CICS WRITE: no batch package",
                    "only": 1,
                    "one_away": 1,
                    "touched": 2,
                    "only_by_era": {"2": 1},
                },
                {"rule": "refused: ValueError", "only": 1, "one_away": 0, "touched": 1, "only_by_era": {"2": 1}},
            ],
        },
    }
    md = render_markdown(report)
    assert "| Rule | Only | One away | Touched |" in md
    assert "| `EXEC CICS WRITE: no batch package` | 1 | 1 | 2 |" in md
    assert "| `refused: ValueError` | 1 | 0 | 1 |" in md

    report["rules"] = {"classes": 0, "ranked": []}
    assert "## Top Blocker Rules" not in render_markdown(report)


def _run_assess(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys; from gitgalaxy.tools.readiness.assess import main; raise SystemExit(main(sys.argv[1:]))",
            *args,
        ],
        capture_output=True,
        text=True,
    )


def test_assess_summary_md_writes_file_and_rejects_inside_estate(tmp_path: Path) -> None:
    estate = tmp_path / "estate"
    estate.mkdir()
    rc_bad = _run_assess(str(estate), "--no-translate", "--summary-md", str(estate / "sum.md")).returncode
    assert rc_bad == 2

    out_json = tmp_path / "readiness.json"
    out_md = tmp_path / "summary.md"
    rc_ok = _run_assess(
        str(estate), "--no-translate", "--redact", "--out", str(out_json), "--summary-md", str(out_md)
    ).returncode
    assert rc_ok == 0
    assert json.loads(out_json.read_text(encoding="utf-8"))["redacted"] is True
    assert "Estate Readiness Summary (redacted)" in out_md.read_text(encoding="utf-8")


def test_assess_summary_md_with_translate_dry_run_and_no_source_leak(tmp_path: Path) -> None:
    mark = "ZQXSUMMARYMD"
    estate = tmp_path / "estate"
    estate.mkdir()
    (estate / "SECRET1.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. SECRET1.\n"
        f"      * {mark} COMMENT\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        f"       01 WS-{mark} PIC X(10) VALUE '{mark}'.\n"
        "       PROCEDURE DIVISION.\n"
        "           EXEC CICS WRITE FILE('CUSTFILE') FROM(WS-ZQXSUMMARYMD) END-EXEC.\n"
        "           EXEC CICS RETURN END-EXEC.\n",
        encoding="utf-8",
    )
    out_json = tmp_path / "readiness.json"
    out_md = tmp_path / "summary.md"
    res = _run_assess(str(estate), "--redact", "--out", str(out_json), "--summary-md", str(out_md))
    assert res.returncode == 0, res.stderr
    md = out_md.read_text(encoding="utf-8")
    assert "Estate Readiness Summary (redacted)" in md
    assert mark not in md
    assert "SECRET1" not in md
    assert "CUSTFILE" not in md
