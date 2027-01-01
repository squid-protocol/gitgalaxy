"""A keyword inside a string literal is not a code-structure hit (owner decision 2026-11-29).

`outside_literals` (#4136) is the default scope filter of every code-stream family rule in the
string-masked languages; `gitgalaxy/standards/string_evidence.py` is the one place that says where it
does not apply. This file pins the allowlist's shape, the per-shield traps (f-strings, docstrings,
template literals, text blocks, raw/wide strings, escaped quotes, continued lines, regex literals), and
that a construct sitting NEXT to a string (`open("f")`, `#include "x.h"`) still counts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import family_decoy_runner as fdr

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards import signal_contracts as sc
from gitgalaxy.standards import string_evidence as se
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _hits(lang: str, family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return int((res.get("equations") or {}).get(family, 0))


def _known_rules() -> dict[str, set[str]]:
    return {lang: set((d.get("rules") or {})) for lang, d in LANGUAGE_DEFINITIONS.items()}


# --- the allowlist is data in one place, and every entry says why -------------------------------


def test_every_allowlist_entry_has_a_reason_and_names_something_real():
    assert (
        se.allowlist_problems(se.READS_STRINGS_FAMILIES, se.READS_STRINGS_RULES, set(sc.CONTRACTS), _known_rules())
        == []
    )


def test_an_entry_with_no_reason_fails():
    problems = se.allowlist_problems({"import": "  "}, {("go", "decorators"): ""}, set(sc.CONTRACTS), _known_rules())
    assert "family 'import' has no reason" in problems
    assert "rule go::decorators has no reason" in problems


def test_an_entry_naming_a_family_that_does_not_exist_fails():
    problems = se.allowlist_problems(
        {"no_such_family": "x"}, {("go", "no_such_rule"): "x"}, set(sc.CONTRACTS), _known_rules()
    )
    assert "family 'no_such_family' is not a signal family" in problems
    assert "rule go::no_such_rule does not exist" in problems


def test_an_entry_for_a_family_the_default_never_reaches_fails():
    problems = se.allowlist_problems({"doc": "x"}, {("clist", "branch"): "x"}, set(sc.CONTRACTS), _known_rules())
    assert "family 'doc' is already exempt from the default" in problems
    assert "rule clist::branch: clist is not a string-masked language" in problems


def test_the_exempt_families_are_decoy_runner_non_code_stream_families():
    assert se.STRING_MASK_EXEMPT_FAMILIES <= fdr.NON_DECOY_FAMILIES
    # #9640: the debt and dead-code families are masked even though they read the comment surface
    assert (
        not {"dead_code", "planned_debt", "fragile_debt", "structural_boundaries", "ownership", "spec_exposure"}
        & se.STRING_MASK_EXEMPT_FAMILIES
    )


@pytest.mark.parametrize("family", ["planned_debt", "fragile_debt"])
@pytest.mark.parametrize(
    ("lang", "string_src", "comment_src"),
    [
        ("python", 'x = "TODO HACK FIXME"\n', "x = 1  # TODO HACK FIXME\n"),
        ("javascript", 'const a = "TODO HACK FIXME";\n', "const a = 1; // TODO HACK FIXME\n"),
        ("c", 'const char *s = "TODO HACK FIXME";\n', "int a; // TODO HACK FIXME\n"),
    ],
)
def test_a_debt_marker_inside_a_string_is_not_a_hit_but_one_in_a_comment_is(lang, string_src, comment_src, family):
    assert _hits(lang, family, string_src) == 0
    assert _hits(lang, family, comment_src) >= 1


@pytest.mark.parametrize(
    ("lang", "string_src", "comment_src"),
    [
        ("python", 'x = "# if (a == b) { foo(); }"\n', "# if (a == b) { foo(); }\n"),
        ("c", 'const char *s = "// int a = foo(b);";\n', "// int a = foo(b);\n"),
    ],
)
def test_commented_out_code_inside_a_string_is_not_dead_code(lang, string_src, comment_src):
    assert _hits(lang, "dead_code", string_src) == 0
    assert _hits(lang, "dead_code", comment_src) >= 1


@pytest.mark.parametrize(
    ("lang", "string_src", "code_src"),
    [
        ("python", 'x = "def f(): return 1 from a"\n', "def f():\n    return 1\n"),
        ("javascript", 'const a = "return await import";\n', "function f() { return 1; }\n"),
        ("c", 'const char *s = "return struct";\n', "int f() { return 1; }\n"),
    ],
)
def test_a_structural_keyword_inside_a_string_is_not_a_boundary_hit(lang, string_src, code_src):
    assert _hits(lang, "structural_boundaries", string_src) == 0
    assert _hits(lang, "structural_boundaries", code_src) >= 1


# (language, rule) -> a snippet whose only evidence is a literal; removing the entry must zero it
_NEEDS_ENTRY: dict[tuple[str, str], str] = {
    ("go", "decorators"): 'type T struct {\n\tID int `json:"id"`\n}\n',
    ("groovy", "high_risk_execution"): '"ls".execute()\n',
    ("javascript", "ui_framework"): '"use client";\n',
    ("python", "memory_scraping"): 'p = "/proc/" + str(pid) + "/mem"\n',
    ("scala", "macros"): 'val s = s"a ${x}"\n',
    ("scala", "regex_execution"): 'val r = "a+".r\n',
    ("typescript", "ui_framework"): '"use client";\n',
    # batch 1 (2026-11-29): a backtick command literal, `%x{}`, `qx()`, `%r()`, `qr//` and `~r//` are the evidence themselves
    ("html", "panics_and_aborts"): '<b onclick="window.close()">x</b>\n',
    ("html", "thread_sleeps"): '<b onclick="setTimeout(f, 1)">x</b>\n',
    ("elixir", "regex_execution"): "r = ~r/a+/\n",
    ("julia", "high_risk_execution"): "x = `ls`\n",
    ("perl", "high_risk_execution"): "my $x = qx(ls);\n",
    ("perl", "ipc_rpc_bridges"): "my $x = qx(ls);\n",
    ("perl", "regex_execution"): "my $r = qr/a+/;\n",
    ("perl", "ownership"): "print 1;\n\n=head1 AUTHOR\n\nCopyright 2003, Phil\n\n=cut\n",
    ("ruby", "high_risk_execution"): "x = `ls`\n",
    ("ruby", "ipc_rpc_bridges"): "x = %x{ls}\n",
    ("ruby", "regex_execution"): "r = %r(a+)\n",
}


def test_every_entry_has_a_probe_and_every_probe_an_entry():
    assert set(_NEEDS_ENTRY) == set(se.READS_STRINGS_RULES)


@pytest.mark.parametrize(("key", "src"), sorted(_NEEDS_ENTRY.items()))
def test_an_entry_is_needed_without_it_the_literal_evidence_is_masked(key, src, monkeypatch):
    lang, rule = key
    assert _hits(lang, rule, src) >= 1
    monkeypatch.delitem(se.READS_STRINGS_RULES, key)
    assert _hits(lang, rule, src) == 0


def test_an_explicit_scope_filter_wins_over_the_default(monkeypatch):
    # kotlin declares its own `branch` filter; the default must not replace or duplicate it
    ex = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS)
    rules = ex._rules_of(LANGUAGE_DEFINITIONS["kotlin"])
    explicit = dict(rules["_scope_filters"])
    effective = ex._effective_scope_filters("kotlin", rules)
    assert all(effective[r] == f for r, f in explicit.items())
    assert effective["import"] == "outside_literals"  # a rule with no declared filter gets the default


def test_a_language_without_a_verified_shield_keeps_no_default():
    ex = StructuralExtractor("clist", LANGUAGE_DEFINITIONS)
    assert ex._effective_scope_filters("clist", ex._rules_of(LANGUAGE_DEFINITIONS["clist"])) == {}


# --- the per-shield traps: the keyword is in a literal, so it does not count -------------------

_MASKED = [
    # python: plain, escaped quote, line-continued, docstring, f-string literal text
    ("python", "branch", 'msg = "if x is big"\n'),
    ("python", "branch", "msg = 'if x is big'\n"),
    ("python", "branch", 's = "say \\"if x\\" now"\n'),
    ("python", "branch", 's = "if x \\\n  if y"\n'),
    ("python", "branch", 'def f():\n    """if x or y\n    if z"""\n    return 1\n'),
    ("python", "branch", 's = f"if {x} done"\n'),
    ("python", "io", 'f = "open(x)"\n'),
    # javascript / typescript: strings, escapes, continuation, regex literal, template literal text
    ("javascript", "branch", 'const a = "x ? y";\n'),
    ("javascript", "branch", 'const a = "a \\" ? b";\n'),
    ("javascript", "branch", 'const a = "a ? \\\n b";\n'),
    ("javascript", "branch", "const r = /a?b/;\n"),
    ("javascript", "branch", "const a = `x ? y`;\n"),
    ("typescript", "bitwise_ops", 'export const f = "~lib/builtins/f";\n'),
    # java: string and text block
    ("java", "branch", 'String s = "a ? b";\n'),
    ("java", "branch", 'String s = """\n  a ? b\n  """;\n'),
    ("java", "decorators", 'String s = "\n@Foo";\n'),
    # go: interpreted and raw strings
    ("go", "branch", 'x := "if a"\n'),
    ("go", "branch", "x := `if a ? b`\n"),
    ("go", "reflection_metaprogramming", 'panic("reflect.Value")\n'),
    # c / c++: string, wide string, char literal, raw string, u8 string
    ("c", "branch", 'const char *s = "if (x) ? y";\n'),
    ("c", "branch", 'const wchar_t *s = L"if x ? y";\n'),
    ("c", "branch", "char c = '?';\n"),
    ("c", "bitwise_ops", 'const char *s = "a << 3";\n'),
    ("cpp", "branch", 'auto s = R"(if x ? y)";\n'),
    ("cpp", "branch", 'auto s = u8"if x ? y";\n'),
]


@pytest.mark.parametrize(("lang", "family", "src"), _MASKED)
def test_a_keyword_inside_a_literal_does_not_count(lang, family, src):
    assert _hits(lang, family, src) == 0


# --- the same constructs in code count: the shield does not over-mask -----------------------------

_COUNTED = [
    ("python", "branch", "if x:\n    pass\n", 1),
    ("python", "branch", 's = f"{a if b else c} tail"\n', 1),  # f-string hole is code; ternary = 1 (#9624)
    ("javascript", "branch", "const a = x ? 1 : 2;\n", 1),
    ("javascript", "branch", "const a = `if x ${c ? b : d}`;\n", 1),  # a template `${...}` hole is code
    ("typescript", "branch", "const a = `if x ${c ? b : d}`;\n", 1),
    ("java", "branch", "int v = x ? 1 : 2;\n", 1),
    ("go", "branch", "if a {\n}\n", 1),
    ("c", "branch", "int v = x ? 1 : 2;\n", 1),
    ("cpp", "branch", "int v = 1'000 ? 1 : 2;\n", 1),  # a digit separator is not a char literal
    ("c", "bitwise_ops", "#define SHIFT(a) ((a) << 3)\n", 1),  # a macro body is code
    ("rust", "generics", "fn f<'a>(x: &'a str) -> Vec<&'a str> {}\n", 2),  # a lifetime is not a char literal
]


@pytest.mark.parametrize(("lang", "family", "src", "want"), _COUNTED)
def test_the_same_construct_in_code_still_counts(lang, family, src, want):
    assert _hits(lang, family, src) == want


# --- a match that merely sits NEXT to a string (its argument) is still a code construct ---------

_NEXT_TO_A_STRING = [
    ("python", "io", 'f = open("f")\n'),
    ("python", "state_mutation", 'd["k"] = 1\n'),
    ("javascript", "io", 'const r = fetch("/x");\n'),
    ("javascript", "api", 'app.get("/x", h);\n'),
    ("javascript", "cryptography", 'const c = require("crypto");\n'),
    ("typescript", "llm_api", 'import OpenAI from "openai";\n'),
    ("java", "decorators", '@SuppressWarnings("x")\nclass A {}\n'),
    ("go", "import", 'import "fmt"\n'),
    ("go", "reflection_metaprogramming", 'm := v.MethodByName("x")\n'),
    ("c", "import", '#include "x.h"\n'),
]


@pytest.mark.parametrize(("lang", "family", "src"), _NEXT_TO_A_STRING)
def test_a_construct_next_to_a_string_argument_still_counts(lang, family, src):
    assert _hits(lang, family, src) >= 1


def test_an_explicit_c_branch_rule_still_blanks_a_directive_body():
    # the C boundary shield blanks every `#` line, and the branch rule has always read through it;
    # only a rule that gets the filter by default sees a macro body as code
    assert _hits("c", "branch", "#define PICK(a) ((a) ? 1 : 0)\n") == 0


def test_a_security_lens_key_reads_the_unmasked_stream():
    # a secret IS a string literal: `sec_*` keys never get the default filter
    assert se.default_scope_filter("python", "sec_hardcoded_secrets", "sec_hardcoded_secrets") is None
    assert se.default_scope_filter("python", "branch", "branch") == "outside_literals"


# --- #9640: the comment-stream families do not read a string used as a value ------------------------------------------------
#
# Prism sends some string forms to the comment stream so their code-shaped text never reaches the slicer: python/ruby
# triple-quoted strings, php heredocs, powershell here-strings, groovy triple-quoted strings. Only a python string that stands
# alone as a statement (a docstring) is documentation; the rest is data and is now blanked from the code stream without being
# sent to the comment stream.

_DEBT = ("planned_debt", "fragile_debt")


@pytest.mark.parametrize(
    "src",
    [
        's = """\nTODO HACK FIXME\n"""\n',  # an assigned template
        'f("""TODO HACK""")\n',  # an argument
        'u = """TODO HACK""".format(1)\n',  # a receiver
    ],
)
@pytest.mark.parametrize("family", _DEBT)
def test_a_python_triple_quoted_value_is_not_a_comment(src, family):
    assert _hits("python", family, src) == 0


def test_a_python_triple_quoted_value_holding_c_source_is_not_dead_code():
    assert _hits("python", "dead_code", 's = """\n#if defined(X)\nint a = f(b);\n#endif\n"""\n') == 0
    assert _hits("python", "dead_code", "# if (a == b) { foo(); }\n") >= 1


