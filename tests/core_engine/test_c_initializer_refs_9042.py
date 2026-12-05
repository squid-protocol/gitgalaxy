"""#9042 (steps S2, S2b, S4): a function named as an entry of a C aggregate initializer, stored in a struct field
inside a function, or passed as an argument of a call, is a use of it (`reference` rows), kept only for a function
of the same file or of the one visible file that defines the name. Everything else (a parameter, a local, a
variable, a macro, a field, a tag, an operand) is no row. The field written is kept as an `fptr_binding_data` row."""

import sqlite3

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.c_pointer_calls import mark_variable_calls
from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

FN = "void on_open(int x) {\n  use(x);\n}\n"
UNIT = "__global_context__"


def _file(path: str, code: str, lang: str = "c"):
    units = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {"path": path, "lang_id": lang, "functions": units, "classes": [], "raw_imports": []}


def _edges(*pairs):
    return [{"src": s, "dst": d, "edge_kind": "import", "weight": 1.0, "import_statements": 1} for s, d in pairs]


def _references(files, edges=()):
    sites, _ = resolve_calls(files, list(edges))
    return sorted((s["src_path"], s["callee"], s["step"], s["dst_path"]) for s in sites if s.get("kind") == "reference")


def _names(code: str) -> list[str]:
    return [n for u in _file("a.c", code)["functions"] if u["name"] == UNIT for n in u["references_to"]]


@pytest.mark.parametrize(
    "table",
    [
        "static const struct ops o = { .open = on_open };\n",
        "static const struct ops o = {\n  1, on_open,\n};\n",
        "struct ops o = { { .open = on_open }, 0 };\n",
        "static handler_t table[] = { on_open };\n",
        "static void (*table[])(int) = { 0, on_open };\n",
        "static handler_t table[] = { [CMD_OPEN] = on_open };\n",
        "static struct ops o = { .open = &on_open };\n",
        "static struct ops o = { .open = (open_cb)on_open };\n",
        "static struct ops o = { (void *) on_open, (cb_t) &on_open };\n",
        'static struct cmd cmds[] = {\n  { "open", on_open, 1 }, /* one */\n};\n',
        "struct ops o = {\n#ifdef HAVE_OPEN\n  .open = on_open,\n#else\n  0,\n#endif\n};\n",
        '#ifdef __cplusplus\nextern "C" {\n#endif\nstatic cb_t t[] = { on_open };\n#ifdef __cplusplus\n}\n#endif\n',
    ],
)
def test_a_table_entry_is_a_use_of_the_function(table):
    assert _references([_file("a.c", FN + table)]) == [("a.c", "on_open", "file", "a.c")]


@pytest.mark.parametrize(
    "code",
    [
        "static struct ops o = { .on_open = 0 };\n",  # a field designator
        "static struct ops o = { o.on_open, p->on_open };\n",  # a member
        "static struct ops o = { sizeof(struct on_open), offsetof(T, on_open) };\n",  # a tag, a member
        "static cb_t t[] = { WRAP(on_open), PASTE(x, on_open) };\n",  # a macro's argument
        "static int t[] = { on_open(1), on_open + 1, a | on_open, !on_open, a & on_open };\n",  # an operand
        "static int t[] = { [on_open] = 1 };\n",  # an index
        "enum e { on_open, other };\n",  # an enumerator
        "static cb_t h = on_open;\n",  # a scalar (a later slice)
        "void run(void) {\n  cb_t t[] = { on_open };\n}\n",  # a local table: `run`'s reference, not the file's
        'static const char *s[] = { "on_open", /* on_open, */ };\n',
        "#define TABLE = { on_open }\n",
        "void on_open(int x);\n",
        "static cb_t on_open;\nstatic cb_t t[] = { on_open };\n",  # the file's variable of that name
        "#define on_open other_fn\nstatic cb_t t[] = { on_open };\n",  # the file's macro of that name
        "static cb_t t[] = { on_open; };\n",  # no initializer
        "static cb_t t[] = { on_open,\n",  # unclosed
        "}\nstatic cb_t t[] = { on_open };\n",  # a stray brace: the depth cannot be trusted
    ],
)
def test_what_is_not_a_table_entry_is_not_recorded(code):
    assert "on_open" not in _names(code)


