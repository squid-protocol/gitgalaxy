"""#3641: the graph comparison ledger -- import disagreement causes, and the shared ledger
plumbing (a symbol type's merge never stales the other's shapes; verdicts move the
validated numbers only as the credit geometry says)."""

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import accuracy_audit_plan as aap
import graph_accuracy_plan as gap
import graph_ledger as gl
import import_graph_accuracy as iga

# The scala truth side parses with tree-sitter; the full-suite job does not install it.
needs_ts = pytest.mark.skipif(
    importlib.util.find_spec("tree_sitter_language_pack") is None, reason="tree-sitter-language-pack not installed"
)


def test_import_cause_layers():
    union = {"src/a/foo.py", "src/b/bar.py"}
    assert iga.import_cause("fn", {"x/a.h", "y/a.h"}, union, [], True) == "fn:truth-names-several-files"
    assert iga.import_cause("fn", {"src/a/foo.py"}, union, ["..a.foo"], True) == "fn:token-unresolved"
    assert (
        iga.import_cause("fn", {"m/com/x/meta/util.kt"}, union, ["com.x.meta.isPrimary"], True)
        == "fn:declaration-unresolved"
    )
    assert iga.import_cause("fn", {"src/a/foo.py"}, union, ["other"], True) == "fn:capture-missed"
    assert iga.import_cause("fn", {"src/a/foo.py"}, union, [], False) == "fn:capture-none-in-file"
    assert iga.import_cause("fp", {"lib/foo.py"}, set(), [], True) == "fp:truth-sees-no-import-in-file"
    assert iga.import_cause("fp", {"lib/foo.py"}, union, [], True) == "fp:same-name-other-path"
    assert iga.import_cause("fp", {"tests/test_zed.py"}, union, [], True) == "fp:target-is-test-file"
    assert iga.import_cause("fp", {"lib/zed.py"}, union, [], True) == "fp:target-not-imported"


def _results(cause, count):
    return {
        "go": {
            "tp": 90,
            "fp": 10,
            "fn": 10,
            "precision_pct": 90.0,
            "recall_pct": 90.0,
            "top_causes": [{"cause": cause, "count": count, "examples": []}],
        }
    }


def test_verdicts_move_validated_numbers_by_the_credit_geometry(tmp_path):
    ledger = tmp_path / "ledger.json"
    counts = ("tp", "fp", "tp", "fn")
    fp = _results("fp:x", 10)
    gl.merge(fp, "call", ledger)
    assert gl.validated(fp, "call", counts, ledger)["go"]["precision_pct"] == 90.0  # open: as raw

    data = __import__("tri_comparison_ledger").load_ledger(ledger)
    (key,) = data["entries"]
    data["entries"][key].update(status="validated", credit_tools=["gitgalaxy"])
    __import__("tri_comparison_ledger").save_ledger(data, ledger)
    v = gl.validated(fp, "call", counts, ledger)["go"]
    assert v["precision_pct"] == 100.0 and v["open_shapes"] == 0  # GitGalaxy was right

    fn = _results("fn:y", 10)
    gl.merge(fn, "call", ledger)
    data = __import__("tri_comparison_ledger").load_ledger(ledger)
    data["entries"]["go/call/y/agree[tree_sitter]_vs[gitgalaxy]"].update(status="validated", credit_tools=[])
    __import__("tri_comparison_ledger").save_ledger(data, ledger)
    assert gl.validated(fn, "call", counts, ledger)["go"]["recall_pct"] == 100.0  # tree-sitter was wrong


def test_merging_one_symbol_type_never_stales_the_other(tmp_path):
    ledger = tmp_path / "ledger.json"
    gl.merge(_results("fp:x", 1), "call", ledger)
    gl.merge(_results("fn:z", 1), "import", ledger)
    entries = __import__("tri_comparison_ledger").load_ledger(ledger)["entries"]
    assert all(e["still_reproduces"] for e in entries.values())
    assert {e["symbol_type"] for e in entries.values()} == {"call", "import"}


