"""The graph shape catalog (#3641 step 4): the per-PR grid gate, the runner's format and status rules, the miner."""

import functools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_shape_miner as miner  # noqa: E402
import graph_shapes as gs  # noqa: E402

LANGS = sorted(gs.LANG_CODES)
CATALOGS = {lang: gs.load_catalog(lang) for lang in LANGS}
GRID = [(lang, case) for lang in LANGS for case in CATALOGS[lang]]


# Cases per scan. One scan of a whole catalog lands on whichever case runs first and passed the 15 s per-test limit.
BATCH = 20


@pytest.fixture(scope="module")
def edges():
    """One scan per batch of a language's cases, made when the first case of that batch asks for it."""

    @functools.cache
    def scan(lang, start):
        return gs.scan_catalog(lang, only=[c["id"] for c in CATALOGS[lang][start : start + BATCH]])

    def of(lang, case):
        index = CATALOGS[lang].index(case)
        return scan(lang, index - index % BATCH)[case["id"]]

    return of


@pytest.mark.parametrize("lang, case", GRID, ids=[c["id"] for _, c in GRID])
def test_shape(lang, case, edges):
    why = gs.verdict(case, edges(lang, case))
    assert why is None, f"{case['id']} ({case['title']}): {why}. See tests/graph_shapes/README.md."


# ------------------------------------------------------------------------------------------------ the catalog


@pytest.mark.parametrize("lang", LANGS)
def test_every_decoy_kind_guards_both_edge_kinds(lang):
    guarded = {(c["kind"], c["decoy"]) for c in CATALOGS[lang] if c.get("decoy")}
    assert guarded == {(kind, decoy) for kind in gs.KINDS for decoy in gs.DECOYS}


def _entry(**changes):
    case = {
        "id": "IMP-PY-900",
        "kind": "import",
        "title": "t",
        "shape": "import:module",
        "status": "supported",
        "files": {"app.py": "import a\n"},
        "expect": ["app.py -> a.py"],
    }
    case.update(changes)
    return {k: v for k, v in case.items() if v is not None}


def test_a_well_formed_entry_has_no_errors():
    assert gs.case_errors(_entry(), "python") == []


@pytest.mark.parametrize(
    "changes, complaint",
    [
        ({"id": "CALL-PY-900"}, "id must be IMP-PY-NNN"),
        ({"kind": "inherit"}, "kind must be one of"),
        ({"title": ""}, "title is required"),
        ({"shape": None}, "shape"),
        ({"decoy": "nope"}, "decoy must be one of"),
        ({"files": {"../escape.py": ""}}, "must stay inside the case"),
        ({"files": {}}, "files is required"),
        ({"expect": None}, "expect must be a list"),
        ({"status": "broken"}, "status must be one of"),
        ({"observed": []}, "takes no `observed`"),
        ({"status": "gap", "observed": []}, "gap needs `issue`"),
        ({"status": "gap", "issue": 3641}, "needs `observed`"),
        ({"status": "gap", "issue": 3641, "observed": ["app.py -> a.py"]}, "is `supported`"),
        ({"status": "out-of-contract", "observed": []}, "needs `why`"),
        ({"status": "truth-bug"}, "needs `why`"),
        ({"surprise": 1}, "unknown key"),
    ],
)
def test_a_malformed_entry_is_rejected(changes, complaint):
    assert any(complaint in e for e in gs.case_errors(_entry(**changes), "python"))


