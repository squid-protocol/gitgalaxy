# ruff: noqa: S101, S314 -- S314: the XML parsed here is this tool's own SVG output
"""The graph-shape coverage pages: a pure function of the committed pool counts and the shape catalogs."""

import json
import signal
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePath

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import graph_shape_coverage as gsc
import graph_shape_miner


def _case(cid, shape, status):
    return {"id": cid, "shape": shape, "status": status}


@pytest.fixture(autouse=True)
def _fresh_cache():
    gsc._BUILT.clear()


@pytest.fixture
def catalog(monkeypatch):
    """Two languages with hand-made catalogs, so the statuses do not depend on the real ones."""
    cases = {
        "python": [
            _case("CALL-PY-001", "call:name", "supported"),
            _case("CALL-PY-002", "call:attribute", "supported"),
            _case("CALL-PY-003", "call:attribute", "gap"),
            _case("CALL-PY-004", "call:self", "gap"),
            _case("CALL-PY-005", "call:other", "out-of-contract"),
            _case("CALL-PY-006", "call:star", "truth-bug"),
            _case("IMP-PY-001", "import:from", "supported"),
            _case("IMP-PY-002", "import:never-written", "supported"),
            {"id": "IMP-PY-003", "status": "supported", "decoy": "string"},  # a decoy has no shape
        ],
        "go": [_case("CALL-GO-001", "call:name", "supported")],
    }
    monkeypatch.setattr(gsc.graph_shapes, "load_catalog", lambda lang: cases[lang])
    monkeypatch.setattr(gsc, "catalog_langs", lambda: sorted(cases))
    return cases


def _snapshot(tmp_path):
    data = {
        "about": {"sources": "a test pool", "repositories": 3, "parser_pack": "1.24.0", "max_file_bytes": 2_000_000},
        "languages": {
            "python": {
                "files": 10,
                "repos": 3,
                "errors": 0,
                "crashed": 0,
                "skipped_large": 0,
                "shapes": {
                    "call:attribute": [500, 3, "receiver-qualified-call"],
                    "call:name": [300, 3, "bare-name-call"],
                    "call:self": [100, 2, "self-receiver-call"],
                    "call:in-lambda": [60, 1, "bare-name-call"],
                    "call:other": [20, 1, "other-call-shape"],
                    "call:star": [20, 1, "bare-name-call"],
                    "import:from": [80, 3, "bare-name"],
                    "import:dynamic": [20, 2, "bare-name"],
                },
            },
            "go": {"files": 1, "repos": 1, "errors": 0, "crashed": 0, "skipped_large": 0, "shapes": {}},
            "cobol": {"files": 5, "repos": 1, "errors": 0, "crashed": 0, "skipped_large": 0, "shapes": {}},
        },
    }
    path = tmp_path / "pool_counts.json"
    path.write_text(gsc._dump(data), encoding="utf-8")
    return path, data


@pytest.mark.usefixtures("catalog")
def test_status_rules():
    status = gsc.shape_status("python")
    assert status["call:name"] == ("supported", ["CALL-PY-001"])
    assert status["call:attribute"] == ("partial", ["CALL-PY-002", "CALL-PY-003"])
    assert status["call:self"][0] == "gap"
    assert status["call:other"][0] == "out-of-contract"
    assert status["call:star"][0] == "supported"  # truth-bug: the engine is right, a referee is wrong
    assert len(status) == 7  # the decoy carries no shape


def test_dump_round_trips_one_line_per_shape(tmp_path):
    path, data = _snapshot(tmp_path)
    assert json.loads(path.read_text()) == data
    lines = path.read_text().splitlines()
    assert sum('"call:' in line or '"import:' in line for line in lines) == 8


@pytest.mark.usefixtures("catalog")
def test_load_joins_counts_and_statuses(tmp_path):
    path, _ = _snapshot(tmp_path)
    data = gsc.load(path)
    assert sorted(data["languages"]) == ["go", "python"]  # cobol has no catalog: left out
    calls = data["languages"]["python"]["calls"]
    assert [r["key"] for r in calls["rows"]][:2] == ["call:attribute", "call:name"]
    assert calls["total"] == 1000
    assert calls["uses"]["partial"] == 500 and calls["uses"]["supported"] == 320 and calls["uses"]["untested"] == 60
    imports = data["languages"]["python"]["imports"]
    assert imports["uses"]["supported"] == 80 and imports["uses"]["untested"] == 20
    assert imports["unseen"] == ["import:never-written"]


