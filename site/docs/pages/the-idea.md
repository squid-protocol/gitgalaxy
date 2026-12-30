---
title: Why it reads structure
description: You can learn how a program is built without compiling it, and without understanding what it is for.
---
Every program is made of the same few actions. It makes decisions, changes data, reads and writes files, handles errors, and calls other code. Languages spell these actions differently, but nearly all of them have words or symbols for them.

GitGalaxy reads those words. It sorts them into groups called [keyword families](page:keyword-families) and counts them in every function. The counts show how the code is built: where the decisions are made, where data leaves the program, what is protected against failure and what is not.

The scan collects these counts into reports you can read.

## Where the idea came from

It comes from biology. GitGalaxy's creator, Joe Esquibel, used a tool called BLAST every day as a scientist. BLAST searches enormous collections of DNA and protein sequences. Comparing every letter exactly would take too long, so it looks for short matching pieces first and works outward from those. It can miss a match, but it is fast enough to use on everything.

BLAST can also find a gene's relatives without knowing what the gene does. GitGalaxy applies the same thinking to code. Break it into small comparable pieces, and you can study and compare it without knowing its purpose.

The comparison has a limit. BLAST compares pieces in order and calculates how likely a match is to be chance. GitGalaxy counts pieces and ignores their order, so its results do not carry that kind of score.

## Why not use a compiler?

Compilers and parsers read code exactly, and for many jobs they are the right tool. Many of them handle one language, though, and compilers usually need a project that is complete enough to build. Large systems mix languages, and some parts are old, broken or incomplete.

GitGalaxy gives up some precision to read all of it the same way. Use a compiler when you need something exact, such as the type of a variable.

## Why not ask an AI model?

A model can explain code well, but a large repository does not fit in what it can read at once, and the same question can get a different answer tomorrow. A scan uses fixed rules. The same code, scanned with the same version and settings, gives the same counts.

You can also give a model the scan's reports, so that it can decide what to read.
