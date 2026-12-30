"""html strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# ==============================================================================
# HTML: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #587, part of epic #518)
# ==============================================================================
# NOTE: html is currently tagged `lexical_family: "line_exclusive"`, which is
# wrong (it should be `block_exclusive`) -- filed separately as issue #733,
# not fixed here. Confirmed empirically that <!-- --> comments are NEVER
# stripped from code_stream for html today; the whole raw file (comments
# included) is what every rule below actually scans in a real run. Tests here
# are written against that real behavior, not an idealized stripped-comment
# one -- e.g. dead_code/macros search for the literal "<!--" prefix directly,
# which only works because comments survive unstripped.
HTML_RULES = LANGUAGE_DEFINITIONS["html"]["rules"]

_HTML_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    ("branch", '<div v-if="cond">', '<div class="x">'),
    ("args", '<input data-foo="bar">', '<input type="text">'),
    ("structural_boundaries", "<div>", "<not-a-real-boundary-tag>"),
    ("func_start", "<script>", "<div>"),
    ("class_start", "<form>", "<div>"),
    ("safety", "<input required>", '<input type="text">'),
    ("safety_bypasses", '<a href="javascript:alert(1)">', '<a href="https://example.com">'),
    ("high_risk_execution", '<iframe srcdoc="<script>eval(1)</script>">', '<iframe src="x.html">'),
    ("io", '<script src="app.js">', "<div>plain text</div>"),
    ("api", 'id="main"', "<div>"),
    ("dead_code", '<!-- <div class="old"></div> -->', "<div>live content</div>"),
    ("doc", "<title>Page Title</title>", "<div>Page Title</div>"),
    ("test", 'data-testid="submit-btn"', 'id="submit-btn"'),
    ("concurrency", "<script async>", "<script>"),
    ("ui_framework", "<strong>bold</strong>", "<div>plain</div>"),
    ("decorators", '<div hx-get="/x">', "<div hidden>"),
    ("comprehensions", 'v-for="item in items"', "<div>"),
    ("scientific", "<svg></svg>", "<div></div>"),
    ("reflection_metaprogramming", '<b onclick="doThing()">', "<div>"),
    ("import", '<script type="module">', "<script>"),
    ("ownership", '<meta name="author" content="Jane Doe">', '<meta name="viewport">'),
    ("high_risk_execution", '<iframe srcdoc="<p>fallback</p>">', "<div>plain content</div>"),
    ("planned_debt", "<!-- TODO: fix this -->", "<!-- done -->"),
    ("fragile_debt", "<!-- HACK: workaround -->", "<!-- clean -->"),
    ("spec_exposure", "<!-- [SPEC-123] compliance tag -->", "<!-- just a note -->"),
    ("ssr_boundaries", "<%= value %>", "<div></div>"),
    ("events", 'hx-trigger="click"', "<div></div>"),
    ("dependency_injection", '<script type="importmap">', "<script>"),
    ("macros", '<!--#include file="header.html" -->', "<!-- regular comment -->"),
    ("telemetry", '<script src="https://www.google-analytics.com/analytics.js">', '<script src="app.js">'),
    ("debug_prints", "console.log('debug')", "logger.info('ok')"),
    ("panics_and_aborts", "window.close()", "window.open()"),
    ("thread_sleeps", "setTimeout(fn, 1000)", "requestAnimationFrame(fn)"),
    ("immutability_locks", "<input readonly>", "<input>"),
    ("cleanup", "clearTimeout(t)", "setTimeout(fn, 0)"),
    # encapsulation is None since #2766 -- DOM isolation is not name visibility.
    ("listeners", "addEventListener('click', fn)", "<div>no listener here</div>"),
    ("test_skip", "data-skip", "data-run"),
]


@pytest.mark.parametrize("signature,positive,negative", _HTML_SIMPLE_CASES)
def test_html_signature_positive_and_negative(signature, positive, negative):
    pattern = HTML_RULES[signature]
    assert pattern is not None, f"html's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"html {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"html {signature!r} incorrectly matched an excluded case: {negative!r}"


def test_html_dependency_capture_extracts_src_and_href():
    pattern = HTML_RULES["_dependency_capture"]
    m = pattern.search('<script src="app.js"></script>')
    assert m and m.group(1) == "app.js"
    m2 = pattern.search('<link href="styles.css">')
    assert m2 and m2.group(1) == "styles.css"


def test_html_func_start_and_class_start_no_capture_group_expected():
    # func_start/class_start don't capture a name in html (unlike many
    # languages) -- they anchor on the tag keyword itself. Confirm the match
    # span is the tag, and that they don't collide with each other.
    func_start = HTML_RULES["func_start"]
    class_start = HTML_RULES["class_start"]
    assert func_start.search("<script>")
    assert not class_start.search("<script>"), "func_start's <script>/<style> incorrectly matched by class_start"
    assert class_start.search("<form>")
    assert not func_start.search("<form>"), "class_start's tags incorrectly matched by func_start"


def test_html_star_ngif_leading_boundary_regression():
    """
    Regression test for a real bug: `branch`'s `*ngIf` (Angular's structural
    directive) was inside the shared `\\b(...)"[^"]*"` group. `*` is a
    non-word character always preceded by whitespace in real markup
    (`<div *ngIf="cond">`) -- a `\\b` between two non-word characters can
    never fire, so `*ngIf` never matched at all. Same shape confirmed
    separately for `comprehensions`' `*ngFor` below.
    """
    old_pattern = re.compile(
        r'<(?:details|summary|noscript)\b|\b(?:v-if|ng-if|\*ngIf|x-if|hx-swap)="[^"]*"'
        r"|\{%\s*(?:if|elif|else|endif)\s*[^%]*%\}|\{\{#if\s+[^}]+\}\}",
        re.I,
    )
    realistic = '<div *ngIf="cond">'
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    branch = HTML_RULES["branch"]
    assert branch.search(realistic), "*ngIf still didn't match"
    assert branch.search('<div v-if="cond">'), "v-if form regressed"


def test_html_star_ngfor_leading_boundary_regression():
    old_pattern = re.compile(
        r'\b(?:v-for|ng-repeat|\*ngFor|x-for)="[^"]*"|\{%\s*for\b[^%]*%\}|\{\{#each\b[^}]*\}\}',
        re.I,
    )
    realistic = '<li *ngFor="let item of items">'
    assert not old_pattern.search(realistic), "sanity check: bug must reproduce against the old pattern"

    comprehensions = HTML_RULES["comprehensions"]
    assert comprehensions.search(realistic), "*ngFor still didn't match"
    assert comprehensions.search('<li v-for="item in items">'), "v-for form regressed"


def test_html_safety_quoted_attribute_trailing_boundary_regression():
    """
    Regression test for a real bug: `pattern="..."`, `sandbox="..."`,
    `rel="noopener..."`, and `integrity="..."` were all inside the shared
    `\\b(...)\\b` group. Each ends on a literal `"`, and the character
    immediately following a closing attribute quote (space or `>`) is also
    non-word -- `\\b` between two non-word characters can never fire, so
    none of the four quote-terminated alternatives ever matched; only the
    bare-word alternatives (required/readonly/disabled) worked.
    """
    old_pattern = re.compile(
        r'\b(?:required|readonly|disabled|pattern="[^"]*"|sandbox="[^"]*"|rel="noopener(?: noreferrer)?"'
        r'|integrity="[^"]*")\b|<meta\s+http-equiv="Content-Security-Policy"',
        re.I,
    )
    for snippet in (
        '<input pattern="[0-9]+">',
        '<iframe sandbox="allow-scripts">',
        '<a rel="noopener">',
        '<script integrity="sha384-abc">',
    ):
        assert not old_pattern.search(snippet), f"sanity check: bug must reproduce for {snippet!r}"

    safety = HTML_RULES["safety"]
    assert safety.search('<input pattern="[0-9]+">'), "pattern=... still didn't match"
    assert safety.search('<iframe sandbox="allow-scripts">'), "sandbox=... still didn't match"
    assert safety.search('<a rel="noopener">'), "rel=noopener still didn't match"
    assert safety.search('<a rel="noopener noreferrer">'), "rel=noopener noreferrer still didn't match"
    assert safety.search('<script integrity="sha384-abc">'), "integrity=... still didn't match"
    assert safety.search("<input required>"), "bare-word required regressed"
    assert not safety.search('<input type="text">'), "unrelated attribute incorrectly matched"


def test_html_concurrency_quoted_attribute_trailing_boundary_regression():
    """
    Same shared-`\\b`-after-quote trap as safety, in `concurrency`.
    `decoding="async"` happened to still match under the old pattern (a
    coincidental self-heal: "async" is also a standalone earlier
    alternative, and it appears as the *value* of decoding= too) -- but
    `loading="lazy"` and `fetchpriority="high"/"low"` have no such rescue and
    never matched at all.
    """
    old_pattern = re.compile(
        r'\b(?:async|defer|loading="lazy"|fetchpriority="(?:high|low)"|decoding="async")\b'
        r'|<link\s+rel="(?:preload|prefetch|preconnect|modulepreload|prerender)"',
        re.I,
    )
    assert not old_pattern.search('<img loading="lazy">'), "sanity check: bug must reproduce for loading=lazy"
    assert not old_pattern.search('<img fetchpriority="high">'), "sanity check: bug must reproduce for fetchpriority"
    assert old_pattern.search('<img decoding="async">'), "sanity check: decoding=async self-heals on old pattern too"

    concurrency = HTML_RULES["concurrency"]
    assert concurrency.search('<img loading="lazy">'), "loading=lazy still didn't match"
    assert concurrency.search('<img fetchpriority="high">'), "fetchpriority=high still didn't match"
    assert concurrency.search('<img fetchpriority="low">'), "fetchpriority=low still didn't match"
    assert concurrency.search("<script async>"), "bare-word async regressed"
    assert concurrency.search("<script defer>"), "bare-word defer regressed"


def test_html_decorators_counts_directives_not_ordinary_attributes():
    """#12132: a framework directive annotates its element; `hidden`, `class=` and `style=` are the element's own content."""
    decorators = HTML_RULES["decorators"]
    for src in ('<div hx-get="/x">', "<div x-show='open'>", '<div v-model="a">', '<div data-hx-post="/x">'):
        assert decorators.search(src), src
    for src in (
        "<div hidden>",
        '<div hidden="until-found">',
        "<div inert>",
        '<div class="x">',
        '<p lang="en" style="a:b">',
    ):
        assert not decorators.search(src), src


