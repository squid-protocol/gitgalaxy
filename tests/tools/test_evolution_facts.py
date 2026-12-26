# ruff: noqa: S101, S603, S607
"""Tests for `gitgalaxy evolution` deterministic facts sheet (`<name>_facts.json`) and pace-of-growth stage label (#8718)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from gitgalaxy.tools.sensors import evolution_facts as EF

REPO = Path(__file__).resolve().parents[2]
ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


def _resolve_field(obj: dict[str, Any], path: str) -> Any:
    cur: Any = obj
    for part in path.split("."):
        assert isinstance(cur, dict) and part in cur, f"missing field {path!r} (stopped at {part!r})"
        cur = cur[part]
    return cur


def _git(d: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", "-C", str(d), *args],
        capture_output=True,
        text=True,
        env=env or ENV,
        check=True,
    ).stdout


def _commit(d: Path, msg: str, date: str) -> str:
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", msg, env={**ENV, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})
    return _git(d, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize(
    ("f0", "f1", "expected"),
    [
        (1000, 1600, "expanding"),  # ~17%/yr
        (1000, 1250, "growing"),  # ~7.7%/yr
        (1000, 1020, "steady"),  # ~0.7%/yr
        (1000, 850, "shrinking"),  # ~-5.3%/yr
    ],
)
def test_stage_label_cut_points_exploratory_and_indicators(f0: int, f1: int, expected: str) -> None:
    quarters = []
    for i in range(13):
        year = 2020 + i // 4
        month = (i % 4) * 3 + 1
        funcs = f0 if i == 0 else (f1 if i == 12 else f0 + (f1 - f0) * i // 12)
        quarters.append(
            {
                "label": f"{year} Q{(i % 4) + 1}",
                "date": f"{year}-{month:02d}-01",
                "functions": funcs,
                "untouched_4q_share": 0.55 if i >= 4 else None,
                "partial": False,
            }
        )
    git_quarters = [
        {
            "label": f"2022 Q{i + 1}",
            "commits": 20,
            "edits_organic": 40,
            "edits_sweeps": 5,
            "edits_fixes": 10,
            "edits_mechanical": 5,
            "authors": 4,
            "partial": False,
        }
        for i in range(4)
    ]
    st = EF.stage_of({"quarters": quarters, "git_quarters": git_quarters})
    assert st is not None
    assert st["label"] == expected
    assert st["exploratory"] is True
    assert "not a product life cycle" in st["rule"].lower()
    assert "exploratory" in st["rule"].lower()
    for key in (
        "growth_per_year",
        "functions",
        "edits_per_function_per_year",
        "fix_share_last_year",
        "sweep_share_last_year",
        "untouched_share",
        "authors_last_year",
    ):
        assert key in st["indicators"]


def test_every_fact_sentence_is_traceable_to_a_stated_json_field(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.c").write_text("int f0(int x)\n{\n    return x;\n}\n", encoding="utf-8")
    _commit(repo, "initial", "2020-01-01T00:00:00 +0000")
    (repo / "a.c").write_text("int f0(int x)\n{\n    return x + 1;\n}\n", encoding="utf-8")
    c1 = _commit(repo, "add increment", "2021-01-01T00:00:00 +0000")
    (repo / "a.c").write_text("int f0(int x)\n{\n    return x + 2;\n}\n", encoding="utf-8")
    _commit(repo, f"fix off by one\n\nFixes: {c1[:12]}", "2021-02-01T00:00:00 +0000")

    out_dir = tmp_path / "out"
    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.cli",
            "evolution",
            str(repo),
            "--name",
            "factsrepo",
            "--lang",
            "c",
            "--out",
            str(out_dir),
            "--cache",
            str(tmp_path / "cache"),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        check=False,
    )
    assert res.returncode == 0, res.stderr

    facts_file = out_dir / "factsrepo_facts.json"
    assert facts_file.is_file()
    facts = json.loads(facts_file.read_text(encoding="utf-8"))
    assert facts["sourced_sentences"], "expected at least one sourced sentence"
    assert facts["sentences"] == [s["text"] for s in facts["sourced_sentences"]]
    for item in facts["sourced_sentences"]:
        val = _resolve_field(facts, item["field"])
        assert val is not None, f"field {item['field']!r} resolved to None"

    # Also embedded in the evolution JSON & HTML
    evo = json.loads((out_dir / "factsrepo_evolution.json").read_text(encoding="utf-8"))
    assert evo["facts"] == facts
    html = (out_dir / "factsrepo_evolution.html").read_text(encoding="utf-8")
    assert "Where it stands now" in html
    assert "08-43-evolution-stands-now" in html
