# Call-kind spec: callee name and binding kind per call site (#11136)

The contract for `tests/tools/call_kind.py`, written down so a reader (and the hand-labelled accuracy audit) can
judge a classification against a rule, not against the code. Behaviour quoted below was observed on the classifier at
the commit that added this page; the fixtures that pin it are `tests/tools/test_call_kind.py` (one whole-file fixture per language) and
`tests/tools/test_call_kind_spec_rows.py` (one test per cell of the overlapping-case table below). Where the spec and the
classifier disagree, the row is marked **gap** and the classifier is what ships until a fix lands.

Out of scope: resolving the target (the engine's resolver does that) and any study outcome. This page says how a call
is *written*, never which function it reaches.

## 1. Output

One site per call node: `(callee, kind, reason, line, span)`. `span` is the byte span of the call node, the span
`Shape.span` carries, so `graph_shape_miner.with_call_kinds` joins on it. Shape keys, families and
`docs/graph_shapes/pool_counts.json` are untouched.

| kind | meaning |
|---|---|
| `static` | bare name, or a qualifier that is an import, alias, package, namespace, module or same-file type |
| `object` | the receiver is a variable, field, parameter, subscript or literal |
| `chained` | the receiver is itself a call result, in any line layout, through parentheses / `await` / `!` |
| `inherited` | `self` / `cls` / `this` / `base` / `super` / `parent`, or a bare call to a method of an ancestor class not defined in this file |
| `constructor` | an object is created |
| `other` | anything the per-file symbol table cannot decide. `reason` is always set; this is the "unknown" share |

Nothing is guessed to shrink `other`. A wrong confident kind costs more than an honest `other`.

## 2. Callee name

The callee is the text of the call node's **function child**, last segment only: `a.b.f(x)` is `f`, `pkg.F()` is
`F`, `new X()` is `X`, Objective-C `[o go:1 with:2]` is the whole selector `go:with:`. It is read from the AST field
(`function`, `callee`, `name`, ...), never by searching the span's text, so a name inside an argument or a string
cannot be picked up. A call whose function child is not a name (PHP `$f()`) has an empty callee and is `other` with a reason
(`callee-variable_name`).

## 3. Precedence

The first row that matches wins. Rows 1-3 depend on the call node alone; rows 4-7 use the per-file symbol table.

| # | test | kind |
|---|---|---|
| 1 | `new X(..)`, a call to a same-file class, Go `NewT(..)`, Rust `T::new(..)` / capitalised bare name (by convention) | `constructor` |
| 2 | receiver is `self` / `cls` / `this` / `base` / `super` / `parent` / `static::` / `self::`, or the call is `super(..)` | `inherited` |
| 3 | receiver is itself a call (through parentheses, `await`, `!`) | `chained` |
| 4 | receiver root is an import, alias, same-file type, package or namespace | `static` |
| 5 | receiver is any other name, field path, subscript or literal | `object` |
| 6 | bare name declared in this file, or in a file whose classes have no ancestor | `static` |
| 6b | bare name not declared here, in a file with a class that has an ancestor | `inherited`, reason `ancestor-method` |
| 7 | anything the table cannot decide | `other`, with reason |

Row 6b is the only signal for an ancestor in another file: it is a heuristic (the name may be a global or a
star-import), so it is reported with its reason and the audit measures it separately.

### Overlapping cases (the issue's list), per language

Observed answers; `f` is the call being classified.

| case | rule | Python | Java | C# | PHP | TS | Kotlin | Rust | Go | C++ |
|---|---|---|---|---|---|---|---|---|---|---|
| `this.a().b()` | outer is `chained` (row 3); inner `a` is `inherited` (row 2) | n/a | `a` inh, `b` chained | `a` inh, `b` chained | `a` inh, `b` chained | `b` chained | n/a | n/a | n/a | `a` inh, `b` chained |
| `this.field.m()` | field of `this` is a variable: `object`, not `inherited` | `self.x.f()` object | object | object | object | object (`field-path`) | n/a | n/a | n/a | n/a |
| `Base.m(self)` | qualifier is a same-file type: `static`; the `self` argument is ignored | static | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| `super().m()` | the `super()` call is its own site (`other`, `super-lookup`); `m` is `inherited` | inh | `super.m()` inh | `base.M()` inh | `parent::m()` inh | `super.m()` inh | `super.m()` inh | n/a | n/a | n/a |
| `self::` / `static::` | inherited (row 2) | n/a | n/a | n/a | inh | n/a | n/a | n/a | n/a | n/a |
| `Enum.CONST.m()` | root `Enum` is a type but the receiver is a member read: `static` when `Enum` is declared or imported (qualified-type), else `object` | `Color.RED.m()` object (`Color` unbound) | static (`qualified-type`) | static | n/a | object (unbound) | static (`qualified-type`); object when unbound | n/a | n/a | written `Color::RED.m()`: see the next row |
| C++ `Enum::CONST.m()` (also `->`) | the scope nearest the member is a same-file class, struct, enum, alias or `using ns::Name`: `static` (`qualified-type`); else `object` (`scoped-value`, e.g. `std::cout.flush()`) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | static / object |
| Kotlin `x!!.m()` | `!!` is transparent on a receiver, like parentheses: `Color.RED!!.m()` is `static`, `a!!.m()` `object`, `f()!!.m()` `chained` | n/a | n/a | n/a | n/a | n/a | as the rule | n/a | n/a | n/a |
| module singleton `mod.inst.f()` | `object`: the receiver is a field path off a module | object | object | object | object | object / `other` if `mod` is imported | object | n/a | n/a | n/a |
| Kotlin trailing lambda `xs.map { }.filter { }` | the lambda is the call's argument; `filter` is `chained` | n/a | n/a | n/a | n/a | n/a | `map` object, `filter` chained | n/a | n/a | n/a |
| Rust `Type::m(x)` vs `x.m()` | path form is `static`; method form is `object` | n/a | n/a | n/a | n/a | n/a | n/a | static (`path`) vs object | n/a | n/a |
| Go `pkg.F()` vs `v.M()` | `pkg` an import: `static`; `v` anything else: `object` | n/a | n/a | n/a | n/a | n/a | n/a | n/a | static (`package`) vs object | n/a |
| Go `a[i].M()` | an index is not a call: `object` (the shape key calls it chained; the kind does not) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | object | n/a |
| C++ `a.b().f()` | chained (the shape key reads `selector`) | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | chained |

Rule behind the table: **`inherited` is decided by the receiver token, never by the member path**: `this.x.f()` is
`object`, `this.a().b()` is `chained` with an `inherited` first link. The audit sheet labels both links of a chain.

**gap** rows:
- PHP `$this->x->f()` is `object` with reason `receiver-member_access_expression` (the right kind, a noisy reason).
- PHP `Cls::$inst->f()` (a static property as receiver) is `other` / `receiver-scoped_property_access_expression`; the
  table's rule says `object`.
- Java and C# call an **unbound** `Color.RED.m()` / `Color.Red.M()` `static` (`qualified-type`): a capitalised segment is
  taken for a type. The `Enum.CONST.m()` row says `object`; a wildcard import or same-package type makes `static` often right.
- TypeScript `x.f()` on an imported name is `other` / `imported-binding-kind-unknown` (section 4); not a defect.

## 4. Decidability without type inference

| language | decided from the file alone | `other` / unknown |
|---|---|---|
| Python | imports and aliases, same-file classes (static / constructor), `self` / `cls`, `super()`, bare same-file defs | an imported name called as `x.f()` is `static` (a module is assumed; an imported *instance* is a known false `static`); a call to a class imported from another file is `static`, not `constructor` |
| Java | `new`, `this` / `super`, imports, capitalised unbound receiver = type (`type-or-capitalised`) | a capitalised *variable* or a static-imported lowercase method; an inherited method called bare (heuristic 6b) |
| C# | `new`, `this` / `base`, `using` namespaces, capitalised receiver = type | a property named like a type (`Prop.M()`): `object` only when the file declares `Prop`, else `static`; target-typed `new()` (no site is emitted) |
| PHP | `new`, `$this` / `parent` / `self` / `static`, `Type::m()` = `static`, `$x->m()` = `object` | `$f()` (`other`, empty callee) and `[$o, 'm']()` dynamic calls; bare name in a namespace with `use function` |
| TypeScript / JavaScript | `new`, `this` / `super`, `import * as ns` (`static`), `import {x}` called bare | `x.f()` where `x` is imported by name: module or instance, undecidable (`other`); unbound global (`unbound-or-global`, `object`) |
| Kotlin | `super` / `this`, `Foo(..)` | a call to a capitalised name is a constructor *by convention* (could be a factory function: reason `capitalised-convention`); a trailing-lambda call is read as an ordinary call |
| Go | `pkg.F` (import), `v.M`, bare same-file func, `NewT(..)` | `NewT` is a constructor by convention only (reason `go-New-convention`); `v.M()` cannot tell a struct field func from a method |
| Rust | `Type::f` path = `static`, `x.m()` = `object`, same-file `struct` | `T::new` and a capitalised tuple-struct call are constructors by convention only (`rust-new-convention`, `capitalised-convention`); struct literals `S { .. }` are not call nodes and are not classified |
| C++ | `.` / `->` receiver is `object` unless it is a `::` path through a known type, `::` is `static`, `new T`, `this->` | a declaration `Bar b(1)` is not a call node (not classified); overloaded `operator()` and ADL are invisible |

Beyond the nine seeded: Swift, Scala, Dart, C, Objective-C, Ruby, Lua, Solidity and PowerShell are covered with the
same rules (see the `call_kind.py` docstring for their grammar quirks: Swift/Scala `a(0)` indexing reads as a call, Dart
flat selector chains, Objective-C selectors). Languages outside `call_kind.LANGUAGES` keep `kind == ""`.

## 5. Constructor, per language

| language | constructor means | status |
|---|---|---|
| Java, C#, PHP, TypeScript / JavaScript | `new X(..)` | structural: always decided |
| C++ | `new X(..)` only; `X(..)` value construction and `Bar b(1)` are not classified | structural for `new`; value forms: not decided |
| Kotlin | a call whose callee is a same-file class (`same-file-class`), or capitalised (convention) | same-file class: structural; capitalised: **convention** |
| Python | a call to a name that resolves to a same-file class | structural for same-file only; an imported class is `static` (cannot be told from a function) |
| Swift | a call to a name that resolves to a class or struct | as Python |
| Rust | `T::new(..)` and capitalised bare call | **convention only**; struct literals are not call nodes |
| Go | `NewT(..)` | **convention only** |
| Objective-C | `[Cls alloc]` / `[Cls new]` | **convention** |

A convention constructor always carries its convention in `reason` so the audit can score it apart from the
structural ones.

## 6. Accuracy audit (still open, needs an owner)

Per language, about 200 call sites drawn at random from pool repositories, hand-labelled by a reader who has not seen
the classifier's answer; report per-kind precision and recall and the `other` share per language, and commit the sheet.
The draw, the blind labelling and the sheet are not done; this spec is what the reader labels against. The grammar pack
version is pinned in `call_kind.GRAMMAR_PACK` (1.29.0) and checked by a test, so the audit sheet is read against the same
grammar the classifier ran on.
