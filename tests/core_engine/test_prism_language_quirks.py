"""#7444: Prism's per-language comment quirks answer through family tables (`LANGUAGE_QUIRKS`), not a chain in prism.py.

Pins the registry's shape (one family per language, only named hooks, every hook a Prism method) and the two orderings
the old chain encoded (Ruby's block spans before its docstrings; the `#!` header leaving the code stream).
"""

import pytest

from gitgalaxy.core import prism as prism_mod
from gitgalaxy.core.prism import LANGUAGE_QUIRKS, QUIRK_HOOKS, Prism, _merge_quirks
from gitgalaxy.standards import gitgalaxy_config as cfg


@pytest.fixture(scope="module")
def engine():
    return Prism(cfg.LEXICAL_FAMILY_HEURISTICS, getattr(cfg, "LANGUAGE_DEFINITIONS", {}))


def test_every_hook_is_a_named_prism_method():
    for lang_id, hooks in LANGUAGE_QUIRKS.items():
        assert set(hooks) <= QUIRK_HOOKS, lang_id
        for key, value in hooks.items():
            names = value if key == "pre_strip" else (value,)
            assert isinstance(names, tuple), (lang_id, key)
            for name in names:
                assert callable(getattr(Prism, name, None)), (lang_id, key, name)


def test_the_families_claim_the_languages_the_old_chain_named():
    assert {lang for lang, hooks in LANGUAGE_QUIRKS.items() if "pre_strip" in hooks} == {
        "python", "micropython", "embedded_python", "ruby", "php", "powershell", "groovy", "assembly", "hcl",
    }  # fmt: skip
    assert LANGUAGE_QUIRKS["ruby"]["pre_strip"] == ("_strip_ruby_block_spans", "_strip_python_docstrings")
    assert {lang for lang, hooks in LANGUAGE_QUIRKS.items() if "positional" in hooks} == {
        "ruby",
        "perl",
        "jcl",
        "assembly",  # `/* */` and GAS `//` comments in the line-aligned stream too
    }
    assert LANGUAGE_QUIRKS["assembly"]["pre_strip"] == ("_strip_assembly_block_comments", "_strip_asm_slash_comments")
    assert {lang for lang, hooks in LANGUAGE_QUIRKS.items() if "header_comment" in hooks} == {
        "javascript",
        "typescript",
        "shell",
    }
    assert {lang for lang, hooks in LANGUAGE_QUIRKS.items() if "file_prepass" in hooks} == {"php"}
    assert {lang for lang, hooks in LANGUAGE_QUIRKS.items() if "segment_strip" in hooks} == {"jcl"}


def test_merge_refuses_a_language_two_families_claim_and_an_unknown_hook():
    with pytest.raises(ValueError, match="two families"):
        _merge_quirks({"ruby": {"positional": "a"}}, {"ruby": {"pattern": "b"}})
    with pytest.raises(ValueError, match="unknown hooks"):
        _merge_quirks({"ruby": {"postional": "a"}})


def test_the_re_exports_detector_and_tests_import_still_resolve():
    for name in ("CPP_CHAR_LITERAL_PATTERN", "CPP_DIGIT_SEPARATED_NUMBER_PATTERN", "CPP_LANG_IDS"):
        assert hasattr(prism_mod, name), name
    assert prism_mod.CPP_LITERAL_MASK_PATTERN


def test_ruby_blanks_its_block_spans_before_the_docstring_pass(engine):
    code = engine.split_streams('=begin\n"""x\n=end\ny = """s"""\n', "ruby")["code_stream"]
    assert "y =" in code
    assert "=begin" not in code


@pytest.mark.parametrize("lang_id", ["javascript", "typescript", "shell"])
def test_a_hashbang_header_leaves_the_code_stream_with_its_line_kept(lang_id, engine):
    result = engine.split_streams("#!/usr/bin/env tool set -e\nx = 1\n", lang_id)
    assert "#!" not in result["code_stream"]
    assert "#!/usr/bin/env tool set -e" in result["comment_stream"]
    assert result["code_stream"].startswith("\n")


def test_a_hashbang_stays_code_in_a_language_without_the_hook(engine):
    assert "#!" in engine.split_streams("#!/usr/bin/env tool\nint x = 1;\n", "java")["code_stream"]
