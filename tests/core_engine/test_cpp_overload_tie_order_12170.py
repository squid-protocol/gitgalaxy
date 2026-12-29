"""#12170: which C++ overload wins a tie depends on where it is written, never on the order (weight) it is listed in."""

import itertools

import pytest

from gitgalaxy.core.call_resolver import _cpp_tie_order, resolve_calls


def _fn(name, line, owner=None, args=0, calls=()):
    f = {"name": name, "start_line": line, "args": args, "calls_out_to": list(calls), "calls_out_qualifiers": {}}
    if owner:
        f["parent_class_name"] = owner
    return f


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_a_tie_links_the_last_written_overload_whatever_the_listing_order(order):
    overloads = [_fn("fmt", 10, args=1), _fn("fmt", 20, args=1), _fn("fmt", 30, args=1)]
    files = [
        {"path": "a.cc", "lang_id": "cpp", "functions": [_fn("run", 3, calls=["fmt"])], "classes": []},
        {"path": "fmt.h", "lang_id": "cpp", "functions": [overloads[i] for i in order], "classes": []},
    ]
    lines = {s["dst_line"] for s in resolve_calls(files)[0] if s["callee"] == "fmt"}
    assert lines == {30}


def test_free_functions_come_first_and_classes_keep_their_listed_order():
    listed = [_fn("print", 6, "Engine"), _fn("print", 11, "Main"), _fn("print", 40, "Engine"), _fn("print", 2)]
    assert [f["start_line"] for f in _cpp_tie_order(listed)] == [2, 40, 11, 6]


def test_other_names_do_not_move():
    listed = [_fn("a", 9), _fn("b", 1), _fn("a", 12), _fn("c", 5)]
    assert [f["start_line"] for f in _cpp_tie_order(listed)] == [12, 1, 9, 5]
