"""#11410 (P148): a KSDS that no JCL gives a data set still gets its store, entity and repository.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, FILE-CONTROL paragraph): the SELECT's ASSIGN names the DD,
ORGANIZATION and RECORD KEY say what the file is, and the FD gives its record; the data set is whatever the DD is
given at run time. A real galaxyscope scan of a small estate backs the tests: each program is one situation.
"""

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

import gitgalaxy.cobol_refractor_controller as refractor
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir
from scan_server import scan_to_db


def _program(
    name,
    assign,
    *,
    organization="INDEXED",
    access="SEQUENTIAL",
    key="RECORD KEY IS R-ID",
    extra="",
    record=("R-ID             PIC X(8).", "R-REST           PIC X(32)."),
    working="",
    body=("OPEN INPUT F.",),
):
    lines = [
        "IDENTIFICATION DIVISION.",
        f"PROGRAM-ID. {name}.",
        "ENVIRONMENT DIVISION.",
        "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.",
    ]
    select = [
        f"    SELECT F ASSIGN {assign}",
        f"        ORGANIZATION IS {organization}",
        f"        ACCESS MODE IS {access}",
    ]
    select += [f"        {key}"] if key else []
    select += [f"        {extra}"] if extra else []
    select[-1] += "."
    lines += select
    lines += ["DATA DIVISION.", "FILE SECTION.", "FD  F.", "01  R-REC."]
    lines += [f"    05 {field}" for field in record]
    lines += ["WORKING-STORAGE SECTION.", "01  WS-KEY           PIC X(8).", "01  WS-DD            PIC X(8)."]
    lines += [working] if working else []
    lines += ["PROCEDURE DIVISION.", "000-MAIN."]
    lines += [f"    {s}" for s in body]
    lines += ["    STOP RUN."]
    # division, section, paragraph and level-01 lines start in area A; the rest carry their own indent
    return "".join(f"       {ln}\n" for ln in lines)


_WRITER = (
    "OPEN OUTPUT F.",
    "WRITE R-REC.",
    "CLOSE F.",
    "OPEN I-O F.",
    "REWRITE R-REC.",
    "READ F NEXT RECORD.",
    "CLOSE F.",
)

PROGRAMS = {
    # ---- a store of their own ----
    "UNBSEQ": _program("UNBSEQ", "TO ORDSEQ", body=_WRITER),
    "UNBRND": _program("UNBRND", "TO ORDSEQ", access="RANDOM", body=("OPEN INPUT F.", "READ F.", "CLOSE F.")),
    "UNBWIDE": _program(
        "UNBWIDE",
        "TO ORDSEQ",
        record=("R-ID             PIC X(8).", "R-REST           PIC X(72)."),
        body=("OPEN EXTEND F.", "WRITE R-REC.", "CLOSE F."),
    ),
    "UNBALT": _program(
        "UNBALT",
        "TO AS-ALTDD",
        access="DYNAMIC",
        extra="ALTERNATE RECORD KEY IS R-CUST",
        record=("R-ID             PIC X(8).", "R-CUST           PIC X(8)."),
        body=("OPEN I-O F.", "READ F KEY IS R-CUST.", "REWRITE R-REC.", "CLOSE F."),
    ),
    # ---- no store of their own ----
    "BOUND": _program("BOUND", "TO BOUNDDD"),
    "OTHERJOB": _program("OTHERJOB", "TO NODSNDD"),
    "DUMMIED": _program("DUMMIED", "TO DUMDD"),
    "CALLER": _program("CALLER", "TO BOUNDDD", body=("CALL 'CALLEE'.",)),
    "CALLEE": _program("CALLEE", "TO STEPDD"),
    "RELFILE": _program(
        "RELFILE",
        "TO RELDD",
        organization="RELATIVE",
        key="RELATIVE KEY IS WS-REL",
        working="01  WS-REL           PIC 9(4).",
    ),
    "SEQFILE": _program("SEQFILE", "TO SEQDD", organization="SEQUENTIAL", key=""),
    "KEYOUT": _program("KEYOUT", "TO KEYDD", key="RECORD KEY IS WS-KEY"),
    "DYNUSING": _program("DYNUSING", "USING WS-DD"),
    "DYNNAME": _program("DYNNAME", "TO WS-DD"),
}

