---
description: "> **One entry is one distinct callable unit, by name, that the function's own body invokes -- a"
---
# The `calls_out` rule contract (#3327)

> **One entry is one distinct callable unit, by name, that the function's own body invokes -- a
> call, a constructor or conversion, a macro, or a verb-form invocation (`CALL`, `PERFORM`,
> `EXEC PGM=`, a command word) -- other than the function itself.**

Declared 2026-09-23 by #3327, step 0 of the function call graph (#3265). Precedents:
`docs/import_rule_contract.md` (#2875), `docs/unreferenced_by_name_contract.md` (#2806). The
machine-readable row is `gitgalaxy/standards/signal_contracts.py`, and the pins are
`tests/extraction/languages/test_calls_out_contract_3327.py`.

**Status: `declared`, not `stated`.** The sentence, the corollaries and the four product
decisions below are fixed. The rules that disagree are **filed, not fixed** (#3359-#3362), which
is how `signal_contracts.py` defines `declared`. The row becomes `stated` when those land.

`calls_out` is not a count. It fills each function's `calls_out_to`, the ordered list of distinct
callee names, which `function_data.calls_out_to` persists as JSON. Today its readers are the
test-to-production mapping in `network_risk_sensor.py` and the wrapper census in
`wrapper_extractor.py` (#3313). #3265 adds the resolver (#3328), which links each name to a
definition, the qualifier (#3329), and function PageRank (#3330). No formula reads the list's
length, so its `site` kind has no commensurability consequence yet.

## The four decisions (#3327, decided by Joe 2026-09-23)

| question | decision | consequence |
|---|---|---|
| Built-ins / stdlib (`print`, `len`, `console.log`) | **They are calls.** The resolver (#3328) labels them `external` because nothing in the repo defines them. Extraction does not filter them. | Fixed by #3361 (after #3328): `_CALLS_OUT_GLOBAL_IGNORE` and the per-language `_calls_out_ignore` sets hold keywords, pragmas and syntax only. |
| Recursion | **Dropped.** `calls_out_to` never lists the function's own name. | Matches today. A self-edge adds nothing to fan-in, and in PageRank it only inflates the node's own score. A call to a *different* unit of the same name is not recursion (#5628, owner 2026-10-19): `Scope::f` calling the free `f`, or C# `IEnumerable.GetEnumerator` calling `GetEnumerator`, keeps the edge when the file has another unit named exactly `f`; with none, or written `this->f(` / `Scope::f(`, it is recursion and dropped. The same holds for a bare-named method (#5699): in Python, JS/TS, PHP and Rust a bare `f(` inside a class's method `f` is not the method (it needs `self.f` / `this.f`), so it reaches a free `f` and is dropped only when none resolves; Go does the same for a method whose header names a receiver (`func (s *S) f(`; it has no enclosing class in the scan), and so does Objective-C / ObjC++ (a method is reached by `[self f]`, so a bare `f(` is the C function); Kotlin, Swift, Java, Ruby and C# (a member shadows the free function) keep dropping it. A same-name call through another receiver or scope is not recursion either (#8161): `super().m()` / `super.m()` in `m`, `w.next.Close()` in Go's `Close`, `self.repo.save()` in `save`, `Base::Put(k)` in `Put` are kept with those qualifiers only (Python's `super(...)` receiver is recorded as `super`, so the parent-class lookup runs); a bare call, `self` / `this` / `cls` / `Self` or the Go method's own receiver variable is still the unit itself. A JS/TS member (object-literal method, `inst.f = () => f(inst)`) counts as a method for the bare-name rule. The resolver prunes any link that still lands on the unit itself. |
| Multiplicity | **Deduplicated.** Call-site counts are not recorded, and function-graph edges are unweighted. | Matches today. A call inside a loop is not more dependency than one outside it. |
| References vs invocations (`map(f, xs)`, bare `@decorator`, `getattr`) | **Invocations only.** | See C1. |

## Corollaries

**C1 · Invocation, not reference.** A name passed as a value is not a call: `map(visit, xs)`
lists `map`, not `visit`. The same goes for a name that is assigned, returned, or named in a type
or signature. This is `unreferenced_by_name`'s corollary 3 seen from the calling side.
- A decorator applied without arguments (`@cache`) is a reference.
- A decorator factory that is itself invoked (`@retry(3)` in Python/TypeScript) is a call to `retry`.
- Metadata annotations (`@SuppressWarnings("x")`, `@available(...)`, `@Throws(...)`, C#
  `[Obsolete(...)]`) are declarations, never calls, even with parentheses.
- Dynamic dispatch (`getattr(o, n)()`, `call_user_func($f)`, `send(:m)`, `eval`) is a call to the
  dispatcher. The dynamic target is not recorded, since there is no AST and no data flow.
- A call of a value that has no name directly before its argument list or postfix operator draws no entry of its
  own (#10124, out of contract): `f()?.()` lists `f` once, for the inner call, and `xs[0]!()` or `d[k]?(1)` list
  nothing, since naming `xs` or `d` would be a false edge. TypeScript's `run<T>!()` is no call at all. A call that
  does name its callee through an operator (`run?.()`, `f!!(a)`) records the same argument count and types as
  the plain form, in the languages that record them.
- A JS / TS tagged template is a call of its tag (`` run`a` ``). A tag with no name draws no entry, as above:
  `` make()`a` `` and `` styled(B)`a` `` list only the inner call, `` tags[0]`a` `` nothing. A name spaced from its
  template, on the same or a later line (`` run `a` ``), is read only where a value may start, since prose reads the
  same (#10124). Known misses: a unit holding a JSX closer, a tag after `)` or `new`, a same-line comment before
  the name or any comment after it, and a spaced `<T>` or `!`.
  `$` is a JS/TS name character (#10124): `$(`, `$$(`, `$a(`, `this.$emit(` and the zx tag `` $`ls` `` call the
  whole name, and `foo$bar(` calls `foo$bar`, never `bar`. `$.each(a, function() {` is no unit and `$.fn.x = function` is; `$.ajax(` calls `ajax`, `jQuery(x)` calls `jQuery` (examined, in contract, #10124). Known miss: `const $ = (x) => x` draws no unit.

**C2 · Keywords are never calls; built-ins are.** A control-flow, declaration or operator
keyword followed by `(` is not a call: `if (`, `foreach (`, `elseif(`, `returns (`,
`pub(crate)`, `let (a, b)`, `case (x, y)`, `not (`, `func() {...}`. A built-in or stdlib
function is a call (decision 1): `print(`, `len(`, `printf(`, the `log` of `console.log(`,
zig's `@intFromEnum(`. A load form that the `import` contract owns (`require(`, `import(`,
`include`) is `import`'s, not a second signal here (COUNT_CONTRACT corollary 4). Keywords are per
language: `throw` is one in C++, Java and JavaScript, but go's runtime `throw("...")`, matlab's
and haskell's are functions, so it sits in each keyword language's `_calls_out_ignore`, never in
the global set (#3645). A contextual keyword is one only where it is read so: the `of` of `for (const x of (e))` and a type-position `readonly (A | B)[]` are no calls, while `of(x)` and `readonly(x)` are (javascript, typescript; #10128). A keyword written as a member name is a call:
`p.catch(f)`, `module.if(x)`, `$q->unless(1)` (javascript, typescript, python's soft words, zig, php, perl; #3641;
swift, groovy, lua's `.` and `:`, and the non-reserved words of dart, including its `..` cascade, and of scala; #10126;
ruby and crystal's `.`, `&.` and `::`, and powershell's `.` and `::` in any case, touching the name; #10123). A
word the language reserves even after the dot is not (`_NEVER_MEMBER_WORDS`), nor is crystal's cast `x.as(T)` or its metaclass type `Foo.class`. In javascript and typescript the
`#` of a private name belongs to that member access (`this.#if(a)` calls `if`, receiver `this`), and
`in`, `instanceof` and the `of` of a `for (x of (y))` head are operators (`of(a)` elsewhere is a call).

**C3 · Constructors, conversions and macros are calls to the name written.** `new Foo(a)`,
Python `Foo(a)`, rust `Some(x)`, go `uint32(x)`, C `Py_DECREF(o)` and m4 `AC_DEFUN(...)` are all
calls to `Foo` / `Some` / `uint32` / `Py_DECREF` / `AC_DEFUN`. A go conversion to a parenthesized type,
`(*T)(x)` or `(*unsafe.Pointer)(p)`, is a call to `T` / `Pointer` (#3645). A go generic call is a call to the function, `f[T](x)` to `f` (#5634, #12187): the bracket is read as type
arguments when its spelling is a type (`f[int]`, `f[*T]`, `f[pkg.T]`, `f[[]byte]`, `f[struct{}]`, `f[<-chan int]`,
`f[[4]byte]`, `f[List[int]]`), or, for a bare name, on evidence from the same file (a type parameter in scope, a type the
file declares, or a generic function the file declares). Otherwise `handlers[key](x)` is an indexed call and lists
nothing. Not read: a bare type declared only in another file, and type arguments split over lines. The resolver matches the name to a
class, type, variant or macro definition, or labels it `external`. A language whose indexing is
spelled exactly like a call (matlab `x(1)`) cannot tell the two apart without types. That is an
inherent limit, recorded per language, not something a rule fix can reach.
A Swift freestanding macro expansion is a call of the name written, without the `#` (#12187): `#expect(x)`,
`try #require(x)`, `#Preview { }`, `#Predicate<Item> { }`. The `#` forms that are Swift's own syntax are not calls:
`#if` / `#elseif` condition lines, `#available`, `#unavailable`, `#selector`, `#keyPath`, the literal forms
(`#colorLiteral`, `#fileLiteral`, `#imageLiteral`), `#sourceLocation`, `#warning` and `#error`. `#"..."#` is a
string. Not read: a `\#(x())` hole inside a raw string. Swift reserves neither `require` nor `include`, so a call of
either name is listed.
JavaScript in a host file (a `<script>` block of an html file, #10124) is read with the JS call forms of a `.js` file: template-literal holes, tagged templates, JSX tags, keyword-named members, `$` calls, the module unit and the recursion rule. The scan takes the segment's language for these, not the host's (`StructuralExtractor._call_lang`). Open: the detector's segment split has no `<!-- -->` comment guard (prism has one, #9554), so a commented-out `<script>` is still read.
A JSX / TSX element naming a component is a call to it (#10124, decided by Joe 2026-12-04, CALL-JS-030 /
CALL-TS-015): `<Foo />`, `<Foo>…</Foo>` and `<UI.Button />` call `Foo` / `Button`. A lowercase intrinsic tag
(`<div>`, `<motion.div>`) and a fragment are not calls. The engine draws it only on positive evidence from the file
(`template_holes.jsx_component_names`): the name (for a dotted tag, its head) is imported or declared as a function,
class or component value, and nothing in the file also binds it as a parameter, destructured target or other
variable, so `const Icon = props.icon; <Icon />` draws nothing. A dotted tag of a non-relative import draws nothing;
a bare tag imported from a declared package or `node:` resolves like a bare call (#10145). Known misses: a name
shadowed anywhere in the file, a tag after `//`, `/*` or a backtick in JSX text, and an opening tag over 2000
characters.
A call inside a string's interpolation hole is a call (#3641), also in a multi-line literal that prism blanks as data:
a groovy triple-double-quoted GString's `${...}` and a PowerShell `@"` here-string's `$(...)` stay in the code stream
(`template_holes.blank_keeping_multiline_holes`, #10126). Open: PHP heredoc `{$o->m()}` and Python triple-quoted
f-strings are still blanked whole.
Ruby and Crystal write a construction as `Const.new` (#3641): the recorded callee stays `new`, and the
resolver reads it as a call to the class when every segment of `Const` names a repository class or module,
so it reaches `initialize`, else the class. It draws nothing for a variable or unknown receiver, an
unscoped core class name (`Hash.new`), a scoped name whose namespaces are not in the class's file, or
classes of one name it cannot tell apart; a class's own class-level `new` keeps the call (`def self.new`,
`def Const.new`, one in `class << self`, `define_singleton_method(:new)`). An instance method named `new` is not
one (#10123).
A construction through the surrounding class is the same call (#10123): `self.class.new` in a method, and a bare
`new` or `self.new` in a `def self.x` (or `def Cls.x`, or in `class << self`), reach the owner class's `initialize`; `::Foo.new` and
`::Api::Client.new` read as `Foo` and `Api::Client` (the root `::` joins nothing before it). A bare `new` in an
instance method is an instance-method call and draws no construction. Known misses: a local
variable named `new`, and an owner that is a module (a module and a class cannot be told apart).
Classes of one name in different modules are told apart by their full module path (#10123): `Alpha::Widget.new`
reaches `Alpha::Widget`, written nested or as `class Alpha::Widget`, when exactly one class has that path and no
longer path ends in it. An unscoped or partly scoped name (`Widget.new`, `Inner::Widget.new`) is looked up from
where the call is written (#10123): the innermost enclosing module or class that declares it wins (Ruby: the nesting
as written; Crystal: every namespace of the path), and when that class cannot be pinned no other one is picked. A
rooted `::Widget.new` is never rebound this way. Every other message to such a class follows the same lookup
(#10123): `Widget.build`, `Widget::build`, `Widget.new.hello`, and a message to a local built with `Widget.new`; a
method defined only on another class of the name draws no edge. After the enclosing scopes the lookup tries the
caller class's ancestors (mixins, then superclass; Crystal tries them before the outer namespaces), then the
top-level class of that name (#10123). A method in `class << self` looks up from the class the block opens, without
that class's superclass. An ancestor match draws no edge when the ancestor's name fits two paths or another class
has the caller class's name. A class reopened in several files is one class (#10123): a message reaches the file that
defines the method, `new` reaches the one file that defines `initialize` (two files defining it draw no edge: load
order decides), and a method the named class lacks is looked up in the bases that class itself declares (mixins, then
superclass), never another same-named class's. Not told apart: two such classes in one file.
A *pattern* is not a call, even though it is spelled like one (#3641, decided by Joe
2026-09-25): rust `Data::Struct(x) =>` and `Ok(t) =>` in a `match`, and any destructuring
pattern that only tests or binds, construct nothing. The same `Ok(t)` in an expression is a
constructor call. Rust's own pattern (`CALLS_OUT_RUST`, #3643) drops a capitalised `Name(…)` whose
one-line argument list is followed by `=>`, a pattern `|`, a binding `=` or a guard `if`; it also
takes macros (`format!(`, `vec![`) and turbofish calls (`collect::<Vec<_>>()`; the generic list may nest four
levels and hold `->`, a tuple type or a const-generic `{..}` block, #6454). A closure-trait bound
(`F: Fn(&T)`, `impl FnOnce(u8)`) is a type, and `Fn`/`FnMut`/`FnOnce` are in rust's keyword set (C2).
The pattern operand of `matches!` / `assert_matches!` / `debug_assert_matches!` (`matches!(x, A(_) | B(..))`)
is a pattern too, though its last alternative is followed by the macro's `)`: rust's `_calls_out_masked_blocks`
blanks it (its `mask` group, #6454). The macro name, a guard's calls and a first operand's calls stay; the
first operand may hold calls, `[..]` arrays and `{}` closure bodies (balanced groups, two deep), and the pattern is
still masked.

Scala writes a call whose argument is a block without parentheses (#3641): `xs.foreach { .. }` and
`x.map[T] { case .. }` call `foreach` / `map`. The dotted form with the `{` on the name's line is read, standard
library names included (unlike Kotlin's trailing lambda, #6266); a dotted type name before a template body
(`package a.b {`, `extends a.B {`) is not a call. The receiver-less form (`synchronized {..}`, `intercept[E] {..}`,
#10126) is read where an expression may start: not a declaration, parent, type ascription or refinement, and not after
another operand. Infix `xs map {..}` (also `lock synchronized {..}`, `"a" in {..}`) is read when a non-keyword operand (a name, a
closing `)` `]` `}` or a literal) and a space precede the name on its line; it carries no receiver.
A Scala 3 colon argument (#10126) is read when deeper-indented lines follow: `xs.foreach:` and `xs.map: x =>` call
`foreach` / `map`; a receiver-less `locally:` only in this block form (`self: Base =>` is a self type). A `:` that ends a
template head, a parent list or a name inside `(` / `[` is not a call, and neither is the one-line `xs.map: x => x`
(a type ascription). The `{` may open on the next line, and the receiver's `.` may end an earlier line
(`xs.` / `map {..}`; #10126). One newline before the `{` is an argument block, as the language reads it; a blank or
comment-only line between them is not read, nor is a `{` after a declaration head, a parent list or a return type, or
under a line ending in `,` or `:`. A type path split after its dot stays split. Infix `xs map:` and a bare
call after a line ending in `,` are not read. A leading infix word on a continuation line is told apart by its deeper
indent; one written at the same indent is read as a call.

Lua also calls without parentheses when the one argument is a string or a table (#10126): `f"s"`, `f 'q'`,
`f[[s]]`, `f{..}`, `o:m"x"` call `f` / `m`. The argument must start on the name's line and the name must not be a
reserved word (`return {`, `or ""`). An argument on the next line is not read. Groovy's command syntax (`sh 'ls'`,
`println "x"`) and trailing closures (`xs.each {`, `node {`) are not read (#10126): the first needs statement-position
and declaration rules, and the tree-sitter-groovy reference cannot score the second.

F# applies a function without parentheses (#10126). Beside `f(`, only the forms whose syntax alone proves an
application, or an argument beside the name, shows it are read: the right operand of `|>`, `||>` and `|||>` (`xs |> List.map g` calls `map`); the name that
starts an expression before `<|`, `<||` or `<|||`; and a function with an argument after `do!`, `return!`, `yield!`,
`match!`, `let! p =`, `use! p =` or `and! p =`. Plain application (`f a b`) is read when the argument starts on the
name's line and the name starts an expression: a line, or after `=`, `->`, `then` or `else`. After `(`, `[` or `;` a
capitalised name also needs a literal, `(` or `[` argument, because `(Some x)` is usually a pattern. Type applications
(`string list`) and a match arm without its bar (`Some x ->`) are not read.

Out of contract: `>>` / `<<` operands (composition builds a value and invokes nothing) and constructor patterns. Not
read: a bare `return! task`, an argument that starts on the next line or with `{`, and custom operators such as `<|>`
or `|>>`.

**C4 · A transfer is not a call.** An unconditional jump that does not return (`goto`, COBOL
`GO TO`, assembly `jmp`, AGC `TC Q` used as a return) is not an invocation. The branch contract
(#2822) says the same. **Where the jump's target is a callable unit, the transfer is kept
beside the calls, not dropped** (#3362, decided by Joe: option C). A COBOL `GO TO <paragraph>`
lands in the function's `transfers_to`, through cobol's `_transfers_out` helper pattern. The
resolver links it like a call, as an `fcall_data` row of `kind = 'transfer'`. Reachability,
blast radius and function fan-in/PageRank follow it; the call-resolution rates and the
file graph do not. Dropping it outright would have orphaned the quarter of the crucible's
COBOL paragraphs (2,288 of 9,148) that nothing PERFORMs, which is also how the mainframe answer
keys read liveness.

**C5 · A declaration is not a call.** A function or class declared inside the body
(`def inner(`, `local function f (`, a nested `fn`) is not a call to `inner`. Shared
`CALLS_OUT_C_STYLE` still matches these headers, and since #3360 the detector drops a capture
that sits on a nested header of the language's own `func_start` rule when the slicer emitted that
nested unit. A later real call to `inner(...)` in the same body is kept.

**C6 · The entry is the bare name.** `obj.save()`, `self.save()`, `utils.save()` and
`Store::save()` are all `save`. The qualifier (`obj`, `self`, `utils`, `Store`) is a separate
datum (#3329), kept beside `calls_out_to` and never folded into its elements. That keeps the list's
element type, and every consumer, unchanged. Separators read as `.`; C++ and Rust mark a scope path
with a leading `::` (`::std`, `::Store`; #3784, #8161 R1), so `Store::save()` is told from `obj.save()`.
A Go method's own receiver variable is recorded as `self` (`s.store.Get()` in `func (s *S) f` is
`self.store`; #8161 G1), its receiver type being the method's owner. Positional-invocation languages (jcl, #3292) are the
one exception to self-removal: a step that runs a program of its own name is not recursion.
A Python receiver whose first name the file imports outside every function, and the function (or a function around it)
binds as a variable, is that variable, not the module of the same name: `def f(h): h.g()` draws no module edge (CALL-PY-048). A name the function
imports itself, loads with `import_module` / `__import__`, declares `global` or takes as `h=h` stays the module. A plain assignment also binds a module: `h = importlib.import_module("a.b")`, `h = __import__("a.b")` (the top package) or `h = m` / `h = pkg.mod` for an imported module (CALL-PY-079 to 084). It is read only when no other bare use of `h` (or `m`) in the file could rebind it: anything but `h.x`, `h = None`, `return h`, `global h` or `h is None` leaves the call unlinked (CALL-PY-085 to 093).
A JS/TS receiver that names a local object resolves in its own file (#10124): when the file binds `api` once, to an object literal or by `api.run = function`, `api.run()` links to that member, and so does `this.run()` in a sibling member that is not an arrow (CALL-JS-028, 100 to 104). Any doubt about what the name holds (a second binding, a parameter of that name, a reassignment, a spread, an import, a wrapped or nested literal) draws no such link. An imported object is not followed.
A Ruby/Crystal call split from its receiver at the dot is the same call (#10123): `g.` or `g&.` ending a line, then the name on a following line (blank and comment lines between allowed), and `&.name` leading a line (so also Crystal's block shorthand, `map(&.name)`, `try &.close`; CALL-CR-034); Ruby's `g.` / `title = v` calls `title=`. Heredoc bodies still read as code (Crystal, `<<~'TAG'`) make prose after a full stop look like this, so a name followed by two more bare words is not taken; open: a one-word prose line there, and `::` ending a line before a name other than `new` (CALL-RB-193 to 197, CALL-CR-032, 033).

A Ruby attribute write calls the writer (`x=`), not the reader (#10123): `a.x = v`; every `recv.x` target of a multiple assignment that opens a statement (splat and nested targets too); `rescue => a.x`; `for a.x in`; and `a.x += v` calls both, also split at the dot (`a.\n x += 1`) or on a call-result or index receiver (`f(1).x += 1`, CALL-RB-112, 113, 198 to 204). Open: a multiple-assignment target list split across lines, and Crystal, which still records the reader for every write.

A Ruby/Crystal self-directed message (`m()`, `self.m`, `self.class.m`) from a class whose leaf name another module also uses (#10123) reaches only a method in a file that declares the caller's own full path (`A::W`), or an ancestor of it that no other module shares; a reopening file of `A::W` without `m`, or a subclass of a shared leaf, draws no edge rather than the nearest same-leaf class's `m` (CALL-RB-158).

A Ruby/Crystal unscoped core class name (`Hash`, `File`, `Set`, ...) is a repository class only where a module the caller is written in declares it (`module Foo; class Hash`, #10123): `Hash.new`, `Hash.m` and a local bound by `Hash.new` reach `Foo::Hash` from inside `Foo`, and from anywhere else (or from another module) draw nothing, since that name is the core class (CALL-RB-159, 160).

A Ruby/Crystal `Name.new` where a repository `module` (or Crystal `lib`) is named `Name`, unscoped, scoped (`Foo::Name`), rooted or through a local bound by it, constructs nothing and draws no edge (#10123, CALL-RB-161, 162); a message to the module (`Name.helper`) and a class of another name still resolve (CALL-RB-163). When a module and a class share a leaf in different namespaces the unscoped `Name.new` is not guessed, so it draws nothing.

**C7 · Strings and comments are not calls, and blind is declared, not guessed.**
`calls_out` is the one rule that runs after `_apply_literal_shield`, so a name inside a string
literal is not a call. This is a documented exception to STREAM_CONTRACT corollary 1, and tcl's
brace-quoted strings are the gap (#3359). A language with no by-name invocation form, or one where
only an AST could tell (markup, data, config), sets `CALLS_OUT_UNSUPPORTED` and records an
empty list, never a heuristic.

**C8 · A call belongs to the innermost named unit around it** (#3641, decided by Joe
2026-09-25).
- A call inside a nested *named* function belongs to that inner unit only, never also to the
  outer one. This is C5 seen from the body side: the nested function is its own unit, so its
  calls are its own.
- A call inside an *anonymous* function (lambda, arrow function, closure, block, callback)
  belongs to the enclosing named unit. An anonymous function cannot be called by name, so it
  is never a unit of its own, and its body is part of the body it is written in.
- Comparisons follow the same rule: `call_graph_accuracy.py` gives an anonymous function's
  calls to its enclosing named function, never drops them.

## Constructor chaining and casts (#12170, owner ruling 2026-12-28)

Constructor chaining is a call wherever it reaches a real constructor. The entry name follows #3772.

| form | `calls_out_to` | edge |
|---|---|---|
| Java `super(..)` / `this(..)` | the in-repo parent class / the class name | the constructor the argument count picks |
| C# `: base(..)` / `: this(..)` (#12187) | the same; an `I`-prefixed base-list name is read as an interface | the same |
| Kotlin `: this(..)` (#12187) | `constructor`, qualifier `this` | a secondary constructor the arguments fit; none when only the primary one can (it is no unit) |
| Kotlin `: super(..)` | `super` | none yet: the resolver does not expand it |
| Swift `self.init` / `super.init` (#12187) | `init`, qualifier `self` / `super` | a sibling `init` for `self` |

A parent outside the repository leaves no entry. The same ruling makes `super(..)` in JavaScript / TypeScript a call
and the C++ named casts (`static_cast<T>(x)` and its siblings) keywords, not calls: `T` is no callee.

## Kotlin named infix calls (#12170, owner ruling 2026-12-28; #12187)

A named infix call (`key to value`, `0 until n`, `n downTo 0`, `x shouldBe y`) is a call of that name. Its receiver is
the left operand, as in `x.foo(y)`, and it passes one argument. Kotlin's bitwise operator functions written infix
(`shl`, `shr`, `ushr`, `and`, `or`, `xor`) are operators, `bitwise_ops`' alone.

It is read as `operand name operand` on one line: the left operand ends in a name, a literal, `)`, `]`, `}` or `!!`, the
right one starts with a name, a literal, `-1` or `!`, and the word after an infix name is its operand
(`0 until n step 2` calls `until` and `step`). A keyword, soft keyword or modifier is never such a name. Not read: an
operator name broken onto its own line, a backtick name, a right operand that starts with `::`, a left operand ending in
a generic `>`, and a soft-keyword name (`x set y`). `name (..)` and `name { .. }` are read as before. Scala's operand
form (`0 until n`) is not read; its block form is (#10126).

## Rulings on call forms (#3799, owner decision 2026-12-04)

Principle: **capture every real call and dependency, never at the cost of false edges.** These say what the
sentence at the top means for five forms. They are the contract; "engine today" is where the rules still
differ, observed on small fixtures and in the graph comparison.

| # | ruling | engine today |
|---|---|---|
| R1 | A Crystal setter assignment `obj.x = v` is a call to `x=`. | Records `x`, the wrong name. |
| R2 | Behind a shell wrapper prefix (`sudo`, `exec`, `nohup`, `time`, `env`, `xargs`, ...) the wrapped command is the call. The wrapper word is also a call only where it is a real command. | After `sudo`, `exec`, `nohup` and `time` it records the wrapped command only. For `env`, `xargs` and `command` followed by a bare command it records the wrapper only. |
| R3 | Python `(f)(x)` is a call to `f`. | Records nothing, nor for a conditional callee `(A if c else B)(x)`. |
| R4 | In Scheme `((f a) b)`, `f` is called; the outer application has no named callee. | Records `f`. |
| R5 | Scheme quasiquote and `syntax-rules` template text is data where it is written, not a call. | Records some template heads. |

## Edge kinds: every edge has a kind and a confidence (#8161)

Owner-approved 2026-11-09 with epic #8161. `calls_out_to` holds names; the edges the resolver makes from them
(`fcall_data`) are typed:

- **Kind.** What the edge is: `call`, `transfer` (C4), `decorator` and `reference` (C1's two recorded
  exceptions) today, listed in `docs/function_call_graph.md` ("Edge kinds").
- **Confidence.** How it was resolved: the resolver's step (`class`, `qualified`, `typed`, `file`, `import`,
  `unique`, and C's `proximate` (the nearest-path pick among several definitions, #8161) are confident; `unseen`,
  `nearest`, `tie`, `receiver`, `overload` are ambiguous rows, never function edges (an `overload` row's file is
  known, so it joins the file graph, #8161); `none` is external). The step is stored on every row.
- **Metrics are per kind.** `tests/tools/call_graph_resolution.py` reports precision and recall share per step,
  per fcall kind, and, where the reference labels its edges, per reference call kind with the engine's misses
  per kind (`docs/graph_accuracy.md`, "Per-kind metrics"). The gated numbers stay confident `call` edges.
- **A study declares its kinds.** Work that reads the call graph (WIRE, CGT, CGN, CGK, CGR, LAWS in
  temporal-crucible) states which kinds and confidences it counts. A number with no declared kind set is not
  comparable to another.

**An open question becomes a labelled kind, never no-link and never a single guess.** If two readings of the
source are both defensible, the engine records the edges under a kind of their own. A consumer can then take
the confident graph unchanged, or the union, or one reading. Folding the question into "no edge", or into the
one candidate a heuristic prefers, hides it from every consumer. Two such questions are recorded:

| open question | kind | today | planned |
|---|---|---|---|
| **C platform variants:** one function defined once per OS (libuv's `uv__io_poll` in `linux.c`, `kqueue.c`, `sunos.c`, ...); 71% of C's recall gap | `variant`: one edge to each candidate, with the platform when the file says it | the `tie` row stays (ambiguous, no function edge); every candidate is a `variant` row in `fcall_candidates`, with its platform where the path names one (#8161 PR 3; `docs/function_call_graph.md`) | done. The confident graph is unchanged; union and per-platform views are read from `fcall_candidates`, and the gate reports C recall with and without them (not gated) |
| **C++ calls the text does not name:** a constructor (`T x;`, `T x{}`, `make_unique<T>`), an overloaded operator (`a + b`), a conversion, a macro that expands to a call it does not spell; about 35% of C++ misses | `ctor`, `operator`, `macro` (and `conversion`, `dtor` as the reference labels them) | `ctor` is drawn (#8161 PR 4, P3): `T x;`, `T x{..}`, `T x = lit;`, `make_unique<T>(..)` reach the class's constructor as `ctor` edges (fmt: 21 judged, 95.2% precision; the reference's `ctor` edges linked 16.5% -> 17.3%). A namespace-qualified site (`fmt::memory_buffer buf;`) takes the same namespace-qualified path as a written `fmt::file f(1, 2);` (#9328: fmt `ctor` judged 22 -> 30 at 96.7% precision, the reference's `ctor` edges linked 216 -> 223 of 625). `operator`, `macro` and `conversion` are still not drawn. The libclang reference labels its edges with these kinds (`clang_callgraph.py` `edge_kinds`), and the gate reports named-call, labelled-kinds and full-reference recall | `operator` (needs operand types) and `macro` edges |

C3 is unchanged: a constructor, conversion or macro *written by name* (`new Foo(a)`, `uint32(x)`,
`Py_DECREF(o)`) is a `call` to the name written. The kinds above cover the calls whose callee the text does
not write.

## Delta scans and saved facts (#10125)

An incremental scan reads an unchanged file's calls, imports and import names from the baseline DB, not from its
text. The save records the version of those facts by language (`repo_data.fact_versions`,
`state_rehydrator.FACT_VERSIONS`), and a delta scans a file saved at an older version again, once. A change to what
the engine extracts into a persisted per-file fact bumps that language's number, or delta no longer equals full.

## Known-answer cases in keyword-rosetta

[keyword-rosetta](https://github.com/squid-protocol/keyword-rosetta) holds a hand-written oracle of the callees
each control folder must and must not emit (`calls_out_truth.json`, derived from the sources with the engine out
of the loop). Its `check_calls_out_truth` tool compares that oracle with the folder's manifest, not with a scan.

- **batch, mlir, hlo** have 12-probe control folders with oracle entries (keyword-rosetta#150).
- **First batch of call-form plants** (keyword-rosetta#153): a call inside a string and inside a comment, a
  function passed by name, a chained call, a constructor call, and `if (` look-alikes. python, javascript,
  typescript, java and go landed in keyword-rosetta#193. c and cpp (keyword-rosetta#194) and python's `if (`
  look-alike (keyword-rosetta#197) were still in review on 2026-12-09.
- **Not planted:** a `while (` look-alike (a real loop moves the planted branch count), and a constructor call
  in C, which has none. Go's is a named factory call.

## Fallback families

| family | pattern | languages |
|---|---|---|
| C-style | `CALLS_OUT_C_STYLE` `\b(name)\s*\(` | the C-family languages, from ada to zig |
| Ruby | `CALLS_OUT_RUBY`: `obj.name`, `name(`, `name?`/`name!`, a statement-opening command (`puts x`), a command with an argument opening a statement inside a line (`x = f y`, `a; f y`, `{ |p| f p }`, `then f y`; the argument starts with a name, number, quote, `@`, `$` or `:sym`, not `%` or `[`, #10128), a bare name given a block (`run do`, `wrap {}`, #3641; `{` also after a command word or a comma, `puts wrap {}`, #10123); never any other bare word (#3377). `raise` is an error exit and is not recorded (Crystal too) | ruby |
| F# | `CALLS_OUT_FSHARP`: `name(`, the operand of a pipe, a function with an argument after a bang keyword, plain application (#10126) | fsharp |
| OCaml | `CALLS_OUT_OCAML`: a lowercase value at an expression start given an argument (juxtaposition, labelled `~a:`), the operand of `|>`, the head of `@@` (#10702); a constructor, `int list` type or `::` is no call | ocaml |
| R | `CALLS_OUT_R`: `name(` and `pkg::name(`; `function(`, `if (` and the other keywords, and `x$f(` / `x@f(` members are no call; a brace-less `f <- function(x) x` is a unit to the end of its expression (#10705) | r |
| CALL verb | `CALLS_OUT_CALL_VERB` | assembly, fortran, pli, rexx, db2_sql |
| command position | `CALLS_OUT_COMMAND_POSITION` + a keyword `_calls_out_ignore` | tcl, powershell, livecode |
| lisp | `CALLS_OUT_LISP_FAMILY` | scheme |
| own | a language-local rule | abap, agc_assembly, batch, cobol, haskell, hlasm, hlo, jcl, makefile, mlir, objective-c |
| blind | `CALLS_OUT_UNSUPPORTED` | 18 languages (C7) |

## Audit (language-crucible v1.4.0, engine `origin/main` 48efa456)

`funcs` is functions sliced on the crucible; `names` is distinct callee names emitted, summed
over functions. Disagreement classes: **K** keyword captured (C2, #3359) · **A** annotation
captured (C1, #3359) · **S** string content (C7, #3359) · **D** nested declaration (C5, #3360)
· **G** transfer captured (C4, #3362) · **I** inherent (C3) · **R** ledgered recall/precision
gap from #3264. **B** (built-ins filtered, C2, #3361) applied to *every* C-style, lisp and
command-position language through the global ignore set, so it is not repeated per row. #3361
fixed it: the census below predates that fix.

| language | family | funcs | names | verdict |
|---|---|---|---|---|
| abap | own | 124 | 1 | agrees (PERFORM, CALL FUNCTION/METHOD/TRANSACTION) |
| ada | C-style | 962 | 2,713 | K: `is` (269, expression-function `is (`), `else`/`then`/`not`; pragmas already ignored |
| agc_assembly | own | 812 | 829 | agrees; `TC Q` (61) is the return idiom through the Q register, not a call -- K |
| apex | C-style | 38 | 197 | agrees |
| assembly | CALL verb | 1,114 | 267 | agrees (`call` only; `jmp` is a transfer, correctly not captured) |
| batch | own | 0 | 0 | agrees (`call :label`); no functions sliced on the crucible |
| blp | blind | -- | -- | agrees (C7: declared blind) |
| bms | blind | -- | -- | agrees (C7: declared blind) |
| c | C-style | 1,743 | 9,174 | agrees; macros are calls (C3) |
| cobol | own | 9,154 | 9,614 | ~~G~~ fixed by #3362 (`GO TO` is now `transfers_to`); K: `PERFORM VARYING/UNTIL` (inline PERFORM, 35) |
| cpp | C-style | 1,370 | 9,068 | K: `static_assert`, `operator()`, `if constexpr`; macros are calls -- mostly agrees |
| csd | blind | -- | -- | agrees (C7: declared blind) |
| csharp | C-style | 964 | 4,722 | K: `foreach` 67, `nameof` 37, `default(T)`, `var (a, b)`, `static` lambdas, pattern `is`/`not`/`or` |
| css | blind | -- | -- | agrees (C7: declared blind) |
| csv | blind | -- | -- | agrees (C7: declared blind) |
| dart | C-style | 1,750 | 2,652 | A: `@pragma(`, `@Deprecated(` (37) |
| db2_sql | CALL verb | 1,426 | 354 | agrees (CALL + named routines, #3305) |
| dockerfile | blind | -- | -- | agrees (C7: declared blind) |
| embedded_python | C-style | 135 | 527 | D (nested def); B |
| fortran | CALL verb | 139 | 415 | agrees (CALL) |
| glsl | C-style | 0 | 0 | no functions sliced on the crucible (no evidence) |
| go | C-style | 897 | 4,732 | K: `func` literal (436); conversions `uint32(x)` are calls (C3) |
| groovy | C-style | 745 | 1,760 | A: `@Issue(` etc. (71). Not captured: command syntax (`sh 'ls'`) and trailing closures (`xs.each {`) (#10126) |
| haskell | own | 147 | 281 | own juxtaposition rule (#6454: `f x`, `f (g x)`, `Just x`, signatures masked, `return`/`try`/`catch`/`finally` are calls); `f $ x` / `f $! x` / `withObject "k" $ ...` heads are calls and a definition's left side (`f (Foo a) = ...`, `let g x = ...`) is masked; a column-0 `#ifdef` / `#else` / `#endif` line no longer ends a function body (#6454); a prime ending an identifier (`t'`) is never a char-literal quote, so two on one line no longer blank the code between them (#6454); a module-qualified head (`BL.writeFile p x`, `Map.fromList (..)`, `Q.Con x`, up to 4 qualifier segments) is a call named by its last segment (#6454); a backtick operator (``a `go` b``, not one the definition takes as an argument or defines), an operand of `&`, and a `do` statement or `<-` right side that is one name are calls (#10714); still attributes where-bound bodies to the parent -- R (ledgered #3264) |
| hlasm | own | 1 | 0 | agrees (`=V()` only; system macros a ledgered recall gap) |
| hlo | own | 0 | 0 | agrees (`calls=`/`to_apply=`); no functions sliced |
| html | blind | -- | -- | agrees (C7: declared blind) |
| java | C-style | 318 | 879 | A: `@Annotation(` (23); K: `this(` constructor chaining |
| javascript | C-style | 827 | 3,598 | D (nested `function f(`, 49); B (`console.log` -> `log`) |
| jcl | own | 376 | 373 | agrees (EXEC PGM=/PROC, positional, #3292) |
| json | blind | -- | -- | agrees (C7: declared blind) |
| kotlin | C-style | 28 | 35 | A: `@Throws(`, `@JvmName(` |
| livecode | command position | 1,063 | 2,527 | K: `private` 250, `public` 99, `command` 95, `variable`, `case`, `break`, `module`, `handler`, `default`, `constant` (~800 of 2,527) |
| lua | C-style | 1,370 | 3,301 | K: `not (`/`or (`/`and (`; D (`local function f`, 55). A call after `..` or `not` is captured (pinned per shape, #5640). `f"s"`, `f{...}`, `f[[s]]` are captured (#10126); not an argument starting on the next line. A top-level `name = function` has no named unit, so its calls are not stored (C8, #5685); the #5630 oracle blames them on the previous unit |
| m4 | C-style | 39 | 142 | agrees (macro invocations are calls) |
| makefile | own | 1 | 0 | agrees (`$(call f)`) |
| markdown | blind | -- | -- | agrees (C7: declared blind) |
| matlab | C-style | 138 | 812 | I: indexing `x(1)` is spelled like a call (`EEG`, `data`, `g`) -- inherent |
| mlir | own | 0 | 0 | agrees (`call @f`); no functions sliced |
| nix | blind | -- | -- | agrees (C7: declared blind) |
| objective-c | own | 156 | 269 | own rule: unary selectors are a ledgered recall gap; agrees otherwise |
| pbtxt | blind | -- | -- | agrees (C7: declared blind) |
| perl | C-style | 886 | 2,580 | K: `qw(` 30, `and`/`or`/`do`/`until`; `die` is a call (#6433), `or`/`and` are anchors, not callees; `open FH,`/`open my $fh,` and `rand`/`int rand` are calls, filetest operators (`-e`) are not (#6433) |
| php | C-style | 1,703 | 7,104 | K: `foreach` 237, `isset` 209, `empty` 152, `elseif` 114, `array` 111, `unset` 78, `use` 44, `fn` 44, `match`, `die` |
| plaintext | blind | -- | -- | agrees (C7: declared blind) |
| pli | CALL verb | 7 | 6 | agrees (CALL) |
| powershell | command position | 474 | 1,417 | K: `break`/`exit`/`continue`/`default`/`Function`/`Return`/`Throw` in command position |
| proto | blind | -- | -- | agrees (C7: declared blind) |
| python | C-style | 3,750 | 9,820 | D (nested def, 380); K: `in (`, `not (`, `and (`, `or (`, `elif(`; B (`print`, `len`, `map`, `getattr`, ...) |
| rexx | CALL verb | 115 | 90 | agrees (CALL) |
| ruby | C-style | 132 | 111 | agrees; B (`super`). Since #3377 its own family: paren-less calls took Level-1 recall 34.4% -> 92.9% |
| rust | C-style | 2,113 | 7,898 | K: `pub(crate)` 81, `let (a, b)` 68, `fn(` pointer types; D (nested `fn`, 78); variants `Some(`/`Ok(` are constructors (C3) |
| scala | C-style | 541 | 3,434 | K: `case (` 55, `val (` 27; D (nested def, 72); A (`@deprecated(`) |
| scheme | lisp | 83 | 3,480 | K: special forms `let*`/`let-values`/`case-lambda`/`syntax-case`/`define-record-type` and binding lists `((x 1))` (the first name of a `let`/`let*`/`letrec` list is skipped, #5640; a named let and later bindings still leak) |
| shell | own | -- | -- | command words are calls since #5640 (a language-local rule, no longer blind), one-line `name() { cmd; }` units, and `time`/`exec`/`nohup`/`nice`/`sudo` prefixes name the command after them; the resolver keeps the ones naming a script's functions. Not audited on the crucible |
| solidity | C-style | 105 | 321 | K: `returns (` 74, `assembly`, `override(` |
| sqlite | blind | -- | -- | agrees (C7: declared blind) |
| swift | C-style | 133 | 319 | A: `@available(`, `@escaping`, `@Sendable` (25) |
| tcl | command position | 394 | 1,110 | S: SQL keywords inside brace-quoted strings in command position (`SELECT`, `WHERE`). A command after `}` in `foreach`/`namespace eval` bodies is captured (pinned, #5640); a one-line `switch` arm body (`x { doX }`) is not (the label reads as the command). Top-level script after the last `proc` (`startClient`, `start` in odamex `tests/bugs/*.tcl`) has no named unit, so its calls are not stored; the #5630 oracle blames them on `main` (pinned, #5640) |
| td | blind | -- | -- | agrees (C7: declared blind) |
| typescript | C-style | 5,770 | 13,765 | K: `async (` 34; D (nested `function`, 172); B |
| xml | blind | -- | -- | agrees (C7: declared blind) |
| yacc | C-style | 27 | 89 | agrees (C actions) |
| yaml | blind | -- | -- | agrees (C7: declared blind) |
| zig | C-style | 3,525 | 19,370 | D (nested `fn`, 296); K: `and (`/`or (`, `union(enum)`; `@builtin(` are calls (C2); a `\\` multiline-string line is shielded whole (#6435) |

Summary: 37 of 65 languages agree outside the global **B**. The rest are **K** (19), **A** (6),
**D** (8), **S** (1: tcl), **G** (1: cobol), **I** (1: matlab) and **R** (1: haskell). Every
disagreement is precision (a non-call emitted), except **B**, which is recall.

## #3359 resolution (classes K, A, S)

Fixed by #3359, re-censused on the same crucible plus keyword-rosetta: 4,300+ non-call names
left `calls_out_to` across 25 languages, and every one was checked to be a keyword, special
form, annotation or string word (no real callee dropped).

- **K:** keyword entries added to each language's `_calls_out_ignore` (built-ins and
  `_CALLS_OUT_GLOBAL_IGNORE` untouched; #3361 owns those). The per-language set is now compared
  **exactly** in a case-sensitive language and casefolded only for `identifier_case:
  insensitive`, so a keyword never swallows a capitalised callee (go `v.Type()`, C#
  `factory.This()`, perl `$self->Warn(`).
- **A:** `CALLS_OUT_C_STYLE_NO_ANNOTATION` (`(?<!@)`) for java, kotlin, swift, dart, groovy and
  scala. Python/TypeScript/JavaScript keep the plain pattern: `@retry(3)` is a call.
- **S:** tcl's command-position rule skips upper-case SQL keywords that start the lines of a
  brace-quoted query (upper-case only: `set`/`update` are real Tcl commands).
- **cobol:** `END-PERFORM`/`END-CALL` no longer hand the next statement's first word to the
  verb (`(?<![\w-])`), which also recovered a real `PERFORM` target; inline
  `PERFORM VARYING/UNTIL/WITH TEST` names no paragraph. **agc:** `TC Q` (the return) is ignored.

Left open (a regex change too invasive for a keyword list, or not a keyword after all):
scheme `let` binding lists `((x 1))` (the same `((` shape is a `cond` clause or a curried call);
dotted and use-site annotations (`@a.b.C(`, `@file:JvmName(`); rust `Fn(` trait sugar and
`#[cfg(not(...))]` predicates; tcl brace-quoted *prose* (lower-case words at line start);
powershell hashtable-key and enum-member lines in command position; cobol
`PERFORM <data-name> TIMES`. Not keywords on inspection, so kept as calls: perl `do`/`then`
(every crucible hit is `$dbh->do(` / `->then(`), php `match` (`$this->match(`), tcl `default`
(a macports command), perl `qx(` (runs a shell command).

## How the census was taken

A scratch probe (not committed; same shape as `tests/tools/wrapper_probe.py`) ran the
detector's `splice()` over every crucible file of each language. It tallied `calls_out_to` and,
for each raw capture, the word before it. That preceding-word table is what separates `def:`,
`function:`, `@` and `->`/`.` contexts. Keyword candidates were checked against a reserved-word
list and read by hand, because most list hits (`get`, `open`, `next`) are ordinary method names.

A Ruby/Crystal `Const.new` (also `::Const.new`, `Const::new`) where no repository class or module carries the leaf constant (`Hash`, `Set`, `Struct`, `Net::HTTP`, an undefined name), or a local bound by it, is a library constructor and draws no edge, even when the repository defines some `new` method (#10123, CALL-RB-164, 165). A reopened or nested repository class of that name keeps its resolution (CALL-RB-159); a receiver that is not a constant (`x.new`) is unchanged.

A Crystal generic receiver (`Box(Int32).new`, `::Box(T)::new`, `Hash(String, Array(Int32)).new`) is a type: its argument list is blanked before the scan (the language's `_calls_out_rewrite`), so the receiver reads as the constant `Box` and there is no call to `Box(`. `Box(Int32).new` constructs a repository `Box` like `Box.new`; `Hash(K, V).new` is a library constructor and draws no edge (#10123). Ruby is unchanged (`Foo(1).new` there is a method result).
