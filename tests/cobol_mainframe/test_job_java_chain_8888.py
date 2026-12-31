"""#8888: `java_chain` on a job case -- the Java side of a step reads what the Java side of the step before wrote."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_cics
import equivalence_db2
import equivalence_gdg as gdg
import equivalence_java as ej
import equivalence_job
import equivalence_job_db2 as job_db2
import equivalence_job_ims as job_ims
import equivalence_job_java as chain_mod
import mainframe_corpus as mc

COBOL = b"KEY1000000KEY2000000"
JAVA = b"KEY1000000KEY2      "  # record 2's FILLER: the comparison lets it pass


def _case(program):
    data = {"organization": "sequential", "reclen": 10}
    return {"corpus": "c", "program": program, "datasets": {"IN": dict(data), "OUT": {**data, "compare": True}}}


def _job(**more):
    return {"name": "j", "kind": "job", "job": "J",
            "steps": [{"case": "a"}, {"case": "b", "feeds": {"IN": {"step": "a", "dd": "OUT"}}}], **more}  # fmt: skip


class _Api:
    """Two copy programs. COBOL's PA writes COBOL, Java's PA writes JAVA; PB copies IN to OUT on both sides. A FILLER
    difference passes the comparison of PA's file and fails PB's, as a DISPLAY of the whole record does."""

    def load_case(self, name):
        return _case("P" + name.upper())

    def data_encoding(self, case):
        return "latin-1"

    def build_image(self):
        pass

    def run_cobol(self, case, corpus, work):
        work.mkdir(parents=True, exist_ok=True)
        out = COBOL
        if case["program"] == "PB":
            out = b"".join(Path(case["datasets"]["IN"]["input"]).read_bytes().splitlines())
            (work / "IN.in").write_bytes(out)
        return {"OUT": out, "RETURN-CODE": b"0"}

    def compare_run(self, case, corpus, cobol, java):
        ok = case["program"] == "PA" or cobol["OUT"] == java["OUT"]
        return {"ok": ok, "return_code": {"cobol": "0", "java": "0"}, "abend": {"cobol": None, "java": None},
                "outputs": {"OUT": {"equal": 2 if ok else 1, "records": 2, "diffs": []}}}  # fmt: skip


@pytest.fixture
def java_first(monkeypatch):
    """Set what Java's first program writes; its second copies the IN it is given."""
    wrote = {"PA": JAVA}

    def java(case, corpus, work, inputs, *a, **k):
        out = wrote["PA"] if case["program"] == "PA" else (inputs / "IN.in").read_bytes()
        return {"default": {"OUT": out, "RETURN-CODE": b"0"}}

    monkeypatch.setattr(ej, "run_java_environments", java)
    monkeypatch.setattr(mc, "select", lambda names: [names[0]])
    monkeypatch.setattr(mc, "require_clone", lambda entry: Path("/corpus"))
    return wrote


def _report(tmp_path):
    return json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))


def test_an_early_java_difference_reaches_the_next_step(java_first, tmp_path):
    assert equivalence_job.run_case(_Api(), _job(java_chain=True), tmp_path) == 1
    report = _report(tmp_path)
    assert [s["ok"] for s in report["steps"]] == [True, False]
    assert report["java_chain"] == {"ok": False, "hand_overs": [
        {"step": "b", "dd": "IN", "from": "a.OUT", "records": 2, "differing_bytes": 1}]}  # fmt: skip


def test_without_the_key_the_same_difference_is_lost(java_first, tmp_path):
    assert equivalence_job.run_case(_Api(), _job(), tmp_path) == 0
    assert "java_chain" not in _report(tmp_path)


def test_a_chain_of_equal_steps_is_proven(java_first, tmp_path):
    java_first["PA"] = COBOL
    assert equivalence_job.run_case(_Api(), _job(java_chain=True), tmp_path) == 0
    made = _report(tmp_path)["java_chain"]
    assert made["ok"] and [h["differing_bytes"] for h in made["hand_overs"]] == [0]


