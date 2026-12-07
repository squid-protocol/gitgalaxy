"""#9042 (step S3): a C call through a struct member (`x->f()`) lists the functions bound to (type of `x`, `f`) as
`dispatch` candidates, never as an edge. No type, no binding, or a type the text does not settle: nothing."""

import sqlite3
import tracemalloc

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.c_pointer_calls import mark_variable_calls
from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

HEADER = (
    "typedef struct ops_s ops_t;\n"
    "struct ops_s {\n  int (*go)(int);\n};\n"
    "struct conn {\n  const struct ops_s *ops; /* the table */\n  struct conn *next;\n};\n"
    "typedef struct {\n  ops_t *ops;\n} handle_t;\n"
)
IMPLS = "int go_a(int x) {\n  return x;\n}\nint go_b(int x) {\n  return x;\n}\n"
TABLE = "static const struct ops_s table = { .go = go_a };\n"


def _file(path: str, code: str, lang: str = "c"):
    units = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {"path": path, "lang_id": lang, "functions": units, "classes": [], "raw_imports": []}


def _repo(caller: str, tables: str = TABLE, header: str = HEADER):
    return [_file("h.h", header), _file("t.c", IMPLS + tables), _file("c.c", caller)]


def _resolve(files):
    edges = [{"src": "c.c", "dst": "h.h", "edge_kind": "import", "weight": 1.0, "import_statements": 1}]
    return resolve_calls(files, edges)


def _candidates(files) -> list[tuple]:
    sites, _ = _resolve(files)
    return sorted((s["src_name"], s["callee"], d["dst_name"]) for s in sites for d in s.get("dispatch", []))


def _run(body: str, header: str = "void run(struct conn *c, struct ops_s *o)") -> str:
    return header + " {\n  " + body + "\n}\n"


@pytest.mark.parametrize(
    "caller",
    [
        _run("o->go(1);"),
        _run("o.go(1);", "void run(struct ops_s o)"),
        _run("o->go(1);", "void run(const struct ops_s *o)"),
        _run("struct ops_s *o = pick();\n  o->go(1);", "void run(void)"),
        _run("struct ops_s o;\n  o.go(1);", "void run(void)"),
        "static struct ops_s *o;\n" + _run("o->go(1);", "void run(void)"),
        _run("o->go(1);", "void run(o)\n  struct ops_s *o;\n"),
    ],
)
def test_a_typed_receiver_lists_the_bound_function(caller):
    assert _candidates(_repo(caller)) == [("run", "go", "go_a")]


@pytest.mark.parametrize(
    "tables",
    [
        TABLE + "void set(struct ops_s *o) {\n  o->go = go_b;\n}\n",
        TABLE + "void set(void) {\n  struct ops_s o = { .go = go_b };\n  use(&o);\n}\n",
        TABLE + "static const struct ops_s other = { .go = go_b };\n",
    ],
)
def test_every_binding_form_adds_its_implementation(tables):
    assert _candidates(_repo(_run("o->go(1);"), tables)) == [("run", "go", "go_a"), ("run", "go", "go_b")]


@pytest.mark.parametrize(
    "caller",
    [
        _run("o->go(1);", "void run(void *o)"),
        _run("o->go(1);", "void run(struct other *o)"),
        _run("o->go(1);", "void run(void)"),  # nothing declares it
        _run("o->stop(1);"),  # no binding for the field
        _run("c->ops->go(1);"),  # a member's type is not followed yet
        _run("o->go(1);", "void run(ops_t *o)"),  # a typedef is matched only as written
        _run("c->go(1);"),  # the same field name, another struct
        _run("o->go(1);\n  { struct other *o = 0; }"),  # declared two ways
        "static struct ops_s *o;\n" + _run("o->go(1);", "void run(void (*o)(int))"),
        "static struct ops_s *o;\n" + _run("int n, *o;\n  o->go(1);", "void run(void)"),
        _run('puts("o->go(1)"); /* o->go(1); */'),
        _run("get(c)->go(1);"),
    ],
)
def test_no_candidate_without_a_settled_type_and_binding(caller):
    assert _candidates(_repo(caller)) == []


@pytest.mark.parametrize(
    "tables",
    [
        "static const struct ops_s table = { .go = IDLE };\n",  # a constant
        "static const struct ops_s table = { go_a };\n",  # positional: no field is recorded
        "static const struct other table = { .go = go_a };\n",
        "void set(struct ops_s *o, int (*go_a)(int)) {\n  o->go = go_a;\n}\n",  # a parameter
    ],
)
def test_a_binding_must_name_a_function(tables):
    assert _candidates(_repo(_run("o->go(1);"), tables)) == []


def test_a_typedef_name_matches_a_binding_written_the_same_way():
    files = _repo(_run("o->go(1);", "void run(ops_t *o)"), "static ops_t table = { .go = go_a };\n")
    assert _candidates(files) == [("run", "go", "go_a")]


