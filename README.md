<div align="center">

# GitGalaxy

### Understand a codebase you did not write, before you change it.

**66 languages read down to the function, at about 20,000 lines per second, with no build.**
GitGalaxy scans a repository without building it and writes an architecture brief and a SQLite knowledge graph, for you
or for your AI agents. For CI it writes SARIF findings (the standard scanner format) and an SBOM (a software bill of
materials). It runs on your machine and installs no dependencies.
It is free for noncommercial use. Companies need a commercial license. To arrange a trial, email
[joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).

<table>
<tr>
<td align="center"><h2>20K</h2></td>
<td align="center"><h2>66</h2></td>
<td align="center"><h2>0</h2></td>
</tr>
<tr>
<td align="center" valign="top"><sub><strong>lines of code per second</strong><br />average over 764 public repositories, 283M lines · 2026-12-13 scan<br /><em><a href="#every-size-in-seconds">chart and source</a></em></sub></td>
<td align="center" valign="top"><sub><strong>languages, down to the function</strong><br />79 recognized · function finding measured in 43<br /><em><a href="#languages">the full list</a></em></sub></td>
<td align="center" valign="top"><sub><strong>install dependencies</strong><br />runs locally, with an offline guard<br /><em><a href="#privacy-and-deployment">privacy</a></em></sub></td>
</tr>
</table>

<a href="#quickstart"><strong>Quickstart</strong></a> ·
<a href="#where-it-fits"><strong>Where it fits</strong></a> ·
<a href="#go-further"><strong>Commands</strong></a> ·
<a href="#what-it-has-found"><strong>Findings</strong></a> ·
<a href="#how-we-validated-it"><strong>Validation</strong></a> ·
<a href="#cics-to-java"><strong>CICS to Java</strong></a> ·
<a href="https://gitgalaxy.io/docs/"><strong>Docs</strong></a> ·
<a href="https://gitgalaxy.io/"><strong>Visualizer</strong></a> ·
<a href="https://pypi.org/project/gitgalaxy/"><strong>PyPI</strong></a> ·
<a href="#license"><strong>License</strong></a>

</div>

---

<a id="quickstart"></a>

## Quickstart

```bash
pip install gitgalaxy                    # zero install dependencies
gitgalaxy scan path/to/repo              # six reports
gitgalaxy scan path/to/repo --llm-only   # just the architecture brief, for you or your agent
```

