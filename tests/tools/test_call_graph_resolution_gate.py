"""call_graph_resolution.py --ci: the Level 2 gate reads a DROP in a gated python
metric beyond the tolerance as a regression, and never a rise."""

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import call_graph_resolution as cgr
import callgraph_refs


def test_gated_metrics_flatten_the_scored_result():
    py = {
        "confident": {"agree": 98, "wrong": 2, "precision_pct": 98.0},
        "ambiguous": {"agree": 1, "wrong": 1, "precision_pct": 50.0},
        "recall_pct": 36.1,
        "resolution_recall_pct": 71.8,
        "pyan_edges": 3492,
        "decorator": {"agree": 575, "wrong": 0, "precision_pct": 100.0},
        "recall_with_decorators_pct": 67.9,
        "reference_edges": {"agree": 322, "wrong": 1, "precision_pct": 99.7},
        "recall_all_kinds_pct": 77.3,
    }
    assert cgr.gated_metrics(py) == {
        "confident_precision_pct": 98.0,
        "confident_judged": 100,
        "ambiguous_precision_pct": 50.0,
        "recall_pct": 36.1,
        "resolution_recall_pct": 71.8,
        "pyan_edges": 3492,
        "decorator_precision_pct": 100.0,
        "decorator_judged": 575,
        "recall_with_decorators_pct": 67.9,
        "reference_precision_pct": 99.7,
        "reference_judged": 323,
        "recall_all_kinds_pct": 77.3,
    }


def test_regressions_respect_the_tolerance_and_ignore_the_ungated_metric():
    base = {
        "confident_precision_pct": 98.7,
        "recall_pct": 36.1,
        "resolution_recall_pct": 71.8,
        "ambiguous_precision_pct": 50.0,
    }
    ok = {
        "confident_precision_pct": 98.3,
        "recall_pct": 40.0,
        "resolution_recall_pct": 71.8,
        "ambiguous_precision_pct": 0.0,
    }
    assert cgr.regressions(ok, base) == []
    bad = dict(ok, confident_precision_pct=98.0)
    assert cgr.regressions(bad, base) == ["python: confident_precision_pct 98.7 -> 98.0"]


def _scored(precision, recall, judged=100):
    return {
        "confident": {"agree": judged, "wrong": 0, "precision_pct": precision},
        "ambiguous": {"precision_pct": None},
        "recall_pct": recall,
        "resolution_recall_pct": 90.0,
        "pyan_edges": 10,
    }


def test_a_python_lane_is_its_own_baseline_section_and_gated_on_its_own():
    """#8161: the flask lane (`import_graph`) sits beside the crucible metrics, which keep their flat keys."""
    py = {**_scored(99.9, 51.2), "lang": "python", "lanes": {"import_graph": {**_scored(99.7, 40.4), "lang": "python"}}}
    m = cgr.gated_metrics(py)
    assert (m["recall_pct"], m["import_graph"]["recall_pct"]) == (51.2, 40.4)
    assert cgr.regressions(m, m) == []
    worse = {**m, "import_graph": {**m["import_graph"], "recall_pct": 39.0}}
    assert cgr.regressions(worse, m) == ["python (import_graph): recall_pct 40.4 -> 39.0"]
    assert cgr.regressions({k: v for k, v in m.items() if k != "import_graph"}, m) == [
        "python (import_graph): no longer measured"
    ]
    # an old baseline without the section gates the crucible lane only
    assert cgr.regressions(worse, {k: v for k, v in m.items() if k != "import_graph"}) == []
    table = cgr.render(m, "python")
    assert "| python (crucible) | pyan3 | 99.9%" in table and "| python (import_graph) | pyan3 | 99.7%" in table


def test_typescript_metrics_report_the_checkers_external_verdict():
    ts = {
        "reference": "tsc",
        "reference_version": cgr.TYPESCRIPT_VERSION,
        "confident": {
            "agree": 96,
            "wrong": 1,
            "external": 3,
            "unmapped": 7,
            "precision_pct": 99.0,
            "strict_precision_pct": 96.0,
        },
        "ambiguous": {"agree": 1, "wrong": 1, "precision_pct": 50.0},
        "recall_pct": 56.9,
        "resolution_recall_pct": 73.7,
        "pyan_edges": 2661,
    }
    m = cgr.gated_metrics(ts)
    assert m["confident_judged"] == 97
    assert (m["confident_external"], m["confident_strict_precision_pct"], m["confident_unmapped"]) == (3, 96.0, 7)
    assert "decorator_precision_pct" not in m and "reference_precision_pct" not in m
    base = dict(m, recall_pct=60.0)
    assert cgr.regressions(m, base, "typescript") == ["typescript: recall_pct 60.0 -> 56.9"]


def test_verdict_order_agree_wrong_external_unconfirmed():
    a, b, c = ("f.ts", "caller", 1), ("f.ts", "trim", 9), ("g.ts", "trim", 3)
    ref = cgr.RefGraph({}, {(a, b)}, {(a, "trim"): {b}}, {(a, "trim"), (a, "has")})
    assert cgr._verdict(ref, a, b) == "agree"
    assert cgr._verdict(ref, a, c) == "wrong"  # the reference links the same name elsewhere
    assert cgr._verdict(ref, a, ("h.ts", "has", 5)) == "external"
    assert cgr._verdict(ref, a, ("h.ts", "save", 5)) == "unconfirmed"


def _fake_db(monkeypatch, links, extracted=None, variants=()):
    """_score reads the engine db through _links/_extracted/_variants: serve fixed rows instead of a scan."""
    monkeypatch.setattr(cgr, "_links", lambda _db: links)
    monkeypatch.setattr(cgr, "_extracted", lambda _db: extracted or {})
    monkeypatch.setattr(cgr, "_variants", lambda _db: list(variants))


def test_score_reports_recall_with_and_without_variant_edges(monkeypatch):
    """#8161: `variant` edges (fcall_candidates) are judged and reported beside the confident recall, never in it."""
    a, lx, kq, win = ("core.c", "uv_run", 1), ("linux.c", "poll", 3), ("kqueue.c", "poll", 5), ("win.c", "poll", 7)
    ref = callgraph_refs.load_contract(
        {"defs": [list(k) for k in (a, lx, kq, win)], "edges": [[list(a), list(lx)]], "external": []}
    )
    _fake_db(
        monkeypatch,
        [],
        variants=[
            ("core.c", "uv_run", 1, "linux.c", "poll", 3, "linux"),
            ("core.c", "uv_run", 1, "kqueue.c", "poll", 5, "bsd"),
            ("core.c", "uv_run", 1, "win.c", "poll", 7, "windows"),
        ],
    )
    out = cgr._score("libclang", [("r", ref, None)])
    assert (out["recall_pct"], out["recall_with_variants_pct"]) == (0.0, 100.0)
    assert (out["variant"]["agree"], out["variant"]["wrong"]) == (1, 2)  # a one-config reference links one copy
    assert "recall 0.0% without them, 100.0% with them" in cgr.render_kinds(out, "c")


def test_score_skips_engine_links_with_an_end_in_a_vendored_dir(monkeypatch):
    """#8161: an engine link into or out of a `callgraph_vendored` dir is neither judged nor unmapped."""
    t, f, g = ("test/a.cc", "t", 1), ("src/f.cc", "f", 1), ("test/gtest/g.cc", "Run", 1)
    full = callgraph_refs.load_contract(
        {"defs": [list(t), list(f), list(g)], "edges": [[list(t), list(f)], [list(t), list(g)]], "external": []}
    )
    ref = callgraph_refs.scope_vendored(full, ("test/gtest/",))
    _fake_db(
        monkeypatch,
        [
            ("test/a.cc", "t", 1, "f", "unique", "src/f.cc", "f", 1, "call"),
            ("test/a.cc", "t", 1, "Run", "unique", "test/gtest/g.cc", "Run", 1, "call"),
            ("test/gtest/g.cc", "Run", 1, "f", "unique", "src/f.cc", "f", 1, "call"),
        ],
    )
    out = cgr._score("libclang (c++)", [("r", ref, None)])
    assert out["confident"]["agree"] == 1 and "unmapped" not in out["confident"]
    assert (out["pyan_edges"], out["recall_pct"]) == (1, 100.0)


