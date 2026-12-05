"""The generated Java project is made once per estate, engine and target config, and copied after (#8599): a hit is
the project a fresh generation writes, and a generation that failed or records its work directory is never kept."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_cache as ec  # noqa: E402
import java_target_matrix as jtm  # noqa: E402


@pytest.fixture
def fake(monkeypatch, tmp_path):
    """jtm.generate's shape (work/java_<name> and work/<name>.json from the clean room), counting its calls."""
    monkeypatch.setenv(ec.CACHE_ENV, str(tmp_path / "cache"))
    state = {"calls": 0, "say": "", "record_work": False}

    def generate(clean: Path, name: str, config: dict, work: Path) -> Path:
        state["calls"] += 1
        project = work / f"java_{name}"
        (project / "src").mkdir(parents=True)
        text = f"// {clean.name} {config['db']}\n" + (str(work) if state["record_work"] else "")
        (project / "src" / "A.java").write_bytes(text.encode("utf-8"))  # LF on every OS: the tests compare bytes
        (work / f"{name}.json").write_text(json.dumps(config), encoding="utf-8")
        if state["say"]:
            print(state["say"])
        return project

    monkeypatch.setattr(jtm, "generate", generate)
    return state


def make(tmp_path: Path, work: str, name: str = "h2", db: str = "h2", clean: str = "c_clean_1") -> dict[str, bytes]:
    """One run's generation in its own work directory: every file it leaves there."""
    corpus = tmp_path / "corpus"
    corpus.mkdir(exist_ok=True)
    out = tmp_path / work
    (out / clean).mkdir(parents=True, exist_ok=True)
    project = ec.generate(corpus, out / clean, name, {"db": db}, out)
    assert project == out / f"java_{name}"
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def test_a_hit_is_the_fresh_project_and_generates_nothing(fake, tmp_path):
    first = make(tmp_path, "one")
    assert make(tmp_path, "two") == first
    assert fake["calls"] == 1
    # a stale project in the work directory is replaced, not merged
    (tmp_path / "two" / "java_h2" / "src" / "Old.java").write_text("x", encoding="utf-8")
    assert make(tmp_path, "two") == first


def test_the_config_and_the_clean_room_are_part_of_the_key(fake, tmp_path):
    make(tmp_path, "one")
    assert make(tmp_path, "two", db="db2")["java_h2/src/A.java"] == b"// c_clean_1 db2\n"
    assert make(tmp_path, "three", clean="c_clean_2")["java_h2/src/A.java"] == b"// c_clean_2 h2\n"
    make(tmp_path, "four", name="other")
    assert fake["calls"] == 4


def test_cache_off_generates_every_time(fake, tmp_path, monkeypatch):
    monkeypatch.setenv(ec.CACHE_ENV, "off")
    make(tmp_path, "one")
    make(tmp_path, "two")
    assert fake["calls"] == 2


@pytest.mark.parametrize("field, value", [("say", "[!] Failed to generate the schema"), ("record_work", True)])
def test_a_failed_or_work_bound_generation_is_returned_and_never_kept(fake, tmp_path, capsys, field, value):
    fake[field] = value
    make(tmp_path, "one")
    make(tmp_path, "two")
    assert fake["calls"] == 2
    assert not list((tmp_path / "cache").rglob("DONE"))
    if field == "say":
        assert value in capsys.readouterr().out  # the controller's report still reaches the run's log
