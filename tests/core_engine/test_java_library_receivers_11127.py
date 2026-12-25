"""#11127: a Java call on a string literal, a java.lang result or a JDK construction is the library's."""

import pytest

from gitgalaxy.core.call_resolver import _java_jdk_chain, _java_jdk_import
from gitgalaxy.core.detector import _on_string_literal
from gitgalaxy.core.return_types import extract_expr_chain


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('"abc".length', True),
        ('"abc"\n    .length', True),
        ('("abc").length', False),
        ('f("abc").length', False),
        ("name.length", False),
        ('"abc" + length', False),
    ],
)
def test_on_string_literal(text, expected):
    assert _on_string_literal(text, text.rindex("length")) is expected


def test_chain_rooted_at_a_literal_reads_as_string():
    text = '"abc".trim().length'
    pos = text.rindex("length")
    assert extract_expr_chain(text, pos, (".",), java=True) == "String.trim()"
    assert extract_expr_chain(text, pos, (".",)) is None  # other languages are unchanged


@pytest.mark.parametrize(
    ("chain", "imports", "expected"),
    [
        ("String.valueOf()", (), True),
        ("String()", (), True),
        ("ArrayList()", ("java.util.ArrayList",), True),
        ("ArrayList()", (), False),
        ("Thread.currentThread()", (), False),  # hands back a repo subclass
        ("Util.make()", (), False),
    ],
)
def test_jdk_chain(chain, imports, expected):
    assert _java_jdk_chain(chain, imports) is expected


def test_only_a_jdk_single_type_import_binds_the_name():
    assert _java_jdk_import("List", ("java.util.List",))
    assert not _java_jdk_import("List", ("java.util", "util.List", "java.util.*"))
