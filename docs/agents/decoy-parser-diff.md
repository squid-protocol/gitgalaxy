# Parser-diff check: the comment/code split against a real parser (#8863)

**Status:** pilot, 2026-11-29. Not a tier: no baseline rows, no chart grade. `SOP-003` is the labelled-sample protocol (draft PR #9552,
`docs/agents/labelled-sample-protocol.md`); this check is a separate, cheaper adjunct to the decoy tiers and takes no protocol ID.  
**Tool:** `tests/tools/family_parser_diff.py` **Tests:** `tests/tools/test_family_parser_diff.py`

## What it does

SOP-001 and SOP-002 plant a keyword in a comment and watch for a hit. This check does the same on real files, for every family at once, with a
parser deciding what is a comment. For each file it counts every family twice through the real `Prism` + `StructuralExtractor` pipeline:

- A: the file as written.
- B: the file with the bytes of every tree-sitter `*comment*` node blanked (newlines kept, so no line moves).

If the stream split is right A equals B for all families. A > B is a **leak** (counted inside what the parser calls a comment); B > A is **lost**
(the engine took code for a comment, for example a `//` inside a string). Per cell (language x family): `leak_rate` = leaked / A-total,
`lost_rate` = lost / B-total. Fewer than 10 hits on both sides is `thin`; a rate over 2% fails the cell. Families that read comments on purpose
(`doc`, `planned_debt`, ...) are skipped.

## What it does not show

It checks the comment/code split only. It says nothing about whether a family counts what its contract says (`family_oracle.py` and SOP-003 do),
nothing about strings (they count by design, #2535), and a cell with no hits in the corpus gets no answer. A clean run is not a quality score.
`test_the_check_can_fail` runs it against a `Prism` that never splits comments and requires a difference, so a clean result is not vacuous.

## Run

```sh
LANGUAGE_CRUCIBLE_PATH=<language-crucible at the pin> python tests/tools/family_parser_diff.py --lang python javascript java --json OUT
pytest tests/tools/test_family_parser_diff.py
```

A language needs a tree-sitter grammar in `family_oracle_ts.get_parser`; add it to `LANGS` in the tool.

## Pilot result (language-crucible v1.9.0)

| language | files | cells with hits | thin | failing |
|---|---|---|---|---|
| python | 283 | 53 | 10 | 0 |
| javascript | 29 | 40 | 8 | 0 |
| java | 10 | 36 | 9 | 0 |
| typescript, c, cpp, go (exploratory) | 31 / 33 / 31 / 16 | 47 / 35 / 35 / 37 | 8 / 7 / 7 / 6 | go `macros` only |

Go `macros` counts `//go:` directives, which the Go grammar parses as comments; that is deliberate (#9429), so it is a definition difference, not
a leak. The 43 hand-written constructs in the test (comment markers inside strings, raw strings, regex literals, template literals, text blocks,
char quotes, line-continued comments) all agree with the parser. No leak was found.