@pytest.mark.parametrize(
    "src",
    ['def f():\n    """TODO fix\n    """\n', '"""module docs\nTODO\n"""\n', 'x = 1\n"""TODO attribute docs"""\n'],
)
def test_a_python_docstring_is_still_documentation(src):
    assert _hits("python", "planned_debt", src) >= 1
    assert _hits("python", "doc", src) >= 1


@pytest.mark.parametrize(
    ("lang", "src"),
    [
        ("php", "<?php\n$s = <<<EOT\nTODO HACK\nEOT;\n"),
        ("powershell", '$s = @"\nTODO HACK\n"@\n'),
        ("groovy", 'def s = """\nTODO HACK\n"""\n'),
    ],
)
@pytest.mark.parametrize("family", _DEBT)
def test_a_heredoc_here_string_or_triple_quoted_string_is_not_a_comment(lang, src, family):
    assert _hits(lang, family, src) == 0


def test_unreferenced_by_name_is_not_masked():
    """#9638 measured `unreferenced_by_name` going UP when strings are blanked (a name used only in a string stops being a
    reference). The engine's census never goes through `outside_literals`, so the default does not move it: a name written in a
    string (`getattr(o, "used")`) is still a reference."""
    src = 'def used():\n    pass\n\n\ndef lonely():\n    pass\n\n\nx = getattr(m, "used")\n'
    assert (
        _hits("python", "unreferenced_by_name", src)
        == _hits("python", "unreferenced_by_name", src.replace('"used"', '"zzz"')) - 1
    )


