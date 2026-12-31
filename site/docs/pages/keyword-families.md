---
title: The keyword families
description: The groups of words and symbols GitGalaxy counts, arranged by the question each one answers about a piece of code.
---
A keyword family is a group of words and symbols that do the same job. `if` in Python, `switch` in Java and `EVALUATE` in COBOL are all ways to make a decision, so all three belong to the **branches** family.

This is what lets one tool describe many languages. Each language has its own list of words, but the families mean the same thing everywhere.

There are !family-count families, listed here by the question they answer about a piece of code. To see the words behind a family in each language, [look it up on the languages page](page:languages).

!families

## Some languages say more than others

Rust has a keyword that marks unsafe code. C has no such word, so the same risk is present but never announced. GitGalaxy counts words, so it sees more unsafe code in Rust than in C even where the risk is the same.

For this reason, compare a file with others in the same language first. A low safety count in C and a low safety count in Rust do not mean the same thing.

## How well are they tested?

Each family needs its own rule in each language. So far, !measured-rules rules have a measured score, and the scores vary widely. The [languages page](page:languages) shows every one, including the poor ones. [How we test accuracy](page:how-we-test) explains where they come from.