def test_html_dependency_injection_trailing_boundary_regression():
    """
    Regression test for a real bug: `<script\\s+type="importmap"\\b` had a
    trailing `\\b` right after the closing `"`. The character following a
    closing attribute quote (space or `>`) is non-word, same as `"` itself
    -- `\\b` between two non-word characters can never fire, so this rule
    never matched at all, regardless of input.
    """
    old_pattern = re.compile(r'<script\s+type="importmap"\b', re.I)
    assert not old_pattern.search('<script type="importmap">'), "sanity check: bug must reproduce"
    assert not old_pattern.search('<script type="importmap" src="x">'), "sanity check: bug must reproduce"

    dependency_injection = HTML_RULES["dependency_injection"]
    assert dependency_injection.search('<script type="importmap">'), "closing > form still didn't match"
    assert dependency_injection.search('<script type="importmap" src="x">'), (
        "trailing-attribute form still didn't match"
    )


def test_html_reflection_metaprogramming_style_semicolon_regression():
    """
    Regression test for a real bug: `style="[^"]*;"` required a literal
    trailing semicolon immediately before the closing quote. CSS allows
    omitting the last declaration's semicolon, and most real inline styles
    don't carry one -- neither a single declaration nor a multi-declaration
    style with no trailing `;` matched under the old pattern.
    """
    old_pattern = re.compile(r'style="[^"]*;"|\bon[a-z]+="[^"]*"', re.I)
    assert not old_pattern.search('<div style="color:red">'), "sanity check: bug must reproduce (no trailing ;)"
    assert not old_pattern.search('<div style="color:red;font-size:12px">'), (
        "sanity check: bug must reproduce (multi-declaration, no trailing ;)"
    )
    assert old_pattern.search('<div style="color:red;">'), "sanity check: trailing-; form already worked"

    reflection = HTML_RULES["reflection_metaprogramming"]
    assert reflection.search('<div style="color:red">'), "no-trailing-semicolon style still didn't match"
    assert reflection.search('<div style="color:red;font-size:12px">'), (
        "multi-declaration no-trailing-semicolon style still didn't match"
    )
    assert reflection.search('<div style="color:red;">'), "trailing-semicolon form regressed"
    assert reflection.search('<div onclick="doThing()">'), "on* event handler form regressed"


