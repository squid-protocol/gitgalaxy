"""#11762: evidence.tree_snapshot() -- a report build reads each shared file once, not once per case.

The Full Suite Gate's Windows runners lost a test worker to the per-test timeout: one evidence-report build re-read the
harness, oracle and generator files for every ledgered case (238,000 reads of 1,000 files). The guard here counts
reads, not seconds."""

from __future__ import annotations

import hashlib
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_coverage_ledger as dcl  # noqa: E402
import evidence as ev  # noqa: E402
import proof_blockers as pb  # noqa: E402


@pytest.fixture
def reads(monkeypatch):
    """Path -> how often its bytes were read."""
    seen: Counter = Counter()
    real = Path.read_bytes

    def counted(self):
        seen[self] += 1
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", counted)
    return seen


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "REPO_ROOT", tmp_path)
    (tmp_path / "a").write_bytes(b"one")
    (tmp_path / "b").write_bytes(b"two")
    return tmp_path


def _sha(*pairs):
    return hashlib.sha256(b"".join(p + b"\0" + d + b"\0" for p, d in pairs)).hexdigest()


def test_each_file_is_read_once_however_many_digests_hold_it(tree, reads):
    with ev.tree_snapshot():
        assert ev.tree_sha256(["b", "a"]) == _sha((b"a", b"one"), (b"b", b"two"))
        assert ev.tree_sha256(["a"]) == _sha((b"a", b"one"))
        assert ev.tree_sha256(["a", "b"]) == _sha((b"a", b"one"), (b"b", b"two"))
    assert reads == {tree / "a": 1, tree / "b": 1}


def test_an_edit_is_seen_once_the_block_ends_and_an_inner_block_does_not_end_it(tree, reads):
    with ev.tree_snapshot():
        before = ev.tree_sha256(["a"])
        with ev.tree_snapshot():
            (tree / "a").write_bytes(b"new")
            assert ev.tree_sha256(["a"]) == before
        assert ev.tree_sha256(["a"]) == before  # the outer block still holds
    assert ev.tree_sha256(["a"]) == _sha((b"a", b"new"))


def test_outside_a_block_nothing_is_cached(tree, reads):
    ev.tree_sha256(["a"])
    (tree / "a").write_bytes(b"new")
    assert ev.tree_sha256(["a"]) == _sha((b"a", b"new"))
    assert reads[tree / "a"] == 2


def test_an_error_inside_a_block_still_drops_the_reads(tree):
    with pytest.raises(ValueError, match="boom"), ev.tree_snapshot():
        ev.tree_sha256(["a"])
        int("boom")
    (tree / "a").write_bytes(b"new")
    assert ev.tree_sha256(["a"]) == _sha((b"a", b"new"))


def test_a_callers_own_reader_is_never_cached_or_served_from_the_tree(tree):
    with ev.tree_snapshot():
        ev.tree_sha256(["a"])
        assert ev.tree_sha256(["a"], lambda p: b"at a commit") == _sha((b"a", b"at a commit"))
        assert ev.tree_sha256(["a"]) == _sha((b"a", b"one"))


def test_a_block_gives_the_same_fingerprints_as_the_tree_for_each_kind_of_target():
    targets = ev.targets()
    picked = [
        next(t for t in targets if t.kind != "crucible" and not t.db2),
        next(t for t in targets if t.db2),
        next(t for t in targets if t.kind == "crucible"),
    ]
    plain = [ev.compute_inputs(t) for t in picked]
    with ev.tree_snapshot():
        cached = [ev.compute_inputs(t) for t in picked]
    assert cached == plain


def test_reading_the_ledger_reads_no_file_twice(reads):
    cases = sorted(dcl.load())[:12]  # enough to share every common harness / generator file
    reads.clear()
    pb.ledger_readings(cases)
    repeated = {str(p): n for p, n in reads.items() if n > 1}
    assert reads and not repeated
