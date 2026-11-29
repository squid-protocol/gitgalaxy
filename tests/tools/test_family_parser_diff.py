"""Parser-diff check (docs/agents/decoy-parser-diff.md, #8863): constructs where a comment marker sits inside code, and a mutant that proves the check can fail."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle_ts
import family_parser_diff as fpd

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# A: hand-written first batch. B: second, harder batch. Each source has code a family counts after a comment-looking string, regex or quote.
CONSTRUCTS_A = {
    "python": {
        "hash_in_string": 'def f(x):\n    u = "http://a/#frag"; time.sleep(1)\n    if x: print("a")\n',
        "hash_in_triple": 'def f(x):\n    s = """\n# not a comment\n"""\n    time.sleep(1)\n    if x: print("a")\n',
        "hash_in_fstring": 'def f(x):\n    s = f"{x} # {x}"; time.sleep(2)\n    if x: raise ValueError("a")\n',
        "hash_in_bytes_raw": 'def f(x):\n    r = rb"\\#"; time.sleep(2)\n    if x: raise ValueError("a")\n',
        "cmt_after_code": "def f(x):\n    if x: pass  # time.sleep(1); print(1); raise X\n    return 1\n",
    },
    "javascript": {
        "slashes_in_string": 'function f(x){ var u = "http://a/b"; setTimeout(g, 1);\n if (x) { console.log(1); } }\n',
        "regex_slashes": "function f(x){ var r = /\\/\\/[a-z]+/g; setTimeout(g, 1);\n if (x) { console.log(1); } }\n",
        "template_slashes": "function f(x){ var u = `http://${x}/b`; setTimeout(g, 1);\n if (x) { console.log(1); } }\n",
        "block_in_string": 'function f(x){ var u = "/* x"; setTimeout(g, 1);\n if (x) { console.log(1); } var v = "*/"; }\n',
        "cmt_after_code": "function f(x){ if (x) { return 1; } // setTimeout(g,1); console.log(2); throw 1\n}\n",
        "div_then_regex": "function f(a,b){ var q = a / b; var w = a / b; setTimeout(g, 1);\n if (q) { console.log(w); } }\n",
    },
    "java": {
        "slashes_in_string": 'class A { void f(int x){ String u = "http://a/b"; Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n',
        "textblock": 'class A { void f(int x){ String u = """\n   // not a comment\n   /* nor this */\n   """; Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n',
        "char_quote": "class A { void f(int x){ char c = '\"'; Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n",
        "block_in_string": 'class A { void f(int x){ String u = "/*"; Thread.sleep(1);\n if (x>0) { System.out.println(1); } String v = "*/"; } }\n',
        "cmt_after_code": "class A { void f(int x){ if (x>0) { return; } // Thread.sleep(1); System.out.println(2); throw new X();\n } }\n",
    },
}

