"""#9328: `T u(x);` reaches the one out-of-line `T::T` in a file of another stem that includes T's header.

fmt: class `utf8_to_utf16` in format.h, its constructor in format-inl.h (libclang links the call there).
"""

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, resolve_calls


def _fn(name, line, owner=None, args=0, calls=(), arities=None):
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
    return f


def _file(path, functions, classes=()):
    return {"path": path, "lang_id": "cpp", "functions": functions, "classes": list(classes)}


def _confident(files, edges):
    rows = resolve_calls(files, edges)[0]
    return [
        (r["dst_path"], r["dst_line"])
        for r in rows
        if r["src_name"] == "run" and r["resolution"] in CONFIDENT_RESOLUTIONS
    ]


def _universe(ctors, extra_edges=()):
    header = _file("include/fmt.h", [], [{"name": "Conv", "start_line": 1}])
    impl = _file("include/fmt-inl.h", ctors)
    caller = _file("include/chrono.h", [_fn("run", 3, calls=["Conv"], arities={"Conv": [1]})])
    edges = [
        {"src": "include/chrono.h", "dst": "include/fmt.h", "edge_kind": "import"},
        {"src": "include/fmt-inl.h", "dst": "include/fmt.h", "edge_kind": "import"},
        *extra_edges,
    ]
    return [header, impl, caller], edges


def test_the_only_out_of_line_ctor_in_an_including_file_is_the_target():
    files, edges = _universe([_fn("detail::Conv::Conv", 9, "Conv", 1)])
    assert _confident(files, edges) == [("include/fmt-inl.h", 9)]


def test_the_header_including_its_inl_file_also_links():
    files, edges = _universe([_fn("Conv::Conv", 9, "Conv", 1)])
    edges = [e for e in edges if e["src"] != "include/fmt-inl.h"]
    edges.append({"src": "include/fmt.h", "dst": "include/fmt-inl.h", "edge_kind": "import"})
    assert _confident(files, edges) == [("include/fmt-inl.h", 9)]


def test_a_ctor_in_an_unrelated_file_is_not_joined():
    files, edges = _universe([_fn("Conv::Conv", 9, "Conv", 1)])
    edges = [e for e in edges if e["src"] != "include/fmt-inl.h"]
    assert (("include/fmt-inl.h", 9)) not in _confident(files, edges)


def test_two_cross_stem_definitions_are_not_guessed():
    files, edges = _universe([_fn("Conv::Conv", 9, "Conv", 1), _fn("Conv::Conv", 19, "Conv", 2)])
    assert not [t for t in _confident(files, edges) if t[0] == "include/fmt-inl.h"]