@pytest.mark.parametrize(
    "job, case, said",
    [
        (_job(java_chain="yes"), {}, "true or absent"),
        (_job(java_chain=True, restart="b"), {}, "restart is not carried"),
        (_job(java_chain=True, ibm_stops={}), {}, "ibm_stops is not carried"),
        (_job(java_chain=True), {"mq": {}}, "a batch step's queue"),
        ({"java_chain": True, "steps": [{"case": "a", "ieb": {}}]}, {}, "ieb is not carried"),
    ],
)
def test_what_the_java_side_does_not_carry_is_refused(job, case, said):
    with pytest.raises(gdg.Unsupported, match=said):
        chain_mod.check(job, {"a": case, "b": case})


def test_the_replaced_input_must_be_the_one_staged_for_the_cobol_side(tmp_path):
    (tmp_path / "cobol").mkdir()
    (tmp_path / "cobol" / "IN.in").write_bytes(COBOL)
    (tmp_path / "cobol" / "CARD.in").write_bytes(b"card")
    made = chain_mod.staged(tmp_path / "cobol", tmp_path / "java", {"IN": JAVA}, {"IN": COBOL})
    assert (made / "IN.in").read_bytes() == JAVA and (made / "CARD.in").read_bytes() == b"card"
    assert (tmp_path / "cobol" / "IN.in").read_bytes() == COBOL
    with pytest.raises(gdg.Unsupported, match="not staged as the bytes"):
        chain_mod.staged(tmp_path / "cobol", tmp_path / "java", {"IN": JAVA}, {"IN": b"other"})


def test_a_generation_is_read_from_the_java_side_and_a_missing_output_is_named():
    spec = {"B": {"limit": 3, "reclen": 10}}
    chain, theirs = chain_mod.Chain(gdg.Catalog(spec)), gdg.Catalog(spec)
    for cat in (chain.catalog, theirs):
        cat.begin_step("ONE")
    chain.left({"case": "a", "gdg_out": {"OUT": "B"}}, {"OUT": JAVA})
    theirs.create("B", COBOL)
    for cat in (chain.catalog, theirs):
        cat.begin_step("TWO")
    read = {"case": "b", "gdg_in": {"IN": {"base": "B", "gen": "0"}}}
    assert chain.fed(read, {"IN": 10}, {}, theirs, None) == {"IN": JAVA}
    assert chain.handed[-1]["differing_bytes"] == 1
    with pytest.raises(gdg.Unsupported, match="left no GONE"):
        chain.fed({"case": "b", "feeds": {"IN": {"step": "a", "dd": "GONE"}}}, {"IN": 10}, {}, theirs,
                  lambda held, feed: held.get(feed["step"], {}).get(feed["dd"]))  # fmt: skip


REPRO = {"case": "u", "feeds": {"FILEIN": {"step": "a", "dd": "OUT"}},
         "idcams": {"deck": "repro.txt", "dds": {"FILEIN": {"reclen": 10}, "FILEOUT": {"reclen": 10}}}}  # fmt: skip


@pytest.mark.parametrize("java, ok", [(COBOL, True), (JAVA, False)])
def test_a_utility_step_runs_on_javas_bytes_and_must_leave_the_same(java, ok, tmp_path, monkeypatch):
    (tmp_path / "repro.txt").write_text(" REPRO INFILE(FILEIN) OUTFILE(FILEOUT)\n", encoding="utf-8")
    monkeypatch.setattr(equivalence_job, "JOBS", tmp_path)
    monkeypatch.setattr(equivalence_job, "_compare_java", lambda *a, **k: {"equal": True, "lines": 1, "differs": []})
    outputs, report, gens = {"a": {"OUT": COBOL}}, {"steps": []}, gdg.Catalog({})
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"OUT": java})
    assert equivalence_job._idcams_step(REPRO, outputs, report, gens, None)
    entry = report["steps"][-1]
    assert equivalence_job._idcams_on_java(REPRO, "J", outputs, entry, gens, chain, None) is ok
    assert chain.outputs["u"]["FILEOUT"] == java and outputs["u"]["FILEOUT"] == COBOL
    assert entry["ok"] is ok and ("FILEOUT" in entry.get("stopped", "")) is not ok


