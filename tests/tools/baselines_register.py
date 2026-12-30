#!/usr/bin/env python3
"""The data sheet for the committed baselines and data files at the top of tests/.

    python tests/tools/baselines_register.py           # print the sheet for this checkout
    python tests/tools/baselines_register.py --check   # exit 1 when a data file at tests/ root has no DESCRIBE entry
    python tests/tools/generated_branch.py show docs/agents/baselines-register.md   # the published copy

The sheet is a generated page (tests/tools/generated_docs.py PAGES), published to the `generated` branch after every
merge, never committed: its "named by" columns move whenever a tool is edited, and a committed copy would conflict
across parallel PRs.

73 data files sit at tests/ root (ratchet baselines, accuracy baselines per language, pins, durations). Fleet workers
spent a large share of their tool calls finding out which tool writes one and which workflow reads it (alignment audit,
2026-11-29). The "what it is / how to regenerate" line is hand-written here, in DESCRIBE; the "named by" columns are
computed from the tree, so they cannot drift. A new data file at tests/ root without a DESCRIBE entry fails the test.
Stdlib only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = re.compile(r"^tests/[^/]+\.(json|jsonl|toml|csv|txt|ya?ml)$")
# One row per language family; `needles` are the strings code uses to build the name (often an f-string prefix).
FAMILIES = {
    "tree_sitter_accuracy_baseline_<lang>.json": (
        re.compile(r"^tree_sitter_accuracy_baseline_.+\.json$"),
        ["tree_sitter_accuracy_baseline_"],
    ),
    "call_graph_resolution_<lang>_baseline.json": (
        re.compile(r"^call_graph_resolution_.+_baseline\.json$"),
        ["call_graph_resolution_{"],
    ),
    "tri_comparison_baseline_<lang>.json": (
        re.compile(r"^tri_comparison_baseline_.+\.json$"),
        ["tri_comparison_baseline_"],
    ),
    "llm_read_baseline_<lang>.json": (
        re.compile(r"^llm_read_baseline_.+\.json$"),
        ["llm_read_baseline_"],
    ),
}
AUDIT = "`python tests/tools/audit_check.py --regenerate` (ruff, mypy and dead-key together; docs/agents/baseline-audits.md)"
DESCRIBE = {
    "archetype_trained_baseline.json": "Archetype drift record: how far the engine moved the trained archetypes. `tests/tools/archetype_drift.py --write-record`.",
    "ast_accuracy_baseline.json": "AST accuracy audit per language (#1200). `python tests/ast_accuracy_audit.py --regenerate`.",
    "call_graph_accuracy_baseline.json": "Call-graph Level 1 (callee names) per language (#3332). `python tests/tools/call_graph_accuracy.py --regenerate`.",
    "call_graph_resolution_baseline.json": "Call-graph Level 2 (resolution) across languages (#3332). `python tests/tools/call_graph_resolution.py --regenerate`.",
    "call_graph_resolution_<lang>_baseline.json": "Call-graph Level 2 per language. `python tests/tools/call_graph_resolution.py --regenerate` for that language.",
    "ci_network_bare_baseline.json": "Network steps in workflows that run without a retry wrapper (#8424). `python tests/tools/ci_network_inventory.py --write-baseline`.",
    "ci_time_baseline.json": "Recorded runner-minutes of every CI job and seconds of every test file, for the daily CI time watch. `python tests/tools/ci_time_watch.py update`.",
    "crucible_pins.toml": "The pinned language-, cics- and estate-crucible versions. Read, verify, sync and bump with `python tests/tools/crucible_pins.py`.",
    "cluster_audit_baseline.json": "Recurring open-survivor shapes (>= 20 survivors in >= 5 cases) the audit already knows (#11612). `python tests/cluster_audit.py --write-baseline`.",
    "dead_key_audit_baseline.json": f"Dead config keys carried as known debt (#325). {AUDIT}.",
    "detection_accuracy_baseline.json": "Language-detection accuracy (#3117). `python tests/tools/detection_accuracy_audit.py --regenerate`.",
    "doc_refs_audit_baseline.json": "Stale paths/links/flags in hand-written docs carried as debt (empty is the goal). `python tests/doc_refs_audit.py --write-baseline`.",
    "equivalence_e2e_durations.json": "Per-test durations the EQUIVALENCE_E2E shards balance by (pytest-split). Recorded by CI; read by equivalence_e2e_plan.py.",
    "family_validity_baseline.json": "Keyword-family validity cells per language (#8863), from the pinned crucible. `python tests/tools/family_oracle_sweep.py --write` (selfscan venv).",
    "history_golden_baseline.json": "Golden values of the git-history and spec-alignment equations (#4107). `python tests/history_golden.py --bless`.",
    "import_graph_accuracy_baseline.json": "Import-graph accuracy per language. `python tests/tools/import_graph_accuracy.py --regenerate`.",
    "import_graph_corpus.json": "The repos and pins the import-graph and call-graph accuracy audits scan. Hand-edited input, not a result.",
    "llm_read_baseline_<lang>.json": "Engine graded against blind LLM readers' answer keys, for a language no parser can check (AGC, #9972). Hand-written record of one grading run; read by tests/tools/language_sheets.py.",
    "mypy_audit_baseline.json": f"Mypy findings carried as known debt (#430). {AUDIT}.",
    "redos_recheck_baseline.json": "Regexes the ReDoS sweep carries as known failing (#10127); only shrinks. `python tests/tools/redos_recheck.py --sweep --write-baseline`.",
    "requirements-mypy.txt": "The exact install the mypy audit runs under (`pip install -r tests/requirements-mypy.txt`). Hand-edited input.",
    "ruff_audit_baseline.json": f"Ruff findings carried as known debt (#469); content-keyed (#3384). {AUDIT}.",
    "signal_contract_audit_baseline.json": "Signal-contract registry findings carried as debt. `python tests/signal_contract_audit.py --regenerate-baseline`.",
    "signal_coverage_baseline.json": "Signal-coverage floor for the golden master (#4108). See tests/tools/signal_coverage.py.",
    "span_anchor_baseline.json": "How often a function's start_line sits before its declaration, per language. `python tests/tools/span_anchor_audit.py --regenerate`.",
    "test_time_baseline.json": "Test-time ratchet: the suite must not get slower (#5166). See tests/tools/time_ratchet.py.",
    "tree_sitter_accuracy_baseline_<lang>.json": "Tree-sitter accuracy per language. `python tests/tools/tree_sitter_accuracy_audit.py --regenerate` (CI-matched venv: the tree-sitter pack version moves the numbers).",
    "tri_comparison_baseline_<lang>.json": "Tri-comparison (GitGalaxy vs tree-sitter vs ctags) per language. `python tests/tools/tri_comparison_chart.py --regenerate`.",
}


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=REPO, check=True, capture_output=True, text=True).stdout
    return out.splitlines()


def rows(files: list[str] | None = None) -> list[tuple[str, int, list[str]]]:
    """(row name, file count, search needles) for every data file at tests/ root, families collapsed."""
    files = _tracked() if files is None else files
    found: dict[str, tuple[int, list[str]]] = {}
    for path in files:
        if not DATA.match(path):
            continue
        name = path.split("/", 1)[1]
        for fam, (rx, needles) in FAMILIES.items():
            if rx.match(name):
                n, _ = found.get(fam, (0, needles))
                found[fam] = (n + 1, needles)
                break
        else:
            found[name] = (1, [name])
    return sorted((k, n, nd) for k, (n, nd) in found.items())


def _named_by(needles: list[str], texts: dict[str, str]) -> list[str]:
    return sorted(p for p, t in texts.items() if any(nd in t for nd in needles))


def render(files: list[str] | None = None) -> str:
    files = _tracked() if files is None else files
    code = {p: (REPO / p).read_text(encoding="utf-8") for p in files
            if p.endswith(".py") and (p.startswith(("tests/", "gitgalaxy/")))}  # fmt: skip
    flows = {p: (REPO / p).read_text(encoding="utf-8") for p in files
             if p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml"))}  # fmt: skip
    tools = {p: t for p, t in code.items() if not Path(p).name.startswith("test_")}
    tests = {p: t for p, t in code.items() if Path(p).name.startswith("test_")}
    lines = [
        "# Data files at tests/ root",
        "",
        "<!-- GENERATED by tests/tools/baselines_register.py (a generated_docs.py page). Edit DESCRIBE there. -->",
        "",
        "What each committed baseline or data file at the top of `tests/` is, how to regenerate it, and what names it.",
        '"Named by" is computed from the tree (a tool, workflow or test whose text contains the file name or the prefix',
        "it is built from), so it lists readers and writers alike. Regenerate in a CI-matched venv and under",
        "`tests/tools/box/heavy-run.sh` on the shared box.",
        "",
        "| File | Files | What it is / how to regenerate | Tools | Workflows | Tests |",
        "|---|---|---|---|---|---|",
    ]
    for name, n, needles in rows(files):
        t = [Path(p).name for p in _named_by(needles, tools) if Path(p).name != Path(__file__).name]
        w = [Path(p).name for p in _named_by(needles, flows)]
        k = len(_named_by(needles, tests))
        cell = lambda xs: ", ".join(f"`{x}`" for x in xs[:4]) + (f" +{len(xs) - 4}" if len(xs) > 4 else "") or "-"  # noqa: E731
        lines.append(f"| `{name}` | {n} | {DESCRIBE.get(name, '**undescribed**')} | {cell(t)} | {cell(w)} | {k} |")
    return "\n".join(lines) + "\n"


def undescribed(files: list[str] | None = None) -> list[str]:
    return [name for name, _, _ in rows(files) if name not in DESCRIBE]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only check that every data file has a DESCRIBE entry")
    a = ap.parse_args(argv)
    missing = undescribed()
    if missing:
        print(
            "data files at tests/ root with no DESCRIBE entry in tests/tools/baselines_register.py: "
            + ", ".join(missing)
        )
        return 1
    if not a.check:
        sys.stdout.write(render())
    return 0


if __name__ == "__main__":
    sys.exit(main())