@pytest.mark.parametrize(
    ("lang", "family", "string_src", "comment_src"),
    [
        ("python", "spec_exposure", 'x = "[spec foo]"\n', "x = 1  # [spec foo]\n"),
        ("c", "spec_exposure", 'const char *s = "[spec-12 x]";\n', "/* [spec-12 x] */\n"),
        ("python", "ownership", 'x = "Author: Bob"\n', "# Author: Bob\n"),
        ("javascript", "ownership", 'const a = "@author Bob";\n', "// @author Bob\n"),
        ("c", "ownership", 'const char *s = "@author Bob";\n', "/* @author Bob */\n"),
    ],
)
def test_an_ownership_or_spec_marker_inside_a_string_is_not_a_hit_but_one_in_a_comment_is(
    lang, family, string_src, comment_src
):
    assert _hits(lang, family, string_src) == 0
    assert _hits(lang, family, comment_src) >= 1


def test_a_python_dunder_author_assignment_still_counts_as_ownership():
    assert _hits("python", "ownership", '__author__ = "Bob"\n') >= 1


def test_a_perl_pod_author_block_still_counts_as_ownership_but_a_string_does_not():
    assert _hits("perl", "ownership", "print 1;\n\n=head1 AUTHOR\n\nCopyright 2003, Phil\n\n=cut\n") >= 1
    assert _hits("perl", "ownership", 'my $x = "Author: Bob";\n') == 0


