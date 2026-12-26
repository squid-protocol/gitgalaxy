---
description: "Which kinds of program GitGalaxy reads well, which it reads poorly, the small test programs behind the ratings, and the open issue if there is one."
---
# What GitGalaxy Reads Well, and What It Does Not Yet

This page backs the README's "Where it fits, and where it doesn't". It says what the scanner can do well today, what it
cannot do well yet, and what we saw when we tried.

Ask one question of your program. **Can you follow a feature by reading explicit calls?** If so, expect a useful map. If you need the
framework manual or the deployment config, expect gaps.

**How far to trust the ratings.** Strong, good, fair and poor are a judgment, made from the engine's rules, the published
benchmarks and the probes below. A probe is a program of a few lines that shows how the scanner handles one mechanism.
It does not measure how often that mechanism appears in real projects. No rating has been tested on a sample of real
repositories by program type. A probe can also look better than real code does: the direct-calls probe found three links
of three, while on real repositories the scan finds 55% to 98% of the calls a reference tool finds.

## What it does well

| Capability | What backs it | Limit |
|---|---|---|
| Finding functions | Compared with Tree-sitter and Ctags on a pinned corpus ([language sheets](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_sheets/README.md)) | Weaker in a few languages, Makefile and Kotlin among them |
| Imports between files | Measured in 43 of 73 code languages ([graph accuracy](graph_accuracy.md)) | Usually one to three repositories per language |
| Call links drawn with confidence | 93.4% (Rust) to 100% right in the ten languages checked against compiler-based tools, counting a link as wrong when the call really leaves the repository (read 2026-12-24) | Mostly one library per language. Recall is much lower (next table) |
| Code that does not build | The scan reads source text and needs no toolchain ([where it beats a parser](why_gitgalaxy_beats_ast_here.md)) | Where a parser works, the parser is more precise |
| COBOL and CICS estates | CICS commands, screens, datasets, record layouts, SQL and JCL job flow each have their own database tables | Developed on public estates |

## What it does not do well yet

| Gap | What you will see | Where it is tracked |
|---|---|---|
| Missed calls | 55.3% (Kotlin) to 97.9% (PHP) of the calls the reference finds are linked, so caller counts are lower bounds | [#11127](https://github.com/squid-protocol/gitgalaxy/issues/11127), [ranked gaps](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/graph_shapes/priority.md) |
| C and C++ macros | A call made through a macro is not linked, and a function is not marked as using one | [#11876](https://github.com/squid-protocol/gitgalaxy/issues/11876) |
| CUDA | `.cu` and `.cuh` files are set aside, with the reason listed | [#11878](https://github.com/squid-protocol/gitgalaxy/issues/11878) |
| Wrapped primitives | A project that wraps `malloc` in its own helper looks as if it stopped allocating | [Known blind spots](known_blind_spots.md) |
| Framework wiring | A route handler or signal receiver can have no caller | No issue yet |
| Notebooks | `.ipynb` files are set aside, with the reason listed | No issue yet |
| Links between services | A publish and its subscriber, or an HTTP call and its handler, are not joined | No issue yet |
| Most keyword rules | 2,162 of 2,942 language-by-family rules have no quotable test (chart of 2026-12-24) | [The live chart](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/self_scan/family_validity_chart.svg) |

Two things are outside what a structural scan can do: saying what a business rule means, and predicting defects
([we tested this, and structure did not predict them](https://github.com/squid-protocol/temporal-crucible/blob/main/docs/HYPOTHESES.md)).

## The probes

Run 2026-12-24 on the engine at commit `73c5bd315b`, each folder scanned with `gitgalaxy scan <folder> --db-only`. The links
come from the `fcall_data` table and the skipped files from `excluded_artifacts`.

| Kind of program | Rating | The probe | What the scan reported |
|---|---|---|---|
| Direct calls | Good | `run` calls `load`, `save` and `clean`, two of them in another file | All three links |
| Django | Fair to poor | `path("orders/", views.order_detail)`, and a `@receiver(post_save)` function | Both functions read, with their own calls. No caller for either one |
| Spring | Fair to poor | A `@GetMapping` method calls a service interface with one implementation | Linked to the interface's method. The implementation shows no caller, because Spring supplies it when the program runs |
| C macros | Poor | `HANDLER(open)` defines `handle_open`, and `CALL(open, v)` calls it | The function is named `open`, and the call is not linked |
| Runtime dispatch | Poor | `getattr(self, "on_" + event)()` | No link to `on_open` or `on_close` |
| Events | Poor | `bus.publish("order.created")` in one file, `bus.subscribe("order.created", f)` in another | The function that calls `subscribe` links to `f`. The publisher links to nothing |
| Services | Poor | `requests.post("http://billing/charge")` and a Flask `/charge` handler | No link between them |
| GPU | Poor | One `.cu`, one `.wgsl` and one `.frag` file | The first two set aside: "Unsupported Extension". The `.frag` file is read as GLSL, with no function split |
| Notebook | Poor | One `.ipynb` file | Set aside: "Unsupported Extension" |
| dbt models | Poor | `{{ ref('stg_orders') }}` | No link between the models |
| SQL procedures | Not rated | One procedure calls another | Linked. The README's Poor rating is for dbt-style pipelines |

Not probed: Rails, C++ templates, low-code exports, and the named-calls and business-application rows. The COBOL and CICS row rests on the
[evidence for those languages](language_status/README.md).

**Routes are partly covered elsewhere.** The separate `gitgalaxy check apis` command lists the HTTP routes declared in source
for nine framework profiles and compares them with an OpenAPI file
([how it works](../gitgalaxy/tools/network_auditing/README.md)). It does not add those routes to the call graph.

## Keeping this page true

When an engine change closes a gap, rerun its probe and move the row in the same PR. Change the README table too if the
rating moves.