def test_the_import_step_needs_exactly_one_visible_definer():
    caller = _file("a.c", '#include "h.h"\nstatic cb_t t[] = { on_open };\n')
    one = [caller, _file("h.h", FN), _file("other.c", FN)]
    assert _references(one, _edges(("a.c", "h.h"))) == [("a.c", "on_open", "import", "h.h")]
    two = [caller, _file("h.h", FN), _file("i.h", FN)]
    assert _references(two, _edges(("a.c", "h.h"), ("a.c", "i.h"))) == []


@pytest.mark.parametrize(
    "files",
    [
        # the repo's one function of that name, which the file cannot see (`unique` is not enough)
        [("other.c", FN)],
        # another file's static
        [("other.c", "static " + FN)],
        # the same file defines it twice under `#if`
        [],
        # nothing defines it
        [("other.c", "void else_(void) {\n  x();\n}\n")],
    ],
)
def test_no_row_without_a_certain_definition(files):
    table = "static cb_t t[] = { on_open };\n"
    if not files:
        table = "#ifdef A\n" + FN + "#else\n" + FN + "#endif\n" + table
    assert _references([_file("a.c", table), *(_file(p, c) for p, c in files)]) == []


def test_the_unit_exists_only_for_a_table_and_has_no_weight():
    assert [u["name"] for u in _file("a.c", FN)["functions"]] == ["on_open"]
    units = _file("a.c", FN + "static cb_t t[] = { on_open, on_open };\n")["functions"]
    (unit,) = [u for u in units if u["name"] == UNIT]
    assert unit["references_to"] == ["on_open"]
    assert unit["calls_only"] and unit["is_synthetic_slice"]
    assert (unit["mag"], unit["impact"], unit["loc"], unit["start_line"], unit["calls_out_to"]) == (0, 0, 0, 0, [])


def test_cpp_is_not_read():
    units = _file("a.cpp", FN + "static cb_t t[] = { on_open };\n", "cpp")["functions"]
    assert UNIT not in [u["name"] for u in units]


