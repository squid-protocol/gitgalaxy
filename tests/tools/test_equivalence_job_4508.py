"""#4508: Equivalence harness JCL job streams support.

Covers:
1. Layout-driven input generation (`@generate`) on job-case steps (#3804 integration).
2. Job-level `restart` behaviour (step skipping, prior-run dataset/GDG carry, named refusals).
3. Job-level COBOL paragraph & branch coverage aggregation across batch steps.
4. Job-level mutation testing: step-port mutation with `--reuse`, plus live `javac` mutation
   of `BatchForge`'s `JclConditions.java` orchestration replacement.
5. Reporting JCL job streams through `#4493` (`harness_report.py`).
"""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import equivalence_job as eq_job  # noqa: E402
import equivalence_job_mutation as eq_job_mut  # noqa: E402
import harness_report as hr  # noqa: E402
import proof_blockers as pb  # noqa: E402
import s2_job_proofs  # noqa: E402
import test_proof_blockers as tpb  # noqa: E402

REPO = Path(__file__).resolve().parents[2]

needs_javac = pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="no JDK")


def _step(reclen: int = 10, program: str = "P", **ds: Any) -> dict[str, Any]:
    return {
        "corpus": "c",
        "program": program,
        "datasets": {
            "IN": {"organization": "sequential", "reclen": reclen, "layout": "COPY.cpy"},
            "OUT": {"organization": "sequential", "reclen": reclen, "compare": True},
            **ds,
        },
    }


def _job(**extra: Any) -> dict[str, Any]:
    return {
        "name": "j-4508",
        "kind": "job",
        "job": "J4508",
        "steps": [
            {"case": "a"},
            {"case": "b", "feeds": {"IN": {"step": "a", "dd": "OUT"}}},
        ],
        **extra,
    }


