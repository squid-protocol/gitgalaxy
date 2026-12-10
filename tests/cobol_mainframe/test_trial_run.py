"""#8322: `trial.py run` books a first attempt per program, decomposed by what the oracle could judge (Amendment 4)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import trial  # noqa: E402


def _verdict(key: str, event: str, oracle: str | None) -> dict:
    e = {"ticket": key, "event": event}
    if oracle is not None:
        e["oracle"] = oracle
    return e


def test_every_outcome_class_is_booked_once():
    eligible = ["A", "B", "C", "D", "E", "F", "G", "H"]
    events = [
        _verdict("A", "proven", "compiled"),
        _verdict("B", "proof-failed", "compiled"),
        _verdict("C", "proof-failed", "compile-failed"),
        _verdict("D", "proven", "compile-failed"),
        _verdict("E", "proven", None),
        _verdict("F", "proven", "compiled"),
        _verdict("H", "proof-failed", "unknown"),
    ]
    out = trial.summarize_run(events, eligible, flagged=frozenset({"F"}))
    assert {k: r["state"] for k, r in out["programs"].items()} == {
        "A": "proven",
        "B": "not-proven",
        "C": "not-judged",
        "D": "not-judged",
        "E": "unknown-oracle",
        "F": "flagged",
        "G": "no-port",
        "H": "not-judged",
    }
    assert out["programs"]["H"]["reason"] == "no-report"
    assert out["programs"]["C"]["reason"] == "oracle-compile-failed"
    assert out["programs"]["C"]["cause"] == "harness"
    assert sum(out["counts"].values()) == out["eligible"] == len(eligible)


def test_a_compile_failure_is_never_a_port_failure_even_when_flagged():
    out = trial.summarize_run([_verdict("A", "proof-failed", "compile-failed")], ["A"], frozenset({"A"}))
    assert out["programs"]["A"]["state"] == "not-judged"
    assert out["counts"]["not-proven"] == 0


def test_only_the_first_verdict_counts():
    events = [_verdict("A", "proof-failed", "compiled"), _verdict("A", "proven", "compiled")]
    assert trial.summarize_run(events, ["A"])["programs"]["A"]["state"] == "not-proven"


def test_rest_wrappers_are_marked_error_path_only():
    out = trial.summarize_run([], ["HCPRESTW", "HCP1BU01"])
    assert out["programs"]["HCPRESTW"]["scope"] == "error-path-only"
    assert "scope" not in out["programs"]["HCP1BU01"]


def test_holes_are_carried_only_when_present():
    events = [{"ticket": "A", "event": "proposed", "translation": {"holes": 3}}, {"ticket": "B", "event": "proposed"}]
    out = trial.summarize_run(events, ["A", "B"])
    assert out["programs"]["A"]["holes"] == 3
    assert "holes" not in out["programs"]["B"]


def test_case_map_refuses_two_cases_for_one_program(tmp_path):
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "case.json").write_text(json.dumps({"corpus": "c", "program": "P"}))
    with pytest.raises(SystemExit, match="two cases"):
        trial.case_map("c", tmp_path)


def test_case_map_selects_by_corpus(tmp_path):
    for name, corpus in (("a", "c"), ("b", "other")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "case.json").write_text(json.dumps({"corpus": corpus, "program": name.upper()}))
    assert trial.case_map("c", tmp_path) == {"A": "a"}


def test_run_record_reports_both_runs_and_names_the_unproven():
    doc = (Path(__file__).resolve().parents[2] / "docs/language_status/blind1_proof_run.md").read_text(encoding="utf-8")
    assert doc.index("Run A, frozen harness") < doc.index("Run B, harness at main")
    for key in ("HCIMDB01", "HCIPDB01", "HCITDB01", "HCIVDB01", "HCMADB02", "det-then-model: 2 of 28"):
        assert key in doc
    assert "5 of 28" in doc and "23 of 28" in doc


def _run_opts(tmp_path, backend):
    import argparse

    return argparse.Namespace(trial="trial-001", ledger=trial.LEDGER, work=tmp_path, estate_path=tmp_path, runs=["A"],
                              repo=tmp_path, backend=backend, api_key_env="GG_TEST_NO_SUCH_KEY")  # fmt: skip


def test_the_model_leg_refuses_without_a_key_before_any_work(tmp_path, monkeypatch):
    monkeypatch.delenv("GG_TEST_NO_SUCH_KEY", raising=False)
    called = []
    monkeypatch.setattr(trial.subprocess, "run", lambda *a, **k: called.append(a))
    with pytest.raises(SystemExit, match="GG_TEST_NO_SUCH_KEY"):
        trial.cmd_run(_run_opts(tmp_path, "anthropic"))
    assert not called and not list(tmp_path.iterdir())


def test_the_model_leg_refuses_a_trial_registered_for_another_backend(tmp_path, monkeypatch):
    monkeypatch.setenv("GG_TEST_NO_SUCH_KEY", "x")
    ledger = trial.load()
    ledger["trials"][0]["system"]["backend"] = "det"
    monkeypatch.setattr(trial, "load", lambda *_a, **_k: ledger)
    with pytest.raises(SystemExit, match="registered with backend"):
        trial.cmd_run(_run_opts(tmp_path, "anthropic"))


def test_run_defaults_to_the_det_backend_and_names_the_model_leg():
    doc = (Path(__file__).resolve().parents[2] / "docs/language_status/blind1_proof_run.md").read_text(encoding="utf-8")
    assert "--backend anthropic" in doc and "run_summary_anthropic.json" in doc
    src = (Path(trial.__file__)).read_text(encoding="utf-8")
    assert 'choices=("det", "anthropic"), default="det"' in src


def test_offline_refuses_trial_run_by_name(monkeypatch):
    """#8624: `trial run` launches `port_runner run`, so --offline and GITGALAXY_OFFLINE=1 stop it by name."""
    monkeypatch.delenv("GITGALAXY_OFFLINE", raising=False)
    args = ["run", "t", "--estate-path", "e", "--work", "w"]
    with pytest.raises(SystemExit, match="trial run refuses --offline"):
        trial.main([*args, "--offline"])
    monkeypatch.setenv("GITGALAXY_OFFLINE", "1")
    with pytest.raises(SystemExit, match="trial run refuses --offline"):
        trial.main(args)