def test_uses_persist_and_rehydrate(tmp_path):
    files = [_file("a.c", FN + "static cb_t t[] = { on_open };\n")]
    sites, stats = resolve_calls(files, [])
    session = {"target": "R", "git_audit": {"commit_hash": "c9042", "latest_commit_date": "2026-12-04T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(files, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT unit_name, references_to FROM synthetic_unit_data").fetchall() == [
        (UNIT, '["on_open"]')
    ]
    assert conn.execute("SELECT COUNT(*) FROM fcall_data WHERE kind = 'reference'").fetchone() == (1,)
    restored = [{"path": p, **n} for p, n in StateRehydrator(db).load_state("R")["ram_cache"].items()]
    assert _references(restored) == _references(files) == [("a.c", "on_open", "file", "a.c")]

    # a baseline written before the columns existed still restores everything else
    conn.execute("ALTER TABLE synthetic_unit_data DROP COLUMN references_to")
    conn.execute("ALTER TABLE synthetic_unit_data DROP COLUMN references_qualifiers")
    conn.commit()
    conn.close()
    (node,) = StateRehydrator(db).load_state("R")["ram_cache"].values()
    assert sorted(f["name"] for f in node["functions"]) == [UNIT, "on_open"]


def _uses(code: str, unit: str = "run") -> list[str]:
    return [n for u in _file("a.c", code)["functions"] if u["name"] == unit for n in u.get("references_to", [])]


def _bindings(code: str) -> list[tuple]:
    return [
        (u["name"], b["struct_type"], b["field"], b["implementation"], b["line"])
        for u in _file("a.c", code)["functions"]
        for b in u.get("fptr_bindings", [])
    ]


def _run(body: str, header: str = "void run(struct s *s)") -> str:
    return header + " {\n  " + body + "\n}\n"


@pytest.mark.parametrize(
    "body",
    [
        "s->cb = on_open;",
        "s.cb = on_open;",
        "s->ops.cb = &on_open;",
        "s->tab[i + 1] = on_open;",
        "s->cb = (open_cb) on_open;",
        "s->cb = (void *)&on_open;",
        "a->x = b->y = on_open;",
        "s->n = 1, s->cb = on_open;",
        "if (x)\n    s->cb\n      = on_open;",
        "for (i = 0; i < n; s->cb = on_open) {}",
        "*s = (struct s){ .cb = on_open };",
        "struct ops o = { .open = on_open };",
        "struct ops o = { 1, on_open };",
        "cb_t t[] = { &on_open };",
        "static const cb_t t[] = {\n    NULL,\n    on_open,\n  };",
    ],
)
def test_a_stored_function_is_a_use_by_the_function_storing_it(body):
    files = [_file("a.c", FN + _run(body))]
    sites, _ = resolve_calls(files, [])
    rows = [(s["src_name"], s["callee"], s["step"]) for s in sites if s.get("kind") == "reference"]
    assert rows == [("run", "on_open", "file")]


@pytest.mark.parametrize(
    "code",
    [
        # the shadow filter: the name is the unit's own, or the file's variable or macro
        _run("s->cb = on_open;", "void run(struct s *s, cb_t on_open)"),
        _run("s->cb = on_open;", "void run(struct s *s, void (*on_open)(int))"),
        _run("s->cb = on_open;", "void run(s, on_open)\n  struct s *s;\n  cb_t on_open;\n"),
        _run("cb_t on_open = pick();\n  s->cb = on_open;"),
        _run("void (*on_open)(int);\n  s->cb = on_open;"),
        _run("s->cb = on_open;\n  { int a, *on_open; }"),
        _run("cb_t on_open = 0;\n  cb_t t[] = { on_open };"),
        "static cb_t on_open;\n" + _run("s->cb = on_open;"),
        "#define on_open other_fn\n" + _run("s->cb = on_open;"),
        # not a stored value
        _run("if (s->cb == on_open) {}"),
        _run("s->cb != on_open;"),
        _run("s->n |= on_open; s->m <= on_open;"),
        _run("s->n = on_open + 1; s->m = on_open | 2;"),
        _run("s->n = on_open(1);"),
        _run("s->n = on_open->x; s->m = on_open.x; s->k = on_open[0];"),
        _run("s->n = x ? 1 : 2; s->on_open = 0;"),
        _run("fp = on_open;"),  # a plain variable (a later slice)
        _run('puts("s->cb = on_open;"); // s->cb = on_open;\n  /* s->cb = on_open; */'),
        "#define SET(s) s->cb = on_open;\n" + _run("x();"),
        _run("int t[] = { on_open + 1 };"),
    ],
)
def test_what_is_not_a_stored_function_is_not_recorded(code):
    assert "on_open" not in _uses(code)
    assert not [b for b in _bindings(code) if b[3] == "on_open"]


def test_a_use_of_itself_or_of_a_called_name_adds_no_reference():
    code = _run("on_open(1);\n  s->cb = on_open;\n  s->self = run;")
    assert _uses(code) == []
    assert [(b[2], b[3]) for b in _bindings(code)] == [("cb", "on_open"), ("self", "run")]


@pytest.mark.parametrize(
    "body",
    [
        "  x();\n}\n",
        "#ifdef A\n  if (a) {\n#else\n  if (b) {\n#endif\n    x();\n  }\n}\n",  # the depth never returns to 0
    ],
)
def test_what_follows_the_body_is_not_the_functions(body):
    code = "void run(void) {\n" + body + "const struct ops o = {\n  .open = on_open,\n};\ncb_t t[] = { on_open };\n"
    unit = {"name": "run", "start_idx": 0, "end_idx": len(code), "start_line": 1, "calls_out_to": []}
    sats = [unit]
    mark_variable_calls(code, sats)
    assert "references_to" not in unit and "fptr_bindings" not in unit


def test_a_stored_name_resolves_like_a_table_entry():
    caller = _file("a.c", '#include "h.h"\n' + _run("s->cb = on_open;"))
    one = [caller, _file("h.h", FN), _file("other.c", FN)]
    assert _references(one, _edges(("a.c", "h.h"))) == [("a.c", "on_open", "import", "h.h")]
    two = [caller, _file("h.h", FN), _file("i.h", FN)]
    assert _references(two, _edges(("a.c", "h.h"), ("a.c", "i.h"))) == []
    # the repo's one function of that name, which the file cannot see
    assert _references([caller, _file("other.c", FN)]) == []
    assert _references([caller, _file("other.c", "static " + FN)]) == []


def test_the_binding_says_the_type_only_when_the_text_does():
    code = (
        "static const struct ops table[] = { { .open = on_tbl } };\n"
        "static struct ops one = { .sub = { .x = on_nested }, on_positional };\n"
        "void run(struct s *s, handle_t h) {\n"
        "  s->cb = on_a;\n"
        "  h.cb = on_b;\n"
        "  s->inner.cb = on_c;\n"
        "  g->cb = on_d;\n"
        "  io_t o = { .read = on_e, on_f };\n"
        "}\n"
    )
    assert sorted(_bindings(code), key=lambda b: b[4]) == [
        (UNIT, "struct ops", "open", "on_tbl", 1),
        (UNIT, None, "x", "on_nested", 2),
        ("run", "struct s", "cb", "on_a", 4),
        ("run", "handle_t", "cb", "on_b", 5),
        ("run", None, "cb", "on_c", 6),
        ("run", None, "cb", "on_d", 7),
        ("run", "io_t", "read", "on_e", 8),
    ]


def test_bindings_persist_and_rehydrate(tmp_path):
    code = FN + "static struct ops o = { .open = on_open };\n" + _run("s->cb = on_open;\n  s->state = IDLE;")
    files = [_file("a.c", code)]
    sites, stats = resolve_calls(files, [])
    session = {"target": "R", "git_audit": {"commit_hash": "c9042", "latest_commit_date": "2026-12-04T00:00:00Z"}}
    db = str(tmp_path / "s.db")
    RecordKeeper().record_mission(files, [], {}, session, db, fcall_sites=sites, call_resolution=stats)
    conn = sqlite3.connect(db)
    query = "SELECT unit_name, struct_type, field, implementation, line, names_function FROM fptr_binding_data"
    assert conn.execute(query + " ORDER BY line").fetchall() == [
        (UNIT, "struct ops", "open", "on_open", 4, 1),
        ("run", "struct s", "cb", "on_open", 6, 1),
        ("run", "struct s", "state", "IDLE", 7, 0),
    ]
    (node,) = StateRehydrator(db).load_state("R")["ram_cache"].values()
    restored = {u["name"]: u.get("fptr_bindings") for u in node["functions"]}
    assert restored == {u["name"]: u.get("fptr_bindings") for u in files[0]["functions"]}
    assert _references([{"path": "a.c", **node}]) == _references(files)

    # a baseline written before the table existed still restores everything else
    conn.execute("DROP TABLE fptr_binding_data")
    conn.commit()
    conn.close()
    (node,) = StateRehydrator(db).load_state("R")["ram_cache"].values()
    assert sorted(f["name"] for f in node["functions"]) == [UNIT, "on_open", "run"]
    assert not any("fptr_bindings" in f for f in node["functions"])


@pytest.mark.parametrize(
    "body",
    [
        "atexit(on_open);",
        "atexit(&on_open);",
        "set((cb_t) on_open);",
        "set((void *)&on_open);",
        "set((void (*)(int))on_open);",
        "set((unsigned long)&on_open);",
        "listen(s, on_open, 1);",
        "listen(on_open, s);",
        "listen(s,\n    on_open);",
        "check(wrap(on_open), 1);",
        "s->listen(on_open);",
        "(*s->listen)(on_open);",
        "tab[0](on_open);",
        "if (listen(on_open)) {}",
        "return listen(s, on_open);",
        "s->n = listen(on_open);",
        "int t[] = { listen(on_open) };",
        "listen(sizeof(struct s), on_open);",
        "listen((struct s){ 0 }, on_open);",
    ],
)
def test_a_callback_argument_is_a_use_by_the_calling_function(body):
    sites, _ = resolve_calls([_file("a.c", FN + _run(body))], [])
    rows = [(s["src_name"], s["callee"], s["step"]) for s in sites if s.get("kind") == "reference"]
    assert rows == [("run", "on_open", "file")]
    assert not _bindings(FN + _run(body))


@pytest.mark.parametrize(
    "code",
    [
        # the shadow filter
        _run("listen(on_open);", "void run(cb_t on_open)"),
        _run("listen(&on_open);", "void run(void (*on_open)(int))"),
        _run("listen(on_open);", "void run(s, on_open)\n  struct s *s;\n  cb_t on_open;\n"),
        _run("timer_t on_open;\n  listen(&on_open);"),
        _run("int a, *on_open;\n  listen(on_open);"),
        _run("listen(on_open);\n  { cb_t on_open; }"),
        "static timer_t on_open;\n" + _run("listen(&on_open);"),
        _run("listen(&on_open);") + "static timer_t on_open;\n",
        "#define on_open other_fn\n" + _run("listen(on_open);"),
        # not the whole argument
        _run("f(on_open + 1); f(a | on_open); f(!on_open); f(*on_open);"),
        _run("f(on_open->x); f(on_open.x); f(on_open[0]); f(x ? on_open : 0);"),
        _run("f(on_open(1)); f(a & on_open); f((x) & on_open); f((a + b) & on_open); f((on_open));"),
        _run("x = (a, on_open);"),
        # not a call
        _run("sizeof(on_open); (void)(on_open); x = (on_open); x = (int)(on_open);"),
        _run("if (on_open) {}\n  while (on_open) {}\n  switch (on_open) {}\n  return (on_open);"),
        _run("for (a; on_open; b) {}"),
        # a macro's argument names a field or a type, not a value
        _run("offsetof(struct t, on_open); offsetof(T, on_open); container_of(p, T, on_open); va_arg(ap, on_open);"),
        _run("elem(q, struct t, on_open);"),
        "#define WRAP(n) n##_x\n" + _run("WRAP(on_open);"),
        # text, not code
        _run('puts("f(on_open)"); // f(on_open)\n  /* f(on_open) */'),
        "#define SET(s) f(on_open)\n" + _run("x();"),
        _run("f(on_open, x"),
    ],
)
def test_what_is_not_a_callback_argument_is_not_recorded(code):
    assert "on_open" not in _uses(code)


@pytest.mark.parametrize(
    "function, body",
    [
        # the three shapes the design's hand judging found wrong: the argument is the caller's own variable
        ("timer", "uv_timer_t timer;\n  uv_timer_init(loop, &timer);"),
        ("read_cb", "uv_read_start(s, alloc, read_cb);"),
        ("write_cb", "return send(data, write_cb, ctx);"),
    ],
)
def test_a_local_or_parameter_with_a_functions_name_is_no_row(function, body):
    header = "void run(cb_t write_cb, uv_read_cb read_cb)"
    files = [_file("a.c", _run(body, header)), _file("other.c", "void " + function + "(void) {\n  x();\n}\n")]
    assert _references(files) == []


def test_an_argument_resolves_on_scoped_steps_only():
    caller = _file("a.c", '#include "h.h"\n' + _run("listen(on_open);"))
    one = [caller, _file("h.h", FN), _file("other.c", FN)]
    assert _references(one, _edges(("a.c", "h.h"))) == [("a.c", "on_open", "import", "h.h")]
    two = [caller, _file("h.h", FN), _file("i.h", FN)]
    assert _references(two, _edges(("a.c", "h.h"), ("a.c", "i.h"))) == []
    # the repo's one function of that name, which the file cannot see
    assert _references([caller, _file("other.c", FN)]) == []
    assert _references([caller, _file("other.c", "static " + FN)]) == []


def test_cpp_arguments_are_not_read():
    units = _file("a.cpp", FN + _run("listen(on_open);"), "cpp")["functions"]
    assert not [u for u in units if u.get("references_to")]


@pytest.mark.parametrize(
    "build",
    [
        lambda n: "static cb_t t[] = {\n" + "  on_open,\n" * n + "};\n",
        lambda n: "static cb_t t[] = { " + "(" * n + ")" * n + " on_open };\n",
        lambda n: "static cb_t t[] = { 0 };\n" * (n // 4),
        lambda n: "static cb_t t[] = " + "{" * n + "on_open" + "}" * n + ";\n",
        lambda n: " " * (n * 20) + "= {" * n,
        lambda n: "void run(void) {\n" + "  s->cb = on_open;\n" * n + "}\n",
        lambda n: "void run(void) {\n  s" + "->a" * n + " = on_open;\n}\n",
        lambda n: "void run(void) {\n  s->cb" + " " * (n * 20) + "= (" * n + "\n}\n",
        lambda n: "void run(void) {\n  T" + " " * (n * 20) + "*" * n + ";\n  s->cb = on_open;\n}\n",
        lambda n: "void run(void) {\n" + "= {" * n + "\n}\n",
        lambda n: "void run(void) {\n" + "  cb_t t[] = { on_open };\n" * (n // 4) + "}\n",
        lambda n: "void run(void) {\n  f(" + "on_open, " * n + "0);\n}\n",
        lambda n: "void run(void) {\n" + "f(" * n + "on_open" + ")" * n + ";\n}\n",
        lambda n: "void run(void) {\n  f(" + "(T)" * n + "on_open);\n}\n",
        lambda n: "void run(void) {\n  f(" + "(" * n + "on_open, " * n + "\n}\n",
        lambda n: "void run(void) {\n  f(" + "{" * n + "}" * n + ";" * n + "\n}\n",
    ],
)
def test_the_pass_is_linear(build):
    def run(n):
        code = build(n)
        unit = {"name": "run", "start_idx": 0, "end_idx": len(code), "start_line": 1, "calls_out_to": []}
        mark_variable_calls(code, [unit])

    assert_scales_linearly(run, 4000, 16000, what="initializer pass")