def test_html_immutability_locks_aria_disabled_trailing_boundary_regression():
    """
    Same shared-`\\b`-after-quote trap as safety/concurrency, in
    `immutability_locks`. `aria-disabled="true"` happened to still match
    under the old pattern via an accidental self-heal ("disabled" is a
    substring of "aria-disabled", and the bare `disabled` alternative's own
    `\\b` fires correctly on that embedded substring) -- meaning it matched
    regardless of whether the value was "true" or "false", which was never
    the intent. Pulled the alternative out so the match is for the right
    reason and confirm it still fires.
    """
    old_pattern = re.compile(r'\b(?:readonly|disabled|inert|aria-disabled="true")\b', re.I)
    assert old_pattern.search('<button aria-disabled="true">'), (
        "sanity check: old pattern self-heals via the embedded 'disabled' substring"
    )

    immutability_locks = HTML_RULES["immutability_locks"]
    # #2772: disabled/inert/aria-disabled gate INTERACTIVITY, not data -- the
    # aria-disabled alternative is retired outright; readonly (locks the field
    # value) is the one html data-lock form and must keep matching.
    assert not immutability_locks.search('<button aria-disabled="true">')
    assert not immutability_locks.search('<button disabled="disabled">')
    assert immutability_locks.search("<input readonly>"), "bare-word readonly regressed"


