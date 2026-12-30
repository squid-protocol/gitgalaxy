---
title: How we test accuracy
description: The five kinds of test behind the figures on this site, and how far to trust them.
---
GitGalaxy reads code by its patterns and does not compile it, so its results have to be checked against something else. We use five kinds of test, because no single one covers every language or every kind of result.

| What we check | What we compare it with |
|---|---|
| Functions and imports | A parser that reads the same files |
| Calls between functions | A tool built for that language, which works out where each call goes |
| Counts that should match across languages | One small program, written in 60 languages |
| [Keyword families](page:keyword-families) | Code where the right answer is already known |
| Mainframe languages | A list of facts taken from the source by a separate program |

## Two questions, two figures

Most results come as a pair:

- **Found:** of the things that are really there, how many did GitGalaxy report?
- **Right:** of the things GitGalaxy reported, how many are really there?

A tool can do well on one and badly on the other, so we show both.

## Sealed tests for keyword rules

It is easy to write a rule that passes the test you wrote it for. For many keyword rules, an AI model that has not seen the rule writes the test code, including lookalikes that should not match. The test stays sealed until the rule is finished, then it is scored once.

These tests are small. A typical one has eight examples that should match and four that should not. Read a single score as a rough guide.

So far, !measured-rules rules have a score. About 930 of those scores come from sealed tests, and the rest from tests that were not sealed. The [languages page](page:languages) shows which ones.

## Mainframe results need more care

Few mainframe languages have a free parser or compiler to compare with. For the others, a separate program lists what is in the source, such as its functions and calls. AI models check that list without seeing GitGalaxy's answer. We then compare GitGalaxy's answer with the list.

No person has signed off these lists. Results that depend on them are marked with a `*`.

## How far to trust the figures

**Treat them as the best case.** The rules were improved using the same collections of code they are measured on, so your code may score lower. Most call results also come from only one or two projects per language.

Most of the parser and compiler comparisons run again when a change could affect them. If a change to GitGalaxy lowers a result by more than half a percentage point, it is held until someone reviews it.

The [full method](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/validation.md) is on GitHub.
