# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
The `immutability_locks` contract (#2772, rule half;
docs/immutability_locks_rule_contract.md), held across every edited corpus
language in one place.

    An added marker or lock call that prevents a binding or value from being
    changed after initialisation, where the language's default would permit
    it; the language's ordinary binding keyword is a binding choice, not a
    lock, and a language whose bindings are immutable by default records the
    stated absence.

The disease this contract exists to cure is an inversion: rust's immutable-by-
default `let` scored 0 while swift's `let` -- the same guarantee -- scored 11,
because swift's ordinary declaration keyword happened to be in its own rule.
The signal is subtracted at half weight inside `_calc_state_flux`, so the
inversion moved a *gated* metric. Corollaries:

  C1 the ordinary binding keyword is not a lock: swift `let`, kotlin/scala
     `val`, js/ts/zig `const`, dart `final` -- these are how the language
     declares every local; counting them rewards a notation. The added forms
     count: kotlin `const val`, scala `final val`, ts `readonly`/`as const`,
     dart `const`.
  C2 a lock on something other than data is not this signal: `final class` /
     `sealed` lock a hierarchy, solidity `view`/`pure` and rust `const fn`
     lock behavior, html `disabled`/`inert` gate interactivity, abap `FINAL`
     locks subclassing.
  C3 a name is not a lock: shell's `readonly='readonly'` inside echo'd HTML,
     cobol's `AN-CONSTANT` hyphenated names, powershell's pattern strings,
     rust's `&'static` lifetimes and `*const` pointer spelling.
  C4 immutable-by-default is an absence, not a zero-matching rule: haskell
     (whose old rule counted monadic `return`), swift and zig are `None`
     with a ledgered contract-level absence, the io/solidity precedent.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune_all  # type: ignore


def _rule(lang, signal="immutability_locks"):
    return LANGUAGE_DEFINITIONS[lang]["rules"][signal]


# lang -> (positives, negatives)
CASES = {
    # --- C1: the ordinary binding keyword is not a lock ---------------------------
    "javascript": (
        ["Object.freeze(config)", "Object.seal(state)"],
        ["const region = process.env;", "const pending = [];"],
    ),
    "typescript": (
        ["readonly expression: Expression;", "Object.freeze(x)", "x as const"],
        ["const pos = getNodePos();", "final"],
    ),
    "kotlin": (
        ["const val VERSION = 3"],
        ["val loose = shape as Int", "private val calls = ArrayDeque<AsyncCall>()"],
    ),
    "scala": (
        ["final val MaxSize = 10", "immutable.HashMap[Int, Node]"],
        ["val clientId = request.header.clientId", "sealed trait Shape"],
    ),
    "dart": (
        ["@immutable", "const MultiChildRenderObjectWidget({super.key});"],
        ["final Matrix4 transform;", "final note = 'x';"],
    ),
    "rust": (
        ["const MAX: u32 = 10;", "static NANOS_PER_SEC: u32 = 1_000_000_000;"],
        [
            "name: &'static str,",
            "*const Entry",
            "const fn new() -> Self {",
            "pub const unsafe fn get(&self) {",
            'const extern "C" fn cb() {',
            "struct Buf<const N: usize>;",
            "impl<T, const N: usize> Buf<T, N> {",
            "let v = const { None };",
            "let p = &raw const value;",
            "static mut COUNTER: u32 = 0;",
        ],
    ),
    "go": (
        ['const prefix = "GODEBUG="'],
        [],
    ),
    # --- C2: locks on non-data are not this signal --------------------------------
    "abap": (
        ["CONSTANTS c_zero TYPE i VALUE 0.", "DATA gv_x TYPE i READ-ONLY."],
        ["FINAL."],
    ),
    "solidity": (
        ["uint256 public constant ROLE = 0x00;", "address public immutable owner;"],
        ["function hasRole() public view virtual returns (bool) {", "function f() internal pure {"],
    ),
    "html": (
        ["<input required readonly>"],
        ['<button disabled="disabled">Go</button>', "<div inert>"],
    ),
    # --- C3: a name is not a lock --------------------------------------------------
    "shell": (
        [
            "readonly STDERR=$(mktemp)",
            "readonly x",
            "readonly -a LIST=()",
            "declare -r X=1",
            "typeset -r X=1",
            'declare -r "X=$y"',
            "local -r x=$1",
            "local -ir n=1",
            "local -i -r n=1",
            "declare -r -x X=1",
            "declare -rn ref=x",
            "x=1; readonly x",
            "true && local -r y=2",
            "false || declare -r y=2",
            "v=$(local -r z=1; echo $z)",
            "    local -r indented=1",
        ],
        [
            "echo \"<input value='a' readonly='readonly'/>\"",
            "local x=1",
            "local -a list",
            "local -n ref=x",
            "declare -i n=1",
            "readonly -p",
            "readonly -f my_func",
            "declare -fr my_func",
            "declare -pr",
            "echo local -r x",
            "echo $local_r",
            "mylocal -r x",
        ],
    ),
    "cobol": (
        ["01 C CONSTANT AS 5."],
        ["01 CONSTANT-VALUES.", "02 AN-CONSTANT PIC X(5).", 'MOVE "X" TO NUM-CONSTANT'],
    ),
    "nim": (  # #11125: `let` is the ordinary binding (C1), `func` and the pragma lock behaviour (C2)
        ["const Limit = 10", "  const", "const x*: int = 1"],
        ["let x = 1", "func f(a: int): int = a", "proc g() {.noSideEffect.} = discard", "constructor(x)"],
    ),
    "powershell": (
        [
            "New-Variable -Name x -Value 1 -Option Constant",
            "Set-Variable y -Option ReadOnly",
            "nv x 1 -Option Constant",
            "sv y 2 -Opt ReadOnly",
            "New-Variable z -Option:Constant",
            "New-Variable z -Option 'Constant'",
            "New-Variable -Option AllScope, ReadOnly -Name q",
        ],
        [
            "$s = 'public readonly struct Ctx'",
            "$sv -Option ReadOnly",
            "$o.nv -Option Constant",
            "New-Variable q 1 -Option AllScope",
            "Set-Variable y 1; Get-X -Option ReadOnly",
        ],
    ),
    "scheme": (
        ["(string->immutable-string s)"],
        ["'()", "(quote (1 2 3))", "#'(if (string? x)"],
    ),
    # --- C2 / C3 (#11125): hierarchy and function locks, and type names, are not sites ---
    **{
        lang: (
            [
                "x: Final[int] = 1",
                "S = frozenset({1, 2})",
                "cfg = mappingproxy({})",
                "cfg = MappingProxyType(d)",
                "@dataclass(frozen=True)",
                "@dataclasses.dataclass(order=True, frozen = True)",
                "@dataclass(\n    slots=True,\n    frozen=True,\n)",
            ],
            [
                "def f(x: frozenset[str]) -> frozenset:",
                "isinstance(x, frozenset)",
                "seen: MappingProxyType = x",
                "@dataclass",
                "@dataclass(frozen=False)",
            ],
        )
        for lang in ("python", "embedded_python")
    },
    "php": (
        [
            "const MAX = 3;",
            "public readonly int $x;",
            "final public const A = 1;",
            "final protected string $name;",
            "define('ROOT', __DIR__);",
            "\\define ('X', 1);",
            "final readonly class Money",
        ],
        [
            "final class Foo {",
            "abstract final class Foo {",
            "final public function id(): int",
            "public static final function make()",
            "if (defined('ROOT')) {",
            "$c->define('a', 1);",
            "Gate::define('a', $fn);",
            "function define($name)",
            "$define('a');",
        ],
    ),
    "groovy": (
        [
            "final String name = 'x'",
            "final def total = sum()",
            "final x = new Foo()",
            "final def (a, b) = [1, 2]",
            "private static final Map<String, List<Integer>> CACHE = [:]",
            "def m(final int a)",
            "@Immutable",
        ],
        [
            "final class Foo {",
            "public static final class Bar {",
            "final def run() {",
            "public final void stop(int code) {",
            "final static <T> List<T> of(T t) {",
            "final helper() {",
        ],
    ),
    "cpp": (
        ["const int n = 1;", "static constexpr auto k = 2;"],
        [
            "class A final : public B {",
            "void f() override final;",
            "consteval int sq(int n) {",
            "constinit static int counter = 0;",
            "int final = 1;",
        ],
    ),
    # --- unchanged opt-in forms stay ------------------------------------------------
    "java": (
        [
            "private final Resources resourceProperties;",
            "for (final Map.Entry<K, V> e : m.entrySet()) {",
            "final List<String> xs = new ArrayList<>();",
            "private static final Logger LOG = make();",
            "void m(final int a, final String[] b) {",
        ],
        [
            "public final class Foo {",
            "public final int hashCode() {",
            "protected final ResourceLoader getResourceLoader() {",
            "final static <T> List<T> of(T t) {",
            "private final record Point(int x) {}",
        ],
    ),
    "c": (
        ["const char *name = 0;", "static const int N = 3;"],
        [],
    ),
    "csharp": (
        ["private readonly int _n;", "ImmutableArray<int> xs;"],
        [],
    ),
    "fortran": (
        ["INTEGER, PARAMETER :: LIMIT = 3", "INTEGER, INTENT(IN) :: ids"],
        [],
    ),
    # julia: `const` is the added lock; a plain `struct` is the default (C4), `NamedTuple` a type name (C3).
    "julia": (
        [
            "const limit = 8",
            "    const limit = 8",
            "global const limit = 8",
            "const global limit = 8",
            "@eval const $name = 1",
            "    const id::Int",
            "x = 1; const a, b = 1, 2",
        ],
        [
            "struct Point",
            "mutable struct Point",
            "function f(nt::NamedTuple)",
            "@NamedTuple{a::Int}",
            "constant = 1",
            "h = :const",
            "@Const(A)",
            "@const x",
        ],
    ),
    "lua": (
        ["local kNil <const> = nil"],
        ["local x = 1"],
    ),
    "r": (
        [
            'lockBinding("a", env)',
            "base::lockEnvironment(e, bindings = TRUE)",
            "rlang::env_lock(env)",
            'env_binding_lock(env, "a")',
        ],
        [
            'makeActiveBinding("x", function() 1, environment())',
            'unlockBinding("a", env)',
            'e$lockBinding("a")',
            "env_binding_unlock(env)",
            "env_is_locked(env)",
        ],
    ),
    "tcl": (
        [
            "trace add variable x write cb",
            "trace add variable x {write unset} cb",
            "trace add variable x {unset write} cb",
            'trace add variable x "write" cb',
            "trace add variable x [list write] cb",
            "trace add variable x [list read write] cb",
            "::trace add variable ::ns::y(k) write cb",
            "trace add variable ${ns}::x write cb",
            "trace add variable $name write [list cb $x]",
            "trace variable z w cb",
            "trace variable z rwu cb",
            "const limit 10",
            '    const greeting "hello there"',
            "set a 1; ::const table {a 1 b 2}",
            "const now [clock seconds]",
        ],
        [
            "trace add variable x read cb",
            "trace add variable x {read unset} cb",
            "trace add variable x unset write",
            "trace add variable x read write_cb",
            "trace remove variable x write cb",
            "trace info variable x",
            "trace add command x {rename delete} cb",
            "trace variable z ru cb",
            "const int x;",
            "const char *name;",
            "    const char *fmt)",
            "    const size_t n,",
            "const ns::x 1",
            "const a(k) 1",
            "set const 1",
        ],
    ),
    "ruby": (
        ["value.freeze"],
        [],
    ),
}


@pytest.mark.parametrize("lang", sorted(CASES))
def test_immutability_locks_contract_cases(lang):
    rule = _rule(lang)
    positives, negatives = CASES[lang]
    for snippet in positives:
        assert rule.search(snippet), f"{lang}: expected lock hit in {snippet!r}"
    for snippet in negatives:
        assert not rule.search(snippet), f"{lang}: unexpected lock hit in {snippet!r}"


# C4 (and no added lock form): these languages record the stated absence.
@pytest.mark.parametrize("lang", ["crystal", "elixir", "erlang", "haskell", "ocaml", "swift", "zig"])
def test_immutability_locks_stated_absence(lang):
    assert _rule(lang) is None, f"{lang}: expected None (contract-level absence)"


def test_immutability_locks_redos_sweep():
    payloads = [
        "readonly " + "a" * 50000,
        "const" + " " * 50000,
        ";" * 200 + "readonly " + "b" * 50000,
        "New-Variable " + "x" * 50000,
        "nv " * 20000,
        "nv -op " * 10000,
        "nv -Option " + "a," * 20000,
        "nv -Option a" + " " * 50000,
        "const " * 20000,
        "const global " * 20000,
        "final " + "val" * 20000,
        "final " + "static " * 20000,
        "final " + "x<" * 20000,
        "dataclass(" * 10000,
        "trace add variable x {" + "write " * 20000,
        'trace add variable x "' + "write " * 20000,
        "trace add variable x [list " + "write " * 20000,
        "trace add variable " + "${" * 20000,
        "trace add variable x { " * 5000,
        "trace variable x " + "r" * 50000,
        "const a " + "b" * 50000 + " c",
        ";const " * 20000,
        "dataclass(" + "frozen=" * 20000,
        "define" + " " * 50000,
        "local " + "-i " * 20000,
        "declare -" + "r" * 50000,
        "readonly " + "-a " * 20000,
    ]
    # #5166: one child process for the whole sweep, not one per (language, payload)
    assert_redos_immune_all(((_rule(lang), payload) for lang in sorted(CASES) for payload in payloads), timeout_sec=3.0)
