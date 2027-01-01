---
description: "Traps when adding or changing a language rule or detector regex: ReDoS recheck, JCL comments, new family arms"
paths:
  - "gitgalaxy/standards/**"
  - "gitgalaxy/core/**"
  - "tests/extraction/**"
---
# Language rule traps

## Regex shape (`redos_recheck.py`)
- A new regex in `detector.py` that starts `[ \t]*` needs a `(?m:^)` head, even when it only checks one line's prefix:
  `redos_recheck.py` judges it as a search (#12675).
- A trailing `[ \t]*` before an optional `<...>` group goes inside the group, or the recheck finds quadratic
  backtracking (#12687).
- `unknown: timeout` verdicts depend on box load: the same run gave 1 unknown, then 2 (#12674).

## What the rule sees
- `prism.py` blanks `//*` JCL comment lines before rules run, so a JCL rule that follows continuation lines must allow
  blank lines. A unit test on the raw regex does not show this: scan a file (#12681).

## A new rule or arm
- A language gaining a keyword-family rule needs a card in `tests/decoys/test_decoy_<lang>.py`. `engine_ship_check.py`
  and `pr_gates --fast` do not catch a missing one, only the full suite does (#12681).
- Keyword depth: run keyword-rosetta's `verify_language.py` for the touched languages before the freeze commit. A corpus
  count can contradict a new arm after the hidden-set look (#12640).
- `literal_shield_sample.py --lang <L>` raises `KeyError` for a language with no suffix entry: pass `--files` (#12690).
