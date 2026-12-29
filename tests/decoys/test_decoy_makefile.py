"""SOP-002-v1 specification-grade decoy suite for GNU Makefile (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 30/30 code-stream keyword families defined in makefile.py through the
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
_EXTRACTOR = StructuralExtractor("makefile", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "makefile")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 30/30 Makefile code-stream families with authentic GNU Make positive controls (Req C).
MAKEFILE_FAMILIES: dict[str, str] = {
    "api": ".PHONY: all clean",
    "branch": "ifeq ($(DEBUG),1)",
    "cleanup": "\trm -rf build/",
    "comprehensions": "OBJS := $(patsubst %.c,%.o,$(SRCS))",
    "concurrency": "\t$(MAKE) -j4 all",
    "debug_prints": "\t@echo Building target",
    "encapsulation": "unexport SECRET_KEY",
    "globals": "ROOT := $(CURDIR)",
    "high_risk_execution": "\tsudo install app /usr/local/bin/",
    "immutability_locks": "override CFLAGS += -O2",
    "import": "include common.mk",
    "io": "SRCS := $(wildcard src/*.c)",
    "ipc_rpc_bridges": "GIT_SHA := $(shell git rev-parse HEAD)",
    "listeners": "\tinotifywait -m src/",
    "macros": "define RUN_BUILD",
    "panics_and_aborts": "$(error Missing required variable)",
    "reflection_metaprogramming": "$(eval $(call BUILD_RULE,app))",
    "regex_execution": "MATCH := $(filter %.c,$(FILES))",
    "safety": ".DELETE_ON_ERROR:",
    "safety_bypasses": "\t-rm build/out.o",
    "scientific": "\tawk '{sum+=$$1} END {print sum}' data.txt",
    "serialization_parsing": "\ttar -czf dist.tar.gz build/",
    "short_circuit": "\ttest -d build && ls build",
    "state_mutation": "CFLAGS += -Wall",
    "sync_locks": ".NOTPARALLEL:",
    "telemetry": "\tlogger -t build started",  # #12170: `$(info ..)` is debug_prints' (ruling 2026-12-27)
    "test": "\tpytest",
    "test_skip": "SKIP_TESTS = 1",
    "thread_sleeps": "\tsleep 2",
    "time_date_logic": "NOW := $(shell date +%s)",
}


def test_makefile_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["makefile"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(MAKEFILE_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(MAKEFILE_FAMILIES.items()))
def test_makefile_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for makefile.{family}: {stmt!r}"
    # Req A: GNU Make `#` comment forms
    # 1. Full-line `#` comment
    assert _hits(family, f"# {stmt}\n") == 0, f"G2 # comment leak for makefile.{family}"
    # 2. Indented `#` comment
    assert _hits(family, f"  # {stmt}\n") == 0, f"G2 indented # comment leak for makefile.{family}"
    # 3. Inline trailing `#` comment (delta over prefix)
    base_hash = _hits(family, "FOO := bar # SENTINEL_NOOP\n")
    assert _hits(family, f"FOO := bar # {stmt}\n") <= base_hash, f"G4 inline # leak for makefile.{family}"
    # 4. String-to-comment boundary
    base_sc = _hits(family, 'URL := "http://x" # SENTINEL_NOOP\n')
    assert _hits(family, f'URL := "http://x" # {stmt}\n') <= base_sc, f"G6b string-comment leak for makefile.{family}"


def test_makefile_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all Makefile rules."""
    rules = LANGUAGE_DEFINITIONS["makefile"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(MAKEFILE_FAMILIES):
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
    assert leaks == [], f"Makefile G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain variable assignment is not a branch
        ("branch", "CC := gcc\n"),
        # Plain := assignment is not a += / != state_mutation
        ("state_mutation", "CC := gcc\n"),
        # $(info ...) is debug_prints', not panics_and_aborts
        ("panics_and_aborts", "$(info Building project)\n"),
        # Plain date check is time_date_logic, not thread_sleeps
        ("thread_sleeps", "NOW := $(shell date +%s)\n"),
    ],
)
def test_makefile_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
