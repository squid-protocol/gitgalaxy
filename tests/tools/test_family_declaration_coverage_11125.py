# ruff: noqa: S101
"""#11122 / #11125: every language whose profile has a `class_start` or `func_start` rule has a validity cell or a stated reason.

The foundation goal is "no signal in the brain is missing from the validity baseline". A language that is neither scored
nor listed here is a gap nobody decided; one listed here and then scored (or whose rule is dropped) is a stale reason.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

BASELINE = REPO / "tests" / "family_validity_baseline.json"
DOC = (REPO / "docs" / "family_oracle_readings.md").read_text(encoding="utf-8")

NO_GRAMMAR = "the language pack has no tree-sitter grammar for it"
NO_DECLARATION = "the grammar has no node for a named type or callable (config, markup or data, not a declaration form)"
GENERIC = "the grammar parses a declaration as a generic command node, so no node type names one"
HOST = "a snippet profile the scan reaches only inside a host file; its declarations are scored under the host language"

# language -> reason it has no cell, per family. Lua's `class_start` is a stated absence (a table bound to a name).
CLASS_START_UNSCORED = {
    "hcl": NO_DECLARATION,
    "html": NO_DECLARATION,
    "css": NO_DECLARATION,
    "yaml": NO_DECLARATION,
    "dockerfile": NO_DECLARATION,
    "assembly": "no declaration form: a label or directive names no type",
    "lua": "a table bound to a name is a naming habit, not a grammar node (family_oracle_declarations.py)",
    "embedded_python": HOST,
    "livecode": NO_GRAMMAR,
    "yacc": NO_GRAMMAR,
    "zscript": NO_GRAMMAR,
    "groovy": GENERIC,
}
FUNC_START_UNSCORED = {
    "hcl": NO_DECLARATION,
    "html": NO_DECLARATION,
    "css": NO_DECLARATION,
    "yaml": NO_DECLARATION,
    "dockerfile": NO_DECLARATION,
    "makefile": "a target is a rule, not a callable; the grammar has no node for a function",
    "assembly": "no declaration form: a label names no callable the grammar can tell from a jump target",
    "agc_assembly": "no declaration form: a label names no callable the grammar can tell from a jump target",
    "embedded_python": HOST,
    "livecode": NO_GRAMMAR,
    "yacc": NO_GRAMMAR,
    "m4": NO_GRAMMAR,
    "zscript": NO_GRAMMAR,
    "acs": NO_GRAMMAR,
    "clist": NO_GRAMMAR,
    "easytrieve": NO_GRAMMAR,
    "groovy": GENERIC,
    "batch": "the grammar reads every `:label` (even `:eof`) as function_definition and cannot see `call :x`, so it cannot "
    "tell a subroutine from a label the rule's call-target filter drops",
}


def _unscored(family: str) -> set[str]:
    cells = json.loads(BASELINE.read_text(encoding="utf-8"))["cells"]
    return {
        lang
        for lang, d in LANGUAGE_DEFINITIONS.items()
        if isinstance(d, dict) and (d.get("rules") or {}).get(family) and family not in cells.get(lang, {})
    }


def test_class_start_languages_are_scored_or_reasoned():
    assert _unscored("class_start") == set(CLASS_START_UNSCORED)


def test_func_start_languages_are_scored_or_reasoned():
    assert _unscored("func_start") == set(FUNC_START_UNSCORED)


def test_the_readings_doc_names_the_unscored_languages():
    section = DOC.split("## `class_start` and `func_start`: languages with no cell", 1)[1].split("\n## ", 1)[0]
    for lang in set(CLASS_START_UNSCORED) | set(FUNC_START_UNSCORED):
        assert f"`{lang}`" in section, lang


TOP_VOLUME = ("c", "cpp", "typescript", "javascript", "python", "java", "csharp", "kotlin", "rust", "php", "go")


def test_top_volume_languages_have_both_cells():
    cells = json.loads(BASELINE.read_text(encoding="utf-8"))["cells"]
    for lang in TOP_VOLUME:
        for family in ("class_start", "func_start"):
            cell = cells.get(lang, {}).get(family)
            assert cell and cell.get("status") != "missing", (lang, family)
            assert cell.get("precision") is not None and cell.get("recall") is not None, (lang, family)


def test_both_contracts_are_stated():
    from gitgalaxy.standards.signal_contracts import CONTRACTS

    for family in ("class_start", "func_start"):
        assert CONTRACTS[family].status == "stated", family


# (language, family) with a parser reading and a rule but no cell, on purpose: the reading is documented and the
# corpus holds nothing to score (`no-instances`).
READ_BUT_UNSCORED = {
    ("cobol", "immutability_locks"): "no-instances: the corpus COBOL holds no lock the reading counts",
    ("jcl", "state_mutation"): "no-instances: the corpus JCL holds no write the reading counts",
    ("hlasm", "pointers"): "no-instances: the corpus HLASM holds no pointer the reading counts",
}


def test_every_parser_reading_has_a_cell_or_a_reason():
    pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(REPO / "tests" / "tools"))
    import family_oracle
    import family_oracle_ts

    cells = json.loads(BASELINE.read_text(encoding="utf-8"))["cells"]
    languages = {"python", "cobol", "jcl", "hlasm", *family_oracle_ts.languages()} - {"bash"}  # bash is shell's alias
    missing = {
        (lang, f.rule)
        for lang in languages
        for f in family_oracle.get_oracle(lang).families
        if (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get(f.rule) and f.rule not in cells.get(lang, {})
    }
    assert missing == set(READ_BUT_UNSCORED)
