---
title: "Structural Analysis of dbb MortgageApplication"
date: 2026-12-16
description: "The CICS sample app in IBM's Dependency Based Build repo is small and mostly fine. One display bug: the loan-amount check is ignored, so typing 1 500 is quoted as $500."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 4
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: the MortgageApplication sample in <a href="https://github.com/IBM/dbb/tree/ce2c1be58eb049e000c6627bd8273263fef0c606"><code>IBM/dbb</code></a> at <code>ce2c1be</code>, re-checked at <code>783f31e</code>. Not filed: display only, in a build-tool repository.
</div>

## What we scanned

We scanned the IBM/dbb repository at commit ce2c1be and re-checked the result at the current HEAD, 783f31e. Most of the repository is Groovy and shell build scripts, and we read only the COBOL leads: 33 of them. One was confirmed. Twenty-two of the leads that turned out to be noise sit in generated web-service code, which reports errors in its own way. The method is on the [series page](/blog/cics-structural-analysis/).

## What it does

[IBM Dependency Based Build](https://github.com/IBM/dbb) (DBB) is IBM's build tool for z/OS, on GitHub since 2018. MortgageApplication is the sample its build scripts compile: a small CICS mortgage calculator. Its README calls it "a copy of the MortgageApplication sample that ships with DBB v3.0.x", used to demonstrate building from an IDE. There are two copies at HEAD, one in zBuilder/MortgageApplication and one in the newer zBuilder/Cross-Application-Dependencies sample.

## Architecture

- **EPSCMORT** runs the 3270 screen. It reads the loan amount, term and rate, CALLs EPSNBRVL to turn each field into a number, and LINKs to EPSCSMRT, which CALLs EPSMPMT for the monthly payment. It can also LINK to EPSMLIST.
- **EPSMLIST** browses a VSAM file of mortgage companies and lists them.
- **EPSCSMRD** is generated code that exposes the calculator as a web service.

Nothing in the application updates anything. Its one SQL call is a read-only dummy, and EPSCMORT's 13 CICS commands have no RESP, so a failing command abends the task. That is the safe default for a program with nothing to undo.

## What could be improved, and why

### The loan amount check is ignored

EPSNBRVL parses a field and sets EPSPARM-RETURN-ERROR when the input isn't a valid number. EPSCMORT never looks at that error and uses whatever was parsed ([A400-RECEIVE-MAP](https://github.com/IBM/dbb/blob/783f31e4dd5b3fae21f144b59ff9bbd024ea864b/zBuilder/MortgageApplication/cobol/epscmort.cbl#L194-L214)):

```cobol
           MOVE EPLOANI        TO EPSPARM-VALIDATE-DATA.
           MOVE LENGTH OF EPLOANI
                               TO EPSPARM-MAX-LENGTH.
           CALL 'EPSNBRVL' USING EPS-NUMBER-VALIDATION.
           COMPUTE EPSPCOM-PRINCIPLE-DATA
                OF W-COMMUNICATION-AREA
                = EPSPARM-NUMBER + EPSPARM-DECIMAL.
```

Typing `1 500` as the loan amount shows the payment for a $500 loan with no error, and `1.500.00` is computed as 1.50. Nothing is stored, so the damage is a wrong number on the screen. The fix is to check EPSPARM-RETURN-ERROR after each CALL and send the screen back with the message when it isn't blank.

Both copies at HEAD have the same code. We haven't filed it, because the app is a fixture for a build tool and the defect only affects a display. This finding was read twice.

### What we read and left alone

The menu can't really get MAPFAIL, because its input fields are defined with FSET and are always sent. EPSMLIST always pairs its end-of-browse with a successful start. A read error other than end-of-file never leaves its loop, but the worst case is a runaway-task abend, which is visible.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate. Leads read against the source by Claude agents; the finding read a second time. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
