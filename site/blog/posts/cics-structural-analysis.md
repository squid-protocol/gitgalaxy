---
title: "Structural Analysis of CICS Samples: how we looked for missing error handling in five public estates"
date: 2026-12-16
description: "We took the comparison method from CardDemo Post 8 to five more public CICS samples. 165 leads read by hand, 22 defects confirmed, 2 issues filed. Here is the process, what worked, and what did not."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 0
---

<div class="draft-banner">
<strong>Draft.</strong> Landing page for the CICS structural analysis series. Each estate has its own post with line-level links to a pinned commit.
</div>

In [CardDemo Post 8](/blog/carddemo-08-architectural-comparisons/) we compared the structure of every CardDemo paragraph with similar functions in five modern languages, and used the differences to decide what to read. That led to four error-handling gaps, filed as [CardDemo #156](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/156).

This series takes the same idea to the other public CICS samples we already had on disk. The question for each one was simple: where does a program do database or file work, hit a failure, and carry on as if nothing happened?

## The five estates

| Estate | What it is | Post |
|---|---|---|
| [cicsdev/cics-banking-sample-application-cbsa](https://github.com/cicsdev/cics-banking-sample-application-cbsa) | IBM's CICS banking sample (CBSA): accounts and customers in Db2 and VSAM, 3270 screens and a web front end. Archived in 2026; its successor is [IBM/Bank-of-Z](https://github.com/IBM/Bank-of-Z). | [Structural Analysis of cics-banking-sample-application-cbsa](/blog/structural-analysis-cics-banking-sample-application-cbsa/) |
| [cicsdev/cics-genapp](https://github.com/cicsdev/cics-genapp) | The general insurance application: customers and policies in Db2 with VSAM copies, 3270 and SOAP front ends. | [Structural Analysis of cics-genapp](/blog/structural-analysis-cics-genapp/) |
| [walmartlabs/zECS](https://github.com/walmartlabs/zECS) | A key/value cache service that runs in CICS, with optional two-site replication. | [Structural Analysis of zECS](/blog/structural-analysis-zecs/) |
| [IBM/dbb](https://github.com/IBM/dbb) (MortgageApplication) | The small CICS mortgage calculator used as the sample app for IBM's Dependency Based Build. | [Structural Analysis of dbb MortgageApplication](/blog/structural-analysis-dbb-mortgageapplication/) |
| [cicsdev/cics-async-api-credit-card-application-example](https://github.com/cicsdev/cics-async-api-credit-card-application-example) | A demo of the CICS asynchronous API: one credit-card check written twice, in sequence and in parallel. | [Structural Analysis of cics-async-api-credit-card-application-example](/blog/structural-analysis-cics-async-api-credit-card-application-example/) |

## The process

Nothing here needs a mainframe, a compiler or a CICS region. Every step runs on files.

1. **Reuse the scan.** Each estate had already been scanned by GitGalaxy. The scan gives every COBOL paragraph a vector of 61 structural counts: branches, I/O, error checks, cleanup, locking, and so on. No new scan was needed.
2. **Find cross-language twins.** As in Post 8, each paragraph is projected onto the 35 signals that mean the same thing in every language. Then we find its closest match among 990,624 functions in C/C++, Python, Go, Rust and JavaScript/TypeScript. A paragraph is flagged when it has none of some defensive signal (error checks, cleanup, locks, early exit, logging, auth) and twins in at least two other languages have it.
3. **Mask the cure when searching.** New this round. If you search with the error-handling signals included, a paragraph with no error handling mostly matches other functions with no error handling, and nothing gets flagged. So the twin search hides those nine signals. It matches on the shape of the problem (the I/O, the branching), then compares what the twins do about failure.
4. **Compare siblings in the same estate.** New this round. CICS samples are full of programs that do the same job: add, inquire, update and delete versions of one transaction. When one sibling checks a result and another does not, that is a far easier case to make than any cross-language comparison.
5. **Count the error handling in the source.** A plain text pass over each program counts CICS commands with and without a RESP check, SQL statements against SQLCODE tests and rollbacks, READ UPDATE against REWRITE or UNLOCK, ENQ against DEQ, and EIBCALEN checks. It is crude, but it points straight at programs worth opening.
6. **Read every lead.** Every flag was opened and traced line by line against CICS rules. CICS abends a task by default when a command fails without RESP, and an abend backs out recoverable changes, so a missing check is often harmless. A lead only became a defect when we could name the failing path and what the caller sees. Each lead got one of four verdicts: confirmed, by design, handled elsewhere, or noise.
7. **Check upstream before writing anything.** For each confirmed defect we checked the live repository: is the code still there, is there already an issue, and does the repo still take issues?

The whole automated part (steps 1 to 5, all five estates plus a CardDemo re-run as a check) takes about 25 seconds. The reading is the work.

## What we found

| Estate | Leads read | Confirmed | By design | Handled elsewhere | Noise | Filed |
|---|---:|---:|---:|---:|---:|---|
| CBSA | 27 | 3 | 2 | 2 | 20 | [IBM/Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381) |
| GenApp | 51 | 18 rows, 8 distinct defects | 5 | 3 | 25 | [cicsdev/cics-genapp#24](https://github.com/cicsdev/cics-genapp/issues/24) (one more was already [#21](https://github.com/cicsdev/cics-genapp/issues/21)) |
| zECS | 46 | 8 | 4 | 5 | 29 | not possible: issues are turned off |
| dbb MortgageApplication | 33 | 1 | 6 | 0 | 26 | not filed (display only) |
| async credit card | 8 | 1, plus 1 found while reading | 3 | 0 | 4 | not possible: archived |

## What worked and what did not

**The cross-language flags were mostly noise.** In every estate, most flagged paragraphs turned out to be fine on reading. That matches what our controls said before we started: cross-language twins are right about 41% of the time, so a flag is a reason to read, never a finding.

**Sibling comparison found the real defects.** The strongest findings in this series all came from two programs in the same estate doing the same job differently:

- CBSA's customer delete ignores a lookup result that its own account-create program checks.
- GenApp's policy-add VSAM program returns quietly on a failed write, while its customer-add sibling abends.
- The async sample's parallel and sequential versions each fail silently, but on opposite failure cases.

**The source counts were the best map.** "Six SQL statements, no rollback" or "almost every command uses NOHANDLE" told us which programs to open first, before any structural score did.

**Recoverability decides the damage.** Several GenApp and zECS defects matter only because the VSAM files are defined without recovery, so neither an abend nor a rollback can undo a half-done change. That is one line in a resource definition, and it changes the verdict on a dozen paths.

**Archived samples still get copied.** Two of the five repositories no longer take issues. CBSA's code lives on in Bank-of-Z, so we checked the defect there and filed it there.

## The fixes, in one list

Across all five estates, the fixes come down to a handful of habits:

- Check the result of every LINK to a program that reports failure in the COMMAREA rather than by abending, and stop before doing the next write.
- When a program updates Db2 and then a VSAM copy, update the copy only if the Db2 step worked, or make the file recoverable.
- After a failed step in a multi-step update, roll back (SYNCPOINT ROLLBACK) or abend; don't RETURN normally.
- If a command uses NOHANDLE or RESP, test the response straight away, before another command overwrites it.
- End cursor loops on any non-zero SQLCODE, not just positive ones.
- Don't let a cleanup step (closing a cursor) reset an error code set earlier.

Each estate post shows where these apply, with the lines and the suggested change.