def test_an_online_task_gets_and_leaves_javas_file(tmp_path, monkeypatch):
    seen = {}

    def run_case(case, corpus, work, **kw):
        seen.update(kw)
        for d, name in (("cobol/scenarios/pay/files", "T.KSDS"), ("java/out", "pay.T.KSDS.out")):
            (work / d).mkdir(parents=True)
            (work / d / name).write_bytes(b"02bb01aa" if name == "T.KSDS" else b"02bb01ab")
        (work / "java/out/pay.DB2_S.T.out").write_bytes(b"K\n[2]\n")
        (work / "cobol/scenarios/pay/db2").mkdir()
        (work / "cobol/scenarios/pay/db2/S.T").write_bytes(b"K\n[1]\n")
        facts = [{"base": "T.KSDS", "reclen": 4, "key_offset": 0, "key_length": 2}]
        report = {"proven": True, "files": facts, "refused": {}, "outputs": {"pay": {}}}
        (work / "report.json").write_text(json.dumps(report), encoding="utf-8")
        return 0

    monkeypatch.setattr(equivalence_cics, "run_case", run_case)
    monkeypatch.setattr(mc, "select", lambda names: [names[0]])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    files = {"T.KSDS": {"reclen": 4, "keys": [{"offset": 0, "length": 2}], "compare": True}}
    step = {"case": "pay", "cics": {"scenario": "pay", "files": files}, "feeds": {"T.KSDS": {"step": "a", "dd": "O"}}}
    case = {"name": "pay", "kind": "cics", "program": "PAYC", "corpus": "c", "scenarios": [{"name": "pay"}],
            "db2": {"compare": ["S.T"]},
            "datasets": {"T.KSDS": {"input": "x", "organization": "indexed", **files["T.KSDS"]}}}  # fmt: skip
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"O": b"01xx"})
    outputs = {"a": {"O": b"01aa"}}
    assert equivalence_job._cics_step(_Api(), 1, step, case, outputs, {"steps": []}, tmp_path, True, None, False, chain)
    assert seen["java_files"] == {"T.KSDS": b"01xx"}
    assert chain.outputs["pay"] == {"T.KSDS": b"01ab02bb", "DB2 S.T": b"K\n[2]\n"}
    assert outputs["pay"] == {"T.KSDS": b"01aa02bb", "DB2 S.T": b"K\n[1]\n"}


TABLE = {"DB2 S.T": {"step": "a", "dd": "DB2 S.T"}}


def test_the_java_run_starts_from_the_rows_java_left(tmp_path, monkeypatch):
    came_back = []
    monkeypatch.setattr(job_db2, "_come_back", lambda case, corpus, dumps, held: came_back.append((dumps, held)))
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"DB2 S.T": b"K|D\n[1]|[2026-12-24]\n[2]|[java]\n"})
    cobol = {"a": {"DB2 S.T": b"K|D\n[1]|[12/24/2026]\n[2]|[cobol]\n"}}
    case, step = {"db2": {"compare": ["S.T"]}}, {"case": "b", "feeds": TABLE}
    seed = chain.tables(step, case, cobol, tmp_path, tmp_path / "feeds" / "2-b-java")
    text = Path(seed["seed"]).read_text(encoding="latin-1")
    assert text == "INSERT INTO S.T (K, D) SELECT K, D FROM GGHANDJ.S_T;\n"  # never the COBOL side's GGHAND
    assert came_back == [({"S.T": chain.outputs["a"]["DB2 S.T"]}, "GGHANDJ")] and "seed" not in case["db2"]
    # a date in the other form is the same row; the other row differs
    assert chain.handed == [{"step": "b", "dd": "DB2 S.T", "from": "a.DB2 S.T", "records": 2, "differing_bytes": 1}]


def test_a_step_that_is_fed_no_table_keeps_its_cases_seed(tmp_path):
    chain = chain_mod.Chain(gdg.Catalog({}))
    assert chain.tables({"case": "b"}, {"db2": {"compare": ["S.T"]}}, {}, tmp_path, tmp_path / "x") is None
    assert chain.tables({"case": "b"}, {}, {}, tmp_path, tmp_path / "x") is None and not chain.handed


