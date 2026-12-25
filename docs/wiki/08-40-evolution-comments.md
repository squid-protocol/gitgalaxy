---
description: "How gitgalaxy evolution --db tracks comment density, header comments, doc-style comments, and TODO or fragility markers per 1,000 lines of code."
---
# Evolution Report: Comments

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_scans.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_scans.py)

## What it shows
Across scan snapshots, this section plots three series computed from scanner counts:
- **Comment lines per line of code:** `doc_loc / coding_loc` across scanned files.
- **Functions with a comment above them:** share of functions with a header comment block (`has_header_comment`) and share with a doc-style comment (`is_documented`).
- **Debt and fragility markers per 1,000 lines of code:** planned markers (TODO-type notes) and fragile markers (`HACK`, `FIXME`, and similar warnings).

## Measured behavior (exploratory)
- In research on nine C projects, roughly three quarters of `TODO`/`FIXME`/`XXX` comments are eventually removed (ranging from 38% to 98% across projects), about half are cleared by their own author (mostly in clean-ups rather than fixes), and a file's commenting density remains stable over years.

## Limits
- Comment line counts include licence headers and commented-out code.
- Older scan databases that lack `has_header_comment` or `is_documented` columns omit those series and note the missing columns rather than failing.

## Worked example
If comment density holds near 0.25 while header-comment share rises from 30% to 55% and fragile markers fall from 2.1 to 0.9 per 1,000 lines, documentation coverage is improving without accumulating workaround markers.

## What to do about it
Watch for sustained upward drift in fragility markers per 1,000 lines or sharp drops in header-comment share during periods of rapid growth.