# --- #9640: a line that starts inside a multi-line literal is data, not a comment ---------------------


@pytest.mark.parametrize(
    "lang, src",
    [
        ("shell", "cat <<EOF\n# TODO inner\nEOF\n"),
        ("shell", 'x="a\n# TODO inner\nb"\n'),
        ("perl", 'my $x = "a\n# TODO inner\n";\n'),
        ("perl", 'print <<"E";\n# TODO x\nE\n'),
        ("ruby", "x = <<~E\n  # TODO x\nE\n"),
        ("elixir", 'x = """\n# TODO x\n"""\n'),
        ("elixir", 'x = "a\n# TODO inner\n"\n'),
    ],
)
def test_marker_inside_a_multiline_literal_is_not_a_comment(lang, src):
    assert _hits(lang, "planned_debt", src) == 0


@pytest.mark.parametrize(
    "lang, src",
    [
        ("shell", 'x="a\nb" # TODO real\n'),
        ("shell", "cat <<EOF\nbody\nEOF\n# TODO real\n"),
        ("perl", 'my $x = "a\nb"; # TODO real\n'),
        ("ruby", "x = <<~E\n  body\nE\n# TODO real\n"),
        ("elixir", 'x = """\nbody\n"""\n# TODO real\n'),
    ],
)
def test_comment_after_a_multiline_literal_still_counts(lang, src):
    assert _hits(lang, "planned_debt", src) == 1


