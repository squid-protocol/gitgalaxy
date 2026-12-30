---
description: "What makes a function count as dead code, and what reaches one without a call"
---
# Unreferenced functions

`function_data.is_unreferenced` is 1 for a function nothing in the scanned code reaches. `risk_dead_code` is scored from
it. The pass is `gitgalaxy/core/dead_code.py` (#3266) and runs over the whole repository, after the call graph is built.

It is a different reading from the [`unreferenced_by_name` census](unreferenced_by_name_contract.md), which looks at one
file, and from the [`dead_code` rule](dead_code_rule_contract.md), which counts commented-out statements.

## What keeps a function off the list

1. A call, transfer, decorator or reference to it, resolved or not. A name another function of the same language group
   uses is enough, so an ambiguous call hides a dead function rather than flagging a live one.
2. `is_public`: the language's `api` rule or export list publishes it.
3. A runtime or test entry point (`main`, a constructor, `test_*`).
4. `reached_by` (#12569): the file's text shows another way in.

| `reached_by` | meaning | languages |
|---|---|---|
| `default_public` | the declaration carries no modifier and the language makes it public | C++, Crystal, Dart, Elixir, F#, Groovy, Haskell (a module with no export list), Java (interface `default` methods), JavaScript and TypeScript (methods of an exported class), Kotlin, OCaml, PHP, Ruby (methods of a class), Solidity |
| `entry_unit` | execution starts here | COBOL's first paragraph and `USE` sections, the first label of a REXX exec or CLIST, a yacc start symbol |
| `fall_through`, `section_fall_through` | control runs in from the unit above | COBOL, REXX, CLIST |
| `section_header` | a COBOL section control does not fall into; performing it runs its paragraphs | COBOL |
| `not_callable` | the unit is no function | CSS `@media`, `@supports`, `@container`, `@layer` |

The fall-through values are candidates: they count only when control entered the unit above. A COBOL paragraph that is only
performed returns to its `PERFORM`, so the paragraph after it stays flagged.

`default_public` is not `is_public`. The `api` rule feeds scored documentation and API exposure, and its counts are
unchanged.

## Known limits

- **A call the engine does not extract flags a live function.** On nine whole repositories (2026-12-30, 18,760 functions)
  314 were flagged, and 237 of those were named somewhere else in their own file: Crystal and Groovy calls without
  parentheses, functions passed as values (`this::f`, `.filter(f)`), a CICS `HANDLE AID CLEAR(PARA)`.
- **A partial checkout flags what the missing files call.** A sample of files, such as language-crucible, says nothing
  about how often the flag is wrong.
- An unused public function is never flagged: its caller may be outside the scan.
- Julia, R, PowerShell, Scheme, Swift, Tcl and shell functions stay flagged when nothing calls them. Each has its own way
  to export a name, or is private to the module by default.
- An OCaml `.mli` or F# `.fsi` interface file that hides a name is not read.
