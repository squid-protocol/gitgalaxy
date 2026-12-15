"""#10707: a Solidity base constructor named in a constructor header or a contract's base list is marked as one."""

import pytest

from gitgalaxy.core.detector import _in_init_list_head, _solidity_base_list_spans, _solidity_ctor_header_span


def _marked(text, spans, name):
    pos = text.index(name)
    return any(_in_init_list_head(text, sp, pos) for sp in spans)


def test_ctor_header_entries_not_body_or_arguments():
    text = "constructor(uint a) public Base(a) Mod(f(1)) { g(); }"
    span = _solidity_ctor_header_span(text)
    assert span is not None
    assert _in_init_list_head(text, span, text.index("Base"))
    assert _in_init_list_head(text, span, text.index("Mod"))
    assert not _in_init_list_head(text, span, text.index("f(1"))  # an argument's own call
    assert not _in_init_list_head(text, span, text.index("g("))  # the body


def test_ctor_header_without_parameter_list_is_none():
    assert _solidity_ctor_header_span("function f() {}") is None


@pytest.mark.parametrize("head", ["contract", "abstract contract"])
def test_base_list_entries(head):
    text = f"{head} A is B(1, f(2)), C {{\n    uint x = h();\n}}"
    spans = _solidity_base_list_spans(text)
    assert len(spans) == 1
    assert _marked(text, spans, "B(")
    assert not _marked(text, spans, "f(2")
    assert not _marked(text, spans, "h(")


def test_no_base_list():
    assert _solidity_base_list_spans("contract A { uint isolated; }") == []
