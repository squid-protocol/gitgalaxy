<div align="center">

# GitGalaxy

### 66 languages read down to the function, at about 20,000 lines per second, with no build.

GitGalaxy scans a repository without building it and writes an architecture brief, a SQLite knowledge graph,
SARIF findings for CI and an SBOM (a list of its dependencies), for you or for your AI agents. It runs on your machine and installs no dependencies.
It is free for noncommercial use, and a company needs a commercial license.

<table>
<tr>
<td align="center"><h2>20K</h2></td>
<td align="center"><h2>66</h2></td>
<td align="center"><h2>0</h2></td>
</tr>
<tr>
<td align="center" valign="top"><sub><strong>lines of code per second</strong><br />average over 764 public repositories, 283M lines · batch of 2026-12-13<br /><em><a href="#every-size-in-seconds">speed model and source</a></em></sub></td>
<td align="center" valign="top"><sub><strong>languages, down to the function</strong><br />79 recognized<br /><em><a href="#languages">the full list</a></em></sub></td>
<td align="center" valign="top"><sub><strong>install dependencies</strong><br />runs locally, with an offline guard<br /><em><a href="#privacy-and-deployment">privacy</a></em></sub></td>
</tr>
</table>

<a href="#quickstart"><strong>Quickstart</strong></a> ·
<a href="#where-it-fits"><strong>Where it fits</strong></a> ·
<a href="#go-further"><strong>Commands</strong></a> ·
<a href="#what-it-has-found"><strong>Findings</strong></a> ·
<a href="#how-we-validated-it"><strong>Validation</strong></a> ·
<a href="https://squid-protocol.github.io/gitgalaxy/"><strong>Docs</strong></a> ·
<a href="https://gitgalaxy.io/"><strong>Visualizer</strong></a> ·
<a href="https://pypi.org/project/gitgalaxy/"><strong>PyPI</strong></a> ·
<a href="#license"><strong>License</strong></a>

</div>

---

<a id="quickstart"></a>

## Quickstart

```bash
pip install gitgalaxy                              # zero install dependencies
export GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER" # free tier, for noncommercial use
gitgalaxy scan path/to/repo                           # six reports (--emit-gpu adds the 3D viewer's)
gitgalaxy scan path/to/repo --llm-only                # just the architecture brief, for you or your agent
```