class _StubApi:
    """Minimal equivalence.py stub for unit-testing equivalence_job.run_case without Docker."""

    def __init__(
        self,
        cases: dict[str, dict[str, Any]],
        cobol_out: dict[str, dict[str, bytes]],
        *,
        cov_by_prog: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        self.cases = cases
        self.cobol_out = cobol_out
        self.cov_by_prog = cov_by_prog or {}
        self.built_image = 0
        self.cobol_calls: list[tuple[str, dict[str, Any]]] = []
        self.java_calls: list[tuple[str, Path | None]] = []

    def load_case(self, name: str) -> dict[str, Any]:
        return json.loads(json.dumps(self.cases[name]))

    def build_image(self) -> None:
        self.built_image += 1

    def data_encoding(self, case: dict[str, Any]) -> str:
        return str(case.get("data_encoding", "latin-1"))

    def run_cobol(self, case: dict[str, Any], _corpus: Path, work: Path) -> dict[str, bytes]:
        work.mkdir(parents=True, exist_ok=True)
        if case["program"] in self.cov_by_prog:
            (work / "trace.txt").write_text("TRACE\n", encoding="utf-8")
        self.cobol_calls.append((case["program"], json.loads(json.dumps(case["datasets"]))))
        return dict(self.cobol_out[case["program"]])

    def cobol_coverage(
        self, case: dict[str, Any], _corpus: Path, _traces: list[Path], out: Path
    ) -> dict[str, Any] | None:
        c = self.cov_by_prog.get(case["program"])
        if c is not None:
            out.write_text(json.dumps(c), encoding="utf-8")
        return c

    def compare_run(
        self, case: dict[str, Any], _corpus: Path, cobol: dict[str, bytes], java: dict[str, bytes]
    ) -> dict[str, Any]:
        rc_ok = cobol.get("RETURN-CODE", b"0") == java.get("RETURN-CODE", b"0")
        outs: dict[str, Any] = {}
        ok = rc_ok
        for dd, spec in case["datasets"].items():
            if spec.get("compare"):
                c_b, j_b = cobol.get(dd, b""), java.get(dd, b"")
                reclen = spec["reclen"]
                recs = len(c_b) // reclen if reclen else 0
                eq = recs if c_b == j_b else 0
                outs[dd] = {"records": recs, "equal": eq, "diffs": [] if c_b == j_b else [{"record": 1}]}
                ok &= c_b == j_b
        return {
            "ok": ok,
            "return_code": {
                "cobol": cobol.get("RETURN-CODE", b"0").decode(),
                "java": java.get("RETURN-CODE", b"0").decode(),
            },
            "abend": {"cobol": None, "java": None},
            "outputs": outs,
        }


@pytest.fixture
def stub_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Stub mainframe_corpus and equivalence_java so run_case executes purely in-process."""
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    fake_mc = types.SimpleNamespace(
        select=lambda names: [names[0]],
        require_clone=lambda _entry: corpus_dir,
    )
    java_handler: dict[str, Any] = {"fn": None}

    def _run_java(
        case: dict[str, Any],
        _corpus: Path,
        _java_work: Path,
        _cobol_work: Path,
        _envs: list[Any],
        *,
        port: bool = True,  # noqa: ARG001
        port_dir: Path | None = None,
    ) -> dict[str, dict[str, bytes]]:
        fn = java_handler["fn"]
        assert fn is not None
        return {"default": fn(case, port_dir)}

    fake_ej = types.SimpleNamespace(
        environment=lambda name: {"name": name},
        run_java_environments=_run_java,
    )
    monkeypatch.setitem(sys.modules, "mainframe_corpus", fake_mc)
    monkeypatch.setitem(sys.modules, "equivalence_java", fake_ej)
    monkeypatch.setattr(eq_job, "det_port_dir", lambda _name, _case, _corpus, _sw: None)
    return java_handler


# ---- 1. @generate layout-driven inputs on job cases -------------------------------------------------------------


def test_generate_input_accepted_and_staged_in_job_case(stub_env, tmp_path: Path):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    job = _job()
    job["steps"][0]["inputs"] = {"IN": {"input": "@generate", "generate": {"seed": 7, "records": 4}}}
    eq_job.check_job(job, cases)

    outs = {"PA": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}, "PB": {"OUT": b"0001BBBBBB", "RETURN-CODE": b"0"}}
    api = _StubApi(cases, outs)
    stub_env["fn"] = lambda case, _port_dir: dict(outs[case["program"]])

    assert eq_job.run_case(api, job, tmp_path / "run") == 0
    assert api.cobol_calls[0][1]["IN"]["input"] == "@generate"
    assert api.cobol_calls[0][1]["IN"]["generate"] == {"seed": 7, "records": 4}
    rep = json.loads((tmp_path / "run" / "report.json").read_text(encoding="utf-8"))
    assert rep["proven"] is True
    assert rep["steps"][0]["fed"]["IN"] == "@generate (layout)"


def test_generate_input_refused_without_layout():
    cases = {
        "a": {
            "corpus": "c",
            "program": "PA",
            "datasets": {
                "IN": {"organization": "sequential", "reclen": 10},
                "OUT": {"organization": "sequential", "reclen": 10, "compare": True},
            },
        },
        "b": _step(program="PB"),
    }
    job = _job()
    job["steps"][0]["inputs"] = {"IN": "@generate"}
    with pytest.raises(eq_job.Unsupported, match="record layout"):
        eq_job.check_job(job, cases)


# ---- 2. Job-level restart behaviour -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("restart", "why"),
    [
        ("NO_SUCH_STEP", "is not a step"),
        ("", "needs a step case name"),
        ({"step": ""}, "needs a step case name"),
    ],
)
def test_restart_refusals_by_name(restart: Any, why: str):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    with pytest.raises(eq_job.Unsupported, match=why):
        eq_job.check_job(_job(restart=restart), cases)


def test_restart_skips_prior_step_on_java_and_carries_prior_feed(stub_env, tmp_path: Path):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    job = _job(restart="b")
    eq_job.check_job(job, cases)

    outs = {"PA": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}, "PB": {"OUT": b"0001BBBBBB", "RETURN-CODE": b"0"}}
    api = _StubApi(cases, outs)
    java_progs: list[str] = []

    def _java(case: dict[str, Any], _port_dir: Path | None) -> dict[str, bytes]:
        java_progs.append(case["program"])
        return dict(outs[case["program"]])

    stub_env["fn"] = _java

    assert eq_job.run_case(api, job, tmp_path / "run") == 0
    # Step a was seeded on oracle only because step b feeds from it; Java only ran step b!
    assert java_progs == ["PB"]
    rep = json.loads((tmp_path / "run" / "report.json").read_text(encoding="utf-8"))
    assert rep["proven"] is True
    assert rep["restart"] == {"step": "b", "skipped": ["a"]}
    assert rep["steps"][0]["status"] == "skipped"
    assert rep["steps"][0]["restart_skipped"] is True
    assert rep["steps"][1]["case"] == "b" and rep["steps"][1]["ok"] is True


def test_restart_without_feed_skips_prior_step_entirely(stub_env, tmp_path: Path):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    job = {
        "name": "j-indep",
        "kind": "job",
        "job": "JINDEP",
        "restart": {"step": "b"},
        "steps": [{"case": "a"}, {"case": "b"}],
    }
    outs = {"PA": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}, "PB": {"OUT": b"0001BBBBBB", "RETURN-CODE": b"0"}}
    api = _StubApi(cases, outs)
    stub_env["fn"] = lambda case, _port_dir: dict(outs[case["program"]])

    assert eq_job.run_case(api, job, tmp_path / "run") == 0
    assert [p for p, _ in api.cobol_calls] == ["PB"]


def test_a_checkid_restart_step_is_assumed_never_proven(stub_env, tmp_path: Path):
    """JOB RESTART=(step,checkid): the sort is run from its start, which is ASSUMED (register X92, #12139)."""
    cases = {"a": _step(program="DFSORTST"), "b": _step(program="DFSORTST")}
    job = _job(restart={"step": "b", "checkid": "C0000012"})
    eq_job.check_job(job, cases)
    outs = {"DFSORTST": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}}
    stub_env["fn"] = lambda case, _port_dir: dict(outs[case["program"]])

    assert eq_job.run_case(_StubApi(cases, outs), job, tmp_path / "run") == 1
    rep = json.loads((tmp_path / "run" / "report.json").read_text(encoding="utf-8"))
    assert rep["proven"] is False
    assert rep["steps"][1]["ok"] is True
    assert "X92" in rep["steps"][1]["assumed"][0] and "C0000012" in rep["steps"][1]["assumed"][0]


@pytest.mark.parametrize(
    ("restart", "program", "why"),
    [
        ({"step": "b", "checkid": ""}, "DFSORTST", "a checkid is a name"),
        ({"step": "*", "checkid": "C1"}, "DFSORTST", "a checkid is a name"),
        ({"step": "b", "checkid": "C1"}, "PB", "only for a sort step"),
    ],
)
def test_checkid_restart_refusals_by_name(restart: dict, program: str, why: str):
    cases = {"a": _step(program="PA"), "b": _step(program=program)}
    with pytest.raises(eq_job.Unsupported, match=why):
        eq_job.check_job(_job(restart=restart), cases)


def test_bdldchk_job_case_states_its_jcls_checkpoint_and_is_credited_only_as_assumed():
    """BDLDCHK.jcl says RESTART=(CHK020,C0000012): without the checkid the case would read as proven."""
    job = json.loads((REPO / "tests" / "equivalence" / "jobs" / "estate-job-bdldchk.json").read_text(encoding="utf-8"))
    assert job["restart"] == {"step": "est-bdld-sort-bdldchk-chk020", "checkid": "C0000012"}
    key = ("estate-crucible", "BDLDCHK")
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "X92" and key in s2_job_proofs.ASSUMED_CREDIT
    record = json.loads((REPO / "tests" / "fixtures" / "s2_job_proofs.json").read_text(encoding="utf-8"))
    estate = record["estates"]["estate-crucible"]
    assert "BDLDCHK" not in estate["proven_jobs"] and "BDLDCHK" in estate["assumed_jobs"]


def test_bdldchk_forged_spec_claims_only_the_steps_the_restart_runs():
    """S3 (#12139): the generated job starts at CHK020, so CHK010 is neither claimed nor compared."""
    path = REPO / "tests" / "equivalence" / "jobs" / "estate-job-bdldchk.forged.json"
    spec = json.loads(path.read_text(encoding="utf-8"))
    assert [(s["case"], s["jcl_steps"]) for s in spec["steps"]] == [("est-bdld-sort-bdldchk-chk020", ["CHK020"])]
    assert [o["dataset"] for o in spec["final_outputs"]] == ["PROD.BDLD.CHKOUT"]
    assert list(spec["datasets"]) == ["PROD.BDLD.CHKSORT"]  # catalogued by the original run, found by the restart


def test_s2_gives_no_credit_for_a_step_skipped_by_restart():
    info = {"step_cases": ["a", "b"], "step_jobs": ["J", "J"]}
    skipped = {"case": "a", "ok": True, "restart_skipped": True}
    assert s2_job_proofs.jobs_from_report(info, {"steps": [skipped, {"case": "b", "ok": True}]}) == ([], [])


# ---- 3. Job-level COBOL coverage aggregation --------------------------------------------------------------------


def test_job_aggregates_cobol_coverage_across_steps(stub_env, tmp_path: Path):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    outs = {"PA": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}, "PB": {"OUT": b"0001BBBBBB", "RETURN-CODE": b"0"}}
    cov_map = {
        "PA": {"paragraphs": {"covered": 3, "live": 4}, "branches": {"covered": 2, "total": 4}},
        "PB": {"paragraphs": {"covered": 5, "live": 6}, "branches": {"covered": 4, "total": 4}},
    }
    api = _StubApi(cases, outs, cov_by_prog=cov_map)
    stub_env["fn"] = lambda case, _port_dir: dict(outs[case["program"]])

    assert eq_job.run_case(api, _job(), tmp_path / "run") == 0
    rep = json.loads((tmp_path / "run" / "report.json").read_text(encoding="utf-8"))
    c = rep["coverage"]
    assert c["steps_measured"] == 2 and c["steps_total"] == 2
    assert c["paragraphs"] == {"covered": 8, "live": 10, "pct": 80.0}
    assert c["branches"] == {"covered": 6, "total": 8, "pct": 75.0}
    assert rep["steps"][0]["coverage"] == cov_map["PA"]
    assert rep["steps"][1]["coverage"] == cov_map["PB"]