def test_offline_runs_other_trial_subcommands_under_the_guard(monkeypatch):
    """#8624: `verify` etc. need no model: with --offline they run and the guard is installed."""
    from gitgalaxy.tools.readiness import offline

    monkeypatch.delenv("GITGALAXY_OFFLINE", raising=False)
    seen = []
    monkeypatch.setattr(offline, "enable_if_requested", lambda argv=None: seen.append(argv) or True)
    monkeypatch.setattr(trial, "cmd_verify", lambda opts: 0)
    assert trial.main(["verify", "t", "--offline"]) == 0
    assert seen


def test_rehearse_runs_det_once_and_each_model_leg_per_sample():
    """#10581: det is deterministic, so extra samples would only repeat it."""
    assert trial.rehearse_plan(["det", "scaffold", "bare"], 3) == [
        ("det", 1), ("scaffold", 1), ("scaffold", 2), ("scaffold", 3), ("bare", 1), ("bare", 2), ("bare", 3)]  # fmt: skip
    with pytest.raises(SystemExit, match="--legs"):
        trial.rehearse_plan(["det", "nope"], 1)


def test_leg_usage_totals_model_calls_and_counts_cut_off_answers():
    events = [
        {"event": "proposed", "backend": "anthropic", "usage": {"input_tokens": 5, "output_tokens": 7}},
        {"event": "no-port", "backend": "anthropic", "stop_reason": "max_tokens", "usage": {"output_tokens": 32000}},
        {"event": "proposed", "backend": "det"},
        {"event": "proven", "backend": "anthropic", "usage": {"input_tokens": 999}},
    ]
    u = trial.leg_usage(events)
    assert (u["calls"], u["input_tokens"], u["output_tokens"], u["stopped_at_max_tokens"]) == (2, 5, 32007, 1)


def test_rehearse_refuses_a_model_leg_without_a_key_before_any_work(tmp_path, monkeypatch):
    import argparse

    monkeypatch.delenv("GG_TEST_NO_SUCH_KEY", raising=False)
    called = []
    monkeypatch.setattr(trial.subprocess, "run", lambda *a, **k: called.append(a))
    opts = argparse.Namespace(estate="e", estate_path=tmp_path, work=tmp_path / "w", repo=tmp_path, legs="det,bare",
                              samples=1, program=None, model="m", api_key_env="GG_TEST_NO_SUCH_KEY", max_tokens=1)  # fmt: skip
    with pytest.raises(SystemExit, match="GG_TEST_NO_SUCH_KEY"):
        trial.cmd_rehearse(opts)
    assert not called and not (tmp_path / "w").exists()


