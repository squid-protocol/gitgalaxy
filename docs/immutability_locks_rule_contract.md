---
description: "> **One hit is an added marker or lock call that prevents a binding or value"
---
# The `immutability_locks` rule contract (#2772, rule half)

> **One hit is an added marker or lock call that prevents a binding or value
> from being changed after initialisation, where the language's default would
> permit it — a modifier or qualifier on an otherwise-mutable declaration, a
> restricted constant-declaration form distinct from the general-purpose
> binding, a runtime lock call, or an immutable reference pin. The language's
> ordinary binding keyword is a binding choice, not a lock, and a language
> whose bindings are immutable by default records the stated absence.**

Stated 2026-09-08 by the #2772 audit (roadmap Phase 3, epic #2812). Precedents:
`docs/api_rule_contract.md` (#2730) through `docs/cleanup_rule_contract.md`
(#2888). The machine-readable row is `gitgalaxy/standards/signal_contracts.py`;
the cross-language pins are
`tests/extraction/languages/test_immutability_locks_contract_2772.py`.

`immutability_locks` is an **annotation**-kind signal, unplanted (SPEC declines
to plant it) and ungated, but not harmless: its single consumer is
`_calc_state_flux`, where it is subtracted from `state_mutation` at half
weight. `risk_state_flux` is the corpus's worst gated metric, and its **low
tail was entirely this rule**: swift 2.98, kotlin/scala/typescript 4.20 against
a 7.75 median, on identical planted mutations, because the shell was written
with `let`/`val`/`const` instead of `var`.

## The disease

The old rules rewarded a *notation*, not a property. rust's immutable-by-
default `let` — the strongest guarantee in the corpus — was invisible (its
rule listed `const|static|immutable|readonly`), while swift's `let`, the same
guarantee spelled the same way, scored 11 because `let` happened to be in
swift's own list. The issue's resolution options were to add every default
form or drop them all; **this contract drops them all** — a hit must be a
deliberate act distinguishable from simply declaring a variable.

## Corollaries

**C1 · The ordinary binding keyword is not a lock.** swift `let`, kotlin and
scala `val`, javascript/typescript/zig `const`, dart `final` are how those
languages declare essentially every local. What counts is the *added* form:
kotlin `const val`, scala `final val` / a `collection.immutable` choice,
typescript `readonly` / `as const` / `Object.freeze(`, dart `const` (the
restricted compile-time form) / `@immutable`. go and rust `const`/`static`
items stay: they are restricted constant-declaration forms a general-purpose
binding cannot take.

**C2 · A lock on something other than data is not this signal.** abap `FINAL`
and `final class` / scala `sealed` lock a *hierarchy* against subclassing;
solidity `view`/`pure` and rust `const fn` lock a *function's behavior*;
html `disabled`/`inert`/`aria-disabled` gate *interactivity* (`readonly`,
which locks the field's value, stays); swift `Sendable` is a concurrency
marker (#2870's family).

**C3 · A name is not a lock.** shell's 88 crucible hits were dominated by
`readonly='readonly'` inside echo'd HTML strings — command position is now
required. cobol's `CONSTANT` fired inside `AN-CONSTANT`/`CONSTANT-VALUES`
hyphenated names — hyphen/quote guards, the #2888 shape. powershell's bare
`readonly` matched pattern strings — the `New-/Set-Variable -Option
Constant/ReadOnly` act is the lock. rust's `&'static` is a lifetime and
`*const` the ordinary raw-pointer spelling — neither locks a binding.

**C4 · Immutable-by-default is an absence, not a zero-matching rule.**
haskell (whose rule counted monadic `return` — 84 crucible hits, all noise),
swift and zig (whose `const` is the binding form for locals, imports and
containers alike) are now `None` with a ledgered contract-level absence — the
io/solidity precedent. Their guarantee is ambient; there is no site to count,
and `_calc_state_flux` already treats a missing signal as 0.

elixir, erlang and ocaml joined them in #11125, and so did crystal, which is
mutable by default but has no added lock form. An access level (`private`), a
construction check (`@enforce_keys`) and a type declaration (`defstruct`,
`record`) are not locks.

**C5 · Quoting is literal syntax.** scheme's rule counted every datum quote
(`'()`, `#'(...)` — 987 crucible hits). A quote is how scheme writes a
literal; the explicit lock call (`string->immutable-string`) stays.

## The audit — all 46 corpus languages

Corpus totals on the identical 12-probe shell (nothing is planted — every hit
is idiomatic residue) and the crucible. `a → b` is this change; a single
number means the rule was already inside the contract.

| language | corpus | crucible | verdict |
|---|---|---|---|
| `abap` | 1 → 0 | 5 → 4 | C2: `FINAL` locks a class; `CONSTANTS`/`READ-ONLY` stay |
| `ada` | 0 | — | in contract (`constant`) |
| `agc_assembly` | 0 | 0 | in contract (`FIXED MEMORY`) |
| `apex` | 0 | 0 | in contract (`final` modifier) |
| `assembly` | 0 | 36 | in contract (`equ`, `.rodata`) |
| `c` | 1 | 461 | in contract (`const`/`constexpr` qualifiers — opt-in against a mutable default) |
| `cobol` | 0 | 15 → 10 | C3: hyphen/quote guards; the 10 left are mid-string prose (recorded residue) |
| `cpp` | 1 | 3149 | in contract (qualifier family: `const`/`constexpr`/`readonly`/`Immutable`); C2 (#11125): `final`, `consteval` and `constinit` keep no value from changing and no longer count |
| `csharp` | 0 | 216 | in contract (`readonly`/`init`/`Immutable*`) |
| `css` | 0 | 7302 | in contract — `!important` locks a declaration against cascade override, css's own lock form |
| `dart` | 2 → 0 | 1768 → 235 | C1: `final` is the ordinary binding choice; `const` (compile-time) and `@immutable` stay |
| `dockerfile` | 0 | 7 | in contract (digest pins, `--read-only`, `:ro`) |
| `crystal` | — | 5 → n/a | C2 / C3 (#11125): no `freeze`, `const` or `final` in the language; `record` declares a type (as java's) and a capitalised constant is a name. **None + stated absence** |
| `elixir` | — | 11 → n/a | C4 (#11125): data is immutable; `defstruct` defines a type and `@enforce_keys` checks construction, not updates. **None + stated absence** |
| `erlang` | — | 1 → n/a | C1 / C4 (#11125): variables are single-assignment; `protected` is ETS's default access and `ets:setopts/2` changes `heir` only. **None + stated absence** |
| `embedded_python` | 0 | 0 | in contract (`Final`/`frozenset(`/frozen dataclass, python twin) |
| `fortran` | 1 | 710 | in contract (`PARAMETER`, `INTENT(IN)`) |
| `go` | 0 | 53 | in contract (`const` is go's restricted constant form, not its binding form) |
| `groovy` | 0 | 90 | in contract (`final` modifier, `@Immutable`); C2 (#11125): `final class` / `interface` / `trait` / `record` / method do not count |
| `haskell` | 0 → n/a | 84 → n/a | C4: immutable by default; the rule counted monadic `return`. **None + stated absence** |
| `hcl` | — | n/a | C2 (#12095): `prevent_destroy` / `object_lock_*` control a resource's lifecycle, not a binding. **None + stated absence** |
| `html` | 1 | 76 → 8 | C2: `disabled`/`inert`/`aria-disabled` gate interactivity; `readonly` stays |
| `java` | 0 | 102 | C2 (#11125): `final` fields, locals and parameters count; `final class` / `record` / method do not |
| `javascript` | 17 → 0 | 2002 → 0 | C1: `const` is the ordinary ES6+ binding; `Object.freeze/seal` are the lock calls (`readonly`/`final` were dead tokens) |
| `jcl` | n/a | — | no rule (unchanged) |
| `julia` | — | 136 → 30 | C3 / C4 (#11125): `const` (also `global const`, `@eval const`, a mutable struct's `const` field) stays; a plain `struct` is the default and `NamedTuple` a type name |
| `kotlin` | 6 → 0 | 39 → 0 | C1: `val` is the ordinary binding; `const val` stays |
| `livecode` | 0 | 97 | in contract (`constant`) |
| `lua` | 0 | 60 | in contract (`<const>` — the model opt-in attribute) |
| `m4` | n/a | — | `None` (macros are mutable by design; unchanged) |
| `makefile` | 0 | — | in contract (`override`) |
| `matlab` | 0 | 0 | in contract (`Constant` properties) |
| `objective-c` | 0 | 26 | in contract (`const` qualifier) |
| `ocaml` | — | 1 → n/a | C4 (#11125): immutable unless `mutable` / `ref` / `Bytes`; `private` restricts construction, `Bytes.to_string` is a copy. **None + stated absence** |
| `perl` | 0 | 0 | in contract (`Readonly`/`Const::Fast`); open (#11125): `use constant` is not counted and a `use Readonly;` import is, both pinned by `test_perl_strict.py` |
| `php` | 1 | 54 | in contract (`const`/`readonly`/`final` constant/`define(` call); C2 (#11125): `final class` / `final function` do not count |
| `nim` | — | — | C1/C2 (#11125): `const` sections stay; `let` (the ordinary binding), `func` and `{.noSideEffect.}` (behaviour locks) no longer count |
| `powershell` | 0 | 6 → 0 | C3: bare `readonly` matched pattern strings; the `-Option Constant/ReadOnly` act stays; #11125 adds the `nv`/`sv` aliases, option lists, `-Option:` and `-Opt` |
| `python` | 0 | 8 | in contract (`Final`; `frozenset(`/`mappingproxy(` calls; `dataclass(frozen=True)`); C3 (#11125): the type name `frozenset` alone does not count |
| `r` | — | — | #11125: the lock calls `lockBinding` / `lockEnvironment` and rlang's `env_lock` / `env_binding_lock`; `makeActiveBinding` no longer counts (it binds a name to a function, which may or may not reject a write) |
| `ruby` | 1 | 1 | in contract (`.freeze`) |
| `rust` | 0 | 153 → 40 | C3: `&'static` lifetimes and `*const` pointers are not locks; `const`/`static` items stay; #11125 also drops `static mut`, `const unsafe`/`async`/`extern fn`, const generic parameters, inline `const { }` and `&raw const`. **The inversion's other half: rust's `let` immutability is ambient, and now swift's reads the same way** |
| `scala` | 3 → 0 | 1151 → 2 | C1: `val` is the ordinary binding, `sealed` a hierarchy lock; `final val` and `immutable.*` stay |
| `scheme` | 0 | 987 → 0 | C5: datum quotes are literal syntax; `string->immutable-string` stays |
| `shell` | 0 | 88 → 65 → 178 | C3: command position — the 23 dropped were `readonly='readonly'` in echo'd HTML. #11125: `local -r` (the in-function lock) now counts, 113 added; `-f` (a function lock, C2) and `-p` (prints) do not |
| `solidity` | 0 | 63 → 8 | C2: `view`/`pure` are purity annotations; `constant`/`immutable` stay |
| `sqlite` | 0 | 1 | unchanged (`STRICT`/`WITHOUT ROWID` are schema rigidity — questionable, recorded residue, no cell) |
| `swift` | 11 → n/a | 366 → n/a | C1/C4: `let` is the ordinary binding — the issue's headline cell. **None + stated absence** |
| `tcl` | 0 | 0 | in contract: a write trace, with `write` anywhere in its operation list (bare, braced, quoted, `[list]`, or the old `trace variable .. w`), and Tcl 9.0's `const name value` (#11125) |
| `typescript` | 14 → 0 | 6041 → 2617 | C1: `const` dropped; `readonly` (the added property modifier), `as const` and freeze/seal stay |
| `yacc` | 0 | 4 | in contract (C prologue `const`) |
| `yaml` | 0 | 0 | in contract (action digest pins) |
| `zig` | 3 → n/a | 16468 → n/a | C1/C4: `const` is zig's binding form for everything. **None + stated absence** |

## What this does to `risk_state_flux`

The mitigation subtrahend is now ~uniform on the corpus (0–1 everywhere, from
idiomatic residue only), so the metric's low tail — swift −62%,
kotlin/scala/typescript −46%, javascript −25%, all on identical planted
mutations — collapses toward the median without touching the formula. The
**formula half of #2772 stays open for Phase 4**: a raw lock count subtracted
from a raw mutation count still compares quantities with different
denominators, and `_calc_state_flux` should compute a ratio if a ratio is the
intent. This document only makes the subtrahend mean the same thing in every
language.

## Recorded residue (no issue filed; no cell evidence)

- tcl: any write trace counts, although its callback may only observe the write; the callback is not read. Not
  counted: an operation list held in a variable, a command continued with a backslash, a variable name built with
  `[..]`, and a `const` that does not start its line (or follow `;`) and end it.
- r: a lock function passed as a value or through `do.call("lockBinding", ..)`, and R6's `lock_objects` /
  `lock_class`, are not counted.
- cobol mid-string `CONSTANT` prose (10 crucible hits) — same bound as
  #2888's cobol note.
- rust `starts_with("const ")` — a string literal containing the token
  (2 hits).
- sqlite `STRICT`/`WITHOUT ROWID` are schema rigidity, not data locks; left
  in place with 1 crucible hit and no cell.
- apex's `final` alternative is unscoped: a `final` on a class or method would count. java (#11125, when its cell
  read 0.545), groovy and php are fixed.
- python `frozenset` / `mappingproxy` passed as a factory (`default_factory=frozenset`), attrs `frozen`, pydantic
  `frozen=True` and `NamedTuple` are not counted. php `enum` cases are not counted; a `$final` or `->const` name is.
- ocaml `type t = private { mutable .. }` does forbid assigning that field; no rule reads it (ocaml is `None`).
- java `final @Ann Type name(` (an annotation between `final` and the return
  type) and the word `final` in a string still count.
- c `alignas` / `restrict` count, though neither keeps a value from changing; `test_c_strict.py` pins the pair.
- a rust const generic parameter on its own line (no `<` or `,` before it on
  that line) still counts.

## The parser cell (#11125)

`tests/tools/family_oracle_ts.py` reads this contract from the parse tree
(`def_freeze_hits`) for c, cpp, csharp, go, java, rust, typescript, javascript,
dart, php, ruby, shell, kotlin, scala, lua, apex, julia, ada, fortran, solidity,
objective-c, powershell, perl, nim, r and tcl, and `tests/tools/family_oracle.py` reads it from `ast` for python;
the measured cells are in `tests/family_validity_baseline.json`. It scores
function bodies only, so file-scope and class-level constants are not measured
(nor is kotlin, whose `const val` cannot sit in a body). crystal, elixir, erlang
and ocaml have no rule, so they have no cell. The julia, lua and apex
cells below (and r's and tcl's) were measured with tree-sitter-language-pack 1.29.0.

On language-crucible v1.9.0 (functions with a lock: parser / rule):

| language | parser | rule | what the disagreement is |
|---|---|---|---|
| dart | 33 | 34 | one constructor whose `const` is in its initialiser list, outside the body |
| python | 1 | 1 | none (was 4: the rule counted `frozenset` used as a type name) |
| php | 1 | 1 | none (was two different functions: the rule missed `define(..)` and counted `final function`) |
| javascript | 0 | 0 | no instance: unmeasured, not agreement |
| lua | 2 | 2 | none (`<const>`) |
| julia | 0 | 0 | no instance: unmeasured. Before the rule change all 66 rule hits in bodies were `struct` or `NamedTuple` |
| apex | 0 | 0 | no instance: unmeasured (the corpus's `final` lines are class-level) |
| r | 0 | 0 | no instance: unmeasured |
| tcl | 0 | 0 | no instance: unmeasured (the corpus's one variable trace is a file-level read trace) |
