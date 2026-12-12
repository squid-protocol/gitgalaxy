#!/usr/bin/env python3
"""Tokens and dollars of a Claude Code session, read from its transcript (#10922, feeds #10920).

A session writes ``<config>/projects/<slug>/<session id>.jsonl`` and, for each subagent,
``<config>/projects/<slug>/<session id>/subagents/agent-*.jsonl`` (``<config>`` is ``$CLAUDE_CONFIG_DIR``
or ``~/.claude``; the id is in ``$CLAUDE_CODE_SESSION_ID``). One API message is written on several
lines with the same ``message.id`` and the same usage, so usage is counted once per id.

A library: ``java_cleanup.py`` and ``record_language_cost.py`` use it. To read this session::

    python tests/tools/session_usage.py [--since 2026-01-01T00:00:00Z]

Dollars are list prices per model (PRICES, from the claude-api skill). A model that is not in the
table keeps its token counts and has no dollar figure; nothing is estimated for it.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

SESSION_ENV = "CLAUDE_CODE_SESSION_ID"

# model: (input USD / 1M, output USD / 1M, cache read as a multiple of input)
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.025),
    "claude-mythos-5-2": (8.0, 40.0, 0.025),
    "claude-fable-5-1": (10.0, 50.0, 0.025),
    "claude-mythos-5-1": (10.0, 50.0, 0.025),
    "claude-fable-5": (10.0, 50.0, 0.1),
    "claude-mythos-5": (10.0, 50.0, 0.1),
    "claude-opus-5-5": (4.0, 20.0, 0.05),
    "claude-opus-5": (5.0, 25.0, 0.1),
    "claude-opus-4-8": (5.0, 25.0, 0.1),
    "claude-opus-4-7": (5.0, 25.0, 0.1),
    "claude-opus-4-6": (5.0, 25.0, 0.1),
    "claude-sonnet-5-5": (2.0, 10.0, 0.05),
    "claude-sonnet-5": (2.0, 10.0, 0.1),
    "claude-sonnet-4-6": (3.0, 15.0, 0.1),
    "claude-haiku-5-5": (0.10, 0.50, 0.1),
    "claude-haiku-4-5": (1.0, 5.0, 0.1),
}
# (prompt tokens above which the rate card changes, input, output), chosen per request
LONG_PROMPT = {"claude-haiku-5-5": (100_000, 0.50, 2.50)}
FAST = {"claude-opus-5-5": (8.0, 40.0)}
CACHE_WRITE_5M = 1.25
CACHE_WRITE_1H = 2.0
COUNTS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")


def parse_time(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def now() -> str:
    return dt.datetime.now(dt.UTC).isoformat()


def lines(path: Path):
    """The transcript's JSON objects; a partial or non-JSON line (one still being written) is skipped."""
    with open(path, encoding="utf-8", errors="backslashreplace") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def _counts(usage: dict) -> dict:
    split = usage.get("cache_creation") or {}
    hour = split.get("ephemeral_1h_input_tokens") or 0
    written = usage.get("cache_creation_input_tokens") or 0
    return {
        "input": usage.get("input_tokens") or 0,
        "cache_write_5m": max(written - hour, 0),
        "cache_write_1h": hour,
        "cache_read": usage.get("cache_read_input_tokens") or 0,
        "output": usage.get("output_tokens") or 0,
    }


def messages(paths) -> list[dict]:
    """One row per API message across ``paths``: model, time, speed and token counts."""
    seen: dict = {}
    for path in paths:
        for n, row in enumerate(lines(Path(path))):
            msg = row.get("message")
            if not isinstance(msg, dict) or not msg.get("usage") or not msg.get("model"):
                continue
            key = msg.get("id") or (str(path), n)
            counts = _counts(msg["usage"])
            if key not in seen:
                when = parse_time(row["timestamp"]) if row.get("timestamp") else None
                seen[key] = {"model": msg["model"], "at": when, "speed": msg["usage"].get("speed"), **counts}
            else:
                for name in COUNTS:
                    seen[key][name] = max(seen[key][name], counts[name])
    return [m for m in seen.values() if any(m[name] for name in COUNTS)]


