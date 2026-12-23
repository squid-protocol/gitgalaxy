"""#8033 Phase 3: a re-proof that moved only an evidence record's fingerprints and times is a receipt on `generated`,
not a record rewrite. The class: each receipt field alone gives a receipt, every claim and BLOCKING input rewrites the
record, a receipt that no longer describes the record is ignored, and the release gate still sees a quiet refresh."""

import copy
import json
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import evidence as ev  # noqa: E402
import release_evidence_gate as gate  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO / ".github" / "workflows"
LATER = "2999-01-01T00:00:00Z"
RECEIPTS_PATH = "tests/equivalence/evidence_receipts.json"


def _one_per_kind():
    """A committed record of each (kind, det sweep or not): batch, call, cics, crucible, det."""
    out = {}
    for t in [*ev.targets(), *ev.det_targets()]:
        rec = ev.committed(t)
        if rec and rec.get("proof"):
            out.setdefault((t.kind, rec["proof"].get("source") == ev.DET_SOURCE), rec)
    return out


KINDS = _one_per_kind()


@pytest.fixture(params=sorted(KINDS), ids=lambda k: f"{k[0]}{'-det' if k[1] else ''}")
def record(request):
    return copy.deepcopy(KINDS[request.param])


def moved(rec, path, value):
    """`rec` with the dotted `path` set to `value`, as a re-proof at a later time would write it."""
    new = copy.deepcopy(rec)
    node = new
    *parents, key = path.split(".")
    for name in parents:
        if not isinstance(node.get(name), dict):
            node[name] = {}
        node = node[name]
    node[key] = value
    return new


def test_each_receipt_field_alone_is_a_receipt_that_restores_it(record):
    fields = [field for field, _, _ in ev._slots(record)]
    assert "proof.at" in fields and "inputs" in fields
    for field in fields:
        if field == "inputs":  # the non-BLOCKING fingerprints; the BLOCKING ones are below
            value = {**record["inputs"], "harness": {"sha256": "f" * 64}, "digest": "e" * 64}
        else:
            value = LATER if field == "proof.at" else "moved"
        new = moved(record, field, value)
        receipt = ev.receipt_for(record, new)
        assert receipt is not None, field
        assert ev.receipt_applies(record, receipt) and ev.apply_receipt(record, receipt) == new, field


@pytest.mark.parametrize(
    "path",
    [
        "proof.verdict",
        "proof.runs",
        "proof.outputs",
        "proof.java_failed",
        "proof.det_mutation",
        "coverage.paragraphs",
        "coverage.branches",
        "coverage.uncovered_branches",
        "differences",
        "reach",
        "mutation",
        "port",
        "oracle.image.matches_pin",
        "oracle.assumptions",
        "provenance",
        "a_field_added_later",
    ],
)
def test_a_claim_that_moved_rewrites_the_record(record, path):
    assert ev.receipt_for(record, moved(record, path, "something else")) is None


@pytest.mark.parametrize("name", ev.BLOCKING)
def test_a_blocking_fingerprint_rewrites_the_record_and_voids_an_old_receipt(record, name):
    new = moved(record, "inputs", {**record["inputs"], name: {"sha256": "f" * 64}})
    assert ev.receipt_for(record, new) is None
    receipt = ev.receipt_for(record, record)
    assert not ev.receipt_applies(new, receipt)


def test_a_receipt_that_no_longer_describes_the_record_is_ignored(record):
    receipt = ev.receipt_for(record, moved(record, "proof.at", "2000-01-01T00:00:00Z"))
    assert not ev.receipt_applies(record, receipt), "older than the record"
    receipt = ev.receipt_for(record, moved(record, "proof.at", LATER))
    assert not ev.receipt_applies(moved(record, "proof.runs", 10_000), receipt), "taken for another claim"
    assert not ev.receipt_applies(record, {**receipt, "fields": None})


def test_only_a_det_record_takes_the_sweep_fields_as_receipts():
    for (_, det), rec in KINDS.items():
        new = moved(rec, "coverage.source", "det sweep at abc (det_coverage_ledger.py)")
        assert (ev.receipt_for(rec, new) is not None) is det


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """One record and the receipts file in a copy of the cases directory."""
    monkeypatch.setattr(ev, "CASES", tmp_path)
    monkeypatch.setattr(ev, "RECEIPTS", tmp_path / "evidence_receipts.json")
    rec = copy.deepcopy(KINDS[sorted(KINDS)[0]])
    path = tmp_path / "one" / "evidence.json"
    path.parent.mkdir()
    path.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    t = types.SimpleNamespace(key="one", record=path, db2=False, specs={})
    monkeypatch.setattr(ev, "targets", lambda: [t])
    monkeypatch.setattr(ev, "det_targets", lambda: [])
    return t, rec