def _lang_fams(lang, fams):
    return {lang: {"tp": 1, "fp": 1, "fn": 1, "top_causes": [], "top_families": fams}}


def test_merge_writes_each_language_families_beside_entries(tmp_path):
    """#3641 slice 2: the families block is {symbol_type: {lang: {family: count}}}; the other symbol
    type and an unmeasured language keep theirs, a bucketed language with no disagreement gets {}."""
    tl = __import__("tri_comparison_ledger")
    ledger = tmp_path / "ledger.json"
    gl.merge(_lang_fams("go", [{"cause": "fp:a", "count": 4}, {"cause": "fn:b", "count": 2}]), "call", ledger)
    gl.merge(_lang_fams("go", [{"cause": "fn:c", "count": 7}]), "import", ledger)
    gl.merge(_lang_fams("rust", []), "call", ledger)
    fams = tl.load_ledger(ledger)["families"]
    assert fams == {"call": {"go": {"fp:a": 4, "fn:b": 2}, "rust": {}}, "import": {"go": {"fn:c": 7}}}
    gl.merge(_lang_fams("go", [{"cause": "fp:a", "count": 1}]), "call", ledger)
    assert tl.load_ledger(ledger)["families"]["call"] == {"go": {"fp:a": 1}, "rust": {}}


def test_merge_accepts_a_ledger_written_before_families(tmp_path):
    tl = __import__("tri_comparison_ledger")
    ledger = tmp_path / "ledger.json"
    tl.save_ledger({"entries": {}}, ledger)
    gl.merge(_lang_fams("go", [{"cause": "fp:a", "count": 1}]), "call", ledger)
    assert tl.load_ledger(ledger)["families"] == {"call": {"go": {"fp:a": 1}}}


def test_committed_ledger_families_match_the_committed_baselines():
    """The ledger's families are the baselines' `families`, per language and symbol type, so a
    regenerated baseline without a ledger refresh (or the reverse) is caught here."""
    import json

    tl = __import__("tri_comparison_ledger")
    fams = tl.load_ledger(gl.LEDGER).get("families", {})
    tests_dir = gl.REPO_ROOT / "tests"
    for symbol_type, name in (
        ("call", "call_graph_accuracy_baseline.json"),
        ("import", "import_graph_accuracy_baseline.json"),
    ):
        base = json.loads((tests_dir / name).read_text())
        want = {lang: r["families"] for lang, r in base.items() if "families" in r}
        got = fams.get(symbol_type, {})
        assert all(k.startswith(("fp:", "fn:")) for f in got.values() for k in f)
        assert {k: got.get(k) for k in want} == want


@needs_ts
def test_scala_import_is_not_a_declaration(tmp_path):
    """#3641: `import cats.data.OneAnd` in io.circe declared nothing named `cats`; indexing it
    as a declaration resolved every external `cats.*` import to every importing file."""
    (tmp_path / "A.scala").write_text("package io.circe\nimport cats.data.OneAnd\nobject A\n")
    (tmp_path / "B.scala").write_text("package io.circe\nimport cats.data.OneAnd\nobject B\n")
    group = iga.Group({"A.scala": "scala", "B.scala": "scala"}, tmp_path)
    assert iga.scala_imports((tmp_path / "A.scala").read_bytes(), "A.scala", group) == [set()]


@needs_ts
def test_scala_package_wildcard_is_its_package_object_only(tmp_path):
    """Import contract C7: a whole-package wildcard is an edge to the package object, or none."""
    (tmp_path / "package.scala").write_text("package io\npackage object circe\n")
    (tmp_path / "Json.scala").write_text("package io.circe\nclass Json\n")
    (tmp_path / "Use.scala").write_text("package app\nimport io.circe._\nimport other.pkg._\n")
    files = {f: "scala" for f in ("package.scala", "Json.scala", "Use.scala")}
    group = iga.Group(files, tmp_path)
    got = iga.scala_imports((tmp_path / "Use.scala").read_bytes(), "Use.scala", group)
    assert got == [{"package.scala"}, set()]


