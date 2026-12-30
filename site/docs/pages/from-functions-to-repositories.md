---
title: How functions join into a map
description: Functions are linked by the calls between them, then added up into classes, files, folders and the whole repository.
---
Reading one function tells you what it does. To see the architecture, you need to know how the functions fit together.

!film[callgraph-c](Starting from gzread() in zlib, the film follows its calls outward until the whole library is in view: 25 files and 187 functions, joined by 291 calls and 33 includes. Code © Jean-loup Gailly and Mark Adler, zlib license.)

## Two kinds of link

- The **call graph** records which function calls which.
- The **import graph** records which file uses which.

They answer the practical question before a change: what else could this affect? A function called from forty places needs more care than one called from a single place.

## Adding the results up

The counts for each function are combined at every larger scale.

| Level | What you can ask |
|---|---|
| Function | What does it do, and what calls it? |
| Class | Which class changes the most state? |
| File | Which other files depend on this one? |
| Folder | Where are the notes about unfinished work concentrated? |
| Repository | How is the whole codebase put together? |

When a number for a folder looks unusual, you can follow it down to the files and functions behind it.

## What the map leaves out

When several functions share a name and the scan cannot tell which one is meant, it leaves the call unlinked. It also cannot follow connections made through a web address, a message queue or a configuration file. [How accurate it is](page:compared-with-compilers) shows how much that matters.
