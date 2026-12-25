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
"""#4510: run `hlasm_diff`'s instruction snippets on the MVS 3.8J box and compare with the POPS interpreter.

    snippets.py decks OUT                  # one job per snippet IFOX00 can assemble (anywhere)
    snippets.py submit OUT --printer FILE  # send them to a started box in batches; OUT/printer.txt (on the box host)
    snippets.py compare OUT [--record F]   # OUT/printer.txt against hlasm_interp (anywhere)

Each CICS-shaped snippet becomes a batch program that clears its registers and work storage, runs the same
instructions and prints R2-R7 and the fields `hlasm_diff` compares. A published result says MVS 3.8J, not z/OS,
with no IBM endorsement (owner 2026-11-23, #8414). The box is an emulator: a disagreement is read against IBM's
manual, never taken as the answer by itself."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "tools"), str(HERE)]

import runner  # noqa: E402

BATCH = 20  # jobs per card stream: one connection a job stalled the socket reader
PUBLICATION = "MVS 3.8J (a 1981 IBM release run under Hercules), not z/OS; no IBM endorsement (owner 2026-11-23, #8414)"


def _harness():
    """The snippet and interpreter modules, imported late: `submit` runs on the box host without them."""
    import hlasm as mvs
    import hlasm_diff as D
    import hlasm_interp as H

    return mvs, D, H


def all_cases() -> dict[str, list[str]]:
    """`hlasm_diff`'s cases, then SLA around a count of 32, where the emulator was seen to differ from the manual."""
    _, D, _ = _harness()
    out = dict(D.cases())
    for hi, lo, tag in ((0xFFFF, 0xFFFF, "m1"), (0, 1, "p1"), (0x8000, 0, "min"), (0xC000, 0, "c0")):
        for k in (30, 31, 32, 33, 62, 63):
            out[f"probe-sla-{tag}-{k}"] = [
                *D.word(hi, lo), f"         SLA   R2,{k}", "         BO    T", "         LA    R5,1",
                "         B     DONE", "T        EQU   *", "         LA    R5,2", "DONE     EQU   *",
            ]  # fmt: skip
    return out


def field_lengths(name, code):
    _, D, H = _harness()
    fields = D.BYTES.get(name, ())
    if not fields:
        return []
    syms = H.Machine(D.source(code)).syms
    return [(f, syms[f].length) for f in fields]


