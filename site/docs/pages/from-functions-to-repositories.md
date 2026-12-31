---
title: How functions join into a map
description: Functions are linked by the calls between them, then added up into classes, files, folders and the whole repository.
---
The counts for one function show how it is built. To see the architecture, you need to know how the functions fit together.

!film[callgraph-c](Starting from gzread() in zlib, the film follows its calls outward until the whole library is in view: 25 files and 187 functions, joined by 291 calls and 33 includes. Code © Jean-loup Gailly and Mark Adler, zlib license.)

## Two kinds of link

- The **call graph** records which function calls which.
- The **import graph** records which file uses which.

Use them to see [what a change could affect](page:before-a-change). A function called from forty places needs more care than one called from a single place.

## Adding the results up

The counts for each function are combined at every larger scale.

| Level | What you can ask |
|---|---|
| Function | How is it built, and what calls it? |
| Class | Which class changes the most state? |
| File | Which other files depend on this one? |
| Folder | Where are the notes about unfinished work concentrated? |
| Repository | How is the whole codebase put together? |

When a number for a folder looks unusual, you can follow it down to the files and functions behind it.

## What the map leaves out

When several functions share a name and the scan cannot tell which one is meant, it leaves the call out of the graph. It also cannot follow connections made through a web address, a message queue or a configuration file. [Compared with compilers and parsers](page:compared-with-compilers) shows how much is missed.