def reproof(rec):
    new = moved(rec, "proof.at", LATER)
    new["inputs"] = {**new["inputs"], "digest": "e" * 64}
    new["proof"]["inputs_digest"] = "e" * 64
    return new


def test_keep_receipt_leaves_the_record_bytes_and_load_reads_the_new_values(tree):
    t, rec = tree
    before = t.record.read_bytes()
    ev.save(t, reproof(rec))
    assert ev.keep_receipt(t, before)
    assert t.record.read_bytes() == before
    assert ev.load(t)["proof"]["at"] == LATER and ev.committed(t)["proof"]["at"] == rec["proof"]["at"]


def test_a_receipt_keeps_a_signature_and_leaves_it_bound_to_the_old_digest(tree, monkeypatch):
    t, rec = tree
    monkeypatch.setattr(ev, "status", lambda *a, **k: {"status": "stale", "reasons": []})  # the tree is not under test
    monkeypatch.setattr(ev, "claim", lambda *a, **k: "the claim signed for")
    # signed through the one real writer: no test may name the record's signature key (test_no_tool_writes_an_approval)
    entry = ev.sign(t, "Jane Reviewer", "the pilot", "rejected", "not yet", interactive=True,
                    confirm=lambda prompt: "Jane Reviewer")  # fmt: skip
    before = t.record.read_bytes()
    assert ev.claim_digest(ev.committed(t)) == ev.claim_digest(rec)  # a signature is not part of the claim
    ev.save(t, reproof(ev.committed(t)))
    assert ev.keep_receipt(t, before)
    assert t.record.read_bytes() == before
    loaded = ev.load(t)
    assert [entry] in loaded.values() and entry["inputs_digest"] != loaded["inputs"]["digest"]


def test_keep_receipt_leaves_a_changed_claim_and_a_new_record_written(tree):
    t, rec = tree
    before = t.record.read_bytes()
    ev.save(t, moved(reproof(rec), "proof.verdict", "differs"))
    assert not ev.keep_receipt(t, before) and ev.committed(t)["proof"]["verdict"] == "differs"
    assert not ev.keep_receipt(t, None) and not ev.RECEIPTS.exists()


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"format": "other/1", "records": {"one": {}}}'])
def test_a_missing_or_unreadable_receipts_file_leaves_the_committed_record(tree, text):
    t, rec = tree
    assert ev.load(t) == rec
    ev.RECEIPTS.write_text(text, encoding="utf-8")
    assert ev.load(t) == rec


def test_merge_keeps_the_newest_prunes_the_useless_and_holds_the_stamp(tree, tmp_path):
    t, rec = tree
    shards = []
    for name, at in (("new", LATER), ("old", "2998-01-01T00:00:00Z")):
        records = {"one": ev.receipt_for(rec, moved(rec, "proof.at", at)), "gone": {"at": at}}
        shards.append(tmp_path / f"{name}.json")
        shards[-1].write_text(json.dumps({"format": ev.RECEIPTS_FORMAT, "records": records}), encoding="utf-8")
    assert ev.main(["receipts", *map(str, shards), "--refreshed", "a" * 40]) == 0
    held = ev.read_receipts_file()
    assert list(held["records"]) == ["one"] and held["records"]["one"]["at"] == LATER
    assert held["refreshed"]["commit"] == "a" * 40
    assert gate.parse_stamp(ev.RECEIPTS.read_bytes())[0] == "a" * 40
    ev.main(["receipts"])
    assert ev.read_receipts_file()["refreshed"] == held["refreshed"]
    ev.save(t, ev.load(t))  # the record now says what the receipt says: nothing left for it to add
    ev.main(["receipts"])
    assert ev.read_receipts_file()["records"] == {}


def test_refresh_with_receipts_writes_one_instead_of_the_record(tree, monkeypatch):
    t, rec = tree
    before = t.record.read_bytes()

    def prove(target, *a, **kw):
        ev.save(target, reproof(rec))
        return {"key": target.key, "status": {"status": "current", "reasons": []}}

    monkeypatch.setattr(ev, "prove", prove)
    monkeypatch.setattr(ev, "_selected", lambda args: [t])
    monkeypatch.setattr(ev, "write_pages", lambda: 0)
    monkeypatch.setattr(ev, "ledgered_facade_only", lambda key, record: None)
    ev.main(["refresh", "--receipts"])
    assert t.record.read_bytes() == before and ev.load(t)["proof"]["at"] == LATER
    ev.main(["refresh"])
    assert t.record.read_bytes() != before


