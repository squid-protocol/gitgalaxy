---
title: What GitGalaxy does
description: GitGalaxy reads a code repository and reports what is in it, how the parts connect, and where to look first.
---
Point GitGalaxy at a repository and it finds the functions, the calls between them and the imports between files. It writes the result as reports you can read, query or give to an AI assistant. It does not build or run the code, so it also works on old, incomplete or broken code.

## Try it

GitGalaxy needs Python 3.11 or newer. It is free for noncommercial use. Companies need a commercial license. To arrange a trial, email [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).

```bash
pip install gitgalaxy
gitgalaxy scan path/to/repository
```

[Your first scan](page:first-scan) explains what happens next.

## How it looks at code

The scan sorts the words of each language into [keyword families](page:keyword-families), such as words that make decisions, words that change data and words that handle errors. Counting them shows how each function is built. [Why this works](page:the-idea) without a compiler has a page of its own.

!film[function-c](GitGalaxy reading one function from the zlib library. Each color is a keyword family. Code © Jean-loup Gailly and Mark Adler, zlib license.)

People use it to:

- **Understand an unfamiliar codebase.** The scan writes an [architecture brief](page:first-scan) that names the main files, what depends on them, and where to start reading.
- **See what a change could affect.** [Two commands](page:before-a-change) list the known callers of the function you are about to edit.
- **Check code automatically.** Scans can run in [continuous integration (CI)](page:ci-checks) and fail a build when they find a hardcoded secret.
- **Move COBOL to Java.** Separate tools translate mainframe programs and [test each translation](page:how-translation-is-tested) against the original.

It finds functions in 66 languages and file formats, and that has been [tested in 43 of them](page:results-by-language). Scans average about 20,000 lines per second (764 public repositories, measured December 2026). GitGalaxy runs on your own computer, and your code is not uploaded.

!language-list

## What it does not do

GitGalaxy describes code. It does not score quality or predict bugs. It recognizes code by its patterns and does not compile it, so it misses some functions and some of the calls between them. [Compared with compilers and parsers](page:compared-with-compilers) gives the measured figures.