def program(name, code):
    _, D, _ = _harness()
    data = []
    if D.DATA in code:
        at = code.index(D.DATA)
        code, data = code[:at], code[at + 1 :]
    fields = field_lengths(name, code if not data else [*code, D.DATA, *data])
    size = 24 + sum(n for _, n in fields)
    lines_out = (size + 15) // 16
    move, off = ["         MVC   GGBUF(24),GGREGS"], 24
    for f, n in fields:
        move.append(f"         MVC   GGBUF+{off}({n}),{f}")
        off += n
    clear = [f"         SR    {r},{r}" for r in (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 14, 15)]
    src = [
        "PROG     CSECT",
        "         STM   14,12,12(13)",
        "         BALR  12,0",
        "         USING *,12",
        "         ST    13,GGSAVE+4",
        "         LA    14,GGSAVE",
        "         ST    14,8(,13)",
        "         LR    13,14",
        "         XC    GGWS(GGWSL),GGWS",
        *clear,
        *code,
        "         STM   2,7,GGREGS",
        *move,
        "         OPEN  (GGOUT,(OUTPUT))",
        "         LA    6,GGBUF",
        f"         LA    8,{lines_out}",
        "GGLINE   MVI   GGOUTL,C' '",
        "         MVC   GGOUTL+1(79),GGOUTL",
        "         MVC   GGOUTL(12),=C'GGSNIP @NUM '",
        "         LA    7,GGOUTL+12",
        "         LA    3,16",
        "GGBYTE   UNPK  GGW3(3),0(2,6)",
        "         NC    GGW3(2),=X'0F0F'",
        "         TR    GGW3(2),GGHEX",
        "         MVC   0(2,7),GGW3",
        "         LA    6,1(,6)",
        "         LA    7,2(,7)",
        "         BCT   3,GGBYTE",
        "         PUT   GGOUT,GGOUTL",
        "         BCT   8,GGLINE",
        "         CLOSE (GGOUT)",
        "         L     13,GGSAVE+4",
        "         LM    14,12,12(13)",
        "         SR    15,15",
        "         BR    14",
        "GGSAVE   DS    18F",
        "GGREGS   DS    6F",
        f"GGBUF    DS    XL{lines_out * 16}",
        "         DS    X",
        "GGW3     DS    CL3",
        "GGHEX    DC    C'0123456789ABCDEF'",
        "GGOUTL   DS    CL80",
        "GGOUT    DCB   DDNAME=GGOUT,DSORG=PS,MACRF=PM,RECFM=FB,LRECL=80,       X",
        "               BLKSIZE=80",
        "GGWS     DS    0D",
        *D.PRELUDE[1:-1],
        "GGWSL    EQU   *-GGWS",
        "         LTORG",
        "         DS    0F",
        *data,
        *D.ENDING[:-1],
        "R8       EQU   8",
        "R13      EQU   13",
        "R15      EQU   15",
        "         END   PROG",
    ]
    # IFOX00 (Assembler XF) takes no underscore in a symbol; `@` is a national character it does take
    return [re.sub(r"(?<=[A-Z0-9])_(?=[A-Z0-9])", "@", x) for x in src], fields


def deck(num, src):
    job = f"GS{num:04d}"
    cards = [
        f"//{job:<8} JOB (1),'GG SNIP',CLASS=A,MSGCLASS=A,MSGLEVEL=(1,1)",
        "//ASM      EXEC PGM=IFOX00,PARM='OBJECT,NODECK'",
        "//SYSLIB   DD DSN=SYS1.MACLIB,DISP=SHR",
        *[f"//SYSUT{i}   DD UNIT=SYSDA,SPACE=(CYL,(2,1))" for i in (1, 2, 3)],
        "//SYSPRINT DD SYSOUT=A",
        "//SYSGO    DD DSN=&&OBJ,DISP=(NEW,PASS),UNIT=SYSDA,",
        "//            SPACE=(TRK,(5,5)),",
        "//            DCB=(RECFM=FB,LRECL=80,BLKSIZE=3200)",
        "//SYSIN    DD DATA,DLM=$$",
        *[x.replace("@NUM", f"{num:04d}") for x in src],
        "$$",
        "//LKED     EXEC PGM=IEWL,PARM='LIST,LET',COND=(4,LT)",
        "//SYSLIN   DD DSN=&&OBJ,DISP=(OLD,DELETE)",
        "//SYSLMOD  DD DSN=&&LOADSET(GGSNIP),DISP=(NEW,PASS),UNIT=SYSDA,",
        "//            SPACE=(TRK,(5,5,1))",
        "//SYSUT1   DD UNIT=SYSDA,SPACE=(TRK,(5,5))",
        "//SYSPRINT DD SYSOUT=A",
        "//GO       EXEC PGM=*.LKED.SYSLMOD,COND=(4,LT)",
        "//GGOUT    DD SYSOUT=A,DCB=(RECFM=FB,LRECL=80,BLKSIZE=80)",
        "//SYSUDUMP DD DUMMY",
        "//",
    ]
    long = [c for c in cards if len(c) > 80]
    if long:
        raise ValueError(f"cards past column 80: {long}")
    return "\n".join(cards) + "\n"


