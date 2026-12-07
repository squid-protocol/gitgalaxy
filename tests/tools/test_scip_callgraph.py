"""The shared SCIP -> call-graph contract adapter (#3783). Each case builds a small SCIP
index by hand (the protobuf wire format is simple enough), so no indexer, JDK or network
is needed; the scip-java gate itself is the end-to-end check."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import scip_callgraph as sc


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field(num: int, payload: bytes | int | str) -> bytes:
    if isinstance(payload, int):
        return _varint(num << 3) + _varint(payload)
    data = payload.encode() if isinstance(payload, str) else payload
    return _varint(num << 3 | 2) + _varint(len(data)) + data


def _packed(nums: list[int]) -> bytes:
    return b"".join(_varint(n) for n in nums)


def _occ(rng: list[int], symbol: str, definition: bool = False, enclosing: list[int] | None = None) -> bytes:
    body = _field(1, _packed(rng)) + _field(2, symbol) + (_field(3, 1) if definition else b"")
    return body + (_field(7, _packed(enclosing)) if enclosing else b"")


def _sym(symbol: str, kind: int, display: str = "") -> bytes:
    return _field(1, symbol) + _field(5, kind) + (_field(6, display) if display else b"")


def _index(path: str, occurrences: list[bytes], symbols: list[bytes]) -> bytes:
    tool = _field(2, _field(1, "scip-java") + _field(2, "0.12.3"))
    doc = _field(1, path) + b"".join(_field(2, o) for o in occurrences) + b"".join(_field(3, s) for s in symbols)
    return _field(1, tool) + _field(2, doc)


JAVA = (
    "class A {\n"  # 0
    '  A() { helper(1); helper("s"); }\n'  # 1: a constructor calling two overloads
    "  void helper(int x) { System.out.println(x); Runnable r = A::other; }\n"  # 2: external + method ref
    "  void helper(String s) { new Runnable() { public void run() { other(); } }; }\n"  # 3: anonymous class
    "  void other() {}\n"  # 4
    "  abstract void sig();\n"  # 5: bodyless
    "}\n"
)
P = "semanticdb maven . . "
CTOR, H1, H2, OTHER, SIG = (
    P + "A#`<init>`().",
    P + "A#helper().",
    P + "A#helper(+1).",
    P + "A#other().",
    P + "A#sig().",
)
PRINTLN = "semanticdb maven jdk 21 java/io/PrintStream#println(+1)."


def _col(line: int, text: str, nth: int = 0) -> list[int]:
    row, start = JAVA.splitlines()[line], -1
    for _ in range(nth + 1):
        start = row.index(text, start + 1)
    return [line, start, start + len(text)]


def _java_index() -> bytes:
    lines = JAVA.splitlines()
    whole = lambda n: [n, 2, n, len(lines[n])]  # noqa: E731
    occ = [
        _occ(_col(1, "A"), CTOR, True, whole(1)),
        _occ(_col(1, "helper"), H1),
        _occ(_col(1, "helper", 1), H2),
        _occ(_col(2, "helper"), H1, True, whole(2)),
        _occ(_col(2, "println"), PRINTLN),
        _occ(_col(2, "other"), OTHER),  # A::other -- a method reference, not a call
        _occ(_col(3, "helper"), H2, True, whole(3)),
        _occ(_col(3, "run"), "local 1", True, [3, lines[3].index("public"), 3, lines[3].rindex("}") - 3]),
        _occ(_col(3, "other"), OTHER),
        _occ(_col(4, "other"), OTHER, True, whole(4)),
        _occ(_col(5, "sig"), SIG, True, whole(5)),
    ]
    syms = [
        _sym(CTOR, 9, "<init>"),
        _sym(H1, 26),
        _sym(H2, 26),
        _sym(OTHER, 26),
        _sym(SIG, 66),
        _sym("local 1", 26, "run"),
    ]
    return _index("src/A.java", occ, syms)


def test_read_index_decodes_documents_occurrences_and_symbols():
    tool, docs = sc.read_index(_java_index())
    assert tool == {"name": "scip-java", "version": "0.12.3"}
    (doc,) = docs
    assert doc.path == "src/A.java" and len(doc.occurrences) == 11
    assert doc.symbols[SIG] == (66, "") and doc.symbols["local 1"] == (26, "run")
    assert doc.occurrences[0].is_definition and doc.occurrences[0].enclosing == [1, 2, 1, len(JAVA.splitlines()[1])]


def test_read_index_takes_the_typed_ranges_when_the_packed_ones_are_absent():
    # scip-java 0.13's Kotlin indexer writes Occurrence 8/9 (range) and 10/11 (enclosing range) as messages,
    # not the packed 1 and 7: without them every Kotlin def had no position and the contract was empty
    single = _field(8, _field(1, 4) + _field(2, 6) + _field(3, 9))  # line 4, cols 6..9
    multi_enc = _field(11, _field(1, 3) + _field(3, 7) + _field(4, 1))  # lines 3..7, start col 0 omitted
    typed = _field(2, "k f().") + _field(3, 1) + single + multi_enc
    multi = _field(9, _field(1, 5) + _field(2, 2) + _field(3, 6) + _field(4, 8))
    packed_wins = _field(1, _packed([1, 2, 3])) + _field(2, "k g().") + multi
    rangeless = _field(2, "k h().")
    doc = _field(1, "a.kt") + _field(2, typed) + _field(2, packed_wins) + _field(2, rangeless)
    _tool, (d,) = sc.read_index(_field(2, doc))
    assert [(o.symbol, o.range, o.enclosing) for o in d.occurrences] == [
        ("k f().", [4, 6, 9], [3, 0, 7, 1]),
        ("k g().", [1, 2, 3], []),  # the packed range stands; the typed one only fills a gap
    ]  # the occurrence with no range at all is dropped


def test_java_contract_follows_the_engine_naming_and_counts_only_calls(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "A.java").write_text(JAVA)
    c = sc.contract_from_index(_java_index(), tmp_path, "java")
    f = "src/A.java"
    # the constructor is named after its class, each overload keeps its own line, the anonymous
    # class's method is a def, and the bodyless `sig` is not
    assert c["defs"] == [[f, "A", 2], [f, "helper", 3], [f, "helper", 4], [f, "other", 5], [f, "run", 4]]
    assert c["edges"] == [
        [[f, "A", 2], [f, "helper", 3], 2],
        [[f, "A", 2], [f, "helper", 4], 2],
        [[f, "run", 4], [f, "other", 5], 4],  # the anonymous class's call, not helper(String)'s
    ]  # `A::other` is a method reference: no edge
    assert c["external"] == [[[f, "helper", 3], "println"]]
    assert (c["tool"], c["version"], c["files"]) == ("scip-java", "0.12.3", 1)


def test_typescript_names_constructors_and_const_bound_functions(tmp_path):
    ts = "export const f = (x: number) => g(x);\nexport function g(y: number) { return new K(); }\nclass K { constructor() {} }\n"
    (tmp_path / "a.ts").write_text(ts)
    p = "scip-typescript npm pkg 1.0.0 `a.ts`/"
    lines = ts.splitlines()

    def at(line: int, text: str) -> list[int]:
        s = lines[line].index(text)
        return [line, s, s + len(text)]

    occ = [
        _occ(at(0, "f"), p + "f.", True, [0, 13, 0, len(lines[0]) - 1]),
        _occ(at(0, "g"), p + "g()."),
        _occ(at(1, "g"), p + "g().", True, [1, 7, 1, len(lines[1])]),
        _occ(at(1, "K"), p + "K#"),
        _occ(at(2, "K"), p + "K#", True, [2, 0, 2, len(lines[2])]),
        _occ(at(2, "constructor"), p + "K#`<constructor>`().", True, [2, 10, 2, 26]),
    ]
    c = sc.contract_from_index(_index("a.ts", occ, []), tmp_path, "typescript")
    assert c["defs"] == [["a.ts", "constructor", 3], ["a.ts", "f", 1], ["a.ts", "g", 2]]
    assert c["edges"] == [[["a.ts", "f", 1], ["a.ts", "g", 2], 1], [["a.ts", "g", 2], ["a.ts", "constructor", 3], 2]]


def test_descriptors_parse_backticks_methods_and_types():
    assert sc._descriptors("scip-typescript npm zod 4.6.5 src/`util.ts`/assertEqual().") == [
        ("src", "/"),
        ("util.ts", "/"),
        ("assertEqual", "()."),
    ]
    assert sc._descriptors(P + "com/google/gson/JsonArray#`<init>`(+1).")[-2:] == [
        ("JsonArray", "#"),
        ("<init>", "()."),
    ]
    assert sc._name(P + "com/google/gson/JsonArray#`<init>`(+1).", "", "java") == "JsonArray"
    assert sc._name(P + "com/google/gson/JsonArray#add(+4).", "", "java") == "add"
    assert sc._name(P + "com/google/gson/JsonArray#elements.", "", "java") == "elements"  # a field: filtered by kind


def test_compare_reports_agreement_on_each_side():
    edge = lambda a, b: [["x.ts", a, 1], ["x.ts", b, 2], 1]  # noqa: E731
    a = {
        "tool": "tsc",
        "version": "6",
        "defs": [["x.ts", n, 1] for n in "fgh"],
        "edges": [edge("f", "g"), edge("f", "h")],
    }
    b = {
        "tool": "scip-typescript",
        "version": "0.4",
        "defs": [["x.ts", n, 1] for n in "fgh"],
        "edges": [edge("f", "g"), edge("g", "h")],
    }
    text = sc.compare(a, b)
    assert "| in both | 1 | 1 |" in text and "| only here | 1 | 1 |" in text
    assert "x.ts:f -> x.ts:h" in text and "x.ts:g -> x.ts:h" in text


TT = (
    "class T<X> {\n"  # 0
    "  protected T() { }\n"  # 1
    "  private T(Map<String, X> m) { }\n"  # 2: a comma inside the parameter's type
    "  void use() { new T<String>() { }; new T<String>(m) { }; }\n"  # 3: anonymous subclasses
    "}\n"
)


def test_anonymous_class_reference_picks_the_constructor_by_argument_count(tmp_path):
    # #4124: `new T<X>() { }` references the CLASS `T#`, not a constructor. With two
    # constructors, a one-entry map sent every such reference to the last one; scip-java's
    # side then called the engine's right `T()` link a wrong overload (137 on gson).
    (tmp_path / "T.java").write_text(TT)
    lines = TT.splitlines()

    def at(line: int, text: str, nth: int = 0) -> list[int]:
        start = -1
        for _ in range(nth + 1):
            start = lines[line].index(text, start + 1)
        return [line, start, start + len(text)]

    whole = lambda n: [n, 2, n, len(lines[n])]  # noqa: E731
    cls, c0, c1, use = P + "T#", P + "T#`<init>`().", P + "T#`<init>`(+1).", P + "T#use()."
    occ = [
        _occ(at(1, "T"), c0, True, whole(1)),
        _occ(at(2, "T"), c1, True, whole(2)),
        _occ(at(3, "use"), use, True, whole(3)),
        _occ(at(3, "T", 0), cls),
        _occ(at(3, "T", 1), cls),
    ]
    syms = [_sym(c0, 9, "<init>"), _sym(c1, 9, "<init>"), _sym(use, 26), _sym(cls, 7)]
    c = sc.contract_from_index(_index("T.java", occ, syms), tmp_path, "java")
    assert c["edges"] == [[["T.java", "use", 4], ["T.java", "T", 2], 4], [["T.java", "use", 4], ["T.java", "T", 3], 4]]


def test_arg_count_skips_type_arguments_literals_and_nesting():
    assert sc._arg_count(["<String>() { }"], 0, 0) == 0
    assert sc._arg_count(["(a, f(b, c), \"x,y\", ',')"], 0, 0) == 4
    assert sc._arg_count(["(Map<String, X> m, int n)"], 0, 0, declaration=True) == 2
    assert sc._arg_count(["(", "  a,", "  b)"], 0, 0) == 2  # across lines
    assert sc._arg_count([" = 1;"], 0, 0) is None


RUST = (
    "struct S;\n"  # 0
    "trait T {\n"  # 1
    "    fn sig(&self);\n"  # 2: no default body
    "    fn dflt(&self) { helper::<u8>(1); }\n"  # 3: turbofish call
    "}\n"  # 4
    "impl S {\n"  # 5
    "    fn new() -> S { S }\n"  # 6
    '    fn go(&self) { Self::new(); println!("x"); let _ = Vec::<u8>::len(&v); }\n'  # 7
    "}\n"  # 8
    "fn helper<X>(x: X) { let f = go; }\n"  # 9: `go` as a value, not a call
)
RP = "rust-analyzer cargo demo 0.1.0 "


@pytest.mark.parametrize("enclose", [True, False], ids=["enclosing_range", "no_enclosing_range"])
def test_rust_contract_names_impl_methods_and_skips_bodyless_trait_methods(tmp_path, enclose):
    # rust-analyzer 1.90.0 emits no enclosing_range at all: the extent is read from the source
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text(RUST)
    lines = RUST.splitlines()

    def at(line: int, text: str, nth: int = 0) -> list[int]:
        start = -1
        for _ in range(nth + 1):
            start = lines[line].index(text, start + 1)
        return [line, start, start + len(text)]

    whole = lambda n: [n, 4, n, len(lines[n])] if enclose else None  # noqa: E731
    sig, dflt, new, go = RP + "T#sig().", RP + "T#dflt().", RP + "impl#[`S`]new().", RP + "impl#[`S`]go()."
    helper = RP + "helper()."
    occ = [
        _occ(at(2, "sig"), sig, True, whole(2)),
        _occ(at(3, "dflt"), dflt, True, whole(3)),
        _occ(at(3, "helper"), helper),
        _occ(at(6, "new"), new, True, whole(6)),
        _occ(at(7, "go"), go, True, whole(7)),
        _occ(at(7, "new"), new),
        _occ(at(7, "println"), "rust-analyzer cargo std 1.90.0 macros/println!"),
        _occ(at(7, "len"), "rust-analyzer cargo alloc 1.90.0 vec/Vec#len()."),
        _occ([9, 3, 9, 9], helper, True, [9, 0, 9, len(lines[9])] if enclose else None),
        _occ(at(9, "go"), go),
    ]
    syms = [
        _sym(sig, 26),
        _sym(dflt, 26),
        _sym(new, 26),
        _sym(go, 26),
        _sym(helper, 17),
        _sym("rust-analyzer cargo alloc 1.90.0 vec/Vec#len().", 26),
    ]
    index = _index("src/lib.rs", occ, syms)
    c = sc.contract_from_index(index, tmp_path, "rust")
    f = "src/lib.rs"
    # `sig` has no body so it is no def; the macro and the `go` value are not call edges
    assert c["defs"] == [[f, "dflt", 4], [f, "go", 8], [f, "helper", 10], [f, "new", 7]]
    assert c["edges"] == [[[f, "dflt", 4], [f, "helper", 10], 4], [[f, "go", 8], [f, "new", 7], 8]]
    assert c["external"] == [[[f, "go", 8], "len"]]


def test_rust_descriptors_keep_a_quoted_slice_type_whole():
    sym = RP + "impl#[`[u8]`]first()."
    assert sc._descriptors(sym)[-1] == ("first", "().")
    assert sc._name(sym, "", "rust") == "first"


def test_rust_symbols_of_real_rust_analyzer_output_keep_their_method_name():
    # shapes read from `rust-analyzer scip` on serde-rs/json (1.90.0): a generic inherent impl,
    # a trait impl, a free fn, a nested-module method
    for sym, name in (
        (RP + "de/impl#[`Deserializer<R>`]peek().", "peek"),
        (RP + "error/impl#[Error][Error]custom().", "custom"),
        (RP + "value/de/impl#[`Value`][`Deserializer<'de>`]deserialize_any().", "deserialize_any"),
        (RP + "ser/invalid_number().", "invalid_number"),
    ):
        assert sc._name(sym, "", "rust") == name


def test_rust_enclosing_reads_the_extent_of_a_fn_from_source():
    src = [
        "fn a(x: [u8; 4]) -> u32 {",  # 0: `;` inside [] is not a terminator
        '    let s = "}{"; let c = \'{\'; let r = r#"}"#; // }',  # 1: braces in a string, char, raw string, comment
        '    /* } /* } */ } */ let l: &\'static str = "";',  # 2: nested block comment, a lifetime
        "    if x { 1 } else { 2 }",  # 3
        "}",  # 4
        "trait T { fn decl(&self) -> [u8; 2]; fn d(&self) {} }",  # 5
    ]
    end = lambda n, name: src[n].index(name) + len(name)  # noqa: E731
    assert sc._rust_enclosing(src, (0, 4)) == [0, 4, 4, 1]
    # a bodyless declaration ends at its `;`, so it has no body; the next fn on the line does
    assert sc._has_body(src, sc._rust_enclosing(src, (5, end(5, "decl"))), (5, end(5, "decl"))) is False
    d = src[5].rindex("fn d") + 4
    assert sc._rust_enclosing(src, (5, d)) == [5, d, 5, len(src[5]) - 2]
    assert sc._rust_enclosing(["fn open() {", "    x"], (0, 7)) == []  # unterminated


# ------------------------------------------------------------------- Python (scip-python, #3641)

PY = (
    "@deco(factory())\n"  # 0: a decorator runs outside the function it decorates
    "def f(x):\n"  # 1
    "    C()\n"  # 2: a class call is its __init__
    "    isinstance(x, C)\n"  # 3: a class reference is not
    "class C:\n"  # 4
    "    def __init__(self): pass\n"  # 5: a one-line body, no braces
    "@overload\n"  # 6
    "def g(x: int): ...\n"  # 7: the only `def g` scip-python marks as a definition
    "def g(x):\n"  # 8: the implementation, indexed as a reference
    "    f(x)\n"  # 9
    "def use():\n"  # 10
    "    g(1)\n"  # 11
    "class D:\n"  # 12
    "    def api(self):\n"  # 13
    "        def api():\n"  # 14: scip-python gives it the method's symbol
    "            self.api()\n"  # 15
    "        return api\n"  # 16
)
PYS = "scip-python python p 1 `m`/"
F, G, USE, CLS, INIT, DECO, API = (
    PYS + s for s in ("f().", "g().", "use().", "C#", "C#__init__().", "factory().", "D#api().")
)


def _py_contract(tmp_path):
    (tmp_path / "m.py").write_text(PY)
    lines = PY.splitlines()

    def occ(line, text, symbol, extent=None):
        start = lines[line].rindex(text)
        return _occ([line, start, start + len(text)], symbol, extent is not None, extent)

    occurrences = [
        occ(0, "factory", DECO),
        occ(1, "f", F, [0, 0, 3, len(lines[3])]),  # the extent starts at the `@`
        occ(2, "C", CLS),
        occ(3, "C", CLS),
        occ(5, "__init__", INIT, [5, 4, 5, len(lines[5])]),
        occ(7, "g", G, [6, 0, 7, len(lines[7])]),
        occ(8, "g", G),
        occ(9, "f", F),
        occ(10, "use", USE, [10, 0, 11, len(lines[11])]),
        occ(11, "g", G),
        occ(13, "api", API, [13, 4, 16, len(lines[16])]),
        occ(14, "api", API, [14, 8, 15, len(lines[15])]),
        occ(15, "api", API),
    ]
    return sc.contract_from_index(_index("m.py", occurrences, []), tmp_path, "python")


def _edges(contract):
    return {(a[1], a[2], b[1], b[2]) for a, b, _line in contract["edges"]}


def test_python_extents_need_no_braces_and_exclude_decorators(tmp_path):
    contract = _py_contract(tmp_path)
    assert ["m.py", "f", 2] in contract["defs"] and ["m.py", "__init__", 6] in contract["defs"]
    assert ("f", 2, "__init__", 6) in _edges(contract)
    assert not [e for e in _edges(contract) if "factory" in e]
    assert [e for e in _edges(contract) if e[0] == "f"] == [("f", 2, "__init__", 6)]


def test_python_redefinition_has_a_body_and_takes_the_calls(tmp_path):
    edges = _edges(_py_contract(tmp_path))
    assert ("g", 9, "f", 2) in edges  # the implementation's calls are not lost
    assert ("use", 11, "g", 9) in edges  # and callers reach it, not the overload stub


def test_python_nested_def_does_not_steal_the_method_symbol(tmp_path):
    assert ("api", 15, "api", 14) in _edges(_py_contract(tmp_path))


def test_one_sided_buckets_say_why_the_other_side_has_no_edge():
    def side(defs, edges):
        key = lambda n: ["x.py", n, 1]  # noqa: E731
        return {"defs": [key(n) for n in defs], "edges": [[key(a), key(b), 1] for a, b in edges]}

    a = side("fgh", [("f", "g"), ("g", "h"), ("h", "f")])
    b = side("gh", [])
    got = sc.one_sided(a, b)
    assert [(r[1], r[3]) for r in got["caller is not a def there"]] == [("f", "g")]
    assert [(r[1], r[3]) for r in got["callee is not a def there"]] == [("h", "f")]
    assert [(r[1], r[3]) for r in got["both are defs there, no edge"]] == [("g", "h")]
    a.update(tool="pyan", version="2")
    b.update(tool="scip-python", version="0.6")
    assert "| only here: caller is not a def on the other side | 1 | 0 |" in sc.compare(a, b)


# ------------------------------------------------------------------- Go (scip-go, #10127)

GO = (
    "func init() { setup() }\n"  # 0
    "func setup() {}\n"  # 1
    "func init() { gen[int](1) }\n"  # 2: every init shares one symbol
    "func gen[T any](v T) {}\n"  # 3
    "func (s *S) Ptr() { s.Val() }\n"  # 4
    "func (s S) Val() {}\n"  # 5
    "func asm()\n"  # 6: no body, no def
    "func run(i I, hook func()) {\n"  # 7
    "    go func() { setup() }()\n"  # 8: a closure's calls belong to the named func
    "    i.Do()\n"  # 9: an interface method is not a def
    "    hook()\n"  # 10: a func value has no static callee
    '    _ = S(len("x"))\n'  # 11: a conversion is not a call; scip-go indexes no builtin
    "    fmt.Println(setup, gen[int])\n"  # 12: references without a call
    "    gen[map[string]int](nil)\n"  # 13: nested type arguments
    "    asm()\n"  # 14
    "}\n"
)
GOS = "scip-go gomod m v1 `m`/"


def _go_contract(tmp_path):
    (tmp_path / "m.go").write_text(GO)
    lines = GO.splitlines()
    names = {"init": "init().", "setup": "setup().", "gen": "gen().", "Ptr": "S#Ptr().", "Val": "S#Val()."}
    names.update(asm="asm().", run="run().", Do="I#Do.", S="S#")
    syms = {name: GOS + tail for name, tail in names.items()}
    syms["Println"] = "scip-go gomod std go1.26 fmt/Println()."
    syms["hook"] = "local 0"
    kinds = {"init": 17, "setup": 17, "gen": 17, "Ptr": 26, "Val": 26, "asm": 17, "run": 17, "Do": 67}

    def occ(line, text, extent=None, last=False):
        start = lines[line].rindex(text) if last else lines[line].index(text)
        return _occ([line, start, start + len(text)], syms[text], extent is not None, extent)

    def whole(line, end=None):
        end = line if end is None else end
        return [line, 0, end, len(lines[end])]

    occurrences = [
        occ(0, "init", whole(0)),
        occ(0, "setup"),
        occ(1, "setup", whole(1)),
        occ(2, "init", whole(2)),
        occ(2, "gen"),
        occ(3, "gen", whole(3)),
        occ(4, "Ptr", whole(4)),
        occ(4, "Val"),
        occ(5, "Val", whole(5)),
        occ(6, "asm", whole(6)),
        occ(7, "run", whole(7, 15)),
        occ(8, "setup"),
        occ(9, "Do"),
        occ(10, "hook"),
        occ(11, "S"),
        occ(12, "Println"),
        occ(12, "setup"),
        occ(12, "gen"),
        occ(13, "gen"),
        occ(14, "asm"),
    ]
    symbols = [_sym(syms[name], kind) for name, kind in kinds.items()]
    return sc.contract_from_index(_index("m.go", occurrences, symbols), tmp_path, "go")


def test_go_defs_are_funcs_with_bodies_and_every_init_is_one(tmp_path):
    defs = {(d[1], d[2]) for d in _go_contract(tmp_path)["defs"]}
    assert defs == {("init", 1), ("setup", 2), ("init", 3), ("gen", 4), ("Ptr", 5), ("Val", 6), ("run", 8)}


def test_go_edges_follow_generic_method_and_closure_calls_only(tmp_path):
    contract = _go_contract(tmp_path)
    assert _edges(contract) == {
        ("init", 1, "setup", 2),
        ("init", 3, "gen", 4),
        ("Ptr", 5, "Val", 6),
        ("run", 8, "setup", 2),
        ("run", 8, "gen", 4),
    }
    assert {e[1] for e in contract["external"]} == {"Println"}


# ----------------------------------------------------------------------------- scip-clang (C and C++, #10127)


def _clang_contract(tmp_path, lang, files, specs):
    """`files`: path -> source; `specs`: (path, needle, symbol, is_definition[, nth]). A reference is placed
    where the needle is, as scip-clang places it; a definition's range is its name, never its extent."""
    docs = []
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
        occs = []
        for p, needle, symbol, definition, *nth in specs:
            if p != path:
                continue
            ctx, _bar, name = needle.partition("|")
            if not name:
                ctx, name = needle, needle
            at = -1
            for _ in range((nth or [0])[0] + 1):
                at = text.index(ctx, at + 1)
            at += ctx.index(name)
            needle = name
            line = text.count("\n", 0, at)
            col = at - (text.rfind("\n", 0, at) + 1)
            occs.append(_occ([line, col, col + len(needle)], symbol, definition))
        doc = _field(1, path) + b"".join(_field(2, o) for o in occs)
        docs.append(_field(2, doc))
    index = _field(1, _field(2, _field(1, "scip-clang") + _field(2, "0.4.3"))) + b"".join(docs)
    return sc.contract_from_index(index, tmp_path, lang)