def test_the_batch_java_run_gets_its_own_seed_and_leaves_its_own_table(monkeypatch, tmp_path):
    """Two Db2 steps, the first one's Java table different: the second Java run is given Java's rows, COBOL its own."""
    ran, left = {}, {"PA": b"K\n[9]\n", "PB": b"K\n[9]\n"}

    class Api(_Api):
        def load_case(self, name):
            return {"corpus": "c", "program": "P" + name.upper(), "job": name.upper(), "datasets": {},
                    "db2": {"compare": ["S.T"]}}  # fmt: skip

        def run_cobol(self, case, corpus, work):
            work.mkdir(parents=True, exist_ok=True)
            ran[case["program"], "cobol"] = case["db2"].get("seed")
            return {"DB2 S.T": b"K\n[1]\n", "RETURN-CODE": b"0"}

        def compare_run(self, case, corpus, cobol, java):
            return {"ok": True, "return_code": {}, "abend": {}, "outputs": {}}

    def java(case, *a, **k):
        ran[case["program"], "java"] = case["db2"].get("seed")
        return {"default": {"DB2 S.T": left[case["program"]], "RETURN-CODE": b"0"}}

    monkeypatch.setattr(ej, "run_java_environments", java)
    monkeypatch.setattr(mc, "select", lambda names: [names[0]])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    monkeypatch.setattr(job_db2, "_come_back", lambda *a: None)
    monkeypatch.setattr(equivalence_job, "_prepare_db2", lambda *a: None)
    monkeypatch.setattr(equivalence_db2, "ensure", lambda *a: None)
    job = {"name": "j", "kind": "job", "job": "A", "cycle": True, "java_chain": True,
           "steps": [{"case": "a", "job": "A"}, {"case": "b", "job": "B", "feeds": TABLE}]}  # fmt: skip
    assert equivalence_job.run_case(Api(), job, tmp_path / "w") == 0
    assert ran["PA", "cobol"] is ran["PA", "java"] is None
    assert "FROM GGHAND.S_T" in Path(ran["PB", "cobol"]).read_text(encoding="latin-1")
    assert "FROM GGHANDJ.S_T" in Path(ran["PB", "java"]).read_text(encoding="latin-1")
    assert _report(tmp_path / "w")["java_chain"]["hand_overs"][0]["differing_bytes"] == 1


def test_a_whole_generated_job_finds_what_java_left():
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"OUT": JAVA})
    step = {"case": "b", "forged_job": {"whole_job": {"starts": {"MY.DSN": {"step": "a", "dd": "OUT"}}}}}
    chain.whole_job(step, {"a": {"OUT": COBOL}}, lambda ref: 10)
    assert chain.handed == [{"step": "b", "dd": "MY.DSN", "from": "a.OUT", "records": 2, "differing_bytes": 1}]


DBD = {"name": "D", "segments": [{"name": "ROOT", "bytes": 2}]}
SEG = b"ROOT    "


def _databases(monkeypatch, tmp_path, java):
    monkeypatch.setattr(job_ims.equivalence_ims, "dbd_definitions", lambda case, corpus: {"D": DBD})
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"IMS D": java} if java else {})
    case = {"ims": {"seed": {"D": {"unload": "shipped"}}, "compare": ["D"]}}
    step = {"case": "b", "feeds": {"IMS D": {"step": "a", "dd": "IMS D"}}}
    cobol = {"a": {"IMS D": SEG + b"01" + SEG + b"02"}}
    return chain, case, chain.databases(step, case, cobol, tmp_path, tmp_path / "feeds" / "2-b-java")


def test_the_java_run_starts_from_the_segments_java_left(tmp_path, monkeypatch):
    java = SEG + b"01" + SEG + b"0X"
    chain, case, made = _databases(monkeypatch, tmp_path, java)
    assert Path(made["seed"]["D"]["left"]).read_bytes() == java
    assert case["ims"]["seed"] == {"D": {"unload": "shipped"}}  # the COBOL side's case is not touched
    assert chain.handed == [{"step": "b", "dd": "IMS D", "from": "a.IMS D", "records": 2, "differing_bytes": 1}]


def test_a_database_java_did_not_leave_is_refused(tmp_path, monkeypatch):
    with pytest.raises(gdg.Unsupported, match="left no IMS D"):
        _databases(monkeypatch, tmp_path, None)


def test_a_step_that_is_fed_no_database_keeps_its_cases_seed(tmp_path):
    chain = chain_mod.Chain(gdg.Catalog({}))
    assert chain.databases({"case": "b"}, {"ims": {"seed": {"D": {}}}}, {}, tmp_path, tmp_path / "x") is None