def _pointer_db(path, files=(), calls=(), bindings=(), dispatch=()):
    """The columns _pointer_rows reads, with fixed rows."""
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE file_data (id INTEGER, file_path TEXT, language TEXT);"
        "CREATE TABLE fcall_data (src_file_id INTEGER, src_func_name TEXT, step TEXT, kind TEXT, dst_file_id INTEGER);"
        "CREATE TABLE fptr_binding_data (file_id INTEGER, names_function INTEGER);"
        "CREATE TABLE fcall_dispatch_candidates"
        " (src_file_id INTEGER, src_func_id INTEGER, callee TEXT, dst_file_id INTEGER);"
    )
    conn.executemany("INSERT INTO file_data VALUES (?, ?, ?)", files)
    conn.executemany("INSERT INTO fcall_data VALUES (?, ?, ?, ?, ?)", calls)
    conn.executemany("INSERT INTO fptr_binding_data VALUES (?, ?)", bindings)
    conn.executemany("INSERT INTO fcall_dispatch_candidates VALUES (?, ?, ?, ?)", dispatch)
    conn.commit()
    conn.close()
    return path


def test_c_pointer_rows_split_by_origin_and_step_and_skip_what_is_not_scored(tmp_path):
    """#9042: reference rows from a file-scope table and from a function, bindings and dispatch candidates."""
    db = _pointer_db(
        tmp_path / "e.db",
        files=[(1, "a.c", "c"), (2, "b.c", "c"), (3, "deps/v.c", "c"), (4, "conf.py", "python")],
        calls=[
            (1, "__global_context__", "file", "reference", 1),
            (1, "__global_context__", "import", "reference", 2),
            (1, None, "file", "reference", 1),
            (1, None, "file", "reference", 1),
            (1, None, "import", "reference", 2),
            (1, None, "file", "call", 1),  # not a reference row
            (1, None, "file", "decorator", 1),
            (3, None, "file", "reference", 3),  # vendored caller
            (1, None, "import", "reference", 3),  # vendored target
            (4, None, "file", "reference", 4),  # another language's reference row
        ],
        bindings=[(1, 1), (1, 0), (1, 0), (3, 1), (4, 1)],
        dispatch=[(1, 7, "run", 1), (1, 7, "run", 2), (1, 8, "run", 1), (1, 7, "run", 3), (3, 9, "run", 3)],
    )
    ref = callgraph_refs.scope_vendored(callgraph_refs.load_contract({"defs": [], "edges": []}), ("deps/",))
    assert dict(cgr._pointer_rows(db, ref)) == {
        "table_file": 1,
        "table_import": 1,
        "body_file": 2,
        "body_import": 1,
        "bindings": 3,
        "bindings_naming_function": 1,
        "dispatch_pairs": 2,  # two candidates of one caller and callee are one pair
        "dispatch_rows": 3,
    }
    empty = cgr._pointer_rows(_pointer_db(tmp_path / "none.db"), ref)
    assert set(empty) == set(cgr._POINTER_KEYS) and not any(empty.values())


def test_c_pointer_rows_are_reported_for_c_only_and_never_gated(monkeypatch, tmp_path):
    """The line is in the per-kind report when the language has the counts, and is no baseline metric."""
    ref = callgraph_refs.load_contract({"defs": [], "edges": []})
    _fake_db(monkeypatch, [])
    db = _pointer_db(tmp_path / "e.db")
    monkeypatch.setattr(cgr, "corpus_repos", lambda lang, corpus=None: [("r", tmp_path), ("s", tmp_path)])
    monkeypatch.setattr(cgr, "reference_graph", lambda lang, path, use_cache: (ref, "1"))
    monkeypatch.setattr(cgr, "_scan", lambda path: db)

    def consume(tool, repos, samples):
        list(repos)  # the real _score drains the generator that counts the rows
        return {}

    monkeypatch.setattr(cgr, "_score", consume)
    monkeypatch.setattr(cgr, "REFERENCES", {k: SimpleNamespace(tool="t", extra_corpora=()) for k in ("c", "cpp")})
    scored = cgr.score_language("c")
    assert scored["c_pointer_rows"] == dict.fromkeys(cgr._POINTER_KEYS, 0)  # zeros stay, summed over both repos
    assert "c_pointer_rows" not in cgr.score_language("cpp")


def test_c_pointer_rows_line(monkeypatch):
    _fake_db(monkeypatch, [])
    out = cgr._score("libclang", [("r", callgraph_refs.load_contract({"defs": [], "edges": []}), None)])
    assert "function-pointer rows" not in cgr.render_kinds(out, "c")
    out["c_pointer_rows"] = {k: i for i, k in enumerate(cgr._POINTER_KEYS, 1)}
    line = cgr.render_kinds(out, "c").splitlines()[-1]
    assert "file-scope tables 1 `file` / 2 `import`, from functions 3 `file` / 4 `import`" in line
    assert "field bindings 5 (6 naming a function); dispatch candidates 8 rows for 7 caller/callee pairs" in line
    assert "c_pointer_rows" not in cgr.gated_metrics(dict(out, lang="c"))


def test_c_pointer_rows_read_a_real_scan(tmp_path, monkeypatch):
    """The queries against the engine's own schema: one row of each kind from a two-file C repo."""
    monkeypatch.setenv("GITGALAXY_DISABLE_GIT_HISTORY", "1")
    monkeypatch.setenv("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ops.h").write_text("struct ops { void (*run)(void); void (*stop)(void); };\n")
    (repo / "main.c").write_text(
        '#include "ops.h"\n'
        "static void on_run(void) {}\n"
        "static void on_stop(void) {}\n"
        "static struct ops table = {.run = on_run};\n"
        "void setup(struct ops *o) { o->stop = on_stop; }\n"
        "void drive(struct ops *o) { o->stop(); }\n"
    )
    ref = callgraph_refs.load_contract({"defs": [], "edges": []})
    got = cgr._pointer_rows(cgr._scan(repo), ref)
    assert (got["table_file"], got["body_file"]) == (1, 1)
    assert got["bindings_naming_function"] == 2
    assert (got["dispatch_pairs"], got["dispatch_rows"]) == (1, 1)


