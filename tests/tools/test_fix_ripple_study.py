"""fix_ripple_study (#8958): a synthetic repository with known fix commits and a known call graph. No corpus, no galaxyscope run."""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix_ripple_study as frs

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

C0 = "int a(int x) {\n  return b(x) + 1;\n}\n\nint b(int x) {\n  return x;\n}\n\nint c(int x) {\n  return x * 2;\n}\n"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q")
    (r / "m.c").write_text(C0, encoding="utf-8")
    _git(r, "add", "m.c")
    _git(r, "commit", "-q", "-m", "initial import", "--date=2023-01-01T00:00:00")
    # a fix touching a(): def B and orig and D
    (r / "m.c").write_text(C0.replace("b(x) + 1", "b(x) + 2"), encoding="utf-8")
    _git(r, "commit", "-qam", "fix off by one in a", "--date=2023-02-01T00:00:00")
    # a memory fix touching c(): orig and D, NOT B (memory word)
    (r / "m.c").write_text(C0.replace("b(x) + 1", "b(x) + 2").replace("x * 2", "x * 3"), encoding="utf-8")
    _git(r, "commit", "-qam", "fix heap overflow in c", "--date=2023-03-01T00:00:00")
    return r


def test_fix_definitions():
    assert frs.fix_flags("fix off by one") == {"orig": True, "B": True, "D": True}
    assert frs.fix_flags("fix heap overflow") == {"orig": True, "B": False, "D": True}
    assert frs.fix_flags("add feature") == {"orig": False, "B": False, "D": True}


def test_hunk_name_is_c_only():
    assert frs.hunk_name("static int foo(int a)") == "foo"
    assert frs.hunk_name("func (r *T) name(x int)") == "func"  # why Go and Java need their own rule


def test_hunk_names_per_language():
    assert frs.go_hunk_name("func (r *T) name(x int) error {") == "name"
    assert frs.go_hunk_name("func plain(x int) {") == "plain"
    assert frs.go_hunk_name("type Server struct {") is None
    assert frs.java_hunk_name("    public static <T> List<T> of(T a, T b) {") == "of"
    assert frs.java_hunk_name("  @Override protected void run(final int x) throws IOException {") == "run"
    assert frs.java_hunk_name("public class Foo extends Bar {") is None
    assert frs.java_hunk_name("    if (x) {") is None


def _lang_repo(tmp_path: Path, fname: str, v0: str, v1: str) -> Path:
    r = tmp_path / "lr"
    r.mkdir()
    _git(r, "init", "-q")
    (r / fname).write_text(v0, encoding="utf-8")
    _git(r, "add", fname)
    _git(r, "commit", "-q", "-m", "initial import", "--date=2023-01-01T00:00:00")
    (r / fname).write_text(v1, encoding="utf-8")
    _git(r, "commit", "-qam", "fix bug in handler", "--date=2023-02-01T00:00:00")
    return r


def test_go_attribution_uses_the_receiver_free_name(tmp_path: Path):
    v0 = "package p\n\ntype T struct{}\n\nfunc (r *T) Handle(x int) int {\n\ty := x\n\treturn y + 1\n}\n\nfunc other() int {\n\treturn 2\n}\n"
    r = _lang_repo(tmp_path, "m.go", v0, v0.replace("y + 1", "y + 2"))
    assert frs.mine_touches(r, since="2000-01-01", lang="go")["B"] == {("m.go", "Handle"): 1}


def test_java_attribution_names_the_method_not_the_class(tmp_path: Path):
    v0 = "public class A {\n    private int n;\n\n    public int count(int x) {\n        int y = x;\n        return y + 1;\n    }\n}\n"
    r = _lang_repo(tmp_path, "A.java", v0, v0.replace("y + 1", "y + 2"))
    assert frs.mine_touches(r, since="2000-01-01", lang="java")["B"] == {("A.java", "count"): 1}


def test_unknown_lang_is_refused(repo: Path):
    with pytest.raises(SystemExit):
        frs.mine_touches(repo, lang="cobol")