@needs_ts
def test_scala_member_imports_never_cut_into_the_package(tmp_path):
    """#3641: `munit.FunSuite` (retried under io.circe) and `io.circe.optics.JsonPath` (optics not
    in the repo) are not the io.circe package object; `io.circe.syntax.EncoderOps` is syntax's."""
    (tmp_path / "circe.scala").write_text("package io\npackage object circe\n")
    (tmp_path / "syntax.scala").write_text("package io.circe\npackage object syntax\n")
    src = b"package io.circe.bench\nimport munit.FunSuite\nimport io.circe.optics.JsonPath\nimport io.circe.syntax.EncoderOps\n"
    (tmp_path / "Use.scala").write_bytes(src)
    files = {f: "scala" for f in ("circe.scala", "syntax.scala", "Use.scala")}
    group = iga.Group(files, tmp_path)
    assert iga.scala_imports(src, "Use.scala", group) == [set(), set(), {"syntax.scala"}]


@needs_ts
def test_scala_packaging_block_and_scala3_package_file_are_indexed(tmp_path):
    """#3799, circe: `package examples { case class Wub }` after `package object examples`
    declares Wub in package io.circe.tests.examples (it was appended to the FILE's package and
    its body never indexed); a Scala 3 package.scala of top-level defs is its package's own
    file (import contract C7), as a package object is."""
    (tmp_path / "package.scala").write_text(
        "package io.circe.tests\npackage object examples { val glossary = 1 }\npackage examples {\n  case class Wub(x: Long)\n}\n"
    )
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "package.scala").write_text("package io.circe.derivation\ninline def summonLabels: Int = 1\n")
    src = b"package io.circe\nimport io.circe.tests.examples.{ Wub, glossary }\nimport io.circe.derivation.*\n"
    (tmp_path / "Use.scala").write_bytes(src)
    files = {f: "scala" for f in ("package.scala", "d/package.scala", "Use.scala")}
    group = iga.Group(files, tmp_path)
    assert iga.scala_imports(src, "Use.scala", group) == [{"package.scala"}, {"package.scala"}, {"d/package.scala"}]


@needs_ts
def test_scala_self_import_nested_wildcard_and_backquotes(tmp_path):
    """#3799: `import Suite._` beside `object Suite` names the importer's own declaration, never
    its build variant's copy (C8); a wildcard over a NESTED object is its owner's file; a
    backquoted segment is the plain name."""
    for variant in ("scala-0", "scala-2"):
        (tmp_path / variant).mkdir()
        (tmp_path / variant / "Suite.scala").write_text("package io.circe\nobject Suite\nclass Suite\n")
    (tmp_path / "Error.scala").write_text("package io.circe\nobject DecodingFailure { object Reason }\n")
    (tmp_path / "Exported.scala").write_text("package io.circe.`export`\nclass Exported\n")
    src = b"package io.circe\nimport Suite._\nimport io.circe.DecodingFailure.Reason._\nimport io.circe.`export`.Exported\n"
    (tmp_path / "scala-0" / "Suite.scala").write_bytes(src + b"object Suite\n")
    files = {f: "scala" for f in ("scala-0/Suite.scala", "scala-2/Suite.scala", "Error.scala", "Exported.scala")}
    group = iga.Group(files, tmp_path)
    got = iga.scala_imports(src + b"object Suite\n", "scala-0/Suite.scala", group)
    assert got == [set(), {"Error.scala"}, {"Exported.scala"}]


def test_a_captured_member_or_package_token_is_not_a_capture_miss():
    """#3799: `io.circe.DecodingFailure.Reason.X` (owner in io/circe/Error.scala) and
    `io.circe.jawn` (its own file io/circe/jawn/package.scala) were captured, not missed."""
    union = {"m/io/circe/Error.scala"}
    token = ["io.circe.DecodingFailure.Reason.WrongTypeExpectation"]
    assert iga.import_cause("fn", {"m/io/circe/Error.scala"}, union, token, True) == "fn:declaration-unresolved"
    pkg = {"m/io/circe/jawn/package.scala"}
    assert iga.import_cause("fn", pkg, union, ["io.circe.jawn"], True) == "fn:declaration-unresolved"
    # a lower-case segment is a package, not an owner to cut away
    assert iga.import_cause("fn", {"m/io/x.scala"}, union, ["io.circe.jawn.decode"], True) == "fn:capture-missed"


