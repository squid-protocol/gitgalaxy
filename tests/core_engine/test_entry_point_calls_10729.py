"""#10729: a CALL naming a program's alternate `ENTRY 'X'` point reaches the program that declares it.

Both layers read the name: `resolve_invocations` (the file edge) and `resolve_calls` (the paragraph edge).
"""

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.invocation_resolver import entry_point_programs, resolve_invocations


def _program(path, programs, entries=(), paragraphs=(), sites=()):
    """A parsed COBOL member: `programs` (name, line), `entries` (name, line), `paragraphs` (name, line, calls)."""
    return {
        "path": path,
        "lang_id": "cobol",
        "classes": [{"name": n, "start_line": line} for n, line in programs],
        "entry_points": [{"kind": "ENTRY", "entry_name": n, "line": line} for n, line in entries],
        "functions": [{"name": n, "start_line": line, "loc": 3, "calls_out_to": list(c)} for n, line, c in paragraphs],
        "call_sites": [{"verb": verb, "form": "literal", "target": t, "line": 6} for verb, t in sites],
    }


def _caller(*callees, verb="CALL", path="app.cbl"):
    return _program(
        path,
        [("APP", 2)],
        paragraphs=[("MAIN-PARA", 5, callees)],
        sites=[(verb, c) for c in callees],
    )


def _both(files):
    """(file-level destinations, paragraph-level (path, name) destinations) of app.cbl."""
    _sites, edges = resolve_invocations(files)
    calls, _stats = resolve_calls(files)
    return (
        sorted(e["dst"] for e in edges if e["src"] == "app.cbl"),
        sorted((s["dst_path"], s["dst_name"]) for s in calls if s["src_path"] == "app.cbl" and s["dst_path"]),
    )


def test_call_of_an_entry_name_reaches_the_declaring_program():
    sub = _program("SUB.cbl", [("SUB", 2)], entries=[("SUBENT", 9)])
    assert _both([_caller("SUBENT"), sub]) == (["SUB.cbl"], [("SUB.cbl", "SUB")])


def test_a_program_id_wins_over_an_entry_name():
    real = _program("REAL.cbl", [("SUBENT", 2)])
    alias = _program("SUB.cbl", [("SUB", 2)], entries=[("SUBENT", 9)])
    assert _both([_caller("SUBENT"), alias, real]) == (["REAL.cbl"], [("REAL.cbl", "SUBENT")])


def test_an_entry_name_never_shadows_a_paragraph_of_that_name():
    app = _program(
        "app.cbl",
        [("APP", 2)],
        paragraphs=[("MAIN-PARA", 5, ["SUBENT"]), ("SUBENT", 8, [])],
    )
    sub = _program("SUB.cbl", [("SUB", 2)], entries=[("SUBENT", 9)])
    assert _both([app, sub])[1] == [("app.cbl", "SUBENT")]


def test_cics_link_does_not_use_entry_names():
    sub = _program("SUB.cbl", [("SUB", 2)], entries=[("SUBENT", 9)])
    sites, edges = resolve_invocations([_caller("SUBENT", verb="LINK"), sub])
    assert [s["resolved_path"] for s in sites] == [None]
    assert edges == []


def test_the_nearest_of_several_declarers_is_picked():
    near = _program("a/SUB.cbl", [("SUB", 2)], entries=[("SUBENT", 9)])
    far = _program("b/OTHER.cbl", [("OTHER", 2)], entries=[("SUBENT", 9)])
    files = [_caller("SUBENT", path="a/app.cbl"), far, near]
    sites, _edges = resolve_invocations(files)
    assert [s["resolved_path"] for s in sites] == ["a/SUB.cbl"]
    calls, _stats = resolve_calls(files)
    assert [s["dst_path"] for s in calls] == ["a/SUB.cbl"]


def test_the_owner_is_the_program_the_statement_sits_in():
    member = _program("LIB.cbl", [("SUBA", 2), ("SUBB", 8)], entries=[("INA", 6), ("INB", 12)])
    assert [(name, unit["name"]) for name, unit in entry_point_programs(member)] == [("INA", "SUBA"), ("INB", "SUBB")]


def test_a_procedure_division_row_and_another_language_declare_nothing():
    sub = _program("SUB.cbl", [("SUB", 2)])
    sub["entry_points"] = [{"kind": "PROCEDURE", "entry_name": None, "line": 5}]
    assert entry_point_programs(sub) == []
    other = _program("SUB.pli", [("SUB", 2)], entries=[("SUBENT", 9)])
    other["lang_id"] = "pli"
    assert entry_point_programs(other) == []
