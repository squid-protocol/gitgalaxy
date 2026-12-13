"""`fragile_debt` does not read ANY string-literal form, and still reads a real comment after a string (#9640).

`test_string_mask_fragile_debt_9640.py` pins one plain quoted probe per language. This file pins the other literal forms the
shield must know: triple-quoted, raw, f-string, bytes, escaped quote, template, regex, verbatim, interpolated, text block,
heredoc, long bracket. Each marker inside a form counts 0; a real comment on the same line after a string counts at least 1,
so a masking that blanks the rest of the line cannot pass.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_string_mask_default import _hits

T = "TODO HACK FIXME"

# (language, form, source whose only marker is inside that literal form)
STRING_FORMS: list[tuple[str, str, str]] = [
    ("python", "triple", f'x = """\n{T}\n"""\n'),
    ("python", "triple-single", f"x = '''\n{T}\n'''\n"),
    ("python", "raw", f"x = r'{T}'\n"),
    ("python", "fstring", f'x = f"{{1}} {T}"\n'),
    ("python", "bytes", f'x = b"{T}"\n'),
    ("python", "escaped-quote", f'x = "a \\" {T}"\n'),
    ("javascript", "template-multiline", f"x = `\n{T}\n`\n"),
    ("javascript", "template-interp", f"x = `a ${{b}} {T}`\n"),
    ("javascript", "escaped-quote", f"x = 'it\\'s {T}'\n"),
    ("javascript", "regex", f"x = /{T}/\n"),
    ("rust", "raw-hash", f'let x = r#"\n{T}\n"#;\n'),
    ("rust", "escaped-quote", f'let x = "a\\"{T}";\n'),
    ("go", "raw-backtick", f"x := `\n{T}\n`\n"),
    ("csharp", "verbatim", f'var x = @"\n{T}\n";\n'),
    ("csharp", "interpolated", f'var x = $"{{a}} {T}";\n'),
    ("csharp", "raw-triple", f'var x = """\n{T}\n""";\n'),
    ("java", "text-block", f'String x = """\n{T}\n""";\n'),
    ("kotlin", "triple", f'val x = """\n{T}\n"""\n'),
    ("cpp", "raw-string", f'auto x = R"(\n{T}\n)";\n'),
    ("swift", "raw-hash", f'let x = #"{T}"#\n'),
    ("swift", "triple", f'let x = """\n{T}\n"""\n'),
    ("php", "heredoc", f"$x = <<<EOT\n{T}\nEOT;\n"),
    ("ruby", "heredoc", f"x = <<~EOS\n{T}\nEOS\n"),
    ("ruby", "percent-q", f"x = %q({T})\n"),
    ("perl", "heredoc", f'my $x = <<"E";\n{T}\nE\n'),
    ("shell", "heredoc", f"cat <<EOF\n{T}\nEOF\n"),
    ("shell", "single-quote", f"echo '{T}'\n"),
    ("lua", "long-bracket", f"x = [[\n{T}\n]]\n"),
    ("scala", "triple", f'val x = """\n{T}\n"""\n'),
    ("scala", "interpolated", f'val x = s"a $b {T}"\n'),
    ("dart", "triple-single", f"var x = '''\n{T}\n''';\n"),
]

# (language, source: a string, then a real comment carrying the marker on the same line)
COMMENT_AFTER_STRING: list[tuple[str, str]] = [
    ("python", 'x = "a" # FIXME real\n'),
    ("python", 'x = """a\n""" # HACK\n'),
    ("javascript", 'x = "//"; // FIXME real\n'),
    ("javascript", 'x = "a"; /* HACK */\n'),
    ("go", 'x := "a" // HACK\n'),
    ("rust", 'let x = "a"; // HACK\n'),
    ("shell", 'echo "#" # FIXME\n'),
    ("ruby", 'x = "#{a}" # FIXME\n'),
]


@pytest.mark.parametrize(
    ("lang", "src"),
    [(lang, src) for lang, _, src in STRING_FORMS],
    ids=[f"{lang}-{form}" for lang, form, _ in STRING_FORMS],
)
def test_a_fragile_marker_inside_a_literal_form_is_not_a_hit(lang, src):
    assert _hits(lang, "fragile_debt", src) == 0


@pytest.mark.parametrize(
    ("lang", "src"), COMMENT_AFTER_STRING, ids=[f"{lang}-{i}" for i, (lang, _) in enumerate(COMMENT_AFTER_STRING)]
)
def test_a_real_comment_after_a_string_is_still_a_hit(lang, src):
    assert _hits(lang, "fragile_debt", src) >= 1
