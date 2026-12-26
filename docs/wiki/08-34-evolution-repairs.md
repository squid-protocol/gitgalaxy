---
description: "How gitgalaxy evolution matches fixes to their causes via Fixes: trailers, measures repair lag histograms, and breaks down cause types by verb."
---
# Evolution Report: Repairs

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
A fix is matched to its cause when the commit carries a `Fixes: <sha>` trailer pointing to a unique earlier commit in the repository. When at least 30 function-changing pairs exist, the report shows:

- **Lag histogram:** time from cause commit to fix commit, with median days and share arriving over a year later.
- **Cause types:** the first verb of the causing commit's subject (feature, restructure, optimization, fix, or other), with the share of fixes landing in the same function and median lag.
- **`Cc: stable` comparison:** where at least 30 tagged and 30 untagged pairs exist, median lag for release-backported fixes versus untagged fixes.
- **Repair radius (`--radius`, needs scans):** for fixes that touch a function the cause did not, how much more often than chance one of them is within one or two calls of the cause. Each pair is read against the first scan at or after the cause. Chance is what same-file functions of similar size (within one size decile) would give, allowing for a fix that touches several functions. "Within two calls" follows a chain of callers or a chain of callees; two functions that only share a caller do not count. Causes touching more than 60 functions and fixes touching more than 30 are left out.

## Measured behavior (exploratory unless noted)
- In DPDK, fixes tagged `Cc: stable` took far longer than untagged ones (371 vs 20 days since 2015; 486 vs 22 days over the full history), reflecting bugs that reached a release.
- Fixes of fixes cluster tightly in the same function (DPDK: 69%), whereas fixes of features scatter more widely (DPDK: 33%, median 359 days).
- Detection regime shifts lag sharply: fuzzer-found bugs show median lags of days (OSS-Fuzz: 3 days), whereas user-found bugs show months.
- Repair radius in DPDK (41 quarterly scans, 2016 to 2026): 1.68 times chance within one call, 1.45 within two, matching the research measurement. [Repair radius](08-29-repair-radius.md) gives 1.57 within two calls after removing functions a diff header names but the commit did not edit; this report does not do that.

## Limits
- With a single scan, every cause is read against that one call graph, so older pairs whose functions have since gone are lost. Use `--snapshots 3m` or a manifest of several scans for the radius.
- Only fixes with a findable cause are counted. Fixes without a findable cause are never labelled "extrinsic"; they are simply unmatched.
- Pairs where either the fix or the cause names no function in its diff headers (header-only, macro, or struct changes) are excluded from lag and same-function rates, and the excluded share is printed.
- Cause type is read from the first verb of the causing commit's subject and often leaves a large "other, unclassified" bucket.

## Worked example
If "A feature" shows 33% in the same function and "A fix (a fix of a fix)" shows 69%, fixes of features scatter across the code while fixes of fixes return to the same function.

## What to do about it
After a feature, widen review to callers and neighbouring code in the same file; after a fix, re-test the same function thoroughly.
