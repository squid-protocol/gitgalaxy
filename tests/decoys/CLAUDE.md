# tests/decoys: keyword-family decoy suites (epic #8863)

A keyword family (`api`, `io`, `scientific`, ...) is a per-language regex in
`gitgalaxy/standards/language_standards/languages/<lang>.py`. A decoy test checks it without a parser:
the bare keyword must fire as code (positive control), and the same keyword planted in a comment, inside
a longer identifier, or after a string must not. A decoy test is not a score; it says the rule is not
fooled by comments and word boundaries.

Two tiers, both recorded in `tests/family_validity_baseline.json` under `decoys.<lang>.<family>`:

- `SOP-001-v1`: automated, one trigger per cell, written by `tests/tools/family_decoy_runner.py`.
  Protocol: `docs/agents/decoy-testing-protocol.md`. Skill: `family-decoy-rigor`.
- `SOP-002-v1`: hand-written, spec-grade, one `test_decoy_<lang>.py` here per language.
  Protocol: `docs/agents/decoy-spec-protocol.md`. Skill: `family-decoy-spec`.

Read the skill for the workflow; this card only says where things are.

## Layout of one file (see `test_decoy_go.py` as the model)

- Docstring: protocol, issue, which families it covers, and the language's comment forms from its spec.
- Module setup: `_PRISM`, `_EXTRACTOR = StructuralExtractor("<lang>", ...)`, `_BASELINE`, and
  `_hits(family, src)`, which runs the real `Prism.split_streams` + `StructuralExtractor.splice` and
  returns `equations[family]`. Always count through `_hits`, never by calling the regex directly.
- `<LANG>_FAMILIES`: one authentic positive-control snippet per covered family.
- `<LANG>_STRING_COUNTS`: per family, whether a string holding the keyword counts today (G6, #2535).
- Tests, in order: families are defined code-stream families; baseline rows are `SOP-002-v1`; positive
  control plus every comment form; string behaviour; every rule arm fires; word-boundary decoys give 0;
  cross-family negative controls.
- A real leak that is not fixed yet stays as `@pytest.mark.xfail(strict=True, reason="<issue URL>")`.
  Never delete it or loosen the assert.

## Add a case

Add a `(family, src)` row to the matching `parametrize` list: the test that asserts `_hits(...) >= 1`
for code that must fire, or the one that asserts `== 0` for a lookalike. Test names vary by file.
A new family also needs a `<LANG>_FAMILIES` and `<LANG>_STRING_COUNTS` entry and a baseline row with
`"protocol": "SOP-002-v1"`, or the baseline-row test fails.

## Run

    pytest -q tests/decoys/test_decoy_go.py                       # one language (about 2 s)
    python tests/tools/family_decoy_runner.py --lang go           # SOP-001 dry run, writes nothing
    python tests/tools/family_decoy_runner.py --audit-superficial # SOP tier counts, whole estate

## Baseline and chart

- `family_validity_baseline.json` holds `cells` (parser-measured), `decoys`, `planted` (SOP-004).
- `tests/tools/family_validity_chart.py` reads it. With no flag it prints a markdown summary;
  `--write` renders `docs/self_scan/family_validity_chart.svg` and `family_validity_matrix.svg`.
  Both SVGs are gitignored: CI publishes them (`generated-docs.yml`). Do not commit them.
- Who writes which rows: `SOP-002-v1` rows are this directory's, promoted by hand in the PR that adds or
  extends a spec-grade file. `SOP-001-v1` rows and `planted` are derived: main regenerates them
  (`family-validity-refresh.yml` -> `tests/tools/family_validity_refresh.py --write`, an auto-merging bot PR
  from `auto/family-validity-refresh`). A PR does not commit them; its gate
  (`tests/tools/test_family_validity_refresh.py`) fails only when a committed row gets worse.
- After a baseline change run `pytest -q tests/tools/test_family_decoy_runner.py
  tests/tools/test_family_validity_refresh.py tests/tools/test_family_validity_chart.py tests/tools/test_language_sheets.py`.

## Read one language or family without ad-hoc python

There is no query tool for decoy rows yet. Use jq:

    jq '.decoys.go' tests/family_validity_baseline.json            # every family for go
    jq '.decoys.go.api' tests/family_validity_baseline.json        # one cell
    jq '.cells.go' tests/family_validity_baseline.json             # parser-measured cells for go

For parser-measured red cells use `python tests/tools/family_red_cells.py --lang go`.

## Traps

- `family_decoy_runner.py --write` replaces every cell it re-runs with a `SOP-001-v1` row. Running it on a
  language that has a `test_decoy_<lang>.py` here downgrades the hand-promoted rows and breaks that
  file's baseline-row test. Use `tests/tools/family_validity_refresh.py` (dry run) instead: it never touches a SOP-002 row.
- Prism blanks comments before code-stream rules run, so a rule that is meant to read a comment (Go's
  `//go:` directive for `macros`) has to read the raw text (#9429).
- Families in `NON_DECOY_FAMILIES` (in the runner) read comments or structure on purpose; they get no
  decoy row.