def test_heredoc_body_with_interpolation_and_a_quote_does_not_carry_into_the_next_function():
    # An unquoted heredoc body classes `${x}` spans as code, so a body line is not a clean literal
    # prefix. A stray `"` on such a line must not open a quote carry that swallows what follows.
    src = (
        'f() {\n x=$(\n cat <<- EOI\n ${a}\n echo "${U}:1" >> /f # TODO in data\n EOI\n )\n}\ng() { :; }\n# TODO real\n'
    )
    ref = _PRISM.split_streams(src, "shell")
    assert "g() { :; }" in ref["code_stream"]
    assert "TODO real" in ref["comment_stream"]
    assert "TODO in data" not in ref["comment_stream"]


def test_shell_heredoc_body_apostrophes_do_not_hide_the_terminator_from_the_detector():
    from gitgalaxy.core.detector import StructuralExtractor, _blank_shell_heredoc_bodies
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    src = "m_head() {\n\ted -s - <<'CMDS'\n'am$\n'ad\nCMDS\n\tcat x\n}\nm_body() { :; }\n"
    blanked = _blank_shell_heredoc_bodies(src)
    assert len(blanked) == len(src) and blanked.count("\n") == src.count("\n")
    assert "'am$" not in blanked and "CMDS" in blanked
    # an opener inside a string, and a heredoc that never terminates, change nothing
    assert _blank_shell_heredoc_bodies('echo "<<EOF"\nx\n') == 'echo "<<EOF"\nx\n'
    assert _blank_shell_heredoc_bodies("cat <<EOF\nx\n") == "cat <<EOF\nx\n"
    shielded = StructuralExtractor("shell", LANGUAGE_DEFINITIONS)._apply_literal_shield(src, "shell")
    assert shielded.count("\n") == src.count("\n")


# --- #9640: the multi-line-literal comment cut, for the languages #10263 did not enable ---------------------
_MORE_MULTILINE_CASES = [
    ("julia", 's = """\n# TODO inner\n"""\n', "# TODO real\n"),
    ("julia", 's = "a\n# TODO inner\n"\n', "# TODO real\n"),
    ("r", 's <- "a\n# TODO inner\n"\n', "# TODO real\n"),
    ("r", 's <- r"(\n# TODO inner\n)"\n', "# TODO real\n"),
    ("erlang", 'S = "a\n% TODO inner\n".\n', "% TODO real\n"),
    ("hcl", "a = <<EOF\n# TODO inner\nEOF\n", "# TODO real\n"),
    ("crystal", 's = "a\n# TODO inner\n"\n', "# TODO real\n"),
    ("nim", 's = """\n# TODO inner\n"""\n', "# TODO real\n"),
    ("tcl", 'set s "a\n# TODO inner\n"\n', "# TODO real\n"),
    # dockerfile: a RUN heredoc (plain, tab-stripping, quoted delimiter)
    ("dockerfile", "RUN cat <<EOF\n# TODO inner\nEOF\n", "# TODO real\n"),
    ("dockerfile", "RUN cat <<-EOF\n# TODO inner\nEOF\n", "# TODO real\n"),
    ("dockerfile", "RUN cat <<'EOF'\n# TODO inner\nEOF\n", "# TODO real\n"),
]