def test_ts_callgraph_js_mode_resolves_commonjs_with_allow_js(tmp_path):
    import json
    import shutil
    import subprocess

    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    env = callgraph_refs.node_env()
    probe = "process.exit(typeof require('typescript').createProgram === 'function' ? 0 : 1)"
    if subprocess.run(["node", "-e", probe], env=env, capture_output=True).returncode:
        pytest.skip("no typescript with the JavaScript compiler API (<= 6.x) on NODE_PATH")
    (tmp_path / "util.js").write_text("exports.clone = function clone(x) {\n  return x;\n};\n")
    (tmp_path / "mod.cjs").write_text("module.exports = function build() {\n  return 1;\n};\n")
    (tmp_path / "proto.mjs").write_text(
        "export function Box() {}\nBox.prototype.open = function () {\n  return 2;\n};\nexport const make = () => new Box();\n"
    )
    (tmp_path / "main.js").write_text(
        "var util = require('./util');\n"
        "var build = require('./mod.cjs');\n"
        "var proto = {};\n"
        "proto.run = function run(s, box) {\n"
        "  's'.trim();\n"
        "  build();\n"
        "  box.open();\n"
        "  return util.clone(1);\n"
        "};\n"
    )
    (tmp_path / "typed.ts").write_text("export function only() {\n  return 1;\n}\n")

    def graph(*extra):
        out = subprocess.run(
            ["node", str(cgr.TOOLS / "ts_callgraph.js"), str(tmp_path), *extra], env=env, capture_output=True, text=True
        )
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout)

    g = graph("--js")
    run = ["main.js", "run", 4]
    assert ["typed.ts", "only", 1] not in g["defs"]  # the TypeScript files are not read in js mode
    assert {tuple(d) for d in g["defs"]} >= {
        ("util.js", "clone", 1),
        ("mod.cjs", "build", 1),
        ("proto.mjs", "open", 2),
        ("proto.mjs", "make", 5),
        tuple(run),
    }
    edges = {(tuple(e[0]), tuple(e[1])): e[2] for e in g["edges"]}
    assert edges[(tuple(run), ("util.js", "clone", 1))] == 8  # exports.f = function through require()
    assert edges[(tuple(run), ("mod.cjs", "build", 1))] == 6  # module.exports = function
    assert edges[(("proto.mjs", "make", 5), ("proto.mjs", "Box", 1))] == 5  # `new Box()` runs the function
    assert not any(e[0] == run and e[1][1] == "open" for e in g["edges"])  # an untyped receiver: silent, not wrong
    assert [run, "trim"] in g["external"]  # a string literal's trim() is String.prototype.trim
    # the typescript mode never reads .js
    assert all(not d[0].endswith((".js", ".cjs", ".mjs")) for d in graph()["defs"])


def test_ts_callgraph_resolves_calls_with_the_type_checker(tmp_path):
    import json
    import shutil
    import subprocess

    if shutil.which("node") is None:
        pytest.skip("node is not installed")
    env = callgraph_refs.node_env()
    # a typescript whose package has the JavaScript compiler API: 7.x (the native
    # port, what a bare `npm install -g typescript` gives) has none
    probe = "process.exit(typeof require('typescript').createProgram === 'function' ? 0 : 1)"
    if subprocess.run(["node", "-e", probe], env=env, capture_output=True).returncode:
        pytest.skip("no typescript with the JavaScript compiler API (<= 6.x) on NODE_PATH")
    (tmp_path / "util.ts").write_text("export function clone(x: number) {\n  return x;\n}\n")
    (tmp_path / "main.ts").write_text(
        'import { clone } from "./util";\n'
        "class Str {\n"
        "  trim() {\n"
        "    return 1;\n"
        "  }\n"
        "}\n"
        "export const run = (s: string, t: Str) => {\n"
        "  s.trim();\n"
        "  t.trim();\n"
        "  new Str();\n"
        "  return clone(1);\n"
        "};\n"
    )
    out = subprocess.run(
        ["node", str(cgr.TOOLS / "ts_callgraph.js"), str(tmp_path)], env=env, capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    g = json.loads(out.stdout)
    run = ["main.ts", "run", 7]
    assert sorted(g["defs"]) == [run, ["main.ts", "trim", 3], ["util.ts", "clone", 1]]
    # each edge carries its first call site: `t.trim()` on line 9, `clone(1)` on line 11
    assert sorted(g["edges"]) == [[run, ["main.ts", "trim", 3], 9], [run, ["util.ts", "clone", 1], 11]]
    assert g["external"] == [[run, "trim"]]  # s.trim() is String.prototype.trim


def test_go_callgraph_resolves_calls_with_the_type_checker(tmp_path):
    import json
    import shutil

    if shutil.which("go") is None or callgraph_refs._go_version() is None:
        pytest.skip("no Go 1.24+ toolchain on PATH")
    (tmp_path / "go.mod").write_text("module example.com/m\n\ngo 1.22\n")
    (tmp_path / "util").mkdir()
    (tmp_path / "util" / "util.go").write_text("package util\n\nfunc Clone(x int) int {\n\treturn x\n}\n")
    (tmp_path / "main.go").write_text(
        "package main\n"  # 1
        "\n"
        'import (\n\t"strings"\n\n\t"example.com/m/util"\n)\n'  # 3-7
        "\n"
        "type Speaker interface{ Speak() int }\n"  # 9
        "\n"
        "type Dog struct{}\n"  # 11
        "\n"
        "func (d *Dog) Speak() int { return util.Clone(1) }\n"  # 13
        "\n"
        "func Map[T any](x T) T { return x }\n"  # 15
        "\n"
        "func run(s Speaker, d Dog) int {\n"  # 17
        '\tstrings.TrimSpace("x")\n'  # 18
        "\tf := func() int { return d2().Speak() }\n"  # 19
        "\t_ = Map(1)\n"  # 20
        "\ts.Speak()\n"  # 21
        "\treturn f()\n"  # 22
        "}\n"
        "\n"
        "func d2() *Dog { return &Dog{} }\n"  # 25
        "\n"
        "func main() { run(&Dog{}, Dog{}) }\n"  # 27
    )
    g = callgraph_refs.go_contract(tmp_path)
    run, speak, clone, mapf, d2, main = (
        ["main.go", "run", 17],
        ["main.go", "Speak", 13],
        ["util/util.go", "Clone", 3],
        ["main.go", "Map", 15],
        ["main.go", "d2", 25],
        ["main.go", "main", 27],
    )
    assert sorted(g["defs"]) == sorted([run, speak, clone, mapf, d2, main])
    edges = {(json.dumps(a), json.dumps(b)) for a, b, _ in g["edges"]}
    # run -> Speak is the interface call; run -> d2 is made inside a closure
    want = [(run, speak), (run, mapf), (run, d2), (speak, clone), (main, run)]
    assert {(json.dumps(a), json.dumps(b)) for a, b in want} <= edges
    # a call outside the module is external, a closure's calls belong to its enclosing function
    assert [run, "TrimSpace"] in g["external"]
    assert g["files"] == 2


def test_go_callgraph_labels_a_call_no_site_names_as_dynamic(tmp_path):
    import shutil

    if shutil.which("go") is None or callgraph_refs._go_version() is None:
        pytest.skip("no Go 1.24+ toolchain on PATH")
    (tmp_path / "go.mod").write_text("module example.com/m\n\ngo 1.22\n")
    (tmp_path / "main.go").write_text(
        "package main\n\n"
        "type Speaker interface{ Speak() int }\n\n"
        "type Dog struct{}\n\n"
        "func (d *Dog) Speak() int { return 1 }\n\n"  # 7
        "func hook() int { return 2 }\n\n"  # 9
        "func iface(s Speaker) int { return s.Speak() }\n\n"  # 11: interface only
        "func value(f func() int) int { return f() }\n\n"  # 13: func value only
        "func both(s Speaker, d *Dog) int { return s.Speak() + d.Speak() }\n\n"  # 15: one direct site
        "func main() { d := &Dog{}; iface(d); value(hook); go both(d, d); defer hook() }\n"  # 17
    )
    g = callgraph_refs.go_contract(tmp_path)
    assert {(a[1], b[1], k) for a, b, k in g["edge_kinds"]} == {
        ("iface", "Speak", "dynamic"),
        ("value", "hook", "dynamic"),
    }
    assert {("both", "Speak"), ("main", "both"), ("main", "hook")} <= {(a[1], b[1]) for a, b, _ in g["edges"]}


@pytest.mark.parametrize(
    ("tool", "edges", "recall"),
    [
        # C: `open` is defined in two files, so a -> open (linked) and a -> open (missed) both leave the count
        ("libclang", 2, 50.0),
        # any other reference: every named edge counts
        ("libclang (c++)", 4, 50.0),
    ],
)
def test_direct_call_recall_reads_the_reference_not_the_engine(monkeypatch, tool, edges, recall):
    a, one, two = ("m.c", "a", 1), ("m.c", "one", 5), ("m.c", "two", 9)
    unix, win, mac = ("unix.c", "open", 1), ("win.c", "open", 1), ("m.c", "viamacro", 13)
    raw = {
        "defs": [list(k) for k in (a, one, two, unix, win, mac)],
        "edges": [[list(a), list(k)] for k in (one, two, unix, win, mac)],
        "external": [],
        "edge_kinds": [[list(a), list(mac), "macro"]],
    }
    links = [("m.c", "a", 1, n, "file", p, n, ln, "call") for p, n, ln in (one, unix)]
    _fake_db(monkeypatch, links)
    out = cgr._score(tool, [("r", callgraph_refs.load_contract(raw), None)])
    assert (out["direct_edges"], out["direct_recall_pct"]) == (edges, recall)
    assert (out["pyan_edges"], out["recall_pct"]) == (5, 40.0)  # the gated recall still counts every edge


def test_direct_call_recall_is_baselined_and_printed_with_its_denominator():
    for lang in ("c", "cpp", "go"):
        row = json.loads(cgr.BASELINES[lang].read_text())
        assert 0 < row["direct_edges"] < row["pyan_edges"]
        assert row["direct_recall_pct"] >= row["recall_pct"]
        text = cgr.render(row, lang)
        assert f"of {row['direct_edges']} direct calls, out of {row['pyan_edges']} reference edges in all" in text
    assert "direct_recall_pct" not in cgr.GATED


def test_clang_callgraph_resolves_c_calls_across_translation_units(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "util.h").write_text("int helper(int x);\nint twice(int x) {\n  return helper(x) * 2;\n}\n")  # 1-4
    (tmp_path / "util.c").write_text(
        '#include "util.h"\n'
        "static int hidden(int x) { return x; }\n"  # 2
        "int helper(int x) {\n"  # 3
        "  return hidden(x);\n"
        "}\n"
    )
    (tmp_path / "other.c").write_text("static int hidden(int x) { return -x; }\nint neg(int x) { return hidden(x); }\n")
    (tmp_path / "main.c").write_text(
        '#include "util.h"\n'
        "#include <string.h>\n"
        "#define SQ(x) ((x) * (x))\n"  # looks like a call, is not one
        "#define VIA(x) helper(x)\n"  # expands to one
        "int run(char *s, int (*fp)(int)) {\n"  # 5
        "  int n = (int)strlen(s);\n"
        "  fp(n);\n"
        "  return SQ(n) + VIA(n) + twice(n);\n"
        "}\n"
    )
    g = clang_callgraph.build(tmp_path)
    run, twice, helper = ["main.c", "run", 5], ["util.h", "twice", 2], ["util.c", "helper", 3]
    hidden, neg = ["util.c", "hidden", 2], ["other.c", "neg", 2]
    # the prototype `int helper(int x);` is no def; each static `hidden` is its own def
    assert sorted(g["defs"]) == sorted([run, twice, helper, hidden, ["other.c", "hidden", 1], neg])
    # cross-file: run -> twice (a header function) and -> helper (via the macro, and twice -> helper through the
    # prototype); a static callee is its own translation unit's definition, not the other file's `hidden`
    assert sorted(g["edges"]) == sorted(
        [
            [run, twice, 8],
            [run, helper, 8],
            [twice, helper, 3],
            [helper, hidden, 4],
            [neg, ["other.c", "hidden", 1], 2],
        ]
    )
    # strlen resolves only in a system header; the call through `fp` names no function
    assert g["external"] == [[run, "strlen"]]
    assert g["files"] == 3


def test_clang_callgraph_macro_named_def_is_not_a_by_name_call_target(tmp_path):
    """#9327: `TEST_IMPL(clock_gettime) {` defines `run_test_clock_gettime` (the engine names it `clock_gettime`), so a
    call to libc's `clock_gettime` is external, not a link to the test unit; a macro-named def with a non-libc name
    and a plain def keep their names."""
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "t.c").write_text(
        "#include <time.h>\n"
        "#define TEST_IMPL(name) void run_test_##name(void)\n"
        "int plain(void) { return 1; }\n"  # 3
        "TEST_IMPL(clock_gettime) {\n"  # 4
        "  struct timespec t;\n"
        "  clock_gettime(CLOCK_MONOTONIC, &t);\n"
        "  plain();\n"
        "}\n"
        "TEST_IMPL(other) {\n"  # 9
        "  plain();\n"
        "}\n"
    )
    (tmp_path / "m.c").write_text(
        "#include <time.h>\n"
        "int via_libc(void) {\n"  # 2
        "  struct timespec t;\n"
        "  return clock_gettime(CLOCK_MONOTONIC, &t);\n"
        "}\n"
    )
    g = clang_callgraph.build(tmp_path)
    unit, other, plain, libc = (
        ["t.c", "clock_gettime", 4],
        ["t.c", "other", 9],
        ["t.c", "plain", 3],
        ["m.c", "via_libc", 2],
    )
    assert sorted(g["defs"]) == sorted([plain, unit, other, libc])
    assert sorted(g["edges"]) == sorted([[unit, plain, 7], [other, plain, 10]])
    assert [libc, "clock_gettime"] in g["external"]


