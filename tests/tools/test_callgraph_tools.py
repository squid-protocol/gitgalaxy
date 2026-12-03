"""The call-graph comparison tooling (epic #3772): the reference-adapter contract
and its cache (#3773), triage (#3774), the one-command check (#3775) and the
single-link explainer (#3776).

The end-to-end tests scan a tiny git repo with THIS checkout's engine and score
it against a registered fake reference, so they need neither node nor pyan3."""

import dataclasses
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import call_graph_resolution as cgr
import callgraph_check
import callgraph_refs
import clang_callgraph
import callgraph_triage
import explain_call

MAIN_TS = (
    "export function helper(x: number) {\n"  # 1
    "  return x;\n"
    "}\n"
    "export function fmt(n: number) {\n"  # 4
    "  return String(n);\n"
    "}\n"
    "export function run() {\n"  # 7
    "  helper(1);\n"  # 8
    '  const s = "${fmt(2)}";\n'  # 9: a call only spelled inside a plain string (#8161: template holes are scanned)
    "  return s;\n"
    "}\n"
)


def _git_repo(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (root / name).write_text(text)
    for cmd in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "c"],
    ):
        subprocess.run(["git", "-C", str(root), *cmd], check=True)
    return root


def _fake_ref(contract: dict, adapter: Path, calls: list) -> callgraph_refs.Reference:
    def build(_repo):
        calls.append(1)
        return dict(contract)

    return callgraph_refs.Reference(
        lang="typescript",
        tool="fake",
        version="1.0",
        corpus="import_graph",
        build=build,
        installed=lambda: "1.0",
        adapter_files=(adapter,),
        reports_external=True,
        install_hint="n/a",
    )


CONTRACT = {
    "defs": [["main.ts", "helper", 1], ["main.ts", "fmt", 4], ["main.ts", "run", 7]],
    "edges": [[["main.ts", "run", 7], ["main.ts", "helper", 1], 8], [["main.ts", "run", 7], ["main.ts", "fmt", 4], 9]],
    "external": [],
}


# ----------------------------------------------------------------------------- contract + cache (#3773)


def test_load_contract_reads_optional_call_sites_and_external():
    g = callgraph_refs.load_contract(
        {
            "defs": [["a.ts", "f", 1], ["a.ts", "g", 5]],
            "edges": [[["a.ts", "f", 1], ["a.ts", "g", 5], 3], [["a.ts", "g", 5], ["a.ts", "f", 1]]],
            "external": [[["a.ts", "f", 1], "trim"]],
        }
    )
    assert g.defs[("a.ts", "f")] == [1]
    assert (("a.ts", "f", 1), ("a.ts", "g", 5)) in g.edges
    assert g.by_name[(("a.ts", "f", 1), "g")] == {("a.ts", "g", 5)}
    assert g.sites == {(("a.ts", "f", 1), ("a.ts", "g", 5)): [3]}  # the second edge has no site
    assert g.external == {(("a.ts", "f", 1), "trim")}


def test_reference_graph_is_cached_and_rebuilt_when_the_adapter_changes(tmp_path, monkeypatch):
    repo = _git_repo(tmp_path / "repo", {"main.ts": MAIN_TS})
    adapter = tmp_path / "adapter.js"
    adapter.write_text("v1")
    calls: list = []
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", _fake_ref(CONTRACT, adapter, calls))

    raw, cached = callgraph_refs.reference_contract("typescript", repo)
    assert (cached, len(calls), raw["version"], raw["tool"]) == (False, 1, "1.0", "fake")
    _, cached = callgraph_refs.reference_contract("typescript", repo)
    assert (cached, len(calls)) == (True, 1)  # served from the cache, not rebuilt
    adapter.write_text("v2")  # an adapter edit invalidates its cache
    _, cached = callgraph_refs.reference_contract("typescript", repo)
    assert (cached, len(calls)) == (False, 2)
    _, cached = callgraph_refs.reference_contract("typescript", repo, use_cache=False)
    assert (cached, len(calls)) == (False, 3)


def test_content_id_is_the_git_tree_for_a_clean_checkout_and_a_file_hash_otherwise(tmp_path):
    repo = _git_repo(tmp_path / "repo", {"main.ts": MAIN_TS})
    tree = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD:"], capture_output=True, text=True).stdout
    assert callgraph_refs.content_id(repo) == f"git-{tree.strip()}"
    (repo / "main.ts").write_text(MAIN_TS + "// edited\n")  # dirty: git's tree no longer says what is there
    assert callgraph_refs.content_id(repo).startswith("files-")


