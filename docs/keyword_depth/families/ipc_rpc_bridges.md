<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `ipc_rpc_bridges`

Child issue #12204 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that crosses a process or host boundary through a bridge -- an RPC or IPC client or server construction, a pipe or socket-message send, a foreign-function or platform-channel call -- at its invocation

Owner rulings:

- 2026-12-29 (#12170): a COBOL CALL of a local program and ordinary EXEC SQL / EXEC DLI are not sites; a CALL of an MQ, socket or HTTP service, SQL CONNECT and a stored-procedure CALL are.
- 2026-12-29 (#12170): a TCP socket opened and a foreign-function declaration ([DllImport], extern "C", JNI native, ctypes.CDLL) are sites; a plain HTTP client call (Net::HTTP, URLSession, curl_exec) is io's.

Group taxonomy: fixed 2026-12-31 by churn worker for #12204.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 10/10 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 166/185 (89%) | 31/185 (16%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 8/10 | 0/4 | 20 | 14 | 24 | 10 | 0 |
| clist | 2 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| cobol | 2 | V4~ | 5/8 | 0/4 | 28 | 26 | 38 | 16 | 15 |
| cpp | 1 | V4 | 9/10 | 0/4 | 18 | 14 | 22 | 10 | 0 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 10/10 | 0/4 | 31 | 14 | 32 | 13 | 0 |
| dart | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| db2_sql | 2 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 0 |
| dockerfile | 3 | V3~ | - | - | 6 | 0 | 2 | 4 | 1 |
| elixir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V3 | - | - | 21 | 0 | 16 | 5 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V5 | 8/9 | 0/4 | 24 | 13 | 25 | 12 | 0 |
| groovy | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | - | - | 4 | 0 | 0 | 4 | 0 |
| hlasm | 2 | V4~ | 7/7 | 0/2 | 14 | 9 | 17 | 6 | 0 |
| java | 1 | V4 | 10/10 | 0/3 | 33 | 13 | 35 | 11 | 0 |
| javascript | 1 | V5 | 6/7 | 0/4 | 29 | 11 | 26 | 14 | 0 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 8/8 | 0/4 | 22 | 12 | 24 | 10 | 0 |
| livecode | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V3~ | - | - | 7 | 0 | 3 | 4 | 1 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V5 | 7/9 | 1/4 | 52 | 13 | 48 | 17 | 1 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 10/10 | 1/3 | 27 | 13 | 29 | 11 | 0 |
| pli | 2 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V5 | 9/9 | 0/4 | 20 | 13 | 23 | 10 | 0 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V4~ | 6/7 | 2/4 | 12 | 11 | 15 | 8 | 6 |
| ruby | 1 | V4 | 3/4 | 1/4 | 20 | 8 | 18 | 10 | 0 |
| rust | 1 | V5 | 8/9 | 0/4 | 40 | 13 | 36 | 17 | 0 |
| scala | 3 | V4 | 8/10 | 0/4 | 22 | 14 | 26 | 10 | 0 |
| scheme | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V5 | 10/10 | 0/3 | 33 | 13 | 36 | 10 | 0 |
| tcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V5 | 7/8 | 0/3 | 53 | 11 | 49 | 15 | 0 |
| zig | 3 | V4~ | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

886 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/ipc_rpc_bridges.json`.
