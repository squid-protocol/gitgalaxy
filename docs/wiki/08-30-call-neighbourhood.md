---
description: "Command: gitgalaxy neighbourhood SCAN_DB FUNCTION. The functions that call a function and the functions it calls, two calls out, with files and hop distance."
---
# Call Neighbourhood (Callers and Callees of One Function)

> **File Reference:** [`gitgalaxy/tools/sensors/neighbourhood.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/neighbourhood.py)
>
> **Command:** `gitgalaxy neighbourhood SCAN_DB FUNCTION [--file F] [--line N] [--depth 2] [--top N] [--json FILE]`
>
> **Metric:** neighbourhood (counts, confident links only): the functions within two calls of one function, in both directions.
>
> **Summary:** A checklist for changing a function. It names each caller and callee, its file, how many calls away it is, and the link it was found by. It is not a score and not a prediction. It reads a finished `*_galaxy_master.db` read-only and changes nothing a scan writes.

## What it prints
1. **Callers and callees.** Each row has the hop distance (1 or 2), `file:line`, the name, and the resolver step of the link (`import`, `file`, `unique`, ...; the ladder is in [the function call graph](../function_call_graph.md)). A row at hop 2 also names the function it was reached through. A link that is not a plain call says so: `file reference` is a function passed as a value, such as a callback.
2. **Top-level callers.** Files whose top-level code calls the function. That code is not a function, so it is listed by file.
3. **Not followed.** Calls the scan could not settle: several definitions fit, the receiver has no known type, or the call goes through a function pointer in a typed C struct field. They are listed for the function and for every neighbour the view expands, and are never counted as links. Callers are matched on the name they wrote, so one of these may mean another function of the same name.

A name with several definitions is not guessed: the command lists them, and `--file` (with `--line`) picks one. `--top` sets the rows shown per list (50; `0` lists all). `--json` writes the full lists.

## Which links count
Only the confident ones, the same set `func_fan_in` and `func_fan_out` count. The walk is shared with `tests/tools/function_blast_radius.py`, which goes one way at any depth.

## Why two calls
Functions changed in the same fix commit are within two calls of each other more often than functions drawn from the same directories: about 1.5 times at the median of 28 repositories (1.1 to 2.4), weaker in Go and Java than in C ([#8955](https://github.com/squid-protocol/gitgalaxy/issues/8955)). That is a modest effect. The comparison is not matched for size or number of calls, fixes were found by keyword, and refactoring that changes a signature produces the same pattern. [Repair Radius](08-29-repair-radius.md) studies the same question with named causes. Both read as a checklist, not a prediction: many functions changed together are further apart than this, or not linked at all.

## Limits
- **Counts are lower bounds.** A call through a function pointer is not a link. In C that hides real callers ([#8956](https://github.com/squid-protocol/gitgalaxy/issues/8956)).
- **It is a union of build variants.** The view does not run the preprocessor, so C code under `#ifdef _WIN32` or a debug build appears beside the code a given build uses.
- A function the scan did not extract is missing from the lists.

## Checked on curl
curl at `8f3f470bae`, 6,982 functions. Hop-1 callees match `func_fan_out` for every function. Hop-1 callers match `func_fan_in` for all but 7 shell functions, whose callers include several unnamed top-level blocks of one file that the check could not tell apart.

For ten functions in `lib/`, both two-hop lists were compared with a separate reading of the source (tree-sitter calls matched by name), and each difference was then looked up in the source:

| cause of a difference | effect on the view |
|---|---|
| curl's macros (`infof`, `CURL_TRC_M`, `connclose`, `curlx_free`, `curlx_rename`), which the scan resolves and the reference does not | extra rows, each a call that some build makes |
| functions passed or stored as values (`multi_done_locked`, `cookie_sort_ct`, `fputc_wrapper`, the `setopt_call` table) | extra rows, shown as `reference` |
| `Curl_auth_digest_cleanup` is defined in `digest.c` and in `digest_sspi.c` | not a link; listed under "Not followed" |
| `data_priority_cleanup` was not extracted by the scan | missing, with the two functions it calls |
| the reference matched a local callback by name in another file (`cb`) | none; the reference was wrong |

## Related Components
- [Reach Sensor](08-24-reach-sensor.md) (who depends on a file)
- [Change Report](08-26-change-report.md) (the functions a commit touched, and who calls them)