def test_an_import_graph_only_repo_is_not_in_the_call_graph_corpus(tmp_path, monkeypatch):
    import import_graph_accuracy as iga

    entries = [
        {"repo": "a/kept", "commit": "0", "language": "go"},
        {"repo": "b/import-only", "commit": "0", "language": "go", "callgraph": False},
    ]
    for e in entries:
        (iga.repo_dir(tmp_path, e) / ".git").mkdir(parents=True)
    monkeypatch.setattr(iga, "CORPUS", tmp_path)
    monkeypatch.setattr(iga, "load_manifest", lambda: entries)
    assert [name for name, _ in callgraph_refs.corpus_repos("go")] == ["a/kept"]


def test_a_vendored_prefix_drops_every_def_edge_and_external_call_touching_it():
    """#8161: fmt's bundled `test/gtest/` is scored as vendored -- the reference still parses it, the gate does not."""
    g = callgraph_refs.load_contract(
        {
            "defs": [["test/a.cc", "t", 1], ["test/gtest/g.cc", "Run", 1], ["src/f.cc", "f", 1]],
            "edges": [
                [["test/a.cc", "t", 1], ["src/f.cc", "f", 1], 2],
                [["test/a.cc", "t", 1], ["test/gtest/g.cc", "Run", 1], 3],
                [["test/gtest/g.cc", "Run", 1], ["src/f.cc", "f", 1], 4],
            ],
            "external": [[["test/gtest/g.cc", "Run", 1], "printf"], [["test/a.cc", "t", 1], "puts"]],
        }
    )
    s = callgraph_refs.scope_vendored(g, ("test/gtest/",))
    assert set(s.defs) == {("test/a.cc", "t"), ("src/f.cc", "f")}
    assert s.edges == {(("test/a.cc", "t", 1), ("src/f.cc", "f", 1))}
    assert dict(s.by_name) == {(("test/a.cc", "t", 1), "f"): {("src/f.cc", "f", 1)}}
    assert s.external == {(("test/a.cc", "t", 1), "puts")}
    assert s.sites == {(("test/a.cc", "t", 1), ("src/f.cc", "f", 1)): [2]}
    # a prefix is a directory: `test/gtestx/` is not under `test/gtest/`
    assert (s.is_vendored("test/gtest/g.cc"), s.is_vendored("test/gtestx/g.cc"), s.is_vendored(None)) == (
        True,
        False,
        False,
    )
    assert callgraph_refs.scope_vendored(g, ()) is g


def test_reference_graph_reads_the_corpus_entrys_vendored_dirs(tmp_path, monkeypatch):
    import import_graph_accuracy as iga

    entry = {"repo": "o/r", "commit": "0", "language": "typescript", "callgraph_vendored": ["vendor_copy"]}
    repo = _git_repo(iga.repo_dir(tmp_path, entry), {"main.ts": MAIN_TS})
    monkeypatch.setattr(iga, "CORPUS", tmp_path)
    monkeypatch.setattr(iga, "load_manifest", lambda: [entry])
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    contract = {
        "defs": [*CONTRACT["defs"], ["vendor_copy/x.ts", "x", 1]],
        "edges": [*CONTRACT["edges"], [["main.ts", "run", 7], ["vendor_copy/x.ts", "x", 1], 8]],
        "external": [],
    }
    (tmp_path / "a.js").write_text("x")
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", _fake_ref(contract, tmp_path / "a.js", []))
    graph, _ = callgraph_refs.reference_graph("typescript", repo)
    assert graph.vendored == ("vendor_copy/",)
    assert ("vendor_copy/x.ts", "x") not in graph.defs and len(graph.edges) == 2


def test_a_go_corpus_entry_pins_its_toolchain_and_the_pin_keys_the_cache(tmp_path, monkeypatch):
    """#8161: gin's go.mod needs Go 1.26; its entry pins go1.26.10 (a GOTOOLCHAIN value), cobra keeps `local`."""
    import import_graph_accuracy as iga

    gin = {"repo": "o/gin", "commit": "0", "language": "go", "go_toolchain": "go1.26.10"}
    cobra = {"repo": "o/cobra", "commit": "0", "language": "go"}
    repos = {e["repo"]: _git_repo(iga.repo_dir(tmp_path, e), {"x.go": "package x\n"}) for e in (gin, cobra)}
    monkeypatch.setattr(iga, "CORPUS", tmp_path)
    monkeypatch.setattr(iga, "load_manifest", lambda: [gin, cobra])
    assert callgraph_refs.go_toolchain(repos["o/gin"]) == "go1.26.10"
    assert callgraph_refs.go_toolchain(repos["o/cobra"]) == "local"
    assert callgraph_refs.go_toolchain(tmp_path / "elsewhere") == "local"
    ref = callgraph_refs.REFERENCES["go"]
    key = callgraph_refs.cache_key(ref, repos["o/gin"], "0.37.0")
    gin["go_toolchain"] = "go1.27.0"  # another release: another reference graph, never the cached one
    assert callgraph_refs.cache_key(ref, repos["o/gin"], "0.37.0") != key