def cost(message: dict) -> float | None:
    """USD for one message, or None for a model (or speed) the table does not price."""
    model = re.sub(r"(-\d{8})?(\[1m\])?$", "", message["model"])
    if model not in PRICES:
        return None
    price_in, price_out, read_mult = PRICES[model]
    if message.get("speed") == "fast":
        if model not in FAST:
            return None
        price_in, price_out = FAST[model]
    if model in LONG_PROMPT:
        limit, long_in, long_out = LONG_PROMPT[model]
        if sum(message[name] for name in COUNTS if name != "output") > limit:
            price_in, price_out = long_in, long_out
    writes = message["cache_write_5m"] * CACHE_WRITE_5M + message["cache_write_1h"] * CACHE_WRITE_1H
    prompt = message["input"] + writes + message["cache_read"] * read_mult
    return (prompt * price_in + message["output"] * price_out) / 1e6


def totals(rows: list[dict], since: dt.datetime | None = None, until: dt.datetime | None = None) -> dict:
    """Token counts, dollars and models of the messages in ``(since, until]``."""
    out: dict = dict.fromkeys(COUNTS, 0)
    usd = 0.0
    models: set = set()
    unpriced: set = set()
    for m in rows:
        if (since or until) and m["at"] is None:
            continue
        if (since and m["at"] <= since) or (until and m["at"] > until):
            continue
        for name in COUNTS:
            out[name] += m[name]
        models.add(m["model"])
        price = cost(m)
        if price is None:
            unpriced.add(m["model"])
        else:
            usd += price
    out["usd"] = None if unpriced or not models else round(usd, 4)
    out["models"] = sorted(models)
    out["unpriced_models"] = sorted(unpriced)
    return out


def projects_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def transcripts(session: str) -> tuple[Path | None, list[Path]]:
    """The session's own transcript and its subagents', found by id (no guessing of the directory's slug)."""
    root = projects_dir()
    main = sorted(root.glob(f"*/{session}.jsonl"), key=lambda p: p.stat().st_mtime)
    return (main[-1] if main else None), sorted(root.glob(f"*/{session}/subagents/*.jsonl"))


def _pending_calls(path: Path) -> list[str]:
    """The inputs of the tool calls in ``path`` that have no result yet."""
    calls: dict = {}
    for row in lines(path):
        msg = row.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                calls[block.get("id")] = json.dumps(block.get("input"))
            elif block.get("type") == "tool_result":
                calls.pop(block.get("tool_use_id"), None)
    return list(calls.values())


def locate(needles: tuple[str, ...]) -> tuple[Path | None, str]:
    """The transcript of the agent running this command, or None and why.

    It is the one with an unanswered tool call that names every needle. With no such call, it is the
    session's own transcript only when there are no subagents: parallel agents are never charged to each other.
    """
    session = os.environ.get(SESSION_ENV, "")
    if not session:
        return None, f"no {SESSION_ENV}: not a Claude Code session"
    if not re.fullmatch(r"[0-9A-Za-z-]+", session):
        return None, f"{SESSION_ENV} is not a session id"
    main, subs = transcripts(session)
    if main is None:
        return None, "the session's transcript was not found"
    hits = [p for p in (main, *subs) if any(all(n in call for n in needles) for call in _pending_calls(p))]
    if len(hits) == 1:
        return hits[0], ""
    if not hits and not subs:
        return main, ""
    return None, f"cannot tell which of the session's {1 + len(subs)} transcripts ran this command"


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", help="ISO time; count only the messages after it")
    args = ap.parse_args(argv)
    path, why = locate(("session_usage",))
    if path is None:
        print(why)
        return 1
    print(json.dumps(totals(messages([path]), since=parse_time(args.since) if args.since else None)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
