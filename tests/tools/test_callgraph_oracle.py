"""C/C++ call-graph oracle (#5630): call shapes, the misparse fallbacks, recall/precision, family consensus, the gate.

Synthetic sources only (no DOOM code); each fake port is a source tree plus a minimal scan DB. The tool dir goes on
sys.path and the module is imported as a bare name (tests/ has no __init__.py).
"""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parent / "doom_speedrun"))

import callgraph_oracle as co  # noqa: E402

SHA = "abc123def"


def body_of(src, lang="c", line=1):
    data = src.encode()
    node = co.definition_at(co.function_nodes(co._parser(lang).parse(data)), line)
    return co.Body(node) if node is not None else co.TextBody(data, line)


def test_each_shape_is_named_by_the_calls_parent():
    body = body_of(
        """void f(int *x, int a)
{
    stmt();
    use(nested());
    if (cond()) return;
    while (loop() > 0) {}
    a = rhs();
    int b = init();
    a = (int)cast();
    a = 1 + op();
    a = !neg();
    x[sub()] = 0;
    --x[pre()];
    return ret();
}
"""
    )
    assert body.calls == {
        "stmt": "statement", "use": "statement", "nested": "nested-argument", "cond": "condition/return",
        "loop": "after-operator", "rhs": "assignment-rhs", "init": "assignment-rhs", "cast": "after-cast",
        "op": "after-operator", "neg": "after-operator", "sub": "subscript", "pre": "subscript",
        "ret": "condition/return",
    }  # fmt: skip


def test_references_macros_comments_and_absence_are_told_apart():
    body = body_of(
        """void f(void)
{
    handler = target;
#define CALL_IT() hidden()
    /* commented() */
    puts("quoted()");
}
"""
    )
    assert body.presence("target") == "function-pointer"
    assert body.presence("hidden") == "macro"
    assert body.presence("commented") == "comment/string"
    assert body.presence("quoted") == "comment/string"
    assert body.presence("nowhere") is None


def test_cpp_callees_templates_members_and_a_declaration_that_is_not_a_call():
    body = body_of(
        """void S::run(std::mutex &m)
{
    std::unique_lock<std::mutex> lock(m);
    convert<int>(1);
    obj.method();
    ptr->other();
    ns::free_fn();
    auto l = [&]() { inner(); };
}
""",
        lang="cpp",
    )
    assert set(body.calls) == {"convert", "method", "other", "free_fn", "inner"}
    assert "lock" not in body.calls and body.presence("unique_lock") == "type"


def test_an_ifdef_split_else_if_is_read_by_the_text_fallback():
    body = body_of(
        """void f(void)
{
    if (a())
    {
        b();
    }
#ifdef _WIN32
    else if (win_only("-x"))
    {
        c();
    }
#endif
}
"""
    )
    assert body.calls["win_only"] == "unparsed"
    assert {"a", "b", "c"} <= set(body.calls)


def test_a_nested_function_gets_its_own_calls_not_the_outer_function():
    """Owner ruling nyx-o8 (#5630): the engine credits a nested function's calls to the nested function."""
    src = "void outer(void)\n{\n    void inner(void)\n    {\n        a();\n    }\n    c();\n}\n"
    nodes = co.function_nodes(co._parser("c").parse(src.encode()))
    assert set(co.Body(co.definition_at(nodes, 1)).calls) == {"c"}
    assert set(co.Body(co.definition_at(nodes, 3)).calls) == {"a"}


def test_a_function_swallowed_by_a_macro_table_uses_the_brace_fallback():
    src = """TABLE_START(x)
  TABLE_ROW("a", b)
TABLE_END

static void *Start(int c)
{
    // not_this()
#define LATER() skipped()
    real(c);
    return lookup(c) ? 0 : 0;
}
"""
    body = co.TextBody(src.encode(), 5)
    assert set(body.calls) == {"real", "lookup"}  # directive lines only: code under #if 0 is read, like the engine
    assert body.calls["real"] == "unparsed"
    assert body.presence("not_this") == "comment/string"
    assert body.presence("skipped") == "macro"


def test_the_brace_fallback_reads_a_declared_local_as_a_declaration_not_a_call():
    src = """void Dlg::build()
{
    SequentialLayout layout(a.left(), a.top());
    std::unique_ptr<Rec> map(new Rec);
    Reader from(block);
    layout.add(x);
    emit self().changed();
    HUDONLY checked(c);
    return real(c);
}
"""
    body = co.TextBody(src.encode(), 1)
    assert set(body.calls) == {"left", "top", "add", "self", "changed", "checked", "real"}
    assert "layout" not in body.calls and "map" not in body.calls and "from" not in body.calls


def test_a_bare_macro_statement_fused_with_the_calls_after_it_keeps_every_call_8481():
    """tree-sitter-language-pack 1.24.0 reads `NOHUD` + an `if` + an `else f(L);` as one declaration with an ERROR child
    (and `else f(L);` as a declaration of `f`): every call in the span is still a call."""
    src = b"""static int lib_music(lua_State *L)
{
    player_t *player = NULL;
    NOHUD
    if (!lua_isnone(L, 1) && lua_isuserdata(L, 1))
    {
        player = *((player_t **)luaL_checkudata(L, 1, META_PLAYER));
        if (!player)
            return LUA_ErrInvalid(L, "player_t");
    }
    if (!player || P_IsLocalPlayer(player))
        lua_pushinteger(L, S_MusicType());
    else
        lua_pushnil(L);
    return 1;
}
"""
    fn = co.function_nodes(co._parser("c").parse(src))[0]
    body = co.Body(fn, {})
    assert {"luaL_checkudata", "P_IsLocalPlayer", "lua_pushinteger", "S_MusicType", "lua_pushnil"} <= set(body.calls)


def make_port(work, name, files, funcs):
    """files: {rel: source}; funcs: [(rel, name, start_line, [callees])]."""
    repo = work / "repos" / name
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    scan = work / "scans" / SHA / name
    scan.mkdir(parents=True)
    con = sqlite3.connect(scan / f"{name}_master.db")
    con.execute("create table file_data (id integer primary key, file_path text, language text)")
    con.execute("create table function_data (file_id integer, func_name text, start_line integer, calls_out_to text)")
    ids = {}
    for rel in files:
        lang = "cpp" if rel.endswith(".cpp") else "c"
        ids[rel] = con.execute("insert into file_data (file_path, language) values (?, ?)", (rel, lang)).lastrowid
    for rel, fname, start, calls in funcs:
        con.execute("insert into function_data values (?, ?, ?, ?)", (ids[rel], fname, start, json.dumps(calls)))
    con.commit()
    con.close()
    return repo, scan


SRC = """int helper(int x) { return x; }
int other(void) { return 0; }
void cb(void) {}
void top(void)
{
    helper(other());
    register_cb(cb);
}
"""


def test_body_oracle_counts_a_miss_by_shape_and_an_engine_only_reference(tmp_path):
    funcs = [("m.c", "helper", 1, []), ("m.c", "other", 2, []), ("m.c", "cb", 3, []),
             ("m.c", "top", 4, ["helper", "cb", "printf"])]  # fmt: skip
    repo, scan = make_port(tmp_path, "linuxdoom", {"m.c": SRC}, funcs)
    port = co.Port("linuxdoom", repo, co.load_port(repo, co.find_db(scan)))
    r = co.body_oracle(port)
    assert (r["oracle_calls"], r["engine_calls"], r["agree"]) == (2, 2, 1)  # printf is not a defined name
    assert (r["recall"], r["precision"]) == (0.5, 0.5)
    assert r["misses_by_shape"] == {"nested-argument": 1}
    assert r["engine_only_by_kind"] == {"function-pointer": 1}
    assert r["examples"]["miss:nested-argument"] == ["m.c:4 top -> other"]


