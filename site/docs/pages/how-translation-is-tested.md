---
title: How a COBOL translation is tested
description: The original program and its Java version run on the same inputs, and every output is compared.
---
GitGalaxy translates COBOL programs to Java with fixed rules and no AI model, so the same source always gives the same Java. If it meets a statement it cannot translate, it marks the place and the Java stops there with an error. It never guesses.

A translation that compiles can still be wrong. Each one is therefore run beside the original.

## The comparison

The COBOL program and the Java version receive the same inputs, and the results are compared:

- **Batch programs:** every field of every output record, the messages printed, and the return code.
- **Online (CICS) programs:** every screen, and the data passed to the next program.
- **Database programs:** every row of the tables involved.
- **Failures:** the same file or system error is triggered in both, and both must end the same way.

## Evidence levels

Each program gets a level that says how thoroughly it was tested. Each level includes the ones before it.

| Level | What has been shown |
|---|---|
| L1 | The whole program was translated, with nothing left out. |
| L2 | Its output matched the original in every test scenario. |
| L3 | The tests also ran at least a required share of the program's paragraphs, COBOL's named blocks of code. |
| L4 | The tests also took at least a required share of its branches, leaving out those that review showed cannot happen. |
| L5 | Deliberate errors were added to check that the tests catch them, and every one that slipped through has been explained. |

The [definition of each level](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/definition_of_done.md) has the exact rules and shares. The [progress page](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md) has current results.

## What the tests do not show

- **They do not run on a mainframe.** The original runs under GnuCOBOL on Linux, with models of the mainframe services. The [known and suspected differences](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/oracle_assumptions.md) are listed.
- **They cover the inputs tried, not every possible input.**
- **They compare with the original, including its mistakes.** A bug in the COBOL is expected to appear in the Java.

A person has to approve every translated program. No tool does that automatically.