def test_mining_counts_commits_per_function(repo: Path):
    t = frs.mine_touches(repo, since="2000-01-01")
    assert t["B"] == {("m.c", "a"): 1}
    assert t["orig"] == {("m.c", "a"): 1, ("m.c", "c"): 1}
    assert t["D"][("m.c", "a")] == 1 and t["D"][("m.c", "c")] == 1


def _db(path: Path, funcs: list[tuple], edges: list[tuple]) -> Path:
    con = sqlite3.connect(str(path))
    con.execute("CREATE TABLE file_data (id INTEGER PRIMARY KEY, file_path TEXT)")
    con.execute(
        "CREATE TABLE function_data (id INTEGER PRIMARY KEY, file_id INT, func_name TEXT, complexity INT, loc INT)"
    )
    con.execute("CREATE TABLE fcall_data (id INTEGER PRIMARY KEY, src_func_id INT, dst_func_id INT, step TEXT)")
    con.execute("INSERT INTO file_data VALUES (1, '/scan/m.c')")
    con.executemany("INSERT INTO function_data VALUES (?,1,?,?,?)", funcs)
    con.executemany("INSERT INTO fcall_data (src_func_id, dst_func_id, step) VALUES (?,?,?)", edges)
    con.commit()
    con.close()
    return path


def test_graph_counts_and_attribution(repo: Path, tmp_path: Path):
    db = _db(
        tmp_path / "g.db",
        [(1, "a", 2, 3), (2, "b", 1, 3), (3, "c", 1, 3)],
        [(1, 2, "unique"), (1, 2, "unique"), (1, 1, "unique"), (3, 2, "tie"), (3, 2, "file")],
    )
    funcs = frs.attach(frs.load_graph(db, "/scan"), frs.mine_touches(repo, since="2000-01-01"))
    by = {f["name"]: f for f in funcs}
    assert (by["a"]["fan_out"], by["a"]["fan_in"]) == (1, 0)  # duplicate edge once, self-call dropped
    assert (by["b"]["fan_in"], by["c"]["fan_out"]) == (2, 1)  # the `tie` row is not an edge
    assert [by[n]["t_B"] for n in "abc"] == [1, 0, 0]
    assert [by[n]["t_orig"] for n in "abc"] == [1, 0, 1]


def test_ambiguous_names_are_dropped():
    funcs = [{"path": "x.c", "name": "f", "loc": 1, "cx": 1, "fan_in": 0, "fan_out": 0}] * 2
    assert frs.attach([dict(f) for f in funcs], {d: {("x.c", "f"): 3} for d in frs.DEFS}) == []


def test_poisson_fit_matches_observed_total_and_lift_by_hand():
    funcs = [
        {
            "path": "p",
            "name": f"f{i}",
            "loc": 10 * (i + 1),
            "cx": 1 + i,
            "fan_in": 0,
            "fan_out": 9 if i < 2 else 0,
            "t_B": t,
        }
        for i, t in enumerate([2, 3, 1, 0, 1, 1])
    ]
    pred = frs.poisson_predict(funcs, "t_B")
    assert abs(sum(pred) - 8) < 1e-5  # intercept score equation: predicted total == observed total
    per = frs.repo_pairs(funcs, "B")
    obs = sum(o for o, _ in per["orchestrator"])
    assert obs == 5
    assert abs(frs._lift(per["orchestrator"]) - 5 / (pred[0] + pred[1])) < 1e-9


def test_groups():
    g = lambda i, o, name="f": frs.groups({"fan_in": i, "fan_out": o, "name": name})
    assert g(7, 8) == ["orchestrator"]
    assert "orchestrator" not in g(8, 8)
    assert g(1, 20) == ["orchestrator", "consumer"]
    assert g(20, 1) == ["producer"]
    assert g(9, 1, "x_free") == ["lifecycle", "producer"]
    assert g(0, 0) == []


def test_partial_spearman_sign():
    n = 30
    loc = list(range(n))
    x = [float(i % 7) for i in range(n)]
    assert frs.partial_spearman(x, x, loc, loc) > 0.99
    assert frs.partial_spearman(x, [-v for v in x], loc, loc) < -0.99