def test_a_stale_ledger_count_larger_than_the_baseline_side_raises(tmp_path):
    """#9616: validated shapes may not move more false positives than the baseline holds."""
    import json

    results = {"xx": {"tp": 10, "fp": 2, "fn": 0, "top_causes": [{"cause": "fp:c", "count": 50, "examples": []}]}}
    (g,) = gl.shape_groups(results, "call")["xx"]
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"entries": {g.shape_key: {"status": "validated", "credit_tools": ["gitgalaxy"]}}}))
    with pytest.raises(ValueError, match="stale"):
        gl.validated(results, "call", ("tp", "fp", "tp", "fn"), path)


def test_render_families_shares():
    r = _results("fp:x", 10)
    r["go"]["top_families"] = [
        {"cause": "fp:callback-attribution", "count": 5},
        {"cause": "fn:bare-name-call", "count": 10},
    ]
    out = gl.render_families(r, ("tp", "fp", "tp", "fn"))
    assert "fp:callback-attribution: 5 (50%)" in out
    assert "fn:bare-name-call: 10 (100%)" in out
    assert gl.render_families({"go": {"fp": 1, "fn": 1}}, ("tp", "fp", "tp", "fn")) == ""


def test_render_headlines_names_the_top_family_per_side():
    counts = ("tp", "fp", "tp", "fn")
    r = {
        "javascript": {
            "fp": 10,
            "fn": 4,
            "top_families": [
                {"cause": "fp:callback-attribution", "count": 6},
                {"cause": "fn:bare-name-call", "count": 1},
                {"cause": "fp:not-a-call-in-ts", "count": 4},
            ],
        },
        "go": {"fp": 0, "fn": 0, "top_families": [{"cause": "fp:x", "count": 0}]},  # zero totals: no line
        "rust": {"fp": 3, "fn": 3},  # no families: no line
    }
    assert gl.render_headlines(r, counts) == [
        "60% of javascript FPs are fp:callback-attribution",
        "25% of javascript FNs are fn:bare-name-call",
    ]
    assert gl.render_families(r, counts).startswith("60% of javascript FPs")
    assert gl.render_headlines({}, counts) == []


_C = ("tp", "fp", "tp", "fn")


def _fam(*pairs):
    return {"top_families": [{"cause": c, "count": n} for c, n in pairs]}


def test_family_baseline_round_trips_and_skips_unbucketed():
    r = {"go": {"fp": 10, **_fam(("fp:a", 6), ("fn:b", 2))}, "rust": {"fp": 1}}
    base = gl.family_baseline(r)
    assert base == {"go": {"fp:a": 6, "fn:b": 2}}
    assert gl.family_baseline({"zig": {"top_families": []}}) == {"zig": {}}  # clean today: a new family is caught
    row = {"go": {"fp": 10, "fn": 4, "families": base["go"]}}
    assert gl.family_regressions(row, row, _C, 0.5) == []


def test_family_gate_fails_on_growth_past_tolerance_both_sides():
    base = {"js": {"fp": 100, "fn": 100, "families": {"fp:callback": 50, "fn:bare": 10}}}
    cur = {"js": {"fp": 108, "fn": 20, "families": {"fp:callback": 54, "fn:bare": 15, "fn:new-shape": 4}}}
    out = gl.family_regressions(cur, base, _C, 0.5)
    assert out == [
        "js: shape family fn:bare 10 -> 15 (75% of the side)",
        "js: shape family fn:new-shape 0 -> 4 (20% of the side)",
        "js: shape family fp:callback 50 -> 54 (50% of the side)",
    ]


