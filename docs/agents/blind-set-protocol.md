---
description: "SOP-003 (#12170): the blind set, how one keyword family in one language is scored on forms written by a model that never saw the rules."
---
# SOP-003: Blind Set for One Language and One Keyword Family (#12170)

**Protocol ID:** `SOP-003` (version `SOP-003-v1`, 2026-12-29)
**Procedure:** `docs/agents/keyword-depth-method.md` and the `keyword-depth` skill. This page only says what the score is.
**Data:** `tests/extraction/keyword_depth/ledger/<family>.json`, the `cells` of each hidden round
**Rank:** above a decoy test (`SOP-002`), below a planted test (`SOP-004`)

## 1. What is scored

Another model writes common forms of the construct and lookalikes from the contract sentence and the rulings. It never sees a rule. The
set stays sealed until the rules are committed, and is scored once. That first look is the score, and later fixes never change it.

- **Recall:** forms found, of the forms written.
- **Precision:** forms found, of all the cases that got a hit.
- **Score:** the lower of the two, as for a parser or a planted test.

`cells` holds four counts per language: forms found, forms written, lookalikes counted, lookalikes written.

## 2. Caveats

- **Small samples.** A cell has about six forms, so one miss moves it by 15 points or more.
- **Short, clean snippets.** It does not measure accuracy on real code or rare forms.
- **One author.** A form the writing model does not think of is not measured.
- **It describes the rules at the frozen commit.** The sets of 2026-12-29 were scored before that day's twelve rulings went in.
- **Five rounds of 2026-12-26 and one Go and Rust round kept only the family's total.** Their cells show that total in italics.

## 3. What a cell of the charts shows

One result, the first of these it has (owner ruling 2026-12-29): parser, `SOP-005`, `SOP-004`, `SOP-003`, `SOP-002`, then the
`SOP-007` prediction. An `SOP-002` cell may also carry the `SOP-007` mark. The full matrix lists every result on hover. A thin
`SOP-005` result is shown but not counted as tested, so its cell is counted under the next result it has.