def test_summary_is_deterministic_and_checkable(tmp_path: Path):
    funcs = [
        {
            "path": "p",
            "name": f"f{i}",
            "loc": 5 + i,
            "cx": 1 + i % 4,
            "fan_in": i % 3,
            "fan_out": 10 if i % 5 == 0 else i % 2,
            "t_orig": i % 3,
            "t_B": i % 2,
            "t_D": i % 4,
        }
        for i in range(60)
    ]
    one = json.dumps(frs.summarize({"r": [dict(f) for f in funcs]}), sort_keys=True)
    two = json.dumps(frs.summarize({"r": [dict(f) for f in funcs]}), sort_keys=True)
    assert one == two  # byte-identical rerun
    res = tmp_path / "res.json"
    res.write_text(one, encoding="utf-8")
    exp = tmp_path / "exp.json"
    exp.write_text(json.dumps({"H3": {"positive_repos": 99, "of": 1, "verdict": "pass"}}), encoding="utf-8")
    assert frs.main(["check", str(res), "--expected", str(exp)]) == 1  # a changed verdict fails loudly
    exp.write_text(json.dumps({"H3": json.loads(one)["verdicts"]["H3"]}), encoding="utf-8")
    assert frs.main(["check", str(res), "--expected", str(exp)]) == 0


def test_drop_noise_is_a_copy_and_reports_what_it_removed(tmp_path: Path):
    src = tmp_path / "src"
    for d in ("lib", "tests", "docs", "vendor/x"):
        (src / d).mkdir(parents=True)
        (src / d / "f.c").write_text("int f(void){return 0;}\n", encoding="utf-8")
    (src / ".git").mkdir()
    removed = frs.drop_noise_copy(src, tmp_path / "copy")
    assert removed == ["docs", "tests", "vendor"]
    assert (tmp_path / "copy" / "lib" / "f.c").exists() and not (tmp_path / "copy" / "tests").exists()
    assert (src / "tests" / "f.c").exists()  # the original is untouched


def _graph(spec: list[tuple], edges: list[tuple[str, str]]) -> list[dict]:
    """`spec` rows are (name, path, loc, fix touches); `edges` join names, once, in either direction."""
    funcs = [
        {"id": i, "name": n, "path": p, "loc": loc, "t_B": t, "nbr": set()} for i, (n, p, loc, t) in enumerate(spec)
    ]
    by = {f["name"]: f for f in funcs}
    for a, b in edges:
        by[a]["nbr"].add(by[b]["id"])
        by[b]["nbr"].add(by[a]["id"])
    return funcs


def _share(funcs: list[dict], a: str, b: str) -> dict:
    at = {f["name"]: i for i, f in enumerate(funcs)}
    return frs._rounded(frs.distance_nulls(funcs, [(at[a], at[b])]))["nulls"]


def test_two_hops_are_undirected_and_three_are_out():
    chain = _graph([(n, "d/m.c", 9, 1) for n in "abcd"], [("a", "b"), ("c", "b"), ("c", "d")])
    assert _share(chain, "a", "b")["repo"]["observed"] == 1.0
    assert _share(chain, "a", "c")["repo"]["observed"] == 1.0  # shared callee b
    assert _share(chain, "a", "d")["repo"]["observed"] == 0.0  # three hops


def test_a_dropped_function_can_be_the_one_in_between():
    funcs = _graph([(n, "d/m.c", 9, 1) for n in "axbz"], [("a", "x"), ("x", "b")])
    kept = [funcs[0], funcs[2], funcs[3]]  # x is ambiguous and dropped by `attach`; its neighbours still name it
    assert frs.distance_nulls(kept, [(0, 1)])["nulls"]["repo"]["observed"] == 1.0


