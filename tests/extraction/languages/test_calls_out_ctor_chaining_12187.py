"""#12187 (ruling of 2026-12-28, #12170): constructor chaining is a call wherever it reaches a real constructor.
C# `: base(..)` / `: this(..)`, Kotlin `: super(..)` / `: this(..)`, Swift `super.init` / `self.init`. A
delegation that reaches no constructor unit (a parent outside the repo, a Kotlin primary constructor) draws no
edge, and the same words elsewhere stay as they were."""

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _parse(lang, path, src):
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(src, "")
    classes = out.get("classes", [])
    for c in classes:
        c.setdefault("inheritance", [])
    return {"path": path, "lang_id": lang, "functions": out["functions"], "classes": classes}


def _resolve(lang, files):
    parsed = [_parse(lang, path, src) for path, src in files.items()]
    sites, _ = resolve_calls(parsed)
    return {(f["path"], fn["start_line"]): fn for f in parsed for fn in f["functions"]}, sites


def _edges(sites, callee):
    """(caller line, target file, target line) of every site of `callee` that has a target."""
    return sorted(
        (s["src_line"], s["dst_path"], s["dst_line"]) for s in sites if s["callee"] == callee and s["dst_path"]
    )


CSHARP = {
    "Base.cs": "public class Base {\n    public Base(int a) { }\n}\n",
    "IThing.cs": "public interface IThing {\n    void Go();\n}\n",
    "Sub.cs": (
        "public class Sub : Base, IThing {\n"
        "    public Sub(int a) : base(a) { Go(); }\n"
        "    public Sub() : this(1) { }\n"
        "    public void Go() { base.ToString(); var x = base[0]; }\n"
        "}\n"
    ),
    "Err.cs": "public class Err : Exception, IThing {\n    public Err(string m) : base(m) { }\n}\n",
}


def test_csharp_base_and_this_are_calls():
    fns, sites = _resolve("csharp", CSHARP)
    assert fns[("Sub.cs", 2)]["calls_out_to"] == ["Go", "Base"]
    assert _edges(sites, "Base") == [(2, "Base.cs", 2)]
    assert fns[("Sub.cs", 3)]["calls_out_to"] == ["Sub"]
    assert _edges(sites, "Sub") == [(3, "Sub.cs", 2)]


def test_csharp_base_member_and_indexer_are_not_constructor_calls():
    fns, _ = _resolve("csharp", CSHARP)
    assert fns[("Sub.cs", 4)]["calls_out_to"] == ["ToString"]
    assert fns[("Sub.cs", 4)]["calls_out_qualifiers"] == {"ToString": ["base"]}


def test_csharp_parent_outside_the_repo_leaves_no_call():
    # the interface in the base list is not the parent constructor either
    fns, _ = _resolve("csharp", CSHARP)
    assert fns[("Err.cs", 2)]["calls_out_to"] == []


def test_csharp_classes_sharing_a_name_by_arity_give_no_guess():
    # `It<T, K> : It<T>` and `It<T> : Base` are recorded under one name, so the parent of `base()` is unknown
    files = {
        "Base.cs": "class Base {\n    public Base() { }\n}\n",
        "It.cs": (
            "class It<T> : Base {\n    public It() { }\n}\n"
            "class It<T, K> : It<T> {\n    public It(int k) : base() { }\n}\n"
        ),
    }
    fns, sites = _resolve("csharp", files)
    assert _edges(sites, "Base") == []
    assert fns[("It.cs", 5)]["calls_out_to"] == []


KOTLIN = (
    "class A(val x: Int) {\n"  # 1
    "    constructor() : this(1) {\n"  # 2: to the primary constructor
    "        go()\n"
    "    }\n"
    "    constructor(a: Int, b: Int) : this(a) { }\n"  # 5: to the primary constructor
    "    constructor(a: Int, b: Int, c: Int) : this(a, b) { }\n"  # 6: to line 5
    "    fun go() { }\n"
    "}\n"
)


def test_kotlin_this_delegation_is_a_call():
    fns, sites = _resolve("kotlin", {"A.kt": KOTLIN})
    for line in (2, 5, 6):
        assert fns[("A.kt", line)]["calls_out_qualifiers"]["constructor"] == ["this"]
    assert fns[("A.kt", 2)]["calls_out_to"] == ["constructor", "go"]
    # the body's braces are not a trailing lambda, so they add no argument
    assert fns[("A.kt", 2)]["calls_out_arities"]["constructor"] == [1]
    assert _edges(sites, "constructor") == [(6, "A.kt", 5)]


def test_kotlin_delegation_does_not_cross_classes():
    src = "class A(x: Int) {\n    constructor() : this(1) { }\n}\nclass B(y: Int) {\n    constructor(a: Int, b: Int) : this(a) { }\n}\n"
    _, sites = _resolve("kotlin", {"T.kt": src})
    assert _edges(sites, "constructor") == []


def test_kotlin_super_delegation_is_recorded():
    src = "class B : A {\n    constructor(a: Int) : super(a) { }\n}\n"
    fns, _ = _resolve("kotlin", {"B.kt": src})
    assert fns[("B.kt", 2)]["calls_out_to"] == ["super"]


def test_kotlin_this_after_elvis_is_not_delegation():
    src = "class O {\n    constructor() {\n        val y = make() ?: this(1)\n    }\n}\n"
    fns, _ = _resolve("kotlin", {"O.kt": src})
    assert fns[("O.kt", 2)]["calls_out_to"] == ["make"]


SWIFT = (
    "class S {\n"  # 1
    "    convenience init() {\n"  # 2
    "        self.init(a: 1)\n"
    "    }\n"
    "    init(a: Int) {\n"  # 5
    "        super.init(a: a)\n"
    "    }\n"
    "}\n"
    "struct T {\n"
    "    init(b: Int) {\n"  # 10
    "        self = Self.init()\n"
    "    }\n"
    "}\n"
    "func f() { f() }\n"  # 14
)


def test_swift_self_and_super_init_are_calls():
    fns, sites = _resolve("swift", {"a.swift": SWIFT})
    assert fns[("a.swift", 2)]["calls_out_to"] == ["init"]
    assert fns[("a.swift", 2)]["calls_out_qualifiers"] == {"init": ["self"]}
    assert fns[("a.swift", 5)]["calls_out_qualifiers"] == {"init": ["super"]}
    assert _edges(sites, "init") == [(2, "a.swift", 5)]


@pytest.mark.parametrize("line", [10, 14])
def test_swift_other_self_named_calls_are_still_recursion(line):
    fns, _ = _resolve("swift", {"a.swift": SWIFT})
    assert fns[("a.swift", line)]["calls_out_to"] == []
