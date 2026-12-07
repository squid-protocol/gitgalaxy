# Core engine tests

[GitGalaxy](../../README.md) / [tests](../README.md) / **core_engine**

This folder holds the tests for GitGalaxy's core parsing pipeline (`gitgalaxy/core/`) and the scoring math behind it.

The engine reads source with bounded regexes and builds no AST, so it runs on code that does not compile. These tests
stress that pipeline with ReDoS-shaped input, hanging Git streams, mixed-language files and deeply nested control
flow. The design rationale is in [the blAST paradigm](../../docs/wiki/01-03-the-blast-paradigm.md).

## Running this suite

```bash
python -m pytest tests/core_engine/ -v
```

## Test index

The index follows the stages of the [pipeline overview](../../docs/wiki/02-01-pipeline-overview.md), and each link
opens that stage's doc. It covers the pipeline-stage suites only. The other files here are focused regression tests,
most named for the issue they pin (`test_<topic>_<issue>.py`), plus the mainframe readers (COBOL, PL/I, CICS, JCL,
Db2, IMS, MQ) and the call resolver.

### 1. Ingestion

| Test | What it checks |
|---|---|
| `test_aperture.py` | The [aperture filter](../../docs/wiki/02-03-aperture-filter.md). Model weights, secret files, binaries, machine-generated files and large embedded hex arrays are rejected before the regex stage. |
| `test_guidestar_lens.py` | The [GuideStar protocol](../../docs/wiki/02-04-guidestar-protocol.md). Manifests, `.gitattributes` and `.gitignore` are read for declared intent, and malformed or unreadable ones do not stop the scan. |
| `test_language_lens.py` | The [language lens](../../docs/wiki/02-05-language-lens.md). A file's language is settled from its content as well as its extension, including extension collisions (MATLAB and Objective-C `.m`) and empty files. |

### 2. Structural extraction

| Test | What it checks |
|---|---|
| `test_prism.py` | [The prism](../../docs/wiki/02-07-the-prism.md). The code/comment splitter peels nested block comments and shields string literals. |
| `test_detector.py` | [The detector](../../docs/wiki/02-08-the-detector.md). Classes and nested functions are extracted with the right scope, C preprocessor dead branches are skipped, and the ReDoS line-length limiter holds. |

### 3. Scoring

| Test | What it checks |
|---|---|
| `test_signal_processor.py` | [Signal processing](../../docs/wiki/02-09-signal-processing.md). The scoring equations survive zero-signal and overflow input and compute the API and concurrency scores. |
| `test_language_standards_strict.py` | The [language standards](../../docs/wiki/06-02-language-standards.md). Every registry regex compiles, and the ReDoS harness catches a pattern that hangs. Per-language coverage (one `test_<lang>_strict.py` each) lives in `../extraction/languages/`. |

### 4. Execution and CI

| Test | What it checks |
|---|---|
| `test_chronometer.py`, `test_chronometer_timeout.py` | The [chronometer](../../docs/wiki/02-15-chronometer.md). Git history is read with a fallback when there is no repository, and the hard timeout kills a hanging Git stream. |
| `test_galaxyscope.py` | The [GalaxyScope CLI](../../docs/wiki/01-02-galaxyscope-cli-reference.md) orchestrator: CI policy gates, YAML and CLI option priority, zip-bomb rejection, zero-dependency mode and SARIF sanitization. |
