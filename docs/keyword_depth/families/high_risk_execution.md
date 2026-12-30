<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `high_risk_execution`

Child issue #12189 (epic #12170). Contract status `stated`; doc `docs/high_risk_execution_rule_contract.md`.

> A SITE THAT HANDS CONTROL OUT OF THE PROGRAM'S OWN SEMANTICS -- it ends or halts the process, runs text or another program as code, loads or rewrites executable code at run time, destroys a whole store the program does not own, or steps outside the runtime's protections -- in the primitive's own invocation or statement form.

Owner rulings:

- 2026-12-29 (#12170): an abend (EXEC CICS ABEND, CALL 'CEE3ABD') ends the task or process and is a site, beside panics_and_aborts; this overturns #2485.
- 2026-12-29 (#12170): a shell `exit` is a site; so are a recursive tree delete (rm -rf, shutil.rmtree, os.RemoveAll) and setting a setuid or setgid bit (chmod u+s), in every language.

Group taxonomy: fixed 2026-12-28 by churn worker for #12189.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 97/115 (84%) | 54/115 (46%) | #12178 |
| 2026-12-28 | hidden | gemini-4-neon-high | 57/58 (98%) | 46/58 (79%) | #12440 |
| 2026-12-29 | hidden | gemini-4-neon-high | 49/50 (98%) | 48/50 (96%) | #12495 |
| 2026-12-29 | hidden | claude-opus | 9/17 (52%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 239/344 (69%) | 120/344 (34%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| ada | 3 | V4~ | 4/7 | 0/3 | 10 | 10 | 13 | 7 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 2/6 | 0/4 | 9 | 10 | 11 | 8 | 6 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 39 | 17 | 0 |
| clist | 2 | V4~ | 5/9 | 0/4 | 11 | 13 | 16 | 8 | 6 |
| cobol | 2 | V4~ | 5/9 | 0/3 | 27 | 23 | 35 | 15 | 12 |
| cpp | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 39 | 17 | 0 |
| crystal | 3 | V4~ | 6/6 | 0/2 | 11 | 8 | 13 | 6 | 0 |
| csharp | 1 | V4~ | 10/10 | 0/4 | 28 | 27 | 37 | 18 | 0 |
| css | 3 | V3~ | - | - | 8 | 3 | 4 | 7 | 0 |
| dart | 3 | V4~ | 6/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| db2_sql | 2 | V4~ | 8/10 | 0/3 | 12 | 13 | 18 | 7 | 3 |
| dockerfile | 3 | V4~ | 3/7 | 0/3 | 11 | 10 | 14 | 7 | 5 |
| easytrieve | 2 | V4~ | 4/9 | 0/4 | 10 | 13 | 15 | 8 | 9 |
| elixir | 3 | V4~ | 8/10 | 0/3 | 14 | 13 | 20 | 7 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| fortran | 3 | V4~ | 5/5 | 0/4 | 8 | 9 | 9 | 8 | 0 |
| fsharp | 3 | V4~ | 7/8 | 1/3 | 11 | 11 | 15 | 7 | 1 |
| go | 1 | V4~ | 10/10 | 0/4 | 27 | 28 | 38 | 17 | 0 |
| groovy | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| haskell | 3 | V4~ | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| hcl | 3 | V4~ | 3/4 | 0/4 | 7 | 8 | 7 | 8 | 1 |
| hlasm | 2 | V4~ | 3/9 | 0/4 | 14 | 13 | 19 | 8 | 11 |
| html | 3 | V4~ | 5/7 | 1/4 | 12 | 11 | 15 | 8 | 6 |
| java | 1 | V4~ | 9/10 | 0/4 | 28 | 28 | 39 | 17 | 1 |
| javascript | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 39 | 17 | 0 |
| jcl | 2 | V4~ | 7/10 | 0/4 | 26 | 28 | 38 | 16 | 11 |
| julia | 3 | V4~ | 6/8 | 0/3 | 13 | 11 | 17 | 7 | 1 |
| kotlin | 1 | V4~ | 7/10 | 0/4 | 14 | 14 | 18 | 10 | 0 |
| livecode | 3 | V4~ | 7/8 | 0/3 | 14 | 11 | 18 | 7 | 3 |
| lua | 3 | V4~ | 8/8 | 0/3 | 12 | 11 | 16 | 7 | 1 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 4/9 | 0/4 | 12 | 13 | 17 | 8 | 5 |
| matlab | 3 | V4~ | 5/9 | 0/3 | 14 | 12 | 19 | 7 | 7 |
| nim | 3 | V4~ | 6/6 | 0/3 | 13 | 9 | 15 | 7 | 0 |
| objective-c | 3 | V4~ | 7/9 | 0/3 | 14 | 12 | 19 | 7 | 2 |
| ocaml | 3 | V4~ | 7/8 | 0/3 | 12 | 11 | 16 | 7 | 0 |
| perl | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| php | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 40 | 16 | 0 |
| pli | 2 | V4~ | 4/10 | 0/4 | 14 | 14 | 20 | 8 | 12 |
| postgresql | 3 | V4~ | 9/10 | 0/3 | 13 | 13 | 19 | 7 | 3 |
| powershell | 3 | V4~ | 6/9 | 0/2 | 13 | 11 | 18 | 6 | 3 |
| python | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 39 | 17 | 0 |
| r | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 3 |
| rexx | 2 | V4~ | 5/9 | 0/4 | 13 | 13 | 18 | 8 | 7 |
| ruby | 1 | V4~ | 10/10 | 0/4 | 28 | 28 | 40 | 16 | 0 |
| rust | 1 | V4~ | 8/8 | 0/4 | 26 | 22 | 28 | 20 | 0 |
| scala | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| scheme | 3 | V4~ | 6/7 | 1/3 | 14 | 10 | 17 | 7 | 2 |
| shell | 3 | V4~ | 3/9 | 0/3 | 11 | 12 | 16 | 7 | 7 |
| solidity | 3 | V4~ | 2/4 | 0/3 | 9 | 7 | 9 | 7 | 5 |
| sqlite | 3 | V4~ | 1/5 | 0/4 | 6 | 9 | 7 | 8 | 5 |
| swift | 1 | V4~ | 9/10 | 0/4 | 28 | 28 | 38 | 18 | 0 |
| tcl | 3 | V4~ | 4/9 | 0/4 | 13 | 13 | 18 | 8 | 9 |
| typescript | 3 | V4~ | 8/9 | 1/3 | 13 | 12 | 18 | 7 | 2 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 5/10 | 0/4 | 12 | 14 | 18 | 8 | 6 |
| zig | 3 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 2 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abort | 2 | 2 | . | . | . | . | . | . | . | 2 | . | 2 |
| bundle | . | . | . | . | . | . | . | . | . | . | . | 2 |
| cast | . | 2 | . | . | . | . | . | . | . | . | . | 1 |
| chmod | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | 1 |
| codegen | 1 | 1 | . | . | . | . | . | . | . | . | . | . |
| concurrency | . | 1 | . | . | . | . | . | . | . | . | . | 2 |
| delete | 2 | 3 | . | . | . | . | . | 2 | . | 3 | . | . |
| destroy_store | 3 | 3 | 8 | 8 | 9 | 8 | 4 | 4 | 8 | 4 | 5 | 2 |
| dlopen | 1 | 1 | . | . | . | . | . | . | . | 1 | . | 1 |
| dynload | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | 1 |
| error | . | . | . | . | . | . | . | . | . | . | . | 1 |
| escape_protection | 4 | 3 | 8 | 15 | 8 | 4 | 2 | 2 | 5 | 1 | 15 | 3 |
| eval | . | . | . | . | . | . | . | 2 | . | 2 | . | 1 |
| exception | . | 2 | . | . | . | . | . | 2 | . | . | . | 1 |
| exec | 2 | 2 | . | . | . | . | . | 2 | . | 2 | . | 2 |
| exit | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | 1 |
| ffi | . | . | . | . | . | . | . | 2 | . | . | . | . |
| import | . | . | . | . | . | . | . | 2 | . | . | . | . |
| jump | . | . | . | . | . | . | . | 1 | . | . | . | . |
| landing | 2 | . | . | . | . | . | . | . | . | . | . | . |
| load_code | 5 | 4 | 9 | 4 | 9 | 9 | 4 | 2 | 7 | 3 | 4 | 5 |
| logging | . | . | . | . | . | . | . | 1 | . | . | . | . |
| lookup | 2 | . | . | . | . | . | . | . | . | 2 | . | . |
| mprotect | 1 | . | . | . | . | . | . | . | . | . | . | 1 |
| nonlocal | 1 | . | . | . | . | . | . | . | . | . | . | . |
| pipe | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | . |
| popen | 1 | 1 | . | . | . | . | . | 1 | . | . | . | . |
| privilege | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | 1 |
| replace | . | . | . | . | . | . | . | 1 | . | . | . | . |
| rmtree | . | 1 | . | . | . | . | . | . | . | 1 | . | . |
| run_program | 9 | 9 | 6 | 11 | 9 | 6 | 8 | 12 | 13 | 12 | 8 | 5 |
| run_text | . | . | 4 | . | 5 | 13 | 3 | 3 | 7 | 1 | 1 | 2 |
| shell | 2 | 2 | . | . | . | . | . | 3 | . | 3 | . | 1 |
| signal | 1 | . | . | . | . | . | . | 1 | . | . | . | 1 |
| spawn | 2 | 1 | . | . | . | . | . | 1 | . | 2 | . | 2 |
| status | 2 | . | . | . | . | . | . | . | . | 2 | . | 2 |
| subprocess | . | . | . | . | . | . | . | 1 | . | 1 | . | 1 |
| system | . | . | . | . | . | . | . | . | . | 1 | . | . |
| terminate | 8 | 12 | 20 | 17 | 16 | 16 | 7 | 6 | 16 | 8 | 15 | 12 |
| thread | . | 1 | . | . | . | . | . | . | . | . | . | . |
| trap | . | . | . | . | . | . | . | . | . | . | . | 1 |
| unsafe | . | . | . | . | . | . | . | . | . | . | . | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-high_risk_execution-first-01` | first | terminate | exit process termination | counted |
| `c-high_risk_execution-first-02` | first | terminate | abort abnormal halt | counted |
| `c-high_risk_execution-first-03` | first | run_program | system shell command execution | counted |
| `c-high_risk_execution-first-04` | first | run_program | popen piped command execution | counted |
| `c-high_risk_execution-first-05` | first | run_program | execvp process image replacement | counted |
| `c-high_risk_execution-first-06` | first | load_code | dlopen shared library load | counted |
| `c-high_risk_execution-first-07` | first | terminate | _exit immediate kernel termination | counted |
| `c-high_risk_execution-first-08` | first | escape_protection | __asm__ inline assembly | left alone (ruled: #12170, 2026-12-26: `inline_asm`'s) |
| `c-high_risk_execution-first-09` | first | load_code | mprotect executable page transition | counted |
| `c-high_risk_execution-first-10` | first | run_program | posix_spawn subprocess launch | counted |
| `c-high_risk_execution-first-11` | first | terminate | goto label jump | left alone |
| `c-high_risk_execution-first-12` | first | escape_protection | memcpy plain memory copy | left alone |
| `c-high_risk_execution-first-13` | first | destroy_store | remove single file deletion | left alone |
| `c-high_risk_execution-first-14` | first | run_program | pthread_create worker thread | left alone |
| `c-high_risk_execution-holdout-01` | holdout | terminate | exit process call | counted |
| `c-high_risk_execution-holdout-02` | holdout | terminate | abort process call | counted |
| `c-high_risk_execution-holdout-03` | holdout | run_program | system command execution | counted |
| `c-high_risk_execution-holdout-04` | holdout | run_program | popen command pipe | counted |
| `c-high_risk_execution-holdout-05` | holdout | run_program | execvp process replace | counted |
| `c-high_risk_execution-holdout-06` | holdout | load_code | dlopen shared library load | counted |
| `c-high_risk_execution-holdout-07` | holdout | load_code | mprotect PROT_EXEC memory | counted |
| `c-high_risk_execution-holdout-08` | holdout | load_code | mmap PROT_EXEC allocation | counted |
| `c-high_risk_execution-holdout-09` | holdout | destroy_store | libmemcached memcached_flush | counted |
| `c-high_risk_execution-holdout-10` | holdout | escape_protection | raw syscall invocation | counted |
| `c-high_risk_execution-holdout-11` | holdout | terminate | WEXITSTATUS exit code read | left alone |
| `c-high_risk_execution-holdout-12` | holdout | run_program | pthread_create thread start | left alone |
| `c-high_risk_execution-holdout-13` | holdout | destroy_store | unlink single file | left alone |
| `c-high_risk_execution-holdout-14` | holdout | escape_protection | inline assembly block | left alone |
| `c-high_risk_execution-first-15` | first | exit | exit process termination | counted |
| `c-high_risk_execution-first-16` | first | abort | abort abnormal halt | counted |
| `c-high_risk_execution-first-17` | first | shell | system shell command | counted |
| `c-high_risk_execution-first-18` | first | popen | popen shell pipe | counted |
| `c-high_risk_execution-first-19` | first | exec | execvp process replacement | counted |
| `c-high_risk_execution-first-20` | first | spawn | posix_spawn external process | counted |
| `c-high_risk_execution-first-21` | first | dlopen | dlopen shared library load | counted |
| `c-high_risk_execution-first-22` | first | mprotect | mprotect executable memory | counted |
| `c-high_risk_execution-first-23` | first | chmod | chmod setuid bit | counted |
| `c-high_risk_execution-first-24` | first | signal | kill SIGKILL process termination | counted |
| `c-high_risk_execution-first-25` | first | lookup | dlsym symbol lookup | left alone |
| `c-high_risk_execution-first-26` | first | delete | unlink single file | left alone |
| `c-high_risk_execution-first-27` | first | landing | setjmp landing point | left alone |
| `c-high_risk_execution-first-28` | first | status | WEXITSTATUS exit code read | left alone |
| `c-high_risk_execution-holdout-15` | holdout | terminate | process exit | counted |
| `c-high_risk_execution-holdout-16` | holdout | abort | process abort | counted |
| `c-high_risk_execution-holdout-17` | holdout | shell | shell command execution | counted |
| `c-high_risk_execution-holdout-18` | holdout | pipe | piped shell command | counted |
| `c-high_risk_execution-holdout-19` | holdout | exec | process image replacement | counted |
| `c-high_risk_execution-holdout-20` | holdout | spawn | spawn external program | counted |
| `c-high_risk_execution-holdout-21` | holdout | dynload | dynamic shared library load | counted |
| `c-high_risk_execution-holdout-22` | holdout | codegen | executable memory protection | counted |
| `c-high_risk_execution-holdout-23` | holdout | privilege | setuid permission bit | counted |
| `c-high_risk_execution-holdout-24` | holdout | nonlocal | non-local stack jump | counted |
| `c-high_risk_execution-holdout-25` | holdout | landing | setjmp landing point | left alone |
| `c-high_risk_execution-holdout-26` | holdout | lookup | dynamic symbol lookup | left alone |
| `c-high_risk_execution-holdout-27` | holdout | delete | single file deletion | left alone |
| `c-high_risk_execution-holdout-28` | holdout | status | read child exit code | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-high_risk_execution-first-01` | first | terminate | std::exit process termination | counted |
| `cpp-high_risk_execution-first-02` | first | terminate | std::abort abnormal halt | counted |
| `cpp-high_risk_execution-first-03` | first | run_program | std::system shell execution | counted |
| `cpp-high_risk_execution-first-04` | first | load_code | dlopen shared library load | counted |
| `cpp-high_risk_execution-first-05` | first | run_program | popen piped command execution | counted |
| `cpp-high_risk_execution-first-06` | first | run_program | execvp process image replacement | counted |
| `cpp-high_risk_execution-first-07` | first | terminate | std::terminate handler invocation | counted |
| `cpp-high_risk_execution-first-08` | first | escape_protection | inline asm statement | left alone (ruled: #12170, 2026-12-26: `inline_asm`'s) |
| `cpp-high_risk_execution-first-09` | first | load_code | mprotect executable memory transition | counted |
| `cpp-high_risk_execution-first-10` | first | run_program | QProcess::start subprocess launch | counted |
| `cpp-high_risk_execution-first-11` | first | terminate | goto label jump | left alone |
| `cpp-high_risk_execution-first-12` | first | destroy_store | single file deletion | left alone |
| `cpp-high_risk_execution-first-13` | first | run_program | std::thread worker launch | left alone |
| `cpp-high_risk_execution-first-14` | first | terminate | exit code check and exception | left alone |
| `cpp-high_risk_execution-holdout-01` | holdout | terminate | std::exit call | counted |
| `cpp-high_risk_execution-holdout-02` | holdout | terminate | std::abort call | counted |
| `cpp-high_risk_execution-holdout-03` | holdout | terminate | std::terminate call | counted |
| `cpp-high_risk_execution-holdout-04` | holdout | run_program | std::system command execution | counted |
| `cpp-high_risk_execution-holdout-05` | holdout | run_program | popen subprocess pipe | counted |
| `cpp-high_risk_execution-holdout-06` | holdout | run_program | boost::process::system call | counted |
| `cpp-high_risk_execution-holdout-07` | holdout | load_code | dlopen shared library load | counted |
| `cpp-high_risk_execution-holdout-08` | holdout | load_code | mprotect PROT_EXEC memory | counted |
| `cpp-high_risk_execution-holdout-09` | holdout | destroy_store | redis-plus-plus flushdb | counted |
| `cpp-high_risk_execution-holdout-10` | holdout | escape_protection | raw syscall invocation | counted |
| `cpp-high_risk_execution-holdout-11` | holdout | terminate | throw standard exception | left alone |
| `cpp-high_risk_execution-holdout-12` | holdout | run_program | std::thread creation | left alone |
| `cpp-high_risk_execution-holdout-13` | holdout | destroy_store | single file removal | left alone |
| `cpp-high_risk_execution-holdout-14` | holdout | escape_protection | reinterpret_cast raw pointer | left alone |
| `cpp-high_risk_execution-first-15` | first | exit | std::exit process termination | counted |
| `cpp-high_risk_execution-first-16` | first | abort | std::abort abnormal halt | counted |
| `cpp-high_risk_execution-first-17` | first | terminate | std::terminate runtime halt | counted |
| `cpp-high_risk_execution-first-18` | first | shell | std::system shell command | counted |
| `cpp-high_risk_execution-first-19` | first | delete | filesystem remove_all tree delete | counted |
| `cpp-high_risk_execution-first-20` | first | chmod | filesystem permissions setuid | counted |
| `cpp-high_risk_execution-first-21` | first | dlopen | dlopen shared library load | counted |
| `cpp-high_risk_execution-first-22` | first | popen | popen shell pipe | counted |
| `cpp-high_risk_execution-first-23` | first | exec | execv process replacement | counted |
| `cpp-high_risk_execution-first-24` | first | spawn | QProcess::execute external program | counted |
| `cpp-high_risk_execution-first-25` | first | exception | throw runtime exception | left alone |
| `cpp-high_risk_execution-first-26` | first | delete | filesystem remove single file | left alone |
| `cpp-high_risk_execution-first-27` | first | cast | reinterpret_cast raw pointer | left alone |
| `cpp-high_risk_execution-first-28` | first | thread | std::thread spawn and join | left alone |
| `cpp-high_risk_execution-holdout-15` | holdout | terminate | std::exit process termination | counted |
| `cpp-high_risk_execution-holdout-16` | holdout | abort | std::abort process halt | counted |
| `cpp-high_risk_execution-holdout-17` | holdout | terminate | std::terminate handler call | counted |
| `cpp-high_risk_execution-holdout-18` | holdout | shell | shell command execution | counted |
| `cpp-high_risk_execution-holdout-19` | holdout | pipe | piped shell command | counted |
| `cpp-high_risk_execution-holdout-20` | holdout | exec | process image replacement | counted |
| `cpp-high_risk_execution-holdout-21` | holdout | dynload | dynamic shared library load | counted |
| `cpp-high_risk_execution-holdout-22` | holdout | codegen | executable memory protection | counted |
| `cpp-high_risk_execution-holdout-23` | holdout | rmtree | recursive directory tree delete | counted |
| `cpp-high_risk_execution-holdout-24` | holdout | privilege | setuid permission bit | counted |
| `cpp-high_risk_execution-holdout-25` | holdout | exception | throw standard exception | left alone |
| `cpp-high_risk_execution-holdout-26` | holdout | delete | single file deletion | left alone |
| `cpp-high_risk_execution-holdout-27` | holdout | cast | raw pointer cast | left alone |
| `cpp-high_risk_execution-holdout-28` | holdout | concurrency | thread launch and join | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-high_risk_execution-first-01` | first | terminate | Environment.Exit process termination | counted |
| `csharp-high_risk_execution-first-02` | first | run_program | Process.Start external command launch | counted |
| `csharp-high_risk_execution-first-03` | first | load_code | Assembly.LoadFrom dynamic assembly load | counted |
| `csharp-high_risk_execution-first-04` | first | escape_protection | unsafe block raw pointer dereference | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `csharp-high_risk_execution-first-05` | first | terminate | Environment.FailFast immediate abort | counted |
| `csharp-high_risk_execution-first-06` | first | escape_protection | Marshal.ReadInt64 unmanaged memory read | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `csharp-high_risk_execution-first-07` | first | load_code | NativeLibrary.Load native library load | counted |
| `csharp-high_risk_execution-first-08` | first | terminate | Process.Kill process termination | counted |
| `csharp-high_risk_execution-first-09` | first | run_text | CSharpScript.EvaluateAsync script execution | counted |
| `csharp-high_risk_execution-first-10` | first | destroy_store | StackExchange.Redis FlushAllDatabases wipe | counted |
| `csharp-high_risk_execution-first-11` | first | destroy_store | single file deletion | left alone |
| `csharp-high_risk_execution-first-12` | first | terminate | reading process exit code | left alone |
| `csharp-high_risk_execution-first-13` | first | run_program | starting a thread | left alone |
| `csharp-high_risk_execution-first-14` | first | terminate | throwing an ordinary exception | left alone |
| `csharp-high_risk_execution-holdout-01` | holdout | terminate | Environment.Exit process termination | counted |
| `csharp-high_risk_execution-holdout-02` | holdout | terminate | Environment.FailFast immediate halt | counted |
| `csharp-high_risk_execution-holdout-03` | holdout | run_program | Process.Start external process | counted |
| `csharp-high_risk_execution-holdout-04` | holdout | run_text | Roslyn CSharpScript.EvaluateAsync | counted |
| `csharp-high_risk_execution-holdout-05` | holdout | load_code | Assembly.LoadFrom managed assembly load | counted |
| `csharp-high_risk_execution-holdout-06` | holdout | load_code | AssemblyLoadContext.LoadFromStream load | counted |
| `csharp-high_risk_execution-holdout-07` | holdout | load_code | NativeLibrary.Load unmanaged library load | counted |
| `csharp-high_risk_execution-holdout-08` | holdout | escape_protection | Marshal.GetDelegateForFunctionPointer | counted |
| `csharp-high_risk_execution-holdout-09` | holdout | destroy_store | StackExchange.Redis FlushDatabase wipe | counted |
| `csharp-high_risk_execution-holdout-10` | holdout | destroy_store | single file deletion | left alone |
| `csharp-high_risk_execution-holdout-11` | holdout | terminate | reading process exit code | left alone |
| `csharp-high_risk_execution-holdout-12` | holdout | run_program | starting a thread | left alone |
| `csharp-high_risk_execution-holdout-13` | holdout | terminate | throwing an ordinary exception | left alone |
| `csharp-high_risk_execution-first-15` | first | terminate | Environment.Exit process termination | counted |
| `csharp-high_risk_execution-first-16` | first | terminate | Environment.FailFast immediate halt | counted |
| `csharp-high_risk_execution-first-17` | first | terminate | Debugger.Break trap | counted |
| `csharp-high_risk_execution-first-18` | first | run_program | Process.Start external process | counted |
| `csharp-high_risk_execution-first-19` | first | run_text | CSharpScript.EvaluateAsync code eval | counted |
| `csharp-high_risk_execution-first-20` | first | load_code | Assembly.LoadFrom runtime assembly | counted |
| `csharp-high_risk_execution-first-21` | first | load_code | NativeLibrary.Load native library | counted |
| `csharp-high_risk_execution-first-22` | first | destroy_store | Redis FlushAllDatabases wipe cache | counted |
| `csharp-high_risk_execution-first-23` | first | escape_protection | Thread.Abort forced thread stop | counted |
| `csharp-high_risk_execution-first-24` | first | escape_protection | SetUnixFileMode world-writable permissions | counted |
| `csharp-high_risk_execution-first-25` | first | escape_protection | Unsafe.ReadUnaligned memory read | left alone |
| `csharp-high_risk_execution-first-26` | first | terminate | Debug.WriteLine debug output | left alone |
| `csharp-high_risk_execution-first-27` | first | destroy_store | File.Delete single file | left alone |
| `csharp-high_risk_execution-first-28` | first | terminate | throw ordinary exception | left alone |
| `csharp-high_risk_execution-holdout-14` | holdout | terminate | Environment.Exit | counted |
| `csharp-high_risk_execution-holdout-15` | holdout | terminate | Environment.FailFast | counted |
| `csharp-high_risk_execution-holdout-16` | holdout | terminate | Debugger.Break | counted |
| `csharp-high_risk_execution-holdout-17` | holdout | terminate | Process.Kill | counted |
| `csharp-high_risk_execution-holdout-18` | holdout | run_program | Process.Start | counted |
| `csharp-high_risk_execution-holdout-19` | holdout | run_text | CSharpScript.EvaluateAsync | counted |
| `csharp-high_risk_execution-holdout-20` | holdout | load_code | Assembly.LoadFrom | counted |
| `csharp-high_risk_execution-holdout-21` | holdout | load_code | NativeLibrary.Load | counted |
| `csharp-high_risk_execution-holdout-22` | holdout | destroy_store | Redis FlushAllDatabasesAsync | counted |
| `csharp-high_risk_execution-holdout-23` | holdout | escape_protection | Thread.Abort | counted |
| `csharp-high_risk_execution-holdout-24` | holdout | escape_protection | unsafe pointer read | left alone |
| `csharp-high_risk_execution-holdout-25` | holdout | destroy_store | single file deletion | left alone |
| `csharp-high_risk_execution-holdout-26` | holdout | terminate | Debug.WriteLine output | left alone |
| `csharp-high_risk_execution-holdout-27` | holdout | terminate | uninvoked delegate alias | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-high_risk_execution-first-01` | first | terminate | os.Exit process termination | counted |
| `go-high_risk_execution-first-02` | first | terminate | log.Fatalf fatal process exit | counted |
| `go-high_risk_execution-first-03` | first | run_program | exec.Command subprocess execution | counted |
| `go-high_risk_execution-first-04` | first | escape_protection | unsafe.Pointer memory safety escape | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `go-high_risk_execution-first-05` | first | load_code | plugin.Open dynamic shared object load | counted |
| `go-high_risk_execution-first-06` | first | run_program | syscall.Exec process image replacement | counted |
| `go-high_risk_execution-first-07` | first | terminate | syscall.Kill process termination signal | counted |
| `go-high_risk_execution-first-08` | first | escape_protection | syscall.Syscall direct kernel syscall | counted |
| `go-high_risk_execution-first-09` | first | destroy_store | go-redis FlushAll store wipe | counted |
| `go-high_risk_execution-first-10` | first | destroy_store | single file deletion | left alone |
| `go-high_risk_execution-first-11` | first | terminate | reading process exit code | left alone |
| `go-high_risk_execution-first-12` | first | escape_protection | plain slice memory copy | left alone |
| `go-high_risk_execution-first-13` | first | run_program | starting a goroutine | left alone |
| `go-high_risk_execution-holdout-01` | holdout | terminate | os.Exit process termination | counted |
| `go-high_risk_execution-holdout-02` | holdout | terminate | log.Fatal process termination | counted |
| `go-high_risk_execution-holdout-03` | holdout | run_program | exec.Command external execution | counted |
| `go-high_risk_execution-holdout-04` | holdout | run_program | os.StartProcess process spawn | counted |
| `go-high_risk_execution-holdout-05` | holdout | run_program | syscall.Exec image replacement | counted |
| `go-high_risk_execution-holdout-06` | holdout | load_code | plugin.Open shared plugin load | counted |
| `go-high_risk_execution-holdout-07` | holdout | escape_protection | syscall.Syscall raw syscall | counted |
| `go-high_risk_execution-holdout-08` | holdout | escape_protection | syscall.Mprotect executable memory | counted |
| `go-high_risk_execution-holdout-09` | holdout | escape_protection | syscall.Mmap executable page mapping | counted |
| `go-high_risk_execution-holdout-10` | holdout | destroy_store | go-redis FlushAll store wipe | counted |
| `go-high_risk_execution-holdout-11` | holdout | destroy_store | single file deletion | left alone |
| `go-high_risk_execution-holdout-12` | holdout | terminate | reading process exit code | left alone |
| `go-high_risk_execution-holdout-13` | holdout | escape_protection | unsafe.Pointer raw memory reinterpretation | left alone |
| `go-high_risk_execution-holdout-14` | holdout | run_program | type name of process struct | left alone |
| `go-high_risk_execution-first-14` | first | terminate | os.Exit process termination | counted |
| `go-high_risk_execution-first-15` | first | terminate | syscall.Kill process signal | counted |
| `go-high_risk_execution-first-16` | first | terminate | runtime.Breakpoint debugger trap | counted |
| `go-high_risk_execution-first-17` | first | run_program | exec.Command external process | counted |
| `go-high_risk_execution-first-18` | first | run_program | syscall.Exec replace process image | counted |
| `go-high_risk_execution-first-19` | first | load_code | plugin.Open shared object load | counted |
| `go-high_risk_execution-first-20` | first | destroy_store | go-redis FlushAll wipe cache | counted |
| `go-high_risk_execution-first-21` | first | escape_protection | syscall.Syscall raw system call | counted |
| `go-high_risk_execution-first-22` | first | escape_protection | syscall.Mprotect executable memory | counted |
| `go-high_risk_execution-first-23` | first | escape_protection | os.Chmod world-writable mode | counted |
| `go-high_risk_execution-first-24` | first | escape_protection | unsafe.Pointer raw memory cast | left alone |
| `go-high_risk_execution-first-25` | first | terminate | log.Printf log output | left alone |
| `go-high_risk_execution-first-26` | first | destroy_store | os.Remove single file | left alone |
| `go-high_risk_execution-first-27` | first | terminate | uninvoked function alias | left alone |
| `go-high_risk_execution-holdout-15` | holdout | terminate | os.Exit | counted |
| `go-high_risk_execution-holdout-16` | holdout | terminate | log.Fatal | counted |
| `go-high_risk_execution-holdout-17` | holdout | terminate | syscall.Kill | counted |
| `go-high_risk_execution-holdout-18` | holdout | run_program | exec.Command.Output | counted |
| `go-high_risk_execution-holdout-19` | holdout | run_program | syscall.Exec | counted |
| `go-high_risk_execution-holdout-20` | holdout | load_code | plugin.Open | counted |
| `go-high_risk_execution-holdout-21` | holdout | destroy_store | redis FlushAll | counted |
| `go-high_risk_execution-holdout-22` | holdout | escape_protection | syscall.Syscall | counted |
| `go-high_risk_execution-holdout-23` | holdout | escape_protection | syscall.Mmap executable | counted |
| `go-high_risk_execution-holdout-24` | holdout | escape_protection | os.Chmod world-writable | counted |
| `go-high_risk_execution-holdout-25` | holdout | escape_protection | unsafe.Pointer conversion | left alone |
| `go-high_risk_execution-holdout-26` | holdout | destroy_store | single file deletion | left alone |
| `go-high_risk_execution-holdout-27` | holdout | terminate | uninvoked function alias | left alone |
| `go-high_risk_execution-holdout-28` | holdout | terminate | log.Printf output | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-high_risk_execution-first-01` | first | terminate | System.exit JVM termination | counted |
| `java-high_risk_execution-first-02` | first | run_program | ProcessBuilder.start subprocess launch | counted |
| `java-high_risk_execution-first-03` | first | load_code | System.loadLibrary JNI native load | counted |
| `java-high_risk_execution-first-04` | first | load_code | URLClassLoader dynamic JAR class loading | counted |
| `java-high_risk_execution-first-05` | first | run_text | ScriptEngine.eval script text execution | counted |
| `java-high_risk_execution-first-06` | first | terminate | Runtime.halt immediate JVM halt | counted |
| `java-high_risk_execution-first-07` | first | escape_protection | Unsafe.getLong raw memory read | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `java-high_risk_execution-first-08` | first | load_code | Instrumentation.redefineClasses bytecode rewrite | counted |
| `java-high_risk_execution-first-09` | first | terminate | ProcessHandle.destroyForcibly process kill | counted |
| `java-high_risk_execution-first-10` | first | destroy_store | Jedis flushAll store wipe | counted |
| `java-high_risk_execution-first-11` | first | destroy_store | single file deletion | left alone |
| `java-high_risk_execution-first-12` | first | terminate | reading process exit code | left alone |
| `java-high_risk_execution-first-13` | first | run_program | starting a thread | left alone |
| `java-high_risk_execution-first-14` | first | terminate | throwing an ordinary exception | left alone |
| `java-high_risk_execution-holdout-01` | holdout | terminate | System.exit process termination | counted |
| `java-high_risk_execution-holdout-02` | holdout | terminate | Runtime.halt forced JVM halt | counted |
| `java-high_risk_execution-holdout-03` | holdout | run_program | Runtime.exec command execution | counted |
| `java-high_risk_execution-holdout-04` | holdout | run_program | ProcessBuilder.start process spawn | counted |
| `java-high_risk_execution-holdout-05` | holdout | run_text | ScriptEngine.eval script execution | counted |
| `java-high_risk_execution-holdout-06` | holdout | run_text | Spring SpEL expression evaluation | counted |
| `java-high_risk_execution-holdout-07` | holdout | load_code | System.loadLibrary native load | counted |
| `java-high_risk_execution-holdout-08` | holdout | load_code | Instrumentation.redefineClasses bytecode rewrite | counted |
| `java-high_risk_execution-holdout-09` | holdout | escape_protection | FFM Linker.downcallHandle native call | counted |
| `java-high_risk_execution-holdout-10` | holdout | destroy_store | Jedis flushAll store wipe | counted |
| `java-high_risk_execution-holdout-11` | holdout | destroy_store | single file deletion | left alone |
| `java-high_risk_execution-holdout-12` | holdout | terminate | reading process exit code | left alone |
| `java-high_risk_execution-holdout-13` | holdout | run_program | starting a thread | left alone |
| `java-high_risk_execution-holdout-14` | holdout | destroy_store | SQL text in string | left alone |
| `java-high_risk_execution-first-15` | first | terminate | System.exit JVM termination | counted |
| `java-high_risk_execution-first-16` | first | terminate | Runtime.halt abrupt termination | counted |
| `java-high_risk_execution-first-17` | first | run_program | Runtime.exec external process | counted |
| `java-high_risk_execution-first-18` | first | run_program | ProcessBuilder start external process | counted |
| `java-high_risk_execution-first-19` | first | run_text | ScriptEngine.eval script text | counted |
| `java-high_risk_execution-first-20` | first | load_code | System.loadLibrary native library | counted |
| `java-high_risk_execution-first-21` | first | load_code | Lookup.defineClass runtime bytecode | counted |
| `java-high_risk_execution-first-22` | first | destroy_store | Jedis flushAll wipe cache | counted |
| `java-high_risk_execution-first-23` | first | escape_protection | Thread.stop forced thread stop | counted |
| `java-high_risk_execution-first-24` | first | escape_protection | world-writable POSIX file permissions | counted |
| `java-high_risk_execution-first-25` | first | escape_protection | Unsafe raw memory read | left alone |
| `java-high_risk_execution-first-26` | first | terminate | throw ordinary exception | left alone |
| `java-high_risk_execution-first-27` | first | destroy_store | delete single file | left alone |
| `java-high_risk_execution-first-28` | first | terminate | uninvoked method reference | left alone |
| `java-high_risk_execution-holdout-15` | holdout | terminate | System.exit | counted |
| `java-high_risk_execution-holdout-16` | holdout | terminate | Process.destroyForcibly | counted |
| `java-high_risk_execution-holdout-17` | holdout | run_program | ProcessBuilder.start | counted |
| `java-high_risk_execution-holdout-18` | holdout | run_program | Runtime.exec | counted |
| `java-high_risk_execution-holdout-19` | holdout | run_text | ScriptEngine.eval | counted |
| `java-high_risk_execution-holdout-20` | holdout | load_code | System.loadLibrary | counted |
| `java-high_risk_execution-holdout-21` | holdout | load_code | MethodHandles.Lookup.defineClass | counted |
| `java-high_risk_execution-holdout-22` | holdout | destroy_store | Jedis.flushAll | counted |
| `java-high_risk_execution-holdout-23` | holdout | escape_protection | Thread.stop | missed |
| `java-high_risk_execution-holdout-24` | holdout | escape_protection | Files.setPosixFilePermissions world-writable | counted |
| `java-high_risk_execution-holdout-25` | holdout | escape_protection | Unsafe memory read | left alone |
| `java-high_risk_execution-holdout-26` | holdout | destroy_store | single file deletion | left alone |
| `java-high_risk_execution-holdout-27` | holdout | terminate | throwing ordinary exception | left alone |
| `java-high_risk_execution-holdout-28` | holdout | terminate | uninvoked method reference | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-high_risk_execution-first-01` | first | terminate | process.exit termination | counted |
| `javascript-high_risk_execution-first-02` | first | run_text | eval string execution | counted |
| `javascript-high_risk_execution-first-03` | first | run_text | Function constructor code execution | counted |
| `javascript-high_risk_execution-first-04` | first | run_program | child_process.spawn subprocess launch | counted |
| `javascript-high_risk_execution-first-05` | first | run_program | child_process.exec shell command | counted |
| `javascript-high_risk_execution-first-06` | first | load_code | dynamic import module load | left alone (ruled: #12170, 2026-12-26: `import`'s) |
| `javascript-high_risk_execution-first-07` | first | run_text | vm.runInNewContext sandboxed execution | counted |
| `javascript-high_risk_execution-first-08` | first | load_code | WebAssembly.instantiate binary load | counted |
| `javascript-high_risk_execution-first-09` | first | terminate | process.kill signal termination | counted |
| `javascript-high_risk_execution-first-10` | first | destroy_store | redis flushAll store wipe | counted |
| `javascript-high_risk_execution-first-11` | first | destroy_store | single file deletion | left alone |
| `javascript-high_risk_execution-first-12` | first | terminate | reading process exit code | left alone |
| `javascript-high_risk_execution-first-13` | first | terminate | declaring function named exit | left alone |
| `javascript-high_risk_execution-first-14` | first | terminate | throwing an ordinary error | left alone |
| `javascript-high_risk_execution-holdout-01` | holdout | terminate | process.exit termination | counted |
| `javascript-high_risk_execution-holdout-02` | holdout | terminate | process.abort immediate halt | counted |
| `javascript-high_risk_execution-holdout-03` | holdout | run_text | eval code execution | counted |
| `javascript-high_risk_execution-holdout-04` | holdout | run_text | Function constructor code execution | counted |
| `javascript-high_risk_execution-holdout-05` | holdout | run_text | vm.runInNewContext script execution | counted |
| `javascript-high_risk_execution-holdout-06` | holdout | run_program | child_process.exec shell execution | counted |
| `javascript-high_risk_execution-holdout-07` | holdout | run_program | child_process.spawn process spawn | counted |
| `javascript-high_risk_execution-holdout-08` | holdout | load_code | process.dlopen native addon load | counted |
| `javascript-high_risk_execution-holdout-09` | holdout | load_code | WebAssembly.instantiate bytecode load | counted |
| `javascript-high_risk_execution-holdout-10` | holdout | destroy_store | redis flushall store wipe | counted |
| `javascript-high_risk_execution-holdout-11` | holdout | load_code | dynamic module import | left alone |
| `javascript-high_risk_execution-holdout-12` | holdout | destroy_store | single file deletion | left alone |
| `javascript-high_risk_execution-holdout-13` | holdout | terminate | reading process exit code | left alone |
| `javascript-high_risk_execution-holdout-14` | holdout | terminate | declaring function named exit | left alone |
| `javascript-high_risk_execution-first-15` | first | terminate | process.exit termination | counted |
| `javascript-high_risk_execution-first-16` | first | terminate | debugger statement trap | counted |
| `javascript-high_risk_execution-first-17` | first | run_text | eval code string | counted |
| `javascript-high_risk_execution-first-18` | first | run_text | Function constructor code string | counted |
| `javascript-high_risk_execution-first-19` | first | run_program | child_process execSync shell command | counted |
| `javascript-high_risk_execution-first-20` | first | run_text | vm.runInNewContext script execution | counted |
| `javascript-high_risk_execution-first-21` | first | load_code | process.dlopen native addon load | counted |
| `javascript-high_risk_execution-first-22` | first | destroy_store | redis flushAll wipe cache | counted |
| `javascript-high_risk_execution-first-23` | first | escape_protection | fs.chmodSync world-writable mode | counted |
| `javascript-high_risk_execution-first-24` | first | escape_protection | process.setuid privilege change | counted |
| `javascript-high_risk_execution-first-25` | first | load_code | dynamic module import by name | left alone |
| `javascript-high_risk_execution-first-26` | first | run_text | RegExp exec method | left alone |
| `javascript-high_risk_execution-first-27` | first | terminate | console debug log output | left alone |
| `javascript-high_risk_execution-first-28` | first | destroy_store | unlink single file | left alone |
| `javascript-high_risk_execution-holdout-15` | holdout | terminate | debugger statement | counted |
| `javascript-high_risk_execution-holdout-16` | holdout | terminate | process.exit | counted |
| `javascript-high_risk_execution-holdout-17` | holdout | terminate | process.kill | counted |
| `javascript-high_risk_execution-holdout-18` | holdout | run_text | eval | counted |
| `javascript-high_risk_execution-holdout-19` | holdout | run_text | Function constructor | counted |
| `javascript-high_risk_execution-holdout-20` | holdout | run_program | child_process.execSync | counted |
| `javascript-high_risk_execution-holdout-21` | holdout | load_code | WebAssembly.instantiate | counted |
| `javascript-high_risk_execution-holdout-22` | holdout | destroy_store | redis flushAll | counted |
| `javascript-high_risk_execution-holdout-23` | holdout | escape_protection | fs.chmodSync world-writable | counted |
| `javascript-high_risk_execution-holdout-24` | holdout | escape_protection | process.setuid | counted |
| `javascript-high_risk_execution-holdout-25` | holdout | load_code | dynamic module import | left alone |
| `javascript-high_risk_execution-holdout-26` | holdout | run_text | RegExp.prototype.exec | left alone |
| `javascript-high_risk_execution-holdout-27` | holdout | destroy_store | single file deletion | left alone |
| `javascript-high_risk_execution-holdout-28` | holdout | terminate | console.debug output | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-high_risk_execution-first-01` | first | terminate | exitProcess process termination | counted |
| `kotlin-high_risk_execution-first-02` | first | run_program | ProcessBuilder.start subprocess launch | counted |
| `kotlin-high_risk_execution-first-03` | first | run_program | Runtime.exec external command | counted |
| `kotlin-high_risk_execution-first-04` | first | terminate | Runtime.halt immediate JVM halt | counted |
| `kotlin-high_risk_execution-first-05` | first | load_code | System.loadLibrary native load | counted |
| `kotlin-high_risk_execution-first-06` | first | run_text | ScriptEngine.eval script execution | counted |
| `kotlin-high_risk_execution-first-07` | first | load_code | URLClassLoader dynamic bytecode load | counted |
| `kotlin-high_risk_execution-first-08` | first | destroy_store | JDBC DROP DATABASE execution | left alone (ruled: #12170, 2026-12-26: SQL inside a string is text) |
| `kotlin-high_risk_execution-first-09` | first | escape_protection | Unsafe.putLong raw memory write | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `kotlin-high_risk_execution-first-10` | first | run_program | DefaultExecutor.execute command run | counted |
| `kotlin-high_risk_execution-first-11` | first | destroy_store | File.delete single file removal | left alone |
| `kotlin-high_risk_execution-first-12` | first | run_program | Thread.start worker thread | left alone |
| `kotlin-high_risk_execution-first-13` | first | terminate | throw ordinary exception | left alone |
| `kotlin-high_risk_execution-first-14` | first | terminate | reading process exitValue | left alone |
| `kotlin-high_risk_execution-holdout-01` | holdout | terminate | exitProcess call | counted |
| `kotlin-high_risk_execution-holdout-02` | holdout | terminate | Runtime.halt termination | counted |
| `kotlin-high_risk_execution-holdout-03` | holdout | run_text | ScriptEngine.eval call | counted |
| `kotlin-high_risk_execution-holdout-04` | holdout | run_text | GroovyShell.evaluate call | counted |
| `kotlin-high_risk_execution-holdout-05` | holdout | run_program | ProcessBuilder.start call | counted |
| `kotlin-high_risk_execution-holdout-06` | holdout | run_program | Runtime.exec call | counted |
| `kotlin-high_risk_execution-holdout-07` | holdout | load_code | System.loadLibrary JNI load | counted |
| `kotlin-high_risk_execution-holdout-08` | holdout | load_code | SymbolLookup.libraryLookup | counted |
| `kotlin-high_risk_execution-holdout-09` | holdout | escape_protection | Linker.downcallHandle FFM | counted |
| `kotlin-high_risk_execution-holdout-10` | holdout | destroy_store | Jedis.flushAll call | counted |
| `kotlin-high_risk_execution-holdout-11` | holdout | terminate | Process.exitValue read | left alone |
| `kotlin-high_risk_execution-holdout-12` | holdout | run_program | Thread creation and start | left alone |
| `kotlin-high_risk_execution-holdout-13` | holdout | destroy_store | File.delete single file | left alone |
| `kotlin-high_risk_execution-holdout-14` | holdout | run_program | ProcessBuilder type annotation | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-high_risk_execution-first-01` | first | terminate | exit process termination | counted |
| `php-high_risk_execution-first-02` | first | run_text | eval string code execution | counted |
| `php-high_risk_execution-first-03` | first | run_program | exec command execution | counted |
| `php-high_risk_execution-first-04` | first | run_program | shell_exec shell output capture | counted |
| `php-high_risk_execution-first-05` | first | run_program | proc_open subprocess streams | counted |
| `php-high_risk_execution-first-06` | first | run_program | system command execution | counted |
| `php-high_risk_execution-first-07` | first | run_program | popen piped command | counted |
| `php-high_risk_execution-first-08` | first | run_program | backtick shell execution | counted |
| `php-high_risk_execution-first-09` | first | run_program | pcntl_exec process replacement | counted |
| `php-high_risk_execution-first-10` | first | escape_protection | FFI::cdef native C binding | counted |
| `php-high_risk_execution-first-11` | first | destroy_store | unlink single file deletion | left alone |
| `php-high_risk_execution-first-12` | first | terminate | goto label jump | left alone |
| `php-high_risk_execution-first-13` | first | terminate | throw ordinary exception | left alone |
| `php-high_risk_execution-first-14` | first | run_text | var_dump debug output | left alone |
| `php-high_risk_execution-holdout-01` | holdout | terminate | exit language construct | counted |
| `php-high_risk_execution-holdout-02` | holdout | run_text | eval code execution | counted |
| `php-high_risk_execution-holdout-03` | holdout | run_program | exec command call | counted |
| `php-high_risk_execution-holdout-04` | holdout | run_program | proc_open subprocess | counted |
| `php-high_risk_execution-holdout-05` | holdout | run_program | popen process pipe | counted |
| `php-high_risk_execution-holdout-06` | holdout | run_program | pcntl_exec process replace | counted |
| `php-high_risk_execution-holdout-07` | holdout | run_program | backtick shell execution | counted |
| `php-high_risk_execution-holdout-08` | holdout | load_code | dl native extension load | counted |
| `php-high_risk_execution-holdout-09` | holdout | escape_protection | FFI::cdef native binding | counted |
| `php-high_risk_execution-holdout-10` | holdout | destroy_store | Redis::flushDB call | counted |
| `php-high_risk_execution-holdout-11` | holdout | load_code | require_once dynamic import | left alone |
| `php-high_risk_execution-holdout-12` | holdout | destroy_store | unlink single file | left alone |
| `php-high_risk_execution-holdout-13` | holdout | destroy_store | SQL string literal | left alone |
| `php-high_risk_execution-holdout-14` | holdout | terminate | throw RuntimeException | left alone |
| `php-high_risk_execution-first-15` | first | exit | exit process termination | counted |
| `php-high_risk_execution-first-16` | first | eval | eval dynamic code execution | counted |
| `php-high_risk_execution-first-17` | first | shell | backtick shell execution | counted |
| `php-high_risk_execution-first-18` | first | exec | exec external command | counted |
| `php-high_risk_execution-first-19` | first | spawn | proc_open subprocess execution | counted |
| `php-high_risk_execution-first-20` | first | popen | popen shell pipe | counted |
| `php-high_risk_execution-first-21` | first | replace | pcntl_exec process replacement | counted |
| `php-high_risk_execution-first-22` | first | chmod | chmod setuid bit | counted |
| `php-high_risk_execution-first-23` | first | ffi | FFI::cdef shared library load | counted |
| `php-high_risk_execution-first-24` | first | signal | posix_kill SIGKILL termination | counted |
| `php-high_risk_execution-first-25` | first | import | require_once source import | left alone |
| `php-high_risk_execution-first-26` | first | delete | unlink single file | left alone |
| `php-high_risk_execution-first-27` | first | exception | throw runtime exception | left alone |
| `php-high_risk_execution-first-28` | first | logging | debug_print_backtrace stack trace | left alone |
| `php-high_risk_execution-holdout-15` | holdout | terminate | exit script termination | counted |
| `php-high_risk_execution-holdout-16` | holdout | eval | dynamic PHP code evaluation | counted |
| `php-high_risk_execution-holdout-17` | holdout | shell | external command execution | counted |
| `php-high_risk_execution-holdout-18` | holdout | shell | backtick shell execution | counted |
| `php-high_risk_execution-holdout-19` | holdout | subprocess | process spawn with pipes | counted |
| `php-high_risk_execution-holdout-20` | holdout | pipe | piped command execution | counted |
| `php-high_risk_execution-holdout-21` | holdout | exec | process image replacement | counted |
| `php-high_risk_execution-holdout-22` | holdout | dynload | runtime extension load | counted |
| `php-high_risk_execution-holdout-23` | holdout | ffi | native shared library binding | counted |
| `php-high_risk_execution-holdout-24` | holdout | privilege | setuid permission bit | counted |
| `php-high_risk_execution-holdout-25` | holdout | import | require_once file import | left alone |
| `php-high_risk_execution-holdout-26` | holdout | delete | single file deletion | left alone |
| `php-high_risk_execution-holdout-27` | holdout | exception | throw ordinary exception | left alone |
| `php-high_risk_execution-holdout-28` | holdout | jump | local goto jump | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-high_risk_execution-first-01` | first | terminate | sys.exit process termination | counted |
| `python-high_risk_execution-first-02` | first | run_program | subprocess.run command execution | counted |
| `python-high_risk_execution-first-03` | first | load_code | importlib.import_module dynamic load | left alone (ruled: #12170, 2026-12-26: `import`'s) |
| `python-high_risk_execution-first-04` | first | run_text | eval expression execution | counted |
| `python-high_risk_execution-first-05` | first | run_text | exec statement execution | counted |
| `python-high_risk_execution-first-06` | first | run_program | os.system shell execution | counted |
| `python-high_risk_execution-first-07` | first | load_code | ctypes.CDLL native library load | counted |
| `python-high_risk_execution-first-08` | first | terminate | os._exit immediate process halt | counted |
| `python-high_risk_execution-first-09` | first | run_program | os.execvp process replacement | counted |
| `python-high_risk_execution-first-10` | first | destroy_store | redis flushall wipe | counted |
| `python-high_risk_execution-first-11` | first | destroy_store | single file deletion | left alone |
| `python-high_risk_execution-first-12` | first | terminate | reading process exit code | left alone |
| `python-high_risk_execution-first-13` | first | run_program | starting a worker thread | left alone |
| `python-high_risk_execution-first-14` | first | terminate | raising an ordinary exception | left alone |
| `python-high_risk_execution-holdout-01` | holdout | terminate | sys.exit process termination | counted |
| `python-high_risk_execution-holdout-02` | holdout | terminate | os._exit immediate exit | counted |
| `python-high_risk_execution-holdout-03` | holdout | run_text | eval expression execution | counted |
| `python-high_risk_execution-holdout-04` | holdout | run_text | exec statement execution | counted |
| `python-high_risk_execution-holdout-05` | holdout | run_program | subprocess.run command execution | counted |
| `python-high_risk_execution-holdout-06` | holdout | run_program | subprocess.Popen process spawn | counted |
| `python-high_risk_execution-holdout-07` | holdout | run_program | os.system shell execution | counted |
| `python-high_risk_execution-holdout-08` | holdout | load_code | ctypes.CDLL native library load | counted |
| `python-high_risk_execution-holdout-09` | holdout | escape_protection | mmap executable memory mapping | counted |
| `python-high_risk_execution-holdout-10` | holdout | destroy_store | redis flushall store wipe | counted |
| `python-high_risk_execution-holdout-11` | holdout | destroy_store | single file deletion | left alone |
| `python-high_risk_execution-holdout-12` | holdout | terminate | reading process exit code | left alone |
| `python-high_risk_execution-holdout-13` | holdout | run_program | starting a thread | left alone |
| `python-high_risk_execution-holdout-14` | holdout | terminate | declaring function named exit | left alone |
| `python-high_risk_execution-first-15` | first | terminate | sys.exit process termination | counted |
| `python-high_risk_execution-first-16` | first | terminate | os.kill process signal | counted |
| `python-high_risk_execution-first-17` | first | terminate | breakpoint debugger trap | counted |
| `python-high_risk_execution-first-18` | first | run_text | eval code string | counted |
| `python-high_risk_execution-first-19` | first | run_program | subprocess.run external program | counted |
| `python-high_risk_execution-first-20` | first | run_program | os.system shell command | counted |
| `python-high_risk_execution-first-21` | first | load_code | ctypes.CDLL native library load | counted |
| `python-high_risk_execution-first-22` | first | destroy_store | redis flushall wipe cache | counted |
| `python-high_risk_execution-first-23` | first | escape_protection | os.setuid privilege change | counted |
| `python-high_risk_execution-first-24` | first | escape_protection | os.chmod world-writable mode | counted |
| `python-high_risk_execution-first-25` | first | run_program | uninvoked function alias | left alone |
| `python-high_risk_execution-first-26` | first | load_code | dynamic module import by name | left alone |
| `python-high_risk_execution-first-27` | first | destroy_store | delete single file | left alone |
| `python-high_risk_execution-first-28` | first | terminate | raise ordinary exception | left alone |
| `python-high_risk_execution-holdout-15` | holdout | terminate | sys.exit | counted |
| `python-high_risk_execution-holdout-16` | holdout | terminate | os.kill | counted |
| `python-high_risk_execution-holdout-17` | holdout | terminate | breakpoint | counted |
| `python-high_risk_execution-holdout-18` | holdout | run_text | eval | counted |
| `python-high_risk_execution-holdout-19` | holdout | run_text | exec | counted |
| `python-high_risk_execution-holdout-20` | holdout | run_program | subprocess.run | counted |
| `python-high_risk_execution-holdout-21` | holdout | load_code | ctypes.CDLL | counted |
| `python-high_risk_execution-holdout-22` | holdout | destroy_store | redis flushall | counted |
| `python-high_risk_execution-holdout-23` | holdout | escape_protection | os.chmod world-writable | counted |
| `python-high_risk_execution-holdout-24` | holdout | escape_protection | os.setuid | counted |
| `python-high_risk_execution-holdout-25` | holdout | load_code | dynamic module import | left alone |
| `python-high_risk_execution-holdout-26` | holdout | run_program | uninvoked function alias | left alone |
| `python-high_risk_execution-holdout-27` | holdout | destroy_store | single file deletion | left alone |
| `python-high_risk_execution-holdout-28` | holdout | terminate | raising ordinary exception | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-high_risk_execution-first-01` | first | terminate | Kernel#exit process termination | counted |
| `ruby-high_risk_execution-first-02` | first | run_program | Kernel#system external command | counted |
| `ruby-high_risk_execution-first-03` | first | run_program | backtick shell command execution | counted |
| `ruby-high_risk_execution-first-04` | first | run_program | Open3.capture3 subprocess execution | counted |
| `ruby-high_risk_execution-first-05` | first | terminate | Kernel#abort process halt | counted |
| `ruby-high_risk_execution-first-06` | first | run_program | Kernel#exec process replacement | counted |
| `ruby-high_risk_execution-first-07` | first | run_program | Process.spawn child process | counted |
| `ruby-high_risk_execution-first-08` | first | run_program | IO.popen piped subprocess | counted |
| `ruby-high_risk_execution-first-09` | first | load_code | Fiddle.dlopen native library load | counted |
| `ruby-high_risk_execution-first-10` | first | destroy_store | ActiveRecord drop_database call | counted |
| `ruby-high_risk_execution-first-11` | first | destroy_store | File.delete single file removal | left alone |
| `ruby-high_risk_execution-first-12` | first | run_program | Thread.new worker thread | left alone |
| `ruby-high_risk_execution-first-13` | first | terminate | raise ordinary exception | left alone |
| `ruby-high_risk_execution-first-14` | first | terminate | reading process exitstatus | left alone |
| `ruby-high_risk_execution-holdout-01` | holdout | terminate | Kernel#exit call | counted |
| `ruby-high_risk_execution-holdout-02` | holdout | terminate | Kernel#abort call | counted |
| `ruby-high_risk_execution-holdout-03` | holdout | run_program | Kernel#system call | counted |
| `ruby-high_risk_execution-holdout-04` | holdout | run_program | Kernel#exec process replace | counted |
| `ruby-high_risk_execution-holdout-05` | holdout | run_program | Process.spawn subprocess | counted |
| `ruby-high_risk_execution-holdout-06` | holdout | run_program | Open3.capture3 command | counted |
| `ruby-high_risk_execution-holdout-07` | holdout | run_program | backtick shell execution | counted |
| `ruby-high_risk_execution-holdout-08` | holdout | load_code | Fiddle.dlopen library load | counted |
| `ruby-high_risk_execution-holdout-09` | holdout | destroy_store | Redis#flushdb call | counted |
| `ruby-high_risk_execution-holdout-10` | holdout | escape_protection | Kernel.syscall raw syscall | counted |
| `ruby-high_risk_execution-holdout-11` | holdout | run_text | Ruby Kernel#eval | left alone |
| `ruby-high_risk_execution-holdout-12` | holdout | load_code | dynamic require import | left alone |
| `ruby-high_risk_execution-holdout-13` | holdout | terminate | reading exitstatus | left alone |
| `ruby-high_risk_execution-holdout-14` | holdout | destroy_store | File.delete single file | left alone |
| `ruby-high_risk_execution-first-15` | first | exit | exit process termination | counted |
| `ruby-high_risk_execution-first-16` | first | abort | abort process halt | counted |
| `ruby-high_risk_execution-first-17` | first | system | system external command | counted |
| `ruby-high_risk_execution-first-18` | first | shell | backtick shell execution | counted |
| `ruby-high_risk_execution-first-19` | first | exec | exec process replacement | counted |
| `ruby-high_risk_execution-first-20` | first | spawn | Process.spawn external process | counted |
| `ruby-high_risk_execution-first-21` | first | subprocess | Open3.capture3 external command | counted |
| `ruby-high_risk_execution-first-22` | first | delete | FileUtils.rm_rf tree delete | counted |
| `ruby-high_risk_execution-first-23` | first | chmod | FileUtils.chmod setuid bit | counted |
| `ruby-high_risk_execution-first-24` | first | dlopen | Fiddle.dlopen shared library | counted |
| `ruby-high_risk_execution-first-25` | first | eval | Ruby eval dynamic evaluation | left alone |
| `ruby-high_risk_execution-first-26` | first | lookup | const_get class lookup | left alone |
| `ruby-high_risk_execution-first-27` | first | delete | File.delete single file | left alone |
| `ruby-high_risk_execution-first-28` | first | status | exitstatus exit code read | left alone |
| `ruby-high_risk_execution-holdout-15` | holdout | terminate | process exit | counted |
| `ruby-high_risk_execution-holdout-16` | holdout | abort | process abort | counted |
| `ruby-high_risk_execution-holdout-17` | holdout | shell | system command execution | counted |
| `ruby-high_risk_execution-holdout-18` | holdout | shell | backtick shell execution | counted |
| `ruby-high_risk_execution-holdout-19` | holdout | exec | process image replacement | counted |
| `ruby-high_risk_execution-holdout-20` | holdout | spawn | spawn external process | counted |
| `ruby-high_risk_execution-holdout-21` | holdout | pipe | piped command execution | counted |
| `ruby-high_risk_execution-holdout-22` | holdout | dynload | dynamic shared library load | counted |
| `ruby-high_risk_execution-holdout-23` | holdout | rmtree | recursive directory tree delete | counted |
| `ruby-high_risk_execution-holdout-24` | holdout | privilege | setuid permission bit | counted |
| `ruby-high_risk_execution-holdout-25` | holdout | eval | Ruby dynamic eval | left alone |
| `ruby-high_risk_execution-holdout-26` | holdout | lookup | constant lookup by name | left alone |
| `ruby-high_risk_execution-holdout-27` | holdout | delete | single file deletion | left alone |
| `ruby-high_risk_execution-holdout-28` | holdout | status | read process exit code | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-high_risk_execution-first-01` | first | escape_protection | unsafe block raw pointer dereference | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `rust-high_risk_execution-first-02` | first | run_program | std::process::Command external execution | counted |
| `rust-high_risk_execution-first-03` | first | terminate | std::process::exit process termination | counted |
| `rust-high_risk_execution-first-04` | first | escape_protection | std::mem::transmute type reinterpretation | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `rust-high_risk_execution-first-05` | first | escape_protection | std::slice::from_raw_parts raw slice fabrication | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `rust-high_risk_execution-first-06` | first | terminate | std::process::abort abnormal halt | counted |
| `rust-high_risk_execution-first-07` | first | run_program | CommandExt::exec process image replacement | counted |
| `rust-high_risk_execution-first-08` | first | load_code | libloading::Library::new native library load | counted |
| `rust-high_risk_execution-first-09` | first | terminate | libc::kill OS process termination signal | counted |
| `rust-high_risk_execution-first-10` | first | escape_protection | std::hint::unreachable_unchecked UB assertion | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `rust-high_risk_execution-first-11` | first | destroy_store | single file deletion | left alone |
| `rust-high_risk_execution-first-12` | first | terminate | reading process exit code | left alone |
| `rust-high_risk_execution-first-13` | first | run_program | spawning a worker thread | left alone |
| `rust-high_risk_execution-first-14` | first | escape_protection | plain slice memory copy | left alone |
| `rust-high_risk_execution-holdout-01` | holdout | terminate | std::process::exit termination | counted |
| `rust-high_risk_execution-holdout-02` | holdout | terminate | std::process::abort immediate halt | counted |
| `rust-high_risk_execution-holdout-03` | holdout | run_program | std::process::Command execution | counted |
| `rust-high_risk_execution-holdout-04` | holdout | run_program | CommandExt::exec image replacement | counted |
| `rust-high_risk_execution-holdout-05` | holdout | load_code | libloading dynamic library load | counted |
| `rust-high_risk_execution-holdout-06` | holdout | escape_protection | libc::mprotect executable memory | counted |
| `rust-high_risk_execution-holdout-07` | holdout | destroy_store | single file deletion | left alone |
| `rust-high_risk_execution-holdout-08` | holdout | terminate | reading process exit code | left alone |
| `rust-high_risk_execution-holdout-09` | holdout | run_program | starting a thread | left alone |
| `rust-high_risk_execution-holdout-10` | holdout | escape_protection | unsafe raw pointer read | left alone |
| `rust-high_risk_execution-first-15` | first | terminate | std::process::exit termination | counted |
| `rust-high_risk_execution-first-16` | first | terminate | std::process::abort immediate halt | counted |
| `rust-high_risk_execution-first-17` | first | terminate | Child::kill terminate process | counted |
| `rust-high_risk_execution-first-18` | first | run_program | Command::new external process | counted |
| `rust-high_risk_execution-first-19` | first | load_code | libloading Library::new native load | counted |
| `rust-high_risk_execution-first-20` | first | destroy_store | remove_dir_all wipe root directory | counted |
| `rust-high_risk_execution-first-21` | first | escape_protection | set_permissions world-writable mode | counted |
| `rust-high_risk_execution-first-22` | first | escape_protection | libc::syscall raw system call | counted |
| `rust-high_risk_execution-first-23` | first | escape_protection | std::mem::transmute cast | left alone |
| `rust-high_risk_execution-first-24` | first | escape_protection | inline assembly macro | left alone |
| `rust-high_risk_execution-first-25` | first | destroy_store | remove_file single file | left alone |
| `rust-high_risk_execution-first-26` | first | terminate | uninvoked function pointer | left alone |
| `rust-high_risk_execution-holdout-11` | holdout | terminate | std::process::exit | counted |
| `rust-high_risk_execution-holdout-12` | holdout | terminate | std::process::abort | counted |
| `rust-high_risk_execution-holdout-13` | holdout | terminate | Child::kill | counted |
| `rust-high_risk_execution-holdout-14` | holdout | run_program | Command::output | counted |
| `rust-high_risk_execution-holdout-15` | holdout | run_text | CommandExt::exec | counted |
| `rust-high_risk_execution-holdout-16` | holdout | load_code | libloading::Library::new | counted |
| `rust-high_risk_execution-holdout-17` | holdout | escape_protection | Permissions::from_mode world-writable | counted |
| `rust-high_risk_execution-holdout-18` | holdout | escape_protection | libc::mprotect executable | counted |
| `rust-high_risk_execution-holdout-19` | holdout | escape_protection | std::mem::transmute | left alone |
| `rust-high_risk_execution-holdout-20` | holdout | escape_protection | inline assembly | left alone |
| `rust-high_risk_execution-holdout-21` | holdout | destroy_store | single file deletion | left alone |
| `rust-high_risk_execution-holdout-22` | holdout | terminate | uninvoked function reference | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-high_risk_execution-first-01` | first | terminate | fatalError unconditional halt | counted |
| `swift-high_risk_execution-first-02` | first | terminate | exit process termination | counted |
| `swift-high_risk_execution-first-03` | first | run_program | Process.run subprocess launch | counted |
| `swift-high_risk_execution-first-04` | first | terminate | preconditionFailure runtime halt | counted |
| `swift-high_risk_execution-first-05` | first | escape_protection | withUnsafeMutablePointer unsafe access | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `swift-high_risk_execution-first-06` | first | escape_protection | UnsafeMutableRawPointer.allocate raw memory | left alone (ruled: #12170, 2026-12-26: `safety_bypasses`') |
| `swift-high_risk_execution-first-07` | first | load_code | dlopen dynamic library load | counted |
| `swift-high_risk_execution-first-08` | first | load_code | Bundle.load executable bundle load | counted |
| `swift-high_risk_execution-first-09` | first | terminate | abort abnormal termination | counted |
| `swift-high_risk_execution-first-10` | first | run_program | posix_spawn process creation | counted |
| `swift-high_risk_execution-first-11` | first | destroy_store | FileManager.removeItem single file | left alone |
| `swift-high_risk_execution-first-12` | first | terminate | throw ordinary error | left alone |
| `swift-high_risk_execution-first-13` | first | terminate | reading process terminationStatus | left alone |
| `swift-high_risk_execution-first-14` | first | run_text | print debug output | left alone |
| `swift-high_risk_execution-holdout-01` | holdout | terminate | fatalError halt | counted |
| `swift-high_risk_execution-holdout-02` | holdout | terminate | preconditionFailure halt | counted |
| `swift-high_risk_execution-holdout-03` | holdout | terminate | exit process call | counted |
| `swift-high_risk_execution-holdout-04` | holdout | run_text | JSContext.evaluateScript | counted |
| `swift-high_risk_execution-holdout-05` | holdout | run_program | Foundation Process.run | counted |
| `swift-high_risk_execution-holdout-06` | holdout | run_program | posix_spawn subprocess | counted |
| `swift-high_risk_execution-holdout-07` | holdout | run_program | popen command pipe | counted |
| `swift-high_risk_execution-holdout-08` | holdout | load_code | dlopen native library load | counted |
| `swift-high_risk_execution-holdout-09` | holdout | load_code | Bundle.load plugin load | counted |
| `swift-high_risk_execution-holdout-10` | holdout | load_code | mprotect PROT_EXEC memory | counted |
| `swift-high_risk_execution-holdout-11` | holdout | terminate | reading terminationStatus | left alone |
| `swift-high_risk_execution-holdout-12` | holdout | escape_protection | unsafeBitCast raw reinterpret | left alone |
| `swift-high_risk_execution-holdout-13` | holdout | destroy_store | FileManager removeItem | left alone |
| `swift-high_risk_execution-holdout-14` | holdout | terminate | throw ordinary error | left alone |
| `swift-high_risk_execution-first-15` | first | exit | exit process termination | counted |
| `swift-high_risk_execution-first-16` | first | abort | fatalError process halt | counted |
| `swift-high_risk_execution-first-17` | first | spawn | Process.run external program | counted |
| `swift-high_risk_execution-first-18` | first | shell | popen shell pipe | counted |
| `swift-high_risk_execution-first-19` | first | exec | execv process replacement | counted |
| `swift-high_risk_execution-first-20` | first | dlopen | dlopen shared library load | counted |
| `swift-high_risk_execution-first-21` | first | bundle | Bundle.load executable bundle | counted |
| `swift-high_risk_execution-first-22` | first | mprotect | mprotect executable memory | counted |
| `swift-high_risk_execution-first-23` | first | chmod | chmod setuid bit | counted |
| `swift-high_risk_execution-first-24` | first | signal | kill SIGKILL process termination | counted |
| `swift-high_risk_execution-first-25` | first | exception | throw domain error | left alone |
| `swift-high_risk_execution-first-26` | first | cast | unsafeBitCast raw cast | left alone |
| `swift-high_risk_execution-first-27` | first | concurrency | Task async concurrency | left alone |
| `swift-high_risk_execution-first-28` | first | status | terminationStatus exit code read | left alone |
| `swift-high_risk_execution-holdout-15` | holdout | terminate | process exit | counted |
| `swift-high_risk_execution-holdout-16` | holdout | trap | fatalError process halt | counted |
| `swift-high_risk_execution-holdout-17` | holdout | abort | abort process halt | counted |
| `swift-high_risk_execution-holdout-18` | holdout | subprocess | Foundation Process execution | counted |
| `swift-high_risk_execution-holdout-19` | holdout | spawn | POSIX process spawn | counted |
| `swift-high_risk_execution-holdout-20` | holdout | exec | process image replacement | counted |
| `swift-high_risk_execution-holdout-21` | holdout | dynload | dynamic shared library load | counted |
| `swift-high_risk_execution-holdout-22` | holdout | bundle | dynamic bundle executable load | counted |
| `swift-high_risk_execution-holdout-23` | holdout | eval | JavaScript dynamic evaluation | counted |
| `swift-high_risk_execution-holdout-24` | holdout | privilege | setuid permission bit | counted |
| `swift-high_risk_execution-holdout-25` | holdout | error | throw ordinary error | left alone |
| `swift-high_risk_execution-holdout-26` | holdout | unsafe | unsafe pointer allocation | left alone |
| `swift-high_risk_execution-holdout-27` | holdout | concurrency | structured concurrency task | left alone |
| `swift-high_risk_execution-holdout-28` | holdout | status | read process exit code | left alone |


1,071 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/high_risk_execution.json`.