def test_the_batch_java_run_reads_javas_seed_in_place_of_the_cobol_sides(tmp_path):
    dli = tmp_path / "cobol" / "dli"
    dli.mkdir(parents=True)
    (dli / "seed.D").write_bytes(b"cobol")
    (dli / "psb.cfg").write_bytes(b"psb")
    made = chain_mod.staged(tmp_path / "cobol", tmp_path / "java", {}, {}, {"D": (b"cobol", b"java")})
    assert (made / "dli/seed.D").read_bytes() == b"java" and (made / "dli/psb.cfg").read_bytes() == b"psb"
    assert (dli / "seed.D").read_bytes() == b"cobol"
    with pytest.raises(gdg.Unsupported, match="database D is not staged"):
        chain_mod.staged(tmp_path / "cobol", tmp_path / "java", {}, {}, {"D": (b"other", b"java")})


@pytest.mark.parametrize(("java", "equal"), [(b"AB", True), (b"AX", False)])
def test_the_unload_job_runs_on_the_tables_java_left(tmp_path, monkeypatch, java, equal):
    """DSNTIAUL: the model unloads the COBOL side's tables; before the generated job runs, the tables are Java's."""
    import equivalence_dsntiaul as unload

    seeds = []
    (tmp_path / "j.jcl").write_text("//J JOB\n")
    monkeypatch.setattr(unload, "deck", lambda text, job: [])
    monkeypatch.setattr(unload, "run_deck", lambda steps, sources, query: ({"OUT": (1, b"AB")}, [], []))
    monkeypatch.setattr(unload, "java_runner", lambda *a: lambda: seeds.append("ran") or {"OUT": java})
    monkeypatch.setattr(job_db2, "_come_back", lambda *a: None)
    for name in ("hold_lock", "create"):
        monkeypatch.setattr(equivalence_db2, name, lambda *a: None)
    monkeypatch.setattr(
        equivalence_db2, "reset", lambda case, corpus: seeds.append(Path(case["db2"]["seed"]).read_text())
    )
    chain = chain_mod.Chain(gdg.Catalog({}))
    chain.left({"case": "a"}, {"DB2 S.T": b"K\n[9]\n"})
    spec = {
        "jcl": "@corpus/j.jcl",
        "sources": {},
        "db2": {"ddl": [], "seed": [], "tables": ["S.T"], "compare": ["S.T"]},
    }
    step = {"case": "b", "job": "J", "dsntiaul": spec, "feeds": TABLE}
    outputs, report = {"a": {"DB2 S.T": b"K\n[1]\n"}}, {"steps": []}
    ok = unload.run({"job": "J"}, step, outputs, report, tmp_path, tmp_path / "w", False, chain)
    assert ok is equal, report
    assert "FROM GGHAND.S_T" in seeds[0] and "FROM GGHANDJ.S_T" in seeds[1] and seeds[2:] == ["ran"]
    assert chain.outputs["b"] == {"OUT": java} and outputs["b"] == {"OUT": b"AB"}  # each side keeps its own


def test_a_database_is_taken_before_db2_is_touched(monkeypatch):
    """#12139: a CICS step made its tables with no lock, on the database another case held, and both lost them."""
    did = []
    for name in ("hold_lock", "_ensure_container", "_ensure_database", "activate"):
        monkeypatch.setattr(equivalence_db2, name, lambda *a, n=name: did.append(n))
    equivalence_db2.ensure()
    assert did == ["hold_lock", "_ensure_container", "_ensure_database", "activate"]


def test_a_pool_database_gets_the_main_ones_log_space_once(monkeypatch):
    """CBSA's 25,046 accounts overran a pool database's own log (SQLCODE -964): the cycle failed only when run beside others."""
    said = []
    monkeypatch.setattr(equivalence_db2, "_instance", lambda command: said.append(command) or "")
    monkeypatch.setattr(equivalence_db2, "_ACTIVE", set())
    for db in ("GGDB", "GGDB1", "GGDB1"):
        equivalence_db2.activate(db)
    [update] = [c for c in said if "LOGSECOND" in c]
    # #12139: connected first, or the value stays pending and the active database keeps its 12 files
    assert update.startswith("db2 connect to GGDB1 >/dev/null && ")
    assert "db2 update db cfg for GGDB1 using LOGSECOND 25 immediate" in update
