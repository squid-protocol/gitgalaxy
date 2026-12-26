---
description: "How gitgalaxy evolution counts repeat spots: functions edited in multiple fix commits, concentration shares, and the ten most repaired functions."
---
# Evolution Report: Repeat Spots

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
For every fix commit, each function named in its diff headers receives one fix count. A function with two or more fix edits is a repeat spot. The report shows total fix edits, distinct functions fixed, the share of fix edits landing in functions fixed two or more times, the share of fixed functions that were fixed two or more times, and the ten most repaired functions with their files.

## Measured behavior (exploratory)
- DPDK and Mesa: functions fixed twice or more hold about 60% of fix edits; functions fixed five or more times hold 14% to 20% of a quarter's fixes.
- Repairs are spread wide rather than confined to a tiny hot list: the top 1% of fixed functions hold 8% of fix edits and the top 10% hold 31% to 32%.
- Older, smaller C projects show higher concentration (curl 78%, nDPI 76% of fix edits in functions fixed twice or more), partly because they have fewer functions over more years.

## Limits
- Function identity is `(file, name)` from git diff headers; a function renamed or moved starts a new count.
- Any function touched in a fix-like commit counts as a fix edit.
- There is no baseline for how much repetition chance alone would produce, so compare concentration only across repositories of similar age and size.

## Worked example
In curl, 78% of fix edits land in functions fixed twice or more, and the most repaired function (`Curl_http`) has 86 fixes; in DPDK the share is 60%. The difference reflects curl's 27-year history and smaller function count, not necessarily worse code.

## What to do about it
Use the list of most repaired functions as a test and review priority. The report does not claim that a heavily repaired function needs a rewrite; large parsers and validators accumulate fixes because they handle many cases.
