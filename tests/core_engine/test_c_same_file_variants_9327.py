"""#9327: a C file that defines one name twice does it under `#if` / `#else` (libuv `uv__pending_cas` in
uv-common.c keeps the fallback body last, `uv_thread_getaffinity` in thread.c keeps the real one first). The
source cannot say which body a build links, so a call from that file is an ambiguous `tie`, not a confident
`file` edge (libclang disagreed with the first-definition pick on 9 libuv edges). Other languages are unchanged."""

import pytest

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, RESOLUTION_OF_STEP, resolve_calls


def _fn(name: str, line: int, calls: list[str] | None = None) -> dict:
    return {
        "name": name,
        "start_line": line,
        "loc": 3,
        "calls_out_to": calls or [],
        "calls_out_qualifiers": {c: [""] for c in calls or []},
    }


def _files(lang: str, ext: str, variants: list[int]) -> list[dict]:
    funcs = [_fn("pending_cas", ln) for ln in variants] + [_fn("send", 100, ["pending_cas"])]
    return [{"path": f"src/common.{ext}", "lang_id": lang, "functions": funcs}]


def _row(files: list[dict]) -> dict:
    sites, _ = resolve_calls(files)
    (row,) = [s for s in sites if s["callee"] == "pending_cas"]
    return row


@pytest.mark.parametrize("variants", [[10, 30], [10, 20, 30]])
def test_c_same_file_variants_are_a_tie_not_a_confident_edge(variants):
    row = _row(_files("c", "c", variants))
    assert row["step"] == "tie"
    assert RESOLUTION_OF_STEP[row["step"]] not in CONFIDENT_RESOLUTIONS


def test_c_single_definition_stays_a_file_edge():
    row = _row(_files("c", "c", [10]))
    assert (row["step"], row["dst_line"]) == ("file", 10)
    assert row["resolution"] in CONFIDENT_RESOLUTIONS


def test_c_variants_in_another_file_do_not_tie_the_caller_elsewhere():
    files = _files("c", "c", [10, 30])
    files.append({"path": "src/other.c", "lang_id": "c", "functions": [_fn("caller", 1, ["pending_cas"])]})
    sites, _ = resolve_calls(files)
    (row,) = [s for s in sites if s["callee"] == "pending_cas" and s["src_path"] == "src/other.c"]
    assert row["step"] == "unique"


def test_cpp_same_name_definitions_are_overloads_not_a_c_tie():
    row = _row(_files("cpp", "cpp", [10, 30]))
    assert row["step"] != "tie"