RECURSE_SRC = """int fact(int n) { return n ? n * fact(n - 1) : 1; }
void a(void) { fact(3); }
"""


def test_a_self_edge_is_ignored_on_both_sides_and_in_the_consensus(tmp_path):
    """Recursion stays dropped from calls_out_to (#3327): the oracle must not score it as a miss or an extra edge."""
    ports = []
    for name, fact_calls in [("p1", []), ("p2", []), ("p3", []), ("p4", []), ("rec", ["fact"])]:
        repo, scan = make_port(
            tmp_path, name, {"m.c": RECURSE_SRC}, [("m.c", "fact", 1, fact_calls), ("m.c", "a", 2, ["fact"])]
        )
        ports.append(co.Port(name, repo, co.load_port(repo, co.find_db(scan))))
    for p in ports:  # engine records the recursion (rec) or not (the rest): neither changes the score
        r = co.body_oracle(p)
        assert (r["oracle_calls"], r["engine_calls"], r["agree"]) == (1, 1, 1)
        assert (r["recall"], r["precision"], r["misses_by_shape"], r["engine_only_by_kind"]) == (1.0, 1.0, {}, {})
        assert p.edges == {("a", "fact")}
    c = co.consensus(ports)
    assert (c["holes"], c["false_edge_suspects"]) == (0, 0)


VOTE_SRC = """void a(void) { b(); }
void b(void) {}
"""
NO_CALL_SRC = """void a(void) { }
void b(void) {}
"""


def test_consensus_splits_engine_misses_from_divergences_and_flags_lone_edges(tmp_path):
    ports = []
    for name, src, calls in [
        ("p1", VOTE_SRC, ["b"]), ("p2", VOTE_SRC, ["b"]), ("p3", VOTE_SRC, ["b"]), ("p4", VOTE_SRC, ["b"]),
        ("miss", VOTE_SRC, []), ("diverge", NO_CALL_SRC, []),
    ]:  # fmt: skip
        repo, scan = make_port(tmp_path, name, {"m.c": src}, [("m.c", "a", 1, calls), ("m.c", "b", 2, [])])
        ports.append(co.Port(name, repo, co.load_port(repo, co.find_db(scan))))
    c = co.consensus(ports)
    assert (c["holes"], c["engine_missed"], c["divergent"]) == (2, 1, 1)
    assert c["missed"] == [{"port": "miss", "edge": "a -> b", "votes": "4/5", "at": "m.c:1", "shape": "statement"}]
    # a lone a->b edge in the diverging port, with no call in its body, is a suspect
    lone = ports[-1]
    lone.edges.add(("b", "a"))
    assert co.consensus(ports)["suspects"][0]["edge"] == "b -> a"


def test_regressions_gate_on_recall_precision_and_consensus_counts():
    fam = ["p1", "p2"]
    base = {"ports": {"x": {"recall": 1.0, "precision": 1.0}, "gone": {"recall": 1.0, "precision": 1.0}},
            "consensus": {"family": fam, "engine_missed": 2, "false_edge_suspects": 0}}  # fmt: skip
    cur = {"ports": {"x": {"recall": 0.9995, "precision": 0.99}},
           "consensus": {"family": fam, "engine_missed": 3, "false_edge_suspects": 0}}  # fmt: skip
    assert co.regressions(cur, base) == [
        "gone: in the baseline, not in this run",
        "x: precision 1.0000 -> 0.9900",
        "consensus: engine_missed 2 -> 3",
    ]
    assert co.regressions(base, base) == []


CLANG = {"recall": 1.0, "precision": 1.0, "disagreements_in_clean_files": 2, "files_fatal": 7}


def test_clang_regressions_gate_recall_precision_and_clean_file_disagreements_only():
    base = {"ports": {}, "clang": {"x": CLANG, "gone": CLANG}}
    cur = {"ports": {}, "clang": {"x": {**CLANG, "recall": 0.99, "disagreements_in_clean_files": 3, "files_fatal": 99}}}
    assert co.regressions(cur, base) == [
        "clang gone: in the baseline, not in this run",
        "clang x: recall 1.0000 -> 0.9900",
        "clang x: disagreements in clean files 2 -> 3",
    ]
    better = {"ports": {}, "clang": {"x": {**CLANG, "disagreements_in_clean_files": 1}, "gone": CLANG}}
    assert co.regressions(better, base) == []  # more fatal-error files alone is not a regression
    assert co.regressions({"ports": {}}, base) == []  # a run without --clang is not compared


def test_the_baseline_keeps_clang_numbers_without_examples():
    full = {**CLANG, "clang_edges": 9, "engine_edges": 9, "agree": 9, "missed": ["a.c: f -> g"]}
    view = co.baseline_view({"engine_sha": SHA, "ports": {}, "clang": {"x": full}})
    assert set(view["clang"]["x"]) == set(co.CLANG_KEYS) and "clang" not in co.baseline_view(
        {"engine_sha": SHA, "ports": {}}
    )


def test_main_clang_without_libclang_is_skipped_and_fails_the_gate(tmp_path, monkeypatch, capsys):
    import clang_callgraph

    monkeypatch.setattr(clang_callgraph, "libclang_version", lambda: None)
    funcs = [("m.c", "helper", 1, []), ("m.c", "other", 2, []), ("m.c", "cb", 3, []), ("m.c", "top", 4, [])]
    make_port(tmp_path, "linuxdoom", {"m.c": SRC}, funcs)
    args = ["--only", "linuxdoom", "--family", "linuxdoom", "--work", str(tmp_path), "--sha", SHA, "--clang"]
    assert co.main(args) == 0
    assert "--clang skipped: libclang is not installed" in capsys.readouterr().out
    base = tmp_path / "b.json"
    base.write_text(json.dumps({"ports": {}}))
    assert co.main([*args, "--baseline", str(base), "--fail-on-regression"]) == 1


def test_unlicensed_ports_are_refused():
    with pytest.raises(SystemExit, match="licensed"):
        co.main(["--only", "linuxdoom,not-a-licensed-port"])


def test_main_writes_results_and_fails_on_regression(tmp_path, capsys):
    funcs = [("m.c", "helper", 1, []), ("m.c", "other", 2, []), ("m.c", "cb", 3, []),
             ("m.c", "top", 4, ["helper", "other"])]  # fmt: skip
    make_port(tmp_path, "linuxdoom", {"m.c": SRC}, funcs)
    args = ["--only", "linuxdoom", "--family", "linuxdoom", "--work", str(tmp_path), "--sha", SHA]
    base = tmp_path / "baseline.json"
    assert co.main([*args, "--write-baseline", str(base)]) == 0
    written = json.loads(base.read_text())
    assert written["ports"]["linuxdoom"]["recall"] == 1.0 and "examples" not in written["ports"]["linuxdoom"]
    assert (tmp_path / "results" / SHA / "callgraph.md").read_text().startswith("# C/C++ call-graph oracle")
    written["ports"]["linuxdoom"]["precision"] = 1.0
    written["ports"]["doomgeneric"] = {"recall": 1.0, "precision": 1.0}
    base.write_text(json.dumps(written))
    assert co.main([*args, "--baseline", str(base), "--fail-on-regression"]) == 1
    assert "REGRESSION doomgeneric: in the baseline, not in this run" in capsys.readouterr().out


EARLY_CLOSE_SRC = """int helper(int x) { return x; }
char *f(void)
{
  COUNTER_MACRO
  if (!base)
    log_it(base);
  return helper(1);
}
void log_it(char *s) {}
"""