def _clang(name):
    return f"cxx . . $ {name}"


C_SOURCE = (
    "int proto(int);\n"  # 0: a prototype is no def
    "int add(int a) { return a; }\n"  # 1
    "static int s(void) { char c = '}'; const char *t = \"}{\"; /* } */ return add(1); }\n"  # 2: braces that are not code
    'void run(void) { int (*fp)(int) = add; fp(1); s(); proto(2); printf("x"); }\n'  # 3
    "TEST_IMPL(kill) {\n"  # 4: defines run_test_kill
    "  add(3);\n"
    "  CHECK(start(h, on_close));\n"  # 6: on_close is passed, start is called
    "  FINISH(h);\n"  # 7: the macro's own body calls finish
    "}\n"
    "void on_close(void) {}\n"
    "void start(int h, void (*cb)(void)) {}\n"
    "void finish(int h) {}\n"
)


def _c_specs():
    return [
        ("m.c", "proto|proto", _clang("proto(h1)."), True),
        ("m.c", "int add|add", _clang("add(h2)."), True),
        ("m.c", "int s(|s", _clang("s(h3)."), True),
        ("m.c", "void run|run", _clang("run(h4)."), True),
        ("m.c", "return add|add", _clang("add(h2)."), False),
        ("m.c", "= add|add", _clang("add(h2)."), False),
        ("m.c", "fp(1)|fp", "local 0", False),
        ("m.c", " s();|s", _clang("s(h3)."), False),
        ("m.c", "proto(2)|proto", _clang("proto(h1)."), False),
        ("m.c", "printf", _clang("printf(h5)."), False),
        ("m.c", "TEST_IMPL", _clang("run_test_kill(h6)."), True),
        ("m.c", "  add(3)|add", _clang("add(h2)."), False),
        ("m.c", "CHECK(start|CHECK", _clang("start(h7)."), False),
        ("m.c", "CHECK(start|CHECK", _clang("on_close(h8)."), False),
        ("m.c", "FINISH", _clang("finish(h9)."), False),
        ("m.c", "void on_close|on_close", _clang("on_close(h8)."), True),
        ("m.c", "void start|start", _clang("start(h7)."), True),
        ("m.c", "void finish|finish", _clang("finish(h9)."), True),
    ]


