"""session_usage: a transcript's usage counted once per API message, priced, and attributed to one agent (#10922)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import record_language_cost as rlc  # noqa: E402
import session_usage as su  # noqa: E402

SESSION = "0000-abcd"


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv(su.SESSION_ENV, SESSION)
    return tmp_path / "config" / "projects" / "slug"


def _message(mid: str, at: str, model: str = "claude-sonnet-5-5", content: list | None = None, **usage):
    base = {"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 1000,
            "cache_creation_input_tokens": 200}  # fmt: skip
    msg = {"id": mid, "model": model, "usage": {**base, **usage}, "content": content or []}
    return {"type": "assistant", "timestamp": f"2026-01-01T{at}Z", "message": msg}


def _write(path: Path, rows: list, tail: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail, encoding="utf-8")
    return path


def _call(command: str, tool_id: str = "t1"):
    return _message("m" + tool_id, "10:00:00", content=[{"type": "tool_use", "id": tool_id, "input": command}])


def test_a_message_on_several_lines_counts_once_and_a_partial_line_is_skipped(tmp_path):
    rows = [_message("a", "10:00:00", output_tokens=1), _message("a", "10:00:01", output_tokens=10)]
    path = _write(tmp_path / "t.jsonl", rows, tail='{"type": "assist')
    used = su.totals(su.messages([path, path]))
    assert (used["input"], used["output"], used["cache_read"], used["cache_write_5m"]) == (100, 10, 1000, 200)
    # 100 x 2 + 200 x 2.5 + 1000 x 0.1 + 10 x 10, per million
    assert used["usd"] == round((200 + 500 + 100 + 100) / 1e6, 4)


def test_the_window_excludes_the_start_and_includes_the_end(tmp_path):
    path = _write(tmp_path / "t.jsonl", [_message(m, f"10:0{i}:00") for i, m in enumerate("abc")])
    since, until = su.parse_time("2026-01-01T10:00:00Z"), su.parse_time("2026-01-01T10:01:00Z")
    assert su.totals(su.messages([path]), since, until)["output"] == 10


def test_one_hour_cache_writes_cost_more_and_long_haiku_prompts_change_rate(tmp_path):
    hour = {"cache_creation": {"ephemeral_1h_input_tokens": 200, "ephemeral_5m_input_tokens": 0}}
    path = _write(tmp_path / "t.jsonl", [_message("a", "10:00:00", **hour)])
    (m,) = su.messages([path])
    assert (m["cache_write_1h"], m["cache_write_5m"]) == (200, 0)
    assert su.cost(m) == pytest.approx((200 + 800 + 100 + 100) / 1e6)
    short = {**m, "model": "claude-haiku-5-5"}
    assert su.cost({**short, "input": 200_000}) > 5 * su.cost({**short, "input": 90_000})
    assert su.cost({**m, "model": "claude-sonnet-5-5-20260101"}) == su.cost(m)


def test_an_unpriced_model_keeps_its_tokens_and_an_empty_synthetic_one_is_dropped(tmp_path):
    empty = dict.fromkeys(
        ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"), 0
    )
    rows = [_message("a", "10:00:00"), _message("b", "10:00:01", model="other-model"),
            _message("c", "10:00:02", model="<synthetic>", **empty)]  # fmt: skip
    used = su.totals(su.messages([_write(tmp_path / "t.jsonl", rows)]))
    assert used["output"] == 20 and used["usd"] is None
    assert used["unpriced_models"] == ["other-model"] and "<synthetic>" not in used["models"]


def test_the_transcript_is_the_one_waiting_on_this_command(config):
    main = _write(config / f"{SESSION}.jsonl", [_call("java_cleanup prove other")])
    sub = _write(config / SESSION / "subagents" / "agent-1.jsonl", [_call("java_cleanup prove case-a")])
    assert su.locate(("java_cleanup", "case-a")) == (sub, "")
    assert su.locate(("java_cleanup", "other")) == (main, "")


def test_parallel_agents_are_never_guessed_between(config):
    _write(config / f"{SESSION}.jsonl", [_call("ls")])
    for n in (1, 2):
        _write(config / SESSION / "subagents" / f"agent-{n}.jsonl", [_call("java_cleanup prove case-a")])
    for needles in (("java_cleanup", "case-a"), ("java_cleanup", "case-b")):
        path, why = su.locate(needles)
        assert path is None and "cannot tell" in why


def test_an_answered_call_is_not_pending_and_a_lone_session_needs_no_call(config):
    result = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}}
    main = _write(config / f"{SESSION}.jsonl", [_call("java_cleanup case-a"), result])
    assert su._pending_calls(main) == []
    assert su.locate(("java_cleanup", "case-a")) == (main, "")


@pytest.mark.parametrize("session", [None, "../../etc", "9999"])
def test_no_session_or_no_transcript_gives_the_reason(monkeypatch, session):
    if session is None:
        monkeypatch.delenv(su.SESSION_ENV)
    else:
        monkeypatch.setenv(su.SESSION_ENV, session)
    path, why = su.locate(("java_cleanup",))
    assert path is None and why


def test_the_language_cost_ledger_counts_a_repeated_message_once(tmp_path):
    rows = [_message("a", "10:00:00"), _message("a", "10:01:00")]
    out = rlc.analyze([str(_write(tmp_path / "t.jsonl", rows))])
    assert (out["output_tokens"], out["fresh_tokens"], out["cache_read_tokens"]) == (10, 300, 1000)
    assert out["elapsed_min"] == 1.0 and out["unpriced_models"] == []
