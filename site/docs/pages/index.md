---
title: What GitGalaxy does
description: GitGalaxy reads a code repository and reports what is in it, how the parts connect, and where to look first.
---
Point GitGalaxy at a repository and it finds every function, works out which functions call each other and which files import each other, and writes the result as reports you can read, query or give to an AI assistant. It does not build or run the code, so it also works on old, incomplete or broken code.

It does this by sorting the words of each language into [keyword families](page:keyword-families): groups that make decisions, change data, handle errors, reach the network and so on. Counting them shows how each function is built, and [the idea](page:the-idea) works the same way in every language.

!film[function-c](GitGalaxy reading one function from the zlib library. Each color is a keyword family. Code © Jean-loup Gailly and Mark Adler, zlib license.)

People use it to:

- **Understand an unfamiliar codebase.** The scan writes a short architecture brief: what the main files are, what depends on them, and where to start reading.
- **See what a change could affect.** The call graph lists the functions that call the one you are about to edit.
- **Check code automatically.** Scans can run in CI and fail a build when they find a hardcoded secret.
- **Move COBOL to Java.** Separate tools translate mainframe programs and test each translation against the original.

It reads 66 languages down to individual functions, at about 20,000 lines per second on average (764 public repositories, measured December 2026). It runs on your own computer, and your code is not uploaded.

!language-list

## Try it

GitGalaxy needs Python 3.11 or newer. It is free for noncommercial use; companies need a commercial license.

```bash
pip install gitgalaxy
gitgalaxy scan path/to/repository
```

[Your first scan](page:first-scan) explains what happens next.

## What it does not do

GitGalaxy describes code. It does not score quality or predict bugs. It recognizes code by its patterns and does not compile it, so it misses some connections between functions. [How accurate it is](page:compared-with-compilers) gives the measured figures.
