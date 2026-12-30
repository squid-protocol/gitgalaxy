"""The parser oracle reads Java `time_date_logic` and Ruby `bitwise_ops` as the rules do (#12205, #12200), on the same snippets."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("tree_sitter_language_pack")
import family_oracle_ts as ts  # noqa: E402

from tests.extraction.test_java_time_ruby_bitwise_12200 import JAVA, RUBY, java_class  # noqa: E402


def _oracle(lang: str, key: str, src: str) -> int:
    oracle = ts.get_oracle(lang)
    node = next(n for (name, _line), n in oracle.index(src).items() if name == "f")
    return oracle.count(node)[0].get(key, 0)


@pytest.mark.parametrize(("code", "sites"), JAVA)
def test_java_time_oracle(code: str, sites: int) -> None:
    assert (_oracle("java", "time", java_class(code)) > 0) == (sites > 0)


@pytest.mark.parametrize(
    ("code", "sites"), [*RUBY, ("1 << (limit * 8 - 1)", 1), ("list << item", 0), ("kept = keys & %i[a b]", 0)]
)
def test_ruby_bitwise_oracle(code: str, sites: int) -> None:
    assert _oracle("ruby", "bitwise", f"def f\n  {code}\nend\n") == sites
