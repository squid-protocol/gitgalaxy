"""SOP-002-v1 specification-grade decoy suite for YAML / CI Workflows (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 23/23 code-stream keyword families defined in yaml.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import family_decoy_runner as fdr
import family_validity_chart as fvc

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("yaml", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "yaml")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 23/23 YAML code-stream families with authentic YAML / GitHub Actions positive controls (Req C).
YAML_FAMILIES: dict[str, str] = {
    "api": "on:\n  push:",
    "branch": "run: if true; then true; fi",
    "cleanup": "run: rm -rf build_dir",
    "concurrency": "concurrency:\n  group: ci",
    "debug_prints": "run: echo hello",
    "dependency_injection": "token: ${{ secrets.API_TOKEN }}",
    "events": "schedule:\n  - cron: '0 0 * * *'",
    "globals": "ref: ${{ github.sha }}",
    "high_risk_execution": "run: eval $CMD",
    "immutability_locks": "uses: actions/checkout@0123456789abcdef0123456789abcdef01234567",
    "import": "uses: actions/checkout@v4",
    "io": "run: pip install pytest",
    "listeners": "webhook: https://example.com/hook",
    "panics_and_aborts": "run: kill -9 $PID",
    "reflection_metaprogramming": "cfg: ${{ fromJson(vars.CFG) }}",
    "safety": "continue-on-error: false",
    "safety_bypasses": "continue-on-error: true",
    "short_circuit": "run: make build && make check",
    "state_mutation": "env:\n  APP_MODE: prod",
    "telemetry": "run: ::warning::deprecated",
    "test": "run: pytest",
    "test_skip": "run: pytest || true",
    "thread_sleeps": "run: sleep 10",
}


def test_yaml_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["yaml"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(YAML_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(YAML_FAMILIES.items()))
def test_yaml_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for yaml.{family}: {stmt!r}"
    # Req A: YAML 1.2 `#` comment forms (every line prefixed with `#` for multi-line controls)
    commented_lines = "\n".join(f"# {line}" for line in stmt.splitlines()) + "\n"
    indented_lines = "\n".join(f"  # {line}" for line in stmt.splitlines()) + "\n"
    # 1. Full-line `#` comment
    assert _hits(family, commented_lines) == 0, f"G2 # comment leak for yaml.{family}"
    # 2. Indented `#` comment
    assert _hits(family, indented_lines) == 0, f"G2 indented # comment leak for yaml.{family}"
    # 3. Inline trailing `#` comment (single-line controls)
    if "\n" not in stmt:
        base_hash = _hits(family, "name: ci # SENTINEL_NOOP\n")
        assert _hits(family, f"name: ci # {stmt}\n") <= base_hash, f"G4 inline # leak for yaml.{family}"
        # 4. String-to-comment boundary
        base_sc = _hits(family, 'url: "http://x" # SENTINEL_NOOP\n')
        assert _hits(family, f'url: "http://x" # {stmt}\n') <= base_sc, f"G6b string-comment leak for yaml.{family}"


def test_yaml_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all YAML rules."""
    rules = LANGUAGE_DEFINITIONS["yaml"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(YAML_FAMILIES):
        pat = rules[fam]
        for cand in fdr.scrape_candidates(pat.pattern, fam):
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{1,40}$", cand):
                continue
            bare_ctx = next((c for c in (cand, f"{cand}(x)", f"{cand}(x, y)") if _hits(fam, c + "\n") > 0), None)
            if bare_ctx is None:
                continue
            decoy = (
                f"my_{bare_ctx}\n"
                if "(" in bare_ctx
                else (f"MY_{cand}_VAL\n" if cand.isupper() else f"my_{cand}_val\n")
            )
            if _hits(fam, decoy) > 0:
                leaks.append((fam, cand, decoy.strip()))
    assert leaks == [], f"YAML G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # continue-on-error: false is safety, not safety_bypasses
        ("safety_bypasses", "continue-on-error: false\n"),
        # continue-on-error: true is safety_bypasses, not safety
        ("safety", "continue-on-error: true\n"),
        # Plain scalar mapping is not a branch
        ("branch", "name: nightly-build\n"),
        # A delete of one file is no tree delete (`rm -rf build_dir` is a site since the owner ruling of 2026-12-29, #12170)
        ("high_risk_execution", "run: rm -f build.log\n"),
    ],
)
def test_yaml_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
