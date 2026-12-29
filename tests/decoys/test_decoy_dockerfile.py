"""SOP-002-v1 specification-grade decoy suite for Dockerfile (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 32/32 code-stream keyword families defined in dockerfile.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.

`macros` (#9556): a `# syntax=` / `# escape=` parser directive is a comment, so it is counted on the raw
text (`raw_directive_rules`), header block only. It has its own tests below, not the generic comment-form ones.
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
_EXTRACTOR = StructuralExtractor("dockerfile", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "dockerfile")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 32/32 Dockerfile code-stream families with authentic Dockerfile positive controls (Req C).
DOCKERFILE_FAMILIES: dict[str, str] = {
    "api": "EXPOSE 8080",
    "branch": "RUN if [ -f app ]; then true; fi",
    "cleanup": "RUN apt-get clean",
    "concurrency": "RUN make -j 4",
    "debug_prints": "RUN echo building",
    "dependency_injection": "RUN --mount=type=secret,id=tok cat /run/secrets/tok",
    "events": "STOPSIGNAL SIGTERM",
    "globals": "ENV APP_ENV=production",
    "high_risk_execution": "RUN eval $CMD",
    "immutability_locks": "VOLUME /data:ro",
    "import": "FROM python:3.11-slim",
    "io": "COPY app.py /app/",
    "ipc_rpc_bridges": 'CMD ["python", "app.py"]',
    "listeners": "EXPOSE 443",
    "macros": "# syntax=docker/dockerfile:1",
    "memory_alloc": "ENV NODE_OPTIONS=--max-old-space-size=4096",
    "panics_and_aborts": "RUN kill -9 1",
    "reflection_metaprogramming": "ONBUILD COPY . /app",
    "regex_execution": "RUN grep -E '^foo' /etc/hosts",
    "safety": "USER appuser",
    "safety_bypasses": "USER root",
    "scientific": "FROM pytorch/pytorch:2.0.0-cuda11.7-cudnn8-runtime",
    "serialization_parsing": "ADD bundle.tar.gz /opt/app/",
    "short_circuit": "RUN apt-get update && apt-get install -y curl",
    "state_mutation": "RUN export PATH=/opt/bin:$PATH",
    "sync_locks": "RUN flock /tmp/build.lock make",
    "telemetry": "ENV LOG_LEVEL=info",
    "test": "RUN pytest",
    "test_skip": "RUN pytest || true",
    "thread_sleeps": "RUN sleep 5",
    "time_date_logic": "HEALTHCHECK --interval=30s CMD true",
    "ui_framework": "RUN apt-get install -y xvfb",
}

_ACTIVE_FAMILIES = {k: v for k, v in DOCKERFILE_FAMILIES.items() if k != "macros"}


def test_dockerfile_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["dockerfile"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(DOCKERFILE_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(_ACTIVE_FAMILIES.items()))
def test_dockerfile_positive_control_and_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for dockerfile.{family}: {stmt!r}"
    # Req A: Dockerfile `#` comment forms
    # 1. Full-line `#` comment
    assert _hits(family, f"# {stmt}\n") == 0, f"G2 # comment leak for dockerfile.{family}"
    # 2. Indented `#` comment
    assert _hits(family, f"   # {stmt}\n") == 0, f"G2 indented # comment leak for dockerfile.{family}"
    # 3. Inline trailing `#` comment (delta over prefix)
    base_hash = _hits(family, "WORKDIR /app # SENTINEL_NOOP\n")
    assert _hits(family, f"WORKDIR /app # {stmt}\n") <= base_hash, f"G4 inline # leak for dockerfile.{family}"


def test_dockerfile_macros_parser_directive_positive_control():
    """Req C: `# syntax=docker/dockerfile:1` is counted on the raw text (#9556)."""
    assert _hits("macros", DOCKERFILE_FAMILIES["macros"] + "\n") == 1
    assert _hits("macros", "# syntax=docker/dockerfile:1\n# escape=`\nFROM scratch\n") == 2
    assert _hits("macros", "#   SYNTAX = docker/dockerfile:1\nFROM scratch\n") == 1


@pytest.mark.parametrize(
    "src",
    [
        "FROM scratch\n# syntax=docker/dockerfile:1\n",
        "\n# syntax=docker/dockerfile:1\nFROM scratch\n",
        "# just a note\n# syntax=docker/dockerfile:1\nFROM scratch\n",
        "FROM scratch\nRUN <<EOF\n# syntax=docker/dockerfile:1\nEOF\n",
        "# # syntax=docker/dockerfile:1\nFROM scratch\n",
        "# syntaxes=1\nFROM scratch\n",
    ],
)
def test_dockerfile_macros_directive_outside_header_is_not_counted(src: str):
    assert _hits("macros", src) == 0


def test_dockerfile_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all Dockerfile rules."""
    rules = LANGUAGE_DEFINITIONS["dockerfile"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(DOCKERFILE_FAMILIES):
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
    assert leaks == [], f"Dockerfile G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # FROM scratch is an empty base image, not an external import
        ("import", "FROM scratch\n"),
        # USER root is a safety_bypass, not safety
        ("safety", "USER root\n"),
        # USER appuser is safety, not a safety_bypass
        ("safety_bypasses", "USER appuser\n"),
        # Plain WORKDIR is not a branch
        ("branch", "WORKDIR /srv/app\n"),
    ],
)
def test_dockerfile_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