def test_a_body_tree_sitter_closes_early_on_a_parse_error_uses_the_brace_fallback(tmp_path, monkeypatch):
    # tree-sitter's error recovery around a bare macro statement is too fickle to pin with synthetic text, so stand in
    # a one-line erroneous definition for what it returned on the real port
    broken = co.function_nodes(co._parser("c").parse(b"char *f(void) { x = ) ; }"))[0]
    assert co.Body(broken).broken
    real = co.definition_at
    monkeypatch.setattr(co, "definition_at", lambda nodes, line: broken if line == 2 else real(nodes, line))
    funcs = [("m.c", "helper", 1, []), ("m.c", "f", 2, ["log_it", "helper"]), ("m.c", "log_it", 9, [])]
    repo, scan = make_port(tmp_path, "linuxdoom", {"m.c": EARLY_CLOSE_SRC}, funcs)
    r = co.body_oracle(co.Port("linuxdoom", repo, co.load_port(repo, co.find_db(scan))))
    # 2: log_it too, whose only parse is the bare-macro `if` "definition" below (see the next test)
    assert (r["recall"], r["precision"], r["text_fallback_functions"]) == (1.0, 1.0, 2)


def test_a_bare_macro_statement_misparsed_as_a_definition_named_if_neither_swallows_nor_matches(tmp_path):
    # srb2's lua_baselib.c (#6266): `COUNTER_MACRO\n if (!base)` parses as a K&R definition named `if` whose head runs
    # over the functions below. Matching it gave later functions the wrong body; walking it gave f the file's calls.
    tree = co._parser("c").parse(EARLY_CLOSE_SRC.encode())
    nodes = co.function_nodes(tree)
    assert [co._keyword_named(n) for n in nodes] == [False, False, True]
    assert co.Body(nodes[1]).broken
    assert co.definition_at(nodes, 9) is None
    funcs = [("m.c", "helper", 1, []), ("m.c", "f", 2, ["log_it", "helper"]), ("m.c", "log_it", 9, [])]
    repo, scan = make_port(tmp_path, "linuxdoom", {"m.c": EARLY_CLOSE_SRC}, funcs)
    r = co.body_oracle(co.Port("linuxdoom", repo, co.load_port(repo, co.find_db(scan))))
    assert (r["recall"], r["precision"]) == (1.0, 1.0)


CTOR_SRC = """struct Base { Base(int v); virtual ~Base(); };
struct Mid : public Base { Mid(int v) : Base(v), mode(v) { setup(); } int mode; void setup(); };
template <class T> class Wrap final : Base { Wrap() : Base(1), T(2) {} };
int mode(int x) { return x; }
"""


def test_a_base_class_initializer_is_a_constructor_call_and_a_member_entry_is_not(tmp_path):
    # doom3-bfg / gzdoom / doomsday (#6266): `: Base(v)` is a field_initializer, outside the body tree-sitter walks, so
    # the engine's real constructor edge read as engine-only. A member entry naming a function stays engine-only.
    funcs = [
        ("m.cpp", "Base", 1, []),
        ("m.cpp", "Mid", 2, ["Base", "mode", "setup"]),
        ("m.cpp", "mode", 4, []),
    ]
    repo, scan = make_port(tmp_path, "doom3-bfg", {"m.cpp": CTOR_SRC}, funcs)
    bases = co.class_names(repo)  # class -> the base classes its head lists
    assert bases["Mid"] == {"Base"} and bases["Wrap"] == {"Base"}
    port = co.Port("doom3-bfg", repo, co.load_port(repo, co.find_db(scan)))
    mid = next(f for f in port.functions if f[1] == "Mid")
    assert mid[4].calls["Base"] == "ctor-init" and "mode" not in mid[4].calls
    r = co.body_oracle(port)
    assert r["engine_only_by_kind"] == {"absent": 1}  # `mode(v)`, the member
    assert "ctor-init" not in r["misses_by_shape"] and r["recall"] == 1.0


@pytest.mark.parametrize("vendor_dir", ["third_party_sdl", "3rdparty-png", "zlib", "jpeg-6"])
def test_vendored_functions_are_neither_callers_nor_defined_names(tmp_path, vendor_dir):
    """Every engine vendor rule, whole input class (#6097): a library's function is not an oracle edge target or source."""
    files = {"m.c": "void top(void) { inflate(); }\n", f"{vendor_dir}/z.c": "void inflate(void) {}\n"}
    funcs = [("m.c", "top", 1, ["inflate"]), (f"{vendor_dir}/z.c", "inflate", 1, [])]
    repo, scan = make_port(tmp_path, "linuxdoom", files, funcs)
    db = co.find_db(scan)
    assert {r[2] for r in co.load_port(repo, db)} == {"top", "inflate"}  # no test: nothing dropped
    rows = co.load_port(repo, db, co.doom_scorer._engine_vendor_test(repo))
    assert [r[2] for r in rows] == ["top"]
    r = co.body_oracle(co.Port("linuxdoom", repo, rows))
    assert (r["oracle_calls"], r["engine_calls"]) == (0, 0)  # inflate is no longer a name the port defines


def test_the_ts_oracle_loader_drops_vendored_code_too(tmp_path):
    import ts_callgraph_oracle as ts

    files = {"m.c": "void top(void) {}\n", "zlib/z.c": "void inflate(void) {}\n"}
    funcs = [("m.c", "top", 1, []), ("zlib/z.c", "inflate", 1, [])]
    repo, scan = make_port(tmp_path, "linuxdoom", files, funcs)
    db = co.find_db(scan)
    con = sqlite3.connect(db)
    con.execute("update file_data set language = 'go'")
    con.commit()
    con.close()
    assert len(ts.load_port(repo, db)) == 2
    assert [r[2] for r in ts.load_port(repo, db, co.doom_scorer._engine_vendor_test(repo))] == ["top"]


def test_the_objc_oracle_drops_vendored_code_too(tmp_path):
    import objc_callgraph_oracle as oc

    repo = tmp_path / "repo"
    (repo / "zlib").mkdir(parents=True)  # the vendor detector reads the directory on disk
    db = tmp_path / "scan.db"
    con = sqlite3.connect(db)
    con.execute("create table file_data (id integer primary key, file_path text, language text)")
    con.execute(
        "create table function_data (file_id integer, func_name text, start_line integer, loc integer, calls_out_to text)"
    )
    for fid, rel in enumerate(["Game.m", "zlib/z.m"], 1):
        con.execute("insert into file_data values (?, ?, 'objective-c')", (fid, f"{repo}/{rel}"))
        con.execute("insert into function_data values (?, 'f', 1, 1, '[]')", (fid,))
    con.commit()
    con.close()
    assert oc.score(repo, db)["units"] == 2  # no test: nothing dropped
    assert oc.score(repo, db, vendored=co.doom_scorer._engine_vendor_test(repo))["units"] == 1


@pytest.mark.parametrize(
    "method",
    [
        "Hash &hashFor(int s) { return lookup(s); }",
        "Item *find(int s) const { return lookup(s); }",
        "Item **findAll(int s) { return lookup(s); }",
        "const Item &get(int s) const { return lookup(s); }",
        "void plain(int s) { lookup(s); }",
        "~Impl() { lookup(0); }",
    ],
)
def test_a_macro_class_method_with_a_pointer_or_reference_return_is_its_own_unit(method):
    """`DE_PIMPL(X) { ... };` reads as one definition; its methods own their calls whatever they return (#6266)."""
    body = body_of(f"DE_PIMPL(X)\n{{\n    {method}\n    int field = direct();\n}};\n", "cpp")
    assert set(body.calls) == {"direct"}
    assert len(body.nested) == 1