@pytest.mark.parametrize("prefix", ["fp", "fn"])
@pytest.mark.parametrize(
    ("was_total", "now_total", "was", "now", "share"),
    [
        (10, 40, 5, 30, " (75% of the side)"),  # the side grew: 30 of the baseline's 10 would read 300%
        (100, 20, 5, 15, " (75% of the side)"),  # the side shrank while one family grew
        (0, 8, 0, 8, " (100% of the side)"),  # the side was empty in the baseline
        (10, 0, 0, 8, ""),  # no current total: no share, no division by zero
        (10, None, 0, 8, ""),  # the row carries no total at all
        (0, 0, 0, 8, ""),
    ],
)
def test_family_gate_share_is_of_the_current_side(prefix, was_total, now_total, was, now, share):
    cause = f"{prefix}:a"
    cur = {"families": {cause: now}}
    if now_total is not None:
        cur[prefix] = now_total
    base = {"js": {prefix: was_total, "families": {cause: was}}}
    assert gl.family_regressions({"js": cur}, base, _C, 0.5) == [f"js: shape family {cause} {was} -> {now}{share}"]


def test_family_gate_allowance_follows_the_baseline_side():
    base = {"c": {"fp": 4000, "fn": 0, "families": {"fp:a": 100}}}
    assert gl.family_regressions({"c": {"fp": 115, "families": {"fp:a": 115}}}, base, _C, 0.5) == []  # inside +20
    small = {"c": {"fp": 100, "fn": 0, "families": {"fp:a": 100}}}
    assert gl.family_regressions({"c": {"fp": 4000, "families": {"fp:a": 115}}}, small, _C, 0.5) != []


def test_family_gate_allows_noise_shrinkage_and_legacy_baselines():
    base = {"js": {"fp": 100, "fn": 0, "families": {"fp:a": 10}}, "go": {"fp": 5, "fn": 5}}
    cur = {"js": {"families": {"fp:a": 13, "fp:b": 3}}, "go": {"families": {"fp:x": 99}}}
    assert gl.family_regressions(cur, base, _C, 0.5) == []  # +3 is inside the floor; go has no baseline families
    assert gl.family_regressions({"js": {"families": {"fp:a": 2}}}, base, _C, 0.5) == []
    clean = {"zig": {"fp": 0, "fn": 0, "families": {}}}
    assert gl.family_regressions({"zig": {"families": {"fp:a": 4}}}, clean, _C, 0.5) != []
    assert gl.family_regressions({}, base, _C, 0.5) == []  # a language no longer measured is the P/R gate's call
    # a large side scales the allowance past the floor
    big = {"c": {"fp": 4000, "fn": 0, "families": {"fp:a": 100}}}
    assert gl.family_regressions({"c": {"families": {"fp:a": 115}}}, big, _C, 0.5) == []
    assert gl.family_regressions({"c": {"families": {"fp:a": 125}}}, big, _C, 0.5) != []


def test_both_tools_gate_families_through_regressions():
    import call_graph_accuracy as cga

    base = {
        "js": {
            "matched_functions": 1,
            "precision_pct": 90.0,
            "recall_pct": 90.0,
            "fp": 50,
            "fn": 5,
            "families": {"fp:a": 10},
        }
    }
    cur = {"js": {"precision_pct": 90.0, "recall_pct": 90.0, "families": {"fp:a": 20}}}
    assert any("fp:a 10 -> 20" in m for m in cga.regressions(cur, base))
    ibase = {
        "js": {
            "imports": 999,
            "engine_edges": 999,
            "precision_pct": 90.0,
            "recall_pct": 90.0,
            "fp": 50,
            "fn": 5,
            "families": {"fp:a": 10},
        }
    }
    assert any("fp:a 10 -> 20" in m for m in iga.regressions(cur, ibase))


REPO = Path(__file__).resolve().parents[2]


