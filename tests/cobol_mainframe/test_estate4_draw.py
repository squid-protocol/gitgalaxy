"""estate4_draw: selection arithmetic, allow-list, committed request log, heuristics."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import estate4_draw as e4  # noqa: E402

LOG = ROOT / "docs" / "language_status" / "estate4_candidates_requests.json"
CANDS = ROOT / "docs" / "language_status" / "estate4_candidates.json"


def _fake() -> list[dict]:
    return [
        {"full_name": "a/one", "weight": 1},
        {"full_name": "b/two", "weight": 3},
        {"full_name": "c/three", "weight": 2},
    ]


def test_selection_walks_cumulative_weights():
    cands = _fake()  # cumulative: a 0, b 1-3, c 4-5, total 6
    expected = {0: "a/one", 1: "b/two", 3: "b/two", 4: "c/three", 5: "c/three"}
    for idx, name in expected.items():
        seed = format(6 * 1000 + idx, "064x")  # int(seed,16) mod 6 == idx
        got_idx, total, win = e4.select(cands, seed)
        assert (got_idx, total, win["full_name"]) == (idx, 6, name)


def test_seed_is_sha256_of_randomness_plus_candidates_hash():
    data = b'{"candidates": []}'
    rnd = "ab" * 32
    want = hashlib.sha256((rnd + hashlib.sha256(data).hexdigest()).encode()).hexdigest()
    assert e4.compute_seed(rnd, data) == want
    cands = _fake()
    _, _, win = e4.select(cands, want)
    assert win in cands


def test_target_round_arithmetic():
    r = e4.round_for_time(e4.TARGET_TIME)
    assert e4.round_time(r) >= e4.TARGET_TIME
    assert e4.round_time(r - 1) < e4.TARGET_TIME
    assert e4.round_time(1) == dt.datetime.fromtimestamp(e4.DRAND_GENESIS, tz=dt.timezone.utc)
    assert r == 6531446


@pytest.mark.parametrize(
    "url",
    [
        "https://api.github.com/repos/o/r/contents/x.cbl",
        "https://api.github.com/repos/o/r/readme",
        "https://api.github.com/repos/o/r/git/blobs/abc",
        "https://raw.githubusercontent.com/o/r/main/x",
        "https://api.github.com/search/code?q=x",
        "https://api.github.com/repos/o/r/git/trees/main",
        "https://api.github.com/repos/o/r/git/blobs/" + "a" * 40,
        "https://api.github.com/repos/o/r/git/commits/main",
        "https://api.github.com/repos/o/r/git/commits/" + "a" * 40 + "/comments",
        "https://api.github.com/repos/o/r/commits/main",
        "https://api.github.com/repos/o/r/git/ref/tags/v1",
    ],
)
def test_allow_list_blocks_content_endpoints(url):
    assert not e4.is_allowed("GET", url)


def test_allow_list_permits_metadata_endpoints():
    ok = [
        "https://api.github.com/search/repositories?q=language%3ACOBOL&per_page=1",
        "https://api.github.com/repos/o/r.github.io",
        "https://api.github.com/repos/o/r/languages",
        "https://api.github.com/repos/o/r/license",
        "https://api.github.com/repos/o/r/git/trees/main?recursive=1",
        "https://api.github.com/users/o",
        "https://api.github.com/repos/o/r/git/ref/heads/main",
        "https://api.github.com/repos/o/r/git/commits/" + "a" * 40,
    ]
    assert all(e4.is_allowed("GET", u) for u in ok)
    assert not e4.is_allowed("POST", ok[0])


def test_client_refuses_forbidden_request_before_any_network():
    client = e4.ApiClient("t", Path("/nonexistent/cache.json"))
    with pytest.raises(PermissionError):
        client.get("/repos/o/r/contents/a")


def test_committed_request_log_has_no_forbidden_endpoint():
    if not LOG.exists():
        pytest.skip("no request log committed yet")
    entries = json.loads(LOG.read_text())
    assert entries, "empty log"
    assert e4.forbidden_in_log(entries) == []


def test_committed_candidates_are_sorted_and_weights_consistent():
    if not CANDS.exists():
        pytest.skip("no candidates committed yet")
    doc = json.loads(CANDS.read_text())
    names = [c["full_name"] for c in doc["candidates"]]
    assert names == sorted(names)
    assert all(c["weight"] == 1 + c["foreign"] + c["hard"] for c in doc["candidates"])
    assert doc["total_weight"] == sum(c["weight"] for c in doc["candidates"])
    assert all(c["license"] in e4.OK_LICENSES for c in doc["candidates"])


def test_foreign_and_hard_heuristics():
    assert e4.compute_foreign("Sistema de cadastro para clientes", [], [], None) == 1
    assert e4.compute_foreign("Banking sample application", [], ["a/b.cbl"], "Austin, TX") == 0
    assert e4.compute_foreign("x", [], ["src/é.cbl"], "Sao Paulo, Brazil") == 2
    assert e4.location_foreign("Dublin, Ireland") is False
    assert e4.location_foreign("Bangalore") is True
    assert e4.compute_hard(["jcl/a.txt", "x.pli", "asm/y.s", "z.sql"], 60) == 5
    assert e4.compute_hard(["a.cbl"], 3) == 0


def test_burned_overlap_threshold():
    burned = {"e": ["a", "b", "c"]}
    assert e4.burned_overlap(["a", "x", "y"], burned)[0] == pytest.approx(1 / 3)
    assert e4.burned_overlap([], burned)[0] == 0.0


def test_batch_rule4_jcl_evidence_from_file_names():
    assert e4.jcl_evidence(["jcl/run.txt"]) == 1
    assert e4.jcl_evidence(["src/A.JCL", "proc/b.proc", "c.prc"]) == 3
    assert e4.jcl_evidence(["src/a.cbl", "maps/a.bms", "jcl.txt", "x/jclish/a.cbl"]) == 0
    assert e4.tree_stats(["a.cbl", "j/a.jcl"])["jcl"] == 1


def test_cics_tree_is_not_mistaken_for_batch():
    stats = e4.tree_stats(["a.cbl", "m.bms", "r.csd"])
    assert stats["bms"] + stats["csd"] == 2
    assert stats["jcl"] == 0


def test_kind_outputs_are_separate_and_cics_is_unchanged():
    assert e4.kind_paths("cics") == (e4.CANDIDATES_JSON, e4.REQUEST_LOG)
    assert e4.kind_paths("batch")[0] != e4.CANDIDATES_JSON
    assert e4.kind_paths("batch")[1] != e4.REQUEST_LOG
    assert e4.kind_paths("ims")[0] not in (e4.CANDIDATES_JSON, e4.BATCH_CANDIDATES_JSON)
    assert e4.kind_paths("ims")[1] not in (e4.REQUEST_LOG, e4.BATCH_REQUEST_LOG)
    with pytest.raises(ValueError):
        e4.kind_paths("hdam")


def test_ims_rule4_evidence_from_file_names_only():
    assert e4.ims_evidence(["db/PAUTBPCB.PSB", "x/a.dbd", "b.dbdgen", "c.psbgen"]) == 4
    assert e4.ims_evidence(["ims/a.txt", "psb/b", "src/dbd/c.cbl"]) == 3
    assert e4.ims_evidence(["src/a.cbl", "jcl/run.jcl", "maps/a.bms", "imsish/a.cbl", "x/psbx.cbl"]) == 0
    stats = e4.tree_stats(["a.cbl", "j/a.psb"])
    assert stats["ims"] == 1 and stats["jcl"] == 0


def test_ims_build_refuses_without_owner_approval(capsys):
    args = e4.argparse.Namespace(kind="ims", approved_by_owner=False, cache="/nonexistent")
    assert e4.cmd_build(args) == 6
    assert "ims build refused" in capsys.readouterr().err


def test_batch_allow_list_still_blocks_content_endpoints():
    assert not e4.is_allowed("GET", e4.API + "/repos/o/r/contents/a.jcl")
    assert not e4.is_allowed("GET", e4.API + "/search/code?q=jcl")


def test_batch_build_refuses_without_owner_approval(capsys):
    args = e4.argparse.Namespace(kind="batch", approved_by_owner=False, cache="/nonexistent")
    assert e4.cmd_build(args) == 6
    assert "refused" in capsys.readouterr().err


def test_draw_exclude_removes_earlier_winners_and_keeps_the_full_file_seed(tmp_path, monkeypatch, capsys):
    cand_file = tmp_path / "cands.json"
    cand_file.write_text(json.dumps({"candidates": [{**c, "default_branch_sha": "0" * 40} for c in _fake()]}))
    sig = "cd" * 48
    rnd = {"signature": sig, "randomness": hashlib.sha256(bytes.fromhex(sig)).hexdigest()}
    info = {"hash": e4.CHAIN_HASH, "genesis_time": e4.DRAND_GENESIS, "period": e4.DRAND_PERIOD}
    monkeypatch.setattr(e4, "http_json", lambda url: info if url.endswith("/info") else rnd)
    monkeypatch.setattr(e4, "kind_paths", lambda kind: (cand_file, tmp_path / "log.json"))
    full_seed = e4.compute_seed(rnd["randomness"], cand_file.read_bytes())
    first = e4.select(_fake(), full_seed)[2]["full_name"]

    args = e4.argparse.Namespace(round=1, kind="batch", exclude=[first.upper()])
    assert e4.cmd_draw(args) == 0
    out = capsys.readouterr().out
    rest = [c for c in _fake() if c["full_name"] != first]
    assert f"seed               : {full_seed}" in out
    assert f"winner             : {e4.select(rest, full_seed)[2]['full_name']}" in out
    assert f"total weight       : {sum(c['weight'] for c in rest)}" in out


def test_committed_batch_candidates_are_sorted_and_weights_consistent():
    cands = e4.kind_paths("batch")[0]
    if not cands.exists():
        pytest.skip("no batch candidates committed yet")
    doc = json.loads(cands.read_text())
    names = [c["full_name"] for c in doc["candidates"]]
    assert names == sorted(names)
    assert all(c["weight"] == 1 + c["foreign"] + c["hard"] for c in doc["candidates"])
    assert doc["total_weight"] == sum(c["weight"] for c in doc["candidates"])
    assert all(c["license"] in e4.OK_LICENSES and c["jcl_files"] >= 1 for c in doc["candidates"])


def test_committed_batch_request_log_has_no_forbidden_endpoint():
    log = e4.kind_paths("batch")[1]
    if not log.exists():
        pytest.skip("no batch request log committed yet")
    assert e4.forbidden_in_log(json.loads(log.read_text())) == []


def test_ims_draw_never_lists_a_repo_held_back_for_cics_or_batch():
    held = e4.held_back_blind_repos()
    cics = {c["full_name"].lower() for c in json.loads(e4.CANDIDATES_JSON.read_text())["candidates"]}
    batch = {c["full_name"].lower() for c in json.loads(e4.BATCH_CANDIDATES_JSON.read_text())["candidates"]}
    assert held == cics | batch
    assert len(cics) == 17


def test_access_denied_is_wholesale_refusal_not_a_few_private_repos():
    assert not e4.access_denied(0, 0)
    assert not e4.access_denied(3, 1000)  # a few repos went private
    assert e4.access_denied(5, 5) and e4.access_denied(600, 1000)
    assert not e4.access_denied(4, 4)  # too few to call a pattern


def test_build_stops_with_exit_7_and_writes_nothing_when_every_repo_lookup_is_403(tmp_path, monkeypatch, capsys):
    items = [
        {
            "full_name": f"o/r{i}",
            "fork": False,
            "private": False,
            "owner": {"login": "o"},
            "license": {"spdx_id": "MIT"},
        }
        for i in range(60)
    ]
    wrote: list[str] = []

    class Denied:
        def __init__(self, *a, **k):
            self.log: list = []

        def get(self, path):
            self.log.append({"url": path, "status": 403})
            return 403, {"message": "not enabled for this session"}

        def save(self):
            pass

    monkeypatch.setattr(e4.subprocess, "run", lambda *a, **k: e4.argparse.Namespace(stdout="tok"))
    monkeypatch.setattr(e4, "ApiClient", Denied)
    monkeypatch.setattr(e4, "shards", lambda *a: [(None, None, len(items))])
    monkeypatch.setattr(e4, "search_all", lambda *a: items)
    monkeypatch.setattr(e4, "kind_paths", lambda kind: (tmp_path / "c.json", tmp_path / "log.json"))
    monkeypatch.setattr(e4.Path, "write_text", lambda self, *a, **k: wrote.append(str(self)))
    args = e4.argparse.Namespace(kind="ims", approved_by_owner=True, cache=str(tmp_path / "cache.json"))
    assert e4.cmd_build(args) == 7
    assert "ACCESS DENIED" in capsys.readouterr().err
    assert wrote == []