def test_python_scores_the_import_graph_corpus_as_its_own_lane(tmp_path, monkeypatch):
    """#8161: python keeps language-crucible as its main corpus and adds the unflattened corpus repos as a lane."""
    import import_graph_accuracy as iga

    assert callgraph_refs.REFERENCES["python"].corpus == "crucible"
    assert callgraph_refs.REFERENCES["python"].extra_corpora == ("import_graph",)
    entries = [
        {"repo": "p/flask", "commit": "0", "language": "python"},
        {"repo": "p/fastapi", "commit": "0", "language": "python", "callgraph": False},
    ]
    for e in entries:
        (iga.repo_dir(tmp_path, e) / ".git").mkdir(parents=True)
    monkeypatch.setattr(iga, "CORPUS", tmp_path)
    monkeypatch.setattr(iga, "load_manifest", lambda: entries)
    assert [n for n, _ in callgraph_refs.corpus_repos("python", "import_graph")] == ["p/flask"]
    crucible = tmp_path / "crucible"
    (crucible / "data" / "python" / "sample").mkdir(parents=True)
    monkeypatch.setattr(callgraph_refs, "CRUCIBLE", crucible)
    assert [n for n, _ in callgraph_refs.corpus_repos("python")] == ["sample"]


def test_a_missing_reference_tool_stops_the_run(tmp_path, monkeypatch):
    ref = dataclasses.replace(_fake_ref(CONTRACT, tmp_path / "a.js", []), installed=lambda: None)
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", ref)
    with pytest.raises(SystemExit, match="not installed"):
        callgraph_refs.reference_contract("typescript", tmp_path)


# ----------------------------------------------------------------------------- triage (#3774)


@pytest.mark.parametrize(
    ("line", "name", "inside"),
    [
        ("const s = `${fmt(2)}`;", "fmt", True),
        ('log("call helper(1) later");', "helper", True),
        ("helper(1);", "helper", False),
        ('helper(1); log("helper(2)")', "helper", False),  # one plain-code call is enough
        ("x.fmt(2)", "fmt", False),
        ("no call here", "fmt", False),
    ],
)
def test_in_string_only_when_every_occurrence_is_quoted(line, name, inside):
    assert callgraph_triage._in_string(line, name) is inside


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    """A tiny TS repo, scanned once with this checkout's engine."""
    repo = _git_repo(tmp_path_factory.mktemp("cg") / "repo", {"main.ts": MAIN_TS})
    return repo, cgr._scan(repo)


def test_triage_buckets_account_for_the_whole_recall_gap(scanned, tmp_path, monkeypatch):
    repo, db = scanned
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", _fake_ref(CONTRACT, tmp_path / "a.js", []))
    (tmp_path / "a.js").write_text("x")
    monkeypatch.setattr(callgraph_triage, "reference_graph", callgraph_refs.reference_graph)
    monkeypatch.setattr(cgr, "_scan", lambda _repo: db)

    result = callgraph_triage.triage_repo("typescript", "tiny", repo)
    assert (result["reference_edges"], result["linked"]) == (2, 1)  # run -> helper is linked
    assert {b: len(v) for b, v in result["recall"].items()} == {"not_extracted/in_string": 1}
    assert result["recall"]["not_extracted/in_string"][0]["site"] == 9
    assert [len(v) for k, v in result["precision"].items() if k == "agree"] == [1]
    # the JSON form carries each sample's source line
    out = callgraph_triage.to_json({**result, "_sources": {"tiny": result["sources"]}})
    (sample,) = out["recall"]["not_extracted/in_string"]["samples"]
    assert sample["excerpt"] == 'const s = "${fmt(2)}";'
    # --split classifies the bucket's call sites deterministically
    text = callgraph_triage.split({**result, "_sources": {"tiny": result["sources"]}}, "not_extracted/in_string")
    assert "| `template` | 1 |" in text and 'const s = "${fmt(2)}";' in text
    assert "no bucket 'nope'" in callgraph_triage.split({**result, "_sources": {}}, "nope")