def test_clang_callgraph_links_windows_sources_as_their_own_group(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "unix").mkdir()
    (tmp_path / "win").mkdir()
    (tmp_path / "common.c").write_text("int shared(void) { return 1; }\nint both(void) { return 2; }\n")  # 1, 2
    (tmp_path / "unix" / "u.c").write_text(
        "int shared(void);\nint both(void);\nint u_only(void) { return 3; }\n"  # 3
        "int uv_x(void) { return u_only() + both() + shared(); }\n"  # 4
    )
    # the Windows copy of `both` and `uv_x`; windows.h is not on this host, so `Sleep` is an implicit declaration: external, never an edge
    (tmp_path / "win" / "w.c").write_text(
        "#include <windows.h>\n"
        "int both(void) { return 4; }\n"  # 2
        "int uv_x(void) {\n"  # 3
        "  Sleep(1);\n"
        "  return both() + shared();\n"  # 5
        "}\n"
    )
    (tmp_path / "main-win.c").write_text(
        "int uv_x(void);\n#ifdef _WIN32\nint main_win(void) { return uv_x(); }\n#endif\n"
    )
    (tmp_path / "plain.c").write_text("int uv_x(void);\nint plain(void) { return uv_x(); }\n")
    g = clang_callgraph.build(tmp_path)
    shared, both_c, both_w = ["common.c", "shared", 1], ["common.c", "both", 2], ["win/w.c", "both", 2]
    ux_u, ux_w, main_win, plain = (
        ["unix/u.c", "uv_x", 4],
        ["win/w.c", "uv_x", 3],
        ["main-win.c", "main_win", 3],
        ["plain.c", "plain", 2],
    )
    # `-D_WIN32` keeps the `#ifdef _WIN32` body of main-win.c
    assert main_win in g["defs"] and ux_w in g["defs"]
    edges = {(tuple(a), tuple(b)) for a, b, _ in g["edges"]}
    # a Windows caller takes the Windows `both` and falls back to the shared `shared`; it never reaches unix/
    assert (tuple(ux_w), tuple(both_w)) in edges and (tuple(ux_w), tuple(shared)) in edges
    assert (tuple(ux_w), tuple(both_c)) not in edges
    # a Unix caller never links to a Windows definition
    assert (tuple(ux_u), tuple(both_c)) in edges and (tuple(ux_u), tuple(both_w)) not in edges
    # a Windows-file caller of `uv_x` links the Windows definition only; a shared-file caller links the Unix one only
    assert (tuple(main_win), tuple(ux_w)) in edges and (tuple(main_win), tuple(ux_u)) not in edges
    assert (tuple(plain), tuple(ux_u)) in edges and (tuple(plain), tuple(ux_w)) not in edges
    assert g["external"] == [[ux_w, "Sleep"]]


