---
description: "> Filed as [#2765](https://github.com/squid-protocol/gitgalaxy/issues/2765), Phase 3 of the contract"
---
# The `state_mutation` rule's contract

> Filed as [#2765](https://github.com/squid-protocol/gitgalaxy/issues/2765), Phase 3 of the contract
> roadmap ([#2812](https://github.com/squid-protocol/gitgalaxy/issues/2812), `docs/contract_roadmap.md`).
> Same shape as `docs/api_rule_contract.md` (#2730) and `docs/args_rule_contract.md` (#2773): this
> document is the stated contract, plus the audit of all 46 corpus languages against it.
> `gitgalaxy/standards/signal_contracts.py` carries the machine-readable row and
> `gitgalaxy/standards/how_to_add_a_language.md` the one-line prompt form; this file carries the
> reasoning, the fallback family and the per-language verdicts. The executable form of the audit is
> `tests/extraction/languages/test_state_mutation_contract_2765.py`.

## The contract

> **`state_mutation` matches a statement that writes a new value into state that already exists:
> a re-assignment (plain, compound or `++`), an in-place update of a container or structure, or a
> write through a mutable cell or reference.**

Kind `site`, unit `sites`: one hit is one writing statement, the population `risk_state_flux`
divides by mass to get a flux density.

The issue framed this as a real design choice between two sentences. The rejected one, *"the
introduction or use of mutable state"*, is what rust/kotlin/swift/scala/zig implemented (a `var`
or `let mut` declaration counted, the write to it did not) and it turns the signal into a style
measure: a file that declares ten mutable locals and never re-assigns one would out-score a file
that re-assigns one global a hundred times. The chosen sentence is what every consumer of the count
already assumes: `_calc_state_flux` names its input "raw mutation", nets it against
`immutability_locks`, and calls the density *flux*; the cascading-flux proximity weight fires on a
mutation *near a decision*; the `cascading_state_mutation` bottleneck ranks files by it. All of
those read as behaviour, so the count has to be behaviour.

Four corollaries, each of which the audit found a language violating:

1. **A declaration is not a write, however mutable, even with an initializer.** `let mut x = 5;`,
   `var x = 5`, `int x = 5;`, go's `x := 5`, perl's `my $x = shift`, lua's `local t = {}`, ada's
   `X : Integer := 5` all bring state into existence; the signal counts where that state *changes*.
   The rule's assignment arm therefore anchors a **statement start** to a **bare lvalue** -- a type
   name or a `let`/`var`/`my`/`local` in front of the lvalue breaks the match. Where the language
   has no declaration syntax at all (shell, php, powershell, tcl, livecode, matlab, fortran, cobol,
   groovy scripts, jcl), the assignment statement is the only write form there is, and it counts:
   that is the corollary's fallback, the analogue of `api` corollary 3.
2. **A type, modifier or annotation naming mutable state is not a write.** `counter :: IORef Int`,
   `AtomicInteger counter;`, `volatile int held;`, `mutable int held;`, `MutableList<T>`, `Cell::`,
   `@State`, `@Setter`, a C# `set;` accessor -- these say what *could* be written; the write is
   `writeIORef`, `.set(`, `x = v`.
3. **A read, a bind or a cast is not a write.** javascript's `this.` in an rvalue or before a
   method call, haskell's `<-` (a monadic bind), perl's bare `shift` unpacking `@_`, C++'s `&x` and
   `std::move(x)`, solidity's `payable(x)`, sqlite's `ON UPDATE CASCADE` inside a constraint, a
   `.pop` used to read the last element into a declaration.
4. **One statement is one hit, and a token another rule owns for the same construct is not a
   second signal.** `UPDATE t SET ...` is one write (it counted twice); `ALTER TABLE t RENAME TO u`
   one (it counted twice); `s = append(s, x)` one (go counted the `=` and the `append(`).
   dockerfile `ENV` is `globals`; matlab `clear`/`clearvars`, m4 `popdef` and apex `.clear(` are
   `cleanup`, as are PHP `unset($x)` and Python `del x` (of an element, `unset($a[$k])` / `del d[k]`, they are writes, #12170); apex `delete`/`undelete` are `high_risk_execution`; lua `rawset` is
   `safety_bypasses`. The deliberate exception, recorded in keyword-rosetta's ledger under the
   `keyword-overlap` disposition, is jcl `// SET X=`: a job-wide symbol *and* its assignment
   (#2750), the language's only assignment form. sqlite's `UPDATE` likewise stays an `io` hit,
   because a table write is disk I/O -- that dual predates this contract and is ledgered.

### The documented fallback family

Some languages have no general assignment statement. For those `state_mutation` counts the
construct that stands in for a write, and that substitution is deliberate:

| language | stands in for a writing statement |
|---|---|
| `assembly` | a read-modify-write mnemonic in instruction position: `xchg`, `cmpxchg`, `xadd`, `inc`, `dec`, `neg`, `not`, each with or without a `lock` prefix; and an instruction whose destination is memory: an Intel `mov [rdi], eax`, an AT&T `movl %eax, (%rbx)`, a string store, an ARM `str`/`stp`, a RISC `sw` (#12191). A register destination and a load are not counted; a bare symbol destination with no `ptr` or brackets is not seen |
| `agc_assembly` | a store mnemonic: `TS`, `DXCH`, `XCH`, `INCR`, `AUG`, `DIM`, `ADS`, `STORE`, `STODL`, `STOVL`, `SSP`, `SXA`... (`WRITE`/`WAND`/`WOR` are `io`) |
| `cobol` | the verb that performs the write: `MOVE`, `COMPUTE`, `ADD`, `SUBTRACT`, `MULTIPLY`, `DIVIDE`, `SET`, `INITIALIZE`, `STRING`, `UNSTRING`, `INSPECT` (REPLACING and CONVERTING write the item, TALLYING a counter; #12131), `EXEC CICS PUT CONTAINER` |
| `sqlite` | a data-modifying statement: `UPDATE`, `ALTER TABLE`, `REPLACE INTO`, `INSERT OR REPLACE`, `ON CONFLICT DO UPDATE`, `json_set()` and friends |
| `jcl` | `// SET X=` (also `globals`, by design) |
| `makefile` | `+=` and `!=` -- the forms that modify an existing variable; `=`/`:=`/`?=` define one |
| `dockerfile` | the shell payload of a `RUN` step: `export X=` |
| `yaml` | an `env:` block (the step/job environment) and `export X=` inside a `run:` |
| `m4` | `pushdef`, `m4_append`, `m4_set_add`, `m4_set_remove`, `m4_copy_force`, `m4_rename_force`, `AS_VAR_SET`/`APPEND`/`ARITH`/`COPY`... (`popdef` is `cleanup`) |
| `scheme` | the `set!` family in operator position |
| `haskell` | the operation on a mutable cell: `writeIORef`, `modifyIORef`, `writeTVar`, `putMVar`, `modify`, `put`... |
| `dart` | the framework's write sites `setState(`/`notifyListeners(`/`markNeedsBuild(` alongside ordinary assignment, cascade writes (`..x = v`) and `??=` wherever it sits (#11125). Still counted, one line not being enough to tell: a constructor initializer-list entry and a declaration split before its name |
| `css`, `html`, `markdown` | `None` -- purely declarative; ledgered as `intended-morphology` (`css-declarative-no-runtime-payload-morphology`, `html-2578-declarative-globals-state-mutation-morphology`, `markdown-lit-plane-morphology`) |

## What this is used for

`state_mutation` is read by four formulas in `signal_processor.py`, and by two proximity pairs:

- **`_calc_state_flux`** -- `risk_state_flux`: `max(0, flux - 0.5 * immutability_locks)` per mass
  line through a sigmoid. The corpus's worst metric by consistency (42-44%) because its input was.
- **`_calc_cog_load`** -- the `flux_density` term of `risk_cognitive_load`.
- **`_calc_safety`** -- `flux_weight * state_mutation` inside `attack_hits`.
- **`file_mass`** -- added to `sum_function_impacts + api + concurrency`.
- **the cascading-flux pair** (`branch` within 150 chars -> +2 per hit in the weighted view,
  #2546/#2631/#2813) and **the race-condition pair** (`concurrency` near unsynchronised flux).
  Since #2813 both live in the score layer's weighted view, so the recorded count *is* the rule's
  hit count and this contract governs what the corpus reads.

A rule that counts declarations makes `risk_state_flux` a measure of how many variables a file
names; a rule that counts `this.` reads (typescript: 376 hits of `this.error(` in one file) makes
it a measure of how object-oriented the code is. A rule that misses plain re-assignment
(javascript, typescript, ruby, python) makes the same construct invisible in one language and
scored in the next. All three were live on 2026-09-06.

## The audit -- all 46 corpus languages

Counts are `state_mutation` matches over the **code stream** (comments stripped, exactly what the
engine scans), on the `language-crucible` corpus at `v1.2.0` and on the `keyword-rosetta` control
corpus (raw rule hits over the four shell files; matlab's figure is before the return-channel scope
filter, which the engine applies afterwards). `a -> b` is this change; a single number means the
rule was already inside the contract and is untouched.

| language | crucible | keyword-rosetta | verdict |
|---|---|---|---|
| `abap` | 48 -> 402 | 2 -> 4 | too narrow: `MOVE`/`APPEND` only, modern ABAP writes with `=` |
| `ada` | -- | 2 | too broad: `X : T := v` declarations counted |
| `agc_assembly` | 1450 | 2 | agrees (fallback) |
| `apex` | 45 -> 38 | 3 -> 2 | too broad: `.clear(` (cleanup), `delete`/`undelete` (high_risk) |
| `assembly` | 255 -> 225 | 2 | too broad: `inc` matched the `.inc` of an `include` |
| `c` | 10644 -> 6300 | 5 -> 2 | too broad: declarations (`PyObject *dict = ...` 7534 of 8675 in #2743's sibling audit), `--` inside string dashes |
| `cobol` | 27561 -> 27038 | 2 | too broad: `END-STRING`/`END-ADD` scope terminators, the `REPLACE` directive |
| `cpp` | 11623 -> 4005 | 3 -> 0 | too broad: `&` (every `a && b`), `mutable`, `std::move`, `std::atomic`, declarations |
| `csharp` | 1749 -> 1527 | 2 | too broad: `set;` accessors, `volatile`, `x => y` lambdas, `ref int x` parameter declarations |
| `css` | `None` | n/a | contract-level absence (ledgered) |
| `dart` | 764 -> 2052 | 2 | too narrow: only *unspaced* `x=1` matched; `x = 1` was invisible |
| `dockerfile` | 13 -> 3 | 4 -> 2 | too broad: `ENV` is `globals` (corollary 4) |
| `embedded_python` | 191 -> 894 -> 892 | 2 | agrees (#2817; since #11125 a first binding is not counted); hardware arm tightened to the contract: `.value(` requires an argument (the no-arg getter is a read, corollary 3), and `.on/.off/.high/.low/.toggle` match the no-arg form only (a parameterised `.on(evt, cb)` is an event subscription `events`/`listeners` own, corollary 4) |
| `fortran` | 6344 -> 5066 | 3 | too broad: `INTEGER :: X = 1`, `CALL f(UNIT = 10)` mid-line specifiers |
| `go` | 3344 -> 1548 | 5 -> 2 | too broad: `:=` declarations, `_ = x` discards, `append(` double-counting its own `=` |
| `groovy` | 730 -> 895 | 2 | too broad/narrow: `@Setter`/`@Data` counted; `+=`, `++`, `.add(` did not |
| `haskell` | 41 -> 1 | 4 -> 2 | too broad: `IORef` in a type signature (the issue's finding), `<-` binds |
| `html` | `None` | n/a | contract-level absence (ledgered) |
| `java` | 133 -> 211 | 2 -> 0 | too broad/narrow: `volatile`/`Atomic*`/`@Setter` counted, setter *declarations* counted; `this.x = v` in constructors did not |
| `javascript` | 1661 -> 3078 | 2 -> 0 | too broad/narrow: `let`/`var` declarations and every `this.` read counted; `x = v` did not |
| `jcl` | 39 | 2 | agrees (fallback; `SET` dual with `globals` is ledgered) |
| `kotlin` | 52 -> 47 | 2 -> 0 | too broad: `var` declarations, `Mutable*`/`Atomic*` types |
| `livecode` | 3640 | 3 | agrees; the corpus's third hit is the decoy's own `put ... into` (corpus re-plant) |
| `lua` | 6025 -> 2248 | 2 | too broad: `local x = v` declarations, `{ key = value, }` constructor fields, `table.concat` |
| `m4` | 0 | 4 -> 2 | too broad: `popdef` is `cleanup` (corollary 4) |
| `makefile` | -- | 2 | agrees (fallback) |
| `markdown` | `None` | n/a | contract-level absence (ledgered) |
| `matlab` | 1321 -> 1303 | 19 -> 17 | too broad: `clear`/`clearvars` are `cleanup` (corollary 4) |
| `objective-c` | 507 -> 399 | 3 -> 2 | too broad: `NSString *note = ...` declarations, `x == y` |
| `perl` | 5838 -> 3932 | 4 -> 2 | too broad: `my $x = v` declarations, bare `shift` (98 of `my $self = shift;`), `delete` inside a string |
| `php` | 6096 -> 6328 | 2 | too broad/narrow: `global $x` (globals), `&$x`, `$a == $b`; `$a[] = v` did not count |
| `powershell` | 5206 | 3 | agrees; c.ps1's 1 is the corpus's `probe_debt` assignment (corpus re-plant) |
| `python` | 1490 -> 11647 | 2 | agrees (#11125, replaces #2817): a re-binding, `obj.attr = v` or `d[k] = v` is a write, a name's first binding is not; the space before `=` excludes `foo(x=1)`/`def f(x=1)`, `==` and annotated `x: int = 1` are not writes |
| `ruby` | 64 -> 140 | 2 | agrees (#2817): local `x = v` now counts; `CONST = 1` (Immutability, `freeze_hits`), `class << self`, `def delete`, heredocs and `=~`/`=>` still excluded |
| `rust` | 2331 -> 636 | 2 -> 0 | too broad: every `mut` (`&mut self` 71 hits), `Cell::`/`RefCell::`/`Atomic*` types |
| `scala` | 274 -> 322 | 2 -> 0 | too broad/narrow: `var` declarations, `mutable`/`Atomic*` imports; `+=` did not count |
| `scheme` | 932 -> 944 | 3 | agrees; the corpus's third hit is the decoy's own `set!` (corpus re-plant) |
| `shell` | 2769 | 2 | agrees (`declare x=v` dropped as a declaration; `let` kept) |
| `solidity` | 104 -> 18 | 3 -> 1 | too broad: `payable(x)` casts, bare `=` in declarations and `=>` mappings |
| `sqlite` | 35 -> 4 | 2 -> 1 | too broad: `ON UPDATE CASCADE` constraints (9 of 35), `UPDATE ... SET` twice per statement |
| `swift` | 151 -> 120 | 2 -> 0 | too broad: `var` declarations (computed properties `var x: T {`), `inout`/`mutating`/`@State` |
| `tcl` | 2524 | 3 | agrees; the corpus's third hit is the decoy's own `set` (corpus re-plant) |
| `typescript` | 9069 -> 5618 | 2 -> 0 | too broad/narrow: `this.` reads (376 x `this.error(`), `let` declarations; `x = v` did not count |
| `yacc` | 93 -> 79 | 2 | too broad: C declarations inside action blocks |
| `yaml` | 0 | 2 | agrees (fallback) |
| `zig` | 2233 -> 3131 | 2 -> 0 | too broad/narrow: `var` declarations counted; `x = v`, `x += 1` did not |

### What the audit found

**The three families the issue named were real, and a fourth appeared.** Family (b) -- mutable
*declarations* counted, writes not -- was rust, kotlin, swift, scala, zig and also javascript,
typescript (`let`/`var`) and java (`volatile`/`Atomic*`). Family (c) -- every `=` including
initialization -- was c, cpp, objective-c, yacc, solidity, go (`:=`), lua (`local`), perl (`my`),
ada (`X : T := v`), fortran (`INTEGER :: X = 1`). Family (a), named verbs, mostly agreed, with the
verbs' own false positives (cobol `END-STRING`, assembly `.inc`, apex `delete`). The fourth family
is **reads counted as writes**: typescript's and javascript's `this.` (any use), haskell's `<-`,
perl's `shift`, C++'s `&`.

**The corpus plants moved in every family-(b) language.** The corpus authored those plants to the
rules as they were (`var first = items` twice), so under the contract they read 0. The re-plant is
`first = 1` / `first = 2` after one declaration, which is what "two mutations" means in those
languages; keyword-rosetta's companion PR carries it, together with the `probe_debt` bodies in
abap/fortran/matlab/powershell that assigned into a language with no declaration syntax and so
carried a `state_mutation` into a file planted at 0.

**Two rules moved by more than the issue predicted, both in the widening direction.** `dart`'s old
character-class arm `[^!=<>...\s]=` required the byte before `=` to be a non-space, so
`_hasBeenAnnotated = true;` (66 hits in one flutter file) had never counted; `abap`'s `=`
assignment -- the language's primary write form -- had never been in the rule at all. abap's
widening is bounded by the statement period: a named parameter in a multi-line call
(`iv_path = lv_path` on its own line) does not end its line with `.`, and a line that closes a `)`
it never opened is a call, not a statement. The first draft without that guard read 792 on
abapGit, more than half of them parameters.

**What the contract cannot do with a regex, and does not pretend to:**

- **python / embedded_python / ruby locals (landed in [#2817](https://github.com/squid-protocol/gitgalaxy/issues/2817);
  replaced for python and embedded_python by #11125, see "First bindings in Python are declarations" below).**
  Python has no declaration syntax, so #2817 read every assignment statement as a
  write. These rules used to count only `self.x =`/`@ivar =`, `global`/`nonlocal`, container mutators
  and (ruby) bang methods -- never a plain `x = v` -- so `x = x + 1` counted in lua/php/shell/go and
  not in python. #2817 adds the assignment arm, anchored on the black/PEP8 convention that a
  statement writes with a **space before `=`** (`x = 1`) while a keyword argument does not (`x=1`):
  a statement-start bare lvalue with `.attr`/`[idx]` tails, `[ \t]+=`, `(?![=])` (and ruby
  `(?![=~>])`), and the shared trailing-comma guard. That counts `x = v`, `obj.attr = v` and
  `d[k] = v`, and excludes `foo(x=1)`, `def f(x=1)`, `x == 1`, and annotated `x: int = 1` (a
  declaration-with-initializer). ruby keeps `CONST = 1` out (lowercase-initial lvalue -> constants
  are Immutability, `freeze_hits`). Repriced the corpus python 1490 -> 11647, embedded_python 191 -> 894, ruby
  64 -> 140; the kwargs / multi-line-call false-positive rate is ~0.02% (a handful of last-argument
  spaced kwargs with no magic trailing comma in non-black multi-line calls). **Residual:** compound
  assignment (`x += 1`) and unspaced `x=1` are not counted -- the space anchor is deliberate.
- **A class-body field initializer** (`count = 0;` inside a TS/JS class, an enum member's last
  line, a kotlin named argument without a trailing comma) is indistinguishable from a statement
  at the text level. The trailing-comma guard `(?![^\n(]{0,300},[ \t]*$)` removes the common
  case; the remainder is a bounded over-count in the same direction for every C-family language.
- **Default parameter values** (`function f(x = 1)`) are matched where
  the language's `(` is a statement start for the rule (c-family `for (i = 0; ...)`). javascript,
  typescript, java, kotlin, scala, swift, dart and csharp therefore do *not* treat `(` as a
  statement start, and their `for (i = 0` init is counted only through its `i++`.
  php has no such anchor (#11125): a `$x` straight after a type or modifier word, and a plain `=` to a constant-shaped
  value followed by `,` or `)`, are declarations. **Residue:** the second and later names of one `static` / property
  list, a default spelled as an expression, and `$x = 1` as a call argument (not counted).
- **PHP and Ruby forms still open** (#11125): php `array_walk`, `settype`, `preg_match` and other by-reference out
  parameters; ruby an assignment opened by a bare `(`, a second target chained on one line (`a[x] = b[y] = v`), a
  multiple assignment or `=` whose line ends in a comma, and a user's own bang method is not a write.

- **Kotlin, Swift and Scala** (#11125, parser cells). A write is a plain or compound re-assignment (a `!!` or `?.`
  chain, a `[...]` or `(...)` target, Swift's `&+=`, Scala's `++=` / `--=`), `++` / `--`, a standard in-place mutator
  call on a receiver (Kotlin and Swift also with a trailing closure) and Swift's `swap(&a, &b)`. Not a write: a
  `val` / `var` / `let` with its initializer, a named argument, Swift's `_ = f()` discard. In Kotlin and Scala a plain
  `=` directly inside `(` names an argument, wherever it stands and however long its value is, and one directly inside a
  Scala `for {` defines a value (the `named_argument` scope filter); a lambda or block inside the `(` still writes.
  Kotlin also reads a plain `=` to a lowercase target after `->`, `)` or `else`, and Scala after `=>`, `)`, `else`,
  `then` or `do`. Still open: a Swift tuple assignment `(a, b) = ...` and a Swift plain `=` after `->`, `else`, `)` or
  `case x:`; a Kotlin target that starts with a capital after those openers; a Scala write inside a lambda written
  directly in a `(`; a `.sort {` or `.removeAll {` that starts its own line.
- **Python and embedded Python** (#11125). A write is also read after a one-line compound header (`if`, `elif`,
  `else`, `for`, `while`, `with`, `try`, `except`, `finally`), and the in-place mutators include `add`, `insert`,
  `clear`, `sort`, `reverse`, `discard`, `appendleft`, `popleft` and `popitem`. Still open: a header that holds a `:`
  of its own (`if x[1:]: n += 1`); a one-line `case` arm; an augmented assignment in a one-line `def` or `class`; a
  module function that shares a mutator's name and returns a copy (`np.sort(x)`, `np.add(a, b)`) counts as a write.

## Julia (#11125)

Julia has no declaration keyword, so a plain `x = v` is a first binding or a write and one line cannot tell which. The
rule counts what must already exist: compound and broadcast assignment, an element or field target, a call of a `!`
function (`Mod.f!(`, `f!.(`), `global x = v`, `@. y = v` and a re-binding that reads its own name (`x = x + 1`). Method
definitions (`function f!(`, `f!(x) = v`, `Base.f!(x::T, ...`), first bindings, `local`, `const`, keyword arguments and
NamedTuple fields are not writes. Open: a plain re-binding (`x = v` after `x` exists) is missed; a `!` call inside a
string is shielded by the engine, not by the rule.

## Adding a language after this

When you write a new language's `state_mutation` rule, answer these in order:

1. Does the language have a declaration keyword or a type-before-name form? Then anchor the
   assignment to a statement start with a bare lvalue, so the declaration form cannot match, and
   add the compound operators and `++`/`--` with an operand touching them.
2. If it has no declaration syntax, the assignment statement *is* the write: count it, and say so
   in the rule's comment (corollary 1's fallback).
3. Add the in-place container/structure mutators with their receiver's dot (`\.push\(`, never
   `\bpush\b`), so a method *declaration* of the same name does not count as a call.
4. Never match a type or modifier that names mutable state, a read (`this.x` as an rvalue), a
   bind, a cast, or a token another rule already owns for the same construct. If a corpus
   measurement shows the rule firing on one, that is a bug in the rule, not a quirk of the corpus.
5. If the language has no assignment at all, pick the construct that performs a write (a store
   mnemonic, a data-modifying statement, a `SET`), add it to the fallback table above, and record
   any deliberate dual with another rule in keyword-rosetta's ledger as `keyword-overlap`.

## JavaScript: destructuring defaults and the DOM child-list mutators (holdout, 2026-12-02)

- A default inside a destructuring PATTERN is part of a declaration, not a write (corollary 1): `const { depth = 1 } = o`,
  `for (const { a = 1 } of xs)`, `function f({ depth = 1 }) {}`. The rule recognises a `{` that opens a pattern (after
  `const` / `let` / `var`, `(`, `,` or `=`; not `:`, since `case 1: {` opens a block) and does not read the first property inside it as a statement start (#9935).
  Residue: a default in a NESTED pattern (`const { a: { b = 1 } } = o`) and the last property of a pattern written over several lines with no trailing comma still reads as a statement.
- Removing an entry from a live container is a write (owner ruling 2026-12-02, Q4: see `docs/cleanup_rule_contract.md`, C5b).
  The mutator vocabulary is the container methods (`push` ... `clear`, `delete`) and the four DOM Node child-list methods
  (`removeChild`, `replaceChild`, `appendChild`, `insertBefore`).

## First bindings in Python are declarations (#11125, replaces #2817 for Python)

Owner ruling 2026-12-23: for `python` and `embedded_python`, a first assignment is excluded. A plain `x = v`, `a, b = v`
or `x := v` that is the first binding of every name it binds, in its function, class or module scope, brings state into
existence (corollary 1) and is not a hit. #2817 counted it, on the grounds that Python has no declaration syntax.
Re-binding a name (a parameter included), augmented assignment, an attribute or item write and a container mutator
call still count. The `global` / `nonlocal` statement is not counted; the write it allows is. The rule's regex is
unchanged: the detector drops these hits (`_python_declaration_offsets`, scope filter `python_first_binding`).
The parser oracles (`family_oracle.py`, `family_oracle_ts.py`) read the same sentence. Ruby keeps #2817.

A dropped binding is still evidence that the file is code. The detector reports the number per file (`first_bindings`,
not a signal and in no report), and the statistical auditor adds it to its density counts, so a module that only binds
constants is not excluded as a data dump.

"First" is textual order within a function, class or module scope, a stated approximation: an assignment in an `else:`
arm after one in the `if` arm reads as a re-binding, and an assignment inside a loop body reads as a first binding
although later iterations re-bind it.

Measured on language-crucible v1.9.0 (`family_oracle_sweep.py`, `state_flux` against the oracle's writes):

| language | recall | precision | note |
|---|---|---|---|
| Java | 0.996 | 1.000 | |
| JavaScript | 0.995 | 0.990 | writes in expression position counted (#11125) |
| TypeScript | 0.986 | 0.997 | left: cast lvalues (`(x as T).y = v`), call-argument and `(`-only assignments, the second write of a chain |
| Python, before the ruling | 0.995 | 0.521 | 2,494 hits, 1,306 oracle writes |
| Python, first bindings not counted | 0.992 | 0.997 | 1,299 hits |
| Go | 1.000 | 0.982 | writes through a cast or a call result counted, receives not (#11125). Left: for-header `x = v` (#2765), members of a grouped `var (` / `const (` block read as writes |
| Rust | 1.000 | 0.989 | tuple fields, match arms, call-result targets and turbofish mutators counted (#11125). Left: multi-line attribute arguments read as writes |
| PHP | 0.999 | 1.000 | 0.984 / 0.875 before: parameter defaults no longer count; in-place array functions and destructuring do; `unset($a[$k])` is a write since #12170, `unset($x)` stays `cleanup`'s |
| Ruby | 1.000 | 1.000 | 0.935 / 1.000 before: `@h[k] =`, compound, multiple and in-condition assignments counted (#11125) |
| C | 1.000 | 0.999 | 0.992 / 0.999 before: cast, parenthesized and call-result targets and writes led by `else`, a label or `case` counted (#11125) |
| C++ | 1.000 | 0.989 | 0.968 / 0.989 before: the C forms, `std::swap` / `exchange` and container mutators (#11125). The 6 "false" hits are real writes the parser reads as declarations after a macro with no `;` |
| C# | 1.000 | 1.000 | 0.981 / 0.997 before: `??=`, deconstruction, `ref` / `out`, collection mutators; object initializers and `out _` not counted (#11125) |
| Shell | 1.000 | 1.000 | 0.98 / 0.96 before: writes after `;`, `&&`, `then`, `do` or a `case` arm, `${x:=d}` and `printf -v` counted; environment prefixes (`IFS= read`) not (#11125) |

C, C++ and C# neighbour forms (#11125). Covered: `x`, `*p`, `a.b->c[i]`, `ns::x`, `(*p).x`, `((T *)t)->f`, `f(o) += n`, compound
and shift assignment, `++` / `--`, writes after `;`, `{`, `}`, `:`, `else`, `do`, and in `if` / `for` headers. Open:
- C / C++: the second declarator of `int i = 0, j = 1;` counts (a false hit); writes inside a `#define` body count; a
  parenthesized target straight after `)` (`if (a) (*p).x = 1;`) and a variable named `override` set to `0` are missed.
- C++: a templated call target (`ref<int>() += 2;`) is missed.
- C#: a member reached through a generic type (`A.B<int>.C = 1;`) is missed.

Shell neighbour forms (#11125). Covered: `x=v`, `x+=v`, `a[i]=v` after a line start, `;`, `&&`, `||`, `&`, `|`, `{`, `(`,
`then`, `else`, `do`, `if`, `while` or a `case` pattern; `(( ))`, `$(( ))`, C-style `for`, `let`; `${x:=d}`, `printf -v`.
`declare` / `local` / `typeset` / `readonly` declare, `export` is `api`'s, and `FOO=bar cmd` sets one command's
environment: none count. `read` / `mapfile` / `readarray` are `io`'s and `unset` is `cleanup`'s (corollary 4).
Open: a `getopts` target and an assignment inside `eval "x=1"` are not counted.