def rows_without_families(baseline):
    """Languages whose baseline row has disagreements but no shape `families` (the gate skips them)."""
    return sorted(
        lang
        for lang, r in baseline.items()
        if isinstance(r, dict) and int(r.get("fp", 0)) + int(r.get("fn", 0)) > 0 and not r.get("families")
    )


def test_a_row_with_disagreements_and_no_families_is_flagged():
    assert rows_without_families(
        {"a": {"fp": 1, "fn": 0}, "b": {"fp": 0, "fn": 0}, "c": {"fp": 1, "families": {"fp:x": 1}}}
    ) == ["a"]


@pytest.mark.parametrize("name", ["call_graph_accuracy_baseline.json", "import_graph_accuracy_baseline.json"])
def test_every_baseline_row_is_family_gated(name):
    import json

    base = json.loads((REPO / "tests" / name).read_text())
    assert rows_without_families(base) == []
    for lang, r in base.items():
        if r.get("families"):
            assert sum(r["families"].values()) == r["fp"] + r["fn"], lang


# -- #10127: every module a graph audit's gate imports starts that audit

# The tools each audit's --ci gates run.
GRAPH_ROOTS = ("import_graph_accuracy", "call_graph_resolution", "span_anchor_audit")
CALL_ROOTS = ("call_graph_accuracy",)
# Import edges no --ci gate of these audits executes (the last one is a known gap), each with its reason.
NOT_GATED = {
    ("graph_ledger", "tri_comparison_ledger"): "--ledger / --buckets only, never --ci",
    ("graph_ledger", "tri_comparison_reconcile"): "--ledger / --buckets only, never --ci",
    ("call_graph_resolution", "mainframe_corpus"): "the `cobol` mode, which has no CI gate",
    ("call_graph_resolution", "cobol_answer_key"): "the `cobol` mode, which has no CI gate",
    ("tree_sitter_accuracy_audit", "chart_scale"): "--chart only, never --ci",
    ("callgraph_refs", "import_graph_accuracy"): "open gap: the call gates read its corpus manifest helpers",
}


def _tool_imports(module):
    """The sibling tests/tools modules `module` imports, at module top or inside a function."""
    tree = ast.parse((TOOLS / f"{module}.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return {n for n in names if (TOOLS / f"{n}.py").is_file()}


def _gated_closure(roots):
    seen, todo = set(roots), list(roots)
    while todo:
        module = todo.pop()
        for name in _tool_imports(module) - seen:
            if (module, name) not in NOT_GATED:
                seen.add(name)
                todo.append(name)
    return sorted(f"{gap.T}{m}.py" for m in seen)


def test_every_module_a_graph_accuracy_gate_imports_is_filtered_and_planned():
    paths, corpus = gap._workflow_paths(), gap.corpus_languages()
    files = _gated_closure(GRAPH_ROOTS)
    assert f"{gap.T}graph_ledger.py" in files
    assert [f for f in files if not gap._glob(f, paths)] == []
    assert [f for f in files if not gap.gates_for(f, corpus)] == []


def test_every_module_the_call_graph_audit_imports_is_filtered_and_planned():
    paths = aap.workflow_paths(aap.CALL)
    files = _gated_closure(CALL_ROOTS)
    assert f"{gap.T}graph_ledger.py" in files
    assert [f for f in files if not gap._glob(f, paths)] == []
    skipped = [
        f for f in files if not aap.plan([f], "pull_request", aap.CALL, lambda _: [], baseline=frozenset())["run"]
    ]
    assert skipped == []


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        ("graph_ledger", {gap.IMPORT, *gap.CALL}),
        ("launcher_exe", set(gap.CALL)),
        ("maven_exe", {"call-java", "call-rust", "call-csharp", "call-kotlin"}),
    ],
)
def test_a_shared_gate_helper_selects_exactly_its_gates(module, expected):
    assert set(gap.plan([f"{gap.T}{module}.py"], "pull_request")["gates"]) == expected


@pytest.mark.parametrize(("importer", "imported"), sorted(NOT_GATED))
def test_an_exempt_import_edge_still_exists(importer, imported):
    assert imported in _tool_imports(importer)