@pytest.mark.parametrize(
    ("init", "calls", "types"),
    [
        (": d(new Impl(this))", set(), {"Impl"}),  # doomsday's PIMPL idiom: a construction, not a named call
        (": size(count(v))", {"count"}, set()),  # a call in the argument list is a call; the member `size` is not
        (": Base(v), d(make(v), new Impl(this))", {"make"}, {"Impl"}),
        (": a{helper(v)}", {"helper"}, set()),  # brace initialisation
    ],
)
def test_the_arguments_of_a_member_initializer_are_part_of_the_constructor(init, calls, types):
    """`: d(new Impl(this))` sits outside the body tree-sitter walks; its arguments still belong to the constructor (#6266)."""
    body = body_of(f"Widget::Widget(int v) {init}\n{{\n}}\n", "cpp")
    assert set(body.calls) == calls
    assert body.types == types


@pytest.mark.parametrize(
    ("init", "calls", "types"),
    [
        (": d(new Impl(this))", set(), {"Impl"}),
        (": _v(std::move(v)), _n(count(v))", {"move", "count"}, set()),
        (
            ": Base(v), _r(Rangei(0, p.segmentCount())), _t(Time::invalidTime())",
            {"Rangei", "segmentCount", "invalidTime"},
            set(),
        ),
        (": name(n), d(new Impl(this))", set(), {"Impl"}),  # `n` then `(this)` of the next entry is no call `n(this)`
        (": Base(v), _flags(f)", set(), set()),  # the entry names are not calls
    ],
)
def test_a_text_fallback_constructor_reads_the_arguments_of_its_initializer_list(init, calls, types):
    """A constructor tree-sitter does not parse (a bare macro line, a `#if` head) is read by its braces and head; the
    initializer arguments are its calls, as on the tree-sitter path above (#6266, doomsday `Impl(...) : _n(std::move(v))`)."""
    body = co.TextBody(f"Widget::Widget(int v = dflt())\n    {init}\n{{\n}}\n".encode(), 1)
    assert set(body.calls) == calls
    assert body.types == types


@pytest.mark.parametrize(
    ("head", "owner"),
    [
        ("Widget::Widget(int v) : Base(v) {}", "Widget"),
        ("Dialog::ButtonItem::ButtonItem(int v) : ui::ActionItem(v) {}", "ButtonItem"),  # doomsday: `A::B::B` nests
        ("a::b::C::C(int v) : Base(v) {}", "C"),
    ],
)
def test_a_nested_qualified_constructor_belongs_to_its_innermost_scope(head, owner):
    """The class a base-class entry is checked against is the one named last before the constructor (#6266)."""
    node = co.definition_at(co.function_nodes(co._parser("cpp").parse(head.encode())), 1)
    assert co._owner(node) == owner
    classes = {owner: {"Base", "ActionItem"}, "Dialog": {"Other"}}
    assert set(co.Body(node, classes).calls) >= {"ActionItem" if "ui::" in head else "Base"}


MACRO_CLASS = """DE_PIMPL(Surface),
DE_OBSERVES(Variable, Deletion)
{
    Mat3f tangent = makeTangent();
    bool isValid() const;
    void update() override;
    int slot = 0;

    Impl(Public *i)
        : Base(i)
        , var(&variable)
    {
        nestedCall();
    }

    void other()
    {
        moreCalls();
    }
};
"""


def test_a_macro_class_owns_only_its_member_initializer_calls():
    body = co.TextBody(MACRO_CLASS.encode(), 1)
    assert set(body.calls) == {"makeTangent"}  # not the declarations, the ctor head, or the methods' calls


def test_a_macro_statement_with_a_brace_body_keeps_every_call():
    src = "DE_FOR_EACH(i, list)\n{\n    stmt();\n    other(1);\n}\n"
    assert set(co.TextBody(src.encode(), 1).calls) == {"stmt", "other"}


@pytest.mark.parametrize(
    "stmt",
    [
        "DE_FOR_EACH_CONST(Map::Elements, i, dict.elements())\n    {\n        inner(i);\n    }",
        "DE_NOTIFY_PUBLIC(Swap, i) { inner(i); }",
        "DE_FOR_OBSERVERS(i, audience())\n        inner(i);",
    ],
)
def test_a_macro_statement_loop_is_part_of_its_function_not_a_nested_one(stmt):
    """The engine reads `DE_FOR_EACH*` / `DE_NOTIFY*` as a statement of the enclosing function; so does the oracle."""
    body = body_of(f"void run(Dict &d)\n{{\n    {stmt}\n}}\n", "cpp")
    assert "inner" in body.calls
    assert body.nested == []


GATED = """void build(int ver)
{
    first();
    GATE(7)
    {
        gated();
    }
    else
    {
        other();
    }
    for (int i = 0; i < 3; i++)
    {
        late(i);
    }
}
"""


def test_an_if_macro_that_closes_the_node_early_is_flagged_and_the_braces_reach_the_real_end():
    """`GATE(7) {..} else {..}` ends the tree-sitter node with no ERROR; the loop below it parses as file-scope code."""
    body = body_of(GATED, "cpp")
    assert body.broken  # the oracle then reads the brace-matched text, which reaches the closing line
    text = co.TextBody(GATED.encode(), 1)
    assert text.end_line == GATED.count("\n")
    assert {"first", "gated", "other", "late"} <= set(text.calls)


def test_a_function_followed_by_a_declaration_is_not_flagged():
    assert not body_of("void f()\n{\n    g();\n}\n\nint x = 1;\n", "cpp").broken


@pytest.mark.parametrize(
    "stmt",
    [
        "IFVM(Runner, CanWipe)\n    {\n        inner(1);\n    }",
        'IFVIRTUALPTRNAME(act, "SectorAction", TriggerAction)\n        {\n            inner(act);\n        }',
        "IFVIRTUAL(DObject, Tick) { inner(); }",
    ],
)
def test_a_vm_call_macro_block_is_part_of_its_function_not_a_nested_one(stmt):
    """The engine reads gzdoom's `IFVM` / `IFVIRTUAL*` blocks as a statement of the enclosing function; so does the oracle."""
    body = body_of(f"bool run(AActor *act)\n{{\n    {stmt}\n    return true;\n}}\n", "cpp")
    assert "inner" in body.calls
    assert body.nested == []


def test_text_fallback_names_an_explicit_destructor_call_by_its_unit():
    # a `<` in `->~TArray<T>()` makes tree-sitter misparse the body; the text view must still name `~T`, not `T`
    body = body_of("void f(Node *p, int a)\n{\n    p->~Node();\n    a = ~g(a);\n}\n", "cpp")
    assert body.calls["~Node"] == "statement" and body.calls["g"] != "statement"
    body = co.TextBody(b"void f() { p->~Node(); q.~Item (); a = ~g(a); }", 1)
    assert {"~Node", "~Item", "g"} <= set(body.calls)
    assert "Node" not in body.calls and "Item" not in body.calls


ALIAS_SRC = """\
template <typename P> struct Private { typedef P Public; };
template <typename P> struct Widget : public Private<P> {
    typedef Private<P> Base;
    Widget(P *i) : Base(i), _n(0) {}
    int _n;
};
using Core = Private<int>;
using type = int;
typedef long count;
typedef int Bool;
typedef Plain Alias;
struct Plain : Core { Plain() : Core(1), Base_x(2) {} int Base_x; };
"""


def test_a_typedef_or_using_alias_names_a_base_class_ctor_call():
    """`typedef Private<P> Base;` then `: Base(i)` calls the aliased base's constructor (doomsday DE_PIMPL, #6266)."""
    aliases = co.class_names_of_text(ALIAS_SRC)[co.ALIASES]
    assert {"Core", "Alias"} <= aliases and not {"type", "count", "Bool", "Plain", "Base"} & aliases
    # a member alias names a base only inside its own class (gzdoom: `using Type = X;` in one struct, a `Type(t)` member
    # entry in an unrelated class)
    assert "Base" in co.class_names_of_text(ALIAS_SRC)["Widget"]
    assert "Base" not in co.class_names_of_text(ALIAS_SRC)["Plain"]


