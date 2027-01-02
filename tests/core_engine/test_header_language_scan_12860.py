"""#12860: a header with one candidate language is scanned only until its confidence is full."""

import math

import pytest

from gitgalaxy.core import temporal_verbs
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_lens import LanguageDetector
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

HEADER = (
    "#ifndef A_H\n#define A_H\n" + "".join(f"int probe_{i}(const char *p, int n);\n" for i in range(200)) + "#endif\n"
)
SPARSE = "#define ONE 1\n" + "\n" * 2000


class _CountingRule:
    def __init__(self, hits):
        self.hits, self.calls = hits, 0

    def findall(self, _text):
        self.calls += 1
        return ["x"] * self.hits


def _detector(**rules_by_lang):
    languages = {lang: {"extensions": [".zz"], "rules": rules} for lang, rules in rules_by_lang.items()}
    return LanguageDetector(languages, {})


@pytest.mark.parametrize("text", [HEADER, SPARSE, "just some words\n" * 30, ""])
@pytest.mark.parametrize("claimed", ["undeterminable", "c"])
def test_the_verdict_equals_the_full_count(text, claimed):
    lens = LanguageDetector(LANGUAGE_DEFINITIONS, LEXICAL_FAMILY_HEURISTICS)
    loc = text.count("\n") + 1
    full = lens._score_lexical_candidate("c", text, loc, len(text), claimed, None, {}, {})
    want = ("plaintext", 0.5) if full < 3.0 else ("c", min(full / 50.0, 1.0))

    assert lens._tier_3_lexical_scan(text, ".h", claimed_lang=claimed) == want


def test_the_count_stops_once_the_confidence_is_full():
    dense, later = _CountingRule(100), _CountingRule(100)
    lens = _detector(only={"dense": dense, "later": later})

    assert lens._tier_3_lexical_scan("x" * 500, ".zz") == ("only", 1.0)
    assert (dense.calls, later.calls) == (1, 0)


def test_a_sparse_file_is_still_counted_in_full():
    first, second = _CountingRule(1), _CountingRule(1)
    lens = _detector(only={"first": first, "second": second})

    assert lens._tier_3_lexical_scan("x" * 500, ".zz") == ("only", pytest.approx(20 / math.log1p(1) / 50))
    assert (first.calls, second.calls) == (1, 1)


def test_two_candidates_are_compared_on_their_full_scores():
    """The first language fills the confidence at once; the second must still be able to outscore it."""
    lens = _detector(
        low={"a": _CountingRule(40), "b": _CountingRule(1)}, high={"a": _CountingRule(40), "b": _CountingRule(60)}
    )

    assert lens._tier_3_lexical_scan("x" * 500, ".zz") == ("high", 1.0)


def test_a_folder_of_headers_is_fingerprinted_once_for_all_its_votes(tmp_path, monkeypatch):
    """Gravity asks about C and C++, the proof-only vote about C and Objective-C: same files, same fingerprints."""
    for name in "abc":
        (tmp_path / f"{name}.h").write_text("@interface Probe\n@end\n" if name != "c" else HEADER)
    lens = LanguageDetector(LANGUAGE_DEFINITIONS, LEXICAL_FAMILY_HEURISTICS)
    real, read = lens._tier_2_fingerprint_check, []
    monkeypatch.setattr(lens, "_tier_2_fingerprint_check", lambda text, ext: read.append(ext) or real(text, ext))
    target = tmp_path / "c.h"

    assert lens._resolve_by_sibling_content(target, ".h", ["c", "cpp"]) == (None, 0.0)
    assert lens._resolve_by_sibling_content(target, ".h", ["c", "objective-c"], min_votes=2) == ("objective-c", 1.0)
    assert lens._resolve_by_sibling_content(target, ".h", ["c", "objective-c"], min_votes=3) == (None, 0.0)
    assert len(read) == 3


def test_the_c_verbs_of_a_header_keep_their_lines():
    code = "/* a\n b */\nint f(void);\nstatic void g(void) {\n  sleep(1);\n  pthread_mutex_lock(&m);\n}\n"
    rows = temporal_verbs.extract_c_cpp_temporal_verbs(code)

    assert [(r["verb"], r["line"]) for r in rows] == [("defer", 5), ("serialise", 6)]