@pytest.mark.parametrize(
    ("name", "bare"),
    [
        ("Foo::bar", "bar"),
        ("ns::Foo<T>::bar", "bar"),
        ("Foo<A, B>::bar", "bar"),
        ("bar", "bar"),
        ("operator<", "operator<"),
    ],
)
def test_bare_strips_the_reference_qualifier(name, bare):
    assert callgraph_triage._bare(name) == bare


def test_a_qualified_reference_callee_is_matched_by_its_bare_name(scanned, tmp_path, monkeypatch):
    """libclang names an out-of-class def `Box::helper`; the engine's calls and rows say `helper`."""
    repo, db = scanned
    contract = {
        "defs": [["main.ts", "Box::helper", 1], ["main.ts", "run", 7]],
        "edges": [[["main.ts", "run", 7], ["main.ts", "Box::helper", 1], 8]],
        "external": [],
    }
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", _fake_ref(contract, tmp_path / "a.js", []))
    (tmp_path / "a.js").write_text("x")
    monkeypatch.setattr(callgraph_triage, "reference_graph", callgraph_refs.reference_graph)
    monkeypatch.setattr(cgr, "_scan", lambda _repo: db)
    result = callgraph_triage.triage_repo("typescript", "tiny", repo)
    assert "not_extracted/other" not in result["recall"]
    assert {b: len(v) for b, v in result["recall"].items()} == {"confident_unmapped_target": 1}


@pytest.mark.parametrize(
    ("callee", "line", "expected"),
    [
        ("operator int", "time.tm_year = static_cast<int>(y) - 1900;", True),
        ("operator unsigned int", "auto m = static_cast<unsigned>(m);", True),
        ("operator int", "int x = v.operator int();", False),  # spelled: an extractor can name it
        ("helper", "helper(1);", False),
    ],
)
def test_implicit_conversion_needs_a_conversion_operator_with_no_operator_text(callee, line, expected):
    assert callgraph_triage._is_implicit_conversion(callee, line) is expected


def test_a_conversion_operator_edge_with_no_call_text_is_its_own_bucket(scanned, tmp_path, monkeypatch):
    repo, db = scanned
    contract = {
        "defs": [["main.ts", "operator int", 1], ["main.ts", "run", 7]],
        "edges": [[["main.ts", "run", 7], ["main.ts", "operator int", 1], 8]],  # line 8 is `helper(1);`
        "external": [],
    }
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(callgraph_refs.REFERENCES, "typescript", _fake_ref(contract, tmp_path / "a.js", []))
    (tmp_path / "a.js").write_text("x")
    monkeypatch.setattr(callgraph_triage, "reference_graph", callgraph_refs.reference_graph)
    monkeypatch.setattr(cgr, "_scan", lambda _repo: db)
    result = callgraph_triage.triage_repo("typescript", "tiny", repo)
    assert {b: len(v) for b, v in result["recall"].items()} == {"not_extracted/implicit_conversion": 1}


@pytest.mark.parametrize(
    ("line", "name", "shape"),
    [
        ("requestedCases.push(...parseCaseValue(value));", "parseCaseValue", ("spread", "")),
        ("...errorUtil.errToObj(message),", "errToObj", ("spread-qualified", "errorUtil")),
        ("z.string().min(3)", "string", ("qualified", "z")),
        ("z.string().min(3)", "min", ("chained", "")),
        ("const s = `${fmt(2)}`;", "fmt", ("template", "")),
        ("return new ZodError(issues);", "ZodError", ("constructor", "")),
        ("processors.number(schema, ctx);", "number", ("qualified", "processors")),
        ("this._refinement(check);", "_refinement", ("qualified", "this")),
        ("helper(1);", "helper", ("bare", "")),
        ("parse<T>(x)", "parse", ("bare", "")),
        ("reparse(x)", "parse", ("other", "")),  # a longer identifier is not a call of `parse`
        ("$user->save($row);", "save", ("qualified", "$user")),  # PHP / C++ member access
        ("$user?->save();", "save", ("qualified", "$user")),
        ("$this->save();", "save", ("qualified", "$this")),
        ("row?.save()", "save", ("qualified", "row")),
        ("std::move(value)", "move", ("qualified", "std")),
        ("it->next()->save()", "save", ("chained", "")),
    ],
)
def test_call_shape_is_keyed_on_the_callee(line, name, shape):
    assert callgraph_triage.call_shape(line, name) == shape


