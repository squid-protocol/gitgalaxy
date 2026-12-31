"""#10493 (register X89): a batch FTP step whose deck only sends is lowered to `steps.ftp`, which runs the session with
cobolrt/job/FtpSend.java on a real FTP server (tests/tools/ftp_server.py, itself checked with curl). The generated code never
holds the JCL's user or password. Any other deck stays a named hole."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))

import equivalence_dsntiaul as generated  # noqa: E402  (it runs the forge's job of one JCL)
import equivalence_ftp as ftp  # noqa: E402
import equivalence_job  # noqa: E402
import s2_job_proofs  # noqa: E402
from ftp_server import FtpServer  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402
from javac_server import jdk_bin  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

FILE = "jcl/UTIL.jcl"
SEND = " ASCII\n pwd\n dir\n cd /folder\n PUT 'A.B.C' remote.txt\n QUIT\n"
DECK = " 10.0.0.1\n someuser\n somepass\n" + SEND
RECORDS = [b"FIRST".ljust(80), b" ".ljust(80), b"  A (B) 1,234.56-".ljust(80), b"X" * 80]
WIRE = b"FIRST\r\n\r\n  A (B) 1,234.56-\r\n" + b"X" * 80 + b"\r\n"


def _forge(deck: str | None = DECK, parm: str | None = None, written: dict | None = None) -> BatchForge:
    step = {"step": "S2", "ordinal": 2, "line": 2, "program": "FTP", "parm": parm}
    first = {"step": "S1", "ordinal": 1, "line": 1, "program": "IEFBR14"}
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}
    jobs = [
        {"file": FILE, "job": "UTILJOB", "steps": [first, step]},
        {"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]},
    ]
    writer = {"file": "jcl/APP.jcl", "ordinal": 1, "proc_step": None, "dd": "OUTDD", "kind": "DATASET", "dsn": "A.B.C"}
    decks = [{"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SYSIN", "body": deck}] if deck is not None else []
    sections = {
        "job_steps": {"facts": jobs},
        "job_dds": {"facts": [{**writer, **(written or {})}]},
        "job_sysin": {"facts": decks},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    job = next(j for j in forge.jobs if j.job == "UTILJOB")
    return job, job.steps[1]


@pytest.mark.parametrize("deck", [DECK, " 10.0.0.1\n someuser somepass\n" + SEND])
def test_a_deck_that_only_sends_is_run_and_the_logon_is_nowhere_in_the_code(deck):
    forge = _forge(deck)
    job, st = _step(forge)
    assert job.forged and forge._step_todo(st) is None and not st.assumed
    sources = forge.sources()
    text = "\n".join([*(t for group in sources.values() for t in group.values()), *forge.resources().values()])
    assert "someuser" not in text and "somepass" not in text
    (line,) = (ln for ln in text.splitlines() if 'steps.ftp("S2"' in ln)
    assert '"gitgalaxy.ftp.UTILJOB.S2.", "10.0.0.1", ' in line and "PUT 'A.B.C' remote.txt" in line
    assert "FtpSend" in sources[("base_pkg", "cobolrt/job")]
    assert "//{" not in sources[("base_pkg", "batch")]["JclSteps"]


def test_an_estate_with_no_such_step_carries_no_client():
    sources = _forge(deck=None).sources()
    assert "ftp" not in sources[("base_pkg", "batch")]["JclSteps"].lower()


@pytest.mark.parametrize(
    ("written", "length"), [(None, 0), ({"lrecl": 80, "recfm": "FB"}, 80), ({"lrecl": 84, "recfm": "VB"}, None)]
)
def test_the_record_length_is_the_one_the_estate_states(written, length):
    _, st = _step(_forge(written=written))
    assert (st.ftp and st.ftp[2]) == length


@pytest.mark.parametrize(
    "change",
    [
        *(
            {"deck": DECK.replace(" ASCII\n", f" {c}\n")}
            for c in ("GET r.txt 'A.B.C'", "mget *.txt", "EBCDIC", "PUT A.B r")
        ),
        {"deck": DECK.replace("remote.txt", "+\n remote.txt")},
        {"deck": " 10.0.0.1\n"},
        {"deck": None},
        {"parm": "10.0.0.1 (EXIT"},
    ],
)
def test_any_other_session_stays_a_named_hole_that_quotes_nothing(change):
    forge = _forge(**change)
    job, st = _step(forge)
    todo = forge._step_todo(st)
    assert st.ftp is None and not job.forged
    assert "FTP" in todo and "someuser" not in todo and "somepass" not in todo


def _curl(server: FtpServer, path: Path, *options: str) -> None:
    curl = shutil.which("curl")
    if curl is None:
        pytest.skip("no curl on this machine")
    argv = [curl, "-sS", "-m", "20", *options, "-T", str(path), "-u", "someuser:somepass", f"ftp://{server.host}/c.txt"]
    subprocess.run(argv, check=True, capture_output=True, timeout=30)


def test_the_server_agrees_with_curl(tmp_path):
    (tmp_path / "f").write_bytes(WIRE)
    for refuse in ({}, {"EPSV": "500 no"}):
        with FtpServer("someuser", "somepass", refuse) as server:
            _curl(server, tmp_path / "f", "--ftp-skip-pasv-ip")
        assert server.files == {"/c.txt": WIRE}


DRIVER = r"""
import java.nio.charset.Charset;
import java.nio.file.*;
import java.util.*;
import p.cobolrt.job.FtpSend;

