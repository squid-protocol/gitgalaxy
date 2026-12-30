---
title: The reports a scan writes
description: Six files, what each one is for, and how to ask for only the one you need.
---
A scan writes six files. Most people need one or two of them.

| You want to | Open | Write only this one |
|---|---|---|
| Get to know a codebase | `_galaxy_llm.md`, the architecture brief | `--llm-only` |
| Ask your own questions | `_master.db`, a SQLite database of files, functions and calls | `--db-only` |
| Show findings in a code-scanning tool | `_sarif.json`, in the SARIF format | `--sarif-only` |
| List the project's dependencies | `_sbom.json`, a software bill of materials in the CycloneDX format | `--sbom-only` |
| Keep a full record of the scan | `_audit.json` | `--audit-only` |

The sixth file, `_galaxy_graph.sqlite`, holds the data behind the brief and is written with it.

To ask the database who calls a function, use the commands in [What a change could affect](page:before-a-change). If you write your own queries, note that the `fcall_data` table also holds guesses. Rows whose `step` is `receiver`, `nearest`, `unseen` or `overload` are often wrong.

You can combine the options. `--db-only --sbom-only` writes those two reports and nothing else.

## The 3D view

The [viewer](https://gitgalaxy.io/) draws a repository as an interactive map. It reads a seventh file, which a scan writes only when asked:

```bash
gitgalaxy scan path/to/repository --emit-gpu
```

Drop the resulting `_gpu.json` file onto the viewer page. [Reading the 3D view](page:the-3d-view) explains what you see there.

## What the measurements mean

The reports include measurements such as how much branching a file contains, or how much of it has no error handling. Each one shows where a pattern is concentrated in this repository. A high value shows you where to look first.