# ----------------------------------------------------------------------------- explain (#3776)


def test_explain_re_runs_the_resolver_and_matches_the_scan(scanned):
    _repo, db = scanned
    text = explain_call.explain(db, "main.ts:run", "helper")
    assert "re-run matches the scan's recorded rows" in text
    assert "helper: file (scoped) -> main.ts:helper@1" in text
    assert "shape=binding" in text and "reach=bare" in text


def test_explain_needs_an_unambiguous_caller(scanned):
    _repo, db = scanned
    with pytest.raises(SystemExit, match="matches 0 files"):
        explain_call.explain(db, "nope.ts:run")


# ----------------------------------------------------------------------------- check (#3775)


def test_check_reports_a_missing_reference_tool_as_a_failure(monkeypatch, capsys, tmp_path):
    ref = dataclasses.replace(callgraph_refs.REFERENCES["typescript"], installed=lambda: None)
    monkeypatch.setitem(callgraph_check.REFERENCES, "typescript", ref)
    rc = callgraph_check.main(
        ["--langs", "typescript", "--skip", "tests,crucible,tree-sitter,lint", "--log-dir", str(tmp_path)]
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "MISSING  gate:typescript" in out and "FAILED" in out


def test_check_gate_detail_quotes_the_run_and_the_baseline():
    out = "| typescript | tsc | 99.9% (1520 judged) | 32.1% | 57.1% | 73.7% |\n"
    detail = callgraph_check._gate_detail("typescript")(out)
    assert detail.startswith("precision 99.9% (1520) recall 57.1% resolution 73.7%")
    assert "[baseline" in detail


def test_check_rejects_a_language_with_no_reference():
    with pytest.raises(SystemExit):
        callgraph_check.main(["--langs", "cobol"])


@pytest.mark.parametrize("sep", ["\x85", "\x0c", "\x1c", "\x1d", "\x1e", " "])
def test_split_lines_breaks_only_on_what_clang_counts(sep):
    # str.splitlines breaks on these; a latin-1 decode of UTF-8 yields \x85 from a continuation byte (#9328)
    assert clang_callgraph.split_lines(f"a{sep}b\nc\n") == [f"a{sep}b", "c"]


def test_split_lines_handles_crlf_cr_and_a_missing_final_newline():
    assert clang_callgraph.split_lines("a\r\nb\rc\nd") == ["a", "b", "c", "d"]
    assert clang_callgraph.split_lines("") == []


@pytest.mark.skipif(clang_callgraph.libclang_version() is None, reason="libclang is not installed")
def test_a_gtest_name_is_read_from_its_own_line_after_non_ascii_text(tmp_path):
    # "…" is e2 80 a6 and "Å" is c3 85: read as latin-1 the second holds \x85, which splitlines breaks on
    (tmp_path / "t.cc").write_text(
        "#define TEST(a, b) void a##_##b##_Test::TestBody()\n"
        "struct s_n_Test { void TestBody(); };\n"
        "// Å …\n"
        "int helper() { return 1; }\n"
        "TEST(s, n) { helper(); }\n",
        encoding="utf-8",
    )
    out = clang_callgraph.build(tmp_path, "cpp")
    assert "n" in {a[1] for a, _, _ in out["edges"]}


@pytest.mark.parametrize(
    ("spelling", "member_kind", "want"),
    [
        (
            "format_string_checker<Char, NUM_ARGS, NUM_NAMED_ARGS, DYNAMIC_NAMES>",
            True,
            "format_string_checker",
        ),  # ctor template
        ("fstring<T...>", True, "fstring"),
        ("buffer<T *, U>", True, "buffer"),
        ("~S<C, N>", True, "~S"),
        ("operator char *", True, "operator char*"),
        ("operator const char *", True, "operator const char*"),
        ("operator const char &", True, "operator const char&"),
        ("operator bool", True, "operator bool"),
        ("operator std::vector<int> *", True, "operator std::vector"),
        ("operator<", True, "operator<"),  # a function template named by a symbol operator keeps its `<`
        ("operator<<", True, "operator<<"),
        ("operator()", True, "operator()"),
        ("format<char>", False, "format<char>"),  # not a member kind: untouched
    ],
)
def test_engine_member_name_strips_template_args_and_operator_spacing(spelling, member_kind, want):
    assert clang_callgraph.engine_member_name(spelling, member_kind) == want


@pytest.mark.skipif(clang_callgraph.libclang_version() is None, reason="libclang is not installed")
def test_a_constructor_template_and_a_conversion_operator_are_named_as_the_engine_names_them(tmp_path):
    (tmp_path / "t.cc").write_text(
        "int helper() { return 1; }\n"
        "template <typename C, int N> struct S {\n"
        "  template <typename... T> S(T...) { helper(); }\n"
        "  operator char*() const { helper(); return 0; }\n"
        "};\n"
        "int use() { S<char, 1> s(1); return 0; }\n",
        encoding="utf-8",
    )
    out = clang_callgraph.build(tmp_path, "cpp")
    callers = {a[1] for a, _, _ in out["edges"]}
    assert "S" in callers and "operator char*" in callers
    assert not any("<" in c or c.endswith(" *") for c in callers)


@pytest.mark.parametrize(
    ("lang", "callee", "line", "expected"),
    [
        ("cpp", "operator=", "file = buffered_file();", "not_extracted/operator_syntax"),
        ("cpp", "operator()", 'FMT_COMPILE("{}")', "not_extracted/operator_syntax"),
        ("cpp", "operator=", "f.operator=(g);", None),  # spelled: an extractor can name it
        ("cpp", "assert_fail", 'FMT_ASSERT(n >= 0, "");', "not_extracted/macro_expanded"),
        ("c", "restore_and_read", 'EXPECT_WRITE(stdout, f(), "x");', "not_extracted/macro_expanded"),
        ("cpp", "basic_string_view", 'return copy("test", ctx.out());', "not_extracted/implicit_construction"),
        ("cpp", "fstring", 'fmt::format(runtime("{}"), 1);', "not_extracted/implicit_construction"),
        ("cpp", "gmtime_s", "return fallback(gmtime_s(&tm_, &time_));", None),  # named at the site: a real miss
        ("cpp", "x", "", None),
        ("typescript", "assert_fail", "FMT_ASSERT(n >= 0);", None),  # C-family only: other languages unchanged
        ("rust", "operator=", "a = b;", None),
    ],
)
def test_no_call_text_bucket_is_c_family_only_and_needs_the_name_absent(lang, callee, line, expected):
    assert callgraph_triage._no_call_text_bucket(lang, callee, line) == expected


@pytest.mark.parametrize(
    ("callee", "line", "defined_on_line", "expected"),
    [
        # #9328: the `operator()` is the lambda the macro on this line expands to
        ("operator()", 'fmt::format(FMT_COMPILE("{}"), 1);', True, "not_extracted/macro_expanded"),
        ("operator()", "less(a, b);", True, "not_extracted/operator_syntax"),  # no macro on the line
        ("operator()", 'FMT_COMPILE("{}")', False, "not_extracted/operator_syntax"),  # defined elsewhere
        ("operator=", "CHECK(a = b);", True, "not_extracted/operator_syntax"),  # only a call operator is a lambda
    ],
)
def test_a_call_operator_made_by_the_lines_macro_is_macro_expansion(callee, line, defined_on_line, expected):
    assert callgraph_triage._no_call_text_bucket("cpp", callee, line, defined_on_line) == expected


@pytest.mark.parametrize(
    ("lang", "callee", "expected"),
    [
        ("cpp", "operator=", "not_extracted/operator_syntax"),
        ("cpp", "Widget", "not_extracted/implicit_construction"),
        ("typescript", "Widget", "not_extracted/other"),
    ],
)
def test_triage_files_a_call_with_no_text_by_language(scanned, tmp_path, monkeypatch, lang, callee, expected):
    repo, db = scanned
    contract = {
        "defs": [["main.ts", callee, 1], ["main.ts", "run", 7]],
        "edges": [[["main.ts", "run", 7], ["main.ts", callee, 1], 8]],  # line 8 is `helper(1);`
        "external": [],
    }
    monkeypatch.setattr(callgraph_refs, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setitem(callgraph_refs.REFERENCES, lang, _fake_ref(contract, tmp_path / "a.js", []))
    (tmp_path / "a.js").write_text("x")
    monkeypatch.setattr(callgraph_triage, "reference_graph", callgraph_refs.reference_graph)
    monkeypatch.setattr(cgr, "_scan", lambda _repo: db)
    result = callgraph_triage.triage_repo(lang, "tiny", repo)
    assert {b: len(v) for b, v in result["recall"].items()} == {expected: 1}