def test_a_templated_base_list_entry_is_one_base():
    bases = co.class_names_of_text("template <class T, class TT = T>\nclass Del : public TArray<T, TT>, Other\n{};\n")
    assert bases["Del"] == {"TArray", "Other"}


@pytest.mark.parametrize(
    ("head", "names"),
    [
        (
            "AlertItem(const String &msg, Level level)\n    : ui::ActionItem(ShownAsLabel, msg)\n    , _level(level)\n",
            ["ActionItem", "_level"],
        ),
        ("Impl(Public *i) : Base(i)\n", ["Base"]),
        ("Cls(int a = f(1)) : Base<int>(a)\n", ["Base"]),
        ("void f(int a = g(1))\n", []),  # no initializer list: a default argument is not one
        ("int f(bool b) { return b ? 1 : 2; }", []),
    ],
)
def test_the_text_view_reads_a_ctor_initializer_list_with_qualified_and_templated_bases(head, names):
    assert co._head_initializer_names(head) == names


def test_a_misparsed_ctor_with_a_qualified_base_still_gets_the_ctor_call():
    """tree-sitter loses the class around a macro-heavy head; the brace fallback must still see `: ui::ActionItem(...)`."""
    src = b"AlertItem(const String &msg)\n    : ui::ActionItem(ShownAsLabel, msg)\n    , _level(1)\n{}\n"
    body = co.TextBody(src, 1, {"AlertItem": {"ActionItem"}})
    assert body.calls["ActionItem"] == "ctor-init" and "_level" not in body.calls


def test_a_ctor_of_no_declared_class_reads_any_declared_class_as_a_base():
    """#6266 doomsday `DE_PIMPL(C)` heads `struct C::Impl : public Private<C>`: `Impl` is no class the repo declares,
    so `: Base(i)` (a typedef of the base) is a base call as the tree-sitter view reads it, not a data member."""
    src = b"Impl(Public *i)\n    : Base(i)\n    , _v(1)\n{}\n"
    body = co.TextBody(src, 1, {co.ALIASES: {"Base"}})
    assert body.calls["Base"] == "ctor-init" and "_v" not in body.calls


def test_text_fallback_names_a_template_destructor_call_by_its_unit():
    # gzdoom `p->~TArray<FString>()`: template arguments sit between the unit name and its `(`
    body = co.TextBody(b"void f() { p->~TArray<FString>(); q.~Map<int, TArray<int>> (); a = b < c; }", 1)
    assert {"~TArray", "~Map"} <= set(body.calls)
    assert "TArray" not in body.calls and "Map" not in body.calls


MACRO_HEAD_SRC = """void Seq::Build(size_t n)
{
    a_.clear();
    CLEAR_MEMORY(m_disable, bool, 16);
    solo_ = ~(size_t)0;
    loop_.Reset();
}

void Seq::Next()
{
    b();
}
"""


def test_statements_a_macro_call_turned_into_a_definition_head_stay_part_of_their_function():
    """edge-classic (#6266): `CLEAR_MEMORY(.., bool, ..);` with the next definition's head reads as a definition whose
    head holds the statements between: a `;` in a head is no nested function, so those calls stay the caller's."""
    calls = set(body_of(MACRO_HEAD_SRC, "cpp", 1).calls)
    assert {"clear", "CLEAR_MEMORY", "Reset"} <= calls
    assert set(body_of(MACRO_HEAD_SRC, "cpp", 10).calls) == {"b"}


def test_a_lambda_in_a_constructor_initializer_does_not_make_the_constructor_a_misparse():
    src = "DE_PIMPL(X)\n{\n    Impl(P *i, C c)\n        : Base(i)\n        , m(c ? c : [] () { return new T; })\n    {}\n};\n"
    ctors = [n for n in co.function_nodes(co._parser("cpp").parse(src.encode())) if n.text.startswith(b"Impl(")]
    assert ctors
    assert all(co._is_real_nested_function(n) for n in ctors)


NOREF_CLASS_SRC = """int makeName(void) { return 1; }
int tail(void) { return 3; }
int AUDIENCE_METHOD(int a, int b) { return a; }

DE_PIMPL_NOREF(Variable)
{
    int name = makeName();

    ~Impl()
    {
        tail();
    }

    DE_PIMPL_AUDIENCE(Deletion)
};

AUDIENCE_METHOD(Variable, Deletion)

Variable::Variable(const String &name) : d(new Impl)
{
    tail();
}

double Variable::asNumber() const
{
    return tail();
}
"""


def test_a_macro_class_the_node_runs_past_is_read_by_its_braces_whatever_methods_it_holds(tmp_path):
    """doomsday variable.cpp (#6266): the `DE_PIMPL_NOREF(X) { ~Impl() {..} };` node runs to the end of the file, and its
    own methods inside the braces used to veto the brace reading, so file-scope code below was credited to the class."""
    nodes = co.function_nodes(co._parser("cpp").parse(NOREF_CLASS_SRC.encode()))
    assert co.definition_at(nodes, 5).end_point[0] + 1 > 16  # the premise: tree-sitter ran over the `};`
    funcs = [("m.cpp", "makeName", 1, []), ("m.cpp", "tail", 2, []), ("m.cpp", "AUDIENCE_METHOD", 3, []),
             ("m.cpp", "DE_PIMPL_NOREF", 5, ["makeName"]), ("m.cpp", "~Impl", 9, ["tail"]),
             ("m.cpp", "Variable", 19, ["tail"]), ("m.cpp", "asNumber", 24, ["tail"])]  # fmt: skip
    repo, scan = make_port(tmp_path, "doomsday", {"m.cpp": NOREF_CLASS_SRC}, funcs)
    r = co.body_oracle(co.Port("doomsday", repo, co.load_port(repo, co.find_db(scan))))
    assert (r["recall"], r["precision"], r["misses_by_shape"]) == (1.0, 1.0, {})


MACRO_IN_FUNCTION_SRC = """void helper(void);
void slope(void);
static void render(int n)
{
	int i;
#define SETUP(v) {\\
	slope();\\
	v = 1;\\
}

	for (i = 0; i < n; i++)
		SETUP(i);
	helper();
}
"""
FUSED_HEAD_SRC = """void helper(void);
void checked(int);
static int draw(int x)
{
	int y = 1;

	HUDONLY

	checked(x);
	if (x)
		helper();
	return 0;
}
"""


@pytest.mark.parametrize(
    ("src", "start", "closes", "body_row", "want"),
    [
        # srb2 HWR_RenderPlane (#6266): the macro's own `}` (line 9) ended the tree-sitter node; the macro body is no call
        (MACRO_IN_FUNCTION_SRC, 3, 9, 3, {"helper"}),
        # srb2 libd_drawString: `HUDONLY\n f(x);` fused into the head, so the node's body is a later brace block
        (FUSED_HEAD_SRC, 4, 14, 11, {"checked", "helper"}),
    ],
)
@pytest.mark.parametrize("crlf", [False, True], ids=["lf", "crlf"])
def test_a_node_tree_sitter_closed_inside_a_macro_or_fused_into_the_head_takes_the_brace_body(
    tmp_path, monkeypatch, src, start, closes, body_row, want, crlf
):
    from types import SimpleNamespace

    fake = SimpleNamespace(
        start_point=(start - 1, 0),
        end_point=(closes - 1, 1),
        child_by_field_name=lambda _name: SimpleNamespace(start_point=(body_row, 0)),
    )
    stub = SimpleNamespace(broken=False, calls={}, nested=[])
    monkeypatch.setattr(co, "definition_at", lambda nodes, line: fake if line == start else None)
    monkeypatch.setattr(co, "Body", lambda node, classes=None: stub)
    name = "render" if start == 3 else "draw"
    funcs = [("m.c", "helper", 1, []), ("m.c", "slope", 2, []), ("m.c", name, start, sorted(want))]
    repo, scan = make_port(tmp_path, "linuxdoom", {"m.c": src}, funcs)
    # Bytes, not write_text: Windows would turn every case CRLF, and the LF case must stay LF there too.
    (repo / "m.c").write_bytes((src.replace("\n", "\r\n") if crlf else src).encode())
    port = co.Port("linuxdoom", repo, co.load_port(repo, co.find_db(scan)))
    body = next(f for f in port.functions if f[1] == name)[4]
    assert isinstance(body, co.TextBody)
    assert set(body.calls) & {"helper", "slope", "checked"} == want


