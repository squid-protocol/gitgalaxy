---
title: "Structural Analysis of CICS Samples: how we looked for missing error handling in five public estates"
date: 2026-12-16
description: "We took the comparison method from CardDemo Post 8 to five more public CICS samples. 165 leads read, 21 distinct defects confirmed, 2 issues filed. The process, which steps found what, and the mistake we corrected."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 0
---

<div class="draft-banner">
<strong>Draft.</strong> Landing page for the CICS structural analysis series. Each estate has its own post with line-level links to a pinned commit.
</div>

Where does a mainframe program write to a database, hit a failure, and carry on as if nothing happened? We asked that of five public CICS sample applications from IBM and Walmart Labs. In IBM's banking sample, deleting a customer can report success while every one of their accounts stays in the database. That one is now [IBM/Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381). Seven more, in IBM's insurance sample, are [cicsdev/cics-genapp#24](https://github.com/cicsdev/cics-genapp/issues/24).

The method comes from [CardDemo Post 8](/blog/carddemo-08-architectural-comparisons/), where it found four error-handling gaps in AWS CardDemo ([#156](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/issues/156)). This page covers what we changed, which steps found what, and what we got wrong on the way.

## The five estates

| Estate | What it is |
|---|---|
| [CBSA](/blog/structural-analysis-cics-banking-sample-application-cbsa/) | IBM's banking sample. Archived in 2026; its successor is [IBM/Bank-of-Z](https://github.com/IBM/Bank-of-Z). |
| [GenApp](/blog/structural-analysis-cics-genapp/) | IBM's general insurance sample: customers and policies in Db2, with a VSAM copy. |
| [zECS](/blog/structural-analysis-zecs/) | Walmart Labs' key/value cache that runs inside CICS. |
| [dbb MortgageApplication](/blog/structural-analysis-dbb-mortgageapplication/) | A small mortgage calculator that ships with IBM's z/OS build tool. |
| [async credit card](/blog/structural-analysis-cics-async-api-credit-card-application-example/) | IBM's demo of the CICS asynchronous API. |

<details>
<summary>Terms used in this series</summary>

- *CICS* is IBM's transaction server for z/OS. A user request starts a *task*, which runs one or more COBOL programs.
- One program calls another with *LINK* and passes data in a block of memory called the *COMMAREA*.
- When a CICS command fails, CICS *abends* the task by default, which means it ends the task with an error code. A command coded with *RESP* or *NOHANDLE* doesn't abend. The program has to test the response code, *EIBRESP*, before the next command overwrites it.
- *Db2* is IBM's relational database. Each SQL statement sets *SQLCODE*: 0 for success, +100 for "no row", negative for an error.
- *VSAM* is the z/OS file system for keyed records.
- A task's changes form one *unit of work*. *SYNCPOINT* commits them. An abend or *SYNCPOINT ROLLBACK* undoes the changes to Db2 and to any file defined as recoverable.
- An *estate* is one repository's code. A *paragraph* is a named block of COBOL, the unit we compare.
</details>

## The process

Nothing here needs a mainframe. Every step runs on files.

1. **Reuse the scan.** GitGalaxy had already scanned each estate. Every COBOL paragraph has 61 structural counts: branches, I/O, error checks, cleanup, locking and so on.
2. **Find cross-language twins.** As in Post 8, each paragraph is reduced to the 35 of those counts that mean the same thing in any language. We then find its closest matches among 990,624 functions in C/C++, Python, Go, Rust and JavaScript/TypeScript. A paragraph is flagged when it lacks a defensive signal that twins in at least two other languages have.
3. **Mask the cure.** Nine of the 35 signals measure defenses, such as error checks, cleanup, locks, early exit, logging and auth. With them included, a paragraph with no error handling matches other functions with none, and nothing gets flagged. So this round's twin search hides those nine, matches on the rest of the shape, and then compares the defenses.
4. **Compare siblings.** CICS samples are full of programs that do the same job, such as the add, inquire, update and delete versions of one transaction. An automatic pass flags a paragraph when a near-identical paragraph in another file of the same estate has a defense it lacks.
5. **Count the error handling in the source.** A text pass counts CICS commands with and without RESP, SQL statements against SQLCODE tests and rollbacks, READ UPDATE against REWRITE, and ENQ against DEQ.
6. **Read the leads.** The flags are ranked, and we read from the top, along with every program the source counts singled out. A lead became a defect only when we could name the failing path and what the caller sees. Each got one of four verdicts: confirmed, by design, handled elsewhere, or noise.
7. **Check upstream.** For each defect we checked the live repository for the same code, an existing issue, and whether it still takes issues.

Steps 1 to 5 take about 25 seconds for all five estates, plus a CardDemo re-run that checks the passes still find the four CardDemo gaps.

Claude agents did the first reading, one per estate. A second Claude pass checked the headline finding of each post, and every filed finding, against the source before anything was filed, and the owner approved each issue text. Findings read only once are marked in their posts.

## What we found

| Estate | Leads read | Confirmed | Distinct defects | Filed |
|---|---:|---:|---:|---|
| CBSA | 27 | 3 | 2 | [Bank-of-Z#381](https://github.com/IBM/Bank-of-Z/issues/381) |
| GenApp | 51 | 18 | 8 | [#24](https://github.com/cicsdev/cics-genapp/issues/24); 1 was [#21](https://github.com/cicsdev/cics-genapp/issues/21) |
| zECS | 46 | 8 | 8 | issues turned off |
| dbb | 33 | 1 | 1 | not filed |
| async | 8 | 1 | 2 | archived |
| **Total** | **165** | **31** | **21** | |

One confirmed row is one lead. Several GenApp rows are the same fault seen from different paragraphs, so 18 rows come down to 8 defects. The second async defect turned up while reading, outside the lead list. Of the 21, one had already been reported by someone else (GenApp #21).

## Which steps found what

The passes flag almost everything: 200 of 258 units in CBSA, 87 of 92 in GenApp, 46 of 52 in zECS. A flag alone filters little. The ranking and the source counts decided what got read, and 31 of the 165 leads read were confirmed (19%).

This is which passes had flagged each of the 21 defects:

| Pass | Defects |
|---|---:|
| Masked twin search (step 3), alone or with others | 13 |
| Unmasked twin search (step 2) only | 1 |
| Sibling pass (step 4) only | 5 |
| No pass; found by reading (steps 5 and 6) | 2 |

The masked search did most of the listing. The sibling arguments in the posts are a different matter. When a post shows that CREACC checks a result DELCUS ignores, or that LGACVS01 abends where LGAPVS01 returns quietly, the reader picked that pair. The automatic sibling pass matched DELCUS to a screen program.

## What we got wrong

The first drafts said the GenApp and zECS files could not be backed out, because their CICS file definitions set no recovery. Two reviewers checked the install jobs. Both estates define the files with `LOG(UNDO)` in the VSAM catalog, and under CICS's default setting the catalog overrides the file definition ([IBM: FILE attributes](https://www.ibm.com/docs/SSGMCP_6.1.0/reference-system-management/resources/file/dfha4_attributes.html)). The files are recoverable.

The GenApp defects still stand, because each failing path ends with a normal RETURN and CICS commits what was done. One zECS scenario (segments orphaned by a failed write) depended on the mistake, and we dropped it. Issue #24 repeats the wrong premise and needs a correction there.

## Who can fix it

Three of the five repositories no longer take issues. CBSA and the async sample are archived, and zECS has issues turned off. CBSA's code lives on in Bank-of-Z, so we checked the defect there and filed it there.

## The fixes, in one list

- Check the success flag after every LINK to a program that reports failure in the COMMAREA, and stop before the next write.
- When a program updates Db2 and then a VSAM copy, update the copy only if the Db2 step worked.
- After a failed step in a multi-step update, roll back or abend instead of returning normally.
- Give each command its own RESP field, and test it before the next command runs.
- End cursor loops on any non-zero SQLCODE.
- Don't let a cleanup step, such as closing a cursor, overwrite an error code set earlier.
