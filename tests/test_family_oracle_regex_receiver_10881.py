"""#10881: the tree-sitter family oracle counts a bare `test`/`exec`/`match` call as regex only with a regex receiver or argument; `>>>` is bitwise."""

import sys
import textwrap
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import family_oracle_ts


def _count(lang, src, key):
    oracle = family_oracle_ts.get_oracle(lang)
    index = oracle.index(textwrap.dedent(src))
    node = next(n for (nm, _line), n in index.items() if nm == "f")
    return oracle.count(node)[0].get(key, 0)


@pytest.mark.parametrize(
    "body",
    [
        "db.exec('select 1');",
        "QUnit.test('x', () => {});",
        "t.match('a', 'b');",
        "clients.matchAll({});",
        "test(1);",
        "mod.exports.test();",
    ],
)
def test_js_non_regex_receiver_is_not_a_regex_site(body):
    assert _count("javascript", f"function f() {{ {body} }}\n", "regex") == 0


@pytest.mark.parametrize(
    "body",
    [
        "new RegExp('a').test(s);",
        "/a/.exec(s);",
        "s.match(/a/g);",
        "s.matchAll(new RegExp('a', 'g'));",
    ],
)
def test_js_regex_receiver_or_argument_is_a_regex_site(body):
    assert _count("javascript", f"function f(s) {{ {body} }}\n", "regex") >= 1


def test_java_list_replace_all_lambda_is_not_a_regex_site():
    src = "class C { void f(java.util.List<String> l) { l.replaceAll(x -> x); } }"
    assert _count("java", src, "regex") == 0


def test_java_string_split_with_literal_is_a_regex_site():
    src = 'class C { void f(String s) { s.split(","); } }'
    assert _count("java", src, "regex") == 1


@pytest.mark.parametrize("op", [">>>", ">>>="])
def test_js_unsigned_right_shift_is_bitwise(op):
    assert _count("javascript", f"function f(x) {{ x {op} 2; }}\n", "bitwise") == 1
