# gitgalaxy: the package

[GitGalaxy](../README.md) / **gitgalaxy**

This folder is the installable Python package: the scanner, its rules, its report writers and the tools built on them.

The scanner reads source files as text. It needs no build and calls no language model. Regex rules count
structural signals in each file, and the counts become a graph of the repository and seven reports. An example
of the output is in the root README, under [What a scan gives you](../README.md#what-a-scan-gives-you).

## In this folder

| Folder | What it holds |
|---|---|
| [`core/`](core/README.md) | The scan pipeline: file filtering, decoding, the code and comment split, signal counting and the import graph. |
| [`metrics/`](metrics/README.md) | Scoring: turns raw counts and git history into the 13 per-file vectors ([reference](../docs/vectors.md)) and classifies archetypes. |
| [`security/`](security/README.md) | Pattern checks over file text and manifests: secrets, invisible Unicode, disabled security controls, unpinned installs. |
| [`recorders/`](recorders/README.md) | The report writers: SQLite, SARIF, CycloneDX SBOM, the Markdown brief, audit JSON and visualizer data. |
| [`standards/`](standards/README.md) | The rules as data: one definition per language, the scoring constants, the configuration defaults and the CICS command spec. |
| [`tools/`](tools/README.md) | Separate commands built on the scanner, including the COBOL-to-Java translator and the readiness scan. |

Top-level modules:

| Module | What it does |
|---|---|
| `galaxyscope.py` | The `gitgalaxy scan` command. It runs a scan from the first file read to the last report written. |
| `cli.py` | The `gitgalaxy` command and its subcommands: `scan`, `change`, `calls`, `reach`, `libraries`, `activity`, `evolution`, `similar`, `assess` and `aggregate`, and the `check`, `logs` and `cobol` groups. It is the only installed command. |
| `licensing.py` | The license notice, and the offline check of a commercial key. |
| `cobol_refractor_controller.py` | The `gitgalaxy cobol refractor` command, the entry point for the tools in [`tools/cobol_to_cobol/`](tools/cobol_to_cobol/README.md). |
| `cobol_to_java_controller.py` | The `gitgalaxy cobol to-java` command, the entry point for [`tools/cobol_to_java/`](tools/cobol_to_java/README.md). |

## What uses a parser or a model

A scan uses neither. The signals come from the 98-signal structural schema (`SignalProcessor.SIGNAL_SCHEMA`),
filled by bounded regex rules. The base install has no dependencies.

The security checks are regexes and arithmetic, with no data-flow analysis. There is no malware classifier. It
was removed on 2026-11-19 ([#8430](https://github.com/squid-protocol/gitgalaxy/issues/8430)).

The COBOL-to-Java path is separate from a scan:

- `gitgalaxy cobol to-java` generates the Spring Boot skeleton and the porting tickets. It calls no model.
- `port_runner run` requires a `--backend` and has no default. `--backend det` is the deterministic translator,
  which calls no model. It parses COBOL with tree-sitter, installed by the `translator` extra.
- The `openai`, `anthropic` and `command` backends send the ticket to a model the operator names.
- `port_runner refine` accepts only those three model backends.

Details are in [`tools/cobol_to_java/README.md`](tools/cobol_to_java/README.md).

## How a scan runs

1. **Filter.** `core/aperture.py` rejects binaries and oversized files ([aperture filter](https://squid-protocol.github.io/gitgalaxy/02-03-aperture-filter/)).
2. **Read the manifests.** `core/guidestar_lens.py` reads project manifests for what the developers declared about each file ([GuideStar](https://squid-protocol.github.io/gitgalaxy/02-04-guidestar-protocol/)).
3. **Identify the language.** `standards/language_lens.py` settles each file's language ([language lens](https://squid-protocol.github.io/gitgalaxy/02-05-language-lens/)).
4. **Split code from comments.** `core/prism.py` separates the two and masks string literals ([the prism](https://squid-protocol.github.io/gitgalaxy/02-07-the-prism/)).
5. **Count signals.** `core/detector.py` applies the language's rules and slices the file into functions ([the detector](https://squid-protocol.github.io/gitgalaxy/02-08-the-detector/)). `security/security_lens.py` runs its patterns on the same file ([security lens](https://squid-protocol.github.io/gitgalaxy/02-06-security-lens/)).
6. **Build the graph.** `core/network_risk_sensor.py` resolves imports into a directed graph and ranks files on it ([network risk sensor](https://squid-protocol.github.io/gitgalaxy/02-16-network-risk-sensor/)).
7. **Score.** `metrics/signal_processor.py` turns the counts into the per-file vectors ([signal processing](https://squid-protocol.github.io/gitgalaxy/02-09-signal-processing/)).
8. **Write the reports.** The modules in `recorders/` write the seven reports ([record keeper](https://squid-protocol.github.io/gitgalaxy/02-21-record-keeper/)).

The [pipeline overview](https://squid-protocol.github.io/gitgalaxy/02-01-pipeline-overview/) covers every stage.

Speed is reported in the root README, under [Every size, in seconds](../README.md#every-size-in-seconds).
Single run, measured 2026-11-06 (engine v2.12.0): Kubernetes, 2.51M analyzed lines, took about
106 seconds.

## Run it from source

Use Python 3.11 or newer. From the repository root, install the package in editable mode:

~~~bash
pip install -e ".[yaml]"
~~~

The `yaml` extra adds PyYAML, which the test suite needs. The scanner imports it lazily and runs without it.

A run needs no key. It prints a two-line license notice to stderr, unless `GITGALAXY_LICENSE_KEY` holds a valid
commercial key. The terms are in the root README's [Quickstart](../README.md#quickstart).

~~~bash
gitgalaxy scan /path/to/repo --debug
gitgalaxy scan /path/to/repo --db-only
~~~

The first command writes the six default reports with verbose logging (`--emit-gpu` adds the 3D viewer's file). The second runs only the SQLite recorder.

## Where to read next

- [Root README](../README.md): what GitGalaxy does and how it was validated.
- [`docs/README.md`](../docs/README.md): the documentation index.
- [`tests/README.md`](../tests/README.md): how the test suite is laid out and how to run it.
- [GalaxyScope CLI reference](https://squid-protocol.github.io/gitgalaxy/01-02-galaxyscope-cli-reference/): every flag and exit code.