def test_duplicate_ids_are_rejected(tmp_path):
    one = (
        '[[case]]\nid = "IMP-PY-900"\nkind = "import"\ntitle = "t"\nshape = "import:module"\n'
        'status = "supported"\nexpect = []\n[case.files]\n"app.py" = ""\n'
    )
    path = tmp_path / "catalog.toml"
    path.write_text(one + one, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate id"):
        gs.load_catalog("python", path)


# ------------------------------------------------------------------------------------------------ status rules

WANT, OTHER = ["app.py -> a.py"], ["app.py -> b.py"]


@pytest.mark.parametrize("status", ["supported", "truth-bug"])
def test_a_status_that_pins_expect(status):
    case = _entry(status=status, why="w")
    assert gs.verdict(case, WANT) is None
    assert "engine drew" in gs.verdict(case, OTHER)
    assert gs.verdict(case, []) is not None


@pytest.mark.parametrize("status", ["gap", "out-of-contract"])
def test_a_status_that_pins_observed(status):
    case = _entry(status=status, issue=3641, why="w", observed=[])
    assert gs.verdict(case, []) is None
    assert "set status = 'supported'" in gs.verdict(case, WANT)
    assert "pinned" in gs.verdict(case, OTHER)


def test_the_grid_counts_moved_cases():
    cases = [_entry(), _entry(id="IMP-PY-901", decoy="string")]
    text, failed = gs.render(cases, {"IMP-PY-900": WANT, "IMP-PY-901": []})
    assert failed == 1
    assert "FAIL IMP-PY-901" in text
    assert "2 supported; 1 moved" in text


# ------------------------------------------------------------------------------------------------ the miner


def test_miner_keys_are_structure_not_names():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"from .. import thing as other\n"
        b"import a.b\n"
        b"@app.route('/x')\n"
        b"def f(self):\n"
        b"    self.go()\n"
        b"    return [g(x) for x in range(3)]\n"
    )
    shapes = {s.key: s.family for s in miner.python_shapes(source)}
    assert shapes["import:from-parent+alias+bare"] == "relative-path"
    assert shapes["import:module+dotted"] == "dotted-module"
    assert shapes["decorator:attribute+call"] == "receiver-qualified-call"
    assert shapes["call:self"] == "self-receiver-call"
    assert shapes["call:name+in-comprehension"] == "bare-name-call"


def test_javascript_keys_cover_loads_calls_and_jsx():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"export * as ns from '../a';\n"
        b"const { b } = require('pkg');\n"
        b"async function f(x) {\n"
        b"  await import(`./c`);\n"
        b"  x?.go(...x);\n"
        b"  return <View on={g()} />;\n"
        b"}\n"
    )
    shapes = {s.key: s.family for s in miner.javascript_shapes(source)}
    assert shapes["import:reexport+namespace+parent"] == "relative-path"
    assert "import:require+destructured+package" in shapes
    assert shapes["import:dynamic+await+in-function+template"] == "dynamic-import"
    assert "call:attribute+optional+spread" in shapes
    assert "jsx:name" in shapes
    assert "call:name+in-jsx" in shapes


def test_typescript_keys_fall_back_to_the_tsx_grammar_for_jsx():
    pytest.importorskip("tree_sitter_language_pack")
    source = b"import type { T } from './t';\nconst v = (x: T) => <View a={x!.go<T>()} />;\n"
    keys = {s.key for s in miner.typescript_shapes(source)}
    assert {"import:static+named+relative+type", "jsx:name"} <= keys
    assert any(k.startswith("call:attribute+") and "non-null" in k and "type-args" in k for k in keys)


def test_ruby_keys_cover_loads_receivers_and_bare_words():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"require_relative '../a'\n"
        b"include Util::Helpers\n"
        b"def f(x)\n"
        b"  y = 1\n"
        b"  y\n"
        b"  refresh\n"
        b"  x&.ready?\n"
        b"  Foo.new(1)\n"
        b"  x.title = 2\n"
        b"  super\n"
        b"  raise 'no'\n"
        b"end\n"
    )
    keys = [s.key for s in miner.ruby_shapes(source)]
    assert sorted(keys) == [
        "call:bare",  # `refresh` only: `y` is a local variable
        "call:local+no-parens+predicate+safe-nav",
        "call:new+parenthesized",
        "call:super",
        "call:writer",
        "import:include+scoped",
        "import:require-relative+parent",
    ]


@pytest.mark.parametrize("lang", LANGS)
def test_every_entry_shape_is_one_the_miner_reports_for_its_own_files(lang):
    pytest.importorskip("tree_sitter_language_pack")
    extract = miner.EXTRACTORS[lang][1]
    unseen = [
        f"{c['id']}: {c['shape']}"
        for c in CATALOGS[lang]
        if c.get("shape") and c["shape"] not in {s.key for text in c["files"].values() for s in extract(text.encode())}
    ]
    assert unseen == []


def test_mining_a_tree_reports_uncovered_shapes(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    (tmp_path / "a.py").write_text("import os\nx = table[0](1)\n", encoding="utf-8")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "skipped.py").write_text("import skipped\n", encoding="utf-8")
    counts, families, examples = miner.mine([tmp_path], "python")
    assert counts == {"import:module": 1, "call:other": 1}
    text = miner.report(counts, families, examples, miner.covered_ids("python"), uncovered_only=True)
    assert "call:other" in text and "UNCOVERED" in text
    assert "import:module " not in text
    assert "2 shapes, 1 uncovered; 1 of 2 occurrences" in text