def test_a_default_argument_brace_in_the_head_is_not_a_swallowed_statement():
    assert co._head_has_statement("void f(int a)\n{\n int x;\n  HUDONLY\n")
    assert not co._head_has_statement("void f(cond_t c = {}, cond_t d = {1, 2}, bool b = false)\n")
    assert not co._head_has_statement("void f(void)\n")


def test_a_macro_defined_in_a_function_is_not_that_functions_calls():
    body = co.TextBody(MACRO_IN_FUNCTION_SRC.encode(), 3, {})
    assert "slope" not in body.calls and "helper" in body.calls
    assert len(body.preproc) == 1 and body.preproc[0].startswith("#define SETUP")


def test_a_ctor_initializer_list_after_an_unknown_macro_still_gets_the_base_call():
    """doom3-bfg StrStatic.h (#6266): `ID_INLINE Cls(x) : Base() {` reads the list as an ERROR child of the definition."""
    src = (
        b"class Base {};\nclass Cls : public Base {\n\tID_INLINE Cls( int x ) : \n\t\tBase() {\n\t\tgo( x );\n\t}\n};\n"
    )
    node = next(n for n in co.function_nodes(co._parser("cpp").parse(src)) if b"Cls" in n.text[:20])
    assert not co._initializers(node)  # the premise: tree-sitter did not make a field_initializer
    body = co.Body(node, co.class_names_of_text(src.decode()))
    assert body.calls["Base"] == "ctor-init" and body.calls["go"] == "statement"


def test_the_text_fallback_leaves_a_local_classs_methods_to_their_own_unit():
    """doom3-bfg CONSOLE_COMMAND (#6266): a method of a class declared inside the body owns its calls, as in the engine."""
    src = (
        b'CONSOLE_COMMAND( t, "d", 0 ) {\n\tclass Local : public Base {\n\tpublic:\n\t\tint Call() { inner(); return 0; }\n'
        b"\t};\n\touter();\n}\n"
    )
    body = co.TextBody(src, 1)
    assert "outer" in body.calls and "inner" not in body.calls


TEMPLATED_BASES_SRC = (
    "template <class T, class E, bool A = true>\nclass storage_t;\n"
    "template <class T, class E>\nclass storage_t<T, E, true> : public storage_t_impl<T, E>\n{\npublic:\n"
    "\texplicit storage_t(bool v) : storage_t_impl<T, E>(v) {}\n};\n"
    "template <class P, class Fn>\nclass scope_exit : public scope_guard<P, Fn>, private Other\n{\npublic:\n"
    "\tscope_exit(Fn a) : scope_guard<P, Fn>(a) {}\n};\n"
)


def test_a_specialization_owns_its_bases_and_a_templated_base_list_splits_at_top_level_commas():
    """odamex tinylibs expected.hpp / scope.hpp (#6266): `class S<T, true> : Base<T, E>` and `: G<P, Fn>, H` list real bases."""
    classes = co.class_names_of_text(TEMPLATED_BASES_SRC)
    assert classes["storage_t"] == {"storage_t_impl"} and classes["scope_exit"] == {"scope_guard", "Other"}
    for ctor, base in (("storage_t", "storage_t_impl"), ("scope_exit", "scope_guard")):
        node = next(
            n
            for n in co.function_nodes(co._parser("cpp").parse(TEMPLATED_BASES_SRC.encode()))
            if ctor.encode() in n.text[:30]
        )
        assert co.Body(node, classes).calls[base] == "ctor-init"


def test_a_ctor_after_an_unknown_macro_reads_the_calls_of_its_misparsed_initializer_list():
    """odamex span.hpp (#6266): `span_constexpr span(C &c) : size_(to_size(c.size())) {}` leaves ERROR children outside the body."""
    src = b"class span {\n    span_constexpr span( C & c )\n        : n_( to_size( c.size() ) )\n    {}\n};\n"
    node = next(n for n in co.function_nodes(co._parser("cpp").parse(src)))
    body = co.Body(node, {})
    assert "to_size" in body.calls and "size" in body.calls


def test_a_call_in_a_trailing_return_type_is_a_call_of_the_text_fallback_unit():
    """odamex expected.hpp (#6266): `auto test(int) -> std::integral_constant<bool, satisfies<T>()>{}` calls satisfies."""
    src = b"template< typename T >\nstatic auto test( int ) -> std::integral_constant<bool, satisfies<T>()>{}\n"
    body = co.TextBody(src, 1)
    assert body.calls == {"satisfies": "unparsed"}


def test_a_macro_body_names_its_callees_through_continuations_and_quoted_backslashes(tmp_path):
    """#6770: a quote escape in the body (`\\"`) must not end the `#define`; parameters and strings are no callees."""
    (tmp_path / "m.h").write_text(
        '#define SDLERR(func, off) \\\n    fail("call to %s() \\"failed\\"", \\\n        func, fmt(__LINE__ + off), leaf(__FILE__))\n'
        "#define ARRAY_GROW(v, n) ((v) = grow(v, sizeof(*(v)), n))\n"
        "#define OBJ 3\n"
    )
    table = co.macro_body_callees(tmp_path)
    assert table["SDLERR"] == {"fail", "fmt", "leaf"}
    assert table["ARRAY_GROW"] == {"grow", "sizeof"}
    assert "OBJ" not in table


def test_a_macro_two_files_define_differently_is_left_out(tmp_path):
    (tmp_path / "a.h").write_text("#define TOF(x) conv(x)\n#define SAME(x) one(x)\n")
    (tmp_path / "b.h").write_text("#define TOF(x) ((x) << 16)\n#define SAME(x) one(x)\n")
    assert co.macro_body_callees(tmp_path) == {"SAME": {"one"}}


def test_one_files_if_variants_of_a_macro_call_the_union_of_their_callees(tmp_path):
    """#7828: the engine does not evaluate `#if`, so the oracle counts every variant's callee as an expansion."""
    (tmp_path / "a.h").write_text("#if X\n#define LOG(x) real(x)\n#else\n#define LOG(x) other(x)\n#endif\n")
    (tmp_path / "b.h").write_text("#if X\n#define SHORT(x) swap(x)\n#else\n#define SHORT(x) (x)\n#endif\n")
    assert co.macro_body_callees(tmp_path) == {"LOG": {"real", "other"}}  # SHORT: a no-op variant, ambiguous


def test_a_macro_reaches_the_callee_of_a_macro_it_calls_but_not_a_cycle_or_a_stranger():
    table = {"A": {"B"}, "B": {"target"}, "X": {"Y"}, "Y": {"X"}}
    assert co.macro_reaches(table, {"A"}, "target")
    assert not co.macro_reaches(table, {"X"}, "target")
    assert not co.macro_reaches(table, {"plain"}, "target")


def test_an_engine_edge_a_macro_expands_to_is_not_a_false_edge_of_the_body_oracle(tmp_path):
    src = "#define GROW(v) ((v) = grow(v))\nvoid grow(int *v) {}\nvoid f(int *v)\n{\n    GROW(v);\n}\n"
    (tmp_path / "x.c").write_text(src)
    port = co.Port("p", tmp_path, [("x.c", "c", "f", 3, ["grow"]), ("x.c", "c", "grow", 2, [])])
    result = co.body_oracle(port)
    assert result["engine_only_by_kind"] == {"macro-expansion": 1}
    assert result["macro_expansion_calls"] == 1
    assert result["precision"] == 1.0


