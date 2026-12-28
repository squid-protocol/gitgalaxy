"""`pointers` for Lua and PHP: the rule and the parser reading see the same raw-address sites (#11125)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle as fo

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

LANGS = ("lua", "php")
RULES = {lang: LANGUAGE_DEFINITIONS[lang]["rules"]["pointers"] for lang in LANGS}
WRAP = {
    "lua": "function f(p, q, n)\n  {}\nend\n",
    "php": "<?php\nfunction f($p, $q, $n, $ffi) {{\n  {}\n}}\n",
}
SITES = {
    "lua": [
        'local c = ffi.cast("uint8_t*", p)',
        'local b = ffi.new("char[?]", n)',
        "local s = ffi.string(p, n)",
        "ffi.copy(p, q, n)",
        "ffi.fill(p, n)",
        "local a = ffi.addressof(p)",
        "local cast = ffi.cast",
        "self.ffi.copy(p, q, n)",
    ],
    "php": [
        '$c = FFI::cast("int*", $p);',
        '$c = \\FFI::cast("int*", $p);',
        "$a = FFI::addr($p);",
        "$s = FFI::string($p, $n);",
        "FFI::memcpy($p, $q, $n);",
        "FFI::memset($p, 0, $n);",
        "$r = FFI::memcmp($p, $q, $n);",
        '$c = $ffi->cast("int*", $p);',
        "$a = $ffi->addr($p);",
        '$c = $this->ffi->cast("int*", $p);',
    ],
}
LOOKALIKES = {
    "lua": [
        "ffi.cdef[[ int puts(const char *s); ]]",
        'local t = ffi.typeof("int[?]")',
        'local n = ffi.sizeof("int")',
        'local n = ffi.alignof("int")',
        'local n = ffi.offsetof("struct s", "x")',
        'local l = ffi.load("z")',
        "local c = myffi.cast(p)",
        "local c = t.cast(p)",
        "local c = ffi.casting(p)",
        "string.copy(p)",
    ],
    "php": [
        '$b = FFI::new("int[4]");',
        '$l = FFI::scope("LIBC");',
        '$l = FFI::cdef("int puts(const char *s);");',
        "FFI::free($p);",
        "$n = FFI::sizeof($p);",
        "$c = MyFFI::cast($p);",
        '$c = $repo->cast("int", $p);',
        "$a = $this->mailer->addr($p);",
        "$c = cast($p);",
        "$s = $ffi->strlen($p);",
    ],
}


def _count(lang: str, statement: str) -> int:
    pytest.importorskip("tree_sitter_language_pack")
    source = WRAP[lang].format(statement)
    oracle = fo.get_oracle(lang)
    fn = next(node for (name, _), node in oracle.index(source).items() if name == "f")
    return oracle.count(fn)[0].get("pointer", 0)


@pytest.mark.parametrize("lang", LANGS)
def test_the_pointer_family_is_registered(lang):
    pytest.importorskip("tree_sitter_language_pack")
    assert "state_pointers" in {f.column for f in fo.get_oracle(lang).families}


@pytest.mark.parametrize(("lang", "statement"), [(lang, s) for lang in LANGS for s in SITES[lang]])
def test_oracle_and_rule_see_every_form(lang, statement):
    assert _count(lang, statement) == 1, "oracle"
    assert len(RULES[lang].findall(statement)) == 1, "rule"


@pytest.mark.parametrize(("lang", "statement"), [(lang, s) for lang in LANGS for s in LOOKALIKES[lang]])
def test_oracle_and_rule_refuse_every_lookalike(lang, statement):
    assert not _count(lang, statement), "oracle"
    assert not RULES[lang].search(statement), "rule"
