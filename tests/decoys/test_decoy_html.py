"""SOP-002-v1 specification-grade decoy suite for HTML5 (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 28/28 code-stream keyword families defined in html.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.

Known engine leaks locked with strict xfail:
- https://github.com/squid-protocol/gitgalaxy/issues/9554: Multi-line HTML
  `<!--\\n...\\n-->` comments leak into `code_stream` in Prism.split_streams().
- https://github.com/squid-protocol/gitgalaxy/issues/9556: `html.macros`
  matches `<!--#include ... -->` SSI directives, which Prism.split_streams()
  strips into `comment_stream` before StructuralExtractor runs on `code_stream`.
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
_EXTRACTOR = StructuralExtractor("html", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "html")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 28/28 HTML code-stream families with authentic HTML5 positive controls (Req C).
HTML_FAMILIES: dict[str, str] = {
    "api": '<div id="main-content"></div>',
    "branch": "<details><summary>More</summary></details>",
    "cleanup": "<script>clearTimeout(timerId);</script>",
    "closures": '<template shadowrootmode="open"><p>hi</p></template>',
    "comprehensions": '<li v-for="item in items"></li>',
    "concurrency": '<script async src="app.js"></script>',
    "debug_prints": "<script>console.log(x);</script>",
    "decorators": '<div class="card"></div>',
    "dependency_injection": '<script type="importmap">{}</script>',
    "events": '<button hx-trigger="click">Go</button>',
    "generics": "<slot name='header'></slot>",
    "high_risk_execution": '<iframe srcdoc="<p>x</p>"></iframe>',
    "immutability_locks": '<input type="text" readonly>',
    "import": '<link rel="stylesheet" href="app.css">',
    "io": '<img src="logo.png" alt="logo">',
    "listeners": '<button onclick="run()">Go</button>',
    "macros": '<!--#include virtual="/footer.html" -->',
    "panics_and_aborts": '<button onclick="window.close()">Close</button>',
    "reflection_metaprogramming": '<div style="color:red"></div>',
    "safety": '<input type="text" required>',
    "safety_bypasses": '<a href="javascript:void(0)">click</a>',
    "scientific": "<svg><circle cx='5' cy='5' r='4'/></svg>",
    "ssr_boundaries": "<p>{{ user.name }}</p>",
    "telemetry": '<script src="https://cdn.example.com/gtag.js"></script>',
    "test": '<button data-testid="submit-btn">Save</button>',
    "test_skip": '<div data-skip="true"></div>',
    "thread_sleeps": "<script>setTimeout(fn, 100);</script>",
    "ui_framework": "<strong>Important</strong>",
}

_ACTIVE_FAMILIES = {k: v for k, v in HTML_FAMILIES.items() if k != "macros"}


def test_html_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["html"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(HTML_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(_ACTIVE_FAMILIES.items()))
def test_html_positive_control_and_single_line_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for html.{family}: {stmt!r}"
    # Req A: Single-line, multi-line (non-polyglot), & inline HTML `<!-- ... -->` comments
    assert _hits(family, f"<!-- {stmt} -->\n") == 0, f"G2 <!-- --> comment leak for html.{family}"
    if "<script" not in stmt:
        assert _hits(family, f"<!--\n{stmt}\n-->\n") == 0, f"G3 multi-line <!-- --> leak for html.{family}"
    base_inline = _hits(family, "<p>ok</p> <!-- SENTINEL_NOOP -->\n")
    assert _hits(family, f"<p>ok</p> <!-- {stmt} -->\n") <= base_inline, f"G4 inline <!-- --> leak for html.{family}"


@pytest.mark.xfail(
    strict=True,
    reason="https://github.com/squid-protocol/gitgalaxy/issues/9554",
)
def test_html_multiline_comment_with_script_tag():
    """Req A: Multi-line `<!--\\n<script>...</script>\\n-->` leaks via Prism polyglot splitter."""
    assert _hits("debug_prints", "<!--\n<script>console.log(1);</script>\n-->\n") == 0


@pytest.mark.xfail(
    strict=True,
    reason="https://github.com/squid-protocol/gitgalaxy/issues/9556",
)
def test_html_macros_ssi_directive_positive_control():
    """Req C: `<!--#include ... -->` is stripped into comment_stream by Prism."""
    assert _hits("macros", HTML_FAMILIES["macros"] + "\n") >= 1


@pytest.mark.parametrize(
    "decoy",
    ["my_addEventListener_val", "xv-on:foo", "xonclick=1", "my_addEventListener"],
)
def test_html_listeners_word_boundary_decoys(decoy: str):
    """Req B (#9555): `html.listeners` must not match inside a longer identifier."""
    assert _hits("listeners", decoy + "\n") == 0


@pytest.mark.parametrize(
    "stmt",
    [
        "<script>el.addEventListener('click', fn)</script>",
        '<div v-on:click="go"></div>',
        '<div @click="go"></div>',
        '<button onclick="go()">x</button>',
        '<div hx-trigger="load"></div>',
    ],
)
def test_html_listeners_word_boundary_positive_controls(stmt: str):
    assert _hits("listeners", stmt + "\n") >= 1


def test_html_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all HTML rules."""
    rules = LANGUAGE_DEFINITIONS["html"]["rules"]
    known_xfails: set[tuple[str, str]] = set()
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(HTML_FAMILIES):
        pat = rules[fam]
        for cand in fdr.scrape_candidates(pat.pattern, fam):
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{1,40}$", cand):
                continue
            if (fam, cand) in known_xfails:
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
    assert leaks == [], f"HTML G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain paragraph is not a branch
        ("branch", "<p>Hello world</p>\n"),
        # Safe rel="noopener" link is not a safety_bypass
        ("safety_bypasses", '<a href="https://example.com" target="_blank" rel="noopener">Docs</a>\n'),
        # Plain div is not telemetry
        ("telemetry", "<div>status</div>\n"),
        # Plain script tag without setTimeout/setInterval is not thread_sleeps
        ("thread_sleeps", "<script>const x = 1;</script>\n"),
    ],
)
def test_html_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
