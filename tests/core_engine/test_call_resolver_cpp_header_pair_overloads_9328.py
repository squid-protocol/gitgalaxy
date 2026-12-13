"""#9328: a C++ class's overloads are one set across its header and the header's own translation unit.

`file::file(cstring_view, int)` is defined out of line in os.cc, beside the inline `file(...)` ctors in os.h.
libclang links `file f(path, flags)` to the os.cc definition; the resolver used to see only the header's three
and left the 2-argument call an ambiguous `overload` row (fmt: 16 edges on `file`, `read`, `buffered_file`).
"""

import pytest

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, resolve_calls


def _fn(name, line, owner=None, args=0, calls=(), arities=None, shape=None):
    f = {
        "name": name,
        "start_line": line,
        "args": args,
        "calls_out_to": list(calls),
        "calls_out_qualifiers": {c: [""] for c in calls},
    }
    if owner:
        f["parent_class_name"] = owner
    if arities is not None:
        f["calls_out_arities"] = arities
    if shape:
        f["def_shape"] = shape
    return f


def _file(path, functions, lang="cpp"):
    return {"path": path, "lang_id": lang, "functions": functions, "classes": []}


def _universe(extra=(), lang="cpp"):
    header = _file("include/os.h", [_fn("Box", 5, "Box", 1), _fn("Box", 9, "Box", 0)], lang)
    header["classes"] = [{"name": "Box", "start_line": 1}]
    unit = _file("src/os.cc", [_fn("Box::Box", 20, "Box", 2)], lang)
    caller = _file("test/use.cc", [_fn("run", 3, calls=["Box"], arities={"Box": [2]})], lang)
    return [header, unit, caller, *extra]


_EDGES = [{"src": "test/use.cc", "dst": "include/os.h", "edge_kind": "import"}]


def _rows(files, callee="Box"):
    return [s for s in resolve_calls(files, _EDGES)[0] if s["callee"] == callee and s["src_name"] == "run"]


def test_the_out_of_line_definition_joins_the_headers_overloads():
    confident = [r for r in _rows(_universe()) if r["resolution"] in CONFIDENT_RESOLUTIONS]
    assert [(r["dst_path"], r["dst_line"]) for r in confident] == [("src/os.cc", 20)]


def test_a_count_only_the_header_fits_still_picks_the_header():
    files = _universe()
    files[2]["functions"][0]["calls_out_arities"] = {"Box": [0]}
    confident = [r for r in _rows(files) if r["resolution"] in CONFIDENT_RESOLUTIONS]
    assert [(r["dst_path"], r["dst_line"]) for r in confident] == [("include/os.h", 9)]


def test_a_count_two_overloads_fit_stays_an_ambiguous_overload():
    files = _universe(extra=[_file("src/os.cc.extra", [])])
    files[1]["functions"].append(_fn("Box::Box", 30, "Box", 2))
    rows = _rows(files)
    assert not [r for r in rows if r["resolution"] in CONFIDENT_RESOLUTIONS]
    assert any(r["step"] == "overload" for r in rows)


def test_a_same_named_class_under_another_file_stem_is_not_joined():
    files = _universe(extra=[_file("src/elsewhere.cc", [_fn("Box::Box", 7, "Box", 2)])])
    confident = [r for r in _rows(files) if r["resolution"] in CONFIDENT_RESOLUTIONS]
    assert [(r["dst_path"], r["dst_line"]) for r in confident] == [("src/os.cc", 20)]


def test_a_different_owner_with_the_same_stem_is_not_joined():
    files = _universe()
    files[1]["functions"].append(_fn("Other::Box", 40, "Other", 2))
    confident = [r for r in _rows(files) if r["resolution"] in CONFIDENT_RESOLUTIONS]
    assert [(r["dst_path"], r["dst_line"]) for r in confident] == [("src/os.cc", 20)]


@pytest.mark.parametrize("lang", ["java", "c"])
def test_other_languages_keep_their_per_file_overload_set(lang):
    rows = _rows(_universe(lang=lang))
    assert not any(r["dst_path"] == "src/os.cc" and r["resolution"] in CONFIDENT_RESOLUTIONS for r in rows)