def _c_contract(tmp_path):
    return _clang_contract(tmp_path, "c", {"m.c": C_SOURCE}, _c_specs())


def test_c_defs_have_bodies_and_a_def_macro_names_its_argument(tmp_path):
    defs = {(d[1], d[2]) for d in _c_contract(tmp_path)["defs"]}
    assert defs == {("add", 2), ("s", 3), ("run", 4), ("kill", 5), ("on_close", 10), ("start", 11), ("finish", 12)}


def test_c_edges_skip_pointers_and_bare_references_and_braces_in_strings(tmp_path):
    contract = _c_contract(tmp_path)
    assert _edges(contract) == {
        ("s", 3, "add", 2),  # a `}` in a char, a string and a comment did not end `s`
        ("run", 4, "s", 3),  # `= add;` and `fp(1)` are no calls to `add`
        ("kill", 5, "add", 2),
        ("kill", 5, "start", 11),
        ("kill", 5, "finish", 12),  # a name the macro's arguments do not hold is the macro body's
    }  # `on_close` is only passed to `start` inside CHECK(...): no edge
    assert {e[1] for e in contract["external"]} == {"printf"}  # a prototype is no def, so `proto(2)` is no edge


def test_c_a_static_name_in_two_files_links_each_callers_own_body(tmp_path):
    files = {"a.c": "static int h(void) { return 1; }\nint fa(void) { return h(); }\n"}
    files["b.c"] = "static int h(void) { return 2; }\nint fb(void) { return h(); }\n"
    sym = _clang("h(h1).")
    specs = [(p, n, s, d, *r) for p in files for n, s, d, r in ((("h"), sym, True, []), ("h", sym, False, [1]))]
    specs += [("a.c", "fa", _clang("fa(h2)."), True), ("b.c", "fb", _clang("fb(h3)."), True)]
    contract = _clang_contract(tmp_path, "c", files, specs)
    assert {(a[0], a[1], b[0], b[1]) for a, b, _ in contract["edges"]} == {
        ("a.c", "fa", "a.c", "h"),
        ("b.c", "fb", "b.c", "h"),
    }


