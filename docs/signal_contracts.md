# Signal contracts

> Rendered from `gitgalaxy/standards/signal_contracts.py` by `tests/signal_contract_audit.py --render`.
> Do not edit by hand -- edit the module and re-render. Roadmap and rationale:
> `docs/contract_roadmap.md`; the method for taking a row from *draft* to *stated*:
> `.claude/skills/rule-contract-audit/SKILL.md`.

## The stream contract

**A rule runs over the file's code stream: the text left after `prism.py` removes the
comment surface for the language's `lexical_family`. A string literal is masked for every
code-stream rule** (owner decision 2026-11-29, reversing gitgalaxy#2535's "never masked"): the
registry-declared `outside_literals` scope filter (gitgalaxy#4136) is the default for every
code-stream family rule in the languages whose literal shield is verified (the brace-sliced
languages, python and the 38 with their own shield in `gitgalaxy/core/literal_shields.py`; `gitgalaxy/standards/string_evidence.py`). Corollaries:

1. A keyword inside a string literal is not a hit. The filter drops a match whose first
   non-blank character is inside a string, char, template or regex literal (or a comment), in
   the shielded copy of the file the engine builds once per file and shares across the rules
   (the brace slicer's literal syntax -- raw, wide and text-block strings, escapes, line
   continuations, `${...}` and f-string holes kept as code -- docs/branch_rule_contract.md).
   A match that merely STARTS in code and runs on into a string (`open("f")`, `d["k"] = v`,
   `@Deprecated("x")`, `#include "x.h"`, `from 'openai'`) is a code construct and counts. A
   rule whose evidence is the literal itself (a rule arm that begins at a string, char or regex
   literal) is on the `READS_STRINGS_*` allowlist in `string_evidence.py`, one reason per entry.
   A language whose rules already declare their own `_scope_filters` entry keeps it. A corpus that
   plants a decoy inside a string now tests the filter, not the stream (keyword-rosetta #17, #71, #73).
2. Comment-stream rules (`dead_code`, `doc`, `ownership`, `planned_debt`, `fragile_debt`,
   `spec_exposure`) read the comment surface instead; a language whose comment syntax
   `prism.py` does not know sends its comments into the code stream (gitgalaxy#2610, jcl).
   The literate pack (`lit_code_blocks`, `lit_diagrams`, `lit_headers`, `lit_links`) is the
   same shape for markdown: `prism.py`'s Prose Bypass routes the whole file into the comment
   stream and `detector.comment_analysis` runs the four rules there (#691) -- probed on the
   code stream they read 0 on every file.
   A comment-stream rule's pattern also runs on the code stream, so a rule may own a code shape
   that no comment can hold: java's `planned_debt` counts a det port's untranslated statement,
   `if (true) throw new Hole("...")`, as the open work a TODO would otherwise name.
3. The recorded count is the raw hit count, for every signal (gitgalaxy#2813). The
   proximity pairs in `core/spatial_correlation.py` (the x3 cascading flux on
   `state_mutation`, the silencer dampener on `high_risk_execution`, the race and
   exfiltration amplifiers; see `core/README.md`'s proximity table) tally into the per-file
   `mitigation_telemetry` and are applied only in the score layer's weighted view
   (`weighted_count()`); a corpus, recorder or manifest never sees them in a count.
   The wrapper-aware count beside a literal rule (`wrapped_<rule>`, gitgalaxy#3313, the
   calls that reach the behaviour through a project wrapper) is a separate derived column
   with its own contract (`docs/wrapper_aware_count_contract.md`), never added into it.
4. For the C family (`c`, `cpp`, `objective-c`, `cs`, `swift`), a statically-dead
   preprocessor branch is NOT in the code stream a rule counts (gitgalaxy#2814):
   `detector._blank_dead_preproc_branches` blanks the body of `#if 0` and the dead side of
   `#if 1` before the rule loop, mirroring the `#1720` macro shield that already prunes those
   branches for function-boundary detection. An unknown condition (`#if FOO`, `#ifdef X`,
   `#if defined(X)`) keeps BOTH branches -- their hits are counted as live, since the engine
   cannot decide the condition without a macro table. The branch's own
   `#if/#elif/#else/#endif` markers and every live directive stay in the stream, so rules
   that match directives (cpp `import` on `#include`, csharp `safety_bypasses` on
   `#pragma warning disable`, objective-c `import` on `#import`) are unaffected.

## The count contract (what every row below promises)

**One hit is one instance of the construct the signal's sentence names, in this file, as
written.** Corollaries every audited contract has needed so far:

1. **A reference is not a declaration.** A call site, an import, a type annotation naming
   the construct, a `switch` case on the keyword -- these consume a name; they do not
   declare, annotate or mutate anything (api corollary 1; haskell `IORef` in a type
   signature, gitgalaxy#2765).
2. **A modifier counts where it modifies, not wherever it appears.** `\bpublic\b` or
   `\bstatic\b` against the code stream counts the word. The rule must anchor the
   modifier to the declaration it applies to (api corollary 2).
3. **Where the language makes the property the default, say which side counts.** Either
   the declaration itself is the marker (api corollary 3: public-by-default languages count
   `def`), or the language records a contract-level absence (`None` rule + a ledgered
   `intended-morphology` entry) rather than a manufactured construct. The two answers cannot
   coexist inside one signal (gitgalaxy#2772: swift `let` is an annotation chosen against
   `var`; rust `let` is not an annotation at all).
4. **A token already owned by another rule for the same construct is not a second signal**
   (dockerfile `ENV` is `globals`, not also `state_mutation`; keyword-rosetta's
   `keyword-overlap` disposition records the exceptions that are deliberate).
5. **The count's unit is fixed by its kind** (table below) and a formula may only add,
   subtract or compare counts of the same unit. That is the check Phase 4 automates.

## Kinds and units

| kind | one hit is | unit |
|---|---|---|
| `declaration` | a thing declared: a function, class, parameter list, global, import, macro | `declarations` |
| `site` | a code site where the construct is used or invoked: a decision, a write, a call, an allocation | `sites` |
| `annotation` | a marker attached to a declaration, statement or comment: a modifier, a tag, a doc block | `annotations` |
| `tally` | a vocabulary token with no structural referent; a length-like quantity, never a denominator | `tokens` |

## Signals

16 stated, 56 declared, 0 draft. A **draft** row is the schema comment transcribed as-is; a **declared** row has a fixed language-independent sentence, kind and unit, measured incidence and its disagreeing rules filed but not edited (#2897, `docs/domain_sensor_contracts.md`); a **stated** row has been audited across the corpus languages, its rules edited to agree, and has a contract doc. `planted` = the keyword-rosetta corpus plants a known count of it (so the cross-language gate can hold it equal); unplanted signals that feed a risk formula are the ones the roadmap's Phase 3 must plant or declare absent.

| signal | phase | kind | status | planted | contract | doc |
|---|---|---|---|---|---|---|
| `args` | structure | `declaration` | stated | yes | The parameters a callable declares | [args_rule_contract.md](../docs/args_rule_contract.md) #2773 |
| `branch` | structure | `site` | stated | yes | A keyword or operator that opens a runtime choice between control-flow paths: the choosing construct or one of its alternative arms | [branch_rule_contract.md](../docs/branch_rule_contract.md) #2822 |
| `calls_out` | structure | `site` | declared |  | One entry is one distinct callable unit, by name, that the function's own body invokes -- a call, a constructor or conversion, a macro, or a verb-form invocation (CALL, PERFORM, EXEC PGM=, a command word) -- other than the function itself | [calls_out_rule_contract.md](../docs/calls_out_rule_contract.md) #3327 |
| `class_start` | structure | `declaration` | stated | yes | The declaration of a named type -- a class, struct, record, interface, enum or object -- or the file's compilation-unit container where that container is the language's only named-entity declaration | [class_start_rule_contract.md](../docs/class_start_rule_contract.md) #2856 |
| `func_start` | structure | `declaration` | stated | yes | The syntax that opens an executable block of logic under its own name: a function, method, procedure or subroutine declaration, or the instruction that begins an executable step in a language with no named-callable form | [func_start_rule_contract.md](../docs/func_start_rule_contract.md) #2856 |
| `short_circuit` | structure | `site` | declared |  | A boolean operator whose right operand is evaluated only when the left does not already decide the result: `&&`/`||`, `and`/`or`, `and then`/`or else`, and the shell's `&&`/`||` chaining | [short_circuit_rule_contract.md](../docs/short_circuit_rule_contract.md) #8862 |
| `structural_boundaries` | structure | `tally` | declared |  | A vocabulary token of straight-line execution or structural delimiting -- a return, a declaration or import keyword, a type keyword, an instruction mnemonic in a language with no other structure -- counted as a length-like tally with no structural referent | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `api` | safety | `declaration` | stated |  | A declaration that makes a named function or type visible outside this file | [api_rule_contract.md](../docs/api_rule_contract.md) #2730 |
| `dead_code` | safety | `annotation` | declared |  | A comment that holds code the program no longer runs -- a keyword-led line or a statement in the language's own syntax inside a comment, as opposed to prose or documentation -- read from the comment surface | [unplanted_family_contracts.md](../docs/unplanted_family_contracts.md) #8862 |
| `doc` | safety | `annotation` | declared | yes | A comment block in the language's structured documentation form -- the form a documentation tool or IDE parses, such as a doc comment, a docstring or a tagged block -- read from the comment surface | [planted_family_contracts.md](../docs/planted_family_contracts.md) #8862 |
| `high_risk_execution` | safety | `site` | stated | yes | A SITE THAT HANDS CONTROL OUT OF THE PROGRAM'S OWN SEMANTICS -- it ends or halts the process, runs text or another program as code, loads or rewrites executable code at run time, destroys a whole store the program does not own, or steps outside the runtime's protections -- in the primitive's own invocation or statement form. | [high_risk_execution_rule_contract.md](../docs/high_risk_execution_rule_contract.md) #2878 |
| `io` | safety | `site` | stated | yes | An operation that moves data between the program and a system outside its own runtime | [io_rule_contract.md](../docs/io_rule_contract.md) #2841 |
| `safety` | safety | `site` | stated | yes | A site that handles or forestalls a runtime failure at the value level -- a guarded region's opener or its typed handler, a runtime assertion or validation call, a fallback or handled-absence form, an installed failure handler or watchdog, or a hardening instruction -- in a form an ordinary identifier, type annotation or constructor cannot match | [safety_rule_contract.md](../docs/safety_rule_contract.md) #2869 |
| `safety_bypasses` | safety | `site` | declared | yes | A site that opts out of a safety check the language or its tooling would otherwise enforce -- a forced unwrap or unchecked cast, an escape-hatch type, a raw-memory reinterpretation, a swallowed error, or a lint or type-checker suppression -- in the construct's own syntax | [planted_family_contracts.md](../docs/planted_family_contracts.md) #8862 |
| `state_mutation` | safety | `site` | stated | yes | A statement that writes a new value into state that already exists | [state_mutation_rule_contract.md](../docs/state_mutation_rule_contract.md) #2765 |
| `test` | safety | `site` | stated | yes | A site that engages a testing framework: a test-case or fixture declaration, a framework assertion or expectation, or the framework named as such | [test_rule_contract.md](../docs/test_rule_contract.md) #2852 |
| `closures` | architecture | `declaration` | declared |  | The syntax that opens an anonymous callable -- a lambda, arrow function, block literal or inline callback -- at the point it is defined | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `comprehensions` | architecture | `site` | declared |  | A collection-transform expression -- a comprehension, a map/filter/fold/for-each call, or an inline iteration form -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `concurrency` | architecture | `site` | declared |  | A site that starts, schedules, awaits or hands off work to run concurrently with its caller -- an async or await keyword, a task, thread, goroutine or promise constructor, an executor or timer submission -- in its own keyword or call form | [resource_family_contracts.md](../docs/resource_family_contracts.md) #8862 |
| `decorators` | architecture | `annotation` | declared |  | A metadata attribute attached to the declaration it precedes -- an annotation, attribute, pragma or directive line -- in the language's attribute syntax | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `generics` | architecture | `annotation` | declared |  | A type-parameter list on a declaration or an instantiation -- the bracketed parameters that make a type or callable generic -- in the language's parameterisation syntax | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `globals` | architecture | `declaration` | stated | yes | A declaration of a binding with program lifetime -- file, module, class-static or process scope -- or a read or write of the process's ambient environment through its named handle | [globals_rule_contract.md](../docs/globals_rule_contract.md) #2858 |
| `import` | architecture | `declaration` | stated | yes | A statement or directive that binds an external unit -- a module, package, header, library, file, stage or base image -- into the current unit, in the language's own dependency form | [import_rule_contract.md](../docs/import_rule_contract.md) #2875 |
| `ownership` | architecture | `annotation` | stated | yes | A tag naming who is responsible for the unit -- an author, creator, maintainer, owner, developer or contact -- with its value, in the form the language's tooling or header convention reads as metadata | [ownership_rule_contract.md](../docs/ownership_rule_contract.md) #2882 |
| `reflection_metaprogramming` | architecture | `site` | declared |  | A site that inspects or alters a program's own structure at run time -- a reflection or introspection call, a dynamic attribute or member lookup or assignment, or a macro, quote or code-generation form -- in its own call or keyword form | [unplanted_family_contracts.md](../docs/unplanted_family_contracts.md) #8862 |
| `scientific` | architecture | `site` | declared |  | A call into, or an import of, a numeric, scientific or rendering library facility -- a math function, a linear-algebra or matrix type, an array, plotting or GPU library -- in its qualified, typed or call form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `ui_framework` | architecture | `site` | declared |  | A call, declaration or markup construct that builds or mutates a user-interface surface through a UI framework or the document tree -- a component or widget definition, a hook or lifecycle call, a DOM query or mutation, a layout or rendering directive -- in the framework's own invocation or property form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `dependency_injection` | subsystems | `annotation` | declared |  | An inversion-of-control marker -- an injection annotation, a provider or module registration, a container or factory declaration -- attached to the declaration it wires | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `events` | subsystems | `site` | declared |  | A site that publishes into or wires up an event or message channel -- an emit or dispatch call, a broker or bus client construction -- in call form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `fragile_debt` | subsystems | `annotation` | declared | yes | A comment marker in which the author admits the code beneath it is fragile, dangerous or a shortcut -- HACK, FIXME, XXX or the language's equivalent -- read from the comment surface | [planted_family_contracts.md](../docs/planted_family_contracts.md) #8862 |
| `hardcoded_secrets` | subsystems | `site` | declared |  | A literal credential written into the file -- a password, token, key or secret assigned or configured as a string literal of credential length -- at the assignment | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `inline_asm` | subsystems | `site` | declared |  | The opener of an embedded machine-code region -- an inline-assembly statement, block or intrinsic -- in the language's embedding syntax | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `macros` | subsystems | `declaration` | declared |  | A compile-time code-generation directive -- a macro definition, a conditional-compilation or include directive, a compiler pragma -- in directive form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `memory_alloc` | subsystems | `site` | declared |  | A call that requests memory from the runtime or the heap explicitly -- an allocator call, an explicit object or buffer construction, a manual resize -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `planned_debt` | subsystems | `annotation` | declared | yes | A comment marker that records work the author intends to do later -- TODO, WIP, STUB or the language's equivalent -- read from the comment surface | [planted_family_contracts.md](../docs/planted_family_contracts.md) #8862 |
| `pointers` | subsystems | `site` | declared |  | A site that takes, holds or dereferences a raw memory address -- an address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `spec_exposure` | subsystems | `annotation` | declared |  | A comment tag that ties code to a requirement, specification or audit item -- a bracketed identifier such as [SPEC-123] or an audit marker -- read from the comment surface | [unplanted_family_contracts.md](../docs/unplanted_family_contracts.md) #8862 |
| `ssr_boundaries` | subsystems | `site` | declared |  | A server-side rendering boundary -- a framework's data-loading or render-mode hook, a server/client directive, or a template-render call -- in the framework's own form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `bitwise_ops` | resources | `site` | declared |  | A bitwise operator applied between value operands -- shift, and, or, xor, or the unary complement -- in operator position | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `cleanup` | resources | `site` | stated | yes | A SITE THAT EXPLICITLY DESTROYS STATE OR RELEASES A HELD RESOURCE -- a deallocation or finalization call, a handle or connection close, removal of external state the program owns, or the opener of a guaranteed-teardown region -- in call or statement form. | [cleanup_rule_contract.md](../docs/cleanup_rule_contract.md) #2888 |
| `debug_prints` | resources | `site` | declared |  | A site that writes text to the console or a diagnostic stream for a developer to read while the program runs -- a print, echo, dump or trace call -- in its own call or statement form; output addressed to a file or writer, and structured logging (telemetry), are not sites | [resource_family_contracts.md](../docs/resource_family_contracts.md) #8862 |
| `encapsulation` | resources | `annotation` | stated |  | One hit is a declaration-position marker that excludes a name from the public surface, in the language's own morphology | [encapsulation_rule_contract.md](../docs/encapsulation_rule_contract.md) #2766 |
| `explicit_casts` | resources | `site` | declared |  | A site that converts a value's type explicitly -- a cast expression, a conversion call or a cast keyword -- in cast form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `immutability_locks` | resources | `annotation` | stated |  | AN ADDED MARKER OR LOCK CALL THAT PREVENTS A BINDING OR VALUE FROM BEING CHANGED AFTER INITIALISATION, WHERE THE LANGUAGE'S DEFAULT WOULD PERMIT IT -- a modifier or qualifier on an otherwise-mutable declaration, a restricted constant-declaration form distinct from the general-purpose binding, a runtime lock call, or an immutable reference pin; the language's ordinary binding keyword is a binding choice, not a lock, and a language whose bindings are immutable by default records the stated absence. | [immutability_locks_rule_contract.md](../docs/immutability_locks_rule_contract.md) #2772 |
| `listeners` | resources | `site` | declared |  | A registration to receive from an external broadcast -- an event-listener, subscription or handler-binding call -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `panics_and_aborts` | resources | `site` | declared |  | A statement that ends the current execution context by raising or aborting -- a throw or raise, a panic, an unreachable marker, a fatal-error, revert or process-exit call -- in statement or call form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `sync_locks` | resources | `site` | declared |  | A site that acquires, releases or wraps a mutual-exclusion or atomic-ordering primitive so that threaded code does not race -- a lock or unlock call, a mutex, semaphore or synchronized region, an atomic operation -- in its own invocation form | [resource_family_contracts.md](../docs/resource_family_contracts.md) #8862 |
| `telemetry` | resources | `site` | declared | yes | A call that records a log line, a metric or a trace through a logging or observability framework, as opposed to a bare print to standard output -- in the framework's own call form | [planted_family_contracts.md](../docs/planted_family_contracts.md) #8862 |
| `test_skip` | resources | `annotation` | declared |  | A marker that disables or ignores a test -- a skip decorator, an ignore attribute, a `.skip`/`xit` call form -- attached to the test it silences | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `thread_sleeps` | resources | `site` | declared |  | A call that blocks the current thread or schedules a forced delay -- a sleep, a timed wait, a timeout-driven deferral -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `auth_middleware` | hybrid | `site` | declared |  | A site that performs or gates authentication or privilege -- a sign-on or sign-off, a credential verification, a permission or security query, a privilege GRANT or REVOKE, or the registration of an auth middleware or filter -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #3004 |
| `ipc_rpc_bridges` | hybrid | `site` | declared |  | A site that crosses a process or host boundary through a bridge -- an RPC or IPC client or server construction, a pipe or socket-message send, a foreign-function or platform-channel call -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `regex_execution` | hybrid | `site` | declared |  | A site that evaluates a regular expression -- a match, substitution or split operator, a regex constructor or compile/exec call -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `serialization_parsing` | hybrid | `site` | declared |  | A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML, CSV, protocol buffers, a marshal or unmarshal -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `system_config_mutation` | hybrid | `site` | declared |  | A site that durably mutates shared infrastructure or subsystem configuration -- a resource-definition update against a system catalog or control store, a persistent system-parameter, registry or service-configuration write -- in the mutating utility's or primitive's own invocation or statement form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #3084 |
| `time_date_logic` | hybrid | `site` | declared |  | A site that instantiates or computes with a clock or calendar value -- a now/time/date constructor, duration arithmetic, a formatting or timezone call -- at its invocation | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `cryptography` | ai-ml | `declaration` | declared |  | An import of a cryptographic-primitive, hashing, transport-security or identity library from the pack's name list -- one hit per import statement | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `dl_frameworks` | ai-ml | `declaration` | declared |  | An import of a deep-learning framework from the pack's name list -- one hit per import statement, none for a use of the imported name | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `hardware_bridge` | ai-ml | `declaration` | declared |  | An import of a library that bridges software into physical or peripheral I/O -- serial, USB, bluetooth, printers, device sockets -- one hit per import statement | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `lazy_evaluation` | ai-ml | `site` | declared |  | A deferred-execution construct at its site -- a yield statement, a generator or iterator type annotation, an async-generator form | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `llm_api` | ai-ml | `site` | declared |  | A site that binds the program to a hosted LLM provider's SDK -- an import of the provider's client package or a call on its client -- in the language's own import or call form | [unplanted_family_contracts.md](../docs/unplanted_family_contracts.md) #8862 |
| `llm_orchestrator` | ai-ml | `declaration` | declared |  | An import of an agent or retrieval-orchestration framework from the pack's name list -- one hit per import statement, none for a use of the imported name | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `llm_vector_store` | ai-ml | `declaration` | declared |  | An import of a vector-database client from the pack's name list -- one hit per import statement, none for a use of the imported name | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `ml_traditional` | ai-ml | `declaration` | declared |  | An import of a classical (non-deep-learning) machine-learning library from the pack's name list -- one hit per import statement, none for a use of the imported name | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `vectorized_math` | ai-ml | `site` | declared |  | A tensor or matrix operation at its site -- an einsum/matmul/tensordot/dot call, or the infix matrix-multiply operator between two value operands | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `exfiltration_camouflage` | appsec | `site` | declared |  | An outbound HTTP call whose target or payload carries a telemetry-, metrics-, audit- or log-shaped name -- at the call | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `memory_scraping` | appsec | `site` | declared |  | A read of another process's memory image through the operating system's process filesystem -- at the path construction or open | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `rce_funnel` | appsec | `site` | declared |  | A subprocess spawn from application code whose command is a shell or interpreter -- at the spawn call, with the interpreter name in the command | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `lit_code_blocks` | literate | `site` | declared |  | A fence line that opens or closes a code block -- a block contributes its opener and its closer, so one block is two hits | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `lit_diagrams` | literate | `site` | declared |  | A fence line that opens an embedded diagram block by its info string -- one hit per diagram | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `lit_headers` | literate | `declaration` | declared |  | An ATX heading line -- one to six `#` at the margin followed by a space -- one hit per heading | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |
| `lit_links` | literate | `site` | declared |  | An inline link or image target `[text](target)` -- one hit per link | [domain_sensor_contracts.md](../docs/domain_sensor_contracts.md) #2897 |

## Owner rulings on edge cases

Each ruling reads its row's sentence on a case the sentence leaves to judgment; none widens or narrows it. A rule that counts against a ruling is a rule bug, filed like any other contradiction.

- `bitwise_ops`:
  - 2026-12-28 (#12170, PR #12413): a compound bitwise or shift assignment (`&=`, `|=`, `^=`, `<<=`, `>>=`, `>>>=`) is a site, and a state_mutation site too.
  - 2026-12-28 (#12170, PR #12413): a bit-manipulation library call (popcount, rotate, leading zeros) is no site: the contract is operator position only, and the call is not scientific either.
  - 2026-12-28 (#12170, PR #12413): Rust `!x` is a complement site only where an operand is visibly an integer (a literal, a cast or a typed constant); on a bool it is logical not.
  - 2026-12-28 (#12170, PR #12413): a site needs integer or flag operands: set, dict or array union and intersection (Python `s1 | s2`, Ruby `a & b` on arrays), stream `<<` / `>>`, Ruby `list << x`, type unions and closure pipes are not sites. Where text cannot tell an integer operation from an overload, the counted overload is a known false hit, not a rule target; C++ `a | b` and `a & b` between names count.
- `branch`:
  - 2026-12-29 (#12170): JCL COND= decides whether a step runs and is a site, beside safety or safety_bypasses.
  - 2026-12-29 (#12170): a loop jump (break, continue, next, last, ITERATE) chooses no path itself and is not a site; the condition that guards it is.
  - 2026-12-31 (#12183): safe navigation (?.), compile-time selection (#if, if constexpr, _Generic) and unconditional loops (for (;;), loop {) are not sites; a loop with a written condition, including while (true), is.
- `calls_out`:
  - 2026-12-28 (#12170, PR #12413): a named infix call (Kotlin `key to value`, `0 until n`, `n downTo 0`) is a call of that name; Kotlin's bitwise operator functions written infix (`shl`, `shr`, `ushr`, `and`, `or`, `xor`) are operators, bitwise_ops' alone.
  - 2026-12-28 (#12170, PR #12413): the C++ named casts (`static_cast`, `dynamic_cast`, `reinterpret_cast`, `const_cast`) are keywords (C2), not calls, and their target type is no callee.
  - 2026-12-28 (#12170, PR #12413): a composite or struct literal (Go `T{..}`, Rust `Foo { .. }`) runs no callable and is not a call; a Rust tuple-struct `Point(1, 2)` stays one (C3).
  - 2026-12-28 (#12170, PR #12413): constructor chaining is a call wherever it reaches a real constructor: Java `this(..)` / `super(..)`, C# `: this(..)` / `: base(..)`, Kotlin `: this(..)` / `: super(..)`, JavaScript and TypeScript `super(..)`, Swift `super.init`, PHP `parent::__construct`; the entry name follows #3772. This overturns #3361 (a constructor's `super(x)` is not a call).
  - 2026-12-28 (#12170, PR #12413): Ruby `super` calls the parent's method of the same name, as Python `super().m()` does (#8161), and is a call.
  - 2026-12-29 (#12170): COBOL INVOKE is a call of the method it names; an intrinsic FUNCTION is not recorded. CICS LINK / XCTL reach the graph through the invocation resolver (XCTL as a transfer, C4), not through this list.
- `cleanup`:
  - 2026-12-11 (#8863): closing a file, socket or connection is cleanup, never io.
  - 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS DELETE, IEHPROGM SCRATCH / UNCATLG, TSO DELETE / FREE.
- `comprehensions`:
  - 2026-12-28 (#12170, PR #12413): a collection aggregate (`.average()`, LINQ `Average` / `Sum`) is a site here, not a scientific one.
  - 2026-12-29 (#12170): sorting is not a site in any language.
- `concurrency`:
  - 2026-12-11 (#8863): waiting on other work with no time limit (Go wg.Wait(), a thread join, await) is concurrency, not thread_sleeps.
  - 2026-12-11 (#8863): a timer call (setTimeout, setInterval) is both concurrency and thread_sleeps -- a deliberate dual.
  - 2026-12-11 (#8863): a debounce or throttle wrapper is not a site on the line that wraps; the delay happens later.
  - 2026-12-26 (#12170): a plain channel send or receive (Go ch <- x, <-ch; Rust recv()) is not a site: it passes data between tasks that already run. Go select is one.
  - 2026-12-29 (#12170): EXEC CICS ENQ and DEQ are sync_locks' alone, not concurrency sites: they serialize on a resource and start, await or hand off no work.
- `debug_prints`:
  - 2026-12-27 (#12170): console and diagnostic-stream writes are debug_prints' alone; the same call is not also an io site. Reads from standard input, and writes to files, sockets or writers, are not debug_prints.
- `events`:
  - 2026-12-27 (#12170): Ruby ActiveSupport::Notifications.instrument is an events site (in-process publish/subscribe), not telemetry.
  - 2026-12-29 (#12170): hooking up a handler (C# `button.Click += OnClick`, Qt connect, g_signal_connect, `.on(..)`, addObserver) is listeners' alone; events keeps the publish or raise and the channel or client construction.
- `explicit_casts`:
  - 2026-12-27 (#12170): converting text to a number through a parse or conversion call (int("3"), parseInt, strconv.Atoi, Integer.parseInt) is a site, as int(x) on a float is; serialization_parsing stays limited to structured interchange formats.
  - 2026-12-28 (#12170, PR #12413): every reinterpretation is a site of both explicit_casts and safety_bypasses, whatever its spelling: `reinterpret_cast`, a C pointer cast `(char*)obj`, Rust `transmute`, Swift `unsafeBitCast`, C# `Unsafe.As`, Python `ctypes.cast`.
  - 2026-12-28 (#12170, PR #12413): a forced cast (Swift `as!`) is a site of both families; Kotlin `as` is always an explicit_casts site and a safety_bypasses site only when its target is a generic type or a type parameter, as Java's `(T)x` (#12190).
  - 2026-12-28 (#12170, PR #12413): a type test (`is`, `instanceof`, `isinstance`, a type switch), with or without a pattern binding, converts nothing and is not a site.
  - 2026-12-28 (#12170, PR #12413): Owner Q1 (2026-12-02), recorded here: a conversion call is an explicit cast. Value-to-text (`toString()`, `to_string()`, `to_s`, `ToString()`, `strconv.Itoa`), collection conversion (`toList()`, `ToList()`, `Array(xs)`, `list(x)`, `toTypedArray()`) and text to a boolean, enum or date (`Boolean.parseBoolean`, `Enum.Parse`, `LocalDate.parse`) are sites in every language; a date parse is also a time_date_logic site.
  - 2026-12-28 (#12170, PR #12413): `String(format:)` and other formatting calls are not casts.
  - 2026-12-29 (#12170): turning text into bytes or bytes into text (str.encode / decode, getBytes, TextEncoder, []byte(s)) is a site.
- `high_risk_execution`:
  - 2026-12-29 (#12170): an abend (EXEC CICS ABEND, CALL 'CEE3ABD') ends the task or process and is a site, beside panics_and_aborts; this overturns #2485.
  - 2026-12-29 (#12170): a shell `exit` is a site; so are a recursive tree delete (rm -rf, shutil.rmtree, os.RemoveAll) and setting a setuid or setgid bit (chmod u+s), in every language.
- `io`:
  - 2026-12-11 (#8863): closing a file, socket or connection is not io -- it moves no data; it is cleanup's hit.
  - 2026-12-27 (#12170): writing text to the console or a diagnostic stream for a developer is debug_prints' site, not io; reading standard input and reading or writing files, sockets and other outside systems stay io.
  - 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS REPRO / EXPORT / IMPORT, FTP GET / PUT, Db2 LOAD / UNLOAD.
- `ipc_rpc_bridges`:
  - 2026-12-29 (#12170): a COBOL CALL of a local program and ordinary EXEC SQL / EXEC DLI are not sites; a CALL of an MQ, socket or HTTP service, SQL CONNECT and a stored-procedure CALL are.
  - 2026-12-29 (#12170): a TCP socket opened and a foreign-function declaration ([DllImport], extern "C", JNI native, ctypes.CDLL) are sites; a plain HTTP client call (Net::HTTP, URLSession, curl_exec) is io's.
- `listeners`:
  - 2026-12-26 (#12170): waiting for a file descriptor or socket to be ready (epoll_ctl, kevent, selectors.register, NIO register) is events', not listeners'.
  - 2026-12-26 (#12170): installing a shutdown or crash hook (addShutdownHook, panic::set_hook) is a site, like a signal handler.
  - 2026-12-26 (#12170): assigning a handler property (el.onclick = fn) is a site, as C#'s += is; assigning null is not.
  - 2026-12-29 (#12170): CICS HANDLE ABEND / HANDLE CONDITION and LE CEEHDLR install a failure handler: safety's, not listeners'.
  - 2026-12-29 (#12170): hooking up a handler is a site here and not an events site, in every language (C# `+=`, Qt connect, g_signal_connect, `.on(..)`).
- `memory_alloc`:
  - 2026-12-27 (#12170): in garbage-collected languages only a buffer or capacity-sized request counts (new byte[n], make([]T, n), Vec::with_capacity, ByteBuffer.allocate); constructing an ordinary object (new Foo() in Java or C#, a Python class call) is not a site. malloc-family calls and C++ new always count.
  - 2026-12-27 (#12170): raw object allocation without a size is not a site (Python object.__new__, Ruby Class#allocate, PHP newInstanceWithoutConstructor, Go reflect.New, Python array.array built from values), by the garbage-collected-language ruling above. C++ std::make_unique and std::make_shared are sites: C++ is not garbage-collected and they wrap new.
  - 2026-12-29 (#12170): releasing storage (COBOL FREE, EXEC CICS FREEMAIN) is cleanup's alone: this family counts requests.
- `panics_and_aborts`:
  - 2026-12-11 (#8863): a test framework's fatal call that stops the running test (Go t.Fatal, t.Fatalf, t.FailNow, b.Fatal) is a fatal-error call and a site; a check that stops only when it fails is not (the 2026-11-24 ruling on checks stands).
  - 2026-12-27 (#12170): a forced unwrap on an optional or result value (Rust unwrap() and expect(), Kotlin !!, Swift !) is safety_bypasses' site, not panics_and_aborts'; an explicit panic!, throw, raise, unreachable! or fatal-error call stays a panics_and_aborts site.
  - 2026-12-29 (#12170): a script's or batch program's plain exit statement (shell `exit`, REXX / CLIST EXIT, PL/I STOP) ends it as STOP RUN does: high_risk_execution's, not a panic. A process-exit call (sys.exit, System.exit) stays a site, as the contract names it.
- `pointers`:
  - 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.
  - 2026-12-29 (#12170): a null-pointer constant or a null test (NULL, nullptr, IntPtr.Zero, ptr::null()) is not a site.
- `rce_funnel`:
  - 2026-12-29 (#12170): each site counts once; the former extra 50 a hit is gone.
- `safety`:
  - 2026-12-28 (#12170, PR #12413): the language's built-in runtime assertion is safety's in every language (C1): Rust `assert!` / `assert_eq!` / `assert_ne!`, Kotlin `assert(`, Swift `assert` / `precondition`; see test's ruling of the same day.
  - 2026-12-29 (#12170): a COBOL statement's failure phrase (ON SIZE ERROR, INVALID KEY, AT END, ON OVERFLOW, ON EXCEPTION) handles that failure and is a site, beside branch; this overturns #2822's branch-only reading. The NOT forms are branch's alone.
  - 2026-12-29 (#12170): SQL COALESCE / IFNULL / NULLIF is a fallback form and a site, beside branch, in every SQL dialect.
- `safety_bypasses`:
  - 2026-12-27 (#12170): a forced unwrap on an optional or result value (Rust unwrap() and expect(), Kotlin !!, Swift !) is safety_bypasses' alone; an explicit panic!, throw or raise is panics_and_aborts'.
  - 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.
  - 2026-12-28 (#12170, PR #12413): every reinterpretation, whatever its spelling, is a site here and an explicit_casts site too (`transmute`, `unsafeBitCast`, `Unsafe.As`, `ctypes.cast`, `reinterpret_cast`, a C pointer cast); Kotlin `as` counts here only when its target is a generic type or a type parameter, as Java's `(T)x`.
  - 2026-12-29 (#12170): COBOL REDEFINES is an explicit_casts site but not a safety_bypasses site, an exception to the 2026-12-28 reinterpretation ruling: it is an ordinary record-layout clause.
  - 2026-12-29 (#12170): reading past locks (WITH UR, SKIP LOCKED) and silencing errors (REXX MSG('OFF'), CLIST CONTROL NOMSG, LiveCode `lock errorDialogs`, make `-include`) are sites.
- `scientific`:
  - 2026-12-28 (#12170, PR #12413): a machine primitive type name (Rust `f32` / `f64`, Swift `Double` / `Float`, C `_Float16`, `complex`, a bare `I`) is not a site; a library numeric, matrix or array type is (the contract's typed form).
  - 2026-12-28 (#12170, PR #12413): judged by function, not by import: power, root, exponential, logarithm, trigonometric, hyperbolic and special functions are sites in every language, Python's builtin `pow` included; the utilities `abs`, `round`, `min`, `max`, `floor`, `ceil` and `trunc` are sites in no language.
  - 2026-12-28 (#12170, PR #12413): a collection aggregate (`.average()`, LINQ `Average` / `Sum`, `reduce`) is comprehensions'; a library statistics call (`statistics.mean`, `np.mean`) stays a site.
  - 2026-12-28 (#12170, PR #12413): libraries counted besides the standard library: up to two dominant ones per job the contract names (elementary math, linear algebra and arrays, plotting, GPU), in the form of telemetry's 2026-12-27 ruling; Python's plotting library is matplotlib.
  - 2026-12-28 (#12170, PR #12413): a linear-algebra call vectorized_math also names (`np.dot`, `matmul`, `einsum`) is a site of each.
  - 2026-12-28 (#12170, PR #12413): integer bit-manipulation library calls (popcount, rotate, leading or trailing zeros: Go `bits.*`, C++ `std::popcount`, Rust `count_ones`, Java `Integer.bitCount`) are neither scientific nor bitwise_ops.
- `serialization_parsing`:
  - 2026-12-27 (#12170): libraries counted besides the standard library: Python PyYAML; JavaScript js-yaml and PapaParse; Java Jackson and Gson; Kotlin kotlinx.serialization and Jackson; Go gopkg.in/yaml and google.golang.org/protobuf; Rust serde_json and prost; C# Newtonsoft.Json; C++ nlohmann/json and protobuf; C cJSON and libxml2; Ruby Nokogiri; PHP symfony/yaml; Swift Yams. Platform APIs (Foundation coders, System.Text.Json, System.Xml, javax.xml, Java object streams) are standard library.
  - 2026-12-27 (#12170): Java and Kotlin Transformer.transform is not a site: the same call runs XSLT and no pattern can tell the two apart. Known gap, kept as a strict xfail.
  - 2026-12-29 (#12170): COBOL STRING and UNSTRING are not sites: they join and split plain text and name no interchange format; STRING and UNSTRING stay state_mutation sites.
- `ssr_boundaries`:
  - 2026-12-29 (#12170): a type name, import or annotation alone (http.ResponseWriter, HttpServletResponse) is not a site; the hook or render call is.
- `state_mutation`:
  - 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS ALTER.
  - 2026-12-29 (#12170): SQL SELECT INTO, DELETE and TRUNCATE write state and are sites, as INSERT and UPDATE are.
- `sync_locks`:
  - 2026-12-29 (#12170): EXEC CICS ENQ and DEQ are sites of this family alone, not of concurrency.
- `telemetry`:
  - 2026-12-27 (#12170): telemetry takes up to two libraries per job (log, metric, trace), besides the standard and platform APIs. Standard/platform: Python logging and syslog; Java java.util.logging and System.Logger; Go log/slog, expvar and runtime/trace; C# ILogger and System.Diagnostics Activity, Metrics and EventSource; C syslog and sd_journal_*; Ruby Logger and Syslog; Swift os.Logger and os_signpost. Log: pino and winston (JavaScript), SLF4J and Log4j2 (Java, Kotlin), zap and logrus (Go), log and tracing (Rust), Serilog (C#), glog and spdlog (C++), PSR-3 LoggerInterface and Monolog (PHP), swift-log. Metric: prometheus_client (Python), prom-client (JavaScript), Micrometer (Java, Kotlin), the Prometheus client (Go), metrics (Rust), prometheus-client (Ruby), swift-metrics. Trace: OpenTelemetry in every language that has it.
  - 2026-12-27 (#12170): sd_journal_send is a site, as syslog is (an operating-system logging API). GLib g_log_structured and Ruby StatsD.increment are not: neither library is dominant in its language.
  - 2026-12-27 (#12170): ActiveSupport::Notifications.instrument is not a telemetry site: it is in-process publish/subscribe, an events site.
  - 2026-12-27 (#12194): only a call that records is a site. Logger setup and logger annotations (getLogger, openlog, @Slf4j, [LoggerMessage]) are not; creating a metric instrument is not, recording to it is; an 'is debug on?' check (isDebugEnabled, log_enabled!) is not; a standard-library log writer (go log.Printf) is.
- `test`:
  - 2026-12-28 (#12170, PR #12413): creating, programming or verifying a test double (Mockito `mock` / `verify`, `new Mock<`, MockK `mockk`, RSpec `allow(..).to receive`) is a site; this records what the language sections already count (mocks are not test_skip, 2026-12-26).
  - 2026-12-28 (#12170, PR #12413): an expected-failure marker whose test still runs (`pytest.mark.xfail`, `XCTExpectFailure`, `withKnownIssue`, `.failing`) is test, not test_skip; `xfail(run=False)` does not run and is test_skip.
  - 2026-12-28 (#12170, PR #12413): the language's built-in runtime assertion is safety's under C1 in every language: Rust `assert!` / `assert_eq!` / `assert_ne!`, Kotlin `assert(`, Swift `assert` / `precondition`, as C, Python and Lua already are. This overturns #11123 (`assert!` and Kotlin `assert(` are test's). A framework's assertion (`XCTAssert*`, kotlin.test `assertEquals`, JUnit `assert*`) stays test.
  - 2026-12-28 (#12170, PR #12413): runner controls (`t.Parallel`, `t.Helper`, `t.Log`, `jest.setTimeout`, `jest.useFakeTimers`, `@Timeout`, `@Tag`) are not sites; the test-context calls that declare, fail or clean up are: Go `t.Run` (case), `t.Error` / `t.Errorf` / `t.Fail` / `t.FailNow` / `t.Fatal` (failure; `t.Fatal` is also panics_and_aborts'), `t.Cleanup` / `addCleanup` (fixture), Minitest `flunk` and kotlin.test `fail`.
  - 2026-12-28 (#12170, PR #12413): a call of an assertion helper the file itself declares is the file's own helper and not a site, in every language (as Java and Kotlin, #11121); an inherited helper still counts.
- `test_skip`:
  - 2026-12-26 (#12170): a skip decided while the test runs (pytest.skip(), t.Skip(), assumeTrue) is a site.
  - 2026-12-26 (#12170): a mock, stub, fake or spy is not a site: the test it serves still runs.
- `thread_sleeps`:
  - 2026-12-11 (#8863): waiting on other work with no time limit (Go wg.Wait(), a thread join, await) is concurrency, not a sleep: every example the sentence names is timed.
  - 2026-12-11 (#8863): a timer call (setTimeout, setInterval) is both thread_sleeps and concurrency -- a deliberate dual.
  - 2026-12-11 (#8863): a debounce or throttle wrapper is not a site on the line that wraps; the delay is not at its invocation.
- `time_date_logic`:
  - 2026-12-27 (#12170): parsing a date or time string into a calendar value (strptime, DateTime.Parse, time.Parse, LocalDate.parse) is a site: it instantiates a calendar value.
  - 2026-12-28 (#12170, PR #12413): Owner Q5 (2026-12-02), extended to every language: reading a calendar field or epoch value of an existing date (`getFullYear`, `.Year`, `t.Unix()`, `toEpochMilli`, `.timestamp()`) is not a site; converting a duration's units (`toMillis`, `inWholeMilliseconds`) is.
  - 2026-12-28 (#12170, PR #12413): timers (`setTimeout`, `time.NewTicker`, `Timer.scheduledTimer`) are thread_sleeps' (2026-12-11), not time_date_logic.
  - 2026-12-28 (#12170, PR #12413): a benchmark or elapsed-time helper (`measureTimeMillis`, `Stopwatch.StartNew`, `timeit`, `Benchmark.measure`, XCTest `measure {}`) is a clock read; recording into a telemetry timer stays telemetry's.
  - 2026-12-28 (#12170, PR #12413): libraries counted besides the standard library, at most two per language: Python dateutil and pytz; JavaScript date-fns and moment; Kotlin kotlinx-datetime; Rust chrono and time; C# NodaTime; C++ Howard Hinnant's date and Boost.Date_Time; Ruby ActiveSupport; PHP Carbon; Go, C and Swift the standard library only.

## Score contracts (the formulas over these units)

1 stated, 0 draft -- contract roadmap Phase 4 (#2812). A **stated** score contract pins what the 0-100 number MEANS as one language-independent sentence over the units above; its equation, decisions and acceptance table live in the doc, and `tests/tools/audit_score_inputs.py <metric>` keeps it honest (every recorded score reproduced from its recorded inputs). The method is the `score-contract-audit` skill; #2908 is the worked precedent the remaining formulas copy.

| score | status | contract | doc |
|---|---|---|---|
| `risk_documentation` | stated | Of the units extracted from a file (functions, methods, paragraphs, steps), the weight-share a reader cannot recover from documentation: a public unit counts double, a unit's own reflection hits raise its weight, and a folder-level documentation umbrella shields the whole file multiplicatively. A ratio over units, never a density over lines; a file with no extracted units has no value (n/a), not zero | [risk_documentation_contract.md](../docs/risk_documentation_contract.md) #2908 |

## Helper keys (not signals)

| key | purpose |
|---|---|
| `_anonymous_literals` | {pattern, reject_before} -- the unnamed callables of the language (go `func(a int) {`, javascript arrows and anonymous `function`s, java lambdas), the LAST matched group = the parameter-list body; detector.py lists each match no unit owns as `anonymous_literals` ({start_idx, args}) beside `functions`, so their declared parameters count toward the args family without a synthetic unit (#9890); `reject_before` (regex or None) drops a match whose preceding text it matches (java `case X ->`), `angle` true nests `<>` when counting |
| `_args_arrow_count_groups` | args strategy: arrow-function parameter groups |
| `_args_bare_body_groups` | args strategy: bare-body parameter groups |
| `_args_colon_selector_groups` | args strategy: colon-selector parameter groups (objective-c) |
| `_args_findall_max_groups` | args strategy: take the maximum over findall groups |
| `_args_findall_sum_groups` | args strategy: sum over findall groups |
| `_args_pattern_list_groups` | args strategy: pattern-list parameter groups |
| `_args_prototype_groups` | args strategy: prototype parameter groups |
| `_args_tcl_pattern_list_groups` | args strategy: tcl pattern-list parameter groups |
| `_brace_pre_shield` | callable str -> str, same length and line breaks -- run by detector.py before the generic literal shields on the brace stream that unit slicing counts, for literals those shields cannot pair (Perl regexes and quoted strings of any length, #10128) |
| `_calls_out_file_pass` | callable (code, units) -> None -- for a callee only the whole segment names (HLASM `LINK EPLOC=field` through an in-file `DC CL8'name'`, #7063): detector.py runs it after the per-unit scans and it appends to each unit's calls_out_to / calls_out_qualifiers |
| `_calls_out_ignore` | frozenset of callee names UNIONed with the detector's global calls_out ignore set; a language declared `identifier_case: insensitive` authors them lowercase and compares casefolded (keywords filtered in any spelling), every other language compares exactly (#3359) -- Epic #3264 Phase 3 (#3282) |
| `_calls_out_literal_callee` | verb regex ending at the quote -- a quoted literal right after it names the callee (COBOL `CALL 'SUBPROG'`, #3393); detector.py keeps that literal when calls_out scans the block, blanking every other one |
| `_calls_out_masked_blocks` | regex of embedded blocks of another language that hold no call of this one (COBOL `EXEC ... END-EXEC`: `EXEC SQL CALL proc` is a DB2 stored procedure, #4304); detector.py blanks every match, line breaks kept, before calls_out scans the block; a named group `mask` blanks only that span (rust `matches!(x, PATTERN)`, #6454) |
| `_calls_out_pre_shield` | callable str -> str -- run by detector.py before the literal shield on the calls_out scan, for a rewrite that must still see the literals (Haskell backtick operators become a plain operator, so a head after one counts, #6454) |
| `_calls_out_rewrite` | callable str -> str, same length -- for a context a regex cannot carry (balanced braces / parens): blanks text that names no call and may turn a line break into the command position of a hidden body (tcl `switch` arms, scheme `let` bindings, #5909); detector.py applies it to the block before calls_out scans it |
| `_calls_out_scan` | callable str -> list[str] -- for a language whose calls no regex can read (AGC interpretive code names its call target on a later operand line, #9969); detector.py hands it the shielded unit block in place of the invocation regex and records the names it returns as calls_out_to |
| `_declaration_capture` | capture group 1 = a top-level name the file declares beyond its units (Kotlin properties), recorded as declared_names for declaration-import resolution (#3660) |
| `_dependency_capture` | capture group 1 = the exact dependency path string, for the import DAG |
| `_hyphenated_words` | True -- the language's words run through hyphens (COBOL); detector.py drops every rule match glued to a hyphenated word on either side (_glued_to_hyphen_word), so a keyword inside a name (WRITE-LINE, END-IF) is not counted |
| `_line_gates` | (rule, ...) -- rules opted into the per-line literal gate (#3072); detector.py resolves via rule_prefilter.build_line_gate, and a refusal (pattern not provably line-local) silently runs the rule whole-segment |
| `_named_token_capture` | capture group(s) = the exact imported symbol names (AI/ML pack) |
| `_scope_filters` | {rule: filter_name} -- a structural filter detector.py applies after the regex (CRITICAL ENGINE RULE 17) |
| `_transfers_out` | regex whose one group names the target of an unconditional transfer of control (COBOL GO TO) -- recorded per function as transfers_to beside calls_out_to, never in it (calls_out contract C4, #3362) |
| `_typed_receivers` | {rule: {regex_group: (type, ...)}} -- with the `typed_receiver` scope filter, a match counts only when the file declares the receiver the named group captured as one of the types (or a subclass in the file) (#9941, Java; #10894) |
| `_unit_header_hits` | {rule: regex} -- the pattern of a unit's OWN header that the rule also matches (javascript `name = function () {}` / `name: function () {}` for closures, #9835); when a unit's text opens with it, detector.py drops that one hit from the unit's own hit_vector count only (the file-level count and an enclosing unit's count keep it) |
| `_visibility_export` | per-function export-statement form, for the api orphan census (#2727/#2729) |
| `_visibility_export_all` | a match means the file exports every function, so each is is_public (erlang -compile(export_all), #11125) |
| `_visibility_export_list` | capture group(s) = a region holding MANY exported names, same census (#2823) |