def test_clang_callgraph_parses_a_file_naming_a_platform_macro_once_more_per_platform(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "unix").mkdir()
    # one file, three configurations: Linux (the base parse), `__APPLE__`, `_AIX`, and an unnamed platform
    (tmp_path / "unix" / "plat.c").write_text(
        "int helper(void) { return 1; }\n"  # 1
        "#if defined(__APPLE__)\n"
        "int apple_only(void) { return helper(); }\n"  # 3
        "#elif defined(_AIX)\n"
        "int aix_only(void) { return helper(); }\n"  # 5
        "#elif defined(__sun)\n"
        "int sun_only(void) { return 1; }\n"  # 7
        "#else\n"
        "int linux_only(void) { return helper(); }\n"  # 9
        "#endif\n"
        "#if defined(__APPLE__) || defined(_AIX)\n"
        "int fallback(void) { return 1; }\n"  # 12
        "#else\n"
        "int fallback(void) { return 2; }\n"  # 14
        "#endif\n"
    )
    (tmp_path / "user.c").write_text(
        "int apple_only(void);\nint fallback(void);\nint user(void) { return apple_only() + fallback(); }\n"  # 3
    )
    # a file that names no platform macro is parsed once, as Linux
    (tmp_path / "plain.c").write_text("int linux_only(void);\nint plain(void) { return linux_only(); }\n")
    g = clang_callgraph.build(tmp_path)
    plat = "unix/plat.c"
    defs = {tuple(d) for d in g["defs"]}
    assert {(plat, n, ln) for n, ln in (("apple_only", 3), ("aix_only", 5), ("sun_only", 7), ("linux_only", 9))} <= defs
    edges = {(tuple(a), tuple(b)) for a, b, _ in g["edges"]}
    helper = (plat, "helper", 1)
    # each platform's caller links the shared helper from its own configuration
    for name, line in (("apple_only", 3), ("aix_only", 5), ("linux_only", 9)):
        assert ((plat, name, line), helper) in edges
    # a Linux caller never links a def only another platform has (a repo function all the same, not external), but
    # reaches every `#if` variant of one function (one unit to the engine)
    user = ("user.c", "user", 3)
    assert (user, (plat, "apple_only", 3)) not in edges
    assert (user, (plat, "fallback", 12)) in edges and (user, (plat, "fallback", 14)) in edges
    assert (("plain.c", "plain", 2), (plat, "linux_only", 9)) in edges
    assert g["external"] == []


def test_clang_callgraph_parses_freebsd_qnx_and_mvs_branches_as_platform_groups(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "unix").mkdir()
    (tmp_path / "unix" / "bsd.c").write_text(
        "int helper(void) { return 1; }\n"  # 1
        "#if defined(__FreeBSD__)\n"
        "int bsd_only(void) { return helper(); }\n"  # 3
        "#elif defined(__QNX__)\n"
        "int qnx_only(void) { return helper(); }\n"  # 5
        "#elif defined(__MVS__)\n"
        "int mvs_only(void) { return helper(); }\n"  # 7
        "#else\n"
        "int linux_only(void) { return helper(); }\n"  # 9
        "#endif\n"
    )
    (tmp_path / "user.c").write_text(
        "int bsd_only(void);\nint linux_only(void);\nint user(void) { return linux_only(); }\n"
    )
    g = clang_callgraph.build(tmp_path)
    plat = "unix/bsd.c"
    defs = {tuple(d) for d in g["defs"]}
    assert {(plat, n, ln) for n, ln in (("bsd_only", 3), ("qnx_only", 5), ("mvs_only", 7), ("linux_only", 9))} <= defs
    edges = {(tuple(a), tuple(b)) for a, b, _ in g["edges"]}
    for name, line in (("bsd_only", 3), ("qnx_only", 5), ("mvs_only", 7)):
        assert ((plat, name, line), (plat, "helper", 1)) in edges
    # a Linux caller links the Linux def and never another platform's
    assert (("user.c", "user", 3), (plat, "linux_only", 9)) in edges
    assert not any(b[1] == "bsd_only" for _, b in edges if _[0] == "user.c")


def test_clang_callgraph_keys_a_def_by_one_start_line_across_platform_parses(tmp_path):
    """#9327: a leading attribute under `#if` starts the extent early in one parse only; one function is one def."""
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "lib.c").write_text(
        "#if defined(__GNUC__) && !defined(_WIN32)\n"  # 1
        "__attribute__((destructor))\n"  # 2: the Linux parse starts the extent here, the _WIN32 parse at 4
        "#endif\n"
        "void shutdown_it(void) {}\n"  # 4
        "void second(void) {}\n"  # 5: an unrelated def keeps its own line
    )
    (tmp_path / "user.c").write_text("void shutdown_it(void);\nvoid user(void) { shutdown_it(); }\n")
    g = clang_callgraph.build(tmp_path)
    assert [d for d in g["defs"] if d[1] == "shutdown_it"] == [["lib.c", "shutdown_it", 2]]
    assert ["lib.c", "second", 5] in g["defs"]
    targets = [b for a, b, _ in g["edges"] if a[1] == "user"]
    assert targets == [["lib.c", "shutdown_it", 2]]


def test_clang_callgraph_links_a_call_to_its_own_translation_units_external_def(tmp_path):
    """#9327: `uv_get_free_memory` in every platform file; a caller beside one of them links that one only."""
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "a.c").write_text("int mem(void) { return 1; }\nint a_user(void) { return mem(); }\n")
    (tmp_path / "b.c").write_text("int mem(void) { return 2; }\nint b_user(void) { return mem(); }\n")
    (tmp_path / "c.c").write_text("int mem(void);\nint c_user(void) { return mem(); }\n")  # no def of its own
    g = clang_callgraph.build(tmp_path)
    edges = {(a[1], tuple(b[:2])) for a, b, _ in g["edges"]}
    assert ("a_user", ("a.c", "mem")) in edges and ("a_user", ("b.c", "mem")) not in edges
    assert ("b_user", ("b.c", "mem")) in edges and ("b_user", ("a.c", "mem")) not in edges
    # a caller with no def of its own still reaches every platform's copy
    assert ("c_user", ("a.c", "mem")) in edges and ("c_user", ("b.c", "mem")) in edges


def test_clang_callgraph_names_a_one_argument_macro_def_as_the_engine_does(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "task.h").write_text(
        "#define TEST_IMPL(name) int run_test_##name(void); int run_test_##name(void)\n"
        "#define HELPER_IMPL(name) int run_helper_##name(void); int run_helper_##name(void)\n"
        "int shared(void);\n"
    )
    (tmp_path / "t.c").write_text(
        '#include "task.h"\n'
        "int shared(void) { return 1; }\n"  # 2
        "TEST_IMPL(kill) {\n"  # 3
        "  return shared();\n"
        "}\n"
        "HELPER_IMPL(kill_helper) {\n"  # 6
        "  return 0;\n"
        "}\n"
        "int run_plain(void) { return shared(); }\n"  # 9
    )
    g = clang_callgraph.build(tmp_path)
    # the engine names `TEST_IMPL(kill)` `kill`, not the `run_test_kill` the macro declares; a plain def is unchanged
    assert sorted(g["defs"]) == [
        ["t.c", "kill", 3],
        ["t.c", "kill_helper", 6],
        ["t.c", "run_plain", 9],
        ["t.c", "shared", 2],
    ]
    assert [["t.c", "kill", 3], ["t.c", "shared", 2], 4] in g["edges"]