def test_c_a_call_links_only_the_bodies_of_its_own_build(tmp_path):
    body = "int f(void) { return 0; }\n"
    files = {"src/unix/f.c": body, "src/win/f.c": body, "src/u.c": "void u(void) { f(); }\n"}
    files["src/w.c"] = "#ifdef _WIN32\n#endif\nvoid w(void) { f(); }\n"  # names _WIN32: built both ways
    files["src/win/g.c"] = "void g(void) { f(); }\n"
    sym = _clang("f(h1).")
    specs = [("src/unix/f.c", "f", sym, True), ("src/win/f.c", "f", sym, True)]
    specs += [(p, "{ f|f", sym, False) for p in ("src/u.c", "src/w.c", "src/win/g.c")]
    specs += [("src/u.c", "u", _clang("u(h2)."), True), ("src/w.c", "w", _clang("w(h3)."), True)]
    specs += [("src/win/g.c", "g", _clang("g(h4)."), True)]
    got = {(a[1], b[0]) for a, b, _ in _clang_contract(tmp_path, "c", files, specs)["edges"]}
    assert got == {("u", "src/unix/f.c"), ("w", "src/unix/f.c"), ("w", "src/win/f.c"), ("g", "src/win/f.c")}


CPP_SOURCE = (
    "struct Foo {\n"  # 0
    "  Foo(int a) : x{a} { init(); }\n"  # 1: a braced member initialiser is not the body
    "  ~Foo() { cleanup(); }\n"  # 2
    "  bool operator==(const Foo&) const { return true; }\n"  # 3
    "  Foo() = default;\n"  # 4: no body
    "  void out();\n"  # 5
    "  int x;\n"  # 6
    "};\n"
    "void Foo::out() { init<int>(); }\n"  # 8: defined outside its class, a template call
    "void user() { Foo f{1}; Foo g(2); f == g; }\n"  # 9: a constructor and an operator run without `(`
    "void init() {}\n"
    "void cleanup() {}\n"
)