def _stub_rehearsal(tmp_path, monkeypatch, max_tokens):
    """A rehearsal of one program with subprocess.run stubbed: no model call, no spend."""
    import argparse
    import shutil
    import types

    work = tmp_path / "w"
    (work / "proj").mkdir(parents=True)
    (work / "declaration.json").write_text(json.dumps({"project": str(work / "proj"), "eligible": ["P1"],
                                                       "out_of_scope": []}), encoding="utf-8")  # fmt: skip
    monkeypatch.setenv("GG_TEST_KEY", "k")
    monkeypatch.setattr(trial, "case_map", lambda estate: {"P1": "case1"})
    monkeypatch.setattr(trial, "git", lambda *a: "sha")
    monkeypatch.setattr(shutil, "copytree", lambda *a, **k: None)
    argvs: list[list[str]] = []

    def fake_run(argv, **_kw):
        argvs.append(argv)
        return types.SimpleNamespace(stdout="stub", stderr="")

    monkeypatch.setattr(trial.subprocess, "run", fake_run)
    opts = argparse.Namespace(estate="e", estate_path=tmp_path, work=work, repo=tmp_path, legs="bare", samples=1,
                              program=None, model="m", api_key_env="GG_TEST_KEY", max_tokens=max_tokens)  # fmt: skip
    trial.cmd_rehearse(opts)
    return argvs


def test_rehearse_passes_the_raised_cap_and_streams_every_model_call(tmp_path, monkeypatch):
    """#10581: a stubbed client sees the model leg asked for 64000 tokens, streamed; nothing is called for real."""
    argvs = _stub_rehearsal(tmp_path, monkeypatch, trial.MODEL_LEG_MIN_TOKENS)
    run = next(a for a in argvs if "run" in a and "--backend" in a)
    assert run[run.index("--max-tokens") + 1] == "64000" and "--stream" in run


def test_rehearse_defaults_to_the_trial_legs_cap_not_the_cut_off_one(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(trial, "cmd_rehearse", lambda opts: seen.append(opts) or 0)
    trial.main(["rehearse", "e", "--estate-path", str(tmp_path), "--work", str(tmp_path / "w")])
    assert seen and seen[0].max_tokens == trial.MODEL_LEG_MIN_TOKENS == 64000


def _legged(trial_mod):
    legs = trial_mod.build_legs(["det", "scaffold", "bare"], "m", "m-1", 64000)
    return {"id": "trial-001", "system": {"legs": legs}}


def test_run_all_legs_plans_every_registered_leg_and_sample():
    t = _legged(trial)
    assert trial.run_plan(t) == [("det", 1), ("scaffold", 1), ("scaffold", 2), ("scaffold", 3),
                                 ("bare", 1), ("bare", 2), ("bare", 3)]  # fmt: skip
    del t["system"]["legs"]["bare"]
    assert [leg for leg, _n in trial.run_plan(t)] == ["det", "scaffold", "scaffold", "scaffold"]
    with pytest.raises(SystemExit, match="registered no legs"):
        trial.run_plan({"id": "trial-001", "system": {}})


def test_run_all_legs_refuses_a_missing_key_before_the_det_leg_runs(tmp_path, monkeypatch):
    monkeypatch.delenv("GG_TEST_NO_SUCH_KEY", raising=False)
    ledger = {"trials": [_legged(trial)]}
    monkeypatch.setattr(trial, "load", lambda *_a, **_k: ledger)
    ran = []
    monkeypatch.setattr(trial, "cmd_run", lambda o: ran.append((o.leg, o.sample)) or 0)
    opts = _run_opts(tmp_path, "det")
    opts.all_legs = True
    with pytest.raises(SystemExit, match="GG_TEST_NO_SUCH_KEY"):
        trial.cmd_run_all_legs(opts)
    assert not ran


def test_run_all_legs_runs_each_leg_sample_through_run_leg(tmp_path, monkeypatch):
    monkeypatch.setenv("GG_TEST_NO_SUCH_KEY", "x")
    ledger = {"trials": [_legged(trial)]}
    monkeypatch.setattr(trial, "load", lambda *_a, **_k: ledger)
    ran = []
    monkeypatch.setattr(trial, "cmd_run", lambda o: ran.append((o.leg, o.sample, o.all_legs)) or 0)
    opts = _run_opts(tmp_path, "det")
    opts.all_legs = True
    assert trial.cmd_run_all_legs(opts) == 0
    assert ran[0] == ("det", 1, False) and len(ran) == 7


def test_run_and_rehearse_share_the_model_leg_flags_and_the_key_check(monkeypatch):
    assert trial.model_leg_flags("m", "K", "bare", 64000) == [
        "--model", "m", "--api-key-env", "K", "--prompt", "bare", "--max-tokens", "64000", "--stream"]  # fmt: skip
    assert trial.model_leg_flags("m", "K", "bare", 64000, False)[-1] == "--no-stream"
    monkeypatch.delenv("GG_TEST_NO_SUCH_KEY", raising=False)
    trial.require_model_key([("det", 1)], "GG_TEST_NO_SUCH_KEY")  # det alone needs no key
    with pytest.raises(SystemExit, match="GG_TEST_NO_SUCH_KEY"):
        trial.require_model_key([("det", 1), ("bare", 1)], "GG_TEST_NO_SUCH_KEY")
