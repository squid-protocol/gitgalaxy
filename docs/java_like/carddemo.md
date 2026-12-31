# CardDemo in readable Java

[GitGalaxy](../../README.md) / [docs](../README.md) / [java_like](README.md) / **carddemo**

26 CardDemo programs, 17 screens and 9 batch programs, written as readable Java from their COBOL. Each target passed the
same equivalence cases as the rule-based port: 1,548 screen scenarios (each through `runTask` and through the facade),
162 batch runs and 99 subprogram calls, 51 cases in all. 18 more scenarios have no result to compare with, because the COBOL
reads outside its table there. The reference side is GnuCOBOL with a CICS stub, not z/OS.

The account update (COACTUPC) and the account extract (CBACT01C) were the first two, on 2026-12-12 and 2026-12-11, with their own
plumbing. On the shared classes they went from 1,630 to 1,181 and from 353 to 157 code lines.

## Size

Code lines without comments and blank lines. "Rule-based" is the program's generated service. "Readable" is the target's own
files; the shared classes add 1,456 lines for all screens and 405 for all batch jobs.

| program | what it does | COBOL | rule-based | readable | passed |
|---|---|---|---|---|---|
| [COSGN00C](../../tests/java_targets/carddemo-signon/README.md) | sign-on screen | 172 | 998 | 141 | 92 scenarios |
| [COMEN01C](../../tests/java_targets/carddemo-menu/README.md) | main menu | 213 | 1,105 | 76 | 61 scenarios (2 not judged) |
| [COADM01C](../../tests/java_targets/carddemo-adminmenu/README.md) | administrators' menu | 189 | 1,118 | 53 | 102 scenarios |
| [COUSR00C](../../tests/java_targets/carddemo-userlist/README.md) | user list | 531 | 2,047 | 164 | 88 scenarios |
| [COUSR01C](../../tests/java_targets/carddemo-useradd/README.md) | add a user | 198 | 992 | 99 | 64 scenarios |
| [COUSR02C](../../tests/java_targets/carddemo-userupd/README.md) | change a user | 303 | 1,126 | 89 | 77 scenarios |
| [COUSR03C](../../tests/java_targets/carddemo-userdel/README.md) | delete a user | 251 | 1,066 | 70 | 77 scenarios |
| [COACTVWC](../../tests/java_targets/carddemo-acctview/README.md) | account view | 703 | 2,307 | 235 | 107 scenarios |
| [COCRDLIC](../../tests/java_targets/carddemo-cardlist/README.md) | card list | 1,093 | 2,686 | 536 | 62 scenarios (16 not judged) |
| [COCRDSLC](../../tests/java_targets/carddemo-cardview/README.md) | card view | 642 | 1,947 | 203 | 65 scenarios |
| [COACTUPC](../../tests/java_targets/carddemo-acctupdate/README.md) | account update | 3,368 | 7,216 | 1,181 | 321 scenarios |
| [COCRDUPC](../../tests/java_targets/carddemo-cardupdate/README.md) | card update | 1,194 | 2,807 | 537 | 59 scenarios |
| [COTRN00C](../../tests/java_targets/carddemo-tranlist/README.md) | transaction list | 529 | 2,078 | 168 | 42 scenarios |
| [COTRN01C](../../tests/java_targets/carddemo-tranview/README.md) | transaction view | 231 | 1,192 | 147 | 70 scenarios |
| [COTRN02C](../../tests/java_targets/carddemo-tranadd/README.md) | add a transaction | 614 | 1,723 | 293 | 80 scenarios |
| [COBIL00C](../../tests/java_targets/carddemo-billpay/README.md) | bill payment | 420 | 1,407 | 244 | 98 scenarios |
| [CORPT00C](../../tests/java_targets/carddemo-report/README.md) | report request | 498 | 1,664 | 258 | 83 scenarios |
| [CBTRN02C](../../tests/java_targets/carddemo-posttran/README.md) | daily transaction posting | 619 | 1,352 | 170 | 36 runs |
| [CBACT04C](../../tests/java_targets/carddemo-intcalc/README.md) | interest calculation | 552 | 1,187 | 157 | 27 runs |
| [CBTRN03C](../../tests/java_targets/carddemo-trnrpt/README.md) | transaction report | 545 | 1,313 | 212 | 33 runs |
| [CBSTM03A](../../tests/java_targets/carddemo-cbstm03a/README.md) | account statements (text and HTML) | 784 | 2,793 | 337 | 25 runs |
| [CBSTM03B](../../tests/java_targets/carddemo-cbstm03b/README.md) | file access for the statements | 162 | 508 | 154 | 99 calls |
| [CBACT01C](../../tests/java_targets/carddemo-readacct/README.md) | account extract | 358 | 799 | 157 | 17 runs |
| [CBACT02C](../../tests/java_targets/carddemo-readcard/README.md) | card listing | 129 | 307 | 21 | 8 runs |
| [CBACT03C](../../tests/java_targets/carddemo-readxref/README.md) | card cross-reference listing | 130 | 297 | 21 | 8 runs |
| [CBCUS01C](../../tests/java_targets/carddemo-readcust/README.md) | customer listing | 130 | 355 | 21 | 8 runs |
| **total** | | **14,558** | **42,390** | **5,744** (+ 1,861 shared) | |

- No target has a method over 60 lines or a field backed by raw bytes. (The score reports one in the card update: an enum
  that is called `Field`.)
- Only the shared classes use `cobolrt`. A screen's service names CICS types;
  the rules classes name no runtime, database or CICS type. Two batch runs read the mainframe clock.
- The rule-based services make 47 runtime calls per 100 lines (`tests/tools/java_likeness_score.py`).

## What the translator would need

| piece of the targets | det stage | status |
|---|---|---|
| one session class, screen header and file set for the whole estate | recognise a copybook that every program shares | needs design; pays off in every screen |
| receive, check, show, return as one turn | the pseudo-conversational pattern: EIBCALEN, EIBAID, RETURN TRANSID | needs design; 17 of 17 screens |
| page forward and back as a `Pager` | the STARTBR / READNEXT / READPREV pattern with a screen table | needs design; three lists |
| open, read, check the status, abend as `BatchStep` | the file-status pattern (`APPL-RESULT`) | needs design; 7 of 9 batch programs |
| early returns instead of flags | flow of a flag that is set and tested once | needs design |
| names such as `CardUpdate` and `Rejection` | none | needs judgement |

## Defects the COBOL has

The targets keep them, and each README lists its own. Some matter to a user of the application:

- **Bill payment:** the account is reduced even when the payment could not be written.
- **Interest:** the last account's balance is never updated.
- **Card update:** saving a card blanks its security code.
- **Posting:** a refund uses up the credit limit instead of freeing it.
- **Transaction report:** the first transaction outside the period ends the report without totals.
- **Add a user:** a user ID or password with small letters can never sign on.

## Where the Java differs

Each is outside what the cases can judge, and each target's README says so.

- **Statements:** past the COBOL's table limits (51 cards, 10 transactions a card) the Java stops with an error. The COBOL
  overwrites its own storage there.
- **Menus:** an option such as `1:` counts as 0. By GnuCOBOL's rules it would be 1.
- **Report request:** a date part such as `.5` loses its decimals. The rule-based port rounds it, by assumption.