# ---- the release gate ----------------------------------------------------------------------------------------------
DAY = 86400
T0 = 1_780_000_000


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def init(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@t")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    git(path, "commit", "-q", "--allow-empty", "-m", "seed")
    return git(path, "rev-parse", "HEAD")


def test_the_gate_takes_a_fresh_stamp_for_a_commit_in_the_tags_history(tmp_path):
    measured = init(tmp_path)
    now = int(git(tmp_path, "show", "-s", "--format=%ct", "HEAD"))
    assert not gate.check(tmp_path).ok
    v = gate.check(tmp_path, stamp=(measured, now - DAY))
    assert v.ok and v.measured == measured and f"evidence as of commit {measured}" in v.lines[0]
    assert not gate.check(tmp_path, stamp=(measured, now - 8 * DAY)).ok, "older than the limit"
    assert not gate.check(tmp_path, stamp=("0" * 40, now)).ok, "not an ancestor of the tag"


@pytest.mark.parametrize(
    "stamp",
    [None, {}, {"commit": "a" * 40}, {"commit": "abc", "at": LATER}, {"commit": "a" * 40, "at": "2026-01-01T00:00:00"}],
)
def test_a_malformed_stamp_is_no_stamp(stamp):
    assert gate.parse_stamp(json.dumps({"refreshed": stamp}).encode()) is None
    assert gate.parse_stamp(None) is None and gate.parse_stamp(b"junk") is None


def test_the_stamp_is_read_from_the_generated_branch_of_origin(tmp_path):
    origin, work = tmp_path / "origin", tmp_path / "work"
    measured = init(origin)
    git(tmp_path, "clone", "-q", str(origin), str(work))
    assert gate.published_stamp(work) is None, "no generated branch yet"
    git(origin, "checkout", "-q", "-b", "generated")
    path = origin / RECEIPTS_PATH
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"refreshed": {"commit": measured, "at": LATER}}), encoding="utf-8")
    git(origin, "add", "-f", RECEIPTS_PATH)
    git(origin, "commit", "-q", "-m", "publish")
    assert gate.published_stamp(work)[0] == measured
    assert gate.STAMP_PATH == RECEIPTS_PATH == ev.rel_path(ev.RECEIPTS)


# ---- the workflows -------------------------------------------------------------------------------------------------
def jobs(name):
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"]


def runs(job):
    return "\n".join(str(s.get("run", "")) for s in job["steps"])


def test_the_refresh_proves_with_receipts_merges_stamps_and_publishes_them():
    j = jobs("evidence-refresh.yml")
    for name in ("records", "db2-part"):
        text = runs(j[name])
        assert text.index(f"generated_branch.py fetch {RECEIPTS_PATH}") < text.index("--stale --receipts")
        assert "/receipts/" in text
    steps = j["refresh"]["steps"]
    names = [s.get("name", "") for s in steps]
    merge = names.index("Merge the evidence record receipts (#8033)")
    report = next(i for i, s in enumerate(steps) if s.get("id") == "report")
    stamp = names.index("Stamp a full refresh that needed nothing on main (#8033)")
    upload = names.index("Keep the evidence record receipts for the publish job")
    assert merge < report < stamp < upload
    for condition in ("pull-request-number == ''", "outputs.skipped == '0'", "!github.event.inputs.keys",
                      "needs.db2.result == 'success'", "needs.sweep.result == 'success'"):  # fmt: skip
        assert condition in steps[stamp]["if"]
    assert RECEIPTS_PATH in runs(j["publish-report"])
    cpr = next(s for s in steps if s.get("id") == "cpr")
    assert "receipts" not in cpr["with"]["add-paths"]


# a refresh command that writes a record or ledger the bot PR commits, with how many places in the workflow run it
RECEIPT_WRITERS = {
    r"\bevidence\.py refresh ": 2,  # the `records` and `db2-part` jobs
    r"\bdet_mutation\.py refresh ": 1,
    r"\bdet_coverage_ledger\.py update ": 1,
}


