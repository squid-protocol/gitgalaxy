---
description: "How gitgalaxy evolution --db validates scan coverage, function definitions, call edges, and imports against git and an independent tree-sitter parse."
---
# Evolution Report: Self-Check

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_self_check.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_self_check.py)

## What it shows
In scan mode, the self-check table appends scan-integrity checks alongside the git-only accounting checks, assigning `Pass`, `Warning`, `Fail`, or `Info`:
- **Code files the scan read:** compares tracked code files at the scanned commit against `file_data`, separating vendored directories (`third_party`, `vendor`, etc.) from unexplained skips and calling out directories on the scanner's default ignore list (`log`, `logs`, `classes`, `docs`).
- **Import graph vs text-and-path baseline:** compares unique `#include` (C/C++), `import` (Python), module-local package imports (Go via `go.mod`), and `mod`/`use crate::` declarations (Rust) against `edge_data`.
- **Tree-sitter parse (when `tree-sitter-language-pack` is installed):** compares function definitions, unambiguous call edges, and cross-file call pairs (what `gitgalaxy reach` counts) against an independent tree-sitter name matcher.
- **Two ratings:** a live agreement rating on this repository (`Good`, `Fair`, or `Limited`) and a standing rating against compiler-grade references measured in research (`libclang` for C, `pyan3` for Python, VTA for Go, `rust-analyzer` for Rust).

## Measured behavior (exploratory unless noted)
- Against compiler-grade references in research: C (`libclang`) 89% precision / 70% recall; Go (VTA) 81% / 64%; Rust (`rust-analyzer`) 58% / 67%; Python (`pyan3`) 53% / 65%.
- Against the tree-sitter name-matching baseline on DPDK and nDPI: function recall 98% / precision 84%–97%, call-edge recall 99% / precision 92%–94%, import recall 99%–100%.

## Limits
- Default pass/warning thresholds (85%/65% for calls, 90%/75% for functions and imports) are operational defaults, not validated cutoffs.
- High agreement with a name-matching tree-sitter baseline does not guarantee high recall against a compiler-grade reference; because every standing recall is below 85%, every scan-mode report notes that hub lists and call counts are lower bounds.
- Tree-sitter checks are skipped with an `Info` row when `tree-sitter-language-pack` is not installed.

## Worked example
If the coverage row warns that 14 files under `log/` were not read (`default_ignore_name`), any hub defined inside `log/` will be missing from the call graph—and the former-hubs table uses `git grep` to avoid falsely calling it deleted.

## What to do about it
Read the self-check table and warning banner before relying on hub rankings or call counts; if coverage or live agreement is `Fair` or `Limited`, inspect the skipped directories before drawing conclusions.