def test_three_nulls_by_hand():
    funcs = _graph(
        [
            ("a", "d/1.c", 9, 1),
            ("b", "d/2.c", 9, 1),
            ("c", "d/3.c", 9, 1),  # called by a; same size
            ("e", "d/4.c", 99, 1),  # called by a; ten times the size
            ("f", "d/5.c", 9, 1),  # no edges; same size
            ("never", "d/6.c", 9, 0),  # called by a but never in a fix: not a candidate
            ("far", "q/7.c", 9, 1),  # another directory: only the repo-wide null sees it
        ],
        [("a", "b"), ("a", "c"), ("a", "e"), ("a", "never")],
    )
    got = _share(funcs, "a", "b")
    # keep a, replace b: of c, e, f, far -> c and e within reach. Keep b, replace a: c and e are two hops from b.
    assert got["repo"] == {"pairs": 1, "observed": 1.0, "null": 0.5, "lift": 2.0}
    # same directory: c, e, f -> 2 of 3 on both sides
    assert got["dir"] == {"pairs": 1, "observed": 1.0, "null": 0.6667, "lift": 1.5}
    # same size too: c, f -> 1 of 2 on both sides
    assert got["dir_size"] == {"pairs": 1, "observed": 1.0, "null": 0.5, "lift": 2.0}


def test_the_replacement_comes_from_the_replaced_members_directory():
    funcs = _graph(
        [("a", "p/1.c", 9, 1), ("b", "q/2.c", 9, 1), ("near", "q/3.c", 9, 1), ("other", "p/4.c", 9, 1)],
        [("a", "b"), ("a", "near")],
    )
    # keep a, replace b from q: near is within reach (1). Keep b, replace a from p: other is not (0).
    assert _share(funcs, "a", "b")["dir"]["null"] == 0.5


def test_a_same_file_pair_draws_from_that_file():
    funcs = _graph(
        [("a", "d/1.c", 9, 1), ("b", "d/1.c", 9, 1), ("same", "d/1.c", 9, 1), ("sibling", "d/2.c", 9, 1)],
        [("a", "b"), ("a", "sibling")],
    )
    got = _share(funcs, "a", "b")["dir"]
    assert (got["observed"], got["null"], got["lift"]) == (1.0, 0.0, None)  # `sibling` is not a candidate


def test_a_pair_without_candidates_leaves_that_null_only():
    funcs = _graph([("a", "p/1.c", 9, 1), ("b", "q/2.c", 9, 1), ("c", "r/3.c", 9, 1)], [("a", "b")])
    got = _share(funcs, "a", "b")
    assert got["repo"]["pairs"] == 1
    assert got["dir"] == got["dir_size"] == {"pairs": 0, "observed": None, "null": None, "lift": None}


@pytest.mark.parametrize(
    ("loc", "matched"),
    [(4, True), (3, False), (19, True), (20, False)],  # b has loc 9: loc + 1 must lie in [5, 20]
)
def test_size_window_edges(loc: int, matched: bool):
    funcs = _graph([("a", "p/1.c", 9, 1), ("b", "q/2.c", 9, 1), ("c", "q/3.c", loc, 1)], [("a", "b")])
    got = _share(funcs, "a", "b")
    assert (got["dir"]["pairs"], got["dir_size"]["pairs"]) == (1, int(matched))


def test_pair_selection():
    funcs = [{"path": "m.c", "name": f"f{i}"} for i in range(14)]
    keys = lambda *n: {("m.c", f"f{i}") for i in n}
    fix, memory = {"orig": True, "B": True, "D": True}, {"orig": True, "B": False, "D": True}
    commits = [
        (fix, keys(1)),  # one function: no pair
        (fix, keys(*range(13))),  # more than MAX_PAIR_FUNCS: skipped
        (memory, keys(1, 2)),  # not a def-B fix
        (fix, keys(1) | {("m.c", "gone"), ("n.c", "f2")}),  # unknown (or dropped as ambiguous) names
        (fix, keys(3, 4)),
        (fix, keys(3, 4)),  # counts once per commit
    ]
    assert frs.co_change_pairs(funcs, commits) == [(3, 4), (3, 4)]
    assert len(frs.co_change_pairs(funcs, [(fix, keys(*range(12)))])) == 66  # the cap itself is kept