# ---- 4. Job-level mutation testing (step port + live javac orchestration) ---------------------------------------


def test_job_step_mutation_reuses_baseline_and_kills_mutant(stub_env, tmp_path: Path):
    cases = {"a": _step(program="PA"), "b": _step(program="PB")}
    outs = {"PA": {"OUT": b"0001AAAAAA", "RETURN-CODE": b"0"}, "PB": {"OUT": b"0001BBBBBB", "RETURN-CODE": b"0"}}
    api = _StubApi(cases, outs)

    port_dir = tmp_path / "port_b"
    port_dir.mkdir()
    (port_dir / "StepB.java").write_text(
        "class StepB {\n    boolean check(int x) {\n        return true;\n    }\n}\n",
        encoding="utf-8",
    )

    def _java(case: dict[str, Any], pdir: Path | None) -> dict[str, bytes]:
        if case["program"] == "PB" and pdir is not None:
            src = (pdir / "StepB.java").read_text(encoding="utf-8")
            if "return false;" in src:
                return {"OUT": b"9999MUTANT", "RETURN-CODE": b"0"}
        return dict(outs[case["program"]])

    stub_env["fn"] = _java

    baseline = tmp_path / "baseline"
    assert eq_job.run_case(api, _job(), baseline) == 0
    assert api.built_image == 1 and len(api.cobol_calls) == 2

    # Mutation run reuses baseline COBOL outputs (no build_image, no run_cobol!)
    mut_rep = eq_job_mut.mutate_job_step(api, _job(), "b", port_dir, baseline, tmp_path / "mut", ops={"RET"})
    assert api.built_image == 1 and len(api.cobol_calls) == 2
    assert mut_rep["killed"] == 1 and mut_rep["survived"] == 0 and mut_rep["kill_pct"] == 100.0
    assert mut_rep["results"][0]["killers"] == ["b"]


