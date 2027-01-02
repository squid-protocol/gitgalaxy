<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `debug_prints`

Child issue #12193 (epic #12170). Contract status `declared`; doc `docs/resource_family_contracts.md`.

> A site that writes text to the console or a diagnostic stream for a developer to read while the program runs -- a print, echo, dump or trace call -- in its own call or statement form; output addressed to a file or writer, and structured logging (telemetry), are not sites

Owner rulings:

- 2026-12-27 (#12170): console and diagnostic-stream writes are debug_prints' alone; the same call is not also an io site. Reads from standard input, and writes to files, sockets or writers, are not debug_prints.

Group taxonomy: fixed 2026-12-28 by churn worker for #12193.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 22/25 (88%) | - | 12391 |
| 2026-12-28 | hidden | gemini-4-neon-high | 27/27 (100%) | 21/27 (77%) | 12391 |
| 2026-12-29 | hidden | claude-opus | 5/9 (55%) | - | 12484 |
| 2026-12-29 | hidden | claude-opus | 58/61 (95%) | 38/61 (62%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 204/238 (85%) | 129/238 (54%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 6/6 | 0/4 | 13 | 10 | 15 | 8 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 7/7 | 0/4 | 9 | 11 | 12 | 8 | 0 |
| clist | 2 | V4~ | 2/2 | 0/3 | 7 | 5 | 5 | 7 | 1 |
| cobol | 2 | V4~ | 2/5 | 0/4 | 23 | 22 | 29 | 16 | 17 |
| cpp | 1 | V4 | 9/9 | 0/4 | 11 | 13 | 16 | 8 | 0 |
| crystal | 3 | V4~ | 8/9 | 0/3 | 13 | 12 | 18 | 7 | 1 |
| csharp | 1 | V4~ | 6/6 | 0/2 | 14 | 8 | 16 | 6 | 0 |
| dart | 3 | V4~ | 6/6 | 0/3 | 10 | 9 | 12 | 7 | 0 |
| db2_sql | 2 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| dockerfile | 3 | V4~ | 1/1 | 0/4 | 9 | 5 | 6 | 8 | 0 |
| easytrieve | 2 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V4~ | 7/8 | 0/4 | 11 | 12 | 15 | 8 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 5/6 | 0/4 | 11 | 10 | 13 | 8 | 1 |
| fortran | 3 | V4~ | 4/4 | 0/4 | 11 | 8 | 11 | 8 | 1 |
| fsharp | 3 | V4~ | 8/9 | 0/4 | 12 | 13 | 17 | 8 | 1 |
| go | 1 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| groovy | 3 | V4~ | 6/9 | 0/4 | 12 | 13 | 17 | 8 | 3 |
| haskell | 3 | V4~ | 6/10 | 0/4 | 14 | 14 | 20 | 8 | 4 |
| hcl | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| hlasm | 2 | V4~ | 1/5 | 0/4 | 11 | 9 | 12 | 8 | 8 |
| html | 3 | V4~ | 10/10 | 1/3 | 14 | 13 | 20 | 7 | 2 |
| java | 1 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 1 |
| javascript | 1 | V4 | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| julia | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 3 |
| kotlin | 1 | V4~ | 8/9 | 1/4 | 14 | 13 | 19 | 8 | 2 |
| livecode | 3 | V4~ | 3/3 | 0/3 | 8 | 6 | 7 | 7 | 0 |
| lua | 3 | V4~ | 4/4 | 0/4 | 10 | 8 | 10 | 8 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 6/7 | 0/4 | 10 | 11 | 13 | 8 | 1 |
| matlab | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 1 |
| nim | 3 | V4~ | 6/6 | 0/2 | 12 | 8 | 14 | 6 | 0 |
| objective-c | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| ocaml | 3 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| perl | 3 | V4~ | 8/10 | 0/3 | 14 | 13 | 20 | 7 | 2 |
| php | 1 | V4~ | 4/5 | 0/3 | 14 | 8 | 15 | 7 | 2 |
| pli | 2 | V4~ | 5/7 | 0/4 | 14 | 11 | 17 | 8 | 7 |
| postgresql | 3 | V4~ | 2/2 | 0/4 | 8 | 6 | 6 | 8 | 0 |
| powershell | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| python | 1 | V4 | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| r | 3 | V4~ | 8/8 | 1/4 | 14 | 12 | 18 | 8 | 1 |
| rexx | 2 | V4~ | 1/2 | 0/4 | 8 | 6 | 6 | 8 | 4 |
| ruby | 1 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| rust | 1 | V4~ | 8/8 | 0/2 | 14 | 10 | 18 | 6 | 0 |
| scala | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 2 |
| scheme | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| shell | 3 | V4~ | 4/7 | 0/4 | 9 | 11 | 12 | 8 | 4 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| swift | 1 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| tcl | 3 | V4~ | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| typescript | 3 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 7/7 | 0/3 | 11 | 10 | 14 | 7 | 0 |
| zig | 3 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | javascript | python |
|---|---:|---:|---:|---:|
| assert | . | . | 2 | . |
| declaration | . | . | 1 | 1 |
| definition | . | 1 | . | . |
| diagnostic | 1 | 1 | . | . |
| dump | . | . | 4 | 2 |
| error | 1 | 1 | 1 | . |
| file | 2 | 1 | 1 | 1 |
| format | 2 | 2 | 2 | 2 |
| function | . | . | 1 | 1 |
| input | 2 | 1 | . | . |
| log | . | . | 1 | 1 |
| logging | 1 | 1 | 1 | 1 |
| memory | . | 1 | . | . |
| print | 10 | 8 | 2 | 4 |
| stderr | . | . | 1 | 1 |
| stream | . | 6 | . | . |
| telemetry | 1 | 1 | . | . |
| timer | . | . | 1 | . |
| trace | . | . | 2 | 3 |
| warn | . | . | 1 | . |
| writer | . | . | 1 | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-debug_prints-first-01` | first | print | printf formatted stdout | counted |
| `c-debug_prints-first-02` | first | print | puts stdout line | counted |
| `c-debug_prints-first-03` | first | print | putchar single character | counted |
| `c-debug_prints-first-04` | first | print | vprintf va_list stdout | counted |
| `c-debug_prints-first-05` | first | error | perror stderr diagnostic | counted |
| `c-debug_prints-first-06` | first | logging | syslog debug call | left alone |
| `c-debug_prints-first-07` | first | file | fprintf to file handle | left alone |
| `c-debug_prints-first-08` | first | format | snprintf string formatting | left alone |
| `c-debug_prints-first-09` | first | input | scanf stdin read | left alone |
| `c-debug_prints-holdout-01` | holdout | print | printf formatted stdout | counted |
| `c-debug_prints-holdout-02` | holdout | print | puts line output | counted |
| `c-debug_prints-holdout-03` | holdout | print | putchar character output | counted |
| `c-debug_prints-holdout-04` | holdout | diagnostic | perror stderr diagnostic | counted |
| `c-debug_prints-holdout-05` | holdout | print | vprintf variadic stdout | counted |
| `c-debug_prints-holdout-06` | holdout | print | wprintf wide formatted stdout | counted |
| `c-debug_prints-holdout-07` | holdout | print | putwchar wide char output | counted |
| `c-debug_prints-holdout-08` | holdout | format | snprintf buffer formatting | left alone |
| `c-debug_prints-holdout-09` | holdout | file | fprintf output to file | left alone |
| `c-debug_prints-holdout-10` | holdout | input | scanf input read | left alone |
| `c-debug_prints-holdout-11` | holdout | telemetry | syslog structured log | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-debug_prints-first-01` | first | stream | std::cout stream output | counted |
| `cpp-debug_prints-first-02` | first | stream | std::cerr diagnostic stream | counted |
| `cpp-debug_prints-first-03` | first | stream | std::clog diagnostic stream | counted |
| `cpp-debug_prints-first-04` | first | print | std::println stdout line | counted |
| `cpp-debug_prints-first-05` | first | print | std::printf formatted stdout | counted |
| `cpp-debug_prints-first-06` | first | print | std::puts stdout line | counted |
| `cpp-debug_prints-first-07` | first | error | std::perror stderr diagnostic | counted |
| `cpp-debug_prints-first-08` | first | logging | spdlog debug call | left alone |
| `cpp-debug_prints-first-09` | first | file | ofstream file write | left alone |
| `cpp-debug_prints-first-10` | first | format | std::format string build | left alone |
| `cpp-debug_prints-first-11` | first | definition | unused print lambda | left alone |
| `cpp-debug_prints-holdout-01` | holdout | stream | std::cout stream insertion | counted |
| `cpp-debug_prints-holdout-02` | holdout | stream | std::cerr diagnostic stream | counted |
| `cpp-debug_prints-holdout-03` | holdout | stream | std::wcout wide stream | counted |
| `cpp-debug_prints-holdout-04` | holdout | print | std::println formatted output | counted |
| `cpp-debug_prints-holdout-05` | holdout | print | std::printf formatted stdout | counted |
| `cpp-debug_prints-holdout-06` | holdout | print | std::puts line output | counted |
| `cpp-debug_prints-holdout-07` | holdout | print | std::putchar character output | counted |
| `cpp-debug_prints-holdout-08` | holdout | diagnostic | std::perror errno diagnostic | counted |
| `cpp-debug_prints-holdout-09` | holdout | print | fmt::print formatted stdout | counted |
| `cpp-debug_prints-holdout-10` | holdout | format | std::format string formatting | left alone |
| `cpp-debug_prints-holdout-11` | holdout | memory | std::ostringstream in-memory write | left alone |
| `cpp-debug_prints-holdout-12` | holdout | input | std::cin input read | left alone |
| `cpp-debug_prints-holdout-13` | holdout | telemetry | spdlog structured log | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-debug_prints-first-01` | first | print | console.log output call | counted |
| `javascript-debug_prints-first-02` | first | error | console.error diagnostic call | counted |
| `javascript-debug_prints-first-03` | first | warn | console.warn diagnostic call | counted |
| `javascript-debug_prints-first-04` | first | dump | console.table tabular dump | counted |
| `javascript-debug_prints-first-05` | first | dump | console.dir object inspection | counted |
| `javascript-debug_prints-first-06` | first | trace | console.trace stack trace | counted |
| `javascript-debug_prints-first-07` | first | assert | console.assert diagnostic print | counted |
| `javascript-debug_prints-first-08` | first | timer | console.timeEnd elapsed print | counted |
| `javascript-debug_prints-first-09` | first | log | structured logger debug call | left alone |
| `javascript-debug_prints-first-10` | first | writer | write stream output call | left alone |
| `javascript-debug_prints-first-11` | first | format | util.format string return | left alone |
| `javascript-debug_prints-first-12` | first | function | declared print helper function | left alone |
| `javascript-debug_prints-holdout-01` | holdout | print | console.log call | counted |
| `javascript-debug_prints-holdout-02` | holdout | stderr | console.error call | counted |
| `javascript-debug_prints-holdout-03` | holdout | dump | console.dir object dump | counted |
| `javascript-debug_prints-holdout-04` | holdout | dump | console.table tabular dump | counted |
| `javascript-debug_prints-holdout-05` | holdout | trace | console.trace stack print | counted |
| `javascript-debug_prints-holdout-06` | holdout | assert | console.assert diagnostic print | counted |
| `javascript-debug_prints-holdout-07` | holdout | logging | pino structured log call | left alone |
| `javascript-debug_prints-holdout-08` | holdout | file | write stream write call | left alone |
| `javascript-debug_prints-holdout-09` | holdout | format | util.format string formatting | left alone |
| `javascript-debug_prints-holdout-10` | holdout | declaration | print function declaration | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-debug_prints-first-01` | first | print | builtin print call | counted |
| `python-debug_prints-first-02` | first | dump | pprint pretty print call | counted |
| `python-debug_prints-first-03` | first | trace | traceback print_exc call | counted |
| `python-debug_prints-first-04` | first | trace | faulthandler dump_traceback call | counted |
| `python-debug_prints-first-05` | first | print | rich console print call | counted |
| `python-debug_prints-first-06` | first | log | structured logger debug call | left alone |
| `python-debug_prints-first-07` | first | writer | print redirected to file | left alone |
| `python-debug_prints-first-08` | first | format | pprint pformat string return | left alone |
| `python-debug_prints-first-09` | first | function | declared print helper function | left alone |
| `python-debug_prints-holdout-01` | holdout | print | builtin print call | counted |
| `python-debug_prints-holdout-02` | holdout | stderr | print to sys.stderr | counted |
| `python-debug_prints-holdout-03` | holdout | dump | pprint.pprint call | counted |
| `python-debug_prints-holdout-04` | holdout | trace | traceback.print_exc call | counted |
| `python-debug_prints-holdout-05` | holdout | print | rich.print call | counted |
| `python-debug_prints-holdout-06` | holdout | logging | logging.info call | left alone |
| `python-debug_prints-holdout-07` | holdout | file | print to file handle | left alone |
| `python-debug_prints-holdout-08` | holdout | format | pprint.pformat string formatting | left alone |
| `python-debug_prints-holdout-09` | holdout | declaration | debug function definition | left alone |


1,044 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/debug_prints.json`.
