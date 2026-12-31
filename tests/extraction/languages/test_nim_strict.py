"""
Nim (#6572): `.nim` / `.nims` / `.nimble` are mapped, a `proc` / `func` / `method` / `iterator` / `template` /
`macro` / `converter` definition is a func_start sliced by indentation, an `object` / `enum` / `tuple` / `concept` /
`distinct` type is a class_start, and `import` / `from` / `include` name their module in `_dependency_capture`
(no import is read from a `#` comment, a `#[ ]#` block or a string). Every snippet is real Nim.
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_lens import LanguageDetector
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from _strict_harness import assert_redos_immune_all  # noqa: E402 # type: ignore
from _timing import assert_scales_linearly  # noqa: E402 # type: ignore

NIM = LANGUAGE_DEFINITIONS["nim"]
RULES = NIM["rules"]

SRC = (
    "# import hidden\n"
    "import std/os, strutils\n"
    "\n"
    "proc area*(r: float, s: float): float =\n"
    "  let k = 3.14\n"
    "  result = k * r * s\n"
    "\n"
    "func twice(x: int): int = x * 2\n"
    "\n"
    "iterator items(n: int): int =\n"
    "  for i in 0 ..< n:\n"
    "    yield i\n"
)


def _route(name: str, content: str) -> str:
    return LanguageDetector(LANGUAGE_DEFINITIONS, {}).focus(name, content)[0]


def _splice(content: str) -> dict:
    return StructuralExtractor("nim", LANGUAGE_DEFINITIONS).splice(content, "")


def _hits(rule: str, content: str) -> list[str]:
    return [m.group(0).strip() for m in RULES[rule].finditer(content)]


def _starts(content: str) -> list[str]:
    return [m.group(1) for m in RULES["func_start"].finditer(content)]


def test_nim_extensions_route_to_nim():
    for name in ("src/a.nim", "tasks.nims", "pkg.nimble"):
        assert _route(name, SRC) == "nim", name


def test_routines_are_units_with_indentation_spans():
    assert _starts(SRC) == ["area", "twice", "items"]
    assert [m.group(1) for m in RULES["args"].finditer(SRC)] == ["r: float, s: float", "x: int", "n: int"]
    spans = {f["name"]: (f["start_line"], f["end_line"]) for f in _splice(SRC)["functions"]}
    assert spans["area"][0] == 4 and spans["area"][1] >= 6
    assert spans["items"][0] == 10


def _line(content: str, needle: str) -> int:
    return content[: content.index(needle)].count("\n") + 1


def _extents(content: str) -> dict:
    return {f["name"]: (f["start_line"], f["end_line"]) for f in _splice(content)["functions"]}


@pytest.mark.parametrize("keyword", ["proc", "func", "method", "iterator", "template", "macro", "converter"])
@pytest.mark.parametrize(
    "header",
    [
        "{kw} run(\n  a: int,\n  b: int\n) =",
        "{kw} run*(\n  a: int\n): Future[bool] {{.async.}} =",
        "{kw} run(a: int\n) {{.since: (1, 5, 1), effectsOf: a.}} =",
        "{kw} run*[\n  T\n](\n  a: T\n) =",
        "{kw} run(\n  cb: proc (x: int): int {{.closure.}}\n) =",
    ],
)
def test_a_wrapped_header_closing_at_the_def_indent_keeps_the_body(keyword, header):
    """#11125: the line that closes the parameter list is part of the header, not the dedent that ends the routine."""
    src = header.format(kw=keyword) + "\n  var x = 0\n  x += a\n\nproc next() =\n  discard\n"
    start, end = _extents(src)["run"]
    assert start == 1 and _line(src, "x += a") <= end < _line(src, "proc next")


def test_wrapped_headers_backticked_and_indented():
    src = "proc `+=`*(\n  a: var V, b: V\n) =\n  a.x += b.x\n"
    assert _extents(src)["`+=`"] == (1, 4)
    src = "when true:\n  method run(\n    a: int\n  ) =\n    echo a\n\necho 1\n"
    assert _extents(src)["run"][0] == 2 and _extents(src)["run"][1] >= 5


@pytest.mark.parametrize("inner", ["template", "proc"])
def test_a_nested_routine_keeps_the_outer_extent(inner):
    src = f"proc outer(\n  a: int\n) =\n  {inner} inner() =\n    discard\n  echo a\n\nproc next() =\n  discard\n"
    assert _line(src, "echo a") <= _extents(src)["outer"][1] < _line(src, "proc next")