GitGalaxy needs Python 3.11 or newer. The free-tier key is for noncommercial use under the
[PolyForm Noncommercial license](#license). It is the same string for everyone, with no signup. With it the scan
prints a noncommercial-use notice to stderr and starts at once. Without a key the scan still runs, after a license notice and a 5-second wait. A company gets a commercial key from [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).

The reports are written to the folder you run from. Start with the one ending in
`_galaxy_llm.md`, the architecture brief. Hand it to an agent with *"Read this architecture brief, then tell me where to start reading this
codebase"*. The brief carries its own interpretation prompt, so the model does not have to guess what the numbers
mean. Other modes are `--sarif-only`, `--sbom-only`, `--db-only`, `--gpu-only` and `--audit-only`. See
[Installation](#installation) for the optional extras and CI templates.

<a id="how-it-does-it"></a>
<a id="how-it-works"></a>

## How it works

**1. It reads the functions.** GitGalaxy finds each function, counts its language keywords by family (I/O, branching,
concurrency, memory and so on), and turns those counts into a fingerprint that can be compared across languages and
repositories.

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

We checked the links against compiler-based tools in ten languages and the pyan3 analyzer in Python, mostly on one
library per language. In the ten, 93% to 100% of the links that could be checked were right. The graph holds 55% to 98%
of the calls those tools find (baselines read 2026-12-24). A link you see is usually real. A missing link proves nothing.

<a id="where-it-came-from"></a>

The idea comes from biology. GitGalaxy's creator, Joe Esquibel, used BLAST every day as a scientist. BLAST breaks a
DNA or protein sequence into short words, finds where those words match across millions of other sequences, and
extends the matches. You can find a gene's relatives without knowing what the gene does. GitGalaxy breaks every
function into the same structural words, so code can be compared without reading its names and without a compiler.

<details>
<summary><strong>Where the BLAST comparison holds, and where it stops</strong></summary>

It holds for the search strategy. Break the input into small comparable units, index them, and find relatives by
shared units instead of by name ([the search strategy, in full](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/03-01-claim-1-search-strategies.md)).

It stops at the statistics. BLAST aligns ordered sequences and gives each match a significance score. A GitGalaxy
fingerprint is a set of counts with no order, so there is no alignment step and no equivalent of BLAST's E-value.
Matching instead has to beat shuffled decoys, and we measured the hit rates
([finding a copy without its name](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md#finding-a-copy-without-its-name)).

</details>

<a id="where-it-fits"></a>

## Where it fits, and where it doesn't

Ask one question of your program. **Can you follow a feature by reading explicit calls?** If so, expect a useful map. If you need the
framework manual or the deployment config to follow it, expect gaps.

| Fit | Kind of program | Why |
|---|---|---|
| **Strong** | COBOL and CICS estates | The scan also records CICS commands, screens, datasets, record layouts, SQL and JCL job flow, each in its own database table |
| **Good** | Command-line tools, libraries, ordinary procedural or object-oriented code | The graph is built from direct calls and imports. It still misses some: 2% to 45% of calls in the ten languages checked against compiler-based tools |
| **Good** | Code that does its work through named calls: network services, file I/O | The keyword families are built to see these. File I/O is the best tested |
| **Fair** | Business applications | The structure is visible. The business rules are not |
| **Fair to poor** | Framework-heavy apps (Spring, Django, Rails) | Functions are read, but the framework calls them or supplies them, so a route handler or an injected class can look as if nothing calls it. The calls it makes itself are still linked |
| **Poor** | Heavy macros or runtime metaprogramming | Much of the real code is never written out |
| **Poor** | Event-driven systems and microservices | Links run through topic names, URLs and config, and the graph does not follow them |
| **Poor** | CUDA and WGSL, notebooks, dbt-style SQL pipelines | `.cu`, `.wgsl` and `.ipynb` files are not read at all, and `ref()` links are not followed |

If two rows apply, go by the lower one. **These ratings are our judgment**, from the engine's rules, the benchmarks
below and test programs of a few lines each. They are not a measured score per program type. [What GitGalaxy reads well, and what it does not yet](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/what_it_reads_well.md) shows the
test programs, what the scan reported for each, and the open issue if there is one. For routes, the separate
`gitgalaxy check apis` command lists the ones declared in source. Missed calls also vary by
language ([call recall](#call-graph-validation)).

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
| *What is load-bearing? What breaks if I change this?* | An import graph and a function call graph, with PageRank (how much depends on it, directly or not), articulation points (files whose removal splits the graph), choke points and cycles. Rankings shift where links are missed. [Call graph](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/function_call_graph.md) · [graph accuracy](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md) · [ask about one function](#go-further) |
| *Where should I read first?* | The heaviest functions and files, ranked, with the ranking formula printed in the report. |
| *Where are secrets, unsafe calls, dynamic execution, I/O, concurrency?* | The Structural Surface Profile, 13 measures per file that show where each pattern concentrates. [Vectors](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md) |
| *What dependencies are actually on disk?* | A CycloneDX SBOM from the scan itself, plus supply-chain audits. [SBOM](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/04-02-sbom-generator.md) |
| *Is vendored or copy-pasted code missing an upstream patch?* | Scan `vendor/` and `third_party/` with `--include-vendor --db-only` and run BLAST-style Structural Fingerprint Search over the SQLite graph. [Structural Fingerprint Search](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/04-08-structural-fingerprint-search.md) |
| *Which code is high-churn, or owned by one person?* | Refactoring targets ranked by change history and authorship concentration. |
| *Can I query it myself?* | A SQLite knowledge graph of every file, function and edge. |
| *What did the scan skip?* | A list of every file it set aside, and why. Nothing is dropped silently. |

<details>
<summary><strong>A worked example: curl</strong></summary>

With engine v2.12.0 (published 2026-11-07), the scan saw 4,250 files and read 1,105 of them
as code, 237,991 lines across C, Perl, Python, Shell and M4. The brief ranks `lib/mprintf.c` as the file most
others depend on (411 inbound connections). At the top of the function list it puts a *Perl* function, `APPEND_imap`
in curl's `ftpserver.pl` test script (1,672 lines), ranked in the same list as the C code. The other 74% of
the files were set aside: about 1,950 test-case data files in `tests/data`, about 900 documentation pages and 129
example programs. Section 5 of the brief totals them by extension and reason, and the audit manifest lists every
file. Clone curl and run `gitgalaxy scan --llm-only <path>` to reproduce it.

</details>

<details>
<summary><strong>The seven reports</strong></summary>

| Report | Purpose |
|---|---|
| **Architecture brief** (Markdown) | Compact context for an engineer or an agent, with the formulas and an interpretation prompt inside it |
| **SQLite knowledge graph** | Every file, function and edge, ready to query |
| **Full scan database** (SQLite) | Everything the scan recorded, plus CICS, SQL and JCL details |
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
depend on is `base/src/lgcmarea.cpy`, the shared COMMAREA copybook, included by 25 programs, so a change there
reaches all of them. Outside the test programs, the heaviest paragraph is `UPDATE-POLICY-DB2-INFO` in
`base/src/lgupdb01.cbl`.

Briefs for hundreds of public repositories are published unedited in
[gitgalaxy-raw-output](https://github.com/squid-protocol/gitgalaxy-raw-output). This repository's own brief is
regenerated after every merge:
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
How well each language is *measured* is a separate question, answered in
[How we validated it](#how-we-validated-it).

</details>

<a id="go-further"></a>

## Go further with a finished scan

A full scan, or one with `--db-only`, leaves a `*_galaxy_master.db` file. Most `gitgalaxy` commands ask it, or your Git
history, one question at a time, and print a list or a count you can check. None of them changes your code or the scan.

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

**An example.** What is near `inflate_table` in zlib?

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
first, then use this list to look further. We tested it on later fixes in eight repositories. Of the functions a fix
changed in other files, the list held 7% to 27%. That beat random functions from the same directory and
[still missed most of them](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-30-call-neighbourhood.md#how-much-of-a-fix-it-catches).
Across the whole fix, listing nearby functions in the same file did better in five of the eight.

**In development: `gitgalaxy evolution`**, a one-page history of a repository: how it grew, where the work went and which
functions keep needing repair. It is not in the package yet
([#8715](https://github.com/squid-protocol/gitgalaxy/issues/8715)).

<a id="what-it-has-found"></a>

## What it has found

We point the engine at questions to find out what it is good for. Each row links to the study, and the last column
is the study's own stated limit.

| Question | What the scan showed | Limit |
|---|---|---|
| [How much of DOOM survives in its ports?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/teardown-of-doom.md) | 53 programs were measured against the 1997 original. The Java port still carries 81% of the original's comment paragraphs. Chocolate Doom's text-menu library turned up inside Eternity (210 of 276 functions) and Odamex (178 of 212), found without reading any names. | One family of programs. A shape match counts only if it beats shuffled decoys. |
| [Can a copied function be found after it is renamed?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md#finding-a-copy-without-its-name) | Each of 572 OpenSSL functions copied into BoringSSL was ranked against all 6,802 BoringSSL functions by structure only. The true copy ranked first 44% of the time. | 44% is first place out of 6,802, with no names. Treat it as a lead for a reviewer. |
| [Do AI coding models leave a signature?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/every-model-has-a-tell.md) | Three models wrote programs for the same ten jobs. A program's closest structural look-alike came from the same model 43 times out of 52 (83%), where guessing gets 27%. | Exploratory. This test was not one of the registered predictions and needs repeating. |
| [What happens when a parser hits syntax it does not know?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/why_gitgalaxy_beats_ast_here.md) | One C# 11 pattern at line 5198 of Roslyn's 14,680-line `LanguageParser.cs` stops Tree-sitter from recovering, and it reports no functions for the rest of the file. GitGalaxy reads the 316 functions in that region. | Where a parser works, it is more precise than GitGalaxy. |
| [Can it read code from 1969?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/teardown-of-apollo-11.md) | The Apollo 11 guidance computer source: 171 assembly files, 74,054 lines, 4,786 labeled routines and 4,270 links between them, in 1.28 s. | The routine rule is a heuristic, and 8 of 262 files were not read. |
| [Does code structure predict defects?](https://github.com/squid-protocol/temporal-crucible) | No. A pre-registered test over about 3,550 Git snapshots of curl and nDPI found that per-file structure does not predict defects beyond file size. Two history measures did: recidivism (files fixed before get fixed again) in both, and change entropy (how scattered recent changes were) in curl. | Two C repositories. |
| [Where does it go blind?](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md) | curl's count of memory allocations fell from 1,197 to 171 between releases 8.17 and 8.18. curl had wrapped its allocator, and the scan follows no data flow. | A keyword count cannot see through a wrapper. |

More: [every study in the Museum of Code](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/museum-of-code/index.md) ·
[every film, explained](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/how-it-works.md)

<a id="how-we-validated-it"></a>
<a id="accuracy-measured"></a>
<a id="proof-not-just-claims"></a>
<a id="evidence-not-just-claims"></a>

## How we validated it

The charts are live, and the figures in the text are from the date given. Open a chart on its own to read it full size.

Read every number in this section as an **upper bound**, for two reasons.

- **Sampling.** The numbers are measured on our own pinned corpora, mainly the
  [Language Crucible](https://github.com/squid-protocol/language-crucible). That corpus samples each language
  incompletely, and the engine was tuned against it.
- **Rules.** The engine is set up and tuned for each language, and anything its rules are not built to see is
  missed.

Each language has a sheet of seven separate measurements: detection, functions, call links, imports, keyword families,
Rosetta (the same small program written in every language) and, where one exists, an answer key (a checked list of facts
about real source). Each measurement carries its value, its sample size, and the tool it was
checked against. There is no overall score. The full record is in
[the validation program](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/validation.md), with the
[methodology](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/08-01-methodology.md) and the
[known blind spots](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md).

<details>
<summary><strong>Per-language evidence: languages measured on four or more of the seven</strong></summary>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_sheets/matrix.svg" width="100%" alt="Per-language evidence for the modern languages measured on four or more of seven measurements: detection, functions, call links, imports, keyword families, Rosetta and answer key"></a></p>

Blue is better and red is under 50%. `p` is precision and `r` is recall. Languages are grouped by how many of the
seven are measured, which is the amount of evidence and not a score. A cell holds a number, `n/a` or `not measured`.
`n/a` means the question does not apply, since nothing in CSS or YAML calls anything. `not measured` means we still have
to do it. In the call links column, 11 languages are scored on whether a call reached the right definition, and the other
modern ones only on whether the call was seen. A `*` after a number means an LLM oracle was the only thing that checked it. Every language has a sheet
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
  a `*`, in this matrix and in the others: no parser, compiler or person confirmed it.
- The key also supplies scores in the other columns, wherever it holds the facts they need. For JCL those are
  658 EXEC steps, the 744 edges they run and 830 resolved DD bindings. For the others they are BMS's 45 maps,
  CSD's 104 transactions, PL/I's 8,014 call sites, and COBOL's paragraphs, PERFORM edges and COPY members. Each cell names the key field it was
  scored against.
- The bar under each answer-key cell shows how much of the key is cross-verified and how much is still a draft.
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

- **Raw agreement with Tree-sitter** (38 languages, table read 2026-12-29). Function precision is 100% in 18
  languages and 99% or better in 26. The lowest are Kotlin (79.3%) and Apex (80.5%). Function recall is 100% in 21
  languages and 99% or better in 26. The lowest are Kotlin (79.3%) and Apex (90.8%). The full table is in
  [the language registry](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/language_standards/__init__.py).
- **Disagreements are read against the real source and given a verdict.** A disagreement is not always an engine
  error. Sometimes the parser is the one that is wrong, as in the Roslyn file above. Of 278 disagreement shapes
  logged, 210 have a verdict and 68 are still open as of 2026-12-24
  ([ledger](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/self_scan/tri_comparison_ledger.json),
  [how a disagreement is investigated](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/self_scan/how_to_investigate_a_discrepancy.md)).
- **The last full audit was 2026-08-30.** Across the 31 languages Tree-sitter could compare then, we read every
  disagreement, and every function GitGalaxy reported turned out to be real. The ledger has grown since, and
  that result is not claimed for the 68 open shapes.
- **Where no comparison tool exists**, a hand-reviewed record stands in
  ([`manual_verification.json`](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/self_scan/manual_verification.json)).

**Every language against Tree-sitter.** The top bar is GitGalaxy and the bottom bar is Tree-sitter, for functions, classes
and arguments. Tree-sitter scored higher in 58 cells (marked `T`) and GitGalaxy in 23 (marked `G`), as of
2026-12-22. For most languages Tree-sitter's recall is 100% by construction, because the expected list is built from its own
reading. The map scores both tools after the disagreements were read, so a few figures differ from the raw agreement above.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tree_sitter_accuracy_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tree_sitter_accuracy_chart.svg" width="100%" alt="Function recall and precision, class recall and precision, and argument match for every language, GitGalaxy beside Tree-sitter"></a></p>

**Every language against Tree-sitter and Ctags together.** No tool is treated as the truth. Precision here is the share of
one tool's finds that another tool also found. A language only GitGalaxy reads can therefore show 0, because no other tool
was there to confirm it, and a badge there is not a win over anything. On this chart a `*` marks a disagreement nobody has ruled on yet.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tri_comparison_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/tri_comparison_chart.svg" width="100%" alt="Functions, classes and arguments found in each language by GitGalaxy, Tree-sitter and Universal Ctags, with precision"></a></p>

More: [where it beats a parser](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/why_gitgalaxy_beats_ast_here.md) ·
[where it goes blind](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/known_blind_spots.md).

</details>

<a id="call-graph-validation"></a>

<details>
<summary><strong>Call graph and import graph validation: against compilers, language servers and pyan3</strong></summary>

File-level answers to "what breaks if I change this?" come mainly from the import graph. Function-level answers and
rankings come from the call graph.

- **Whether a call reached the right function is measured in 11 languages**, on pinned real repositories. Seven of the 11
  have one repository each, and most are libraries (baselines read 2026-12-24). The references include libclang for C and
  C++, the TypeScript type checker, scip-java, rust-analyzer and the Go VTA call graph. Python's is pyan3, a static
  analyzer that makes errors of its own.
- **Precision.** Of the links GitGalaxy draws with confidence, 93.4% (Rust) to 100.0% (C, TypeScript) are right. That
  counts a link as wrong when the reference places the call outside the repository. Leaving those out, the lowest is
  98.3%. Python has only the second figure, 99.9%. Links the reference has no opinion on are not judged.
- **Recall.** GitGalaxy links from 55.3% (Kotlin) to 90.3% (JavaScript) and 97.9% (PHP) of the calls the reference finds.
  Where several functions could be meant, the scan leaves the call unlinked. The graph is therefore incomplete. A function's fan-in is undercounted, and a ranking
  such as PageRank can shift where calls are missed.
- **Missed calls are not random.** When last broken down by kind (2026-11-09), operator and conversion calls in C++ were
  missed entirely and constructor calls mostly
  ([graph accuracy](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/graph_accuracy.md)).
- **The import graph is measured in 43 of 73 code languages**, on 60 pinned repositories. The
  [language sheets](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_sheets/README.md) name
  every language not yet measured.

**Every language, four measurements.** "Call resolution" is the column that says whether a call reached the right
definition. "Callee names" only asks whether the call was seen. Python's call resolution reads 86.5% because it also counts
decorators and functions passed as values, and leaves out 196 links we class as reference artifacts. With those left in it is
81.8%. These come from a set of sample files. On Flask, kept whole, the 86.5% is 69.9%. The 55.0% in the chart's footnote sets plain calls alone against all of those links, so it is too low for calls.
"Hub agreement" asks whether the most depended-on files match. Go is ranked by package and OCaml
by module, because that is what their imports name. In Go the engine puts a package's whole rank on one file of it, so read
a high-ranking Go file as "this package matters", not "this file does".

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/graph_coverage_chart.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/graph_coverage_chart.svg" width="100%" alt="Precision and recall of imports, callee names, call resolution and hub agreement for every measured language, with the unmeasured languages listed"></a></p>

**Which ways of writing a call are covered.** Each bar is all the calls, or imports, mined from real code in one language.
Light blue is a form with a passing test case, darker blue one that is partly supported (86% of C's calls), red a known
gap, solid gray a form outside what the scan promises, and outlined gray a form nobody has tested. It shows test
coverage and is not an accuracy score.
[The table behind it](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/graph_shapes/coverage.md) ·
[what gets fixed next](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/graph_shapes/priority.md)

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/graph_shapes/coverage.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/graph_shapes/coverage.svg" width="100%" alt="Share of each language's real calls and imports written in a form that is supported, partly supported, a known gap or untested"></a></p>

</details>

<a id="keyword-validation"></a>

<details>
<summary><strong>Keyword validation: 2,899 rules, and how many are tested</strong></summary>

Every per-function signal (I/O, regex, time, decorators, bitwise and so on) is a keyword family with a written
contract ([`signal_contracts.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/standards/signal_contracts.py):
72 families across 73 code languages). There are 2,899 language-by-family rules, and 1,275 of them have
no quotable test yet. The rest are tested on these rungs.

| Rung, best first | Rules (chart of 2026-12-29) | What the test does |
|---|---|---|
| **Parser** (blue cells) | 423, in 48 languages. In 14 of those only the function and type rules are covered | A parser (Python `ast`, Tree-sitter) says what each function does. The family is scored against it on recall and precision, and the cell shows the lower of the two. |
| **Planted constructs** (light green) | 25 with no parser score | Known constructs are planted among fake-outs (comments, strings, identifiers, near misses), run through the real pipeline and scored the same way ([protocol](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/planted-test-protocol.md)). |
| **Blind set** (violet) | 966 with nothing above | Another model writes common forms and lookalikes without seeing the rules. The set stays sealed until the rules are frozen and is scored once ([protocol](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/blind-set-protocol.md)). A cell has about six forms, so read one cell's score as rough. |
| **Decoy only** (gray) | 210 | The family's keyword is planted in a comment and in a string. The test shows the rule ignores them. It does not measure the family. |
| **Not tested, or a first pass only** | 1,275 | Nothing quotable yet. |
| **Predicted only** (thin ✗ or ✓) | 270 of the rules above | No test was run. A statistical estimate of which rules are likely bad or likely good, made to rank which to check first ([SOP-007](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/predicted-rating-protocol.md)). |

- The measured cells range from 4% to 100%. The chart prints every score, including the bad ones.
- A cell shows the lower of recall and precision, so a family that finds every construct but also fires on strings
  does not look good.
- A planted score on the set a rule was tuned against is optimistic. The blind-holdout mean is the figure to trust
  ([protocol, section 10](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/planted-test-protocol.md)).
- A thin ✗ or ✓ ranks what to check first. In a back-test 76% of the cells marked ✗ were bad, against 48% of all cells and 21% of
  those marked ✓. It comes mostly from how the same family did in other languages, so it is not a test of that rule and is not
  counted as one. We will update it as cells are scored.
- There is one corpus per language, and the parser's reading is our interpretation of each contract. It is not
  ground truth. Cells marked † come from repositories that are not pinned and are exploratory
  ([epic #8863](https://github.com/squid-protocol/gitgalaxy/issues/8863)).
- Keywords inside comments are ignored. In 62 languages most families also ignore keywords inside string literals. Some,
  such as the dead-code and debt markers, still count them
  ([#9640](https://github.com/squid-protocol/gitgalaxy/issues/9640)).

[![Keyword families: how much is checked, and how well](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_chart.svg)](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_chart.svg)

Each cell shows one result, the best evidence it has: parser, then model-judged audit, planted test, blind set, decoy test. A decoy cell can
also carry the predicted ✗ or ✓.

**The full map**, every language against every family. Blue is scored against a parser, violet on a blind set, dark gray is untested. Light gray here
also includes first-pass decoy tests, which the table above counts as not tested.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/family_validity_matrix.svg" width="100%" alt="Matrix of every keyword family against every language, colored by how each rule was tested and how it scored"></a></p>

On a computer, open the image on its own and hover over a cell to see every measurement behind it.

**How deep each rule has been taken.** The vocabulary-depth program ([#12170](https://github.com/squid-protocol/gitgalaxy/issues/12170))
works through each family and language on a ladder, V0 to V6: rule only, taxonomy fixed, vocabulary inventoried, blind
first set, hidden set scored, reviewed on real code, locked. This matrix shows the highest rung each cell has reached
(blue for V1 to V4, green for V5 and V6). Slashed cells are N/A: the language has no rule for that family, the same
reading the matrix above uses. The column on the right is how much of the family's hidden vocabulary the rules
found on their first look, before any fix, and the score before that round's rule changes. That score is per family,
because a round is scored per family. A cell is a count of work done, not a claim that the rule is correct.
A thin ✗ (likely bad) or ✓ (likely good) is a prediction for a cell nobody has scored. It sits below the ladder and only ranks
what to check next ([SOP-007 and its caveats](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/agents/predicted-rating-protocol.md)).

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/keyword_depth/matrix.svg"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/keyword_depth/matrix.svg" width="100%" alt="Matrix of every keyword family against every language, colored by how far the vocabulary depth ladder has been taken, with each family's hidden-set first-look score"></a></p>

[The table behind it](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/keyword_depth/matrix.md). To list the cells at a level:
`python tests/tools/keyword_depth.py ledger cells --level V4 --wave 1`.

</details>

<a id="rosetta"></a>

<details>
<summary><strong>Cross-language consistency: the same program planted in 60 languages</strong></summary>

The [Keyword Rosetta](https://github.com/squid-protocol/keyword-rosetta) corpus plants the same 12-probe program in
every language (60 languages as of 2026-12-24). The intent is identical, so a difference in what the engine measures
is a difference in the engine or in the language.

- Open engine defects are 1.2% of comparable cells (40 of 3,279, bias report of 2026-12-24).
- Every other cell that differs from the norm has a checked explanation on file, such as a construct the language cannot express.

[![Cross-language variance by metric](https://raw.githubusercontent.com/squid-protocol/keyword-rosetta/main/docs/bias_variance_chart.svg)](https://raw.githubusercontent.com/squid-protocol/keyword-rosetta/main/docs/bias_variance_chart.svg)

</details>

**What it does not claim.** GitGalaxy describes structure. It does not predict defects. We tested that,
pre-registered, and [per-file structure did not predict defects beyond file size](#what-it-has-found)
([hypothesis ledger](https://github.com/squid-protocol/temporal-crucible/blob/main/docs/HYPOTHESES.md)).

---

<a id="every-size-in-seconds"></a>
<a id="real-world-scale"></a>

## Every size, in seconds

[![Engine time against lines of code for the public repositories of the latest batch, log-log](https://raw.githubusercontent.com/squid-protocol/gitgalaxy-raw-output/main/speed_charts/latest/loc_vs_time.png)](https://raw.githubusercontent.com/squid-protocol/gitgalaxy-raw-output/main/speed_charts/latest/loc_vs_time.png)

Every dot is a real public repository. The latest published batch (engine v2.13.0 plus scan-speed fixes, 2026-12-13) read 764
repositories and 283 million lines in 4.0 hours of engine time, an average of 19,477 lines per second.
**Single run, measured 2026-12-13**: Kubernetes, 2.52M analyzed lines, took about 111 s between the first and last
line of its scan log.

<details>
<summary><strong>The fitted speed model, the median, and how batches vary</strong></summary>

- **The model** (764 repositories). Scan time is flat at about 0.12 s below about 3,200 lines, then
  `time(s) ≈ 4.09e-05 × LOC^0.989` (R² = 0.89 over the 282 repositories above 50,000 lines). The numbers are in
  [`rate_model.json`](https://github.com/squid-protocol/gitgalaxy-raw-output/tree/main/speed_charts/latest).
- **The median.** Across the 766 scan logs published for that batch, the median scan took 1.6 s from first
  log line to last, 36% finished in under one second and 72% in under five.
- **The slow end.** `linux` and `freebsd-src` took about 13 and 14 minutes.
- **Batches vary.** The seven since August read 599 to 764 repositories and averaged 19,477 to 45,392 lines per second.
  Each is one run on a shared machine. The latest is the slowest, although it already had the
  [fixes for v2.13.0's slowdowns](https://github.com/squid-protocol/gitgalaxy/pull/11020).

Every scan behind the chart is published unedited in
[gitgalaxy-raw-output](https://github.com/squid-protocol/gitgalaxy-raw-output), with the
[Kubernetes scan log](https://github.com/squid-protocol/gitgalaxy-raw-output/tree/main/v2.13.0-cf75554968ac/kubernetes)
and the batch totals in
[`speed_history.csv`](https://github.com/squid-protocol/gitgalaxy-raw-output/blob/main/speed_history.csv).

</details>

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
| SCA/CVE tools | Is this dependency version associated with a known advisory? |

GitGalaxy also uses Git history for churn, contributor concentration and file ownership.

<a id="cics-to-java-ported-then-proven"></a>
<a id="cobol-to-java-ported-then-proven"></a>
<a id="every-port-ships-with-its-evidence"></a>
<a id="cics-to-java"></a>

## CICS to Java, built on the scanner

The scanner reads mainframe code closely enough to support a translator. CICS is IBM's transaction system for COBOL
applications. The translator turns a CICS and batch COBOL estate into a compiling Spring Boot project, then checks
each ported program against the original COBOL and records how strong that check is.

**Translation you can check.** The translator gives you:

- **A blocker report first.** [`gitgalaxy assess`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/readiness/README.md)
  runs on your machine and names what stands in the way before any work starts. An estate is one organization's set of
  mainframe programs. On two estates the translator had never seen, clearing the way took 27 changes, and the first
  report had already named the blocker in
  [26 of them](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/blocker_report_accuracy.md). It does not estimate the effort.
- **Deterministic Java.** The same COBOL gives the same Java, with the COBOL kept as comments. What the translator
  cannot do is refused or marked by name.
- **A test harness** that runs your COBOL and the Java on the same inputs and injected faults, and compares what
  they write.
- **An evidence level for every program**, so you can see how strong each check is.
- **A refactor you control.** Choose the Java target, then bring your own model or your own developers. The
  harness says whether a rewrite still behaves the same.

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/media/translation-flow-loop.gif" alt="Animation of one real run of the CICS to Java pipeline on the CardDemo estate: its kinds of file funnel into the GitGalaxy scan, a blocker report loop counts down the programs still blocked, then verified facts, the Spring Boot project and the Java runtime feed the deterministic Java, which keeps the COBOL as comments, a model rewrites one program into plain Java, and three loops turn: the equivalence harness with its evidence ladder, the rewrite loop and the mutation loop, with what the harness finds looping back to fix the translator and improve the deterministic Java, and with the run's real clock along the bottom"></a></p>
<sub><strong>CICS to Java Translation Workflow, data from one estate.</strong> Every count comes from that run, and the bar is its real clock. The model rewrite is a recorded run from the levels-of-help experiment. The blocker-report, translator-fix, rewrite and mutation loops are off that clock, and their days are <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/loop_time_estimates.md">estimates</a>. How it is made: <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/docs/media/README.md#one-estate-cics-to-java">docs/media</a>.</sub>

<p><a href="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/java_like/llm_translation_slide_2026-12-11.png"><img src="https://raw.githubusercontent.com/squid-protocol/gitgalaxy/main/docs/java_like/llm_translation_slide_2026-12-11.svg" alt="Our approach to translating CICS to Java: how often the Java matched the COBOL for a model alone, the rule-based translator, a model with the test harness, and a model with the harness rewriting the translated Java, with tokens per run"></a></p>
<sub><strong>What our tooling adds when a model writes the Java.</strong> A small experiment on a few programs, one run per model. The method and limits are in <a href="https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/README.md#what-the-harness-adds-when-a-model-writes-the-java">the translator's README</a>.</sub>

[![CICS to Java: where we stand](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/language_status/progress.svg)](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/language_status/progress.md)

**Start with** [the translator's own README](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/cobol_to_java/README.md)
and [the definition of done](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/definition_of_done.md).

<details>
<summary><strong>How a port is made and checked, and the limits of the check</strong></summary>

- **Ports by rule.** The rule-based backend (`det`) uses fixed translation rules written into GitGalaxy and no AI
  model, so the same COBOL always produces the same Java. Model backends and a model-assisted readability step also
  exist. Each has to be chosen by name on the command line, and none runs by default.
- **Checks the outputs.** Each ported program runs against the original COBOL on the same inputs, and the outputs
  are compared byte for byte on our own test harness.
- **Records the evidence.** Each program gets an evidence record and an **evidence level** from L0 (inventoried) to
  L5 (every surviving mutant accounted for).
- **The limit.** The reference run is GnuCOBOL on Linux. It is not Enterprise COBOL on z/OS, so a matching output is
  evidence at a stated level and is not a guarantee of mainframe behavior. The estates used so far are public, and
  the translation rules were built on them.

More: [the equivalence harness](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/05-20-equivalence-harness.md) ·
[ported programs, rule-based and model](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/05-19-proven-cobol-to-java-ports.md) ·
[recipe: equivalence testing](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/cookbook/cobol-equivalence-testing.md) ·
[recipe: estate to Spring Boot](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki/cookbook/scaffold-spring-boot.md) ·
[the evidence report](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/evidence_report/README.md) ·
[example estates](https://github.com/squid-protocol/cobol_to_java_examples)

</details>

<a id="privacy-and-deployment"></a>

## Privacy and deployment

GitGalaxy runs on your machine. There is no GitGalaxy cloud service, and a scan sends your source code nowhere. One
separate tool, the opt-in model port runner, calls a model API by design. With
`--offline` (or `GITGALAXY_OFFLINE=1`) a socket guard refuses every non-local network call, and a test pins that
behavior. The scan code itself holds no network client, and a test checks that. The optional `tiktoken` extra downloads
its encoding file the first time it is used.

<details>
<summary><strong>Offline guarantee, command by command</strong></summary>

A guarantee here means the socket guard
([`offline.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/readiness/offline.py)) refuses
every non-local network call with `OfflineViolation`, in the main process and in spawn-start workers, and a test
pins it.

| Command | Offline status |
|---|---|
| `gitgalaxy assess` | Guaranteed. It always runs under the guard (#4726, #5235). |
| `gitgalaxy scan <path> --offline` (or `GITGALAXY_OFFLINE=1`) | Guaranteed under the guard (#8624). Without the opt-in the guard is off. |
| Every command in the list below, with `--offline` (or `GITGALAXY_OFFLINE=1`) | Guaranteed under the guard, each pinned by a test (#8624). |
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
pip install "gitgalaxy[translator]"  # + tree-sitter-language-pack, for the CICS-to-Java translator
```

The [documentation](https://squid-protocol.github.io/gitgalaxy/) has the full command and configuration reference.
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
| [Documentation](https://squid-protocol.github.io/gitgalaxy/) | Architecture, claims and methodology |
| [The validation program](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/validation.md) | The full validation record: thesis, benchmarks, validity ladder, experiments |
| [Vector reference](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vectors.md) · [vector formulas](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/vector_formulas.md) | The 13 per-file vectors: names, meaning, evidence and formulas |
| [Museum of Code](https://squid-protocol.github.io/gitgalaxy/museum-of-code/) | Teardowns of real codebases (Apollo 11, DOOM, Linux, Kubernetes, SQLite and more) |
| [Language Crucible](https://github.com/squid-protocol/language-crucible) | Cross-language benchmark corpus |
| [Keyword Rosetta](https://github.com/squid-protocol/keyword-rosetta) | Planted control corpus and bias reports |
| [Raw Output](https://github.com/squid-protocol/gitgalaxy-raw-output) | Unedited scans of real repositories |
| [Temporal Crucible](https://github.com/squid-protocol/temporal-crucible) | Pre-registered studies over Git history |
| [Population analyses](https://github.com/squid-protocol/gitgalaxy-population-analyses) | Statistics over the raw-output scan population: archetype clustering and distributions |
| [Evidence report](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/evidence_report/README.md) · [definition of done](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/definition_of_done.md) | Per estate, an evidence level per program, regenerated on every push to main |
| [Porting loop](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/porting_loop.md) · [mutation testing](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/mutation_testing.md) · [CICS crucible](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/cics_crucible.md) · [statement inventory](https://github.com/squid-protocol/gitgalaxy/blob/main/docs/language_status/statement_inventory.md) | How ports are written and checked, how strong each check is, and the CICS trap corpus |
| [CICS-to-Java examples](https://github.com/squid-protocol/cobol_to_java_examples) | Mainframe estates taken through the pipeline to compiling Spring Boot projects |
| [Distribution telemetry](https://github.com/squid-protocol/squid-telemetry) | Public fetch metrics across GitHub, GitLab and PyPI, regenerated daily |
| [Visualizer](https://gitgalaxy.io/) | Browser-based repository visualization, on data you supply locally |

</details>

<a id="license"></a>

## License

Copyright (c) 2026 Joe Esquibel.

GitGalaxy is distributed under the
[PolyForm Noncommercial License 1.0.0](https://github.com/squid-protocol/gitgalaxy/blob/main/LICENSE). You may use
it for personal projects, research, teaching and other noncommercial purposes. Use by or for a company needs a
commercial license. The source is public, and this is not an open-source license. Write to [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).
