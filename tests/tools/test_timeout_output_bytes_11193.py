"""A subprocess step that times out reports 124 with its output as text (#11193): `TimeoutExpired` carries the streams
as bytes even when the call asked for text, and the harness added a str message to them (`TypeError`)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO_ROOT))

import equivalence_common as common  # noqa: E402
import equivalence_java  # noqa: E402
import porting_loop  # noqa: E402

STREAMS = [(b"out \xc3\xa9", b"err"), ("out é", "err"), (None, None)]


def _times_out(monkeypatch: pytest.MonkeyPatch, out: bytes | str | None, err: bytes | str | None) -> None:
    def run(cmd, **kwargs):
        if list(cmd[:2]) == ["docker", "rm"]:
            return subprocess.CompletedProcess(cmd, 0)
        raise subprocess.TimeoutExpired(cmd, 1, output=out, stderr=err)

    monkeypatch.setattr(subprocess, "run", run)


def _assert_reported(done: subprocess.CompletedProcess[str], out: bytes | str | None) -> None:
    assert done.returncode == 124
    assert done.stdout == ("" if out is None else "out é")
    assert "timed out after" in done.stderr
    assert done.stderr.startswith("err" if out is not None else "")
    assert "b'" not in done.stderr


@pytest.mark.parametrize(("out", "err"), STREAMS)
def test_direct_java_run(monkeypatch, tmp_path, out, err):
    monkeypatch.setattr(equivalence_java, "_direct_parts", lambda project, shell: (tmp_path, "cp"))
    _times_out(monkeypatch, out, err)
    _assert_reported(equivalence_java._run_direct(tmp_path, "", {}), out)


@pytest.mark.parametrize(("out", "err"), STREAMS)
def test_docker_run(monkeypatch, tmp_path, out, err):
    _times_out(monkeypatch, out, err)
    _assert_reported(common._docker_run(tmp_path, "image", ()), out)


@pytest.mark.parametrize(("out", "err"), STREAMS)
def test_docker_exec(monkeypatch, tmp_path, out, err):
    session = common.CobolSession(tmp_path)
    session.id = "cid"  # the container is up: no `docker run -d`
    monkeypatch.setattr(session, "close", lambda: None)
    work = tmp_path / "step"
    work.mkdir()
    _times_out(monkeypatch, out, err)
    _assert_reported(session.exec_step(work), out)


@pytest.mark.parametrize(("out", "err"), STREAMS)
def test_porting_loop_run(monkeypatch, tmp_path, out, err):
    _times_out(monkeypatch, out, err)
    _assert_reported(porting_loop._run(["cmd"], tmp_path / "log"), out)