def test_one_line_forward_and_unbalanced_headers_do_not_run_on():
    src = "proc a(x: int): int\nproc b(x: int): int = x\nproc c(x: int = f(\n\nproc d() =\n  discard\n"
    spans = _extents(src)
    assert spans["a"][1] < 2 and spans["b"][1] < 3 and spans["c"][1] < 5


def test_the_header_walk_is_linear():
    assert_scales_linearly(lambda n: _splice("proc a(\n  x: int\n) =\n  discard\n" * n), 150, 1200)


def test_func_start_forms():
    src = (
        "proc a() = discard\n"
        "proc b*[T](x: T): T = x\n"
        "func `+`*(a, b: V): V = a\n"
        "method m(self: Base) {.base.} =\n  discard\n"
        "template t(body: untyped) =\n  body\n"
        "macro mm(x: untyped): untyped =\n  x\n"
        "converter toS(x: int): string = $x\n"
        "proc forward(x: int): int\n"
        "  proc nested(y: int) =\n    discard\n"
        "proc `[]=`*(s: var S, i: int, v: int) = discard\n"
    )
    assert _starts(src) == ["a", "b", "`+`", "m", "t", "mm", "toS", "forward", "nested", "`[]=`"]


def test_pragma_prototypes_without_a_body_are_not_units():
    """#11125: an importc / magic prototype is implemented elsewhere and opens no body; a pragma before `=` still does."""
    src = (
        'func bitnot*[T: SomeInteger](x: T): T {.magic: "BitnotI".}\n'
        'proc c_puts(s: cstring): cint {.importc: "puts", header: "<stdio.h>".}  # libc\n'
        'proc lib(x: int) {.importc, dynlib: "libx.so".}\n'
        "proc real*(x: int): int {.inline, since: (1, 3).} =\n  x\n"
        'proc withBody(x: int) {.importc: "y".} = discard\n'
        "proc plain(x: int) {.inline.}\n"
    )
    assert _starts(src) == ["real", "withBody", "plain"]


def test_proc_types_and_non_definitions_are_not_units():
    src = (
        "type Cb = proc (x: int): int\n"
        "var f: proc(x: int)\n"
        "let g = proc (x: int): int = x\n"
        "# proc commented() = discard\n"
        "const proc_name = 1\n"
        'echo "proc fake() ="\n'
    )
    assert _starts(src) == []


TRY_PROC = (
    "proc tryProc(a: int): int =\n"
    "  try:\n"
    "    result = a\n"
    "  except ValueError:\n"
    "    result = 0\n"
    "  finally:\n"
    "    discard\n"
)


def test_an_exception_handler_is_not_a_branch():
    # branch contract corollary 1 (#8926): try / except / finally are not decisions.
    assert _hits("branch", TRY_PROC) == []


def test_a_real_decision_still_branches_beside_a_handler():
    src = TRY_PROC + "\nproc realIf(a: int): int =\n  if a > 1:\n    return 1\n  return 0\n"
    assert _hits("branch", src) == ["if"]


def test_boolean_operators_are_short_circuit_not_branch():
    src = "proc boolOps(a, b: bool): bool =\n  return a and b or a\n"
    assert _hits("branch", src) == []
    assert _hits("short_circuit", src) == ["and", "or"]


def test_classes_are_found():
    src = (
        "type\n"
        "  Point* = object\n"
        "    x, y: int\n"
        "  Color = enum red, green\n"
        "  Pair[T] = tuple[a, b: T]\n"
        "  Node = ref object of RootObj\n"
        "  Id = distinct int\n"
        "  Alias = int\n"
        "  Sized {.packed.} = object\n"
        "type Solo* = ptr object\n"
        "  Showable = concept x\n"
        "var notAType = object\n"
    )
    assert [m.group(1) for m in RULES["class_start"].finditer(src)] == [
        "Point",
        "Color",
        "Pair",
        "Node",
        "Id",
        "Sized",
        "Solo",
        "Showable",
    ]