def test_html_func_start_vs_macros_no_false_collision():
    """
    Known ambiguity pattern from the issue template (a run of macro/
    preprocessor-shaped lines fooling func_start, as seen in C++). html's
    func_start is scoped to `<script`/`<style` tags only; macros maps to
    SSI directive comments (`<!--#include ...-->`) -- structurally distinct
    token shapes (`<script`/`<style` vs `<!--#`), no realistic overlap.
    """
    func_start = HTML_RULES["func_start"]
    macros = HTML_RULES["macros"]

    ssi_directive = '<!--#include file="header.html" -->'
    assert macros.search(ssi_directive)
    assert not func_start.search(ssi_directive)

    script_tag = "<script>"
    assert func_start.search(script_tag)
    assert not macros.search(script_tag)


def test_html_dead_code_and_macros_rely_on_unstripped_comments():
    """
    Documents the interaction with issue #733 (html's lexical_family is
    mistagged, so <!-- --> comments are never actually stripped from
    code_stream -- confirmed via direct Prism.split_streams() execution).
    dead_code and macros both search for the literal "<!--" prefix directly
    against raw text, which is why they still function correctly today
    despite that pipeline bug -- they were evidently authored already
    assuming comments survive unstripped, not against an idealized
    stripped-comment code_stream. This test exists to make that dependency
    explicit rather than leaving it implicit.
    """
    dead_code = HTML_RULES["dead_code"]
    assert dead_code.search('<!-- <div class="old-widget"></div> -->')
    assert dead_code.search("<!--<script>legacy()</script>-->")
    assert not dead_code.search("<div>this is live, uncommented code</div>")

    macros = HTML_RULES["macros"]
    assert macros.search('<!--#include file="header.html" -->')
    assert not macros.search("<!-- a normal, non-SSI comment -->")


def test_html_lexical_family_no_block_terminator_state_to_confuse():
    """
    Lexical-family audit (Rule per how_to_add_a_language.md): none of
    html's rules track open/close comment-block state themselves -- every
    keyword-presence rule matches via flat scanning. Confirms a stray
    closing `-->` with no matching opener doesn't fool any rule into a
    false structural match.
    """
    branch = HTML_RULES["branch"]
    stray_close = 'some text --> <div v-if="cond">'
    assert branch.search(stray_close), "branch should still see v-if regardless of the stray --> before it"


