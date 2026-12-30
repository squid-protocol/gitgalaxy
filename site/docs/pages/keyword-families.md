---
title: The keyword families
description: The groups of words and symbols GitGalaxy counts, arranged by the question each one answers about a piece of code.
---
A keyword family is a group of words and symbols that do the same job. `if` in Python, `switch` in Java and `EVALUATE` in COBOL are all ways to make a decision, so all three belong to the **branches** family.

This is what lets one tool describe many languages. Each language has its own list of words, but the families mean the same thing everywhere.

There are !family-count families, listed here by the question they answer about a piece of code. To see the words behind a family in each language, [look it up on the languages page](page:languages).

!families

## Some languages say more than others

Rust has a keyword that marks unsafe code. C has no such word, so the same risk is present but never announced. A tool that counts words sees more in a language that has more words for the thing being counted.

For this reason, compare a file with others in the same language first. A low safety count in C and a low safety count in Rust do not mean the same thing.

## How well are they tested?

Each family needs its own rule in each language: 2,899 rules in all. As of 29 December 2026, 1,624 had a test result we are willing to quote, and 1,275 did not. Scores vary widely between rules. We publish [all of them](https://github.com/squid-protocol/gitgalaxy#keyword-validation), including the poor ones.