def test_the_refresh_opens_a_pr_for_claim_changes_only():
    """#8033: no push runs it (#4825), every writer takes `--receipts`, and the bot PR commits no receipts."""
    yaml = pytest.importorskip("yaml")
    workflow = yaml.safe_load((WORKFLOWS / "evidence-refresh.yml").read_text(encoding="utf-8"))
    assert set(workflow[True]) == {"schedule", "workflow_dispatch"}  # PyYAML reads the key `on` as True
    lines = [
        line.strip()
        for job in workflow["jobs"].values()
        for line in runs(job).replace("\\\n", " ").splitlines()
        if not line.lstrip().startswith("#")
    ]
    for command, count in RECEIPT_WRITERS.items():
        found = [line for line in lines if re.search(command, line)]
        assert len(found) == count, (command, found)
        assert all("--receipts" in line.split() for line in found), found
    cpr = next(s for s in workflow["jobs"]["refresh"]["steps"] if s.get("id") == "cpr")
    assert not [path for path in cpr["with"]["add-paths"].split() if "receipts" in path]


def test_the_pages_job_fetches_the_receipts_first():
    pages = runs(jobs("evidence-pages.yml")["pages"])
    assert "  schedule:\n" in (WORKFLOWS / "evidence-pages.yml").read_text(encoding="utf-8")  # no push on a quiet night
    assert pages.index(RECEIPTS_PATH) < pages.index("evidence.py render")


LEDGER_RECEIPTS = ("tests/equivalence/det_sweep_receipts.json", "tests/equivalence/det_mutation_receipts.json")
# (a command that judges staleness live, the receipts it must have fetched first)
LIVE_READERS = (
    ("evidence_report.py .*--live", (RECEIPTS_PATH, *LEDGER_RECEIPTS)),
    ("evidence.py render", (RECEIPTS_PATH,)),
)


def test_every_workflow_job_that_reads_staleness_fetches_the_receipts_first():
    found = set()
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        for name, job in jobs(workflow.name).items():
            # one command per line, comments dropped; a folded or backslash-continued command is joined
            script = runs({"steps": job.get("steps", [])}).replace("\\\n", " ")
            script = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
            for command, needed in LIVE_READERS:
                if not (read := re.search(command, script)):
                    continue
                found.add((workflow.name, command))
                before = script[: read.start()]
                fetched = " ".join(re.findall(r"generated_branch\.py fetch ([^\n|&;]+)", before)).split()
                missing = [path for path in needed if path not in fetched]
                assert not missing, f"{workflow.name} job {name} runs `{command}` without fetching {missing}"
    assert {command for _, command in found} == {command for command, _ in LIVE_READERS}, found


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("bash"), reason="the step uses GNU cp --parents")
def test_the_advance_step_carries_only_what_the_run_changed(tmp_path):
    script = next(s for s in jobs("evidence-refresh.yml")["refresh"]["steps"] if s.get("id") == "advance")["run"]
    origin, work = tmp_path / "origin", tmp_path / "ws" / "gitgalaxy"
    init(origin)
    names = ["untouched", "ours", "both", "dropped"]
    files = {n: f"tests/equivalence/det_sweep_coverage/{n}.json" for n in names}
    for n, rel in files.items():
        (origin / rel).parent.mkdir(parents=True, exist_ok=True)
        (origin / rel).write_text(f"{n} pinned\n", encoding="utf-8")
    git(origin, "add", "-f", "tests")
    git(origin, "commit", "-q", "-m", "pinned")
    git(tmp_path, "clone", "-q", str(origin), str(work))
    for n in ("untouched", "both"):  # merged on main while the run was going
        (origin / files[n]).write_text(f"{n} from main\n", encoding="utf-8")
    git(origin, "commit", "-q", "-am", "meanwhile")
    for n in ("ours", "both"):
        (work / files[n]).write_text(f"{n} from the run\n", encoding="utf-8")
    (work / files["dropped"]).unlink()
    new = work / "tests/equivalence/new-case/evidence.json"
    new.parent.mkdir(parents=True)
    new.write_text("new from the run\n", encoding="utf-8")
    output = tmp_path / "output"
    env = {"PATH": "/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path / "temp"), "GITHUB_OUTPUT": str(output)}
    subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=work.parent, env=env, check=True)
    read = {n: (work / rel).read_text(encoding="utf-8") for n, rel in files.items() if (work / rel).exists()}
    assert read == {"untouched": "untouched from main\n", "ours": "ours from the run\n", "both": "both from main\n"}
    assert new.read_text(encoding="utf-8") == "new from the run\n"
    assert output.read_text(encoding="utf-8") == "skipped=1\n"