DEAD_BRANCHES = """void f(int x)
{
    live();
#if 0
    dead_if0();
#endif
#if 1
    live_if1();
#else
    dead_else();
#endif
#if 0
    dead_before_else();
#else
    live_else();
#endif
#if 0
    dead_a();
#elif 1
    live_elif();
#else
    dead_b();
#endif
#if FEATURE
    unknown_toggle();
#endif
}
"""
LIVE = {"live", "live_if1", "live_else", "live_elif", "unknown_toggle"}
DEAD = {"dead_if0", "dead_else", "dead_before_else", "dead_a", "dead_b"}


def test_a_literal_dead_preprocessor_branch_is_no_call_in_the_tree_sitter_walk():
    body = body_of(DEAD_BRANCHES)
    assert isinstance(body, co.Body)
    assert set(body.calls) == LIVE


def test_a_literal_dead_preprocessor_branch_is_no_call_in_the_text_fallback():
    body = co.TextBody(DEAD_BRANCHES.encode(), 1)
    assert set(body.calls) == LIVE


def test_literal_conditions_are_zero_one_hex_zero_and_parenthesised_only():
    assert [co._literal_value(c) for c in ("0", " (0) ", "0x0", "1", "(1)")] == [False, False, False, True, True]
    assert [co._literal_value(c) for c in ("FEATURE", "defined(X)", "2", "0 || X")] == [None] * 4


TOGGLE_BRANCHES = """void f(void)
{
#ifdef NEVER_SET
    dead_ifdef();
#endif
#ifndef NEVER_SET
    live_ifndef();
#endif
#if defined(NEVER_SET)
    dead_defined();
#else
    live_else();
#endif
#ifdef SET_SOMEWHERE
    kept_ifdef();
#endif
}
"""
TOGGLE_LIVE = {"live_ifndef", "live_else", "kept_ifdef"}


@pytest.mark.parametrize("view", ["tree-sitter", "text"])
def test_a_toggle_no_file_defines_is_dead_as_the_engine_reads_it(monkeypatch, view):
    """#6266: after #6870 the engine drops a branch on a toggle the port never defines; the oracle must too."""
    monkeypatch.setattr(co, "_UNSET", frozenset({"NEVER_SET"}))
    body = body_of(TOGGLE_BRANCHES) if view == "tree-sitter" else co.TextBody(TOGGLE_BRANCHES.encode(), 1)
    assert isinstance(body, co.TextBody) == (view == "text")
    assert set(body.calls) == TOGGLE_LIVE


def test_without_a_toggle_table_every_toggle_branch_is_read():
    assert set(body_of(TOGGLE_BRANCHES).calls) == TOGGLE_LIVE | {"dead_ifdef", "dead_defined"}


def test_the_toggle_table_is_the_engines_over_the_ports_c_and_build_files(tmp_path):
    (tmp_path / "f.c").write_text(TOGGLE_BRANCHES)
    (tmp_path / "Makefile").write_text("CFLAGS += -DSET_SOMEWHERE\n")
    assert "NEVER_SET" in co.unset_toggles_of(tmp_path)
    assert "SET_SOMEWHERE" not in co.unset_toggles_of(tmp_path)
    (tmp_path / "f.c").rename(tmp_path / "f.txt")
    assert co.unset_toggles_of(tmp_path) == frozenset()


def test_a_vendored_librarys_define_is_not_in_the_toggle_table(tmp_path):
    """srb2: libpng defines `PNG_TEXT_SUPPORTED` under libs/, which the scan drops, so the engine reads it as unset."""
    (tmp_path / "f.c").write_text("#ifdef LIB_FEATURE\nvoid f(void) {}\n#endif\n")
    (tmp_path / "libs").mkdir()
    (tmp_path / "libs" / "lib.h").write_text("#define LIB_FEATURE\n")
    assert "LIB_FEATURE" not in co.unset_toggles_of(tmp_path)
    assert "LIB_FEATURE" in co.unset_toggles_of(tmp_path, lambda rel: rel.startswith("libs/"))


MISPAIRED = {  # tree-sitter pairs each `#ifdef` with the wrong `#endif` (srb2's M_PNGText and PNG_Read, #6266)
    "inner-endif": """void f(void)
{
#ifdef NEVER_SET
    int a;
#ifdef OTHER
    dead_a();
#elif defined(THIRD)
    dead_b();
#else
    dead_c();
#endif
    int b;
    dead_d();
#endif
    live();
}
""",
    "split-if-head": """void f(void)
{
#ifdef NEVER_SET
    if (dead_cond())
#else
    if (live_cond())
#endif
    {
        live_a();
    }
    live_b();
}
""",
}


@pytest.mark.parametrize(
    "case, live", [("inner-endif", {"live"}), ("split-if-head", {"live_cond", "live_a", "live_b"})]
)
def test_a_conditional_paired_with_the_wrong_endif_is_read_by_its_directive_lines(tmp_path, monkeypatch, case, live):
    monkeypatch.setattr(co, "unset_toggles_of", lambda repo, vendored=None: frozenset({"NEVER_SET"}))
    (tmp_path / "f.c").write_text(MISPAIRED[case])
    port = co.Port("p", tmp_path, [("f.c", "c", "f", 1, [])])
    assert set(port.functions[0][4].calls) == live


def test_a_body_closed_early_before_an_ifdef_wrapped_statement_reads_the_rest_as_text():
    """`#ifdef X` + `else if` closes the function at the `else` block (doomsday DD_Win32_Init); the `#ifdef`-wrapped
    `if` after it, inside the file's own `#if`, is the rest of the body (#6266)."""
    src = """#if defined (_MSC_VER)
int init()
{
    int failed = 1;
    if (!early())
    {
        report();
    }
#ifdef CLIENT
    else if (!pre())
    {
        report();
    }
#endif
    else
    {
        failed = 0;
    }

#ifdef CLIENT
    if (check("-x"))
    {
        late();
    }
#endif

    return !failed;
}
#endif
"""
    body = body_of(src, line=2)
    assert {"early", "pre", "check", "late"} <= set(body.calls)


UNCLOSED_CLASS_SRC = """class Widget : public GuiWidget {};
struct Holder
{
    class Inner : public Other
    {
    public:
        Inner() : Other() {}

    Impl(Public *i)
        : Base(i)
    {}

Widget::Widget(int n)
    : GuiWidget(n)
{}
};
"""


def test_a_qualified_or_differently_named_constructor_is_no_member_of_the_class_around_it():
    """#6266 doomsday packageswidget.cpp: tree-sitter leaves a class body open, so `Widget::Widget` and the macro class's
    `Impl(Public *i)` sit inside `Inner`; the written name, not the enclosing class, owns the initializer list."""
    data = UNCLOSED_CLASS_SRC.encode()
    nodes = co.function_nodes(co._parser("cpp").parse(data))
    classes = co.class_names_of_text(UNCLOSED_CLASS_SRC + "typedef Private<Public> Base;\nclass Private {};\n")
    for line, base in ((9, "Base"), (13, "GuiWidget")):
        node = co.definition_at(nodes, line)
        assert node.parent.parent.type == "class_specifier"  # tree-sitter put both inside the unclosed `Inner`
        assert co.Body(node, classes).calls.get(base) == "ctor-init"
    assert co.Body(co.definition_at(nodes, 7), classes).calls.get("Other") == "ctor-init"