def decks(out: Path) -> dict:
    mvs, _, _ = _harness()
    (out / "decks").mkdir(parents=True, exist_ok=True)
    index, skipped = [], {}
    for num, (name, code) in enumerate(all_cases().items()):
        src, _ = program(name, code)
        try:
            mvs.check_s370_compatible("\n".join(src) + "\n", name)
        except mvs.Mvs38jUnsupported as e:
            skipped[name] = str(e).split(" -- ")[0].split(": ", 1)[1]
            continue
        (out / "decks" / f"GS{num:04d}.jcl").write_text(deck(num, src), encoding="ascii")
        index.append([num, name])
    meta = {"run": index, "skipped": skipped}
    (out / "index.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


def submit(out: Path, printer: Path, timeout: float = 180.0) -> list[str]:
    """Send the decks in batches; the jobs that did not end. Start the box first: a start begins the printer file again."""
    jobs = sorted((out / "decks").glob("*.jcl"))
    before = printer.stat().st_size
    late: list[str] = []
    for i in range(0, len(jobs), BATCH):
        batch = jobs[i : i + BATCH]
        (out / "batch.jcl").write_text("".join(d.read_text(encoding="ascii") for d in batch), encoding="ascii")
        runner.submit(str(out / "batch.jcl"))
        missed = [d.stem for d in batch if not runner.wait_for_job(printer, d.stem, timeout, before)]
        late += missed
        if len(missed) == len(batch):
            break
    time.sleep(5)
    (out / "printer.txt").write_bytes(printer.read_bytes()[before:])
    return late


def compare(out: Path, log: str) -> dict:
    _, D, H = _harness()
    meta = json.loads((out / "index.json").read_text(encoding="utf-8"))
    cases = all_cases()
    got: dict[int, bytes] = {}
    for m in re.finditer(r"GGSNIP (\d{4}) ([0-9A-F]{32})", log):
        got[int(m.group(1))] = got.get(int(m.group(1)), b"") + bytes.fromhex(m.group(2))
    agree, differ, silent = [], {}, []
    for num, name in meta["run"]:
        code = cases[name]
        want = D.interpret(code, name)
        if num not in got:
            silent.append(name)
            continue
        raw = got[num]
        have = {f"R{n}": int.from_bytes(raw[4 * i : 4 * i + 4], "big") for i, n in enumerate(D.OBSERVED)}
        off = 24
        for f, n in field_lengths(name, code):
            for i in range(n):
                b = raw[off + i]
                have[f"{f}[{i}]"] = b if name in D.RAW else ord(bytes([b]).decode(H.EBCDIC))
            off += n
        bad = {k: {"interpreter": want[k], "box": have[k]} for k in want if want[k] != have[k]}
        if bad:
            differ[name] = bad
        else:
            agree.append(name)
    return {"agree": agree, "differ": differ, "no_output": silent, "not_run": meta["skipped"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="hlasm_diff's snippets on MVS 3.8J (#4510)")
    ap.add_argument("cmd", choices=("decks", "submit", "compare"))
    ap.add_argument("out", type=Path)
    ap.add_argument("--printer", type=Path)
    ap.add_argument("--record", type=Path, help="compare: write the result here")
    args = ap.parse_args(argv)
    if args.cmd == "decks":
        meta = decks(args.out)
        print(f"{len(meta['run'])} decks, {len(meta['skipped'])} not S/370")
        return 0
    if args.cmd == "submit":
        if args.printer is None:
            ap.error("submit needs --printer")
        late = submit(args.out, args.printer)
        print(f"jobs that did not end: {late}")
        return 1 if late else 0
    res = compare(args.out, (args.out / "printer.txt").read_bytes().decode("utf-8", "backslashreplace"))
    print(f"agree {len(res['agree'])}, differ {len(res['differ'])}, no output {len(res['no_output'])}")
    for name, bad in res["differ"].items():
        print("  DIFF", name, bad)
    if args.record:
        rec = {"provenance": "mvs38j-run", "publication": PUBLICATION, **res}
        args.record.parent.mkdir(parents=True, exist_ok=True)
        args.record.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    return 0 if not res["no_output"] else 1


if __name__ == "__main__":
    sys.exit(main())
