<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `io`

Child issue #12184 (epic #12170). Contract status `stated`; doc `docs/io_rule_contract.md`.

> An operation that moves data between the program and a system outside its own runtime

Owner rulings:

- 2026-12-11 (#8863): closing a file, socket or connection is not io -- it moves no data; it is cleanup's hit.
- 2026-12-27 (#12170): writing text to the console or a diagnostic stream for a developer is debug_prints' site, not io; reading standard input and reading or writing files, sockets and other outside systems stay io.
- 2026-12-29 (#12170): a control statement in a JCL in-stream payload is a site when the step runs the utility that owns it and the DD is one that utility reads commands from; this overturns #3002's exclusion. Here: IDCAMS REPRO / EXPORT / IMPORT, FTP GET / PUT, Db2 LOAD / UNLOAD.

Group taxonomy: fixed 2026-12-27 by churn worker for #12184.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 74/115 (64%) | - | 12316 |
| 2026-12-28 | hidden | gemini-4-neon-high | 31/50 (62%) | - | 12415 |
| 2026-12-28 | hidden | gemini-4-neon-high | 7/10 (70%) | - | 12415 |
| 2026-12-29 | hidden | gemini-4-neon-high | 54/60 (90%) | 36/60 (60%) | 12473 |
| 2026-12-29 | hidden | claude-opus | 13/17 (76%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 320/370 (86%) | 196/370 (52%) | 12484 |
| 2026-12-29 | first | gemini-4-neon-high | 29/29 (100%) | - | - |
| 2026-12-29 | hidden | gemini-4-neon-high | 26/26 (100%) | 26/26 (100%) | - |
| 2026-12-31 | first | gemini-4-neon-high | 34/50 (68%) | - | - |
| 2026-12-31 | hidden | gemini-4-neon-high | 47/47 (100%) | 38/47 (80%) | - |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 3 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 10/10 | 1/3 | 14 | 13 | 20 | 7 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 7/9 | 0/3 | 14 | 12 | 19 | 7 | 3 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| clist | 2 | V4 | 7/8 | 0/4 | 28 | 25 | 37 | 16 | 2 |
| cobol | 2 | V4 | 10/10 | 0/4 | 41 | 37 | 54 | 24 | 3 |
| cpp | 1 | V4 | 8/10 | 1/4 | 14 | 14 | 20 | 8 | 5 |
| crystal | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| csharp | 1 | V4 | 7/10 | 0/4 | 13 | 14 | 19 | 8 | 3 |
| css | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| dart | 3 | V4~ | 5/9 | 1/4 | 14 | 13 | 19 | 8 | 6 |
| db2_sql | 2 | V4 | 4/9 | 0/4 | 27 | 27 | 38 | 16 | 10 |
| dockerfile | 3 | V4~ | 8/9 | 0/3 | 13 | 12 | 18 | 7 | 2 |
| easytrieve | 2 | V4 | 6/7 | 1/3 | 28 | 22 | 35 | 15 | 0 |
| elixir | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| fortran | 3 | V4~ | 8/8 | 0/4 | 11 | 12 | 15 | 8 | 0 |
| fsharp | 3 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| go | 1 | V4 | 6/10 | 0/4 | 13 | 14 | 19 | 8 | 6 |
| groovy | 3 | V4~ | 6/10 | 1/4 | 14 | 14 | 20 | 8 | 6 |
| haskell | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| hcl | 3 | V4~ | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| hlasm | 2 | V4 | 5/6 | 0/2 | 28 | 22 | 36 | 14 | 0 |
| html | 3 | V4~ | 7/10 | 1/4 | 14 | 14 | 20 | 8 | 7 |
| java | 1 | V4 | 6/10 | 0/4 | 13 | 14 | 19 | 8 | 7 |
| javascript | 1 | V4 | 5/10 | 0/4 | 13 | 14 | 19 | 8 | 8 |
| jcl | 2 | V4 | 7/9 | 0/3 | 41 | 39 | 57 | 23 | 11 |
| julia | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| kotlin | 1 | V4 | 8/10 | 1/4 | 14 | 14 | 20 | 8 | 5 |
| livecode | 3 | V4~ | 5/6 | 0/3 | 14 | 9 | 16 | 7 | 2 |
| lua | 3 | V4~ | 5/7 | 0/2 | 13 | 9 | 16 | 6 | 3 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| matlab | 3 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 1 |
| nim | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| objective-c | 3 | V4~ | 10/10 | 0/2 | 14 | 12 | 20 | 6 | 0 |
| ocaml | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| perl | 3 | V4~ | 5/9 | 1/4 | 14 | 13 | 19 | 8 | 7 |
| php | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| pli | 2 | V4 | 7/8 | 0/2 | 28 | 23 | 37 | 14 | 3 |
| postgresql | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 4 |
| powershell | 3 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 2 |
| python | 1 | V4 | 8/10 | 2/4 | 14 | 14 | 20 | 8 | 6 |
| r | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| rexx | 2 | V4 | 9/10 | 0/4 | 28 | 28 | 40 | 16 | 3 |
| ruby | 1 | V4 | 9/10 | 1/4 | 14 | 14 | 19 | 9 | 3 |
| rust | 1 | V4 | 6/10 | 1/4 | 13 | 14 | 19 | 8 | 8 |
| scala | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| scheme | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| shell | 3 | V4~ | 7/8 | 0/3 | 14 | 11 | 18 | 7 | 4 |
| sqlite | 3 | V4~ | 2/4 | 0/3 | 8 | 7 | 8 | 7 | 3 |
| swift | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| tcl | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| typescript | 3 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 1 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 1 |
| zig | 3 | V4~ | 9/9 | 1/3 | 14 | 12 | 19 | 7 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | clist | cobol | cpp | csharp | db2_sql | easytrieve | go | hlasm | java | javascript | jcl | kotlin | php | pli | python | rexx | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| alloc | . | 1 | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | 1 | . | . | . |
| allocation | . | 1 | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | 1 | . | . | . |
| buffer | 1 | . | . | 1 | 3 | . | . | 3 | . | 3 | 3 | . | 1 | 1 | . | 2 | . | 1 | 3 | 1 |
| builder | . | . | . | . | . | . | . | 1 | . | 1 | . | . | . | . | . | . | . | . | 1 | . |
| bulk | . | 1 | . | . | . | 4 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| cache | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| call | . | . | . | . | . | . | 2 | . | 1 | . | . | . | . | . | . | . | . | . | . | . |
| channel | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . |
| cics | . | . | 2 | . | . | . | . | . | 1 | . | . | . | . | . | 2 | . | . | . | . | . |
| cleanup | 3 | 3 | 2 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | . | 3 | 4 | 2 | 2 | 2 | 4 | 1 | 3 |
| clock | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| console | . | 2 | . | . | . | 2 | 2 | . | 2 | . | . | . | . | . | . | . | 2 | . | . | . |
| control | . | . | 1 | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| database | . | . | 3 | . | 3 | . | 7 | 2 | . | 2 | 2 | 4 | 1 | 1 | 3 | 2 | . | 1 | 2 | . |
| dataset | . | . | . | . | . | . | . | . | . | . | . | 3 | . | . | . | . | . | . | . | . |
| debug | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . | . | . |
| declaration | 2 | . | 1 | 1 | 2 | . | . | 2 | . | 2 | 2 | . | 1 | 1 | 2 | 3 | . | 1 | 2 | 1 |
| declare | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| delete | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| descriptor | 2 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| device | . | . | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . |
| dml | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| dummy | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . |
| exec | . | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . |
| fd | 2 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . |
| file | 9 | 15 | 8 | 12 | 4 | 9 | 9 | 5 | 12 | 5 | 5 | 1 | 7 | 11 | 4 | 5 | 16 | 8 | 5 | 9 |
| filesystem | . | . | . | 1 | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | 1 |
| ftp | . | . | . | . | . | . | . | . | . | . | . | 4 | . | . | . | . | . | . | . | . |
| http | 2 | . | . | . | 2 | 3 | . | 3 | . | 4 | 6 | . | 4 | 3 | . | 5 | . | 4 | 2 | 4 |
| import | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | 1 | . | . | 1 | . |
| include | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| mail | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| memory | 2 | . | . | 2 | . | . | 2 | . | 1 | . | . | . | 2 | 1 | 2 | . | 1 | 1 | . | 2 |
| messaging | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . |
| network | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| orm | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| path | . | . | . | 1 | . | . | . | . | . | . | . | . | 1 | 1 | . | . | . | 1 | . | 1 |
| process | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . |
| query | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| queue | . | . | . | . | . | 3 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| record | . | . | . | . | . | . | . | . | . | . | . | . | . | . | 4 | . | . | . | . | . |
| report | . | . | . | . | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . | . | . |
| socket | 4 | . | . | 5 | 3 | . | . | 4 | 3 | 2 | 4 | . | 2 | 3 | . | 3 | 2 | 4 | 4 | 3 |
| spool | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| stdin | 1 | 1 | 2 | 2 | 1 | . | . | 1 | 1 | 1 | 1 | . | 1 | 1 | 2 | 1 | 1 | 1 | 1 | 1 |
| stream | . | . | . | . | 2 | . | . | 4 | . | 4 | 1 | . | 4 | 1 | 3 | 3 | . | 1 | 5 | 2 |
| string | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| temp | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| temporary | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| terminal | . | 1 | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | 1 | . | . | . |
| time | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| udp | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| unix | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . |
| utility | . | . | . | . | . | . | . | . | . | . | . | 6 | . | . | . | . | . | . | . | . |
| websocket | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-io-first-01` | first | file | fopen file open | counted |
| `c-io-first-02` | first | file | fread binary read | counted |
| `c-io-first-03` | first | file | fwrite binary write | counted |
| `c-io-first-04` | first | file | fgets file line read | counted |
| `c-io-first-05` | first | file | fprintf formatted file write | counted |
| `c-io-first-06` | first | descriptor | POSIX read syscall | counted |
| `c-io-first-07` | first | descriptor | POSIX write syscall | counted |
| `c-io-first-08` | first | socket | socket recv call | counted |
| `c-io-first-09` | first | socket | socket send call | counted |
| `c-io-first-10` | first | http | libcurl perform request | counted |
| `c-io-first-11` | first | cleanup | fclose file close | left alone |
| `c-io-first-12` | first | cleanup | POSIX close descriptor | left alone |
| `c-io-first-13` | first | buffer | snprintf memory buffer | left alone |
| `c-io-first-14` | first | declaration | FILE pointer declaration | left alone |
| `c-io-holdout-01` | holdout | file | fread binary file read | counted |
| `c-io-holdout-02` | holdout | file | fwrite binary file write | counted |
| `c-io-holdout-03` | holdout | stdin | fgets stdin line read | counted |
| `c-io-holdout-04` | holdout | file | fscanf formatted file read | counted |
| `c-io-holdout-05` | holdout | file | fprintf formatted file write | counted |
| `c-io-holdout-06` | holdout | fd | POSIX read file descriptor | counted |
| `c-io-holdout-07` | holdout | fd | POSIX write file descriptor | counted |
| `c-io-holdout-08` | holdout | socket | POSIX recv socket receive | counted |
| `c-io-holdout-09` | holdout | socket | POSIX sendto UDP socket send | counted |
| `c-io-holdout-10` | holdout | http | libcurl HTTP transfer | counted |
| `c-io-holdout-11` | holdout | cleanup | fclose file stream close | left alone |
| `c-io-holdout-12` | holdout | memory | snprintf in-memory buffer formatting | left alone |
| `c-io-holdout-13` | holdout | memory | sscanf in-memory string parsing | left alone |
| `c-io-holdout-14` | holdout | declaration | FILE pointer declaration without IO | left alone |

### clist

| case | set | group | form | status |
|---|---|---|---|---|
| `clist-io-first-01` | first | file | GETFILE sequential file read | counted |
| `clist-io-first-02` | first | file | PUTFILE sequential file write | counted |
| `clist-io-first-03` | first | stdin | READ terminal input | counted |
| `clist-io-first-04` | first | file | IDCAMS REPRO dataset copy | counted |
| `clist-io-first-05` | first | file | IDCAMS EXPORT dataset | counted |
| `clist-io-first-06` | first | file | IDCAMS IMPORT dataset | counted |
| `clist-io-first-07` | first | file | TSO OPUT dataset to UNIX file | counted |
| `clist-io-first-08` | first | file | TSO OGET UNIX file to dataset | counted |
| `clist-io-first-09` | first | network | TSO TRANSMIT dataset send | counted |
| `clist-io-first-10` | first | file | ISPF LMGET member read | counted |
| `clist-io-first-11` | first | console | WRITE terminal message | left alone |
| `clist-io-first-12` | first | cleanup | CLOSFILE file close | left alone |
| `clist-io-first-13` | first | alloc | ALLOCATE dataset allocation | left alone |
| `clist-io-first-14` | first | delete | DELETE dataset removal | left alone |
| `clist-io-holdout-01` | holdout | file | GETFILE statement | counted |
| `clist-io-holdout-02` | holdout | file | PUTFILE statement | counted |
| `clist-io-holdout-03` | holdout | terminal | READ terminal input | counted |
| `clist-io-holdout-04` | holdout | file | TSO OGET command | counted |
| `clist-io-holdout-05` | holdout | file | TSO OPUT command | counted |
| `clist-io-holdout-06` | holdout | file | TSO OCOPY command | counted |
| `clist-io-holdout-07` | holdout | bulk | IDCAMS REPRO command | counted |
| `clist-io-holdout-08` | holdout | file | ISPEXEC LMGET command | counted |
| `clist-io-holdout-09` | holdout | file | ISPEXEC LMPUT command | counted |
| `clist-io-holdout-10` | holdout | cleanup | CLOSFILE statement | left alone |
| `clist-io-holdout-11` | holdout | console | WRITE terminal output | left alone |
| `clist-io-holdout-12` | holdout | allocation | TSO ALLOCATE command | left alone |
| `clist-io-holdout-13` | holdout | cleanup | TSO DELETE dataset | left alone |

### cobol

| case | set | group | form | status |
|---|---|---|---|---|
| `cobol-io-first-01` | first | file | READ file statement | counted |
| `cobol-io-first-02` | first | file | WRITE record statement | counted |
| `cobol-io-first-03` | first | file | REWRITE record statement | counted |
| `cobol-io-first-04` | first | file | DELETE record statement | counted |
| `cobol-io-first-05` | first | stdin | ACCEPT from standard input | counted |
| `cobol-io-first-06` | first | database | EXEC SQL SELECT query | counted |
| `cobol-io-first-07` | first | database | EXEC SQL INSERT statement | counted |
| `cobol-io-first-08` | first | cics | EXEC CICS READ file | counted |
| `cobol-io-first-09` | first | messaging | IBM MQ MQPUT call | counted |
| `cobol-io-first-10` | first | debug | DISPLAY diagnostic output | left alone |
| `cobol-io-first-11` | first | cleanup | CLOSE file statement | left alone |
| `cobol-io-first-12` | first | time | ACCEPT current date | left alone |
| `cobol-io-first-13` | first | declaration | EXEC SQL DECLARE cursor | left alone |
| `cobol-io-holdout-01` | holdout | file | sequential file READ | counted |
| `cobol-io-holdout-02` | holdout | file | indexed file WRITE | counted |
| `cobol-io-holdout-03` | holdout | file | file record REWRITE | counted |
| `cobol-io-holdout-04` | holdout | file | indexed file DELETE | counted |
| `cobol-io-holdout-05` | holdout | stdin | ACCEPT from SYSIN | counted |
| `cobol-io-holdout-06` | holdout | database | embedded SQL SELECT | counted |
| `cobol-io-holdout-07` | holdout | cics | EXEC CICS READ file | counted |
| `cobol-io-holdout-08` | holdout | cleanup | CLOSE file statement | left alone |
| `cobol-io-holdout-09` | holdout | debug | DISPLAY diagnostic output | left alone |
| `cobol-io-holdout-10` | holdout | clock | ACCEPT system date | left alone |
| `cobol-io-holdout-11` | holdout | control | EXEC CICS LINK program | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-io-first-01` | first | file | ifstream open call | counted |
| `cpp-io-first-02` | first | file | std::getline file read | missed |
| `cpp-io-first-03` | first | file | ifstream read call | counted |
| `cpp-io-first-04` | first | file | ofstream write call | counted |
| `cpp-io-first-05` | first | filesystem | std::filesystem copy_file | counted |
| `cpp-io-first-06` | first | file | std::fopen file open | counted |
| `cpp-io-first-07` | first | file | std::fread binary read | counted |
| `cpp-io-first-08` | first | file | std::fwrite binary write | counted |
| `cpp-io-first-09` | first | socket | Boost.Asio socket write | counted |
| `cpp-io-first-10` | first | socket | Boost.Asio socket read | counted |
| `cpp-io-first-11` | first | cleanup | ofstream close call | left alone |
| `cpp-io-first-12` | first | cleanup | Boost.Asio socket close | left alone |
| `cpp-io-first-13` | first | buffer | std::ostringstream memory buffer | left alone |
| `cpp-io-first-14` | first | path | filesystem path build | false hit |
| `cpp-io-holdout-01` | holdout | stdin | std::getline from std::cin | counted |
| `cpp-io-holdout-02` | holdout | stdin | std::cin stream extraction | counted |
| `cpp-io-holdout-03` | holdout | file | ifstream binary read | counted |
| `cpp-io-holdout-04` | holdout | file | ofstream binary write | counted |
| `cpp-io-holdout-05` | holdout | file | istreambuf_iterator file slurp | missed |
| `cpp-io-holdout-06` | holdout | file | ofstream stream insertion | missed |
| `cpp-io-holdout-07` | holdout | file | std::fread binary file read | counted |
| `cpp-io-holdout-08` | holdout | socket | POSIX send on socket | counted |
| `cpp-io-holdout-09` | holdout | socket | Boost.Asio synchronous socket read | counted |
| `cpp-io-holdout-10` | holdout | socket | Boost.Asio synchronous socket write | counted |
| `cpp-io-holdout-11` | holdout | memory | std::ostringstream in-memory formatting | left alone |
| `cpp-io-holdout-12` | holdout | memory | std::istringstream in-memory extraction | left alone |
| `cpp-io-holdout-13` | holdout | cleanup | ofstream close | left alone |
| `cpp-io-holdout-14` | holdout | declaration | filesystem path construction | false hit |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-io-first-01` | first | file | File.ReadAllText file read | counted |
| `csharp-io-first-02` | first | file | File.WriteAllBytesAsync file write | counted |
| `csharp-io-first-03` | first | file | File.OpenRead file handle open | counted |
| `csharp-io-first-04` | first | stream | FileStream ReadAsync call | counted |
| `csharp-io-first-05` | first | http | HttpClient.GetStringAsync request | counted |
| `csharp-io-first-06` | first | socket | Socket.SendAsync network send | counted |
| `csharp-io-first-07` | first | socket | UdpClient.ReceiveAsync receive | counted |
| `csharp-io-first-08` | first | database | DbCommand ExecuteReaderAsync | counted |
| `csharp-io-first-09` | first | database | Dapper QueryAsync SQL query | counted |
| `csharp-io-first-10` | first | cleanup | FileStream Close call | left alone |
| `csharp-io-first-11` | first | buffer | MemoryStream in-memory write | left alone |
| `csharp-io-first-12` | first | buffer | StringBuilder in-memory append | left alone |
| `csharp-io-first-13` | first | declaration | Path.Combine without IO | left alone |
| `csharp-io-holdout-01` | holdout | stdin | Console.ReadLine | missed |
| `csharp-io-holdout-02` | holdout | file | File.ReadAllTextAsync | counted |
| `csharp-io-holdout-03` | holdout | stream | FileStream.WriteAsync | counted |
| `csharp-io-holdout-04` | holdout | http | HttpClient.GetStringAsync | counted |
| `csharp-io-holdout-05` | holdout | socket | Socket.Receive | missed |
| `csharp-io-holdout-06` | holdout | udp | UdpClient.ReceiveAsync | counted |
| `csharp-io-holdout-07` | holdout | websocket | WebSocket.ReceiveAsync | counted |
| `csharp-io-holdout-08` | holdout | database | DbCommand.ExecuteScalarAsync | counted |
| `csharp-io-holdout-09` | holdout | orm | Dapper QueryAsync | counted |
| `csharp-io-holdout-10` | holdout | cache | StackExchange.Redis StringGetAsync | missed |
| `csharp-io-holdout-11` | holdout | cleanup | FileStream.Close | left alone |
| `csharp-io-holdout-12` | holdout | buffer | MemoryStream.Write | left alone |
| `csharp-io-holdout-13` | holdout | string | StringReader.ReadLine | left alone |
| `csharp-io-holdout-14` | holdout | declaration | HttpRequestMessage declaration | left alone |

### db2_sql

| case | set | group | form | status |
|---|---|---|---|---|
| `db2_sql-io-first-01` | first | file | Db2 LOAD utility | counted |
| `db2_sql-io-first-02` | first | file | Db2 UNLOAD utility | counted |
| `db2_sql-io-first-03` | first | file | Db2 EXPORT to file | counted |
| `db2_sql-io-first-04` | first | file | Db2 IMPORT from file | counted |
| `db2_sql-io-first-05` | first | file | EXTERNAL table file write | counted |
| `db2_sql-io-first-06` | first | file | UTL_FILE.GET_LINE file read | counted |
| `db2_sql-io-first-07` | first | file | UTL_FILE.PUT_LINE file write | counted |
| `db2_sql-io-first-08` | first | http | SYSTOOLS.HTTPGETCLOB HTTP GET | counted |
| `db2_sql-io-first-09` | first | queue | DB2MQ.MQSEND MQ message send | counted |
| `db2_sql-io-first-10` | first | mail | UTL_MAIL.SEND email transmit | counted |
| `db2_sql-io-first-11` | first | dml | Ordinary INSERT into table | left alone |
| `db2_sql-io-first-12` | first | console | DBMS_OUTPUT.PUT_LINE console print | left alone |
| `db2_sql-io-first-13` | first | cleanup | UTL_FILE.FCLOSE file close | left alone |
| `db2_sql-io-first-14` | first | declare | DECLARE CURSOR definition | left alone |
| `db2_sql-io-holdout-01` | holdout | bulk | Db2 LOAD utility | counted |
| `db2_sql-io-holdout-02` | holdout | bulk | Db2 UNLOAD utility | counted |
| `db2_sql-io-holdout-03` | holdout | bulk | Db2 EXPORT command | counted |
| `db2_sql-io-holdout-04` | holdout | bulk | Db2 IMPORT command | counted |
| `db2_sql-io-holdout-05` | holdout | file | UTL_FILE.GET_LINE read | counted |
| `db2_sql-io-holdout-06` | holdout | file | UTL_FILE.PUT_LINE write | counted |
| `db2_sql-io-holdout-07` | holdout | http | SYSTOOLS.HTTPGETCLOB fetch | counted |
| `db2_sql-io-holdout-08` | holdout | http | SYSTOOLS.HTTPPOSTCLOB post | counted |
| `db2_sql-io-holdout-09` | holdout | queue | DB2MQ.MQSEND message | counted |
| `db2_sql-io-holdout-10` | holdout | queue | DB2MQ.MQRECEIVE message | counted |
| `db2_sql-io-holdout-11` | holdout | query | SELECT INTO query | left alone |
| `db2_sql-io-holdout-12` | holdout | dml | INSERT table row | left alone |
| `db2_sql-io-holdout-13` | holdout | console | DBMS_OUTPUT.PUT_LINE message | left alone |
| `db2_sql-io-holdout-14` | holdout | cleanup | UTL_FILE.FCLOSE handle | left alone |

### easytrieve

| case | set | group | form | status |
|---|---|---|---|---|
| `easytrieve-io-first-01` | first | file | GET sequential file read | counted |
| `easytrieve-io-first-02` | first | file | PUT sequential file write | counted |
| `easytrieve-io-first-03` | first | file | READ keyed VSAM file read | counted |
| `easytrieve-io-first-04` | first | file | WRITE keyed VSAM update | counted |
| `easytrieve-io-first-05` | first | report | PRINT report output | counted |
| `easytrieve-io-first-06` | first | file | JOB INPUT automatic file read | counted |
| `easytrieve-io-first-07` | first | database | SQL SELECT database read | counted |
| `easytrieve-io-first-08` | first | database | SQL INSERT database write | counted |
| `easytrieve-io-first-09` | first | database | SQL FETCH cursor row read | counted |
| `easytrieve-io-first-10` | first | database | DLI IMS database read | counted |
| `easytrieve-io-first-11` | first | console | DISPLAY console diagnostic output | left alone |
| `easytrieve-io-first-12` | first | cleanup | CLOSE file statement | left alone |
| `easytrieve-io-first-13` | first | memory | SEARCH in-storage table lookup | left alone |
| `easytrieve-io-first-14` | first | call | CALL external subprogram | left alone |
| `easytrieve-io-holdout-01` | holdout | file | GET sequential read | counted |
| `easytrieve-io-holdout-02` | holdout | file | READ keyed file | counted |
| `easytrieve-io-holdout-03` | holdout | file | PUT sequential write | counted |
| `easytrieve-io-holdout-04` | holdout | file | WRITE VSAM update | counted |
| `easytrieve-io-holdout-05` | holdout | report | PRINT report output | counted |
| `easytrieve-io-holdout-06` | holdout | database | Embedded SQL SELECT | counted |
| `easytrieve-io-holdout-07` | holdout | database | Embedded SQL FETCH | counted |
| `easytrieve-io-holdout-08` | holdout | database | Embedded SQL INSERT | counted |
| `easytrieve-io-holdout-09` | holdout | cleanup | CLOSE file statement | left alone |
| `easytrieve-io-holdout-10` | holdout | console | DISPLAY diagnostic output | left alone |
| `easytrieve-io-holdout-11` | holdout | memory | SEARCH in-storage table | left alone |
| `easytrieve-io-holdout-12` | holdout | call | CALL external program | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-io-first-01` | first | file | os.ReadFile whole-file read | counted |
| `go-io-first-02` | first | file | os.WriteFile whole-file write | counted |
| `go-io-first-03` | first | file | os.Open file handle open | counted |
| `go-io-first-04` | first | stream | io.ReadAll stream read | counted |
| `go-io-first-05` | first | stream | io.Copy file transfer | counted |
| `go-io-first-06` | first | http | http.Get HTTP request | counted |
| `go-io-first-07` | first | http | http.Client.Do request | missed |
| `go-io-first-08` | first | socket | net.Conn Write call | missed |
| `go-io-first-09` | first | database | database/sql QueryContext | counted |
| `go-io-first-10` | first | cleanup | deferred file close | left alone |
| `go-io-first-11` | first | buffer | bytes.Buffer in-memory write | left alone |
| `go-io-first-12` | first | buffer | strings.Builder in-memory write | left alone |
| `go-io-first-13` | first | declaration | filepath.Join without IO | left alone |
| `go-io-holdout-01` | holdout | file | os.ReadFile file read | counted |
| `go-io-holdout-02` | holdout | file | os.WriteFile file write | counted |
| `go-io-holdout-03` | holdout | stream | io.ReadAll stream read | counted |
| `go-io-holdout-04` | holdout | stream | io.Copy stream copy | counted |
| `go-io-holdout-05` | holdout | stdin | bufio.Reader ReadString stdin | counted |
| `go-io-holdout-06` | holdout | socket | net.Conn.Read | missed |
| `go-io-holdout-07` | holdout | socket | UDPConn.WriteToUDP | missed |
| `go-io-holdout-08` | holdout | http | http.Get request | counted |
| `go-io-holdout-09` | holdout | database | sql.DB.Exec query | missed |
| `go-io-holdout-10` | holdout | socket | gorilla websocket WriteMessage | missed |
| `go-io-holdout-11` | holdout | cleanup | defer file.Close | left alone |
| `go-io-holdout-12` | holdout | buffer | bytes.Buffer.Write | left alone |
| `go-io-holdout-13` | holdout | builder | strings.Builder.WriteString | left alone |
| `go-io-holdout-14` | holdout | declaration | http.NewRequest declaration | left alone |

### hlasm

| case | set | group | form | status |
|---|---|---|---|---|
| `hlasm-io-first-01` | first | file | QSAM GET macro | counted |
| `hlasm-io-first-02` | first | file | QSAM PUT macro | counted |
| `hlasm-io-first-03` | first | file | QSAM PUTX update macro | counted |
| `hlasm-io-first-04` | first | file | BSAM READ macro | counted |
| `hlasm-io-first-05` | first | file | BSAM WRITE macro | counted |
| `hlasm-io-first-06` | first | device | EXCP channel program I/O | counted |
| `hlasm-io-first-07` | first | stdin | TSO TGET terminal input | counted |
| `hlasm-io-first-08` | first | file | USS BPX1RED file read | counted |
| `hlasm-io-first-09` | first | file | USS BPX1WRT file write | counted |
| `hlasm-io-first-10` | first | socket | EZASMI TCP/IP socket receive | counted |
| `hlasm-io-first-11` | first | console | WTO console message | left alone |
| `hlasm-io-first-12` | first | cleanup | CLOSE dataset macro | left alone |
| `hlasm-io-first-13` | first | memory | MVC memory copy | left alone |
| `hlasm-io-first-14` | first | alloc | DYNALLOC dataset allocation | left alone |
| `hlasm-io-holdout-01` | holdout | file | QSAM GET macro | counted |
| `hlasm-io-holdout-02` | holdout | file | QSAM PUT macro | counted |
| `hlasm-io-holdout-03` | holdout | file | QSAM PUTX update macro | counted |
| `hlasm-io-holdout-04` | holdout | file | BSAM READ macro | counted |
| `hlasm-io-holdout-05` | holdout | file | BSAM WRITE macro | counted |
| `hlasm-io-holdout-06` | holdout | device | EXCP channel I/O macro | counted |
| `hlasm-io-holdout-07` | holdout | terminal | TSO TGET terminal input | counted |
| `hlasm-io-holdout-08` | holdout | socket | EZASMI socket receive | counted |
| `hlasm-io-holdout-09` | holdout | socket | EZASMI socket send | counted |
| `hlasm-io-holdout-10` | holdout | cics | EXEC CICS READ file | counted |
| `hlasm-io-holdout-11` | holdout | cleanup | CLOSE file macro | left alone |
| `hlasm-io-holdout-12` | holdout | console | WTO console message | left alone |
| `hlasm-io-holdout-13` | holdout | allocation | GETMAIN storage allocation | left alone |
| `hlasm-io-holdout-14` | holdout | call | LINK program transfer | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-io-first-01` | first | file | Files.readString file read | counted |
| `java-io-first-02` | first | file | Files.writeString file write | counted |
| `java-io-first-03` | first | file | Files.newBufferedReader file open | counted |
| `java-io-first-04` | first | stream | InputStream read call | missed |
| `java-io-first-05` | first | stream | OutputStream write call | missed |
| `java-io-first-06` | first | http | HttpClient.send HTTP request | counted |
| `java-io-first-07` | first | socket | DatagramSocket receive call | missed |
| `java-io-first-08` | first | database | JDBC PreparedStatement executeQuery | counted |
| `java-io-first-09` | first | http | OkHttp Call execute | counted |
| `java-io-first-10` | first | cleanup | JDBC connection close | left alone |
| `java-io-first-11` | first | buffer | StringBuilder in-memory append | left alone |
| `java-io-first-12` | first | buffer | ByteArrayOutputStream in-memory write | left alone |
| `java-io-first-13` | first | declaration | Path construction without IO | left alone |
| `java-io-holdout-01` | holdout | file | Files.readString file read | counted |
| `java-io-holdout-02` | holdout | file | Files.write file write | counted |
| `java-io-holdout-03` | holdout | stream | BufferedReader.readLine | counted |
| `java-io-holdout-04` | holdout | stream | OutputStream.write | missed |
| `java-io-holdout-05` | holdout | stdin | System.in.read | counted |
| `java-io-holdout-06` | holdout | channel | SocketChannel.read | missed |
| `java-io-holdout-07` | holdout | socket | DatagramSocket.send | missed |
| `java-io-holdout-08` | holdout | http | HttpClient.send request | missed |
| `java-io-holdout-09` | holdout | database | PreparedStatement.executeQuery | counted |
| `java-io-holdout-10` | holdout | http | OkHttp Call.execute | counted |
| `java-io-holdout-11` | holdout | cleanup | Socket.close | left alone |
| `java-io-holdout-12` | holdout | buffer | ByteArrayOutputStream.write | left alone |
| `java-io-holdout-13` | holdout | builder | StringBuilder.append | left alone |
| `java-io-holdout-14` | holdout | declaration | File pathname declaration | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-io-first-01` | first | file | fs.readFileSync file read | counted |
| `javascript-io-first-02` | first | file | fs.promises.writeFile async write | counted |
| `javascript-io-first-03` | first | file | fs.createReadStream file open | counted |
| `javascript-io-first-04` | first | http | fetch HTTP request | counted |
| `javascript-io-first-05` | first | http | Node http.get request | counted |
| `javascript-io-first-06` | first | socket | net.Socket write call | missed |
| `javascript-io-first-07` | first | socket | dgram UDP socket send | missed |
| `javascript-io-first-08` | first | http | axios HTTP get request | counted |
| `javascript-io-first-09` | first | database | pg pool SQL query | missed |
| `javascript-io-first-10` | first | cleanup | file handle close | left alone |
| `javascript-io-first-11` | first | buffer | Buffer in-memory write | left alone |
| `javascript-io-first-12` | first | declaration | URL construction without IO | left alone |
| `javascript-io-first-13` | first | import | CommonJS fs module require | left alone |
| `javascript-io-holdout-01` | holdout | file | fs.readFileSync file read | counted |
| `javascript-io-holdout-02` | holdout | file | fs.writeFile async write | counted |
| `javascript-io-holdout-03` | holdout | stream | WriteStream.write chunk | missed |
| `javascript-io-holdout-04` | holdout | stdin | process.stdin.read | missed |
| `javascript-io-holdout-05` | holdout | http | fetch HTTP request | counted |
| `javascript-io-holdout-06` | holdout | http | XMLHttpRequest.send | counted |
| `javascript-io-holdout-07` | holdout | socket | WebSocket.send message | missed |
| `javascript-io-holdout-08` | holdout | socket | dgram socket UDP send | missed |
| `javascript-io-holdout-09` | holdout | http | axios.get HTTP request | counted |
| `javascript-io-holdout-10` | holdout | database | pg pool.query | missed |
| `javascript-io-holdout-11` | holdout | cleanup | WebSocket.close | left alone |
| `javascript-io-holdout-12` | holdout | buffer | Buffer.write in-memory | left alone |
| `javascript-io-holdout-13` | holdout | declaration | Request object declaration | left alone |
| `javascript-io-holdout-14` | holdout | buffer | TextEncoder.encode in-memory | left alone |

### jcl

| case | set | group | form | status |
|---|---|---|---|---|
| `jcl-io-first-01` | first | dataset | DD existing dataset allocation | counted |
| `jcl-io-first-02` | first | dataset | DD new dataset allocation | counted |
| `jcl-io-first-03` | first | file | DD UNIX path allocation | counted |
| `jcl-io-first-04` | first | utility | IDCAMS REPRO control statement | counted |
| `jcl-io-first-05` | first | utility | IDCAMS EXPORT control statement | counted |
| `jcl-io-first-06` | first | utility | IDCAMS IMPORT control statement | counted |
| `jcl-io-first-07` | first | ftp | FTP GET control statement | counted |
| `jcl-io-first-08` | first | ftp | FTP PUT control statement | counted |
| `jcl-io-first-09` | first | database | Db2 LOAD control statement | counted |
| `jcl-io-first-10` | first | database | Db2 UNLOAD control statement | counted |
| `jcl-io-first-11` | first | dummy | DD DUMMY null allocation | left alone |
| `jcl-io-first-12` | first | temporary | DD temporary dataset allocation | left alone |
| `jcl-io-first-13` | first | exec | EXEC program invocation | left alone |
| `jcl-io-first-14` | first | include | INCLUDE JCL member | left alone |
| `jcl-io-holdout-01` | holdout | dataset | cataloged dataset DD | counted |
| `jcl-io-holdout-02` | holdout | unix | UNIX file PATH DD | counted |
| `jcl-io-holdout-03` | holdout | spool | SYSOUT printer spool DD | counted |
| `jcl-io-holdout-04` | holdout | utility | IDCAMS REPRO control statement | counted |
| `jcl-io-holdout-05` | holdout | utility | IDCAMS EXPORT control statement | counted |
| `jcl-io-holdout-06` | holdout | utility | IDCAMS IMPORT control statement | counted |
| `jcl-io-holdout-07` | holdout | ftp | FTP GET control statement | counted |
| `jcl-io-holdout-08` | holdout | ftp | FTP PUT control statement | counted |
| `jcl-io-holdout-09` | holdout | database | Db2 LOAD utility statement | counted |
| `jcl-io-holdout-10` | holdout | database | Db2 UNLOAD utility statement | counted |
| `jcl-io-holdout-11` | holdout | dummy | DUMMY DD allocation | left alone |
| `jcl-io-holdout-12` | holdout | temp | temporary dataset DD | left alone |
| `jcl-io-holdout-13` | holdout | exec | EXEC program invocation | left alone |
| `jcl-io-holdout-14` | holdout | control | non-utility in-stream payload | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-io-first-01` | first | file | Kotlin File readText | counted |
| `kotlin-io-first-02` | first | file | Kotlin File writeText | counted |
| `kotlin-io-first-03` | first | file | NIO Files readAllBytes | counted |
| `kotlin-io-first-04` | first | filesystem | NIO Files copy | counted |
| `kotlin-io-first-05` | first | stream | BufferedReader readLine | counted |
| `kotlin-io-first-06` | first | stream | OutputStream write | missed |
| `kotlin-io-first-07` | first | socket | JDK Socket connect | counted |
| `kotlin-io-first-08` | first | http | JDK HttpClient send | counted |
| `kotlin-io-first-09` | first | database | JDBC executeQuery | counted |
| `kotlin-io-first-10` | first | http | OkHttp call execute | counted |
| `kotlin-io-first-11` | first | cleanup | OutputStream close call | left alone |
| `kotlin-io-first-12` | first | cleanup | Connection close call | left alone |
| `kotlin-io-first-13` | first | buffer | StringBuilder memory append | left alone |
| `kotlin-io-first-14` | first | path | File path instantiation | false hit |
| `kotlin-io-holdout-01` | holdout | file | File.readText file read | counted |
| `kotlin-io-holdout-02` | holdout | file | File.writeText file write | counted |
| `kotlin-io-holdout-03` | holdout | stdin | readln standard input read | counted |
| `kotlin-io-holdout-04` | holdout | file | Files.readAllBytes NIO read | counted |
| `kotlin-io-holdout-05` | holdout | file | Files.write NIO write | counted |
| `kotlin-io-holdout-06` | holdout | stream | BufferedReader.readLine stream read | counted |
| `kotlin-io-holdout-07` | holdout | stream | OutputStream.write stream write | missed |
| `kotlin-io-holdout-08` | holdout | socket | DatagramSocket.receive UDP packet | missed |
| `kotlin-io-holdout-09` | holdout | http | HttpClient.send HTTP request | counted |
| `kotlin-io-holdout-10` | holdout | http | OkHttp Call.execute request | counted |
| `kotlin-io-holdout-11` | holdout | memory | StringBuilder in-memory append | left alone |
| `kotlin-io-holdout-12` | holdout | memory | ByteArrayOutputStream in-memory write | left alone |
| `kotlin-io-holdout-13` | holdout | cleanup | BufferedReader.close resource close | left alone |
| `kotlin-io-holdout-14` | holdout | declaration | File path handle declaration | false hit |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-io-first-01` | first | file | file_get_contents read | counted |
| `php-io-first-02` | first | file | file_put_contents write | counted |
| `php-io-first-03` | first | file | fopen file handle | counted |
| `php-io-first-04` | first | file | fread stream read | counted |
| `php-io-first-05` | first | file | fwrite stream write | counted |
| `php-io-first-06` | first | file | fgetcsv CSV row read | counted |
| `php-io-first-07` | first | http | curl_exec HTTP request | counted |
| `php-io-first-08` | first | socket | socket_recv socket read | counted |
| `php-io-first-09` | first | socket | stream_socket_client connect | counted |
| `php-io-first-10` | first | database | PDO query execution | counted |
| `php-io-first-11` | first | cleanup | fclose file close | left alone |
| `php-io-first-12` | first | cleanup | curl_close handle close | left alone |
| `php-io-first-13` | first | buffer | json_encode memory serialize | left alone |
| `php-io-first-14` | first | path | path string concatenation | left alone |
| `php-io-holdout-01` | holdout | file | file_get_contents file read | counted |
| `php-io-holdout-02` | holdout | file | file_put_contents file write | counted |
| `php-io-holdout-03` | holdout | file | fread stream chunk read | counted |
| `php-io-holdout-04` | holdout | file | fwrite stream write | counted |
| `php-io-holdout-05` | holdout | stdin | fgets from STDIN | counted |
| `php-io-holdout-06` | holdout | file | fgetcsv CSV row read | counted |
| `php-io-holdout-07` | holdout | stream | stream_get_contents stream read | counted |
| `php-io-holdout-08` | holdout | socket | socket_recv socket read | counted |
| `php-io-holdout-09` | holdout | http | curl_exec HTTP request | counted |
| `php-io-holdout-10` | holdout | http | Guzzle HTTP client request | missed |
| `php-io-holdout-11` | holdout | cleanup | fclose file handle close | left alone |
| `php-io-holdout-12` | holdout | cleanup | socket_close connection close | left alone |
| `php-io-holdout-13` | holdout | memory | sprintf in-memory string format | left alone |
| `php-io-holdout-14` | holdout | declaration | SplFileInfo object construction | left alone |

### pli

| case | set | group | form | status |
|---|---|---|---|---|
| `pli-io-first-01` | first | record | READ FILE record input | counted |
| `pli-io-first-02` | first | record | WRITE FILE record output | counted |
| `pli-io-first-03` | first | record | REWRITE FILE record update | counted |
| `pli-io-first-04` | first | record | DELETE FILE record deletion | counted |
| `pli-io-first-05` | first | stdin | GET LIST standard input | counted |
| `pli-io-first-06` | first | stream | PUT FILE stream output | counted |
| `pli-io-first-07` | first | database | EXEC SQL SELECT query | counted |
| `pli-io-first-08` | first | database | EXEC SQL INSERT statement | counted |
| `pli-io-first-09` | first | cics | EXEC CICS READ file | counted |
| `pli-io-first-10` | first | messaging | IBM MQ MQGET call | counted |
| `pli-io-first-11` | first | debug | PUT SKIP LIST diagnostic output | left alone |
| `pli-io-first-12` | first | cleanup | CLOSE FILE statement | left alone |
| `pli-io-first-13` | first | memory | PUT STRING memory formatting | left alone |
| `pli-io-first-14` | first | declaration | DECLARE FILE statement | left alone |
| `pli-io-holdout-01` | holdout | file | keyed record READ | counted |
| `pli-io-holdout-02` | holdout | file | keyed record WRITE | counted |
| `pli-io-holdout-03` | holdout | file | record REWRITE | counted |
| `pli-io-holdout-04` | holdout | file | keyed record DELETE | counted |
| `pli-io-holdout-05` | holdout | stream | edit-directed file GET | counted |
| `pli-io-holdout-06` | holdout | stream | edit-directed file PUT | counted |
| `pli-io-holdout-07` | holdout | stdin | list-directed SYSIN GET | counted |
| `pli-io-holdout-08` | holdout | database | embedded SQL SELECT | counted |
| `pli-io-holdout-09` | holdout | cics | EXEC CICS READ file | counted |
| `pli-io-holdout-10` | holdout | cleanup | CLOSE file statement | left alone |
| `pli-io-holdout-11` | holdout | debug | DISPLAY console message | left alone |
| `pli-io-holdout-12` | holdout | memory | in-memory PUT STRING | left alone |
| `pli-io-holdout-13` | holdout | declaration | FILE declaration | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-io-first-01` | first | file | builtin open file handle | counted |
| `python-io-first-02` | first | file | Path.read_text file read | counted |
| `python-io-first-03` | first | file | Path.write_bytes file write | counted |
| `python-io-first-04` | first | stream | file object read call | counted |
| `python-io-first-05` | first | stream | file object write call | counted |
| `python-io-first-06` | first | http | urllib urlopen request | counted |
| `python-io-first-07` | first | socket | socket recv call | counted |
| `python-io-first-08` | first | database | DB-API cursor execute | missed |
| `python-io-first-09` | first | http | requests POST call | counted |
| `python-io-first-10` | first | http | httpx GET call | counted |
| `python-io-first-11` | first | cleanup | file handle close | left alone |
| `python-io-first-12` | first | buffer | StringIO in-memory write | false hit |
| `python-io-first-13` | first | declaration | Path construction without IO | left alone |
| `python-io-first-14` | first | import | socket module import | left alone |
| `python-io-holdout-01` | holdout | file | Path.read_text file read | counted |
| `python-io-holdout-02` | holdout | file | file handle write | counted |
| `python-io-holdout-03` | holdout | fd | os.read descriptor read | counted |
| `python-io-holdout-04` | holdout | stdin | sys.stdin.readline read | counted |
| `python-io-holdout-05` | holdout | socket | socket.recv TCP read | counted |
| `python-io-holdout-06` | holdout | socket | socket.sendto UDP send | counted |
| `python-io-holdout-07` | holdout | http | urllib.request.urlopen request | counted |
| `python-io-holdout-08` | holdout | stream | json.dump stream write | missed |
| `python-io-holdout-09` | holdout | database | sqlite3 cursor.execute | missed |
| `python-io-holdout-10` | holdout | http | requests.post HTTP request | counted |
| `python-io-holdout-11` | holdout | cleanup | file handle close | left alone |
| `python-io-holdout-12` | holdout | buffer | io.BytesIO in-memory write | false hit |
| `python-io-holdout-13` | holdout | declaration | Path object construction | left alone |
| `python-io-holdout-14` | holdout | declaration | urllib Request declaration | false hit |

### rexx

| case | set | group | form | status |
|---|---|---|---|---|
| `rexx-io-first-01` | first | file | TSO EXECIO DISKR file read | counted |
| `rexx-io-first-02` | first | file | TSO EXECIO DISKW file write | counted |
| `rexx-io-first-03` | first | file | LINEIN stream line read | counted |
| `rexx-io-first-04` | first | file | LINEOUT stream line write | counted |
| `rexx-io-first-05` | first | file | CHARIN binary stream read | counted |
| `rexx-io-first-06` | first | file | CHAROUT binary stream write | counted |
| `rexx-io-first-07` | first | stdin | PARSE EXTERNAL terminal input | counted |
| `rexx-io-first-08` | first | file | SYSCALL read file descriptor | counted |
| `rexx-io-first-09` | first | file | ISPF LMGET member read | counted |
| `rexx-io-first-10` | first | socket | RXSOCKET RECV socket read | counted |
| `rexx-io-first-11` | first | console | SAY console output | left alone |
| `rexx-io-first-12` | first | cleanup | STREAM CLOSE file close | left alone |
| `rexx-io-first-13` | first | alloc | TSO ALLOC dataset allocation | left alone |
| `rexx-io-first-14` | first | delete | TSO DELETE dataset removal | left alone |
| `rexx-io-holdout-01` | holdout | file | TSO EXECIO DISKR | counted |
| `rexx-io-holdout-02` | holdout | file | TSO EXECIO DISKW | counted |
| `rexx-io-holdout-03` | holdout | file | LINEIN stream read | counted |
| `rexx-io-holdout-04` | holdout | file | LINEOUT stream write | counted |
| `rexx-io-holdout-05` | holdout | file | CHARIN byte read | counted |
| `rexx-io-holdout-06` | holdout | file | CHAROUT byte write | counted |
| `rexx-io-holdout-07` | holdout | terminal | PARSE EXTERNAL stdin read | counted |
| `rexx-io-holdout-08` | holdout | file | SYSCALL UNIX file read | counted |
| `rexx-io-holdout-09` | holdout | file | ISPF LMGET record read | counted |
| `rexx-io-holdout-10` | holdout | socket | REXX SOCKET receive | counted |
| `rexx-io-holdout-11` | holdout | console | SAY console output | left alone |
| `rexx-io-holdout-12` | holdout | cleanup | STREAM CLOSE call | false hit |
| `rexx-io-holdout-13` | holdout | allocation | TSO ALLOC dataset | left alone |
| `rexx-io-holdout-14` | holdout | memory | PARSE VAR in-memory parse | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-io-first-01` | first | file | File.read full file | counted |
| `ruby-io-first-02` | first | file | File.write full file | counted |
| `ruby-io-first-03` | first | file | File.open handle | counted |
| `ruby-io-first-04` | first | file | IO gets line read | counted |
| `ruby-io-first-05` | first | file | IO write byte write | counted |
| `ruby-io-first-06` | first | socket | TCPSocket open connection | counted |
| `ruby-io-first-07` | first | socket | Socket recv read | counted |
| `ruby-io-first-08` | first | http | Net::HTTP get_response request | counted |
| `ruby-io-first-09` | first | process | Open3 capture3 subprocess | left alone (ruled: io contract C2 (#2841, docs/io_rule_contract.md): executing a command is high_risk_execution's, not io) |
| `ruby-io-first-10` | first | database | PG exec_params query | counted |
| `ruby-io-first-11` | first | cleanup | File close call | left alone |
| `ruby-io-first-12` | first | cleanup | Socket close call | left alone |
| `ruby-io-first-13` | first | buffer | StringIO in-memory write | false hit |
| `ruby-io-first-14` | first | path | File.join path build | left alone |
| `ruby-io-holdout-01` | holdout | file | File.read whole file | counted |
| `ruby-io-holdout-02` | holdout | file | File.write string to file | counted |
| `ruby-io-holdout-03` | holdout | file | IO.binread binary file slice | counted |
| `ruby-io-holdout-04` | holdout | stdin | $stdin.gets line read | counted |
| `ruby-io-holdout-05` | holdout | stream | IO#read chunk from stream | counted |
| `ruby-io-holdout-06` | holdout | socket | Socket#recv network receive | counted |
| `ruby-io-holdout-07` | holdout | socket | Socket#send network transmit | missed |
| `ruby-io-holdout-08` | holdout | http | Net::HTTP.get request | counted |
| `ruby-io-holdout-09` | holdout | http | Faraday HTTP GET request | counted |
| `ruby-io-holdout-10` | holdout | http | HTTParty HTTP POST request | counted |
| `ruby-io-holdout-11` | holdout | cleanup | File#close stream close | left alone |
| `ruby-io-holdout-12` | holdout | cleanup | Socket#close connection close | left alone |
| `ruby-io-holdout-13` | holdout | memory | StringIO in-memory buffer write | false hit |
| `ruby-io-holdout-14` | holdout | declaration | URI.parse declaration without request | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-io-first-01` | first | file | std::fs::read_to_string file read | counted |
| `rust-io-first-02` | first | file | std::fs::write file write | counted |
| `rust-io-first-03` | first | file | File::open handle open | counted |
| `rust-io-first-04` | first | stream | BufRead read_line call | missed |
| `rust-io-first-05` | first | stream | Write::write_all to file | missed |
| `rust-io-first-06` | first | socket | TcpStream read call | missed |
| `rust-io-first-07` | first | socket | UdpSocket send_to call | counted |
| `rust-io-first-08` | first | http | reqwest HTTP get call | counted |
| `rust-io-first-09` | first | database | sqlx query fetch_one | counted |
| `rust-io-first-10` | first | buffer | Cursor in-memory write | left alone |
| `rust-io-first-11` | first | buffer | std::fmt::write to String | left alone |
| `rust-io-first-12` | first | declaration | PathBuf construction without IO | left alone |
| `rust-io-first-13` | first | import | std::fs::File use import | left alone |
| `rust-io-holdout-01` | holdout | file | std::fs::read_to_string | counted |
| `rust-io-holdout-02` | holdout | file | std::fs::write | counted |
| `rust-io-holdout-03` | holdout | stream | BufRead::read_line | missed |
| `rust-io-holdout-04` | holdout | stream | Write::write_all | missed |
| `rust-io-holdout-05` | holdout | stdin | std::io::stdin read_line | counted |
| `rust-io-holdout-06` | holdout | stream | std::io::copy | counted |
| `rust-io-holdout-07` | holdout | socket | TcpStream::read | missed |
| `rust-io-holdout-08` | holdout | socket | UdpSocket::send_to | counted |
| `rust-io-holdout-09` | holdout | http | reqwest::blocking::get | counted |
| `rust-io-holdout-10` | holdout | database | rusqlite Connection::execute | missed |
| `rust-io-holdout-11` | holdout | buffer | io::Cursor in-memory write | false hit |
| `rust-io-holdout-12` | holdout | builder | fmt::Write String builder | left alone |
| `rust-io-holdout-13` | holdout | declaration | Path::join declaration | left alone |
| `rust-io-holdout-14` | holdout | cleanup | drop socket handle | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-io-first-01` | first | file | Data contentsOf file read | counted |
| `swift-io-first-02` | first | file | Data write file write | counted |
| `swift-io-first-03` | first | file | String contentsOf text read | counted |
| `swift-io-first-04` | first | file | FileHandle open for reading | counted |
| `swift-io-first-05` | first | file | FileHandle read chunk | counted |
| `swift-io-first-06` | first | file | FileHandle write bytes | counted |
| `swift-io-first-07` | first | filesystem | FileManager copyItem | counted |
| `swift-io-first-08` | first | http | URLSession async data fetch | counted |
| `swift-io-first-09` | first | socket | NWConnection socket send | counted |
| `swift-io-first-10` | first | http | Alamofire HTTP request | counted |
| `swift-io-first-11` | first | cleanup | FileHandle close call | left alone |
| `swift-io-first-12` | first | cleanup | InputStream close call | left alone |
| `swift-io-first-13` | first | buffer | Data in-memory append | left alone |
| `swift-io-first-14` | first | path | URL path construction | left alone |
| `swift-io-holdout-01` | holdout | stdin | readLine stdin line read | counted |
| `swift-io-holdout-02` | holdout | file | String(contentsOf:) file read | counted |
| `swift-io-holdout-03` | holdout | file | Data.write(to:) binary file write | counted |
| `swift-io-holdout-04` | holdout | file | FileManager.contents(atPath:) read | counted |
| `swift-io-holdout-05` | holdout | stream | FileHandle.read stream chunk read | counted |
| `swift-io-holdout-06` | holdout | stream | FileHandle.write stream write | counted |
| `swift-io-holdout-07` | holdout | http | URLSession.data(from:) HTTP fetch | counted |
| `swift-io-holdout-08` | holdout | socket | NWConnection.send socket write | counted |
| `swift-io-holdout-09` | holdout | socket | NWConnection.receive socket read | counted |
| `swift-io-holdout-10` | holdout | http | Alamofire AF.request HTTP fetch | counted |
| `swift-io-holdout-11` | holdout | cleanup | FileHandle.close file close | left alone |
| `swift-io-holdout-12` | holdout | memory | Data in-memory byte append | left alone |
| `swift-io-holdout-13` | holdout | memory | JSONEncoder in-memory encoding | left alone |
| `swift-io-holdout-14` | holdout | declaration | URLRequest declaration without send | left alone |


1,147 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/io.json`.