def _cpp_contract(tmp_path):
    foo = "Foo#"
    specs = [
        ("m.cc", "  Foo(int|Foo", _clang(foo + "Foo(h1)."), True),
        ("m.cc", "{ init|init", _clang("init(h2)."), False),
        ("m.cc", "  ~Foo|~Foo", _clang(foo + "`~Foo`(h3)."), True),
        ("m.cc", "{ cleanup|cleanup", _clang("cleanup(h4)."), False),
        ("m.cc", "operator==|operator==", _clang(foo + "`operator==`(h5)."), True),
        ("m.cc", "  Foo() =|Foo", _clang(foo + "Foo(h6)."), True),
        ("m.cc", "Foo::out|out", _clang(foo + "out(h7)."), True),
        ("m.cc", "init<int>|init", _clang("init(h2)."), False),
        ("m.cc", "void user|user", _clang("user(h8)."), True),
        ("m.cc", "Foo f{|Foo", _clang(foo + "Foo(h1)."), False),
        ("m.cc", "Foo g(|Foo", _clang(foo + "Foo(h1)."), False),
        ("m.cc", "f == g|==", _clang(foo + "`operator==`(h5)."), False),
        ("m.cc", "void init|init", _clang("init(h2)."), True),
        ("m.cc", "void cleanup|cleanup", _clang("cleanup(h4)."), True),
    ]
    return _clang_contract(tmp_path, "cpp", {"m.cc": CPP_SOURCE}, specs)


