"""#11114 (register L8, ASSUMED): what DBB epscsmrd's CALL 'EPSCSMRO' needs from the det port.

Three classes: an OMITTED sibling item named only inside the branch its null test guards (either polarity); a LINKAGE
anchor shorter than the sibling's item, re-addressed by SET ADDRESS OF; CEESGL with a q_data_token.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import test_det_epscsmrd_holes_5106 as h  # noqa: E402

PKG = h.PKG


@pytest.mark.parametrize(
    ("body", "named"),
    [
        *((f"IF ADDRESS OF M {op} NULL MOVE 'A' TO L ELSE MOVE 'B' TO M END-IF", False)
          for op in ("=", "EQUAL", "EQUAL TO", "IS EQUAL TO")),
        *((f"IF ADDRESS OF M {op} NULL MOVE 'A' TO M ELSE MOVE 'B' TO L END-IF", False)
          for op in ("<>", "NOT =", "IS NOT EQUAL TO")),
        ("IF ADDRESS OF M = NULL MOVE 'A' TO M ELSE MOVE 'B' TO L END-IF", True),
        ("IF ADDRESS OF M NOT = NULL MOVE 'A' TO L ELSE MOVE 'B' TO M END-IF", True),
        ("IF ADDRESS OF M = NULL AND L = 'A' MOVE 'B' TO L ELSE MOVE 'C' TO M END-IF", True),
        ("IF ADDRESS OF M = NULL OR L = 'A' MOVE 'B' TO L ELSE MOVE 'C' TO M END-IF", True),
        ("IF ADDRESS OF N = NULL MOVE 'B' TO L ELSE MOVE 'C' TO M END-IF", True),
        ("IF ADDRESS OF M = NULL CONTINUE ELSE CALL 'X' USING M END-CALL MOVE 'C' TO M END-IF", False),
        ("IF ADDRESS OF M = NULL CONTINUE ELSE IF L = 'A' MOVE 'B' TO M END-IF MOVE 'C' TO M END-IF", False),
        ("IF ADDRESS OF M = NULL CONTINUE ELSE MOVE 'C' TO M END-IF MOVE 'D' TO M", True),
        # the dangling ELSE is the inner IF's: the outer (not-null) THEN goes on past it
        ("IF ADDRESS OF M NOT = NULL IF L = 'A' CONTINUE ELSE MOVE 'B' TO M END-IF END-IF", False),
        ("IF L = 'A' IF ADDRESS OF M = NULL CONTINUE ELSE CONTINUE ELSE MOVE 'B' TO M", True),
        ("IF ADDRESS OF M = NULL CONTINUE ELSE CONTINUE. MOVE 'B' TO M.", True),
        ("PERFORM UNTIL L = 'A' IF ADDRESS OF M NOT = NULL CONTINUE END-PERFORM MOVE 'B' TO M", True),
        ("EVALUATE L WHEN 'A' IF ADDRESS OF M NOT = NULL CONTINUE WHEN 'B' MOVE 'B' TO M END-EVALUATE", True),
        ("CALL 'X' USING L ON EXCEPTION IF ADDRESS OF M NOT = NULL CONTINUE END-CALL MOVE 'B' TO M", True),
        ("IF ADDRESS OF M NOT = NULL CALL 'X' USING M END-CALL MOVE 'B' TO M END-IF", False),
    ],
)  # fmt: skip
def test_an_omitted_item_is_named_only_outside_the_branch_its_null_test_guards(body, named):
    from gitgalaxy.tools.cobol_to_java.det import program as P

    assert P._names_item(body, "M") is named


_DATA = ["WORKING-STORAGE SECTION.", "01 ROUTINE PROCEDURE-POINTER.", "01 TOKEN POINTER.", "01 FC PIC X(12).",
         "01 BIG PIC X(8).", "01 SHORTY PIC X.", "01 CND PIC X(12).", "01 QD PIC S9(9) BINARY.",
         "LINKAGE SECTION.", "01 ANCHOR PIC X."]  # fmt: skip
_REGISTER = ["SET TOKEN TO ADDRESS OF BIG", "SET ROUTINE TO ENTRY 'HAND'", "CALL 'CEEHDLR' USING ROUTINE TOKEN FC"]


def _anchored(body: list[str], size: int = 8) -> dict[str, list[str]]:
    sib = h._le_program("SIB", ["LINKAGE SECTION.", f"01 S PIC X({size})."],
                        ["DISPLAY S", "MOVE 'changed!' TO S", "GOBACK."], " USING S")  # fmt: skip
    return {"HNDL": h._le_program("HNDL", _DATA, body), "HAND": h._ptr_handler("HAND", 10), "SIB": sib}


_PASS = [*_REGISTER, "MOVE 'ABCDEFGH' TO BIG", "SET ADDRESS OF ANCHOR TO TOKEN", "CALL 'SIB' USING ANCHOR",
         "DISPLAY BIG", "STOP RUN."]  # fmt: skip


@pytest.mark.parametrize(
    "body",
    [
        [*_REGISTER, "CALL 'SIB' USING ANCHOR", "STOP RUN."],  # a LINKAGE record nothing re-addresses
        [*_REGISTER, "CALL 'SIB' USING SHORTY", "STOP RUN."],  # storage of its own
        [*_REGISTER, "SET ADDRESS OF ANCHOR TO TOKEN", "CALL 'SIB' USING ANCHOR(1:1)", "STOP RUN."],
    ],
)
def test_a_short_argument_that_is_no_re_addressed_anchor_stays_refused(body):
    holes = h._translated_program(_anchored(body)).stats["holes"]
    assert any("SIB: a sibling program of this source" in x for x in holes), holes


def test_a_re_addressed_anchor_passes_the_sibling_s_length_behind_a_run_time_check():
    r = h._translated_program(_anchored(_PASS))
    assert r.stats["holes"] == [], r.stats["holes"]
    assert "fewer than 8 bytes of storage behind ANCHOR" in r.java and ".offset() + 8));" in r.java


_SIGNAL = [*_REGISTER, "MOVE LOW-VALUES TO CND", "MOVE X'03' TO CND(2:1)", "MOVE X'1B' TO CND(5:1)",
           "MOVE 'USR' TO CND(6:3)", "MOVE {q} TO QD", "CALL 'CEESGL' USING CND QD FC", "DISPLAY 'back'",
           "STOP RUN."]  # fmt: skip


@pytest.mark.parametrize("decl", ["PIC X(4)", "PIC S9(4) BINARY", "PIC S9(7) COMP-3", "PIC 9(4)"])
def test_a_q_data_token_that_is_no_4_byte_binary_item_is_refused(decl):
    progs = _anchored([x.format(q=0) for x in _SIGNAL])
    progs["HNDL"] = [x.replace("01 QD PIC S9(9) BINARY.", f"01 QD {decl}.") for x in progs["HNDL"]]
    holes = h._translated_program(progs).stats["holes"]
    assert any("CEESGL: q_data is not a 4-byte binary item" in x for x in holes), holes


def _run(progs: dict[str, list[str]], jdk: Path) -> subprocess.CompletedProcess:
    from javac_server import javac

    from gitgalaxy.tools.cobol_to_java.det import program as P

    r = h._translated_program(progs)
    assert r.stats["holes"] == [] and all(x.stats["holes"] == [] for x in r.extra)
    work = Path(tempfile.mkdtemp(prefix="t11114a"))
    src = work / "java"
    files = {
        f"{PKG}/service/{x.service}.java": x.java.replace("import org.springframework.stereotype.Service;\n", "")
        .replace("@Service\n", "") for x in (r, *r.extra)
    }  # fmt: skip
    files |= {
        f"{PKG}/{k}": v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/cics/")
    }
    files["org/springframework/beans/factory/ObjectProvider.java"] = (
        "package org.springframework.beans.factory;\npublic interface ObjectProvider<T> { T getObject(); }\n"
    )
    files.setdefault(f"{PKG}/call/CobolRef.java", (
        f"package {PKG}.call;\npublic final class CobolRef<T> {{ private T v; public CobolRef(T v) {{ this.v = v; }}"
        " public static <T> CobolRef<T> of(T v) { return new CobolRef<>(v); } public T get() { return v; }"
        " public void set(T v) { this.v = v; } }\n"
    ))  # fmt: skip
    files[f"{PKG}/entity/vsam/CobolRecords.java"] = (
        f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{ public static java.nio.charset.Charset charset()"
        " { return java.nio.charset.StandardCharsets.ISO_8859_1; } }\n"
    )
    # the constructor takes the providers in the order the service declares them
    head = r.java.split(f"public {r.service}(", 1)[1].split(")", 1)[0]
    args = ", ".join(f"() -> new {PKG}.service.{p.split('<')[1].split('>')[0]}()" for p in head.split(",") if "<" in p)
    files["Main.java"] = (
        f"public class Main {{ public static void main(String[] a) {{ new {PKG}.service.HndlService({args})"
        ".runProgram(); } }\n"
    )
    for rel, text in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    javac([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
           *sorted(str(f) for f in src.rglob("*.java"))], check=True)  # fmt: skip
    return subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                           str(work / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip


def test_the_anchor_s_bytes_and_the_q_data_token_at_run_time():
    pytest.importorskip("tree_sitter_language_pack")
    import test_det_programs as tdp

    jdk = tdp._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")

    def outcome(progs):
        out = _run(progs, jdk)
        return out.returncode, out.stdout.decode("utf-8"), out.stderr.decode("utf-8", "backslashreplace")

    code, out, err = outcome(_anchored(_PASS))
    assert (code, out) == (0, "ABCDEFGH\nchanged!\n"), err
    code, out, err = outcome(_anchored(_PASS, size=9))
    assert code and "CALL SIB: fewer than 9 bytes of storage behind ANCHOR" in err, err
    code, out, err = outcome(_anchored([x.format(q=0) for x in _SIGNAL]))
    assert code == 0 and out.endswith("back\n"), err
    code, out, err = outcome(_anchored([x.format(q=1) for x in _SIGNAL]))
    assert code and "back" not in out and "q_data_token that is not zero" in err, err