def test_a_constructor_of_a_class_no_source_defines_reads_any_listed_base():
    """#6266 doomsday `libraryfile.cpp.old`: its header is gone, so `LibraryFile` is defined nowhere; `: File(..)` is a
    base call as `TextBody` reads it. A class defined with no base list still has none."""
    src = "class File {};\nclass Folder : public File {};\nclass Plain {};\n"
    classes = co.class_names_of_text(src)
    assert "File" in classes.declared and "LibraryFile" not in classes.declared
    for code, want in (
        ("LibraryFile::LibraryFile(F *s)\n    : File(s)\n{}\n", "ctor-init"),
        ("Plain::Plain(F *s)\n    : File(s)\n{}\n", None),
    ):
        node = co.definition_at(co.function_nodes(co._parser("cpp").parse(code.encode())), 1)
        assert co.Body(node, classes).calls.get("File") == want


def test_a_wrapped_backup_header_declares_classes_as_the_engine_reads_it(tmp_path):
    """#6266: the engine scans `x.cpp.old` as C++ (`SAFE_WRAPPERS`), so the class its `x.h.old` declares is the port's."""
    (tmp_path / "font.h.old").write_text("class SdlFont : public NativeFont\n{\n};\n")
    (tmp_path / "notes.old").write_text("class Ignored : public Nothing {};\n")
    classes = co.class_names(tmp_path)
    assert classes["SdlFont"] == {"NativeFont"} and "Ignored" not in classes
    assert co._cpp_ext("a.h.old") == ".h" and co._cpp_ext("a.old") == ".old" and co._cpp_ext("a.cpp") == ".cpp"


def test_a_label_after_a_body_closed_early_is_the_rest_of_the_function():
    """#6266 amethyst: tree-sitter closes the body before `abortLine:`; a label is only ever inside a function."""
    src = "int f(void)\n{\n    int x = 0;\n}\nabortLine:\n    done();\n"
    node = co.definition_at(co.function_nodes(co._parser("cpp").parse(src.encode())), 1)
    assert co._runs_into_statements(node)


def test_an_error_holding_a_stray_quote_reads_the_body_as_text(tmp_path):
    """#6266 doomsday inputdevice.cpp: `_E(b) "%s" _E(.)` desyncs tree-sitter's string boundaries, so `name()` and
    `isActive()` were read as string content; the text view, which blanks literals by their own quotes, calls them."""
    src = 'String f()\n{\n    s = Stringf(_E(b) "%s" _E(.) _E(l) " (%s)" _E(.), name().c_str(), isActive() ? "on" : "off");\n    return s;\n}\nvoid name() {}\nvoid isActive() {}\n'
    funcs = [("m.cpp", "f", 1, ["name", "isActive"]), ("m.cpp", "name", 6, []), ("m.cpp", "isActive", 7, [])]
    repo, scan = make_port(tmp_path, "doomsday", {"m.cpp": src}, funcs)
    port = co.Port("doomsday", repo, co.load_port(repo, co.find_db(scan)))
    body = next(f for f in port.functions if f[1] == "f")[4]
    assert {"name", "isActive"} <= set(body.calls)
    assert co._unescaped_quotes(b'"a\\"b" \'"\' "') == 3


def test_a_local_variable_compared_in_a_condition_is_not_a_template_call():
    """doomsday edgetip.h (#6266): `delta < e || delta > (360 - e)` parses as `delta<e || delta>(..)`; `delta` is a local."""
    src = """struct S {
    const T *at(double a, double e = 1.0) const {
        for (const T &t : tips) {
            double delta = de::abs(t.angle() - a);
            if (delta < e || delta > (360.0 - e)) { return &t; }
        }
        return nullptr;
    }
};
"""
    calls = body_of(src, lang="cpp", line=2).calls
    assert "abs" in calls
    assert "delta" not in calls
    assert "map" in body_of("void f() { x = de::map<decltype(x)>(s, g); }", lang="cpp").calls  # a real template call


def test_a_function_whose_head_folded_the_members_above_it_is_read_by_its_braces(tmp_path):
    """doomsday surface.h (#6266): `DE_AUDIENCE(..)` has no `;`, so tree-sitter reads the class members that follow as one
    definition whose head spans the function; the audience's `void notify(..)` is not a call of the function."""
    header = """class Surface {
    DE_AUDIENCE(Change, void notify(Surface &s))

    bool has() const;
    int other() const;
    inline bool sky() const {
        return has() && other();
    }
};
"""
    (tmp_path / "s.h").write_text(header)
    port = co.Port("p", tmp_path, [("s.h", "cpp", "sky", 6, ["has"])])
    calls = port.functions[0][4].calls
    assert {"has", "other"} <= set(calls)
    assert "notify" not in calls


MISREAD_OWNER_SRC = """\
struct Private {};
typedef Private<PW> Base;
struct PW : public GuiWidget {};
struct Item
    : public Home
    , DE_OBSERVES(Org, Create) // note
    , DE_OBSERVES(Org, Update)
{
public:
    Item(int a) : Home(a) {}
    int v;
};
struct PW::Impl : public Private<PW>
{
    Impl(Public *i) : Base(i) {}
};
PW::PW(const String &name)
    : GuiWidget(name)
{}
"""


def test_a_ctor_names_its_own_class_as_owner_when_a_misread_class_encloses_it():
    """doomsday packageswidget.cpp (#6266): a base list ending in `DE_OBSERVES(..) // c` leaves an unclosed class over the
    rest of the file; `Impl(..) : Base(i)` and `PW::PW() : GuiWidget(..)` are not constructors of it."""
    classes = co.class_names_of_text(MISREAD_OWNER_SRC)
    nodes = co.function_nodes(co._parser("cpp").parse(MISREAD_OWNER_SRC.encode()))
    by_name = {co._ctor_name(n): n for n in nodes}
    assert co.Body(by_name["Impl"], classes).calls.get("Base") == "ctor-init"
    assert co.Body(by_name["PW"], classes).calls.get("GuiWidget") == "ctor-init"
    assert co.Body(by_name["Item"], classes).calls.get("Home") == "ctor-init"


def test_a_csharp_base_initializer_calls_the_superclass_not_an_interface(monkeypatch):
    """#12187: the DOOM-rosetta reference counts ``: base(..)`` as the engine now does."""
    pytest.importorskip("tree_sitter_language_pack")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent / "doom_speedrun"))
    import ts_callgraph_oracle as oracle

    if not oracle.available("csharp"):
        pytest.skip("no csharp grammar in this language pack")

    def calls(bases):
        source = f"class C : {bases} {{ public C(int x) : base(x) {{ }} }}".encode()
        stack = [oracle._parser("csharp").parse(source).root_node]
        while stack:
            node = stack.pop()
            if node.type == "constructor_declaration":
                return oracle.Body(node, oracle.SPECS["csharp"]).calls
            stack.extend(node.children)
        return None

    assert calls("Parent, IThing") == {"Parent"}
    assert calls("IThing") == set()


def test_a_kotlin_named_infix_call_is_a_call_and_a_bitwise_one_is_not(monkeypatch):
    """#12187: the DOOM-rosetta reference counts ``a to b`` as the engine now does; ``x and y`` stays an operator."""
    pytest.importorskip("tree_sitter_language_pack")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent / "doom_speedrun"))
    import ts_callgraph_oracle as oracle

    if not oracle.available("kotlin"):
        pytest.skip("no kotlin grammar in this language pack")

    source = b"fun f() { for (i in 0 until n step 2) { x and y; a shl 1 } }"
    stack = [oracle._parser("kotlin").parse(source).root_node]
    while stack:
        node = stack.pop()
        if node.type == "function_declaration":
            assert oracle.Body(node, oracle.SPECS["kotlin"]).calls == {"until", "step"}
            return
        stack.extend(node.children)
    raise AssertionError("no function parsed")