def test_cpp_names_follow_clang_callgraph(tmp_path):
    defs = {(d[1], d[2]) for d in _cpp_contract(tmp_path)["defs"]}
    assert ("Foo", 2) in defs and ("~Foo", 3) in defs and ("operator==", 4) in defs
    assert ("Foo::out", 9) in defs and ("user", 10) in defs
    assert not any(line == 5 for _name, line in defs)  # `Foo() = default;` has no body


def test_cpp_calls_run_a_constructor_or_an_operator_without_parentheses(tmp_path):
    edges = _edges(_cpp_contract(tmp_path))
    assert ("Foo", 2, "init", 11) in edges  # `: x{a} {` : the body is after the initialiser
    assert ("~Foo", 3, "cleanup", 12) in edges
    assert ("Foo::out", 9, "init", 11) in edges  # `init<int>(`
    assert ("user", 10, "Foo", 2) in edges and ("user", 10, "operator==", 4) in edges


def test_clang_symbols_one_function_spelled_two_ways_is_one(tmp_path):
    files = {
        "t.cc": "template <class T> struct Box {\n  Box(T v) { go(); }\n};\nvoid go() {}\nvoid use() { Box<int> b(1); }\n"
    }
    specs = [
        ("t.cc", "  Box(T|Box", _clang("Box#`Box<T>`(h1)."), True),
        ("t.cc", "{ go|go", _clang("go(h2)."), False),
        ("t.cc", "void go|go", _clang("go(h2)."), True),
        ("t.cc", "void use|use", _clang("use(h3)."), True),
        ("t.cc", "Box<int> b|Box", _clang("Box#Box(h1)."), False),
    ]
    got = _edges(_clang_contract(tmp_path, "cpp", files, specs))
    assert ("use", 5, "Box", 2) in got and ("Box", 2, "go", 4) in got