@pytest.mark.parametrize(
    ("lifts", "pairs", "want"),
    [
        ([1.5, 1.6, 1.0], [100, 100, 100], (2, 3, "pass")),
        ([1.5, 1.49], [100, 100], (1, 2, "fail")),  # half is not a majority
        ([9.0, 9.0, 1.0], [99, 99, 100], (0, 1, "fail")),  # under MIN_PAIRS: not counted
        ([9.0], [99], (0, 0, "no_data")),
        ([None], [100], (1, 1, "pass")),  # a null share of 0 with pairs observed within reach
    ],
)
def test_h5_verdict(lifts: list, pairs: list[int], want: tuple):
    repos = {
        f"r{i}": {"h5": {"nulls": {"dir": {"pairs": n, "observed": 0.5, "lift": v}}}}
        for i, (v, n) in enumerate(zip(lifts, pairs, strict=True))
    }
    got = frs._h5_verdict(repos, "dir")
    assert (got["repos_ge_1_5"], got["of"], got["verdict"]) == want


def test_a_co_change_reaches_the_summary(repo: Path, tmp_path: Path):
    now = (repo / "m.c").read_text(encoding="utf-8")
    (repo / "m.c").write_text(now.replace("b(x) + 2", "b(x) + 3").replace("return x;", "return -x;"), encoding="utf-8")
    _git(repo, "commit", "-qam", "fix sign in a and b", "--date=2023-04-01T00:00:00")
    db = _db(tmp_path / "g.db", [(1, "a", 2, 3), (2, "b", 1, 3), (3, "c", 1, 3)], [(1, 2, "unique")])
    commits = frs.mine_commits(repo, since="2000-01-01")
    funcs = frs.attach(frs.load_graph(db, "/scan"), frs.touches_of(commits))
    res = frs.summarize({"r": funcs}, {"r": commits})
    assert res["repos"]["r"]["h5"]["pairs"] == 1
    assert res["repos"]["r"]["h5"]["nulls"]["repo"]["pairs"] == 0  # only a and b were fixed: nothing to swap in
    assert (
        res["verdicts"]["H5"]
        == res["verdicts"]["H5_size_matched"]
        == {"repos_ge_1_5": 0, "of": 0, "verdict": "no_data"}
    )
    assert "H5" not in frs.summarize({"r": funcs})["verdicts"]


def test_scan_row_order_does_not_change_the_results(tmp_path: Path):
    rows = [(i, f"f{i}", 1 + i % 4, 5 + i) for i in range(1, 41)]
    edges = [(i, j, "unique") for i in range(1, 6) for j in range(10, 20)]
    touches = {d: {("m.c", f"f{i}"): i % 3 for i in range(1, 41)} for d in frs.DEFS}
    # the same graph, its rows written in the opposite order under different ids
    shuffled = [(100 - i, n, cx, loc) for i, n, cx, loc in reversed(rows)]
    moved = [(100 - a, 100 - b, step) for a, b, step in reversed(edges)]
    out = [
        json.dumps(frs.summarize({"r": frs.attach(frs.load_graph(_db(tmp_path / n, f, e), "/scan"), touches)}))
        for n, f, e in (("one.db", rows, edges), ("two.db", shuffled, moved))
    ]
    assert out[0] == out[1]


def _cell(lift: float, lo: float, hi: float) -> dict:
    return {"n": 9, "lift": lift, "ci": [lo, hi]}


def _verdicts(h3: float = 0.0, **pooled: dict) -> dict:
    repo = {"lift": {"B": {}}, "h3_partial_spearman": h3}
    return frs.verdicts({"repos": {"r": repo}, "pooled": {"B": pooled}})