def test_dependencies_capture_the_target():
    src = (
        "import std/os, strutils\n"
        "import std/[tables, sets]\n"
        "from strutils import split\n"
        "include ../common/defs\n"
        "import mypkg\n"
        "  import indented\n"
        "importantThing = 1\n"
    )
    got = [m.group(1) or m.group(2) or m.group(3) for m in RULES["_dependency_capture"].finditer(src)]
    assert got == [
        "std/os, strutils",
        "std/[tables, sets]",
        "strutils",
        "../common/defs",
        "mypkg",
        "indented",
    ]


def test_import_capture_blank_hides_comments_and_strings():
    src = (
        "# import Hidden1\n"
        "#[ block\n   import Hidden2\n]#\n"
        '"""\nimport Hidden3\n"""\n'
        'let s = "import Hidden4"\n'
        "import real\n"
    )
    blank = re.compile(NIM["import_capture_blank"])
    kept = blank.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), src)
    assert [m.group(1) or m.group(2) or m.group(3) for m in RULES["_dependency_capture"].finditer(kept)] == ["real"]


def test_safety_bypasses_and_high_risk():
    src = 'cast[int](p)\nunsafeAddr x\n{.push checks: off.}\n{.emit: "x".}\n{.warning[UnusedImport]: off.}\n'
    assert _hits("safety_bypasses", src) == [
        "cast[",
        "unsafeAddr",
        "{.push checks: off",
        "{.emit",
        "{.warning[UnusedImport]: off",
    ]
    assert _hits("high_risk_execution", "execCmd(c)\nexecProcess(c)\nstaticExec(c)\n") == [
        "execCmd",
        "execProcess",
        "staticExec",
    ]


def test_branches_and_case_arms():
    src = (
        "if a:\n  discard\nelif b:\n  discard\ncase x\nof 1: discard\ntype D = object of RootObj\nfor i in s: discard\n"
    )
    assert _hits("branch", src) == ["if", "elif", "case", "of", "for"]


def test_state_mutation_and_concurrency():
    assert _hits("state_mutation", "x += 1\ninc n\ns.add(1)\nif a <= b: discard\nif a == b: discard\n") == [
        "+=",
        "inc",
        ".add(",
    ]
    assert _hits("concurrency", "let t = spawn work()\nawait fetch()\nwithLock l:\n  discard\n") == [
        "spawn",
        "await",
    ]  # owner ruling 2026-12-26 (#12170): a lock is sync_locks', not concurrency's
    assert _hits("sync_locks", "withLock l:\n  discard\n") == ["withLock"]


def test_doc_pragmas_and_generics():
    assert _hits("doc", "## documented\n### banner\n# plain\n") == ["##"]
    assert _hits("decorators", "proc f() {.inline.} = discard\nproc g() {.raises: [].} = discard\n") == [
        "{.inline",
        "{.raises",
    ]
    assert len(_hits("generics", "proc f[T](x: T) = discard\nvar s: seq[int]\ntype B[T] = object\n")) == 2


def test_every_rule_survives_pathological_input():
    payloads = [
        "proc " + "a" * 20000 + "\n",
        "proc f" + "[" * 5000 + "\n",
        "proc f(" + "a, " * 5000 + "\n",
        "proc `" + "a" * 20000 + "\n",
        "type " + "A" * 20000 + " = \n",
        "type A[" + "T, " * 5000 + "\n",
        "import " + "a/" * 5000 + "\n",
        "#[" + "import " * 5000 + "\n",
        '"' + "a" * 30000 + "\n",
        "proc f " + "*" * 5000 + "\n",
        "  " * 5000 + "proc f\n",
        "{." + "a" * 20000 + "\n",
    ]
    pairs = [(rule, p) for rule in [r for r in RULES.values() if hasattr(r, "finditer")] for p in payloads]
    assert_redos_immune_all(pairs)
    assert re.compile(NIM["import_capture_blank"]).sub("", "#[" + "a" * 30000) is not None


def test_one_line_proc_and_operator_names_9200():
    # A one-line body is its own unit; a backticked operator proc keeps its backticks as its name.
    src = (
        "proc multi(x: int): int =\n"
        "  result = x + 1\n"
        "proc oneLiner(x: int): int = x * 2\n"
        "proc `+`(a, b: Foo): Foo =\n"
        "  a\n"
        "proc `==`(a, b: Foo): bool = true\n"
        "proc `[]`(a: Foo): int = 1\n"
        'proc `$`(a: Foo): string = "x"\n'
        "proc `*`(a, b: Foo): Foo = a\n"
    )
    names = sorted(f["name"] for f in _splice(src)["functions"])
    assert names == sorted(["multi", "oneLiner", "`+`", "`==`", "`[]`", "`$`", "`*`"])