def test_compdb_lists_each_platform_build_of_a_c_file(tmp_path):
    import shutil

    if not shutil.which("gcc"):
        pytest.skip("no host gcc")
    import scip_lang

    (tmp_path / "src" / "win").mkdir(parents=True)
    (tmp_path / "src" / "a.c").write_text("#ifdef _WIN32\n#endif\nint a(void) { return 0; }\n")
    (tmp_path / "src" / "b.c").write_text("int b(void) { return 0; }\n")
    (tmp_path / "src" / "win" / "c.c").write_text("int c(void) { return 0; }\n")
    builds = {}
    for entry in scip_lang.compile_commands(tmp_path, "c"):
        builds.setdefault(Path(entry["file"]).name, []).append(entry["arguments"])
    assert len(builds["a.c"]) == 2 and "-D_WIN32" in builds["a.c"][1] and "-D_WIN32" not in builds["a.c"][0]
    assert len(builds["b.c"]) == 1 and "-D_WIN32" not in builds["b.c"][0]
    assert len(builds["c.c"]) == 1 and "-D_MSC_VER=1800" in builds["c.c"][0] and "-D_WIN32" in builds["c.c"][0]
    assert all(os.path.isabs(a[0]) and "-ferror-limit=0" in a for args in builds.values() for a in args)