@pytest.mark.usefixtures("catalog")
def test_pages_render_deterministically_and_parse(tmp_path):
    path, _ = _snapshot(tmp_path)
    first = gsc.build(path)
    gsc._BUILT.clear()  # build caches by input: clear it, so the second render really renders
    second = gsc.build(path)
    assert first == second
    assert sorted(first) == sorted(gsc.page_names(path)) == ["coverage.md", "coverage.svg", "go.svg", "python.svg"]
    for name, text in first.items():
        if name.endswith(".svg"):
            ET.fromstring(text)  # well-formed
    md = first["coverage.md"]
    assert "| [python](#python) |" in md
    assert "`call:in-lambda`" in md  # the most-written untested shape is listed as the next case to write
    assert "Catalog shapes not seen in the mined sources: 1." in md
    assert "a test pool" in first["python.svg"]


@pytest.mark.usefixtures("catalog")
def test_a_language_with_no_uses_renders(tmp_path):
    path, _ = _snapshot(tmp_path)
    assert "not written in the mined sources" in gsc.build(path)["go.svg"]


def test_roots_skip_a_crucible_repo_the_pool_holds(tmp_path):
    pool, crucible = tmp_path / "pool", tmp_path / "crucible"
    for d in (
        pool / "DataFrames.jl",
        pool / "corpus_web" / "site",
        crucible / "data" / "julia" / "dataframes_jl",
        crucible / "data" / "julia" / "other",
    ):
        d.mkdir(parents=True)
    labels = [label for _, label in gsc._roots(pool, crucible)]
    assert labels == ["DataFrames.jl", "corpus_web/site", "language-crucible/julia/other"]


def test_repository_and_file_order_do_not_depend_on_the_platform(tmp_path, monkeypatch):
    """Windows compares paths ignoring case; imitate that here so a bare `sorted()` of paths fails on Linux too."""
    monkeypatch.setattr(PurePath, "__lt__", lambda a, b: str(a).lower() < str(b).lower())
    pool, crucible = tmp_path / "pool", tmp_path / "crucible"
    for d in ("Zeta", "alpha", "corpus_web/Zed", "corpus_web/app"):
        (pool / d).mkdir(parents=True)
    (crucible / "data").mkdir(parents=True)
    assert [label for _, label in gsc._roots(pool, crucible)] == ["Zeta", "alpha", "corpus_web/Zed", "corpus_web/app"]
    for name in ("b.py", "A.py", "C.py"):
        (pool / "alpha" / name).write_text("", encoding="utf-8")
    assert [p.name for p in graph_shape_miner.source_files([pool / "alpha"], (".py",))] == ["A.py", "C.py", "b.py"]


def test_the_pages_are_generated_not_committed():
    """Rendered by generated_docs.py on every push to main and published to `generated`: a PR that flips a catalog case
    commits no page, so parallel PRs cannot collide on one."""
    import generated_docs

    pages = [p for p in generated_docs.PAGES if p.startswith("docs/graph_shapes/")]
    assert "docs/graph_shapes/coverage.md" in pages
    assert "docs/graph_shapes/pool_counts.json" not in pages
    ignore = (gsc.REPO_ROOT / ".gitignore").read_text()
    assert "docs/graph_shapes/*.svg" in ignore and "docs/graph_shapes/*.md" in ignore
    assert "!docs/graph_shapes/pool_counts.json" in ignore  # the source is committed despite the *.json rule


@pytest.mark.parametrize("lang", ["python"])
def test_mine_language_counts_a_real_file(tmp_path, lang):
    pytest.importorskip("tree_sitter_language_pack")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("import os\n\ndef f():\n    g()\n    g()\n")
    (repo / "big.py").write_text("x = 1\n" * (gsc.MAX_BYTES // 6 + 1))
    marker = tmp_path / "at"
    out = gsc.mine_language(lang, [(repo, "repo")], marker=marker)
    assert out["files"] == 1 and out["skipped_large"] == 1 and out["repos"] == 1
    assert out["shapes"]["call:name"][:2] == [2, 1]
    assert marker.read_text().endswith("a.py")


def test_a_platform_without_sigalrm_still_mines(tmp_path, monkeypatch):
    import graph_shape_miner

    monkeypatch.delattr(signal, "SIGALRM", raising=False)  # as on Windows
    monkeypatch.setitem(graph_shape_miner.EXTRACTORS, "python", ((".py",), lambda _data: []))
    (tmp_path / "a.py").write_text("x = 1\n")
    out = gsc.mine_language("python", [(tmp_path, "repo")])
    assert out["files"] == 1 and out["errors"] == 0


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="the per-file limit needs SIGALRM")
def test_a_file_the_extractor_is_too_slow_on_is_skipped_and_counted(tmp_path, monkeypatch):
    import graph_shape_miner

    def slow(_data):
        import time

        time.sleep(5)
        return []

    monkeypatch.setitem(graph_shape_miner.EXTRACTORS, "python", ((".py",), slow))
    monkeypatch.setattr(gsc, "FILE_SECONDS", 0.2)
    (tmp_path / "a.py").write_text("x = 1\n")
    out = gsc.mine_language("python", [(tmp_path, "repo")])
    assert out["skipped_slow"] == 1 and out["files"] == 0
