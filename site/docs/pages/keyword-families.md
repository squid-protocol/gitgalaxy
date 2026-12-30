---
title: The keyword families
description: The groups of words and symbols GitGalaxy counts, arranged by the question each one answers about a piece of code.
---
A keyword family is a group of words and symbols that do the same job. `if` in Python, `switch` in Java and `EVALUATE` in COBOL are all ways to make a decision, so all three belong to the **branches** family.

This is what lets one tool describe many languages. Each language has its own list of words, but the families mean the same thing everywhere. The engine has 72 families, each with a written definition. These are the main ones.

## How does it decide?

| Family | What it counts |
|---|---|
| Branches | Places where the code chooses between paths, such as `if` or `case` |
| Short-circuit logic | "And" and "or" operators that can skip their second half |

Many branches in one function mean many paths to understand and test.

## What does it change?

| Family | What it counts |
|---|---|
| State changes | Giving a new value to something that already exists |
| Globals | Values that live as long as the program, and use of its environment settings |
| Immutability | Markers that stop a value from being changed |
| Memory and pointers | Requesting memory, or working with raw addresses |
| Cleanup | Closing files, freeing memory, releasing resources |

## What does it reach outside itself?

| Family | What it counts |
|---|---|
| Input and output | Moving data to or from files, networks and other systems |
| Remote calls | Talking to another process or machine |
| Events | Sending messages, or signing up to receive them |
| Data formats | Reading or writing JSON, XML, CSV and similar |
| Access control | Signing in, checking permissions, granting rights |

These mark the edges of a system. They are often the first place to look when you review security or plan a migration.

## What happens when something goes wrong?

| Family | What it counts |
|---|---|
| Safety | Error handlers, checks and fallbacks |
| Safety bypasses | Places that switch a check off or hide an error |
| Stops | Raising an error or ending the program |
| High-risk actions | Running text as code, starting another program, or destroying a whole data store |

## What happens at the same time?

| Family | What it counts |
|---|---|
| Concurrency | Starting or waiting for work that runs alongside other work |
| Locks | Keeping two threads from changing the same thing at once |
| Delays | Sleeps and timed waits |

## How does it connect to the rest of the code?

| Family | What it counts |
|---|---|
| Public surface | Functions and types that other files can use |
| Encapsulation | Markers that keep something private |
| Imports | Other files and libraries it depends on |

## What did its authors leave behind?

| Family | What it counts |
|---|---|
| Documentation | Structured comments that explain the code |
| Planned work | Notes such as TODO |
| Known weak spots | Notes such as FIXME and HACK |
| Disabled code | Code left inside comments |
| Tests | Test cases, and tests that have been switched off |

A compiler discards comments. GitGalaxy keeps these because they record what the authors knew.

The remaining families cover specialist work, including cryptography, mathematics, user interfaces, dates, text patterns and AI services.

## Some languages say more than others

Rust has a keyword that marks unsafe code. C has no such word, so the same risk is present but never announced. A tool that counts words sees more in a language that has more words for the thing being counted.

For this reason, compare a file with others in the same language first. A low safety count in C and a low safety count in Rust do not mean the same thing.

## How well are they tested?

Each family needs its own rule in each language: 2,899 rules in all. As of 29 December 2026, 1,624 had a test result we are willing to quote, and 1,275 did not. Scores vary widely between rules. We publish [all of them](https://github.com/squid-protocol/gitgalaxy#keyword-validation), including the poor ones.