def test_clang_callgraph_resolves_cpp_calls_by_usr_with_engine_names(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None or not clang_callgraph._system_includes():
        pytest.skip("libclang (pip install libclang==18.1.1) or a host g++ is not available")
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "lib.h").write_text(
        "#pragma once\n"
        "#include <cstring>\n"
        "int proto(int x);\n"  # 3: a prototype is no def
        "struct Foo {\n"  # 4
        "  Foo() {}\n"  # 5
        "  int inl() { return proto(1); }\n"  # 6
        "  int out(int x);\n"
        "  int out(double x);\n"
        "};\n"
        "template <typename T> T twice(T v) { return v + v; }\n"  # 10
        "#define VIA(x) proto(x)\n"
    )
    (tmp_path / "a.cc").write_text(
        '#include "lib.h"\n'
        "namespace {\n"
        "int hidden() { return 1; }\n"  # 3: internal linkage
        "}\n"
        "int proto(int x) { return hidden() + x; }\n"  # 5
        "int Foo::out(int x) { return proto(x); }\n"  # 6
        "int Foo::out(double x) { return (int)x; }\n"  # 7
        "namespace ns { int deep() { return Foo().out(1); } }\n"  # 8
    )
    (tmp_path / "b.cc").write_text(
        '#include "lib.h"\n'
        "namespace {\n"
        "int hidden() { return 2; }\n"  # 3
        "}\n"
        "int run(const char *s) {\n"  # 5
        "  Foo f;\n"
        "  int n = (int)strlen(s);\n"
        "  return twice(n) + twice(1.5) + hidden() + VIA(n) + f.out(2.0) + f.inl();\n"
        "}\n"
    )
    g = clang_callgraph.build(tmp_path, "cpp")
    foo_inl, twice = ["inc/lib.h", "inl", 6], ["inc/lib.h", "twice", 10]
    proto, out_int, out_dbl = ["a.cc", "proto", 5], ["a.cc", "Foo::out", 6], ["a.cc", "Foo::out", 7]
    deep, run = ["a.cc", "deep", 8], ["b.cc", "run", 5]
    hidden_a, hidden_b = ["a.cc", "hidden", 3], ["b.cc", "hidden", 3]
    # in-class definitions keep their bare name, out-of-line ones are Class::name; the prototype is no def
    assert ["inc/lib.h", "Foo", 5] in g["defs"]
    assert sorted(d for d in g["defs"] if d[1] != "Foo") == sorted(
        [foo_inl, twice, proto, out_int, out_dbl, deep, run, hidden_a, hidden_b]
    )
    edges = {(tuple(a), tuple(b)) for a, b, _ in g["edges"]}
    assert (tuple(foo_inl), tuple(proto)) in edges  # the header prototype is linked to its .cc body
    assert (tuple(proto), tuple(hidden_a)) in edges and (tuple(run), tuple(hidden_b)) in edges  # each TU's own hidden
    assert (tuple(proto), tuple(hidden_b)) not in edges

    assert (tuple(run), tuple(proto)) in edges  # through the macro
    # overloads: the int and the double `out` are told apart, not linked by name
    assert (tuple(deep), tuple(out_int)) in edges and (tuple(deep), tuple(out_dbl)) not in edges
    assert (tuple(run), tuple(out_dbl)) in edges and (tuple(run), tuple(out_int)) not in edges
    # both instantiations of the template are its one pattern
    assert (tuple(run), tuple(twice)) in edges
    # strlen is outside the repo
    assert [run, "strlen"] in g["external"]


