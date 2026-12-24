"""s_ladder_runs.py: a kept result is reused only when nothing the run can read changed, and only a full pass is kept."""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s2_job_proofs as s2
import s3_job_proofs as s3
import s_ladder_runs as runs


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    monkeypatch.setenv("GITGALAXY_EQUIV_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(runs, "oracle_id", lambda: "images")
    monkeypatch.setattr(runs, "harness_hash", lambda: "harness")
    monkeypatch.setattr(runs.equivalence_cache, "engine_hash", lambda: "engine")
    root = tmp_path / "corpus"
    root.mkdir()
    for argv in (
        ["init", "-q"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"],
    ):
        subprocess.run(["git", "-C", str(root), *argv], check=True)
    return root


def _unit(corpus, ran, case="c", ok=True, extra=""):
    def run():
        ran.append(case)
        return {"ok": ok}

    return runs.Unit(case, corpus, run, lambda r: r["ok"], extra)


def _again(corpus, reuse=True, **kw):
    ran = []
    runs.run_all("t", [_unit(corpus, ran, **kw)], reuse, 1, lambda _: None)
    return bool(ran)


def test_an_unchanged_case_is_reused_only_when_asked(corpus):
    assert _again(corpus)
    assert not _again(corpus)
    assert _again(corpus, reuse=False)


@pytest.mark.parametrize(
    "change",
    [("runs", "harness_hash"), ("runs", "oracle_id"), ("cache", "engine_hash")],
)
def test_a_changed_harness_oracle_or_engine_runs_again(corpus, monkeypatch, change):
    assert _again(corpus)
    where = runs if change[0] == "runs" else runs.equivalence_cache
    monkeypatch.setattr(where, change[1], lambda: "changed")
    assert _again(corpus)


def test_a_changed_plan_or_job_spec_runs_again(corpus, monkeypatch, tmp_path):
    assert _again(corpus)
    assert _again(corpus, extra="another plan")
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    (jobs / "c.json").write_text("{}")
    monkeypatch.setattr(runs, "JOB_CASES", jobs)
    monkeypatch.setattr(runs, "spec_files", lambda case: [jobs / "c.json"])
    assert _again(corpus)
    assert not _again(corpus)
    (jobs / "c.json").write_text('{"steps": []}')
    assert _again(corpus)


def test_a_new_corpus_commit_runs_again_and_a_changed_clone_is_never_kept(corpus):
    assert _again(corpus)
    (corpus / ".gitgalaxy").mkdir()  # the engine's own output: not a change
    (corpus / ".gitgalaxy" / "x.db").write_text("x")
    assert runs.clean_corpus(corpus)
    (corpus / "A.jcl").write_text("//A JOB")
    assert runs.run_key("t", "c", corpus) is None
    assert _again(corpus) and _again(corpus)


def test_less_than_a_full_pass_is_never_kept(corpus):
    assert _again(corpus, ok=False) and _again(corpus, ok=False)


def test_results_keep_the_units_order_and_run_side_by_side(corpus):
    meet = threading.Barrier(2, timeout=20)

    def run(name):
        meet.wait()  # passes only when both units run at once
        return {"name": name}

    units = [runs.Unit(n, corpus, lambda n=n: run(n), lambda r: True) for n in ("b", "a")]
    assert [r["name"] for r in runs.run_all("t", units, False, 2)] == ["b", "a"]


def test_an_error_in_one_case_ends_the_measure(corpus):
    def boom():
        raise SystemExit("wrote no report.json")

    with pytest.raises(SystemExit):
        runs.run_all("t", [runs.Unit("c", corpus, boom, lambda r: True)], False, 1)


def test_a_case_reads_its_spec_its_forged_spec_and_any_it_names(tmp_path):
    for name, body in {
        "one": {"steps": []}, "one.forged": {"case": "one"}, "other.forged": {"case": "one"},
        "two": {"base": "one"}, "far": {"case": "far"},
    }.items():  # fmt: skip
        (tmp_path / f"{name}.json").write_text(json.dumps(body))
    assert [p.stem for p in runs.spec_files("one", tmp_path)] == ["one", "one.forged", "other.forged"]
    assert [p.stem for p in runs.spec_files("two", tmp_path)] == ["one", "two"]


def test_the_harness_hash_covers_the_runner_and_the_cases_and_no_job_spec():
    listed = {p.relative_to(runs.REPO).as_posix() for p in runs._listed("tests/tools", "tests/equivalence")}
    assert "tests/tools/equivalence_job.py" in listed and any(x.endswith("/case.json") for x in listed)
    assert any(x.startswith("tests/equivalence/jobs/") for x in listed)


def test_s2_selects_by_case_or_job_and_an_unknown_name_is_an_error():
    cases = [{"case": "a", "declared_jobs": ["J1"]}, {"case": "b", "declared_jobs": ["J1", "J2"]}]
    assert [c["case"] for c in s2.select(cases, None, ["J1"])] == ["a", "b"]
    assert [c["case"] for c in s2.select(cases, ["a"], ["J2"])] == ["a", "b"]
    with pytest.raises(SystemExit):
        s2.select(cases, ["a", "typo"], None)


def test_s2_writes_a_partial_run_into_the_record_without_dropping_the_rest():
    recorded = [{"case": "a", "v": 1}, {"case": "b", "v": 1}, {"case": "deleted", "v": 1}]
    assert s2.merged_rows([{"case": "b", "v": 2}], recorded, {"a", "b"}) == [
        {"case": "a", "v": 1},
        {"case": "b", "v": 2},
    ]


def _part(kind, run, steps, covered):
    return {"kind": kind, "run": run, "forge": {"J": steps}, "covered": [["J", s] for s in covered], "assumed": []}


def test_s3_merges_the_parts_in_one_order_whatever_finished_first():
    program, spec = _part("program", "p", ["S1"], ["S1"]), _part("spec", "s", ["S1", "S2"], ["S1"])
    for parts in ([program, spec], [spec, program]):
        got = s3.record({"est": ["J"]}, [("est", {"parts": parts})])
        assert got["estates"]["est"]["not_proven"] == {"J": "not run equal through the generated job: S2"}
        assert got["runs"] == ["p", "s"]


def test_s3_keeps_a_case_for_reuse_only_when_every_step_earned_credit():
    assert s3.full_pass({"parts": [_part("spec", "s", ["S1"], ["S1"])]})
    assert not s3.full_pass({"parts": [_part("spec", "s", ["S1", "S2"], ["S1"])]})
    assert not s3.full_pass({"parts": []})


def test_s3_never_writes_a_record_from_some_of_the_cases():
    with pytest.raises(SystemExit) as e:
        s3.main(["--job", "ACCTFILE", "--write"])
    assert e.value.code == 2
