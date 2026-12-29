"""#8509: a det-mutation shard whose runner the platform killed (shutdown signal, exit 143) skips every always() step, so it
uploads nothing, and failed the whole Evidence Refresh. The class: a lost shard versus a failed claim. The refresh job
reads a per-shard marker the stage step writes; these tests run the workflow's own shell over temp dirs."""

import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "evidence-refresh.yml"
STEP = "Tell a det mutation shard lost to the runner from a failed claim (#8509)"


def _text():
    return WORKFLOW.read_text(encoding="utf-8")


def _step_block():
    lines = _text().splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip() == f"- name: {STEP}")
    end = next(
        i
        for i in range(start + 1, len(lines))
        if lines[i].startswith("      - name:") or lines[i].startswith("      #")
    )
    return lines[start:end]


def _script():
    block = _step_block()
    i = next(i for i, ln in enumerate(block) if ln.strip() == "run: |")
    return "\n".join(ln[10:] for ln in block[i + 1 :])


def test_the_stage_step_writes_a_marker_with_the_claim_outcome():
    text = _text()
    assert 'echo "${{ steps.detmut.outcome }}" > "$out/shard-${{ matrix.shard }}.done"' in text
    stage = text.index("- name: Stage the ledgers this job wrote", text.index("  det-mutation:"))
    assert "if: always()" in text[stage : stage + 120]


def test_the_gates_read_the_marker_verdict_not_the_job_result():
    """#8590: det-mutation is continue-on-error (a lost runner no longer reds the run), so its result cannot gate."""
    text = _text()
    job = text[text.index("  det-mutation:") : text.index("  refresh:\n")]
    assert "\n    continue-on-error: true\n" in job
    assert (
        "needs.det-mutation.result"
        not in text.split("- name: Take the det mutation ledgers")[0].split("  refresh:")[-1]
    )
    assert "steps.shardloss.outputs.failed == 'false'" in text
    assert "steps.shardloss.outputs.failed != 'false'" in text
    assert "if: always()" in "\n".join(_step_block()[:5])


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="needs bash on linux (#7312)")
@pytest.mark.parametrize(
    ("markers", "lost", "failed"),
    [
        ({1: "success", 3: "success"}, True, False),  # shard 2 lost: the 2026-11-16 shape
        ({1: "success", 2: "success", 3: "success"}, False, False),  # nothing missing
        ({1: "failure", 3: "success"}, False, True),  # a claim failed, and another shard was lost
        ({1: "success", 2: "failure"}, False, True),  # a claim failed in a present shard
        ({}, False, True),  # no artifact at all: download failed, nothing is tolerated
        ({2: "success"}, True, False),  # two lost
        ({1: "cancelled", 2: "success", 3: "success"}, True, False),  # the job's time limit: the 2026-12-27 shape
        ({1: "cancelled", 2: "cancelled", 3: "cancelled"}, True, False),  # all cut off, markers present
        ({1: "cancelled", 3: "success"}, True, False),  # one cut off, one lost
        ({1: "cancelled", 2: "failure", 3: "success"}, False, True),  # a cut-off shard hides no failed claim
        ({1: "skipped", 2: "success", 3: "success"}, False, True),  # the refresh never ran: a setup step failed
        ({1: "", 2: "success", 3: "success"}, False, True),  # an empty marker says nothing
    ],
)
@pytest.mark.parametrize("result", ["success", "failure", "cancelled"])
def test_the_marker_separates_a_lost_shard_from_a_failed_claim(tmp_path, markers, lost, failed, result):
    d = tmp_path / "in"
    d.mkdir()
    for n, outcome in markers.items():
        (d / f"shard-{n}.done").write_text(outcome + "\n", encoding="utf-8")
    out = tmp_path / "out.txt"
    r = subprocess.run(
        ["bash", "-c", _script()],
        env={
            "PATH": "/usr/bin:/bin",
            "SHARDS": "1 2 3",
            "DETMUT_RESULT": result,
            "MARKER_DIR": str(d),
            "GITHUB_OUTPUT": str(out),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    verdict = f"lost={'true' if lost else 'false'}\nfailed={'true' if failed else 'false'}"
    assert out.read_text(encoding="utf-8").strip() == verdict
    assert ("::warning" in r.stdout) == lost


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="needs bash on linux (#7312)")
def test_a_skipped_det_mutation_job_still_fails_the_gate(tmp_path):
    out = tmp_path / "out.txt"
    env = {"PATH": "/usr/bin:/bin", "SHARDS": "1 2 3", "DETMUT_RESULT": "skipped", "MARKER_DIR": str(tmp_path)}
    subprocess.run(["bash", "-c", _script()], env={**env, "GITHUB_OUTPUT": str(out)}, check=True, capture_output=True)
    assert "failed=true" in out.read_text(encoding="utf-8")


def _put_in_place_script():
    lines = _text().splitlines()
    start = next(
        i for i, ln in enumerate(lines) if ln.strip() == "- name: Put the renewed det mutation ledgers in place (#5862)"
    )
    i = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    body = []
    for ln in lines[i + 1 :]:
        if ln.strip() and not ln.startswith(" " * 10):
            break
        body.append(ln[10:])
    return "\n".join(body)


def _run_put_in_place(tmp_path, files, symlink=None):
    temp = tmp_path / "tmp"
    base = temp / "detmut-in"
    ledgers = base / "records" / "tests" / "equivalence" / "det_mutation"
    ledgers.mkdir(parents=True)
    for rel in files:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text("{}", encoding="utf-8")
    if symlink:
        (base / symlink).symlink_to(base)
    dest = tmp_path / "gitgalaxy" / "tests" / "equivalence" / "det_mutation"
    dest.mkdir(parents=True)
    tools = tmp_path / "gitgalaxy" / "tests" / "tools"  # copies: the step runs `det_mutation.py adopt` (#11193)
    tools.mkdir(parents=True)
    for name in ("det_mutation.py", "job_cores.py"):
        shutil.copy(Path(__file__).parent / name, tools / name)
    bin_dir = tmp_path / "bin"  # the step calls `python`; a system interpreter's own directory only has `python3`
    bin_dir.mkdir()
    shim = bin_dir / "python"
    shim.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n', encoding="utf-8")
    shim.chmod(0o755)
    r = subprocess.run(
        ["bash", "-c", _put_in_place_script()],
        env={"PATH": f"{bin_dir}:/usr/bin:/bin", "RUNNER_TEMP": str(temp)},
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    return r, dest


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="needs bash on linux (#7312)")
def test_the_shard_markers_do_not_fail_the_put_in_place_filter(tmp_path):
    """The 2026-11-16 shape: markers share the artifact dir with the ledgers and the filter rejected them."""
    files = ["shard-1.done", "shard-2.done", "records/tests/equivalence/det_mutation/case.json"]
    r, dest = _run_put_in_place(tmp_path, files)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (dest / "case.json").is_file()


@pytest.mark.skipif(sys.platform != "linux" or shutil.which("bash") is None, reason="needs bash on linux (#7312)")
@pytest.mark.parametrize(
    ("files", "symlink"),
    [
        (["stray.txt"], None),
        (["shard-1.done.sh"], None),
        (["other.done"], None),
        ([], "link.json"),
    ],
)
def test_the_put_in_place_filter_still_rejects_anything_else(tmp_path, files, symlink):
    r, _ = _run_put_in_place(tmp_path, files, symlink)
    assert r.returncode == 1
    assert "unexpected files in the artifact" in r.stdout