def test_clang_callgraph_names_a_template_conversion_operator_as_the_engine_does(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None or not clang_callgraph._system_includes():
        pytest.skip("libclang (pip install libclang==18.1.1) or a host g++ is not available")
    (tmp_path / "t.cc").write_text(
        "template <typename T> struct Box { T v; operator Box<int>() const { return Box<int>{1}; } };\n"  # 1
        "int use() { Box<long> b{2}; Box<int> c = b; (void)c; return 0; }\n"
    )
    g = clang_callgraph.build(tmp_path, "cpp")
    # the engine spells it `operator Box`, without the template arguments libclang appends
    assert ("operator Box", 1) in {(d[1], d[2]) for d in g["defs"]}


def test_clang_callgraph_names_a_gtest_body_by_its_test_name(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None or not clang_callgraph._system_includes():
        pytest.skip("libclang (pip install libclang==18.1.1) or a host g++ is not available")
    (tmp_path / "t.cc").write_text(
        "#define TEST(s, n) struct s##_##n##_Test { void TestBody(); }; void s##_##n##_Test::TestBody()\n"
        "int helper() { return 1; }\n"
        "TEST(suite, first_case) { helper(); }\n"  # 3
        "TEST(suite_b, other) { helper(); }\n"  # 4
    )
    g = clang_callgraph.build(tmp_path, "cpp")
    # the engine names the unit `first_case`, not `suite_first_case_Test::TestBody`
    names = {(d[1], d[2]) for d in g["defs"]}
    assert {("first_case", 3), ("other", 4)} <= names
    assert not any("TestBody" in n for n, _ in names)


def test_clang_callgraph_labels_each_edge_with_the_kind_of_its_call_sites(tmp_path):
    """#8161: an edge's kind says whether the text names the callee (named) or not (ctor, conversion, operator, a
    macro whose invocation does not spell the callee); several sites take the best kind. `edges` is unchanged."""
    import clang_callgraph

    if clang_callgraph.libclang_version() is None or not clang_callgraph._system_includes():
        pytest.skip("libclang (pip install libclang==18.1.1) or a host g++ is not available")
    (tmp_path / "a.cc").write_text(
        "#define CALL_F(x) f(x)\n"  # 1
        "#define CHECK(e) do { if (!(e)) fail(); } while (0)\n"
        "void fail() {}\n"  # 3
        "int f(int x) { return x; }\n"  # 4
        "int h(int x) { return x; }\n"  # 5
        "struct S {\n"
        "  S() {}\n"  # 7
        "  S operator+(const S&) const { return S(); }\n"  # 8
        "  operator int() const { return 1; }\n"  # 9
        "};\n"
        "int g() {\n"  # 11
        "  S a, b;\n"
        "  S c = a + b;\n"
        "  int i = c;\n"
        "  CALL_F(1);\n"
        "  CHECK(h(2));\n"
        "  return i;\n"
        "}\n"
        "int k() { CALL_F(1); return f(2); }\n"  # 19: one macro site, one named: named wins
    )
    out = clang_callgraph.build(tmp_path, "cpp")
    kinds = {(a[1], b[1]): k for a, b, k in out["edge_kinds"]}
    g = "g"
    assert kinds == {
        (g, "S"): "ctor",
        (g, "operator+"): "operator",
        (g, "operator int"): "conversion",
        (g, "f"): "macro",  # CALL_F(1) does not spell f
        (g, "fail"): "macro",  # CHECK's own call
        ("operator+", "S"): "ctor",
    }
    edges = {(a[1], b[1]) for a, b, _ in out["edges"]}
    assert {(g, "h"), ("k", "f")} <= edges  # `CHECK(h(2))` spells h: named, so not listed
    graph = callgraph_refs.load_contract(out)
    assert graph.kind((("a.cc", "k", 19), ("a.cc", "f", 4))) == "named"
    assert graph.kind((("a.cc", "g", 11), ("a.cc", "f", 4))) == "macro"


def test_clang_callgraph_labels_c_macro_generated_calls(tmp_path):
    import clang_callgraph

    if clang_callgraph.libclang_version() is None:
        pytest.skip("libclang (pip install libclang==18.1.1) is not installed")
    (tmp_path / "t.c").write_text(
        "#define FREE(p) uv__free(p)\n"
        "void uv__free(void *p) { (void)p; }\n"  # 2
        "static int twice(int x) { return 2 * x; }\n"  # 3
        "#define TWICE(x) twice(x)\n"
        "int run(void *p) { FREE(p); return TWICE(1); }\n"  # 5
        "int plain(void *p) { uv__free(p); return twice(2); }\n"  # 6
    )
    out = clang_callgraph.build(tmp_path)
    assert sorted(out["edge_kinds"]) == [
        [["t.c", "run", 5], ["t.c", "twice", 3], "macro"],  # a static callee too
        [["t.c", "run", 5], ["t.c", "uv__free", 2], "macro"],
    ]


def test_score_reports_per_step_per_fcall_kind_and_reference_kinds(monkeypatch):
    """#8161: report-only views -- each resolver step's precision and recall share, the recall the ambiguous links
    alone would add, and the reference's edges by call kind with the engine's misses per kind."""
    a, b, c, d = ("x.cc", "a", 1), ("x.cc", "b", 5), ("x.cc", "c", 9), ("x.cc", "d", 13)
    raw = {
        "defs": [list(k) for k in (a, b, c, d)],
        "edges": [[list(a), list(b)], [list(a), list(c)], [list(a), list(d)], [list(b), list(c)]],
        "external": [],
        "edge_kinds": [[list(a), list(c), "ctor"], [list(a), list(d), "macro"]],
    }
    ref = callgraph_refs.load_contract(raw)
    _fake_db(
        monkeypatch,
        [
            ("x.cc", "a", 1, "b", "unique", "x.cc", "b", 5, "call"),  # confident, agree
            ("x.cc", "b", 5, "c", "file", "x.cc", "c", 9, "call"),  # confident, agree
            ("x.cc", "a", 1, "c", "nearest", "x.cc", "c", 9, "call"),  # ambiguous, agree
            ("x.cc", "c", 9, "a", "unique", "x.cc", "a", 1, "call"),  # confident, unconfirmed
        ],
    )
    out = cgr._score("libclang (c++)", [("r", ref, None)])
    assert out["by_step"]["unique"]["group"] == "confident" and out["by_step"]["unique"]["agree"] == 1
    assert out["by_step"]["unique"]["unconfirmed"] == 1
    assert (out["by_step"]["nearest"]["group"], out["by_step"]["nearest"]["recall_pct"]) == ("ambiguous", 25.0)
    assert out["by_step"]["file"]["recall_hits"] == 1
    assert out["ambiguous_recall_pct"] == 25.0  # a -> c, reached only by the nearest guess
    assert out["by_fcall_kind"]["call"]["recall_pct"] == out["recall_pct"] == 50.0
    assert out["reference_kinds"] == {
        "named": {"edges": 2, "linked": 2, "missed": 0, "recall_pct": 100.0},
        "ctor": {"edges": 1, "linked": 0, "missed": 1, "recall_pct": 0.0},
        "macro": {"edges": 1, "linked": 0, "missed": 1, "recall_pct": 0.0},
    }
    assert (out["recall_named_pct"], out["recall_labelled_kinds_pct"]) == (100.0, 0.0)
    text = cgr.render_kinds(out, "cpp")
    assert "| nearest | ambiguous | 1 | 100.0% |" in text and "| ctor | 1 | 0 | 1 | 0.0% |" in text
    assert "named-call recall 100.0%, labelled-kinds recall 0.0%, full-reference recall 50.0%" in text
    # a reference that labels nothing (pyan, tsc) reports no kind table
    plain = callgraph_refs.load_contract({k: v for k, v in raw.items() if k != "edge_kinds"})
    assert "reference_kinds" not in cgr._score("pyan3", [("r", plain, None)])


def test_pyan_denominator_categorizes_artifacts_and_adjusted_recall(monkeypatch):
    a, b, init_fn, prop_getter, prop_setter = (
        ("x.py", "a", 1),
        ("x.py", "b", 5),
        ("x.py", "__init__", 10),
        ("x.py", "prop", 20),
        ("x.py", "prop", 25),
    )
    raw = {
        "defs": [list(a), list(b), list(init_fn), list(prop_getter), list(prop_setter)],
        "edges": [
            [list(a), list(b)],  # linked_call
            [list(a), list(init_fn)],  # artifact_init_self (a doesn't call __init__)
            [list(a), list(prop_setter)],  # artifact_line_mismatch (engine linked prop_getter at 20)
        ],
        "external": [],
        "files": 1,
    }
    ref = callgraph_refs.load_contract(raw)
    _fake_db(
        monkeypatch,
        [
            ("x.py", "a", 1, "b", "file", "x.py", "b", 5, "call"),
            ("x.py", "a", 1, "prop", "class", "x.py", "prop", 20, "call"),
        ],
    )
    monkeypatch.setattr(cgr, "_extracted", lambda _db: {a: {"b", "prop"}})
    out = cgr._score("pyan3", [("r", ref, None)])
    assert out["pyan_denominator"] == {
        "linked_call": 1,
        "artifact_init_self": 1,
        "artifact_line_mismatch": 1,
    }
    assert out["recall_adjusted_pct"] == 100.0
    assert "pyan3 denominator breakdown" in cgr.render_kinds(out, "python")
    flat = cgr.gated_metrics(out)
    assert flat["pyan_denominator"] == out["pyan_denominator"]
    assert flat["recall_adjusted_pct"] == 100.0


# ----------------------------------------------------------------------------- shape families (#3641 step 1)


@pytest.mark.parametrize(
    ("line", "callee", "family"),
    [
        ("save(row);", "save", "bare-name-call"),
        ("row.save();", "save", "receiver-qualified-call"),
        ("$row->save();", "save", "receiver-qualified-call"),
        ("self.save()", "save", "self-receiver-call"),
        ("$this->save();", "save", "self-receiver-call"),
        ("parent::save();", "save", "self-receiver-call"),
        ("Store::save(row);", "save", "scoped-call"),
        ("build().save();", "save", "chained-call"),
        ("new Row(1)", "Row", "constructor-call"),
        ("f(...save(row))", "save", "spread-call"),
        ("`${save(row)}`", "save", "template-call"),
        ("map(save)", "save", "other-call-shape"),
        ("first = second", "operator=", "callee-not-written"),
    ],
)
def test_shape_family_names_how_the_call_is_written(line, callee, family):
    assert cgr.shape_family(line, callee) == family


_SOURCE = """def run(row):
    row.save()
    helper()
    obj.load()
    wipe(row)
    hidden = 1
    build().flush()

def reset(row):
    row.reset()
"""


def _bucketed(monkeypatch, tmp_path, sites=True):
    """One repo with every family: `run` (lines 1-7) and `reset` (9-10) against a contract reference."""
    (tmp_path / "a.py").write_text(_SOURCE)
    run, reset, ghost = ("a.py", "run", 1), ("a.py", "reset", 9), ("a.py", "ghost", 12)
    save, save2, helper, load = ("b.py", "save", 1), ("b.py", "save", 20), ("b.py", "helper", 3), ("c.py", "load", 1)
    wipe, flush, miss, quiet = ("b.py", "wipe", 5), ("b.py", "flush", 7), ("b.py", "miss", 9), ("b.py", "quiet", 11)
    other_load = ("b.py", "load", 30)
    defs = [run, reset, ghost, save, save2, helper, load, wipe, flush, miss, quiet, other_load]
    edges = [
        [run, save],  # linked to the other overload: fp:wrong-overload, and a miss of this one
        [run, helper],  # missed, written bare
        [run, flush, 7] if sites else [run, flush],  # missed, chained
        [run, wipe],  # linked right
        [run, miss],  # the engine never extracted the name
        [run, quiet],  # extracted, but no line in the caller spells it
        [run, other_load],  # the engine linked another file's `load`: fp:receiver-qualified-call
        [ghost, helper],  # the engine has no unit for the caller
        [reset, save],  # missed; the first line spelling `save` is not in `reset`
    ]
    ref = callgraph_refs.load_contract(
        {
            "defs": [list(k) for k in defs],
            "edges": [[list(e[0]), list(e[1]), *e[2:]] for e in edges],
            "external": [[list(reset), "reset"]],
        }
    )

    def link(src, dst, callee):
        return (*src, callee, "unique", *dst, "call")

    _fake_db(
        monkeypatch,
        [link(run, save2, "save"), link(run, load, "load"), link(run, wipe, "wipe"), link(reset, reset, "reset")],
        extracted={run: {"save", "helper", "load", "wipe", "flush", "quiet"}, reset: {"reset", "save"}},
    )
    monkeypatch.setattr(cgr, "_spans", lambda _db: {run: (1, 7), reset: (9, 10)})
    return ref


@pytest.mark.parametrize(
    ("path", "line", "family"),
    [
        ("a.php", "$fs = new Row;", "constructor-call"),
        ("a.php", "$repos = [new Row];", "constructor-call"),
        ("a.php", r"return new \App\Store\Row($id);", "constructor-call"),
        ("a.php", "$x = new Row::$kind();", "callee-not-written"),
        ("a.php", "$x = new RowSet;", "callee-not-written"),
        ("a.js", "const x = new Row;", "callee-not-written"),  # PHP's rule only
    ],
)
def test_a_php_construction_is_read_without_parentheses_or_with_a_namespace(tmp_path, path, line, family):
    (tmp_path / path).write_text(line + "\n", encoding="utf-8")
    assert cgr._site_family(cgr._Source(tmp_path), path, (1, 1), "run", "Row") == family


@pytest.mark.parametrize("sites", [True, False])
def test_score_buckets_every_miss_by_shape_family(monkeypatch, tmp_path, sites):
    ref = _bucketed(monkeypatch, tmp_path, sites)
    out = cgr._score("libclang", [("r", ref, None, tmp_path)])
    assert out["families"] == {
        "fn:bare-name-call": 1,  # helper
        "fn:caller-not-extracted": 1,  # ghost
        "fn:chained-call": 1,  # flush, from the reference's site or from the caller's span
        "fn:not-extracted": 1,  # miss
        "fn:callee-not-written": 2,  # quiet, and reset -> save
        "fn:receiver-qualified-call": 2,  # run -> save, run -> other_load
        "fp:receiver-qualified-call": 2,  # run -> load, and the external `row.reset()`
        "fp:wrong-overload": 1,
    }
    for side, total in (("fp:", out["family_fp"]), ("fn:", out["family_fn"])):
        assert sum(n for c, n in out["families"].items() if c.startswith(side)) == total
    assert (out["family_fp"], out["family_fn"]) == (3, 8)


def test_score_without_a_repo_root_buckets_nothing(monkeypatch, tmp_path):
    ref = _bucketed(monkeypatch, tmp_path)
    assert "families" not in cgr._score("libclang", [("r", ref, None)])


def _family_row(families, lane=None):
    row = {
        **{m: 90.0 for m in cgr.GATED},
        "confident_judged": 1000,
        "ambiguous_precision_pct": None,
        "families": families,
        "family_fp": sum(n for c, n in families.items() if c.startswith("fp:")),
        "family_fn": sum(n for c, n in families.items() if c.startswith("fn:")),
    }
    return {**row, "import_graph": lane} if lane else row


def test_gate_fails_a_grown_or_new_family_at_unchanged_precision_and_recall():
    base = _family_row({"fn:bare-name-call": 50, "fn:chained-call": 50})
    assert cgr.regressions(base, base, "go") == []
    shifted = _family_row({"fn:bare-name-call": 40, "fn:chained-call": 60})
    assert cgr.regressions(shifted, base, "go") == ["go: shape family fn:chained-call 50 -> 60 (60% of the side)"]
    new = _family_row({"fn:bare-name-call": 50, "fn:chained-call": 50, "fp:scoped-call": 4})
    assert cgr.regressions(new, base, "go") == ["go: shape family fp:scoped-call 0 -> 4 (100% of the side)"]
    old = {k: v for k, v in base.items() if not k.startswith("famil")}
    assert cgr.regressions(shifted, old, "go") == []  # a baseline from before the families


def test_a_lanes_families_are_gated_and_rendered_on_their_own():
    base = _family_row({"fn:chained-call": 10}, _family_row({"fn:bare-name-call": 10, "fn:chained-call": 10}))
    grown = _family_row({"fn:chained-call": 10}, _family_row({"fn:bare-name-call": 20}))
    assert cgr.regressions(grown, base, "python") == [
        "python (import_graph): shape family fn:bare-name-call 10 -> 20 (100% of the side)"
    ]
    table = cgr.render(base, "python")
    assert "100% of python FNs are fn:chained-call" in table
    assert "50% of python (import_graph) FNs are fn:bare-name-call" in table


def test_gated_metrics_carry_the_families():
    scored = {**_scored(99.0, 50.0), "families": {"fn:chained-call": 2}, "family_fp": 0, "family_fn": 2}
    m = cgr.gated_metrics(scored)
    assert (m["families"], m["family_fp"], m["family_fn"]) == ({"fn:chained-call": 2}, 0, 2)


def _bucket_errors(row):
    if "families" not in row:
        return ["no families"]
    return [
        f"{side}: families sum to {total}, row says {row.get(f'family_{side}')}"
        for side in ("fp", "fn")
        if (total := sum(n for k, n in row["families"].items() if k.startswith(f"{side}:")))
        != row.get(f"family_{side}")
    ]


@pytest.mark.parametrize("lang", sorted(cgr.BASELINES))
def test_every_committed_baseline_row_and_lane_carries_families(lang):
    baseline = json.loads(cgr.BASELINES[lang].read_text(encoding="utf-8"))
    rows = [baseline, *(baseline[lane] for lane in cgr.lanes(lang))]
    assert [_bucket_errors(row) for row in rows] == [[]] * len(rows)


def test_the_baseline_family_check_can_fail():
    assert _bucket_errors({}) == ["no families"]
    assert _bucket_errors({"families": {"fn:chained-call": 2}, "family_fp": 0, "family_fn": 3}) == [
        "fn: families sum to 2, row says 3"
    ]


def test_pyan_reads_the_files_in_one_order(tmp_path, monkeypatch):
    """pyan3's edges depend on the order of its input files and glob's order is the
    filesystem's, so the adapter sorts them (#11682): one reference graph on every machine."""
    seen: list[str] = []

    class Visitor:
        def __init__(self, files, root):
            seen.extend(files)
            self.uses_edges, self.nodes = {}, {}

    monkeypatch.setitem(sys.modules, "pyan", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "pyan.analyzer", SimpleNamespace(CallGraphVisitor=Visitor))
    paths = [str(tmp_path / n) for n in ("b.py", "c.py", "a.py")]
    for p in paths:
        Path(p).write_text("x = 1\n")
    monkeypatch.setattr(callgraph_refs.glob, "glob", lambda *a, **k: list(paths))
    callgraph_refs.pyan_contract(tmp_path)
    assert seen == sorted(paths)
