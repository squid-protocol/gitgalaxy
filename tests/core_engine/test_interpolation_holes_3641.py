"""Calls inside string-interpolation holes (#3641): `#{...}`, `\\(...)` and `${...}` are visible to the call scan."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core import template_holes
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly

expose = template_holes.expose_string_holes

# A unit per language: a bare call and a receiver call in holes, then an escaped opener holding a call that never runs.
UNITS = {
    "ruby": 'def main(g)\n  a = "v=#{run()} #{g.hello}"\n  b = "\\#{no()}"\nend\n',
    "crystal": 'def main(g)\n  a = "v=#{run()} #{g.hello}"\n  b = "\\#{no()}"\nend\n',
    "swift": 'func main(g: G) {\n  let a = "v=\\(run()) \\(g.hello())"\n  let b = "\\\\(no())"\n}\n',
    "kotlin": 'fun main(g: G) {\n  val a = "v=${run()} ${g.hello()}"\n  val b = "\\${no()}"\n}\n',
    "scala": 'def main(g: G) = {\n  val a = s"v=${run()} ${g.hello()}"\n  val b = s"$${no()}"\n}\n',
    "dart": "void main(G g) {\n  var a = 'v=${run()} ${g.hello()}';\n  var b = '\\${no()}';\n}\n",
    "groovy": 'def main(g) {\n  def a = "v=${run()} ${g.hello()}"\n  def b = "\\${no()}"\n}\n',
}


def _calls(lang, code):
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {name for fn in parsed["functions"] for name in fn["calls_out_to"]}


def test_every_language_of_the_walker_has_a_case():
    assert set(UNITS) == set(template_holes.STRING_HOLE_LANGS)


@pytest.mark.parametrize("lang", sorted(UNITS))
def test_hole_calls_reach_calls_out(lang):
    assert _calls(lang, UNITS[lang]) == {"run", "hello"}


@pytest.mark.parametrize(
    ("lang", "text", "expected"),
    [
        # a nested string and brace inside a hole, and a hole inside that string
        ("ruby", 'x = "a #{f(h["}"], "#{g()}")} b"', 'x = ""+(f(h["}"], ""+(g())))'),
        ("kotlin", 'x = "${list.map { it.name() }}"', 'x = ""+(list.map { it.name() })'),
        ("swift", 'x = "\\(a.b(c(1), ")"))"', 'x = ""+(a.b(c(1), ")"))'),
        # a bracket in a regex, char literal or comment inside a hole
        ("ruby", 'x = "#{s.sub(/}/, ?})}"', 'x = ""+(s.sub(/}/, ?}))'),
        ("kotlin", "x = \"${s.trim('}')}\"", "x = \"\"+(s.trim('}'))"),
        ("groovy", 'x = "${f(/* } */ 1)}"', 'x = ""+(f(/* } */ 1))'),
        # scala custom interpolator and a `$$` before a real hole
        ("scala", 'x = sql"${q()}"', 'x = sql""+(q())'),
        ("scala", 'x = s"$$${q()}"', 'x = s""+(q())'),
        # dart double quotes; groovy and swift multi-line strings
        ("dart", 'x = "${q()}";', 'x = ""+(q());'),
        ("swift", 'x = """\n  \\(q())\n  """', 'x = ""\n\n+(q())'),
        ("groovy", 'x = """\n  ${q()}\n  """', 'x = ""\n\n+(q())'),
    ],
)
def test_rewrite(lang, text, expected):
    assert expose(text, lang) == expected


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        # literals that do not interpolate
        ("ruby", "x = '#{no()}'"),
        ("crystal", "x = '#' + y # \"#{no()}\""),
        ("groovy", "x = '${no()}'"),
        ("groovy", "x = '''${no()}'''"),
        ("scala", 'x = "${no()}"'),
        ("scala", 'x = s"$${no()}"'),
        ("dart", "x = r'${no()}';"),
        ("swift", 'x = #"\\(no())"#'),
        # comments
        ("ruby", 'x = 1 # "#{no()}"'),
        ("ruby", '=begin\n"#{no()}"\n=end\n'),
        ("kotlin", 'x = 1 // "${no()}"'),
        ("dart", "/* '${no()}' */"),
        # heredoc, %-literal, regex, command and dollar-slashy bodies are left to the shield
        ("ruby", 'x = <<~SQL\n  say "#{no()}"\nSQL\n'),
        ("ruby", 'x = %q(say "#{no()}")'),
        ("ruby", 'x = %q(unclosed "#{no()}"'),
        ("ruby", 'x = /"#{no()}"/'),
        ("ruby", 'x = `echo "#{no()}"`'),
        ("groovy", 'x = $/ "${no()}" /$'),
        # an unterminated string or hole
        ("kotlin", 'x = "${no('),
        ("swift", 'x = "\\(no()\n"'),
    ],
)
def test_left_untouched(lang, text):
    assert expose(text, lang) == text


@pytest.mark.parametrize(
    ("lang", "before"),
    [
        ("ruby", 's.split(/"/)'),
        ("ruby", 's.count(?") + $".size'),
        ("ruby", 'w = %w[a " b]'),
        ("groovy", 's.split(/"/)'),
        ("groovy", 'x = $/ a " b /$'),
        ("kotlin", "val q = '\"'"),
        ("swift", 'let q = #"a " b"#'),
    ],
)
def test_a_quote_in_another_literal_does_not_desync(lang, before):
    opener = {"ruby": "#{", "groovy": "${", "kotlin": "${", "swift": "\\("}[lang]
    closer = ")" if lang == "swift" else "}"
    line = f'{before}\ny = "{opener}run(){closer}"\n'
    assert expose(line, lang) == f'{before}\ny = ""+(run())\n'


def test_a_heredoc_ends_at_its_terminator():
    code = 'a(<<~SQL, <<~TXT)\n  "\nSQL\n  "\nTXT\ny = "#{run()}"\n'
    assert expose(code, "ruby").endswith('TXT\ny = ""+(run())\n')


@pytest.mark.parametrize("lang", sorted(UNITS))
def test_line_count_is_kept(lang):
    assert expose(UNITS[lang], lang).count("\n") == UNITS[lang].count("\n")


def test_a_backslash_newline_inside_a_string_keeps_its_line():
    assert expose('x = "a \\\n#{f()}"\ny\n', "ruby") == 'x = ""\n+(f())\ny\n'


def test_the_kotlin_reference_oracle_reads_a_call_in_a_hole(tmp_path, monkeypatch):
    """The doom-rosetta reference must see what the engine now sees, or a real edge scores as ``comment/string``."""
    pytest.importorskip("tree_sitter_language_pack")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools" / "doom_speedrun"))
    import ts_callgraph_oracle as oracle

    if not oracle.available("kotlin"):
        pytest.skip("no kotlin grammar in this language pack")
    code = 'fun report(sky: Sky) {\n    print(\n        """\n  sky: ${sky.load()} // paint()\n  """.trimIndent()\n    )\n}\n'
    (tmp_path / "a.kt").write_text(code, encoding="utf-8")
    rows = [("a.kt", "kotlin", "report", 1, ["load", "paint"]), ("a.kt", "kotlin", "load", 1, []),
            ("a.kt", "kotlin", "paint", 1, [])]  # fmt: skip
    result = oracle.body_oracle(tmp_path, rows[:1] + [("b.kt", *row[1:]) for row in rows[1:]])
    assert result["agree"] == 1
    assert result["engine_only_by_kind"] == {"comment/string": 1}  # `paint()` is text, not a hole


def test_deep_nesting_is_bounded():
    assert expose('"${' * 5000, "kotlin") == '"${' * 5000


@pytest.mark.parametrize(
    ("lang", "chunk"),
    [
        ("kotlin", '"${a()} '),
        ("kotlin", '"${'),
        ("kotlin", '\\" ${ '),
        ("kotlin", '"${ """ \n'),
        ("swift", '"""\\( '),
        ("ruby", "%(#{ "),
        ("ruby", "(/\\ #{ "),
        ("ruby", "x = <<~A #{ \n"),
        ("groovy", "$/ ${ "),
    ],
    ids=["closed", "nested", "escaped", "triple-in-line", "triple", "percent", "regex", "heredoc", "dollar-slashy"],
)
def test_hostile_input_stays_linear(lang, chunk):
    assert_scales_linearly(
        lambda n: expose(chunk * n, lang), 2000, 8000, what=f"expose_string_holes on {lang} {chunk!r}"
    )