JOB = """\
//RUN      JOB CLASS=A
//S1       EXEC PGM=BOUND
//BOUNDDD  DD DSN=APP.BOUND.KSDS,DISP=SHR
//S2       EXEC PGM=CALLER
//STEPDD   DD DSN=APP.STEP.KSDS,DISP=SHR
//BOUNDDD  DD DSN=APP.BOUND.KSDS,DISP=SHR
//S3       EXEC PGM=IEFBR14
//NODSNDD  DD DSN=&NOSUCH..KSDS,DISP=SHR
//DUMDD    DD DUMMY
"""


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    base = tmp_path_factory.mktemp("unbound_ksds")
    repo = base / "estate"
    files = {f"cbl/{name}.cbl": text for name, text in PROGRAMS.items()}
    files["jcl/RUN.jcl"] = JOB
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    return repo, scan_to_db(repo, base / "scan")


def _stem(path):
    return path.rsplit("/", 1)[-1].split(".")[0]


def _own(scanned):
    stores = load_galaxy_ir(scanned[1]).vsam_stores()
    return [s for s in stores if s["dataset"] is None], stores


def test_an_unbound_indexed_select_is_a_store(scanned):
    own, _ = _own(scanned)
    got = {(s["name"], tuple(sorted(_stem(u["program"]) for u in s["users"]))) for s in own}
    # one DD and one record shape is one store; another record length is another
    assert got == {("ORDSEQ", ("UNBRND", "UNBSEQ")), ("ORDSEQ", ("UNBWIDE",)), ("ALTDD", ("UNBALT",))}
    for s in own:
        assert (s["organization"], s["defined"], s["defined_by"], s["cics_files"]) == ("INDEXED", False, None, [])
    modes = {_stem(u["program"]): (u["modes"], u["key_offset"], u["key_length"]) for s in own for u in s["users"]}
    assert modes["UNBSEQ"] == (["I-O", "OUTPUT"], 0, 8)
    assert modes["UNBRND"] == (["INPUT"], 0, 8)
    assert modes["UNBWIDE"] == (["EXTEND"], 0, 8)
    (alt,) = [u for s in own if s["name"] == "ALTDD" for u in s["users"]]
    assert [(a["name"], a["offset"], a["length"]) for a in alt["alternate_keys"]] == [("R-CUST", 8, 8)]


def test_the_unbound_stores_come_last(scanned):
    """A consumer names classes in store order: the bound stores keep the names they had."""
    _, stores = _own(scanned)
    bound = [s["dataset"] is not None for s in stores]
    assert bound == sorted(bound, reverse=True)


@pytest.fixture(scope="module")
def forged(scanned, tmp_path_factory):
    from gitgalaxy import cobol_to_java_controller

    repo, db = scanned
    tmp = tmp_path_factory.mktemp("unbound_forge")
    work = tmp / "estate"
    shutil.copytree(repo, work)
    with patch("sys.argv", ["refract", str(work), "--galaxy-db", str(db)]):
        refractor.main()
    (clean,) = tmp.glob("estate_gitgalaxy_clean_*")
    with patch("sys.argv", ["cobol-to-java", str(clean), "--header", str(tmp / "none.txt")]):
        cobol_to_java_controller.main()
    (java,) = tmp.glob("estate_gitgalaxy_java_spring_*")
    return repo, java


def _service(java: Path, program: str) -> str:
    (path,) = java.glob(f"src/main/java/**/service/{program.capitalize()}Service.java")
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("program", ["UNBSEQ", "UNBRND", "UNBWIDE", "UNBALT"])
def test_the_det_port_of_an_unbound_ksds_has_no_hole(forged, program):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    repo, java = forged
    stub = _service(java, program)
    assert P.stub_files(stub).get("F", "").endswith("Repository")
    r = P.translate(repo / "cbl" / f"{program}.cbl", [], stub, "com.gitgalaxy.modernized", P.estate_files(java), java)
    assert r.stats["holes"] == []
    assert "new DetFiles.Indexed<" in r.java


def test_the_entity_says_where_it_came_from(forged):
    _, java = forged
    texts = [p.read_text(encoding="utf-8") for p in java.glob("src/main/java/**/entity/vsam/*.java")]
    ours = [t for t in texts if "VSAM INDEXED ORDSEQ (no IDCAMS DEFINE in the repository)" in t]
    assert len(ours) == 2
    assert all("No JCL gives this DD name a data set" in t for t in ours)
    assert all("Key: R-ID (offset 0, 8 bytes, from the programs' RIDFLD / RECORD KEY)" in t for t in ours)