@needs_javac
def test_live_javac_orchestration_mutation_kills_jcl_condition_mutants(tmp_path: Path):
    rep = eq_job_mut.mutate_orchestration(tmp_path / "orch_mut", ops={"ROR", "COR", "RET"}, sample_n=6, seed=0)
    assert rep["scenarios"] >= 20
    assert rep["tested"] == 6
    assert rep["killed"] > 0
    assert rep["kill_pct"] is not None and rep["kill_pct"] > 0.0
    assert (tmp_path / "orch_mut" / "mutation_report.json").is_file()


# ---- 5. #4493 reporting in harness_report.py --------------------------------------------------------------------


def test_harness_report_includes_jcl_job_streams_when_present(tmp_path: Path):
    cases, corpora, cru, det_baseline, rows = tpb.setup(tmp_path)
    res = pb.proof_blockers(rows, [corpora], cases_dir=cases, crucible_dir=cru, det_baseline=det_baseline)
    for p in res["programs"] + res.get("untranslated", []):
        p["burned"] = True

    # Without jobs/, rep has no "jobs" key (preserves backwards compatibility)
    rep_no_jobs = hr.build(res, "x", cases)
    assert "jobs" not in rep_no_jobs

    # Add a job case referencing corpus "corp" (matching tpb.setup)
    jobs_dir = cases / "jobs"
    jobs_dir.mkdir()
    (jobs_dir / "corp-job-nightly.json").write_text(
        json.dumps(
            {
                "kind": "job",
                "job": "NIGHTLY",
                "restart": "c-proven",
                "steps": [
                    {"case": "c-proven", "inputs": {"IN": "@generate"}},
                    {"case": "c-known", "feeds": {"IN": {"step": "c-proven", "dd": "OUT"}}},
                ],
            }
        ),
        encoding="utf-8",
    )
    s2_file = tmp_path / "s2.json"
    s2_file.write_text(json.dumps({"cases": [{"case": "corp-job-nightly", "passed": True}]}), encoding="utf-8")

    rep = hr.build(res, "x", cases, s2_record=s2_file)
    assert rep["jobs"]["cases"] == 1
    assert rep["jobs"]["status_counts"]["proven"] == 1
    row = rep["jobs"]["jobs"][0]
    assert row["job"] == "NIGHTLY" and row["status"] == "proven"
    assert row["inputs"] == {"generated": 1, "shipped": 0, "fed": 1}
    assert row["restart"] == "c-proven"
    md = hr.markdown(rep)
    assert "## JCL job streams" in md
    assert "corp-job-nightly" in md and "NIGHTLY" in md


def test_harness_report_reads_real_carddemo_job_cases():
    summary = hr.job_stream_report({"aws-mainframe-modernization-carddemo"})
    assert summary is not None
    assert summary["cases"] >= 20
    assert summary["status_counts"]["proven"] >= 1
    assert any(j["case"] == "carddemo-job-tranrept" and j["job"] == "TRANREPT" for j in summary["jobs"])
