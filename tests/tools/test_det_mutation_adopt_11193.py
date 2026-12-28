"""#11193: a CI run's ledger may replace only the published ledger it was derived from. The 2026-12-28 nightly copied
shard ledgers cut from an older published run over a newer one (#12380), and its whole re-run was lost.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_mutation as dm  # noqa: E402

RUNS = "tests/equivalence/det_mutation"
AUTO = "tests/equivalence/det_mutation_auto"


def put(root: Path, rel: str, value: str) -> Path:
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"entry": value}), encoding="utf-8")
    return f


def value(root: Path, rel: str) -> str:
    return json.loads((root / rel).read_text(encoding="utf-8"))["entry"]


def night(tmp_path: Path, writes: dict[str, str], published: dict[str, str]) -> tuple[Path, list[str]]:
    """A shard starts from `published`, writes `writes`, and stages. Returns the artifact and what it staged."""
    shard, art = tmp_path / "shard", tmp_path / "artifact"
    for rel, v in published.items():
        put(shard, rel, v)
    shard.mkdir(exist_ok=True)
    dm.snapshot(tmp_path / "base.json", shard)
    for rel, v in writes.items():
        put(shard, rel, v)
    return art, dm.stage(tmp_path / "base.json", art, "1", shard)


@pytest.mark.parametrize("rel", [f"{RUNS}/a.json", f"{AUTO}/a.json"])
def test_the_run_replaces_the_ledger_it_started_from(tmp_path, rel):
    art, staged = night(tmp_path, {rel: "new"}, {rel: "old"})
    put(tmp_path / "tree", rel, "old")
    assert staged == dm.adopt(art, tmp_path / "tree") == [rel]
    assert value(tmp_path / "tree", rel) == "new"


@pytest.mark.parametrize("wrote", ["a full run", "the old entry marked port_moved"])
def test_a_ledger_published_since_is_kept(tmp_path, capsys, wrote):
    rel = f"{RUNS}/a.json"
    art, _ = night(tmp_path, {rel: wrote}, {rel: "old"})
    put(tmp_path / "tree", rel, "published meanwhile")
    assert dm.adopt(art, tmp_path / "tree") == []
    assert value(tmp_path / "tree", rel) == "published meanwhile"
    assert "::warning" in capsys.readouterr().err


def test_a_case_first_run_tonight_is_new_unless_someone_published_it_first(tmp_path):
    a, b = f"{RUNS}/a.json", f"{RUNS}/b.json"
    art, _ = night(tmp_path, {a: "shard a", b: "shard b"}, {})
    put(tmp_path / "tree", b, "published meanwhile")
    assert dm.adopt(art, tmp_path / "tree") == [a]
    assert value(tmp_path / "tree", b) == "published meanwhile"


def test_an_untouched_ledger_is_not_staged(tmp_path):
    art, staged = night(tmp_path, {}, {f"{RUNS}/a.json": "old"})
    assert staged == [] and dm.adopt(art, tmp_path / "tree") == []


def test_without_a_record_of_its_base_the_published_ledger_stays(tmp_path):
    rel = f"{RUNS}/a.json"
    art, _ = night(tmp_path, {rel: "new"}, {rel: "old"})
    (art / "base-1.json").unlink()
    put(tmp_path / "tree", rel, "old")
    assert dm.adopt(art, tmp_path / "tree") == []
    assert value(tmp_path / "tree", rel) == "old"


def test_an_identical_ledger_is_not_reported_as_put(tmp_path):
    rel = f"{RUNS}/a.json"
    art, _ = night(tmp_path, {rel: "new"}, {rel: "old"})
    put(tmp_path / "tree", rel, "new")
    assert dm.adopt(art, tmp_path / "tree") == []


def test_only_regular_ledger_json_leaves_the_artifact(tmp_path):
    art, _ = night(tmp_path, {}, {})
    outside = put(tmp_path, "outside.json", "x")
    put(art / "records", "tests/equivalence/other/a.json", "x")
    put(art / "records", f"{RUNS}/a.txt", "x")
    (art / "records" / RUNS / "link.json").symlink_to(outside)
    assert dm.adopt(art, tmp_path / "tree") == []
    assert not (tmp_path / "tree").exists()


def test_the_command_line_prints_only_the_paths_it_put(tmp_path, monkeypatch, capsys):
    rel = f"{RUNS}/a.json"
    art, _ = night(tmp_path, {rel: "new"}, {})
    monkeypatch.setattr(dm, "adopt", lambda src, root=tmp_path / "tree", real=dm.adopt: real(src, root))
    capsys.readouterr()
    assert dm.main(["adopt", str(art)]) == 0
    assert capsys.readouterr().out == rel + "\n"
