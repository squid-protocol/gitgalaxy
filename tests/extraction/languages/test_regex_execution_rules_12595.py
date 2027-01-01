"""#12595: `regex_execution` rules for abap, apex, groovy, scheme and tcl, run through the real extractor."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _hits(lang: str, src: str) -> int:
    ref = _PRISM.split_streams(src, lang)
    res = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(
        code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src
    )
    return int((res.get("equations") or {}).get("regex_execution", 0))


_CASES = {
    "abap": (
        [
            "FIND REGEX 'a+' IN lv_text.",
            "FIND ALL OCCURRENCES OF PCRE `\\d` IN lv_text MATCH COUNT lv_n.",
            "REPLACE FIRST OCCURRENCE OF REGEX 'a' IN lv_text WITH 'b'.",
            "IF matches( val = lv_text pcre = '\\d+' ).\nENDIF.",
            "lv_x = replace( val = lv_text\n  regex = 'a' with = 'b' ).",
            "lo_re = cl_abap_regex=>create_pcre( pattern = 'a' ).",
            "lo_re = NEW cl_abap_regex( pattern = 'a' ).",
            "lv_found = lo_matcher->find_next( ).",
            "SELECT * FROM t WHERE name LIKE_REGEXPR( 'a' ) INTO TABLE @lt.",
        ],
        [
            "FIND 'a' IN lv_text.",
            "REPLACE ALL OCCURRENCES OF 'a' IN lv_text WITH 'b'.",
            "regex = 'a+'.",
            "lv_x = replace( val = lv_text sub = 'a' with = 'b' ).",
            "lo_tree->find_all( ).",
        ],
    ),
    "apex": (
        [
            "Pattern p = Pattern.compile('a+');",
            "Boolean b = Pattern.matches('a+', s);",
            "Boolean f = m.find();",
            "Boolean f = m.matches();",
            "String t = s.replaceAll('a+', 'b');",
            "List<String> parts = s.split(',');",
        ],
        [
            "String t = s.replace('a', 'b');",
            "String q = Pattern.quote('a.b');",
            "Contact c = repo.find(recordId);",
        ],
    ),
    "groovy": (
        [
            "def m = text =~ /a+/",
            "if (text ==~ /a+/) { }",
            "def p = ~/a+/",
            'def p = ~"a+"',
            "def all = text.findAll(/a+/)",
            "text.eachMatch(word) { println it }",
            "def t = text.replaceAll('a', 'b')",
            'def p = Pattern.compile("a+")',
        ],
        [
            "def x = ~mask",
            "def all = items.findAll { it > 1 }",
            "def one = repo.find(id)",
            'def home = "~/.gradle"',
            "def same = a == b",
        ],
    ),
    "scheme": (
        [
            '(regexp-match "a+" s)',
            '(regexp-match* "a" s)',
            '(regexp-match? "a" s)',
            '(regexp-match-positions "a" s)',
            '(regexp-split "," s)',
            '(regexp-replace* "a" s "b")',
            '(define r (pregexp "\\\\d+"))',
            '(string-match "a+" s)',
            "(regexp-exec r s)",
        ],
        [
            "(regexp? r)",
            "(regexp-quote s)",
            "(string-append a b)",
            "(define (my-regexp-match x) x)",
        ],
    ),
    "tcl": (
        [
            "regexp {a+} $s match",
            "set n [regsub -all {a} $s b out]",
            "if {[regexp {^x} $s]} { puts yes }",
            "switch -regexp -- $s { {a+} { puts a } }",
            "set i [lsearch -all -inline -regexp $l {a+}]",
            "array names opts -regexp {^-}",
        ],
        [
            "string match a* $s",
            "set regexp 1",
            "switch -exact -- $s { a { puts a } }",
            "set i [lsearch -glob $l a*]",
        ],
    ),
}


def _params(index: int):
    return [(lang, src) for lang, cases in _CASES.items() for src in cases[index]]


@pytest.mark.parametrize(("lang", "src"), _params(0))
def test_a_regex_site_counts(lang, src):
    assert _hits(lang, src + "\n") >= 1


@pytest.mark.parametrize(("lang", "src"), _params(1))
def test_a_non_regex_line_does_not_count(lang, src):
    assert _hits(lang, src + "\n") == 0
