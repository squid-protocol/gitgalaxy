---
title: "The idea: read structure, not meaning"
description: You can learn how a program is built without compiling it, and without understanding what it is for.
---
Every program is made of the same few actions. It makes decisions, changes data, reads and writes files, handles errors, and calls other code. Languages spell these actions differently, but nearly all of them have words or symbols for them.

GitGalaxy reads those words. It sorts them into groups called [keyword families](page:keyword-families) and counts them in every function. The counts show how the code is built: where the decisions are made, where data leaves the program, what is protected against failure and what is not.

That is what we mean by extracting architecture. The design is already written in the code. The scan collects it into a form you can read.

## Where the idea came from

It comes from biology. GitGalaxy's creator, Joe Esquibel, used a tool called BLAST every day as a scientist. BLAST searches enormous collections of DNA and protein sequences. Comparing every letter exactly would take too long, so it looks for short matching pieces first and works outward from those. It can miss a match, but it is fast enough to use on everything.

BLAST can also find a gene's relatives without knowing what the gene does. GitGalaxy applies the same thinking to code. Break it into small comparable pieces, and you can study and compare it without knowing its purpose.

The comparison has a limit. BLAST compares pieces in order and calculates how likely a match is to be chance. GitGalaxy counts pieces and ignores their order, so its results do not carry that kind of score.

## Why not use a compiler?

Compilers and parsers read code exactly, and for many jobs they are the right tool. They need a separate grammar for each language, though, and often a project that is complete enough to build. Large systems rarely cooperate. They mix languages, and parts of them are old, broken or missing pieces.

GitGalaxy gives up some precision to read all of it the same way. If you need the exact type of a variable, use a compiler. If you need to know how a million lines fit together, start here.

## Why not ask an AI model?

A model can explain code well, but a large repository does not fit in what it can read at once, and the same question can get a different answer tomorrow. A scan uses fixed rules. The same code, scanned with the same version and settings, gives the same counts.

The two work well together. The scan supplies the facts, and the model can use them to decide what to read.
