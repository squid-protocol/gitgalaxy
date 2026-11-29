# tests/extraction: entry card

Read `readme.md` here for the layout and the valid / invalid / pathological schema. This card adds
what the readme does not make obvious.

## Where one language's tests live

`languages/` holds, per language:
- `test_<lang>.py`: the four extraction pillars (`func_start`, `args`, `class_start`, `_dependency_capture`).
- `test_<lang>_strict.py`: presence/absence of the structural-signature rules (`branch`, `io`, ...) plus ReDoS.
- `test_<lang>_<topic>_<issue>.py`: one regression file per fixed issue.

Run one language: `pytest -q tests/extraction/languages/test_go*.py` (Go: 172 tests, under 2 s).
The top-level `test_*_extraction.py` files only hold languages not yet migrated to `languages/`.

## Which how-to for which task

- `how_to_harden_extraction.md`: the four pillars. Its "Verification discipline" and "Recurring bug
  classes" sections are the part to read; check a rule against the bug classes before editing it.
- `how_to_harden_strict_signatures.md`: the `_strict` suites.
- `how_to_extend_class_start_named_extraction.md`: adding a language to detector.py's
  `_CLASS_START_NAMED_EXTRACTION_LANGS` allowlist (named class extraction, `class_data`).

Skills: `add-language` (a new language end to end), `harden-language-extraction` (pillar regexes),
`harden-strict-signatures` (`_strict` suites), `harden-class-start-extraction` (the allowlist).

## Helpers

- `_extraction_harness.py`: shared asserts (`assert_valid_match`, `assert_invalid_no_match`,
  `assert_pathological_match`, the dependency variants, `assert_redos_immune`). Per-language files own
  their case dicts and import this. `languages/_strict_harness.py` is the same for `_strict` files.
- `tools/verify_candidates.py`: check a payload against the real compiled rule before adding a case:
  `python tests/extraction/tools/verify_candidates.py --lang go --rule func_start --payload '...' --expect-match --expect-name Foo`.
- `tools/audit_strict_coverage.py --lang go`: which rules a `_strict` file does not cover yet.

## Code under test (do not page through it; jump to these)

- `gitgalaxy/core/prism.py`: `Prism.split_streams` splits a file into code and comment streams. Comment
  stripping is `_strip_single_line_comments` and `_strip_positional_comments`; embedded languages are
  `_partition_embedded_languages`.
- `gitgalaxy/core/detector.py` (about 14,700 lines): `ScopeParsingRegistry` picks a slicing mode per
  language; `StructuralExtractor.splice` is the entry point; the slicers are `_slice_by_braces`,
  `_slice_by_indentation`, `_slice_by_keywords`, `_slice_by_labels`, `_slice_by_terminator` (grep `def _slice_by_`).
- The rules themselves: `gitgalaxy/standards/language_standards/languages/<lang>.py`.

## Traps

1. `languages/test_<lang>.py` runs the regex on raw text. In a scan, most rules see Prism's code stream
   (comments blanked), but `_dependency_capture` reads the raw file for every language (bug class 11).
   For a string or comment masking bug, test through `Prism.split_streams` + `StructuralExtractor.splice`,
   as `test_unicode_identifiers.py` does.
2. Import the harness by inserting `tests/extraction/` on `sys.path` (copy the block from any
   `languages/test_*.py`), never `from tests.extraction...`. There is no `__init__.py`; it passes under
   `python -m pytest` and fails in CI. Check a new file with plain `pytest <file>`.
3. Identifier capture classes follow Unicode UAX #31: use the classes in
   `gitgalaxy/standards/language_standards/identifiers.py`, see `.claude/rules/unicode-identifiers.md`.
4. Before tightening a rule, grep `tests/core_engine/test_language_standards_strict.py` for it: a match
   that looks wrong may be deliberate and tested (bug class 28).
5. A change to `language_standards/`, `prism.py` or `detector.py` moves the golden masters: run
   `python tests/tools/crucible_check.py` and confirm the diff stays in the languages you changed.