@pytest.mark.parametrize("lang, src, real", _MORE_MULTILINE_CASES)
def test_marker_inside_a_multiline_literal_is_not_a_comment_more_languages(lang, src, real):
    assert _hits(lang, "planned_debt", src) == 0


@pytest.mark.parametrize("lang, src, real", _MORE_MULTILINE_CASES)
def test_comment_after_a_multiline_literal_still_counts_more_languages(lang, src, real):
    assert _hits(lang, "planned_debt", src + real) == 1


@pytest.mark.parametrize(
    "lang, src",
    [
        ("ruby", "x = %w[a # TODO b]\n"),
        ("ruby", "x = %q(a # TODO b)\n"),
        ("elixir", "x = ~s(a # TODO b)\n"),
        ("elixir", "x = ~w(a # TODO b)\n"),
    ],
)
def test_marker_inside_a_same_line_quote_like_literal_is_not_a_comment(lang, src):
    assert _hits(lang, "planned_debt", src) == 0


@pytest.mark.parametrize(
    "lang, src",
    [
        ("ruby", "x = %w[a b] # TODO real\n"),
        ("ruby", "x = %q(a # b) # TODO real\n"),
        ("elixir", "x = ~s(a # b) # TODO real\n"),
    ],
)
def test_comment_after_a_same_line_quote_like_literal_still_counts(lang, src):
    assert _hits(lang, "planned_debt", src) == 1


# nix has no planned_debt rule, so its multi-line-literal cut is pinned on the comment stream itself
@pytest.mark.parametrize(
    "src",
    [
        "x = ''\n  # TODO inner\n'';\n",
        "x = ''\n  a ${b}\n  # TODO inner\n'';\n",
        "x = ''\n  it'''s\n  # TODO inner\n'';\n",
        'x = "a\n# TODO inner\n";\n',
    ],
)
def test_nix_marker_inside_a_multiline_string_is_not_a_comment(src):
    assert "TODO inner" not in _PRISM.split_streams(src, "nix")["comment_stream"]
    assert "TODO real" in _PRISM.split_streams(src + "# TODO real\n", "nix")["comment_stream"]


# --- #9640: yaml multi-line scalars and zig `\\` multiline-string lines ----------------------------------------
@pytest.mark.parametrize(
    "src",
    [
        'k: "see\n  chapter # TODO inner\n  end"\n',
        "k: 'it''s\n  # TODO inner\n  end'\n",
        'k: "a \\"b\n\n  # TODO inner\n  end"\n',
    ],
)
def test_yaml_marker_inside_a_multiline_scalar_is_not_a_comment(src):
    assert _hits("yaml", "planned_debt", src) == 0
    assert _hits("yaml", "planned_debt", src + "# TODO real\n") == 1


@pytest.mark.parametrize(
    "src",
    [
        'k: "see\n  chapter\n  end" # TODO real\n',
        "k: don't # TODO real\n",
        "run: |\n  # TODO real\n",
    ],
)
def test_yaml_comment_is_still_a_comment(src):
    assert _hits("yaml", "planned_debt", src) == 1


@pytest.mark.parametrize(
    "line",
    [
        "    \\\\usage: see http://example.org TODO\n",
        "    \\\\// TODO inner\n",
        '    \\\\/// TODO "unpaired\n',
        "    \\\\ it's // TODO inner\n",
    ],
)
def test_zig_multiline_string_line_is_not_a_comment(line):
    src = "const help =\n" + line + ";\n"
    streams = _PRISM.split_streams(src, "zig")
    assert line.strip() in streams["code_stream"]
    assert streams["comment_stream"] == ""
    assert _PRISM.split_positional_comment_stream(src, "zig").strip() == ""
    assert _hits("zig", "planned_debt", src + "// TODO real\n") == 1


@pytest.mark.parametrize(
    "src",
    [
        'const a = "a\\\\b"; // TODO real\n',
        "const a = 1; // TODO real \\\\ not a string\n",
    ],
)
def test_zig_backslashes_elsewhere_do_not_hide_a_comment(src):
    assert _hits("zig", "planned_debt", src) == 1
    assert "TODO real" in _PRISM.split_positional_comment_stream(src, "zig")
