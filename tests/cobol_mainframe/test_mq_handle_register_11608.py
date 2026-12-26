"""#11608: register W19 states IBM's contract for every message-handle call the engine names."""

import re
from pathlib import Path
from urllib.parse import urlsplit

from gitgalaxy.standards import mq as SPEC

ENTRY = Path(__file__).resolve().parents[2] / "docs" / "language_status" / "register" / "W19.md"


def _sections():
    text = ENTRY.read_text(encoding="utf-8").split("**Option structures.**")[0]
    parts = re.split(r"^\*\*(MQ\w+)\*\* \(", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def _failed_codes(section):
    listed = re.search(r"^- MQCC_FAILED: ([\d,\s]+)", section, re.M).group(1)
    return {int(code) for code in re.findall(r"\d+", listed)}


def test_w19_has_each_handle_call_with_the_parameters_the_translator_passes():
    sections = _sections()
    assert set(sections) == set(SPEC.HANDLE_CALLS)
    for call, section in sections.items():
        params = re.search(r"^- Parameters: `([^`]+)`", section, re.M).group(1)
        assert tuple(params.split(", ")) == SPEC.CALLS[call], call
        assert re.search(r"p\. \d+\)", section), call


def test_w19_lists_the_reasons_the_models_answer_and_cites_its_source():
    assert set(SPEC.HANDLE_REASONS) <= _failed_codes(_sections()["MQCRTMH"])
    urls = re.findall(r"https://[^\s)]+", ENTRY.read_text(encoding="utf-8"))
    assert any(urlsplit(url).hostname == "public.dhe.ibm.com" for url in urls)


def test_w19_has_an_option_structure_row_for_every_handle_call():
    table = ENTRY.read_text(encoding="utf-8").split("**Option structures.**")[1]
    rows = re.findall(r"^\| MQ\w+ \| ([\w, ]+) \| `\w+`[^|]*\| 1 \| (\d{4}) MQRC_\w+ \|$", table, re.M)
    sections = _sections()
    assert {call for calls, _ in rows for call in calls.split(", ")} == set(SPEC.HANDLE_CALLS)
    for calls, reason in rows:
        for call in calls.split(", "):
            assert int(reason) in _failed_codes(sections[call]), (call, reason)