def test_verdicts_are_decided_before_rounding():
    assert _verdicts(h3=0.004)["H3"]["verdict"] == "pass"  # rounds to 0.0
    assert _verdicts(orchestrator=_cell(1.2, 1.004, 1.4))["H1"]["pooled"] == "pass"  # CI low rounds to 1.0
    repos = {"r": {"h5": {"nulls": {"dir": {"pairs": 100, "observed": 0.6, "lift": 1.496}}}}}
    assert frs._h5_verdict(repos, "dir")["verdict"] == "fail"  # rounds to 1.5
    assert frs._rounded({"h3_partial_spearman": 0.004, "ci": [1.004, 1.4], "null": 0.123456, "n": 3}) == {
        "h3_partial_spearman": 0.0,
        "ci": [1.0, 1.4],
        "null": 0.1235,
        "n": 3,
    }


@pytest.mark.parametrize(
    ("consumer", "producer", "want"),
    [
        (_cell(1.1, 1.05, 1.2), _cell(0.8, 0.7, 0.9), "pass"),  # either side of 1
        (_cell(1.5, 1.4, 1.6), _cell(1.2, 1.1, 1.3), "pass"),  # both above 1, CIs apart
        (_cell(1.1, 1.05, 1.2), _cell(1.0, 0.9, 1.1), "fail"),  # overlap, producer not below 1
        (_cell(0.7, 0.6, 0.8), _cell(1.4, 1.3, 1.5), "fail"),  # apart, the wrong way round
    ],
)
def test_h4_either_clause_of_the_preregistered_rule(consumer: dict, producer: dict, want: str):
    assert _verdicts(consumer=consumer, producer=producer)["H4"]["pooled"] == want


def test_scan_runs_this_checkouts_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    seen: dict = {}

    def fake_run(cmd, check, env):
        seen.update(cmd=cmd, env=env)
        (tmp_path / "x_galaxy_master.db").write_text("", encoding="utf-8")

    monkeypatch.setenv("PYTHONPATH", "/other/checkout")
    monkeypatch.delenv("GITGALAXY_DISABLE_GIT_HISTORY", raising=False)
    monkeypatch.setattr(frs.subprocess, "run", fake_run)
    frs.scan(tmp_path / "repo", tmp_path)
    assert seen["cmd"][1] == "-P"
    assert seen["env"]["PYTHONPATH"].split(os.pathsep) == [str(frs.REPO_ROOT), "/other/checkout"]
    assert seen["env"]["GITGALAXY_DISABLE_GIT_HISTORY"] == "1"
    assert os.environ["PYTHONPATH"] == "/other/checkout" and "GITGALAXY_DISABLE_GIT_HISTORY" not in os.environ


def test_drop_noise_keeps_a_link_as_a_link(tmp_path: Path):
    (tmp_path / "outside.c").write_text("int g(void){return 0;}\n", encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    try:
        (src / "out.c").symlink_to(tmp_path / "outside.c")
        (src / "broken.c").symlink_to(tmp_path / "gone.c")
    except OSError:
        pytest.skip("symlinks not available")
    frs.drop_noise_copy(src, tmp_path / "copy")
    assert (tmp_path / "copy" / "out.c").is_symlink() and (tmp_path / "copy" / "broken.c").is_symlink()


def test_the_fresh_set_is_pinned_and_licence_checked():
    manifest = json.loads((frs.REPO_ROOT / "docs" / "research" / "fix_ripple_manifest.json").read_text("utf-8"))
    fresh = [r for r in manifest["repos"] if r["set"] == "fresh"]
    assert sorted(r["name"] for r in fresh) == ["git", "haproxy", "libgit2", "libuv"]
    for r in fresh:
        assert re.fullmatch(r"[0-9a-f]{40}", r["sha"] or ""), r["name"]
        assert r["license"], r["name"]


def test_a_shallow_clone_is_refused(repo: Path, tmp_path: Path):
    frs.refuse_shallow("r", repo)
    (repo / "m.c").write_text("int g(void){return 1;}\n", encoding="utf-8")
    _git(repo, "add", "m.c")
    _git(repo, "commit", "-q", "-m", "second")
    _git(tmp_path, "clone", "-q", "--depth", "1", repo.as_uri(), "shallow")
    with pytest.raises(SystemExit, match="shallow"):
        frs.refuse_shallow("r", tmp_path / "shallow")