def test_html_redos_immunity_sweep():
    """
    ReDoS immunity sweep across html's unbounded-quantifier rules (mostly
    `[^"]*"`-delimited attribute values, each a single quantifier bounded
    by its own closing delimiter with no adjacent overlapping-charset
    quantifier to backtrack against). Verified via a systematic scaling
    sweep before writing this test (payload shapes: unterminated quotes,
    parens, angle brackets, template braces, hyphen-chains, dotted calls,
    at n=2000/8000/32000) -- nothing in html's rules exceeded 0.5s at
    n=32000 against any shape, confirming linear behavior throughout. This
    test locks that in with assert_redos_immune's subprocess-kill timeout.
    """
    assert_redos_immune(HTML_RULES["args"], '<input data-foo="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["safety"], '<input pattern="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["io"], 'src="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["api"], 'id="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["ui_framework"], 'class="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["decorators"], 'hx-foo="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["comprehensions"], "{% for " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["scientific"], 'd="' + "M" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["reflection_metaprogramming"], 'style="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["ssr_boundaries"], "{{ " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["events"], '@click="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["spec_exposure"], "[SPEC-123 " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["class_start"], "<" + ("a-" * 20000), timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["_dependency_capture"], "<script " + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["high_risk_execution"], '<iframe srcdoc="' + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["high_risk_execution"], "<iframe srcdoc='" + "a" * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert HTML_RULES["args"].search('<input data-foo="bar">')
    assert HTML_RULES["safety"].search("<input required>")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# Issue #735: html attribute-value rules assumed double-quoted attributes only
# ==============================================================================


_HTML_SINGLE_QUOTE_TARGETS = [
    # (rule_name, single-quoted snippet, double-quoted snippet)
    ("branch", "<div v-if='cond'>", '<div v-if="cond">'),
    ("args", "<input data-foo='bar'>", '<input data-foo="bar">'),
    ("safety", "<input pattern='[0-9]+'>", '<input pattern="[0-9]+">'),
    ("safety_bypasses", "<a target='_blank'>", '<a target="_blank">'),
    ("io", "<img src='x.png'>", '<img src="x.png">'),
    ("high_risk_execution", "<iframe srcdoc='<p>x</p>'>", '<iframe srcdoc="<p>x</p>">'),
    ("api", "<div id='main'>", '<div id="main">'),
    ("doc", "<meta name='description' content='hi'>", '<meta name="description" content="hi">'),
    ("concurrency", "<img loading='lazy'>", '<img loading="lazy">'),
    ("ui_framework", "<div class='flex'>", '<div class="flex">'),
    ("decorators", "<div hx-get='/x'>", '<div hx-get="/x">'),
    ("reflection_metaprogramming", "<div style='color:red'>", '<div style="color:red">'),
    ("import", "<script type='module'>", '<script type="module">'),
    ("ownership", "<meta name='author' content='Jane Doe'>", '<meta name="author" content="Jane Doe">'),
    ("ssr_boundaries", "<div data-reactroot='true'>", '<div data-reactroot="true">'),
    ("events", "<div hx-trigger='click'>", '<div hx-trigger="click">'),
    ("dependency_injection", "<script type='importmap'>", '<script type="importmap">'),
    ("telemetry", "<script src='gtag.js'>", '<script src="gtag.js">'),
    # immutability_locks: aria-disabled retired by #2772 (interactivity, not data).
    ("comprehensions", "<li v-for='x in y'>", '<li v-for="x in y">'),
]

# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# Issue #735: html attribute-value rules assumed double-quoted attributes only
# ==============================================================================


@pytest.mark.parametrize("signature,single_quoted,double_quoted", _HTML_SINGLE_QUOTE_TARGETS)
def test_html_single_quoted_attribute_values_regression(signature, single_quoted, double_quoted):
    """
    Regression test for issue #735: every one of these 20 rules originally
    hard-coded a literal `"..."` delimiter around attribute values
    (`"[^"]*"`). Real-world markup legally uses single quotes for attribute
    values (`<div class='flex'>`) just as often, and none of these rules
    recognized that form at all. Fixed by widening each to the
    `["'][^"']*["']` idiom already used elsewhere in this file
    (`_dependency_capture`) -- a quote-character-class for the delimiters
    plus a content class excluding both quote characters, rather than an
    alternation -- so there's no added unbounded quantifier and thus no new
    ReDoS surface.
    """
    pattern = HTML_RULES[signature]
    assert pattern is not None, f"html's {signature!r} rule is unexpectedly None"
    assert pattern.search(single_quoted), f"html {signature!r} still didn't match the single-quoted form"
    assert pattern.search(double_quoted), f"html {signature!r} regressed on the double-quoted form"


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# Issue #735: html attribute-value rules assumed double-quoted attributes only
# ==============================================================================


def test_html_single_quote_bug_reproduces_on_old_double_quote_only_patterns():
    """
    Sanity check that the bug fixed above was real: reconstruct two of the
    original double-quote-only patterns and confirm they genuinely failed
    to match single-quoted markup before the fix.
    """
    old_branch = re.compile(
        r'<(?:details|summary|noscript)\b|\b(?:v-if|ng-if|x-if|hx-swap)="[^"]*"'
        r'|\*ngIf="[^"]*"|\{%\s*(?:if|elif|else|endif)\s*[^%]*%\}|\{\{#if\s+[^}]+\}\}',
        re.I,
    )
    assert not old_branch.search("<div v-if='cond'>"), "sanity check: bug must reproduce on old branch pattern"

    old_ui_framework = re.compile(
        r"<(?:b|i|u|strong|em|mark|small|del|ins|sub|sup)\b"
        r'|\bclass="[^"]*(?:flex|grid|absolute|relative|block|inline-block|container|row|col-[0-9]+'
        r'|justify-center|items-center|w-full|h-full)[^"]*"',
        re.I,
    )
    assert not old_ui_framework.search("<div class='flex'>"), (
        "sanity check: bug must reproduce on old ui_framework pattern"
    )

    branch = HTML_RULES["branch"]
    ui_framework = HTML_RULES["ui_framework"]
    assert branch.search("<div v-if='cond'>")
    assert ui_framework.search("<div class='flex'>")


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# Issue #735: html attribute-value rules assumed double-quoted attributes only
# ==============================================================================


def test_html_ownership_single_quoted_capture_group_preserved():
    """
    `ownership` is the one rule in this sweep with a capture group
    (`content="..."` captured via `([^"]+)`). Confirm the fix preserved a
    single group (not duplicated per quote style) and that it captures
    correctly under both quote forms.
    """
    ownership = HTML_RULES["ownership"]
    m_double = ownership.search('<meta name="author" content="Jane Doe">')
    m_single = ownership.search("<meta name='author' content='Jane Doe'>")
    assert m_double and m_double.group(m_double.lastindex) == "Jane Doe"
    assert m_single and m_single.group(m_single.lastindex) == "Jane Doe"


# NOTE: this test was originally grouped under a shared "cross-language sweep"
# section in tests/core_engine/test_language_standards_strict.py (before that file
# was split into tests/extraction/languages/, one file per language) alongside
# equivalent regressions for several other languages, all fixing the same bug
# *shape* found by one systematic sweep. Shared context below, duplicated into
# every language file that sweep touched -- see git history for the original,
# single copy.
# ==============================================================================
# Issue #735: html attribute-value rules assumed double-quoted attributes only
# ==============================================================================


def test_html_single_quote_fix_does_not_introduce_redos():
    """
    Widening `[^"]*` to `[^"']*` adds one more excluded character to an
    existing single quantifier -- it doesn't add a quantifier or change the
    adjacency shape, so ReDoS immunity should be unaffected. Confirmed via a
    scaling sweep (n=2000/4000/8000, unterminated single-quoted payloads)
    before writing this test: linear growth throughout, same as the
    double-quote form already covered by test_html_redos_immunity_sweep.
    """
    assert_redos_immune(HTML_RULES["ui_framework"], "<div class='" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["args"], "<input data-foo='" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["telemetry"], "<script src='" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(HTML_RULES["ownership"], "<meta name='author' content='" + "a" * 100000, timeout_sec=3.0)


_HTML_ADVERSARIAL_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    # Quotes containing opposite quotes (Issue: regex used `[\"\'][^\"\']*[\"\']` which stopped at the first nested quote)
    ("branch", "<div v-if=\"a > 'b'\">", '<div class="x">'),
    ("branch", "<div v-if='a > \"b\"'>", '<div class="x">'),
    ("ui_framework", "<div class=\"flex w-full 'dark'\">", '<div class="x">'),
    ("ui_framework", "<div class='flex w-full \"dark\"'>", '<div class="x">'),
    ("safety", '<input pattern="[A-Z\'a-z]+">', '<input type="text">'),
    ("safety", "<input pattern='[A-Z\"a-z]+'>", '<input type="text">'),
    ("io", "<a href=\"javascript:alert('hello')\">", "<div>plain text</div>"),
    # srcdoc quotes containing the opposite quote character
    ("high_risk_execution", "<iframe srcdoc=\"<p>a > 'b'</p>\">", '<iframe src="x.html">'),
    # Web components / hyphenated tags avoiding false matches (Issue: `\\b` matched the hyphen in `<div-custom>`)
    ("structural_boundaries", "<div>", "<div-custom>"),
    ("ui_framework", "<b>", "<b-button>"),
    ("io", "<a>", "<a-link>"),
    ("api", "<slot>", "<slot-custom>"),
    ("dead_code", "<!-- <div> -->", "<!-- <div-custom> -->"),
    ("scientific", "<math>", "<math-custom>"),
    ("_dependency_capture", '<script src="a.js"></script>', '<script-custom src="a.js"></script>'),
    # Spaces before the `>`
    ("func_start", "<script >", "<div>"),
    ("class_start", "<form >", "<div>"),
]


@pytest.mark.parametrize("signature,positive,negative", _HTML_ADVERSARIAL_CASES)
def test_html_signature_adversarial(signature, positive, negative):
    pattern = HTML_RULES[signature]
    assert pattern is not None, f"html's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"html {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), f"html {signature!r} incorrectly matched an excluded case: {negative!r}"


_HTML_DEEP_CASES = [
    # --- branch ---
    ("branch", "<div v-if=\"a > 'b'\">", None),
    ("branch", "<div v-if='a > \"b\"'>", None),
    ("branch", "<details open>", "<details-custom>"),
    ("branch", "<summary\nclass='x'>", "<summary-panel>"),
    ("branch", "{% if x > 0 %}", "{% include x %}"),
    ("branch", "{{#if x}}", "{{x}}"),
    # --- args ---
    ("args", "<input data-custom='123'>", "<input type='text'>"),
    ("args", '<input aria-hidden="true">', "<input id='hidden'>"),
    ("args", "<input data-foo=bar>", "<input data>"),  # unquoted value
    ("args", "<input\nname='email'>", "<input class='email'>"),
    ("args", '<label for="email">', '<label class="email">'),
    ("args", '<input placeholder="x y z">', '<input class="x y z">'),
    # --- func_start ---
    ("func_start", "<script>", "<script-custom>"),
    ("func_start", "<style>", "<style-custom>"),
    ("func_start", "<script\ntype='module'>", "<div>"),
    ("func_start", "<style\nscoped>", "<div>"),
    ("func_start", "<script/>", "<div>"),
    ("func_start", "<style >", "<div>"),
    # --- class_start ---
    ("class_start", "<form>", "<div>"),
    ("class_start", "<svg>", "<div>"),
    ("class_start", "<my-custom-element>", "<my_custom_element>"),  # Web components require a hyphen
    ("class_start", "<template\n>", "<div>"),
    ("class_start", "<picture>", "<div>"),
    ("class_start", "<dialog open>", "<div>"),
    # --- structural_boundaries ---
    ("structural_boundaries", "<div>", "<div-custom>"),
    ("structural_boundaries", "<main>", "<main-container>"),
    ("structural_boundaries", "<article>", "<article-body>"),
    ("structural_boundaries", "<h1\nclass='title'>", "<h10>"),
    ("structural_boundaries", "<section>", "<section-header>"),
    ("structural_boundaries", "<header>", "<header-nav>"),
]


@pytest.mark.parametrize("signature,positive,negative", _HTML_DEEP_CASES)
def test_html_signature_deep(signature, positive, negative):
    pattern = HTML_RULES[signature]
    assert pattern is not None, f"html's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"html {signature!r} failed to match deep positive case: {positive!r}"
    if negative is not None:
        assert not pattern.search(negative), f"html {signature!r} incorrectly matched deep negative case: {negative!r}"


def test_html_ambiguity_doc_vs_ownership_author_no_collision():
    """
    BUG FIX (#2659): `meta name="author"` is exclusively an `ownership` trait. Including it
    in `doc` caused double-counting on standard authorship headers.
    """
    header = '<meta name="author" content="Jane Doe">'
    assert not HTML_RULES["doc"].search(header)
    m = HTML_RULES["ownership"].search(header)
    assert m and m.group(1) == "Jane Doe"


# ==============================================================================
# Issue #2645: srcdoc embeds a full inline document (incl. <script>) as a string
# attribute value -- invisible to every structural signal (io's attribute list
# omits it; HANDSHAKE_REGISTRY's script-tag trigger requires line-start, never
# true for a token inside a quoted attribute value). Filled high_risk_execution
# (previously None) to close the gap.
# ==============================================================================


def test_html_high_risk_execution_srcdoc_issue_2645():
    """
    The exact repro from the issue: a file consisting entirely of
    `<iframe srcdoc="<script>eval(1)</script>">` must now score
    `high_risk_execution`, and an ordinary `src=`-only iframe (no embedded
    document) must not.
    """
    high_risk_execution = HTML_RULES["high_risk_execution"]
    assert high_risk_execution.search('<iframe srcdoc="<script>eval(1)</script>">'), (
        "srcdoc with an embedded <script> still didn't score high_risk_execution"
    )
    assert not high_risk_execution.search('<iframe src="x.html">'), (
        "a plain src=-only iframe (no srcdoc) incorrectly scored high_risk_execution"
    )


def test_html_high_risk_execution_srcdoc_matches_on_attribute_presence_alone():
    """
    The rule matches presence of the `srcdoc` attribute itself, not specifically
    dangerous content inside it -- same "the primitive itself is the risk"
    philosophy other languages apply to bare `eval`/`exec` calls regardless of
    their arguments. A srcdoc with entirely inert content (no nested tags, no
    script) must still match; detecting script content specifically would
    require actually parsing the embedded document, which is out of scope.
    """
    high_risk_execution = HTML_RULES["high_risk_execution"]
    assert high_risk_execution.search('<iframe srcdoc="plain text, no markup at all"></iframe>')
    assert high_risk_execution.search("<iframe srcdoc='plain text, no markup at all'></iframe>")


def test_html_high_risk_execution_srcdoc_no_overlap_with_io_attribute_list():
    """
    Confirms the issue's root-cause claim directly against the live `io` rule:
    `io`'s `src|href|action|poster|data` attribute alternation requires the
    token to end right at `=` -- `srcdoc=` (the extra `doc` before the `=`)
    never satisfies any alternative, so `io` cannot accidentally already be
    covering this before the dedicated rule existed. Isolated to a bare
    `srcdoc=` attribute with no enclosing `<iframe` tag, so a positive `io`
    match here could only come from the attribute alternation itself.
    """
    io = HTML_RULES["io"]
    assert not io.search('srcdoc="<p>x</p>"'), "io's attribute alternation unexpectedly matched a bare srcdoc="


def test_html_srcdoc_iframe_is_not_io_but_is_high_risk_execution():
    """
    An `<iframe srcdoc="...">` fetches NOTHING: the document is inline, and
    per the HTML spec `srcdoc` overrides `src` when both are present. So it
    is not an I/O boundary, and `io`'s bare-tag alternative must not claim
    it -- only `high_risk_execution` (the srcdoc attribute) should fire.

    This deliberately supersedes an earlier framing of the overlap as an
    intentional double-classification by analogy with yaml's `curl ... |
    bash`. The analogy does not hold: there the curl really does fetch, so
    both signals are true at once. Here the frame performs no I/O at all.

    Concretely, it is also what lets the control corpus plant srcdoc: with
    io claiming the tag, planting `high_risk_execution` would have pushed
    html's io off its planted 3, trading one out-of-band cell for another.
    """
    inline = '<iframe srcdoc="fallback text"></iframe>'
    assert not HTML_RULES["io"].search(inline), "a srcdoc-only iframe fetches nothing and must not count as io"
    assert HTML_RULES["high_risk_execution"].search(inline), "high_risk_execution should see srcdoc="

    # A real fetch is unaffected: the tag AND the src= attribute both count.
    fetching = '<iframe src="child.html"></iframe>'
    assert len(HTML_RULES["io"].findall(fetching)) == 2
    assert not HTML_RULES["high_risk_execution"].search(fetching)

    # srcdoc wins over src per spec, so the tag is excluded -- but an explicit
    # src= attribute is still its own io surface and keeps counting.
    both = '<iframe src="child.html" srcdoc="inline"></iframe>'
    assert len(HTML_RULES["io"].findall(both)) == 1
    assert HTML_RULES["high_risk_execution"].search(both)


# ==============================================================================
# Issue #12571: an attribute counts only inside an open tag, not in page text
# ==============================================================================
_ATTRIBUTE_ARMS_12571 = [
    # (rule, attribute): the text around it must hold nothing else the rule counts
    ("high_risk_execution", 'srcdoc="withheld"'),
    ("high_risk_execution", "srcdoc='withheld'"),
    *[("io", f'{name}="a.png"') for name in ("src", "href", "action", "poster", "data")],
    ("safety", 'onerror="go()"'),
    ("safety_bypasses", 'href="javascript:go()"'),
    ("safety_bypasses", 'onclick="eval(x)"'),
    ("reflection_metaprogramming", 'onclick="go()"'),
    ("listeners", 'onclick="go()"'),
]


def _html_equations(src: str) -> dict:
    from gitgalaxy.core.detector import StructuralExtractor
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(src, "html")
    result = StructuralExtractor("html", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return result.get("equations") or {}


@pytest.mark.parametrize("rule,attribute", _ATTRIBUTE_ARMS_12571)
def test_html_attribute_counts_in_a_tag_and_not_in_text_issue_12571(rule, attribute):
    assert _html_equations(f"<div>plain {attribute} decoy text</div>").get(rule, 0) == 0
    assert _html_equations(f"<p>it's a > b {attribute} isn't</p>\n<p>&lt;b {attribute}&gt;</p>").get(rule, 0) == 0
    assert _html_equations(f"<b {attribute}>x</b>").get(rule, 0) == 1


def test_html_debug_prints_handler_arm_needs_a_tag_issue_12571():
    # `alert(` also counts on its own, so only where the match starts tells the two arms apart.
    debug_prints = HTML_RULES["debug_prints"]
    assert debug_prints.search('<b onclick="alert(1)">x</b>').group().startswith("onclick")
    assert debug_prints.search('<p>onclick="alert(1)"</p>').group() == "alert("


@pytest.mark.parametrize(
    "tag",
    [
        '<iframe title="a > b" srcdoc="x"></iframe>',
        '<iframe srcdoc="x" title="a < b > c"></iframe>',
        '<iframe srcdoc="<p>it\'s</p>" title = \'say "<"\'></iframe>',
        '<iframe\n  srcdoc="<p>x</p>"\n  class="a"\n  hidden\n/>',
        '<iframe srcdoc="x" <%= extra %>></iframe>',
        "<iframe srcdoc=\"x\" {{ t('k') }}></iframe>",
    ],
)
def test_html_srcdoc_still_counts_in_awkward_tags_issue_12571(tag):
    assert _html_equations(tag).get("high_risk_execution", 0) == 1


@pytest.mark.parametrize(
    "rule", ["high_risk_execution", "io", "reflection_metaprogramming", "listeners", "debug_prints"]
)
def test_html_open_tag_check_is_linear_issue_12571(rule):
    attribute = {"high_risk_execution": "srcdoc", "io": "src"}.get(rule, "onclick")
    for unit in (f'{attribute}="a" ', f"{attribute}=", f"{attribute}=\"'", f'{attribute}=" '):
        assert_redos_immune(HTML_RULES[rule], "<b " + unit * 5000, timeout_sec=3.0)