# --- #10704: calls_out (`f(x)`, the command call `f x`, `m.f x`) ---------------------------------------------------

_CALLS_SRC = (
    "proc run*(x: int, y: string): int =\n"
    "  for i in 0 ..< x:\n"
    "    if i in [1, 2] and x > 3: continue\n"
    '    echo "hi", y\n'
    "  case x\n"
    "  of 1, 2: discard\n"
    '  else: raise newException(ValueError, "x")\n'
    "  var s = @[1]\n"
    "  s.add 3\n"
    "  util.twice 1\n"
    '  let z = parseInt "5"\n'
    "  let t = twice\n"
    "  result = x * 2\n"
)


def test_nim_calls_out_paren_and_command_calls():
    calls = _splice(_CALLS_SRC)["functions"][0]["calls_out_to"]
    assert set(calls) == {"echo", "newException", "add", "twice", "parseInt"}


def test_nim_calls_out_keywords_and_operators_are_no_calls():
    src = (
        "proc f(a: int): bool =\n"
        "  if a in items and a is int or not a:\n"
        "    return a div 2 == 1\n"
        "  for k in keys: discard\n"
        "  false\n"
    )
    assert _splice(src)["functions"][0]["calls_out_to"] == []


def test_nim_calls_out_declarations_are_no_calls():
    src = "type\n  Foo* = ref object of RootObj\n    name: string\n    a, b: int\n\nproc g*(x: Foo): int =\n  x.a\n"
    funcs = _splice(src)["functions"]
    assert funcs[0]["calls_out_to"] == []


def test_nim_calls_out_redos_immune():
    payloads = ["a" + " " * 20000 + "(", "a" + " " * 20000 + "b", "a " + "b " * 10000, "a." * 10000 + " 1"]
    assert_redos_immune_all([(RULES["calls_out"], p) for p in payloads])


def test_nim_encapsulation_is_a_stated_absence():
    """#12095: a routine without `*` is hidden by default, which is no marker (contract C5, as zig)."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    rules = LANGUAGE_DEFINITIONS["nim"]["rules"]
    assert "encapsulation" in rules
    assert rules["encapsulation"] is None


def test_nim_api_is_an_exported_routine_or_type():
    """#12095: `*` publishes a declaration. A library type in use, a route and an exported value do not declare one."""
    api = RULES["api"]
    for src in (
        "proc foo*(x: int) =",
        "func `+`*(a, b: V): V =",
        "  iterator items*[T](s: seq[T]): T =",
        "template t*(x: untyped) =",
        "  Request* = object",
        "  Deque*[T] = object",
        "  HashSet*[A] {.myShallow.} = object",
        "type Node* = ref NodeObj",
        "  Color* = distinct int",
    ):
        assert api.search(src), src
    for src in (
        "proc foo(x: int) =",
        "  Request = object",
        "  defaultInitialSize* = 4",
        "let c = newHttpClient()",
        "var s: AsyncHttpServer",
        'get "/":',
        "x = a * b",
        "  objectCount* = 1",
    ):
        assert not api.search(src), src


def test_nim_api_redos_immune():
    payloads = ["proc " + "a" * 40000, "a" * 40000 + "*", "a*" + "[" * 40000, "a*" + " " * 40000, "a* {." + "x" * 40000]
    assert_redos_immune_all([(RULES["api"], p) for p in payloads])


@pytest.mark.parametrize(
    "text",
    [
        '  asm """\n    nop\n  """\n',
        '  asm {.volatile.} """\n    nop\n  """\n',
        'when defined(amd64): asm "nop"\n',
    ],
)
def test_nim_inline_asm_counts_12600(text):
    assert len(list(RULES["inline_asm"].finditer(text))) == 1


@pytest.mark.parametrize(
    "text",
    [
        "proc asm*(x: int) = discard\n",
        "let asm = 1\n",
        "  asmSource.add line\n",
        '{.emit: "nop();".}\n',
    ],
)
def test_nim_inline_asm_ignores_12600(text):
    assert len(list(RULES["inline_asm"].finditer(text))) == 0
