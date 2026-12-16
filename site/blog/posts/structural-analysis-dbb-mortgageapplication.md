---
title: "Structural Analysis of dbb MortgageApplication"
date: 2026-12-16
description: "The CICS sample app in IBM's Dependency Based Build repo is small and mostly fine. One display bug: the loan-amount check is ignored, so typing 1 500 is quoted as $500."
status: draft
series: "Structural Analysis of CICS Samples"
series_order: 4
---

<div class="draft-banner">
<strong>Draft.</strong> Estate: the MortgageApplication sample in <a href="https://github.com/IBM/dbb/tree/ce2c1be58eb049e000c6627bd8273263fef0c606"><code>IBM/dbb</code></a> at <code>ce2c1be</code>, re-checked at <code>783f31e</code>. Not filed: display-only, in a build-tool repository.
</div>

[IBM Dependency Based Build](https://github.com/IBM/dbb) is a build tool for z/OS. Its repository carries a small CICS mortgage calculator, MortgageApplication, as the sample app the build scripts compile. The calculator has a menu screen, a payment calculation, a list of mortgage companies read from VSAM, and a web-service converter. It is the smallest estate in this series, and most of the repository is Groovy and shell build scripts, which we skipped.

## Process

The method is described in the [series landing page](/blog/cics-structural-analysis/). For the COBOL part of dbb:

- We read 33 leads. Result: 1 confirmed, 6 by design, 26 noise.
- 142 more leads were in build scripts and were not read.
- 23 of the noise leads are in epscsmrd. That is IBM-generated web-service converter code, which reports errors as SOAP faults rather than through the checks the method looks for.

The source counts flagged epscmort: 13 CICS commands and none with RESP. On reading, that is by design. Without RESP, a failing command abends the task, which is a visible failure, and the program holds no updates that need undoing.

## Finding: the loan amount check is ignored

**Where:** epscmort, [A400-RECEIVE-MAP](https://github.com/IBM/dbb/blob/783f31e4dd5b3fae21f144b59ff9bbd024ea864b/zBuilder/MortgageApplication/cobol/epscmort.cbl#L194-L214). **Severity:** low (display only).

epscmort passes each screen field (loan amount, years, rate) to a validator, EPSNBRVL. The validator parses the number and sets EPSPARM-RETURN-ERROR when the input is not a valid number. epscmort never looks at that error and uses whatever was parsed:

```cobol
           MOVE EPLOANI        TO EPSPARM-VALIDATE-DATA.
           MOVE LENGTH OF EPLOANI
                               TO EPSPARM-MAX-LENGTH.
           CALL 'EPSNBRVL' USING EPS-NUMBER-VALIDATION.
           COMPUTE EPSPCOM-PRINCIPLE-DATA
                OF W-COMMUNICATION-AREA
                = EPSPARM-NUMBER + EPSPARM-DECIMAL.
```

So typing `1 500` as the loan amount shows the payment for a $500 loan, with no error, and `1.500.00` is computed as 1.50. Letters after the decimal point are never flagged. Nothing is stored, so the damage is a wrong number on the screen.

**Fix:** after each CALL, check EPSPARM-RETURN-ERROR and send the map back with the message if it is not spaces.

The same code is in both copies at the current HEAD: zBuilder/MortgageApplication, and the newer zBuilder/Cross-Application-Dependencies sample. We have not filed it. The app is a fixture for a build tool, and the defect only affects a screen. It is here for completeness.

## What we read and left alone

- **MAPFAIL** on the menu can't really happen: the input fields are defined with FSET, so they are always sent.
- **epsmlist** always pairs ENDBR with a successful STARTBR. A read error other than end-of-file never leaves its loop, but the worst case is a runaway-task abend, which is visible.
- **The one SQL call** is a read-only dummy, and its SQLCODE is tested.
- **Open, not counted:** epscmort copies the COMMAREA before it tests EIBCALEN. On first entry this either abends or copies junk harmlessly, depending on what CICS passes when there is no COMMAREA. That needs a runtime check before we call it a defect.
- **Observation:** the payment routine divides by the number of years. A zero is never rejected, so it abends.

## Counts

33 COBOL leads read → 1 confirmed / 6 by design / 0 handled elsewhere / 26 noise → not filed.

<aside class="made-with"><span>Made with GitGalaxy</span><br>Paragraph vectors from an existing GitGalaxy scan, compared with 990,624 functions in five languages and with sibling programs in the same estate; every finding traced by hand in the source. Method: <a href="/blog/cics-structural-analysis/">Structural Analysis of CICS Samples</a>.</aside>