@pytest.mark.parametrize(
    ("caller", "definition"),
    [
        (_run("o->go(1);"), "struct ops_s {\n  void (*go)(void);\n};\n"),
        (_run("o->go(1);", "void run(ops_t *o)"), "typedef struct {\n  void (*go)(void);\n} ops_t;\n"),
    ],
)
def test_a_type_two_files_define_gives_nothing(caller, definition):
    unit = "void other(void) {\n}\n"
    tables = "static ops_t table = { .go = go_a };\n" if "ops_t" in caller else TABLE
    files = _repo(caller, tables, definition + unit)
    assert _candidates(files) == [("run", "go", "go_a")]  # one definition
    assert _candidates([*files, _file("x.h", definition + unit.replace("other", "more"))]) == []


def test_type_facts_add_no_unit():
    assert _file("h.h", HEADER)["functions"] == []
    assert [u["name"] for u in _file("c.c", HEADER + _run("o->go(1);"))["functions"]] == ["run"]


def test_candidates_change_no_step_and_cpp_gets_none():
    files = _repo(_run("o->go(1);"))
    sites, stats = _resolve(files)
    (call,) = [s for s in sites if s["callee"] == "go"]
    assert (call["step"], call["dst_path"]) == ("none", None)
    _, unbound_stats = _resolve(_repo(_run("c->ops->go(1);"), ""))
    assert stats["by_step"] == unbound_stats["by_step"]
    cpp = [_file("a.cpp", HEADER + IMPLS + TABLE + _run("o->go(1);"), "cpp")]
    assert not any("dispatch" in s for s in resolve_calls(cpp, [])[0])


def test_candidates_persist_and_rehydrate(tmp_path):
    files = _repo(_run("o->go(1);"))
    sites, stats = _resolve(files)
    session = {"target": "R", "git_audit": {"commit_hash": "c9042", "latest_commit_date": "2026-12-04T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(files, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    query = (
        "SELECT s.file_path, c.callee, c.struct_type, d.file_path, b.file_path, c.binding_line, "
        "c.src_func_id IS NOT NULL, c.dst_func_id IS NOT NULL FROM fcall_dispatch_candidates c "
        "JOIN file_data s ON s.id = c.src_file_id JOIN file_data d ON d.id = c.dst_file_id "
        "JOIN file_data b ON b.id = c.binding_file_id"
    )
    with sqlite3.connect(db) as conn:
        assert conn.execute(query).fetchall() == [("c.c", "go", "struct ops_s", "t.c", "t.c", 7, 1, 1)]
        assert conn.execute("SELECT callee FROM fcall_external WHERE callee = 'go'").fetchall() == [("go",)]
        assert conn.execute("SELECT COUNT(*) FROM fcall_candidates").fetchone() == (0,)
    cache = StateRehydrator(db).load_state("R")["ram_cache"]
    restored = [{"path": p, **node} for p, node in cache.items()]
    assert _candidates(restored) == _candidates(files) == [("run", "go", "go_a")]


@pytest.mark.parametrize(
    "build",
    [
        lambda n: "struct s {" * n,
        lambda n: "typedef int t;\n" + "}" + " " * (n * 20) + "x\n",
        lambda n: "typedef int t;\n" + "} a;\n" * n,
        lambda n: "struct" + " " * (n * 20) + "s\n",
        # 4x the calls: 4000 of them run under the helper's 50 ms floor (`_timing.MIN_RELIABLE_S`)
        lambda n: "void run(T *o) {\n" + "  o->go(1);\n" * (n * 4) + "}\n",
        lambda n: "static T *o;\n" * (n // 4),
    ],
)
def test_the_type_pass_is_linear(build):
    def run(n):
        code = build(n)
        unit = {"name": "run", "start_idx": 0, "end_idx": len(code), "start_line": 1, "calls_out_to": ["go"]}
        unit["calls_out_qualifiers"] = {"go": ["o"]}
        mark_variable_calls(code, [unit])

    assert_scales_linearly(run, 4000, 16000, what="type pass")


@pytest.mark.parametrize(
    "code, bytes_per_char",
    [
        ("void run(T *o) {\n" + "  o->go(1);\n" * 4000 + "}\n", 60),  # 34; 95 with a match object per token
        ("static T t[] = {" + "a, " * 4000 + "};\nvoid run(void) { }\n", 85),  # 53; 124
        ("void run(void) {\n T t[] = {" + "a, " * 4000 + "};\n}\n", 90),  # 63; 125
    ],
    ids=["call arguments", "file-scope table", "local table"],
)
def test_the_type_pass_holds_no_match_object_per_token(code, bytes_per_char):
    """#10451: what made the linearity test above fail on a loaded runner, as a bound no runner's speed moves."""
    unit = {"name": "run", "start_idx": code.index("void run"), "end_idx": len(code), "start_line": 1}
    unit |= {"calls_out_to": ["go"], "calls_out_qualifiers": {"go": ["o"]}}
    tracemalloc.start()
    try:
        mark_variable_calls(code, [unit])
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < bytes_per_char * len(code), f"{peak / len(code):.0f} bytes per input character"
