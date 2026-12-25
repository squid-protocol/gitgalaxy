#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#4510: MVS 3.8J (`IFOX00` Assembler XF + `IEWL`) batch HLASM oracle runner on the #8414 Hercules box.

Results may be published as MVS 3.8J, not z/OS, with no IBM endorsement (owner 2026-11-23, #8414). Runs era-compatible System/370 batch HLASM subroutines
(such as CardDemo `COBDATFT.asm` + `COCDATFT.mac`) natively on real IBM OS/VS Assembler XF (`IFOX00`) and
Linkage Editor (`IEWL`) under MVS 3.8J, passing DSECT-generated EBCDIC (`cp037`) input records via standard OS
`CALL` linkage (`R1 -> VL parm list`, `R13 -> 18F save area`, `R14 -> return`, `R15 -> entry / RC`) and capturing
exact EBCDIC output bytes + `R15` return codes from `SYSOUT=A` (`GGHLOUT`), decoded field by field through
`hlasm_dsect.layout_fields`.

Faithful or refused, never guessed:
* Programs using post-1978 / non-MVS-3.8J constructs (`EXEC CICS`, `DFHEIENT`, `EXEC SQL`, `EXEC DLI`,
  `AMODE 31`/`64`, `RMODE ANY`, z/Architecture or XA instructions such as `BAS`/`BRAS`/`LG`/`AHI`) are refused
  by name (`Mvs38jUnsupported`) and require z/OS capture (#4050).
* Every output carries `"provenance": "mvs38j-run"`.

CLI:
    python tests/tools/box/mvs38j/hlasm.py deck SOURCE.asm --dsect DSECT.mac [--record NAME] [--copy-dir DIR ...]
        [--count N] [--seed S] [--out DECK.jcl]
    python tests/tools/box/mvs38j/hlasm.py run  SOURCE.asm --dsect DSECT.mac --printer PRT.txt [...]
    python tests/tools/box/mvs38j/hlasm.py parse PRT.txt --job JOBNAME --dsect DSECT.mac [--record NAME]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
REPO = HERE.parents[3]
for _p in (str(REPO), str(TOOLS), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import equivalence_common as common  # noqa: E402
import equivalence_inputs as inputs  # noqa: E402
import hlasm_dsect  # noqa: E402
import runner  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402

PROVENANCE = runner.PROVENANCE  # "mvs38j-run"
EBCDIC = "cp037"
CHUNK_BYTES = 16  # 16 bytes -> 32 hex chars -> 59-column GGHLOUT card (well under 80 cols)

# Opcodes introduced after S/370 / OS/VS Assembler XF (XA, ESA/390, z/Architecture): not in MVS 3.8J IFOX00
_POST_S370_OPS = frozenset(
    {
        "BAS",
        "BASR",
        "BASSM",
        "BSM",
        "BRAS",
        "BRASL",
        "BRC",
        "BRCL",
        "J",
        "JE",
        "JNE",
        "JH",
        "JL",
        "JNH",
        "JNL",
        "JNO",
        "JO",
        "AHI",
        "AGHI",
        "LHI",
        "LGHI",
        "CHI",
        "CGHI",
        "MHI",
        "LG",
        "STG",
        "LGR",
        "LGF",
        "LLGF",
        "LLGC",
        "LLGH",
        "LARL",
        "MVCLE",
        "CLCLE",
        "SRST",
        "CGR",
        "AGR",
        "SGR",
    }
)

_GGHLOUT = re.compile(r"\bGGHLOUT\s+([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]+)\b")


class Mvs38jUnsupported(ValueError):
    """The HLASM program uses a construct that MVS 3.8J (`IFOX00`) cannot assemble or run."""


def check_s370_compatible(source_text: str, source_name: str = "<source>") -> tuple[str, list[str]]:
    """Verify `source_text` stays inside MVS 3.8J `IFOX00` (S/370 batch) scope.

    Returns `(entry_csect, copy_members)` or raises `Mvs38jUnsupported` naming the first incompatible construct.
    """
    stmts = hlasm_dsect._parse_statements(source_text)
    entry = ""
    copies: list[str] = []
    for st in stmts:
        op = st.op
        if op == "DFHEIENT" or (op == "EXEC" and st.operands.upper().startswith("CICS")):
            raise Mvs38jUnsupported(
                f"{source_name}:{st.line}: {op} {st.operands[:20].strip()} -- CICS does not exist in MVS 3.8J "
                "(requires z/OS capture, #4050)"
            )
        if op == "EXEC" and st.operands.upper().startswith(("SQL", "DLI")):
            sub = st.operands.split()[0].upper()
            raise Mvs38jUnsupported(
                f"{source_name}:{st.line}: EXEC {sub} -- {sub} does not exist in MVS 3.8J (requires z/OS capture, #4050)"
            )
        if op == "AMODE" and st.operands.strip().upper() not in ("24",):
            raise Mvs38jUnsupported(
                f"{source_name}:{st.line}: AMODE {st.operands.strip()} -- MVS 3.8J is 24-bit S/370 only "
                "(requires z/OS capture, #4050)"
            )
        if op == "RMODE" and st.operands.strip().upper() not in ("24",):
            raise Mvs38jUnsupported(
                f"{source_name}:{st.line}: RMODE {st.operands.strip()} -- MVS 3.8J is 24-bit S/370 only "
                "(requires z/OS capture, #4050)"
            )
        if op in _POST_S370_OPS:
            raise Mvs38jUnsupported(
                f"{source_name}:{st.line}: opcode {op} is post-S/370 (not in MVS 3.8J IFOX00; requires #4050)"
            )
        if op in ("CSECT", "START") and st.label and not entry:
            entry = st.label
        if op == "COPY":
            member = st.operands.strip().upper()
            if member and member not in copies:
                copies.append(member)
    if not entry:
        raise Mvs38jUnsupported(f"{source_name}: no named CSECT or START entry point found")
    if len(entry) > 8:
        raise Mvs38jUnsupported(f"{source_name}: CSECT name {entry!r} exceeds 8-character MVS external symbol limit")
    return entry, copies


def _format_hex_dc_cards(data: bytes) -> list[str]:
    """Emit `data` as valid 71-column HLASM `DC X'...'` cards (24 bytes / 48 hex chars per card)."""
    cards: list[str] = []
    for off in range(0, len(data), 24):
        chunk = data[off : off + 24].hex().upper()
        cards.append(f"         DC    X'{chunk}'")
    return cards


def build_driver_asm(target_csect: str, reclen: int, call_inputs: list[bytes]) -> list[str]:
    """Generate the S/370 `GGHLDRV` driver that calls `target_csect` for each EBCDIC record in `call_inputs`.

    Each call copies `reclen` bytes into `WORKBUF`, invokes `target_csect` with OS/360 standard linkage
    (`R1 -> VL parm list`, `R13 -> 18F save area`, `R14 -> return`, `R15 -> entry/RC`), and writes
    `GGHLOUT <CALL:4hex> <OFF:4hex> <RC:8hex> <BYTES:hex>` lines to `GGOUT` (`LRECL=80`).
    """
    if reclen <= 0 or reclen > 32767:
        raise ValueError(f"reclen must be in 1..32767, got {reclen}")
    if not call_inputs:
        raise ValueError("call_inputs must contain at least one record")
    for idx, rec in enumerate(call_inputs):
        if len(rec) != reclen:
            raise ValueError(f"call input {idx} has {len(rec)} bytes, expected {reclen}")

    n_calls = len(call_inputs)
    lines = [
        "GGHLDRV  CSECT",
        "         STM   14,12,12(13)",
        "         LR    12,15",
        "         USING GGHLDRV,12",
        "         LA    11,SAVEAREA",
        "         ST    13,4(,11)",
        "         ST    11,8(,13)",
        "         LR    13,11",
        "         OPEN  (GGOUT,(OUTPUT))",
        "         L     8,=A(CALLTBL)",
        f"         L     9,=F'{reclen}'",
        "         SR    10,10",
        "CALLLP   DS    0H",
        f"         C     10,=F'{n_calls}'",
        "         BNL   DONE",
        "* Copy call input into WORKBUF via S/370 MVCL",
        "         LA    2,WORKBUF",
        "         LR    3,9",
        "         LR    4,8",
        "         LR    5,9",
        "         MVCL  2,4",
        "* Call target CSECT with standard OS VL parameter list",
        "         LA    1,PARMLIST",
        f"         L     15,=V({target_csect})",
        "         BALR  14,15",
        "         ST    15,LASTRC",
        "         ST    10,CALLIDX",
        "* Emit WORKBUF in 16-byte hex chunks on GGOUT",
        "         SR    2,2",
        "CHUNKLP  DS    0H",
        "         CR    2,9",
        "         BNL   NEXTCALL",
        "         ST    2,CHUNKOFF",
        "         MVI   OUTLINE,C' '",
        "         MVC   OUTLINE+1(79),OUTLINE",
        "         MVC   OUTLINE(8),=C'GGHLOUT '",
        "* Format 2-byte call index (low halfword of CALLIDX)",
        "         UNPK  WORK5(5),CALLIDX+2(3)",
        "         NC    WORK5(4),=X'0F0F0F0F'",
        "         TR    WORK5(4),HEXTAB",
        "         MVC   OUTLINE+8(4),WORK5",
        "* Format 2-byte chunk offset (low halfword of CHUNKOFF)",
        "         UNPK  WORK5(5),CHUNKOFF+2(3)",
        "         NC    WORK5(4),=X'0F0F0F0F'",
        "         TR    WORK5(4),HEXTAB",
        "         MVC   OUTLINE+13(4),WORK5",
        "* Format 4-byte R15 return code",
        "         UNPK  WORK9(9),LASTRC(5)",
        "         NC    WORK9(8),=X'0F0F0F0F0F0F0F0F'",
        "         TR    WORK9(8),HEXTAB",
        "         MVC   OUTLINE+18(8),WORK9",
        "* Determine bytes remaining in this chunk: min(16, reclen - off)",
        "         LR    3,9",
        "         SR    3,2",
        f"         C     3,=F'{CHUNK_BYTES}'",
        "         BNH   CHUNKOK",
        f"         L     3,=F'{CHUNK_BYTES}'",
        "CHUNKOK  DS    0H",
        "         LR    4,3",
        "         LA    6,WORKBUF(2)",
        "         LA    7,OUTLINE+27",
        "BYTELP   DS    0H",
        "         UNPK  WORK3(3),0(2,6)",
        "         NC    WORK3(2),=X'0F0F'",
        "         TR    WORK3(2),HEXTAB",
        "         MVC   0(2,7),WORK3",
        "         LA    6,1(,6)",
        "         LA    7,2(,7)",
        "         BCT   3,BYTELP",
        "         PUT   GGOUT,OUTLINE",
        "         AR    2,4",
        "         B     CHUNKLP",
        "NEXTCALL DS    0H",
        "         AR    8,9",
        "         LA    10,1(,10)",
        "         B     CALLLP",
        "DONE     DS    0H",
        "         CLOSE (GGOUT)",
        "         L     13,SAVEAREA+4",
        "         LM    14,12,12(13)",
        "         SR    15,15",
        "         BR    14",
        "         LTORG",
        "SAVEAREA DS    18F",
        "PARMLIST DC    X'80',AL3(WORKBUF)",
        "CALLIDX  DS    F",
        "         DS    X",
        "CHUNKOFF DS    F",
        "         DS    X",
        "LASTRC   DS    F",
        "         DS    X",
        "WORK3    DS    CL3",
        "WORK5    DS    CL5",
        "WORK9    DS    CL9",
        "HEXTAB   DC    C'0123456789ABCDEF'",
        "OUTLINE  DS    CL80",
        "GGOUT    DCB   DDNAME=GGOUT,DSORG=PS,MACRF=PM,RECFM=FB,LRECL=80,       X",
        "               BLKSIZE=80",
        f"WORKBUF  DS    XL{reclen}",
        "         DS    X",
        "CALLTBL  DS    0X",
    ]
    for rec in call_inputs:
        lines.extend(_format_hex_dc_cards(rec))
    lines.append("         END   GGHLDRV")
    return lines


def _card_lines(text: str, label: str) -> list[str]:
    """Split source text into 80-column card images, refusing lines longer than 80 columns."""
    out: list[str] = []
    for i, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        if len(raw) > 80:
            raise ValueError(f"{label}:{i}: line is {len(raw)} columns (> 80)")
        out.append(raw)
    if out and out[-1] == "":
        out.pop()
    return out


def build_hlasm_deck(
    source_path: Path,
    call_inputs: list[bytes],
    reclen: int,
    copy_dirs: list[Path] | None = None,
    job: str = "GGHLASM",
) -> str:
    """Build a complete MVS 3.8J JCL deck (`[MACS ->] ASM -> DRV -> LKED -> GO`) for `source_path`.

    Raises `Mvs38jUnsupported` if the source uses non-MVS-3.8J constructs or has an unresolved `COPY` member.
    """
    job = job.upper()[:8]
    if not re.fullmatch(r"[A-Z@#$][A-Z0-9@#$]{0,7}", job):
        raise ValueError(f"invalid MVS job name: {job!r}")
    src_text = read_source(source_path).text
    entry, copies = check_s370_compatible(src_text, source_path.name)
    dirs = copy_dirs if copy_dirs is not None else [source_path.parent]

    staged_members: list[tuple[str, list[str]]] = []
    for member in copies:
        found = hlasm_dsect._find_copy_member(member, dirs)
        if found is None:
            raise Mvs38jUnsupported(f"{source_path.name}: COPY {member} resolves nowhere in {[str(d) for d in dirs]}")
        staged_members.append((member, _card_lines(read_source(found).text, found.name)))

    deck: list[str] = [
        f"//{job:<8s} JOB (1),'GG HLASM',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)",
    ]

    if staged_members:
        deck.extend(
            [
                "//MACS     EXEC PGM=IEBUPDTE,PARM=NEW",
                "//SYSPRINT DD SYSOUT=A",
                "//SYSUT2   DD DSN=&&MACLIB,DISP=(NEW,PASS),UNIT=SYSDA,",
                "//            SPACE=(TRK,(5,5,5)),",
                "//            DCB=(RECFM=FB,LRECL=80,BLKSIZE=3120)",
                "//SYSIN    DD DATA,DLM=$$",
            ]
        )
        for member, cards in staged_members:
            deck.append(f"./ ADD NAME={member}")
            deck.extend(cards)
        deck.append("$$")

    deck.append("//ASM      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'")
    if staged_members:
        deck.append("//SYSLIB   DD DSN=&&MACLIB,DISP=(OLD,PASS)")
        deck.append("//         DD DSN=SYS1.MACLIB,DISP=SHR")
    else:
        deck.append("//SYSLIB   DD DSN=SYS1.MACLIB,DISP=SHR")
    deck.extend(
        [
            "//SYSUT1   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSUT2   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSUT3   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSPRINT DD SYSOUT=A",
            "//SYSGO    DD DSN=&&OBJ,DISP=(NEW,PASS),UNIT=SYSDA,",
            "//            SPACE=(TRK,(5,5)),",
            "//            DCB=(RECFM=FB,LRECL=80,BLKSIZE=3200)",
            "//SYSIN    DD DATA,DLM=$$",
            *_card_lines(src_text, source_path.name),
            "$$",
            "//DRV      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'",
            "//SYSLIB   DD DSN=SYS1.MACLIB,DISP=SHR",
            "//SYSUT1   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSUT2   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSUT3   DD UNIT=SYSDA,SPACE=(CYL,(2,1))",
            "//SYSPRINT DD SYSOUT=A",
            "//SYSGO    DD DSN=&&DRVOBJ,DISP=(NEW,PASS),UNIT=SYSDA,",
            "//            SPACE=(TRK,(5,5)),",
            "//            DCB=(RECFM=FB,LRECL=80,BLKSIZE=3200)",
            "//SYSIN    DD DATA,DLM=$$",
            *build_driver_asm(entry, reclen, call_inputs),
            "$$",
            "//LKED     EXEC PGM=IEWL,PARM='LIST,XREF,LET',COND=(4,LT)",
            "//SYSLIN   DD DSN=&&OBJ,DISP=(OLD,DELETE)",
            "//         DD DSN=&&DRVOBJ,DISP=(OLD,DELETE)",
            "//         DD *",
            " ENTRY GGHLDRV",
            " NAME GGHLRUN(R)",
            "/*",
            "//SYSLMOD  DD DSN=&&LOADSET(GGHLRUN),DISP=(NEW,PASS),UNIT=SYSDA,",
            "//            SPACE=(TRK,(5,5,1))",
            "//SYSUT1   DD UNIT=SYSDA,SPACE=(TRK,(5,5))",
            "//SYSPRINT DD SYSOUT=A",
            "//GO       EXEC PGM=*.LKED.SYSLMOD,COND=(4,LT)",
            "//GGOUT    DD SYSOUT=A,DCB=(RECFM=FB,LRECL=80,BLKSIZE=80)",
            "//",
        ]
    )
    for i, card in enumerate(deck, 1):
        if len(card) > 80:
            raise ValueError(f"generated deck card {i} is {len(card)} columns (> 80): {card!r}")
    return "\n".join(deck) + "\n"


def parse_hlasm_output(log_text: str, job: str | None = None) -> dict[str, Any]:
    """Parse an MVS 3.8J JES2 printer log for a `build_hlasm_deck` run.

    Returns `{provenance: 'mvs38j-run', ok, error, job, steps, abends, calls: [{index, rc, bytes_hex}]}`.
    """
    parsed = runner.parse_log(log_text, job)
    jobs = parsed["jobs"]
    if not jobs:
        return {
            "provenance": PROVENANCE,
            "ok": False,
            "error": f"job {job or '(any)'} not found in printer log",
            "job": job,
            "steps": [],
            "abends": [],
            "calls": [],
        }
    jrec = jobs[0]
    if jrec["jcl_error"]:
        return {
            "provenance": PROVENANCE,
            "ok": False,
            "error": "JCL error (IEF452I)",
            "job": jrec["job"],
            "steps": jrec["steps"],
            "abends": jrec["abends"],
            "calls": [],
        }
    if jrec["abends"]:
        ab = jrec["abends"][0]
        return {
            "provenance": PROVENANCE,
            "ok": False,
            "error": f"step {ab['step']} abended {ab['system']} {ab['user']}",
            "job": jrec["job"],
            "steps": jrec["steps"],
            "abends": jrec["abends"],
            "calls": [],
        }
    for s in jrec["steps"]:
        if s["step"] in ("MACS", "ASM", "DRV", "LKED") and s["executed"] and (s["cond_code"] or 0) > 4:
            return {
                "provenance": PROVENANCE,
                "ok": False,
                "error": f"build step {s['step']} failed with COND CODE {s['cond_code']:04d}",
                "job": jrec["job"],
                "steps": jrec["steps"],
                "abends": [],
                "calls": [],
            }
    go_step = next((s for s in jrec["steps"] if s["step"] == "GO"), None)
    if go_step is None or not go_step["executed"]:
        return {
            "provenance": PROVENANCE,
            "ok": False,
            "error": "GO step did not execute",
            "job": jrec["job"],
            "steps": jrec["steps"],
            "abends": [],
            "calls": [],
        }

    # Reassemble GGHLOUT lines per call index in chunk offset order
    chunks: dict[int, dict[int, bytes]] = {}
    rcs: dict[int, int] = {}
    for line in log_text.splitlines():
        m = _GGHLOUT.search(line)
        if not m:
            continue
        idx = int(m.group(1), 16)
        off = int(m.group(2), 16)
        rc = int.from_bytes(bytes.fromhex(m.group(3)), "big", signed=True)
        payload = bytes.fromhex(m.group(4))
        chunks.setdefault(idx, {})[off] = payload
        rcs[idx] = rc

    calls: list[dict[str, Any]] = []
    for idx in sorted(chunks):
        ordered = sorted(chunks[idx].items())
        buf = bytearray()
        for off, part in ordered:
            if off != len(buf):
                return {
                    "provenance": PROVENANCE,
                    "ok": False,
                    "error": f"call {idx}: missing chunk before offset {off} (have {len(buf)} bytes)",
                    "job": jrec["job"],
                    "steps": jrec["steps"],
                    "abends": [],
                    "calls": [],
                }
            buf.extend(part)
        calls.append({"index": idx, "rc": rcs[idx], "bytes_hex": bytes(buf).hex().upper()})

    return {
        "provenance": PROVENANCE,
        "ok": True,
        "error": None,
        "job": jrec["job"],
        "steps": jrec["steps"],
        "abends": [],
        "calls": calls,
    }


def generate_dsect_call_inputs(
    corpus: Path,
    dsect_rel: str,
    record: str | None = None,
    copy_dirs: list[Path] | None = None,
    count: int = 8,
    seed: int = 4510,
    field_rules: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], int, list[bytes]]:
    """Generate `count` EBCDIC (`cp037`) DSECT input records using `#3804` (`equivalence_inputs.generate_dataset`)."""
    fields = common.layout_fields(corpus, dsect_rel, record, copy_dirs=copy_dirs, occurrences=True)
    reclen = max(f["offset"] + f["bytes"] for f in fields)
    spec = {
        "organization": "sequential",
        "reclen": reclen,
        "generate": {
            "copybook": dsect_rel,
            "record": record,
            "records": count,
            "seed": seed,
            "fields": field_rules or {},
        },
    }
    blob, _ = inputs.generate_dataset("DSECT", spec, fields, {}, code_page=EBCDIC, data_encoding=EBCDIC)
    records = [blob[i : i + reclen] for i in range(0, len(blob), reclen)]
    return fields, reclen, records


def compare_mvs_vs_port(
    mvs_calls: list[dict[str, Any]],
    port_calls: list[tuple[bytes, int]],
    fields: list[dict[str, Any]],
    reclen: int,
    port_encoding: str = common.DEFAULT_DATA_ENCODING,
) -> dict[str, Any]:
    """Compare MVS 3.8J EBCDIC (`cp037`) call outputs against a replacement port's outputs field by field."""
    left_blob = b"".join(bytes.fromhex(c["bytes_hex"]) for c in mvs_calls)
    right_blob = b"".join(rec for rec, _ in port_calls)
    rec_diff = common.diff_records(
        left_blob,
        right_blob,
        reclen,
        fields,
        code_page=EBCDIC,
        data_encoding=EBCDIC,
        right_encoding=port_encoding,
    )
    rc_diffs = [
        {"call": i + 1, "mvs_rc": mvs_calls[i]["rc"], "port_rc": port_calls[i][1]}
        for i in range(min(len(mvs_calls), len(port_calls)))
        if mvs_calls[i]["rc"] != port_calls[i][1]
    ]
    return {
        "provenance": PROVENANCE,
        "equal": rec_diff["equal"] == rec_diff["records"] and not rc_diffs,
        "records": rec_diff["records"],
        "records_equal": rec_diff["equal"],
        "diffs": rec_diff["diffs"],
        "rc_diffs": rc_diffs,
        "layout_bytes": rec_diff["layout_bytes"],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="MVS 3.8J IFOX00 batch HLASM runner (#4510)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for cmd_name in ("deck", "run"):
        sp = sub.add_parser(cmd_name)
        sp.add_argument("source", type=Path, help="HLASM .asm source file")
        sp.add_argument("--dsect", type=Path, required=True, help="DSECT file (.mac/.asm)")
        sp.add_argument("--record", default=None, help="DSECT or group name (default: first DSECT)")
        sp.add_argument("--copy-dir", action="append", default=[], type=Path)
        sp.add_argument("--count", type=int, default=8)
        sp.add_argument("--seed", type=int, default=4510)
        sp.add_argument("--job", default="GGHLASM")
        if cmd_name == "deck":
            sp.add_argument("--out", type=Path, default=None)
        else:
            sp.add_argument("--printer", type=Path, required=True)
            sp.add_argument("--host", default="127.0.0.1")
            sp.add_argument("--port", type=int, default=3505)
            sp.add_argument("--timeout", type=float, default=120.0)

    pp = sub.add_parser("parse")
    pp.add_argument("printer_file", type=Path)
    pp.add_argument("--job", default="GGHLASM")
    pp.add_argument("--dsect", type=Path, default=None)
    pp.add_argument("--record", default=None)

    args = ap.parse_args(argv)
    if args.cmd == "parse":
        text = args.printer_file.read_bytes().decode("utf-8", "backslashreplace")
        res = parse_hlasm_output(text, args.job)
        if args.dsect is not None and res["ok"]:
            fields = common.layout_fields(args.dsect.parent, args.dsect.name, args.record, occurrences=True)
            for c in res["calls"]:
                raw = bytes.fromhex(c["bytes_hex"])
                c["fields"] = {
                    f["name"]: str(
                        common.decode_field(
                            raw[f["offset"] : f["offset"] + f["bytes"]],
                            f["pic"],
                            f["usage"],
                            EBCDIC,
                            f.get("sign_separate", False),
                            EBCDIC,
                        )
                    )
                    for f in fields
                    if f["name"] != "FILLER"
                }
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1

    copy_dirs = [args.source.parent, args.dsect.parent, *args.copy_dir]
    _, reclen, records = generate_dsect_call_inputs(
        args.dsect.parent, args.dsect.name, args.record, copy_dirs=copy_dirs, count=args.count, seed=args.seed
    )
    deck = build_hlasm_deck(args.source, records, reclen, copy_dirs=copy_dirs, job=args.job)
    if args.cmd == "deck":
        if args.out is not None:
            args.out.write_text(deck, encoding="ascii")
        else:
            sys.stdout.write(deck)
        return 0

    before = args.printer.stat().st_size if args.printer.is_file() else 0
    with tempfile.NamedTemporaryFile("w", suffix=".jcl", encoding="ascii", delete=True) as tf:
        tf.write(deck)
        tf.flush()
        runner.submit(tf.name, args.host, args.port)
    if not runner.wait_for_job(args.printer, args.job.upper()[:8], args.timeout, before):
        print(f"hlasm: {args.job} did not end within {args.timeout:.0f} s", file=sys.stderr)
        return 1
    text = args.printer.read_bytes()[before:].decode("utf-8", "backslashreplace")
    res = parse_hlasm_output(text, args.job)
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