public class Driver {
    public static void main(String[] a) throws Exception {
        byte[] held = Files.readAllBytes(Path.of(a[0]));
        List<byte[]> records = new ArrayList<>();
        for (int i = 0; i < held.length; i += 80) {
            records.add(Arrays.copyOfRange(held, i, i + 80));
        }
        try {
            FtpSend.Result r = FtpSend.run(a[1], new FtpSend.Logon(a[2], a[3], a[4]), dsn -> {
                if (!dsn.equals("A.B.C")) {
                    throw new java.io.IOException("none");
                }
                return records;
            }, Charset.forName(a[5]), 5000);
            r.log().forEach(l -> System.out.println("LOG " + l));
            r.errors().forEach(l -> System.out.println("ERROR " + l));
        } catch (FtpSend.Refused e) {
            System.out.println("REFUSED " + e.getMessage());
        }
    }
}
"""


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    bin_dir = jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK (JDK_17 / JAVA_HOME)")
    work = tmp_path_factory.mktemp("ftp")
    source = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job/FtpSend.java"
    (work / "FtpSend.java").write_text(source.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), "utf-8")
    (work / "Driver.java").write_text(DRIVER, encoding="utf-8")
    javac = [str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes")]
    javac_run([*javac, str(work / "FtpSend.java"), str(work / "Driver.java")], check=True)

    def run(host: str, commands: str = SEND, records=RECORDS, password: str = "somepass", charset: str = "IBM037"):
        text = b"".join(records)
        (work / "in").write_bytes(text.decode("latin-1").encode("cp037") if charset == "IBM037" else text)
        java = [str(bin_dir / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(work / "classes")]
        argv = [*java, "Driver", str(work / "in"), commands, host, "someuser", password, charset]
        out = subprocess.run(argv, capture_output=True, encoding="utf-8", check=True, timeout=60).stdout
        assert "someuser" not in out and password not in out
        return out.splitlines()

    return run


@pytest.mark.parametrize("refuse", [{}, {"EPSV": "500 no"}])
def test_the_file_arrives_as_ibms_client_sends_it(client, refuse):
    with FtpServer("someuser", "somepass", refuse) as server:
        out = client(server.host)
    assert server.files == {"/folder/remote.txt": WIRE}
    assert not [ln for ln in out if ln.startswith(("ERROR", "REFUSED"))]
    sent = [c.split()[0] for c in server.commands if c != "PASV"]
    assert sent == ["USER", "PASS", "TYPE", "PWD", "EPSV", "LIST", "CWD", "EPSV", "STOR", "QUIT"]


@pytest.mark.parametrize(
    ("refuse", "error", "last"),
    [
        ({"CWD": "550 no folder"}, "cd /folder: 550 no folder", "/remote.txt"),  # IBM: the session goes on
        ({"STOR": "553 no"}, "PUT 'A.B.C' remote.txt: 553 no", None),
    ],
)
def test_a_refused_subcommand_is_an_error_and_the_session_goes_on(client, refuse, error, last):
    with FtpServer("someuser", "somepass", refuse) as server:
        out = client(server.host)
    assert "ERROR " + error in out and server.commands[-1] == "QUIT"
    assert list(server.files) == ([last] if last else [])


def test_a_refused_logon_and_no_server_are_errors_that_quote_no_logon(client):
    with FtpServer("someuser", "other") as server:
        out = client(server.host, password="wrongpass")
    assert any(ln.startswith("ERROR the session ended: logon refused") for ln in out) and not server.files
    assert any(ln.startswith("ERROR the session ended") for ln in client(server.host))  # it is closed now


def test_a_missing_data_set_is_an_error(client):
    with FtpServer("someuser", "somepass") as server:
        out = client(server.host, "PUT 'NO.SUCH' x\nQUIT")
    assert "ERROR PUT 'NO.SUCH' x: the data set NO.SUCH could not be read" in out


@pytest.mark.parametrize(
    ("commands", "records", "why"),
    [
        ("DELETE x", RECORDS, "the FTP subcommand DELETE"),
        ("PUT 'A.B.C' x", [b"\xe9".ljust(80)], "U+00E9"),
        ("PUT 'A.B.C' x", [b"\x00" * 80], "U+0000"),
    ],
)
def test_what_it_does_not_cover_is_refused_by_name(client, commands, records, why):
    with FtpServer("someuser", "somepass") as server:
        out = client(server.host, commands, records)
    assert out[-1].startswith("REFUSED") and why in out[-1] and not server.files


JCL = "//UTILJOB JOB 'X'\n//S2 EXEC PGM=FTP,REGION=2048K\n//SYSIN DD *\n" + DECK + "/*\n"


@pytest.mark.slow(reason="scans a JCL, compiles the generated Spring Batch job and runs it")
def test_the_generated_spring_job_sends_the_file(tmp_path):
    if not generated.can_run_java(db2_jar=False):
        pytest.skip("no JDK or no Spring jars")
    (tmp_path / "UTIL.jcl").write_text(JCL, encoding="ascii")
    held = b"".join(RECORDS).decode("ascii").encode("cp037")

    def run(work: str, server: FtpServer, **conf: str):
        where = "-Dgitgalaxy.ftp.UTILJOB.S2."
        conf = {"host": server.host, "user": "someuser", "password": "somepass", "lrecl": "80", **conf}
        jvm = ("-Dgitgalaxy.data.charset=IBM037", *(f"{where}{k}={v}" for k, v in conf.items()))
        return generated.run_generated(
            tmp_path / work, None, tmp_path / "UTIL.jcl", "UTILJOB", {"A.B.C": (80, held)}, jvm
        )

    with FtpServer("someuser", "somepass") as server:
        assert run("ok", server)["exit"] == "RC=0"
    assert server.files == {"/folder/remote.txt": WIRE}
    with FtpServer("someuser", "somepass") as server:
        with pytest.raises(generated.Refused, match="password is not configured"):
            run("no-password", server, password="")
        with pytest.raises(generated.Refused, match="record length of A.B.C is not stated"):
            run("no-length", server, lrecl="0")
    assert not server.files


JOB = json.loads((ROOT / "tests/equivalence/jobs/carddemo-job-ftpjcls.json").read_text())


def test_the_case_reads_what_is_sent_from_the_jcl():
    assert ftp.call(JCL, "UTILJOB") == ("S2", {"/folder/remote.txt": "A.B.C"})
    assert ftp.wire([r.decode() for r in RECORDS]) == WIRE


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("PGM=FTP", "PGM=FTP,PARM='X'", "no PARM"),
        ("//S2 ", "//S1 EXEC PGM=IEFBR14\n//S2 ", "one FTP step"),
        ("PUT 'A.B.C'", "PUT A.B.C", "sends nothing"),
        ("UTILJOB", "OTHER", "JOB is"),
    ],
)
def test_the_case_refuses_any_other_jcl(old, new, why):
    with pytest.raises(ftp.Unsupported, match=why):
        ftp.call(JCL.replace(old, new, 1), "UTILJOB")


def test_the_committed_job_passes_the_job_rules():
    cases = equivalence_job.load_steps(JOB, lambda name: pytest.fail(f"no case.json is read for {name}"))
    equivalence_job.check_job(JOB, cases)


def test_made_up_data_needs_the_owners_ruling_for_that_job():
    with pytest.raises(ftp.Unsupported, match="owner ruling"):
        ftp.check({**JOB, "job": "OTHER"}, JOB["steps"][0])


def test_the_job_counts_as_assumed_and_never_as_proven():
    key = ("aws-mainframe-modernization-carddemo", "FTPJCLS")
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "X89"
    assert key in s2_job_proofs.ASSUMED_CREDIT
    assert (key[0], "FTP") not in s2_job_proofs.NO_ORACLE_STEP


def test_in_a_cycle_the_step_names_its_job_and_is_fed_nothing():
    day = {**JOB, "job": "DAY", "cycle": True}
    step = {**JOB["steps"][0], "job": "FTPJCLS"}
    ftp.check(day, step)
    for bad in (JOB["steps"][0], {**step, "feeds": {}}):
        with pytest.raises(ftp.Unsupported, match="nothing wired"):
            ftp.check(day, bad)
    with pytest.raises(ftp.Unsupported, match="owner ruling"):
        ftp.check(day, {**step, "job": "OTHER"})
