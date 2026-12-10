# ruff: noqa: S101
"""tests/tools/family_validity_refresh.py (#8863): the derived family-validity rows are regenerated on main, and a PR is gated on
regressions only. The last test is the gate itself: it measures this tree against the committed baseline."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_validity_refresh as fvr


def planted_row(recall, precision, sha="a" * 64):
    return {"recall": recall, "precision": precision, "score": min(recall, precision), "case_set_sha256": sha}


def decoy_row(protocol="SOP-001-v1", **gates):
    row = dict.fromkeys(fvr.GATES, "pass")
    row.update({"string_counts": False, "keyword": "kw", "corpus": "decoy-suite", "protocol": protocol})
    row.update(gates)
    return row


def base(planted=None, decoys=None):
    return {"cells": {"go": {"branch": {"recall": 0.9}}}, "schema": 1, "planted": planted or {}, "decoys": decoys or {}}


def test_a_stale_but_better_row_is_improved_not_a_regression():
    old = base(
        planted={"go": {"io": planted_row(0.7, 1.0)}}, decoys={"fsharp": {"api": decoy_row(block_comment="leak")}}
    )
    new = fvr.refreshed(old, {"go": {"io": planted_row(1.0, 1.0)}}, {"fsharp": {"api": decoy_row()}})
    ch = fvr.compare(old, new)
    assert fvr.regressions(ch) == []
    assert ch["improved"] == ["planted go io: recall 0.7 -> 1.0", "decoy fsharp api: block_comment now pass"]


def test_a_lower_score_on_the_same_case_set_is_a_regression():
    old = base(planted={"go": {"io": planted_row(1.0, 1.0)}})
    ch = fvr.compare(old, fvr.refreshed(old, {"go": {"io": planted_row(1.0, 0.8)}}, {}))
    assert ch["regressed"] == ["planted go io: precision 1.0 -> 0.8"]


def test_a_changed_case_set_is_remeasured_not_judged():
    old = base(planted={"go": {"io": planted_row(1.0, 1.0)}})
    ch = fvr.compare(old, fvr.refreshed(old, {"go": {"io": planted_row(0.5, 0.5, sha="b" * 64)}}, {}))
    assert fvr.regressions(ch) == [] and len(ch["remeasured"]) == 1


@pytest.mark.parametrize(
    ("before", "after"),
    [({"comment": "pass"}, {"comment": "leak"}), ({"string_counts": False}, {"string_counts": True})],
)
def test_a_decoy_that_starts_to_leak_is_a_regression(before, after):
    old = base(decoys={"go": {"io": decoy_row(**before)}})
    ch = fvr.compare(old, fvr.refreshed(old, {}, {"go": {"io": decoy_row(**after)}}))
    assert len(ch["regressed"]) == 1


def test_a_lost_positive_control_drops_the_row_and_counts_as_a_regression():
    old = base(decoys={"go": {"io": decoy_row(), "api": decoy_row()}})
    new = fvr.refreshed(old, {}, {"go": {"api": decoy_row()}})
    assert "io" not in new["decoys"]["go"]
    assert fvr.regressions(fvr.compare(old, new)) == ["decoy go io: the positive control ('kw') no longer fires"]


def test_spec_grade_rows_cells_and_other_sections_are_never_rewritten():
    spec = decoy_row(protocol="SOP-002-v1", corpus="decoy-spec")
    old = base(planted={"java": {"io": planted_row(1.0, 1.0)}}, decoys={"go": {"io": spec}})
    new = fvr.refreshed(old, {"go": {"api": planted_row(1.0, 1.0)}}, {"go": {"io": decoy_row(comment="leak")}})
    assert new["decoys"]["go"]["io"] == spec  # hand-promoted: the runner's row is not written over it
    assert new["cells"] == old["cells"] and new["schema"] == 1
    assert new["planted"]["java"] == old["planted"]["java"]  # a case set the run did not cover keeps its row
    assert fvr.regressions(fvr.compare(old, new)) == []


def test_dumps_is_the_committed_serialisation():
    text = fvr.BASELINE.read_text(encoding="utf-8")
    assert fvr.dumps(json.loads(text)) == text


def test_every_planted_case_module_is_refreshed():
    names = {p.name for p in fvr.case_files()}
    assert "test_planted_python.py" in names and "test_planted_java_holes.py" in names
    assert "test_python_import_aliases.py" not in names  # a plain test module, no case set


def _import_time_imports(node):
    """Every module name imported when `node`'s module is executed (function bodies are lazy, so skipped)."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Import):
            yield from (a.name for a in child.names)
        elif isinstance(child, ast.ImportFrom) and not child.level:
            if child.module == "tests.tools":
                yield from (f"tests.tools.{a.name}" for a in child.names)
            else:
                yield child.module
        elif not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from _import_time_imports(child)


def test_the_refresh_workflow_installs_every_package_the_refresh_imports():
    """#10794: main's job died on `import pytest` in a planted case module. Follow the script and the case modules."""
    todo, seen, third_party = [Path(fvr.__file__), *fvr.case_files()], set(), {}
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        for name in _import_time_imports(ast.parse(path.read_text(encoding="utf-8"))):
            local = fvr.TOOLS / f"{name.removeprefix('tests.tools.')}.py"
            root = name.split(".")[0]
            if local.is_file():
                todo.append(local)
            elif root not in sys.stdlib_module_names and root != "gitgalaxy":
                third_party.setdefault(root.lower().replace("_", "-"), path.name)
    workflow = (fvr.REPO / ".github/workflows/family-validity-refresh.yml").read_text(encoding="utf-8")
    installed = set()
    for req in re.findall(r"^[^#\n]*pip install [^\n]*-r gitgalaxy/(\S+\.txt)", workflow, re.M):
        pins = re.findall(r"^([\w.-]+)==", (fvr.REPO / req).read_text(encoding="utf-8"), re.M)
        installed.update(p.lower().replace("_", "-") for p in pins)
    assert "pytest" in third_party  # the walk reached the case modules
    missing = {pkg: user for pkg, user in third_party.items() if pkg not in installed}
    assert not missing, f"family-validity-refresh.yml installs no pin for {missing} (package: first importer)"


@pytest.mark.slow(
    reason="scores every planted case set and the SOP-001 decoy battery through the live pipeline (#8863)"
)
def test_no_keyword_family_regression_against_the_committed_baseline(capsys):
    """The PR gate. A stale committed row passes (main's bot refreshes it); a worse one fails."""
    rc = fvr.main(["--check"])
    out = capsys.readouterr()
    assert rc == 0, out.err + out.out
