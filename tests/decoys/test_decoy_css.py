"""SOP-002-v1 specification-grade decoy suite for CSS3 (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 19/19 code-stream keyword families defined in css.py through the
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
_EXTRACTOR = StructuralExtractor("css", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "css")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 20/20 CSS code-stream families with authentic CSS3 positive controls (Req C).
CSS_FAMILIES: dict[str, str] = {
    "api": ":root { --brand-color: #0055ff; }",
    "branch": "@media (min-width: 600px) { .card { width: 50%; } }",
    "events": "@scroll-timeline page-scroll { source: auto; }",
    "globals": "body { margin: 0; }",
    "high_risk_execution": ".legacy { width: expression(document.body.clientWidth); }",
    "immutability_locks": ".alert { color: red !important; }",
    "import": '@import url("theme.css");',
    "io": ".hero { background-image: url('/img/hero.png'); }",
    "listeners": ".box { animation-timeline: scroll(); }",
    "macros": "@mixin center { margin: auto; }",
    "panics_and_aborts": ".reset { all: unset; }",
    "reflection_metaprogramming": ".a { & & { color: red; } }",
    "safety": ".box { width: clamp(16rem, 50vw, 48rem); }",
    "safety_bypasses": "* { box-sizing: border-box; }",
    "scientific": ".wave { transform: rotate(sin(45deg)); }",
    "test": '[data-testid="hero"] { color: blue; }',
    "test_skip": "[data-skip] { opacity: 0.5; }",
    "thread_sleeps": ".fade { transition-delay: 200ms; }",
    "ui_framework": ".row { display: flex; gap: 1rem; }",
}


def test_css_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["css"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(CSS_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(CSS_FAMILIES.items()))
def test_css_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for css.{family}: {stmt!r}"
    # Req A: All CSS Syntax Level 3 `/* ... */` comment forms
    # 1. Single-line `/* ... */` block comment
    assert _hits(family, f"/* {stmt} */\n") == 0, f"G2 /* */ comment leak for css.{family}"
    # 2. Multi-line `/*\n ... \n*/` block comment
    assert _hits(family, f"/*\n{stmt}\n*/\n") == 0, f"G3 multi-line /* */ leak for css.{family}"
    # 3. Inline `/* ... */` block comment (delta over prefix)
    base_blk = _hits(family, ".noop { color: black; } /* SENTINEL_NOOP */\n")
    assert _hits(family, f".noop {{ color: black; }} /* {stmt} */\n") <= base_blk, (
        f"G4 inline /* */ leak for css.{family}"
    )
    # 4. String-to-comment boundary
    base_sc = _hits(family, '.noop { content: "http://x"; } /* SENTINEL_NOOP */\n')
    assert _hits(family, f'.noop {{ content: "http://x"; }} /* {stmt} */\n') <= base_sc, (
        f"G6b string-comment leak for css.{family}"
    )


def test_css_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all CSS rules."""
    rules = LANGUAGE_DEFINITIONS["css"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(CSS_FAMILIES):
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
    assert leaks == [], f"CSS G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain class rule is not a branch
        ("branch", ".card { color: #333; }\n"),
        # Plain class rule is not globals
        ("globals", ".card { margin: 0; }\n"),
        # Data URI url() is excluded from external io
        ("io", ".icon { background-image: url('data:image/png;base64,AAAA'); }\n"),
        # Plain transition-duration is not thread_sleeps (delay)
        ("thread_sleeps", ".fade { transition-duration: 200ms; }\n"),
    ],
)
def test_css_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0


@pytest.mark.parametrize(
    ("src", "hits"),
    [
        ("@mixin center { margin: auto; }", 1),
        ("  @mixin theme($color, $size: 1px) {", 1),
        (".a { @mixin b { color: red; } }", 1),
        ("=center\n  margin: auto\n", 1),
        ("=theme($color)\n  color: $color\n", 1),
        ("@mixin a { x: y; } @mixin b { x: y; }", 2),
        (".a { @include center; }", 0),
        (".a::after { content: 'use @mixin here'; }", 0),
        ("@mixins-list { }", 0),
        ("$total: $a\n== 2\n", 0),
        ("@media print { .a { color: red; } }", 0),
    ],
)
def test_css_macros_sass_mixin_definitions_12600(src: str, hits: int):
    # #12600: a Sass mixin definition (SCSS `@mixin`, indented-syntax `=name`), never its `@include`.
    assert len(LANGUAGE_DEFINITIONS["css"]["rules"]["macros"].findall(src)) == hits