CONSTRUCTS_B = {
    "python": {
        "escaped_quote": 'def f(x):\n    s = "a\\" # b"; time.sleep(1)\n    if x: print(1)\n',
        "triple_quote_inside": 'def f(x):\n    s = """a "q" \'#\' b"""; time.sleep(1)\n    if x: print(1)\n',
        "str_concat_hash": "def f(x):\n    s = 'a' 'b#'; time.sleep(1)\n    if x: print(1)\n",
        "nested_fstring": 'def f(x):\n    s = f"{x!r:>{w}} #"; time.sleep(1)\n    if x: print(1)\n',
        "backslash_cont": 'def f(x):\n    s = "a\\\n# b"; time.sleep(1)\n    if x: print(1)\n',
        "unterminated_style_apos": "def f(x):\n    # it's a comment with apostrophe\n    time.sleep(1)\n    if x: print(1)\n",
    },
    "javascript": {
        "regex_with_quote": 'function f(x){ var r = /"/g; setTimeout(g, 1);\n if (x) { console.log(1); } var s = "a"; }\n',
        "regex_class_slash": "function f(x){ var r = /[/]\\/x/; setTimeout(g, 1);\n if (x) { console.log(1); } }\n",
        "tpl_nested": "function f(x){ var u = `a ${ `b // ${x}` } c`; setTimeout(g, 1);\n if (x) { console.log(1); } }\n",
        "div_after_paren": "function f(a,b){ var q = (a) / b / 2; setTimeout(g, 1);\n if (q) { console.log(q); } }\n",
        "regex_after_return": "function f(a){ return /\\/\\/x/.test(a) && setTimeout(g,1);\n}\nfunction h(x){ if (x) { console.log(1); } }\n",
        "jsx_text": "const A = () => <div>http://x // y {setTimeout(g,1)}</div>;\nfunction h(x){ if (x) { console.log(1); } }\n",
        "apostrophe_comment": "function f(x){ // it's\n setTimeout(g,1);\n if (x) { console.log(1); } }\n",
    },
    "java": {
        "unicode_escape_quote": 'class A { void f(int x){ String u = "\\u0022"; Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n',
        "char_apos": "class A { void f(int x){ char c = '\\''; String u=\"//\"; Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n",
        "generic_slash": "class A { void f(int x){ int y = x / 2; int z = x / 3; Thread.sleep(1);\n if (x>0) { System.out.println(y/z); } } }\n",
        "annotation_string": 'class A { @SuppressWarnings("//") void f(int x){ Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n',
        "apostrophe_comment": "class A { void f(int x){ // it's\n Thread.sleep(1);\n if (x>0) { System.out.println(1); } } }\n",
    },
    "c": {
        "line_cont_comment": "void f(int x){ // a \\\n if (x) { puts(1); }\n sleep(1);\n if (x) { puts(2); } }\n",
        "char_quote": "void f(int x){ char c = '\"'; sleep(1);\n if (x) { puts(2); } }\n",
        "include_slashes": "#include <sys//types.h>\nvoid f(int x){ sleep(1);\n if (x) { puts(2); } }\n",
        "str_block": 'void f(int x){ char *s = "/*"; sleep(1);\n if (x) { puts(2); } char *t = "*/"; }\n',
        "trigraph_like": 'void f(int x){ char *s = "??/"; sleep(1);\n if (x) { puts(2); } }\n',
    },
    "go": {
        "raw_string": "package a\nfunc f(x int){ s := `//\n/* x`; time.Sleep(1)\n if x > 0 { fmt.Println(s) } }\n",
        "rune_quote": "package a\nfunc f(x int){ r := '\"'; time.Sleep(1)\n if x > 0 { fmt.Println(r) } }\n",
        "str_slashes": 'package a\nfunc f(x int){ u := "http://a"; time.Sleep(1)\n if x > 0 { fmt.Println(u) } }\n',
    },
}

CASES = [
    (lang, name, text)
    for table in (CONSTRUCTS_A, CONSTRUCTS_B)
    for lang, group in table.items()
    for name, text in group.items()
]


def _diff(lang: str, text: str, prism: Prism) -> dict[str, tuple[int, int]]:
    parser = family_oracle_ts.get_parser(fpd.LANGS[lang][0])
    extractor = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    data = text.encode()
    a = fpd.equations(prism, extractor, lang, text)
    b = fpd.equations(prism, extractor, lang, fpd.blank(data, fpd.comment_spans(parser, data)))
    return {k: (a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0) and k not in fpd.SKIP}


@pytest.mark.parametrize(("lang", "name", "text"), CASES, ids=[f"{c[0]}-{c[1]}" for c in CASES])
def test_comment_split_agrees_with_parser(lang: str, name: str, text: str) -> None:
    assert _diff(lang, text, Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)) == {}


def test_the_check_can_fail() -> None:
    """A Prism that never splits comments off must be caught, or a clean run says nothing."""

    class NoSplit(Prism):
        def split_streams(self, src, lang):  # type: ignore[no-untyped-def]
            return {"code_stream": src, "comment_stream": ""}

    text = CONSTRUCTS_A["python"]["cmt_after_code"]
    diff = _diff("python", text, NoSplit(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS))
    assert diff, "a Prism that leaks every comment produced no difference"
    assert all(a > b for a, b in diff.values())
