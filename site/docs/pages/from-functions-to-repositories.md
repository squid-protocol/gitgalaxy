---
title: From functions to repositories
description: GitGalaxy measures each function, then adds the results up to classes, files, folders and the whole repository.
---
Everything GitGalaxy reports starts with functions. It finds where each one begins and ends, counts what is inside, and links it to the functions it calls.

## Measuring one function

For each function, the scan counts language keywords and patterns by type: branching, reading and writing files, network access, error handling, concurrency, memory management and others. It also records the function's length and number of parameters.

Those counts describe what a function does without relying on its name. They are grouped the same way in every language, so a function in C can be compared with one in Python.

## Adding the results up

| Level | What you can ask |
|---|---|
| Function | What does it do, and what calls it? |
| Class | Which class changes the most state? |
| File | Which other files depend on this one? |
| Folder | Where are the unfinished-work notes, such as TODO and FIXME, concentrated? |
| Repository | How is the whole codebase put together? |

Because each level is calculated from the one below, you can trace a number for a folder back to the functions that produced it.

## Linking the parts

The scan builds two graphs. The **call graph** records which function calls which. The **import graph** records which file uses which.

Together they answer the practical question before a change: what else could this affect?

## Why it does not compile the code

A compiler gives a more complete answer, but it needs every dependency in place and works on one language at a time. GitGalaxy recognizes patterns in the text instead. It can read a project that no longer builds, or one that mixes several languages, in a single pass.

The cost is precision. [How accurate it is](page:accuracy) shows how much.
