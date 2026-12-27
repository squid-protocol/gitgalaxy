"""#12095, #12132: these cells stay `None`, because the language does not have the construct the family's contract names.

Each reason is beside the key in `language_standards/languages/<lang>.py`. A rule may come back only with a change
to the family's contract (`gitgalaxy/standards/signal_contracts.py`), not because a pattern happens to match something.
"""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

STATED_ABSENCES = {
    "closures": ["css", "html"],
    "generics": ["c", "html", "perl", "r", "ruby", "sqlite", "yacc"],
    "decorators": ["db2_sql", "ruby", "sqlite"],
    "macros": ["dart", "hcl", "kotlin", "php", "r", "ruby", "sqlite"],
    "pointers": ["erlang", "livecode", "shell", "solidity"],
    "regex_execution": ["cobol", "solidity", "zig"],
    "inline_asm": ["haskell", "r"],
    "encapsulation": ["hcl", "nim"],
    "immutability_locks": ["elixir", "erlang", "hcl", "ocaml", "sqlite"],
    "sync_locks": ["hcl", "livecode", "solidity"],
    "dependency_injection": ["nim", "shell"],
}


@pytest.mark.parametrize(("family", "lang"), [(f, lang) for f, langs in STATED_ABSENCES.items() for lang in langs])
def test_cell_is_an_explicit_none(family, lang):
    rules = LANGUAGE_DEFINITIONS[lang]["rules"]
    assert family in rules, f"{lang}.{family}: the key is missing; a stated absence is an explicit None"
    assert rules[family] is None, f"{lang}.{family}: expected None (stated absence, #12095)"
