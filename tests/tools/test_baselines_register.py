"""The tests/ root data sheet (baselines_register.py): every data file is described, and each command it gives is real."""

import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import baselines_register as br  # noqa: E402
import generated_docs  # noqa: E402

REPO = TOOLS.parents[1]


def test_every_data_file_at_tests_root_is_described():
    assert br.undescribed() == [], "add a DESCRIBE line in tests/tools/baselines_register.py for each"


def test_no_description_outlives_its_file():
    names = {name for name, _, _ in br.rows()}
    assert set(br.DESCRIBE) - names == set()


def test_each_regenerate_command_names_a_real_tool_and_flag():
    for name, text in br.DESCRIBE.items():
        for path, flag in re.findall(r"`(?:python )?(tests/[\w/.-]+\.py)((?: --[\w-]+)*)", text):
            src = (REPO / path).read_text(encoding="utf-8")
            for f in flag.split():
                assert f in src, f"{name}: {path} has no {f}"


def test_language_families_collapse_to_one_row():
    files = ["tests/tree_sitter_accuracy_baseline_go.json", "tests/tree_sitter_accuracy_baseline_c.json",
             "tests/ruff_audit_baseline.json", "tests/sub/ignored.json", "tests/README.md"]  # fmt: skip
    rows = {name: n for name, n, _ in br.rows(files)}
    assert rows == {"tree_sitter_accuracy_baseline_<lang>.json": 2, "ruff_audit_baseline.json": 1}


def test_the_sheet_is_a_generated_page_not_a_committed_file():
    assert "docs/agents/baselines-register.md" in generated_docs.PAGES
    assert not (REPO / "docs" / "agents" / "baselines-register.md").exists()
    text = br.render()
    assert text == br.render()  # deterministic, as generated_docs.check requires
    for name, _, _ in br.rows():
        assert f"| `{name}` |" in text
