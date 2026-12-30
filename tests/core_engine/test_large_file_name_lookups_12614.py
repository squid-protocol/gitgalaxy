"""#12614: two per-function lookups over whole-file data made a 72k-line generated Zig file take minutes."""

import pytest

from gitgalaxy.core import receiver_types
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def test_an_api_line_naming_a_longer_word_does_not_declare_the_shorter_one():
    """`probe` is only part of `probe_all`: the word lookup must keep the search's boundaries."""
    code = "fn probe(x: i32) i32 {\n    return x;\n}\n\npub fn probe_all(x: i32) i32 {\n    return x;\n}\n"
    result = StructuralExtractor("zig", LANGUAGE_DEFINITIONS).splice(code, "")

    assert {f["name"] for f in result["functions"] if f.get("usage_status") == 1} == {"probe", "probe_all"}
    assert result["api_declared_orphans"] == 1


def test_plain_word_names_are_not_searched_for_one_by_one(monkeypatch):
    """The cost that grew with functions x api text: no boundary pattern may be built over the joined api text."""
    names = [f"probe_{i}" for i in range(40)]
    code = "\n".join(f"pub fn {n}(x: i32) i32 {{\n    return x;\n}}\n" for n in names)
    extractor = StructuralExtractor("zig", LANGUAGE_DEFINITIONS)
    from gitgalaxy.core import detector

    real, searched = detector.re.search, []

    def spy(pattern, string, *args, **kwargs):
        if isinstance(string, str) and names[0] in string and names[-1] in string:
            searched.append(pattern)
        return real(pattern, string, *args, **kwargs)

    monkeypatch.setattr(detector.re, "search", spy)
    result = extractor.splice(code, "")

    assert result["api_declared_orphans"] == len(names)
    assert not [p for p in searched if "probe_" in str(getattr(p, "pattern", p))]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_zig_file_names_follow_the_file(order):
    """The remembered aliases belong to one file: the next file's fields must not be answered from them."""
    files = [
        receiver_types.file_field_types("zig", "const A = std.fs.File;\n"),
        receiver_types.file_field_types("zig", "const A = std.net.Stream;\n"),
    ]
    want = ["std.fs.File", "std.net.Stream"]
    for i in (*order, *order):
        assert receiver_types.receiver_types("zig", "", ["A"], files[i]) == {"A": want[i]}