GitGalaxy needs Python 3.11 or newer. It is free for noncommercial use under the
[PolyForm Noncommercial license](#license), with no key and no signup. Companies need a commercial license. To get one,
or to arrange a trial, email [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io). Set the key it comes with as
`GITGALAXY_LICENSE_KEY`, and the two-line license notice goes away. Versions up to v2.14.2 wait 5 seconds when no key is
set. To skip the wait there, set the variable to `COMMUNITY_FREE_TIER`.

> [!IMPORTANT]
> **If your code or comments contain passwords, a report can too.** GitGalaxy hides the secrets it recognizes, but it
> cannot recognize every one. Treat a report as being as sensitive as the code it describes.
> [What we tested, and what gets through](#secrets-in-reports).

The reports are written to the folder you run from. Start with the one ending in
`_galaxy_llm.md`, the architecture brief. These lines are from the
[brief for FastAPI](https://github.com/squid-protocol/gitgalaxy-raw-output/blob/main/v2.13.0-cf75554968ac/fastapi/fastapi_galaxy_llm.md)
(engine v2.13.0, scanned 2026-12-13), shortened and with the bold removed:

```text
Scope: 1423 analyzed artifact(s), 90718 LOC.
Load-bearing artifact: fastapi/__init__.py -- 567 in-repo importer(s) depend on it.
Top orchestrator: fastapi/routing.py -- pulls in 34 dependencies, the widest assembly point in the scan.

Core function hitlist (heaviest functions)
  get_request_handler   fastapi/routing.py         Impact: 249.8   LOC: 379
  __init__              fastapi/routing.py         Impact: 186.0   LOC: 165
  get_openapi_path      fastapi/openapi/utils.py   Impact: 121.2   LOC: 219
```

"Impact" is structural weight (complexity, arguments and length). It is not a risk score. Hand the brief to an agent with
*"Read this architecture brief, then tell me where to start reading this codebase"*, or ask the scan about one function
with [`gitgalaxy calls`](#go-further). Other modes are `--sarif-only`, `--sbom-only`, `--db-only` and `--audit-only`. See
[Installation](#installation) for the optional extras and CI templates.

The [documentation](https://gitgalaxy.io/docs/) goes on from here: reading the reports, checking what a change could
affect, and running scans in CI.

<a id="how-it-does-it"></a>
<a id="how-it-works"></a>

## How it works

**1. It reads the functions.** GitGalaxy finds each function, counts the language's reserved keywords by family
(I/O, branching, concurrency, memory and so on), and turns those counts into a structural fingerprint that can be
compared across languages and repositories.

<p><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/function-c.gif" width="760" alt="GitGalaxy reading zlib's gzeof(): language detection, each keyword family highlighted and counted, a size and comment pass, then the function's fingerprint"></p>
<sub><strong>What the engine reads in one function</strong>, rendered from real engine output.
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md">The same film in Python, Java and COBOL</a> ·
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/02-07-the-prism.md">how functions are found</a> ·
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/02-08-the-detector.md">how keywords are counted</a></sub>

<a id="call-graph"></a>

**2. It links the functions into a call graph.** The scan works out which function each call refers to and which files
import which. The call graph answers "who calls this function?", and the import graph answers "which files depend on
this one?".

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/callgraph-c.gif"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/callgraph-c.gif" width="760" alt="From one function to the whole call graph of zlib: gzread's calls, a second hop, its file, then 25 files and 187 functions joined by 291 calls and 33 imports"></a></p>
<sub><strong>From one function to the whole program</strong>: zlib's 25 top-level source files, 187 functions, 291 calls and 33 imports,
drawn from the scan's own output (engine of 2026-11-07).
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/function_call_graph.md">How calls are resolved</a> ·
<a href="#call-graph-validation">how accurate it is</a></sub>

Each layer is checked against an independent tool. Function lists are compared with
[Tree-sitter and Universal Ctags](#function-validation), and call links with
[compiler-based tools](#call-graph-validation) (pyan3 for Python). The import graph and its most depended-on files are
compared with Tree-sitter's reading of the same imports. Of the call links GitGalaxy draws that could be checked, 93% to
100% were right, in ten languages. The graph is incomplete: the scan finds 55% to 98% of the calls the compiler-based
tools find, depending on the language (baselines read 2026-12-24). A function with no listed callers may still be called.
The full numbers are in [How it is validated](#how-we-validated-it).

<a id="where-it-came-from"></a>

The idea comes from biology. When I was a scientist, I used the BLAST algorithm every day to understand DNA sequences.
BLAST proved that deep, system-level meaning can be inferred without a build, by analyzing the parts and their structure.
GitGalaxy brings that approach to software.

<a id="what-a-scan-gives-you"></a>
<a id="what-it-does"></a>
<a id="the-scanner"></a>
<a id="one-graph-not-five-separate-tools"></a>
<a id="pick-your-front-door"></a>

## What a scan gives you

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/scan-flow-rainbow.gif"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/scan-flow-rainbow.gif" width="100%" alt="Animation of one real scan: 3,737 files sorted by language, 373 set aside with a reason each, and seven reports written in 42.4 seconds"></a></p>
<sub><strong>One real scan, start to finish.</strong> Every number comes from the scan's own output, and the bar is
its real wall clock.
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md#one-scan-every-language">How it was made</a> ·
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/02-03-aperture-filter.md">why files are set aside</a> ·
<a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/02-01-pipeline-overview.md">the pipeline</a></sub>

| You ask | GitGalaxy gives you |
|---|---|
| *What is this repository made of?* | Language composition and the overall state of the repository, on the first page of the [architecture brief](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/gitgalaxy_architecture_brief.md). |
| *Which files do most others depend on? What depends on this one?* | An import graph and a function call graph, with PageRank (how much depends on it, directly or not), articulation points (files whose removal splits the graph), choke points and cycles. Rankings shift where links are missed. [Call graph](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/function_call_graph.md) · [graph accuracy](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md) · [ask about one function](#go-further) |
| *Where should I read first?* | The heaviest functions and files, ranked, with the ranking formula printed in the report. |
| *Where are unsafe calls, dynamic execution, I/O, concurrency?* | The Structural Surface Profile, 13 measures (called vectors) per file that show where each pattern concentrates. [Vectors](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md) |
| *Which declared dependencies are on disk?* | A CycloneDX SBOM of the dependencies named in manifests, each marked present or missing on disk, plus supply-chain audits. It carries no licenses or hashes, and a version is the one the manifest declares. [SBOM](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/04-02-sbom-generator.md) |
| *Is vendored or copy-pasted code missing an upstream patch?* | Scan `vendor/` and `third_party/` with `--include-vendor --db-only` and search the SQLite graph for functions with the same structure. [Structural Fingerprint Search](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/04-08-structural-fingerprint-search.md) |
| *Which code is high-churn, or owned by one person?* | Refactoring targets ranked by change history and authorship concentration. |
| *Can I query it myself?* | A SQLite knowledge graph of every file, function and edge. |
| *What did the scan skip?* | A list of every file it set aside, and why. |

<details>
<summary><strong>A worked example: curl</strong></summary>

The published scan (engine v2.13.0, 2026-12-13) saw 4,250 files and read 2,148 of them, 248,828 lines, mostly C and Perl.
The brief ranks `lib/easy.c` as the file most others depend on (437 files include it or call a function in it). At the
top of the function list it puts a *Perl* function, `singletest_check` in curl's `tests/runtests.pl` test script (679
lines), ranked in the same list as the C code. The other 49% of the files were set aside. Most of them are files with no
extension, such as the test-case data in `tests/data`. Section 5 of
[the brief](https://github.com/squid-protocol/gitgalaxy-raw-output/blob/main/v2.13.0-cf75554968ac/curl/curl_galaxy_llm.md)
totals them by extension and reason, and the audit manifest lists every file. Run `gitgalaxy scan --llm-only <path>` on
your own clone to make the same brief. The numbers change with the version of curl and of the engine.

</details>

<details>
<summary><strong>The reports: six by default, a seventh with <code>--emit-gpu</code></strong></summary>

| Report | Purpose |
|---|---|
| **Architecture brief** (Markdown) | Compact context for an engineer or an agent, with the formulas and an interpretation prompt inside it |
| **SQLite knowledge graph** | Every file, function and edge, ready to query |
| **Full scan database** (SQLite) | Everything the scan recorded, plus details of CICS (IBM's transaction system), SQL and JCL (mainframe job control) |
| **SARIF** | Findings for CI and security dashboards |
| **CycloneDX SBOM** | Dependency inventory |
| **Forensic audit manifest** (JSON) | Every file seen, read or set aside, for automation and audit |
| **3D visualization data** | Repository topology for the [Visualizer](https://gitgalaxy.io/). Written only with `--emit-gpu` or `--gpu-only` |

</details>

<details>
<summary><strong>What the architecture brief contains, and a second example (IBM's CICS sample)</strong></summary>

The brief is one Markdown file. It covers language composition, network topology (modularity, articulation points,
cyclic density), dependency choke points, the heaviest functions and files, per-file structural signatures, ranked
hitlists, supply-chain audits and refactoring targets. The ranking equations are printed in the report. It ends with
the files the scan set aside.

**cics-genapp** (IBM's CICS COBOL and Db2 sample, engine v2.12.0): 132 of 139 files read, including 44 COBOL files
(31 programs plus copybooks) and 29 JCL files. The brief reads the COBOL wiring with no build. The file most others
depend on is `base/src/lgcmarea.cpy`, the shared COMMAREA copybook (the data CICS programs pass to each other), included by 25 programs, so a change there
reaches all of them. Outside the test programs, the heaviest paragraph is `UPDATE-POLICY-DB2-INFO` in
`base/src/lgupdb01.cbl`.

Briefs for hundreds of public repositories are published unedited in
[gitgalaxy-raw-output](https://github.com/squid-protocol/gitgalaxy-raw-output). This repository's own brief is
regenerated daily:
[`gitgalaxy_architecture_brief.md`](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/gitgalaxy_architecture_brief.md).

</details>

<a id="languages"></a>

<details>
<summary><strong>Languages: 79 recognized, 66 read down to the function</strong></summary>

From the engine's language definitions
([`gitgalaxy/standards/language_standards/`](https://github.com/squid-protocol/gitgalaxy/tree/main/gitgalaxy/standards/language_standards)).
A test keeps this table equal to the registry.

| level | count | languages |
|---|---|---|
| **Split into functions**: full structural extraction, functions with their own signals | 66 | `abap`, `acs`, `ada`, `agc_assembly`, `apex`, `assembly`, `batch`, `bms`, `c`, `clist`, `cobol`, `cpp`, `crystal`, `csd`, `csharp`, `css`, `dart`, `db2_sql`, `dockerfile`, `easytrieve`, `elixir`, `embedded_python`, `erlang`, `fortran`, `fsharp`, `go`, `groovy`, `haskell`, `hcl`, `hlasm`, `html`, `java`, `javascript`, `jcl`, `julia`, `kotlin`, `livecode`, `lua`, `m4`, `makefile`, `matlab`, `nim`, `objective-c`, `ocaml`, `perl`, `php`, `pli`, `postgresql`, `powershell`, `python`, `r`, `rexx`, `ruby`, `rust`, `scala`, `scheme`, `shell`, `solidity`, `sqlite`, `swift`, `tcl`, `typescript`, `yacc`, `yaml`, `zig`, `zscript` |
| **Structural rules, no function split** | 4 | `glsl`, `hlo`, `markdown`, `mlir` |
| **Recognized only**: identified, counted and filtered, no structural rules | 9 | `blp`, `csv`, `json`, `nix`, `pbtxt`, `plaintext`, `proto`, `td`, `xml` |

The validation sections below count 73 code languages, the set with a written definition for each keyword family.
How well each language is *measured* is a separate question. Function finding has been measured in 43 of the 66 (language
sheets read 2026-12-31), and the rest is in
[How it is validated](#how-we-validated-it).

</details>

<a id="where-it-fits"></a>

## Is GitGalaxy a good scanner for your repo?

GitGalaxy is a static analysis tool. It reads explicit calls, written in each language's own syntax. It misses calls that
a framework writes in its own syntax, that a macro generates, or that travel as events, unless support for that form has
been added.

| Fit | Kind of program | Why |
|---|---|---|
| **Strong** | COBOL and CICS estates (an estate is one organization's set of mainframe programs) | The scan records CICS commands, screens, datasets, record layouts, SQL and JCL job flow, each in its own database table |
| **Good** | Command-line tools, libraries, ordinary procedural or object-oriented code | The graph is built from direct calls and imports. It still misses some calls, and it is improving ([how many, by language](#call-graph-validation)) |
| **Good** | Code that does its work through named calls: network services, file I/O | The keyword families are built to see these. File I/O is the best tested |
| **Fair** | Business applications | The structure is visible. The business rules are not |
| **Fair to poor** | Framework-heavy apps (Spring, Django, Rails) | Functions are read, but the framework calls them or supplies them, so a route handler or an injected class can look as if nothing calls it. The calls it makes itself are still linked |
| **Poor** | Heavy macros or runtime metaprogramming | Much of the real code is never written out |
| **Poor** | Event-driven systems and microservices | Links run through topic names, URLs and config, and the graph does not follow them |
| **Poor** | CUDA and WGSL, notebooks, dbt-style SQL pipelines | `.cu`, `.wgsl` and `.ipynb` files are not read at all, and `ref()` links are not followed |

**These ratings are a judgment**, based on the engine's rules, the benchmarks below and test programs of a few lines
each. They are not a measured score per program type. [What GitGalaxy reads well, and what it does not yet](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/what_it_reads_well.md) shows the
test programs, what the scan reported for each, and the open issue if there is one. For routes, the separate
`gitgalaxy check apis` command lists the ones declared in source.

<a id="go-further"></a>

## Go further with a finished scan

A full scan, or one with `--db-only`, leaves a `*_galaxy_master.db` file. Most `gitgalaxy` commands answer one
question from that file or from your Git history, and print a list or a count you can check. None of them changes your code or the scan.

| Command | What it answers | Reads |
|---|---|---|
| [`gitgalaxy calls`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-30-call-neighbourhood.md) † | I am changing this function. Who calls it, and what does it call, up to two calls away? | a scan |
| [`gitgalaxy reach`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-24-reach-sensor.md) | How many files and functions depend on this file? | a scan |
| [`gitgalaxy change`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-26-change-report.md) | Which parts of this commit are one rename repeated, and which touched functions do others depend on? | Git history, and a scan for the callers |
| [`gitgalaxy activity`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-27-activity-sensor.md) | Which files are busy, which are settled, and who looks after them? | Git history |
| [`gitgalaxy libraries`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-25-library-surface.md) | Which libraries does this lean on, and where? | a scan, or two to compare |
| [`gitgalaxy similar`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/02-23-blast-atlas.md) † | Which functions in one scan nearly match, or stand out from, those in another? | two scans, one of them built into an atlas first |
| [`gitgalaxy assess`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/readiness/README.md) | What stands between this COBOL or CICS estate and a Java port? | the source. The translation check needs `gitgalaxy[translator]` |

<sub>† New in v2.14.0. That release also renamed `libsurface` to `libraries`, and moved the scan from its own command, `galaxyscope`, to `gitgalaxy scan`. The [changelog](https://github.com/squid-protocol/gitgalaxy/blob/main/CHANGELOG.md) maps every old name to its new one.</sub>

<details>
<summary><strong>An example: what is near <code>inflate_table</code> in zlib?</strong></summary>

```bash
mkdir zlib-core && cp path/to/zlib/*.[ch] zlib-core/   # the library, without its tests and examples
gitgalaxy scan zlib-core --db-only
gitgalaxy calls zlib-core_galaxy_master.db inflate_table
```

Part of the output, on zlib's development branch:

```text
In other files:
  Callers: 4
    1  infback.c:191  inflateBack  [import]
    1  inflate.c:482  inflate  [import]
    2  gzread.c:187  gz_decomp  [unique, through inflate]
    2  uncompr.c:29  uncompress2_z  [unique, through inflate]
```

The first column is the number of calls away, and the brackets say how the link was found. Read the function's own file
first, then use this list to look further. The list was tested against later fixes in eight repositories. Of the functions a fix
changed in other files, the list held 7% to 27%. That beat random functions from the same directory and
[still missed most of them](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-30-call-neighbourhood.md#how-much-of-a-fix-it-catches).
Across the whole fix, listing nearby functions in the same file did better in five of the eight.

</details>

<a id="what-it-has-found"></a>

## What it has found

Each row links to a study, and the last column is the study's own stated limit.

| Question | What the scan showed | Limit |
|---|---|---|
| [How much of DOOM survives in its ports?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/teardown-of-doom.md) | 53 programs were measured against the 1997 original. The Java port still carries 81% of the original's comment paragraphs. Chocolate Doom's text-menu library turned up inside Eternity (210 of 276 functions) and Odamex (178 of 212), found without reading any names. | One family of programs. A shape match counts only if it beats shuffled decoys. |
| [Can a copied function be found after it is renamed?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md#finding-a-copy-without-its-name) | Each of 572 OpenSSL functions copied into BoringSSL was ranked against all 6,802 BoringSSL functions by structure only. The true copy ranked first 44% of the time. | 44% is first place out of 6,802, with no names. Treat it as a lead for a reviewer. |
| [Do AI coding models leave a signature?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/every-model-has-a-tell.md) | Three models wrote programs for the same ten jobs. A program's closest structural look-alike came from the same model 43 times out of 52 (83%), where guessing gets 27%. | Exploratory. This test was not one of the registered predictions and needs repeating. |
| [What happens when a parser hits syntax it does not know?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/why_gitgalaxy_beats_ast_here.md) | One C# 11 pattern at line 5198 of Roslyn's 14,680-line `LanguageParser.cs` kept the Tree-sitter C# grammar in use until 2026-12-10 from recovering, and it found no functions in the rest of the file. GitGalaxy read the 316 functions there. | One file, and the current grammar reads it. Where a parser works, it is more precise than GitGalaxy. |
| [Can it read code from 1969?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/teardown-of-apollo-11.md) | The Apollo 11 guidance computer source: 171 assembly files, 74,054 lines, 4,786 labeled routines and 4,270 links between them, in 1.28 s. | The routine rule is a heuristic, and 8 of 262 files were not read. |
| [Does code structure predict defects?](https://github.com/squid-protocol/temporal-crucible) | No. A pre-registered test over about 3,550 Git snapshots of curl and nDPI found that per-file structure does not predict defects beyond file size. Two history measures did: recidivism (files fixed before get fixed again) in both, and change entropy (how scattered recent changes were) in curl. | Two C repositories. |
| [Where does it go blind?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md) | curl's count of memory allocations fell from 1,197 to 171 between releases 8.17 and 8.18. curl had wrapped its allocator, and the scan follows no data flow. | A keyword count cannot see through a wrapper. |

More: [every study in the Museum of Code](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/index.md) ·
[every film, explained](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md)

<a id="how-we-validated-it"></a>
<a id="accuracy-measured"></a>
<a id="proof-not-just-claims"></a>
<a id="evidence-not-just-claims"></a>

## How it is validated

The charts below are redrawn from current data. Figures in the text carry the date they were read, so the two can differ.

**How to read the colors.** Bars run worst to best, left to right. Gray is untested or has no score. Where the color is a
score, red is under 50%, amber 50-79%, green 80-97% and blue 98-100%. Read the sample size beside a color: a blue cell
can rest on five or six cases.

Read every number in this section as an **upper bound**, for two reasons.

- **Sampling.** The numbers are measured on pinned open-source code: whole repositories for imports and
  most call links, and sample files copied into the [Language Crucible](https://github.com/squid-protocol/language-crucible)
  for most of the rest. That code probably leaves out some of what each language can
  express, and the engine was tuned on the same code.
- **Rules.** The engine is set up and tuned for each language, and anything its rules are not built to see is
  missed.

Each language has a sheet of seven separate measurements: detection, functions, call links, imports, keyword families,
Rosetta and answer key. Rosetta is the same small program written in every language. An answer key is a checked list of
facts about real source, and only some languages have one. Each measurement carries its value, its sample size, and the tool it was
checked against. There is no overall score. The full record is in
[the validation program](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/validation.md), with the
[methodology](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-01-methodology.md) and the
[known blind spots](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md).

<details>
<summary><strong>Per-language evidence: languages measured on four or more of the seven</strong></summary>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix.svg" width="100%" alt="Per-language evidence for the modern languages measured on four or more of seven measurements: detection, functions, call links, imports, keyword families, Rosetta and answer key"></a></p>

`p` is precision (how much of what the scan reported is right) and `r` is recall (how much of what is there it found).
Languages are grouped by how many of the
seven are measured, which is the amount of evidence and not a score. A cell holds a number, `n/a` or `not measured`.
`n/a` means the question does not apply, since nothing in CSS or YAML calls anything. `not measured` means it has
yet to be done. In the call links column, 11 languages are scored on whether a call reached the right definition, and the other
modern ones only on whether the call was seen. A `*` after a number means only an LLM-reviewed answer key checked it. Every language has a sheet
with the method and the reference tool:
[all language sheets](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_sheets/README.md).

</details>

<details>
<summary><strong>Per-language evidence: legacy and mainframe languages, and what "answer key" means</strong></summary>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix_legacy.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix_legacy.svg" width="100%" alt="Per-language evidence for the legacy and mainframe languages, with the answer-key column and its verification tiers"></a></p>

Few of these languages have a parser or compiler to compare against, so most of their evidence is an **answer key**.
A key is a list of facts about real mainframe source. A separately written reader drafts it, blind LLM reviewers
re-read it, and the engine is then compared with it fact by fact.

- **The reviewers are LLMs, not people, and no field has a human sign-off.** Every number resting on a key carries
  a `*` in all three per-language matrices: no parser, compiler or person confirmed it.
- The key also supplies scores in the other columns, wherever it holds the facts they need. For JCL those are
  658 EXEC steps, the 744 edges they run and 830 resolved DD bindings. BMS (screen definitions) is scored on
  45 maps, CSD (CICS resource definitions) on 104 transactions, PL/I on 8,014 call sites, and COBOL on its paragraphs,
  PERFORM edges and COPY members. Each cell names the key field it was
  scored against.
- The bar under each answer-key cell shows how much of the key is still a draft (gray), how much was checked on a sample (amber)
  or by an LLM (green), and how much is cross-verified (blue).
- Where blind reviewers re-read a sample of a key, the line under the bar gives the upper bound on the key's error
  rate, counted against the key as first drafted.
- "Not measured" means nothing has been checked. It does not mean the engine is wrong. `n/a` means
  the engine's own language standard says the language has no such construct. BMS and CSD call nothing, and CLIST and
  Easytrieve import nothing.
- AGC assembly (the Apollo 11 flight software) has no separately written reader. Its key is what blind Claude and
  Gemini readers wrote from the source without seeing the engine or each other, and its functions and call links are
  graded against the same keys
  ([its status page](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/agc_assembly.md)).

</details>

<details>
<summary><strong>Per-language evidence: sparsely measured languages</strong></summary>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix_sparse.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix_sparse.svg" width="100%" alt="Per-language evidence for the modern languages measured on fewer than four of seven measurements"></a></p>

</details>

<a id="function-validation"></a>

<details>
<summary><strong>Function validation: against Tree-sitter and Universal Ctags</strong></summary>

GitGalaxy's function list is compared with Tree-sitter's and Universal Ctags' on the pinned Language Crucible. The
chart header on each language sheet names the exact tool versions and corpus release. The numbers describe that
setup, not the tools in general.

- **Raw agreement with Tree-sitter** (38 languages, table read 2026-12-29). This counts every disagreement against
  GitGalaxy, including the ones where the parser is wrong. Function precision is 100% in 18
  languages and 99% or better in 26. The lowest are Kotlin (79.3%) and Apex (80.5%). Function recall is 100% in 21
  languages and 99% or better in 26. The lowest are Kotlin (79.3%) and Apex (90.8%). The full table is in
  [the language registry](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/language_standards/__init__.py).
- **Disagreements are read against the real source and given a verdict.** LLM sessions do the reading. A disagreement is not always an engine
  error. Sometimes the parser is the one that is wrong, as an earlier C# grammar was on the Roslyn file above. Of 278 disagreement shapes
  logged, 211 have a verdict and 67 are still open as of 2026-12-31
  ([ledger](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/self_scan/tri_comparison_ledger.json),
  [how a disagreement is investigated](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/self_scan/how_to_investigate_a_discrepancy.md)).
- **The last full audit was 2026-08-30.** Across the 31 languages Tree-sitter could compare then, every
  disagreement was read against the source, and every function GitGalaxy reported turned out to be real. The ledger has grown since, and
  that result is not claimed for the 67 open shapes.
- **Where no comparison tool exists**, a hand-reviewed record stands in
  ([`manual_verification.json`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/self_scan/manual_verification.json)).

**Every language against Tree-sitter.** The top bar is GitGalaxy and the bottom bar is Tree-sitter, for functions, classes
and arguments. The label of the one that scored higher is white: Tree-sitter (`TS`) in 56 cells and GitGalaxy (`GG`) in 22, as of
2026-12-31. For most languages Tree-sitter's recall is 100% by construction, because the expected list is built from its own
reading. The chart scores both tools after the disagreements were read, so a few figures differ from the raw agreement above.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tree_sitter_accuracy_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tree_sitter_accuracy_chart.svg" width="100%" alt="Function recall and precision, class recall and precision, and argument match for every language, GitGalaxy beside Tree-sitter"></a></p>

**Every language against Tree-sitter and Ctags together.** No tool is treated as the truth. Precision here is the share of
one tool's finds that another tool also found, or that a reviewed verdict accepted. LLM sessions give those verdicts. A language only GitGalaxy reads can therefore show 0, because no other tool
was there to confirm it. Those bars are gray, and a white label there is not a win over anything. On this chart a `*` marks a disagreement nobody has ruled on yet.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tri_comparison_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tri_comparison_chart.svg" width="100%" alt="Functions, classes and arguments found in each language by GitGalaxy, Tree-sitter and Universal Ctags, with precision"></a></p>

More: [where it beats a parser](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/why_gitgalaxy_beats_ast_here.md) ·
[where it goes blind](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md).

</details>

<a id="call-graph-validation"></a>

<details>
<summary><strong>Call graph and import graph validation: against compilers, language servers and pyan3</strong></summary>

File-level answers to "what depends on this?" come mainly from the import graph. Function-level answers and
rankings come from the call graph.

- **Whether a call reached the right function is measured in 11 languages**, on pinned real repositories. Seven of the 11
  have one repository each, and most are libraries (baselines read 2026-12-24). The references include libclang for C and
  C++, the TypeScript type checker, scip-java, rust-analyzer and the Go VTA call graph. Python's is pyan3, a static
  analyzer that makes errors of its own.
- **Precision.** The strict figure counts a link as wrong when the reference places the call outside the repository. By that
  count, 93.4% (Rust) to 100.0% (C, TypeScript) of the links GitGalaxy draws with confidence are right. With those calls
  left out, the lowest is 98.3%. Python has only the second kind of figure, 99.9%. A link the reference cannot judge is
  not scored.
- **Recall.** Of the calls the reference finds, GitGalaxy links 55.3% in Kotlin, the lowest, 90.3% in JavaScript and
  97.9% in PHP, the highest. Where several functions could be meant, the scan leaves the call unlinked, except in C,
  where it takes the nearest definition by path. A function's fan-in is undercounted, and a ranking
  such as PageRank can shift where calls are missed.
- **Direct-call recall, in C, C++ and Go.** In these three the reference also lists calls whose text does not settle one
  target. Over direct calls only, recall is 95.5% in Go (3,855 of the 4,706 reference links), 83.5% in C++ (2,129 of 3,545)
  and 98.6% in C (4,712 of 12,521), read 2027-01-02. Over every link it is 79.5%, 60.8% and 57.9%. The C figure leaves out
  most calls, mainly to functions that libuv defines once per platform. When those copies are equally near, the scan links
  none of them ([what is left out](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md#per-kind-metrics-8161)).
- **Missed calls are not random.** When last broken down by kind (2026-11-09), operator and conversion calls in C++ were
  missed entirely and constructor calls mostly
  ([graph accuracy](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md)).
- **The import graph is measured in 43 of 73 code languages**, on 60 pinned repositories, against the import statements
  Tree-sitter reads there. The
  [language sheets](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_sheets/README.md) name
  every language not yet measured.

**Every measured language, up to four measurements.** "Call resolution" is the column that says whether a call reached the right
definition. "Callee names" only asks whether the call was seen. 

Python has four recall figures, and they measure different things:

| Recall | What is counted |
|---|---|
| 86.5% (the chart) | Sample files. Calls, decorators and functions passed as values, without 196 links classed as errors of the reference tool |
| 81.8% | The same, with those 196 links left in |
| 69.9% | Flask as a whole repository, counted the same way as the 86.5% |
| 55.0% (the chart's footnote) | Plain calls only, set against all of those links, so it is too low for calls |

"Hub agreement" asks whether the most depended-on files match. It uses 55 of the same 60 repositories, in 42 languages: PageRank is run on
GitGalaxy's import graph and on Tree-sitter's, and the chart shows the overlap of the two top tens and their rank
correlation (Spearman). It tests imports only. The PageRank in a scan also counts calls between files. Go is ranked by package and OCaml
by module, because that is what their imports name. In Go the engine puts a package's whole rank on one file of it, so read
a high-ranking Go file as a sign that its package matters.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/graph_coverage_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/graph_coverage_chart.svg" width="100%" alt="Precision and recall of imports, callee names, call resolution and hub agreement for every measured language, with the unmeasured languages listed"></a></p>

**Call coverage over 965 repositories** (mined 2026-12-09, with three languages redone 2026-12-29). Each bar is all the calls, or imports, mined from real code in one language.
From left to right: dark gray is a form nobody has tested, light gray one outside what the scan promises, red a known gap,
amber one that is partly supported, and blue one with a passing test case. It shows test
coverage and is not an accuracy score.
[The table behind it](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/graph_shapes/coverage.md) ·
[what gets fixed next](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/graph_shapes/priority.md)

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/graph_shapes/coverage.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/graph_shapes/coverage.svg" width="100%" alt="Share of each language's real calls and imports written in a form that is supported, partly supported, a known gap or untested"></a></p>

</details>

<a id="keyword-validation"></a>

<details>
<summary><strong>Keyword validation: how each rule is tested, and how it scored</strong></summary>

Every per-function signal (I/O, regex, time, decorators, bitwise and so on) is a keyword family with a
[written contract](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/signal_contracts.py): 72 families across 73 code languages. A cell in these
charts is one family in one language. The charts carry the current counts. In the first, each cell shows precision over
recall, and the lower of the two sets the color. The second shows which test each cell had. On a computer, open the second or third on
its own and hover over a cell to see what is behind it.

**Accuracy, by the most stringent test each cell has**

[![Keyword families: how much is checked, and how well](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_chart.svg)](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_chart.svg)

<details>
<summary><strong>What each test does</strong></summary>

These are different tests, not levels. A cell shows one result, from the first test in this list that it has. The symbols
are the ones in the second chart.

| Test | What it does |
|---|---|
| **Parser** (●) | A parser (Python `ast`, Tree-sitter) says what each function does, and the family is scored against it. In some languages only the function and type rules are covered. |
| **Model-judged audit** (◆) | A model judges sampled lines of real code against the contract. It finds false alarms only, not misses. The charts do not count its cells while their samples are thin. |
| **Planted constructs** (▲) | Known constructs are planted among fake-outs (comments, strings, identifiers, near misses) and run through the real pipeline ([protocol](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/planted-test-protocol.md)). |
| **Blind set** (■) | Another model writes common forms and lookalikes without seeing the rules. The set stays sealed until the rules are frozen and is scored once ([protocol](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/blind-set-protocol.md)). A cell has about six forms, so read one cell's score as rough. |
| **Decoy only** (gray cell) | The family's keyword is planted in a comment and in a string. The test shows the rule ignores them. It does not measure the family. |
| **Predicted only** (thin ✗ or ✓) | No test was run. A statistical estimate of which rules are likely bad or likely good, made to rank which to check first ([protocol](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/predicted-rating-protocol.md)). |

</details>

<details>
<summary><strong>How to read the scores, and their limits</strong></summary>

- A score is the lower of recall and precision, so a family that finds every construct but also fires on strings does
  not look good. The chart prints every score, including the bad ones.
- A planted score on the set a rule was tuned against is optimistic. The blind-holdout mean is the figure to trust
  ([protocol, section 10](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/planted-test-protocol.md)).
- The estimate (2026-12-29) was tested on cells that already had a blind score, where "bad" means the rule found under
  half of the planted forms. Of the cells it marked ✗, 76% were bad. Of those marked ✓, 21% were. Across all cells it was
  48%. The mark comes mostly from how the same family did in other languages, so it does not count as a test.
- There is one corpus per language, and the parser's reading is an interpretation of each contract. It is not ground
  truth. Cells hatched in the second chart come from repositories that are not pinned and are exploratory
  ([epic #8863](https://github.com/squid-protocol/gitgalaxy/issues/8863)).
- Keywords inside comments are ignored. In 64 languages most families also ignore keywords inside string literals. Some,
  such as the dead-code and debt markers, still count them
  ([#9640](https://github.com/squid-protocol/gitgalaxy/issues/9640)).

</details>

**Summary of all tests, every language against every family**

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_matrix.svg" width="100%" alt="Matrix of every keyword family against every language, colored by how each rule was tested and how it scored"></a></p>

The colors are the same as above, and the symbol in a cell is the test it had. Light gray here also includes first-pass decoy tests, which
the first chart counts as not tested.

**Expanded vocabulary: how deep each rule has been taken**

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/keyword_depth/matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/keyword_depth/matrix.svg" width="100%" alt="Matrix of every keyword family against every language, colored by how far the vocabulary depth ladder has been taken, with each family's hidden-set first-look score"></a></p>

<details>
<summary><strong>The ladder behind this chart, V0 to V6</strong></summary>

The [vocabulary-depth program](https://github.com/squid-protocol/gitgalaxy/issues/12170) takes each family and language
up a ladder: rule only, taxonomy fixed, vocabulary inventoried, blind first set, hidden set scored, reviewed on real
code, locked. The chart shows the highest rung each cell has reached (in the level colors of the CICS to Java chart, not the score colors). It
counts work done and does not claim the rule is correct. Slashed cells are N/A: the language has no rule for that family.

The column on the right is how much of the family's hidden vocabulary the rules found on their first look, before any
fix. It is per family, because a round is scored per family.

[The table behind it](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/keyword_depth/matrix.md). To list the cells at a level:
`python tests/tools/keyword_depth.py ledger cells --level V4 --wave 1`.

</details>

</details>

<a id="rosetta"></a>

<details>
<summary><strong>Cross-language consistency: the same program planted in 61 languages</strong></summary>

The [Keyword Rosetta](https://github.com/squid-protocol/keyword-rosetta) corpus plants the same 12-probe program in
every language (61 languages as of 2026-12-31). The intent is identical, so a difference in what the engine measures
is a difference in the engine or in the language.

- Open engine defects are 0.5% of comparable cells (18 of 3,317, bias report of 2026-12-31).
- Every other cell that differs from the norm has a checked explanation on file, such as a construct the language cannot express.

[![Cross-language variance by metric](https://raw.githubusercontent.com/squid-protocol/keyword-rosetta/main/docs/bias_variance_chart.svg)](https://raw.githubusercontent.com/squid-protocol/keyword-rosetta/main/docs/bias_variance_chart.svg)

</details>

**What it does not claim.** GitGalaxy describes structure. It does not predict defects. In a
pre-registered test, [per-file structure did not predict defects beyond file size](#what-it-has-found)
([hypothesis ledger](https://github.com/squid-protocol/temporal-crucible/blob/main/docs/HYPOTHESES.md)).

---

<a id="every-size-in-seconds"></a>
<a id="real-world-scale"></a>

## Every size, in seconds

[![Engine time against lines of code for the public repositories of the latest batch, log-log](https://raw.githubusercontent.com/squid-protocol/gitgalaxy-raw-output/main/speed_charts/latest/loc_vs_time.png)](https://raw.githubusercontent.com/squid-protocol/gitgalaxy-raw-output/main/speed_charts/latest/loc_vs_time.png)

Every dot is a real public repository. The latest published batch (engine v2.13.0 plus scan-speed fixes, 2026-12-13) read 764
repositories and 283 million lines in 4.0 hours of engine time, an average of 19,477 lines per second.
The time buys function lists, call and import graphs and keyword counts, so it is not comparable with a line counter. The
batch notes do not name the machine. A scan uses all but one CPU core by default. No head-to-head benchmark against
another tool has been run yet. Below about 3,200 lines a scan takes a flat 0.12 s or so.
**Single run, measured 2026-12-13**: Kubernetes, 2.52M analyzed lines, took about 111 s between the first and last
line of its
[scan log](https://github.com/squid-protocol/gitgalaxy-raw-output/tree/main/v2.13.0-cf75554968ac/kubernetes).

---

<a id="what-gitgalaxy-is-and-isnt"></a>

## What GitGalaxy is, and isn't

**GitGalaxy is** a structural scanner for whole repositories. It reads mixed-language code with one set of
measurements, maps the architecture, writes evidence a CI job can consume, and works on code that does not build.

**GitGalaxy is not** a replacement for CodeQL's dataflow analysis, Semgrep's rule ecosystem or a dependency CVE
database. It is not a proof of exploitability, a runtime analyzer or a complete language parser. A high reading on a
vector is not a vulnerability.

| Tool | Primary question |
|---|---|
| **GitGalaxy** | What does this entire repository look like, structurally, and where should attention go first? |
| Tree-sitter | What syntactic structure does this source contain? |
| Ctags | Where are the navigable code entities? |
| Semgrep | Does this code match a specified pattern or taint rule? |
| CodeQL | What data and control relationships can deeper analysis establish? |
| SCA (software composition analysis) and CVE tools | Is this dependency version associated with a known advisory? |

GitGalaxy also uses Git history for churn, contributor concentration and file ownership.

<a id="cics-to-java-ported-then-proven"></a>
<a id="cobol-to-java-ported-then-proven"></a>
<a id="every-port-ships-with-its-evidence"></a>
<a id="cics-to-java"></a>

## CICS to Java, built on the scanner

The scanner reads mainframe code closely enough to support a translator. CICS is IBM's transaction system for COBOL
applications, and an estate is one organization's set of mainframe programs. The translator turns a CICS and batch COBOL estate into a compiling Spring Boot project, then checks
each ported program against the original COBOL and records how strong that check is.

The translator produces:

- **A blocker report first.** [`gitgalaxy assess`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/readiness/README.md)
  runs on your machine and names what stands in the way before any work starts. On two estates the
  translator had never seen, 27 changes each removed a translation blocker, and the first report had already named the
  blocker in
  [26 of them](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/blocker_report_accuracy.md).
  On one of the two, checking behavior after translation then needed four more fixes the report had not named.
- **Deterministic Java.** The same COBOL gives the same Java, with the COBOL kept as comments. What the translator
  cannot do is refused by name.
- **A test harness** that runs your COBOL and the Java on the same inputs and injected faults, and compares what
  they write.
- **An evidence level for every program**, so you can see how strong each check is.
- **A refactor you control.** Choose the Java target, then bring your own model or your own developers. The
  harness says whether a rewrite still behaves the same.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif" alt="Animation of one real run of the CICS to Java pipeline on the CardDemo estate: its kinds of file funnel into the GitGalaxy scan, a blocker report loop counts down the programs still blocked, then verified facts, the Spring Boot project and the Java runtime feed the deterministic Java, which keeps the COBOL as comments, a model rewrites one program into plain Java, and three loops turn: the equivalence harness with its evidence ladder, the rewrite loop and the mutation loop, with what the harness finds looping back to fix the translator and improve the deterministic Java, and with the run's real clock along the bottom"></a></p>
<sub><strong>CICS to Java Translation Workflow, data from one estate.</strong> Every count comes from that run, and the bar is its real clock. The model rewrite is a recorded run from a small experiment. The blocker-report, translator-fix, rewrite and mutation loops are off that clock, and their days are <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/loop_time_estimates.md">estimates</a>. How it is made: <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md#one-estate-cics-to-java">docs/media</a>.</sub>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/java_like/llm_translation_slide_2026-12-11.png"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/java_like/llm_translation_slide_2026-12-11.svg" alt="The approach to translating CICS to Java: how often the Java matched the COBOL for a model alone, the rule-based translator, a model with the test harness, and a model with the harness rewriting the translated Java, with tokens per run"></a></p>
<sub><strong>What the tooling adds when a model writes the Java.</strong> A small experiment on a few programs, one run per model. The method and limits are in <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/README.md#what-the-harness-adds-when-a-model-writes-the-java">the translator's README</a>.</sub>

[![CICS to Java: where we stand](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_status/progress.svg)](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md)

**A worked example:** [Taking Apart AWS CardDemo](https://gitgalaxy.io/blog/carddemo/) is an eight-post series on AWS's
sample credit-card application for the mainframe. It goes from the first scan and the dependency map to the Java
translation, the equivalence tests and the programs that were hardest to port.

**Start with** [the translator's own README](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/README.md)
and [the definition of done](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/definition_of_done.md).

<details>
<summary><strong>How a port is made and checked, and the limits of the check</strong></summary>

- **Ports by rule.** The rule-based backend (`det`) uses fixed translation rules written into GitGalaxy and no AI
  model, so the same COBOL always produces the same Java. Model backends and a model-assisted readability step also
  exist. Each has to be chosen by name on the command line, and none runs by default.
- **Checks the outputs.** Each ported program runs against the original COBOL on the same inputs, and the outputs
  are compared byte for byte on GitGalaxy's own test harness.
- **Records the evidence.** Each program gets an evidence record and an **evidence level** from L0 (inventoried) to
  L6. At L5, every planted bug (a mutant) in a sample is caught by a test or explained; at L6, every possible one is.
- **The limit.** The reference run is GnuCOBOL on Linux. It is not Enterprise COBOL on z/OS, so a matching output is
  evidence at a stated level and is not a guarantee of mainframe behavior. CICS and Language Environment are GitGalaxy's
  own models, written from IBM's documentation. The COBOL side and the Java side share one CICS command specification, so
  a mistake in it would match on both sides. Db2 is the Linux edition, and text is ASCII.
- **Unseen estates need work first.** All the estates are public, and most of the translation rules were built on them.
  On the one estate drawn blind, none of its 29 programs translated whole at first contact, and 25 did after engine work
  ([the record](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/transferability.md)).
- **Translating the code is not migrating the system.** Data migration, scheduling, security rules and cutover are not
  covered.

More: [the equivalence harness](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/05-20-equivalence-harness.md) ·
[ported programs, rule-based and model](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/05-19-proven-cobol-to-java-ports.md) ·
[recipe: equivalence testing](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/cookbook/cobol-equivalence-testing.md) ·
[recipe: estate to Spring Boot](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/cookbook/scaffold-spring-boot.md) ·
[the evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/README.md) ·
[example estates](https://github.com/squid-protocol/cobol_to_java_examples)

</details>

<a id="privacy-and-deployment"></a>

## Privacy and deployment

GitGalaxy runs on your machine. There is no GitGalaxy cloud service, and a scan sends your source code nowhere. One
separate tool, the opt-in model port runner, calls a model API by design. With
`--offline` (or `GITGALAXY_OFFLINE=1`) a socket guard refuses every non-local network call, and a test pins that
behavior. The scan code itself holds no network client, and a test checks that. The optional `tiktoken` extra downloads
its encoding file the first time it is used.

<a id="secrets-in-reports"></a>

**Secrets in reports.** GitGalaxy cannot guarantee that every password, token or key is removed from its output. It is a
static analysis tool, and there is no end to the ways a password can be written into code. If you need a guarantee,
remove secrets with a tool made for that before you scan, and check the reports before you share them. A scan does not
open `.env` and other password files unless you add `--read-env-files`. The [security policy](SECURITY.md) says what we
promise and what we do when we find a leak.

<details>
<summary><strong>What we tested, and what still gets through</strong></summary>

- **Attacks.** In December 2026, 13 AI agents and a model from another vendor tried to get made-up passwords past the
  redaction. We fixed many of the holes they found.
- **A blind test.** A separate AI agent that had not seen the rules then wrote 163 made-up secrets, chosen to be hard. In
  real scans, 9 could still be read in some output, against 15 with v2.14.2. This is not the rate to expect in your code.
- **Password files.** A required test plants 22 kinds of password file, such as `.env`, `.env.staging` and `.netrc`. It
  fails if a scan opens one or if any of their contents reach a report.

These can still get through:

- a plain word used as a password, or a password with nothing near it that says what it is;
- a password that is also the name of a file, a folder or a function;
- a password from a `.env` file that is repeated in your code or comments;
- personal data, such as a card number in a comment;
- the program's own text in files the COBOL translator writes, and log lines that `gitgalaxy logs search` prints or saves.

`gitgalaxy check secrets` and `--fail-on-secrets` report fewer kinds of secret than the reports hide, so a passing build
does not mean the code holds none. [Known limits](https://gitgalaxy.io/docs/accuracy/known-limits/) has the full list.

</details>

<details>
<summary><strong>Offline guarantee, command by command</strong></summary>

A guarantee here means the socket guard
([`offline.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/readiness/offline.py)) refuses
every non-local network call with `OfflineViolation`, in the main process and in spawn-start workers, and a test
pins it.

| Command | Offline status |
|---|---|
| `gitgalaxy assess` | Guaranteed. It always runs under the guard. |
| `gitgalaxy scan <path> --offline` (or `GITGALAXY_OFFLINE=1`) | Guaranteed under the guard. Without the opt-in the guard is off. |
| Every command in the list below, with `--offline` (or `GITGALAXY_OFFLINE=1`) | Guaranteed under the guard. Each is pinned by a test, except `similar`, which uses the same flag and guard. |
| The spec browsers (`python -m gitgalaxy.standards.cics`, `python -m gitgalaxy.standards.cobol`: `emit`, `check`, `regen`) | No guard. They read no repository and import no network module. |
| Maintainer scripts under `tests/tools/` | No guard. They are development tooling, and some fetch corpora or call GitHub by design. |

Commands guaranteed with `--offline`:

- the completeness report (`completeness_report`) and the forensic audit recorder (`audit_recorder`), each run as
  `python -m`;
- the three cobol_to_cobol reporters (`cobol_system_limits_reporter`, `cobol_jcl_auditor`, `cobol_graveyard_finder`)
  and the four forges (`cobol_schema_forge`, `cobol_jcl_forge`, `cobol_dag_architect`, `cobol_compiler_forge`);
- the three supply-chain commands (`vault_sentinel`, `import_policy_gate`, `binary_anomaly_detector`);
- the two log scanners (`pii_leak_hunter`, `log_scanner`);
- the ETL unpacker and the microservice slicer (`cobol_etl_unpacker`, `cobol_microservice_slicer`);
- the `gitgalaxy` sensor subcommands (`reach`, `calls`, `libraries`, `activity`, `change`, `evolution`, `similar`) and the
  API network map (`full_api_network_map`);
- the cobol_to_java forges and guardrail (`cobol_to_java_api_contract_forge`, `cobol_to_java_spring_forge`,
  `cobol_to_java_service_forge`, `cobol_to_java_guardrail`), the test forge, the batch harness and proof reach
  (`cobol_to_java_test_forge`, `batch_test_harness`, `proof_reach`);
- the two COBOL controllers (`gitgalaxy cobol refractor`, `gitgalaxy cobol to-java`). The `--scan` child of the first inherits the guard.

Two things are refused by name when offline.

- **The tiktoken `cl100k_base` download.** Token mass, the size of the code in model tokens, is left NULL. Point `TIKTOKEN_CACHE_DIR` at a cache that holds
  the encoding to keep it.
- **The opt-in LLM port runner.** It calls a model API by design, so `port_runner --offline` exits and names the
  reason. The maintainer tools that drive it refuse in the same way (the porting loop's `run` and `run-many`,
  `strengthen run`, `det_refine run` and `trial.py run`). Their reporting commands run under the guard.

</details>

<a id="installation"></a>

## Installation

```bash
pip install gitgalaxy                # zero install dependencies
pip install "gitgalaxy[full]"        # + tiktoken, pyyaml
pip install "gitgalaxy[translator]"  # + tree-sitter-language-pack, for the CICS to Java translator
```

Every scan option and environment variable is in the [command reference](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/01-02-galaxyscope-cli-reference.md).
CI templates are provided for GitHub Actions, GitLab CI, Bitbucket Pipelines and Azure Pipelines in
[`templates/`](https://github.com/squid-protocol/gitgalaxy/tree/main/templates), with a
[guide to the GitHub Action](https://github.com/squid-protocol/gitgalaxy/blob/main/github-action-readme.md).

<details>
<summary><strong>Zero-dependency mode: what is identical and what is missing</strong></summary>

A plain `pip install gitgalaxy` pulls in nothing, for environments where every third-party package is a
supply-chain question. Scans still run. Every structural signal, dependency edge, degree count, PageRank,
betweenness, closeness, average path length, modularity, cyclic density, articulation point and assortativity figure
is computed natively and is the same as with the extras installed.

Two things need the optional extras. Token mass and read cost need `tiktoken`. YAML config and OpenAPI parsing need
`pyyaml`. A metric that was not computed is reported as absent (`n/a` or NULL), never as a zero. Each output says
when a scan ran in this mode, and
[`zero_dependency_mode.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/zero_dependency_mode.md)
lists the differences field by field.

There is no malware classifier. It was removed on 2026-11-20
([#8430](https://github.com/squid-protocol/gitgalaxy/issues/8430)), with the research still open
([#96](https://github.com/squid-protocol/gitgalaxy/issues/96)).

</details>

<a id="repository-map"></a>
<a id="explore-further"></a>

## Repository map

Every folder with a README links up to its parent and down to its children, so you can start here and reach all of
them.

| If you want | Read |
|---|---|
| the engine's code, folder by folder | [`gitgalaxy/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/README.md) |
| the tools built on the engine, including the translator | [`gitgalaxy/tools/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/README.md) |
| where each document lives | [`docs/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/README.md) |
| how the engine is tested | [`tests/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/tests/README.md) |
| the gitgalaxy.io site and visualizer source | [`site/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/site/README.md) |
| pinned requirement files for CI | [`templates/requirements/README.md`](https://github.com/squid-protocol/gitgalaxy/blob/main/templates/requirements/README.md) |
| to contribute, report a vulnerability, or see what changed | [CONTRIBUTING](https://github.com/squid-protocol/gitgalaxy/blob/main/CONTRIBUTING.md) · [SECURITY](https://github.com/squid-protocol/gitgalaxy/blob/main/SECURITY.md) · [CHANGELOG](https://github.com/squid-protocol/gitgalaxy/blob/main/CHANGELOG.md) |

<details>
<summary><strong>Explore further: sibling repositories and reference documents</strong></summary>

| Resource | What it contains |
|---|---|
| [Documentation](https://gitgalaxy.io/docs/) | Using GitGalaxy, how it works, languages, accuracy, security checks and COBOL to Java |
| [Taking Apart AWS CardDemo](https://gitgalaxy.io/blog/carddemo/) | Eight posts on one mainframe application, from first scan to tested Java |
| [The validation program](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/validation.md) | The full validation record: thesis, benchmarks, validity ladder, experiments |
| [Vector reference](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md) · [vector formulas](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vector_formulas.md) | The 13 per-file vectors: names, meaning, evidence and formulas |
| [Museum of Code](https://squid-protocol.github.io/gitgalaxy/museum-of-code/) | Teardowns of real codebases (Apollo 11, DOOM, Linux, Kubernetes, SQLite and more) |
| [Language Crucible](https://github.com/squid-protocol/language-crucible) | Cross-language benchmark corpus |
| [Keyword Rosetta](https://github.com/squid-protocol/keyword-rosetta) | Planted control corpus and bias reports |
| [Raw Output](https://github.com/squid-protocol/gitgalaxy-raw-output) | Unedited scans of real repositories |
| [Temporal Crucible](https://github.com/squid-protocol/temporal-crucible) | Pre-registered studies over Git history |
| [Population analyses](https://github.com/squid-protocol/gitgalaxy-population-analyses) | Statistics over the raw-output scan population: archetype clustering and distributions |
| [Evidence report](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/evidence_report/README.md) · [definition of done](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/definition_of_done.md) | Per estate, an evidence level per program, regenerated nightly and when its sources change |
| [Porting loop](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/porting_loop.md) · [mutation testing](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/mutation_testing.md) · [CICS crucible](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/cics_crucible.md) · [statement inventory](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/statement_inventory.md) | How ports are written and checked, how strong each check is, and the CICS trap corpus |
| [CICS to Java examples](https://github.com/squid-protocol/cobol_to_java_examples) | Mainframe estates taken through the pipeline to compiling Spring Boot projects |
| [Distribution telemetry](https://github.com/squid-protocol/squid-telemetry) | Public fetch metrics across GitHub, GitLab and PyPI, regenerated daily |
| [Visualizer](https://gitgalaxy.io/) | Browser-based repository visualization, on data you supply locally |

</details>

<a id="license"></a>

## License

Copyright (c) 2026 Joe Esquibel.

GitGalaxy is distributed under the
[PolyForm Noncommercial License 1.0.0](https://github.com/squid-protocol/gitgalaxy/blob/main/LICENSE). You may use
it for personal projects, research, teaching and other noncommercial purposes. Use by or for a
company needs a commercial license. The source is public, and this is not an open-source license. To get a commercial
license or arrange a trial, email [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).

Product names belong to their owners. GitGalaxy is not affiliated with or endorsed by them.
