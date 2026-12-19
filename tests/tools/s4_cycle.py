"""S4 first cut (#11324, part of #8888): CardDemo's smallest operating cycle, hand-wired, run on both sides.

    POSTTRAN (CBTRN02C, batch) -> COTRN01C (online: reads the TRANSACT the batch wrote)
                               -> COBIL00C (online: reads ACCTDAT / TRANSACT, pays an account: writes both)
                               -> INTCALC (CBACT04C, batch: reads the ACCTDAT the online payment wrote)

Each leg is the existing case, proven COBOL-vs-Java by `equivalence.py run` with `--case-file` (a copy of the case whose
dataset `input` is the earlier leg's COBOL-side output: the same bytes go to both sides, so one hand-over serves both).
The job harness (`equivalence_job.py`) refuses a CICS step by name, so the wiring here is this script's, not a job
case's and not read from the JCL. Same claim boundary as every L2+ proof: GnuCOBOL plus our stub, not z/OS.

    python tests/tools/s4_cycle.py run --work /tmp/gitgalaxy-scratch/claude/s4   # needs equivalence_env.py --shell
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES = REPO_ROOT / "tests" / "equivalence"
COMMAREA = {
    "CDEMO-FROM-TRANID": "CT00",
    "CDEMO-FROM-PROGRAM": "COTRN00C",
    "CDEMO-USER-ID": "USER0001",
    "CDEMO-USER-TYPE": "U",
    "CDEMO-PGM-CONTEXT": 1,
}
BILL_COMMAREA = {**COMMAREA, "CDEMO-FROM-TRANID": "CM00", "CDEMO-FROM-PROGRAM": "COMEN01C"}
PAID_ACCOUNT = "00000000001"
POSTED_TRAN = "0000000000683580"  # posted by POSTTRAN (the first of its 264)
REJECTED_TRAN = "0000000040455859"  # in the shipped data, rejected by POSTTRAN (DALYREJS): absent from what it wrote


def fixed_lines(data: bytes, reclen: int) -> bytes:
    """Whole fixed-length records as the text lines a case's dataset `input` is read from."""
    if len(data) % reclen:
        raise ValueError(f"{len(data)} bytes is not whole records of {reclen}")
    return b"".join(data[i : i + reclen] + b"\n" for i in range(0, len(data), reclen))


def _screen(name: str, commarea: dict[str, Any], receive: dict[str, str]) -> dict[str, Any]:
    return {"name": name, "aid": "DFHENTER", "commarea": commarea, "receive": receive}


def with_inputs(case: dict[str, Any], inputs: dict[str, str], case_dir: Path) -> dict[str, Any]:
    """`case` with each named dataset's `input` replaced (and its `append` dropped); `@case/` inputs made absolute so the
    copy can live in a scratch directory."""
    out = copy.deepcopy(case)
    for spec in out["datasets"].values():
        if spec.get("input", "").startswith("@case/"):
            spec["input"] = str(case_dir / spec["input"][len("@case/") :])
    for dd, path in inputs.items():
        out["datasets"][dd]["input"] = path
        out["datasets"][dd].pop("append", None)
    return out


def _load(name: str) -> dict[str, Any]:
    return json.loads((CASES / name / "case.json").read_text(encoding="utf-8"))


def _run(name: str, case: dict[str, Any], work: Path, leg: str) -> list[str]:
    case_file = work / f"{leg}.case.json"
    case_file.write_text(json.dumps(case, indent=1), encoding="utf-8")
    cmd = [
        sys.executable,
        str(REPO_ROOT / "tests/tools/equivalence.py"),
        "run",
        name,
        "--faults",
        "none",
        "--keep",
        str(work / leg),
    ]
    if leg != "post":
        cmd += ["--case-file", str(case_file)]
    done = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    lines = [ln for ln in done.stdout.splitlines() if " equal" in ln or "RETURN-CODE" in ln or "differ" in ln.lower()]
    print(f"== {leg}: exit {done.returncode}")
    print("\n".join(lines))
    if done.returncode:
        raise SystemExit(f"leg {leg} did not prove (exit {done.returncode}); see {work / leg}")
    return lines


def _lines_file(src: Path, dst: Path, reclen: int) -> str:
    dst.write_bytes(fixed_lines(src.read_bytes(), reclen))
    return str(dst)


def run_cycle(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    _run("carddemo-posttran", _load("carddemo-posttran"), work, "post")
    post = work / "post" / "cobol"
    tran = _lines_file(post / "TRANFILE.out", work / "transact_from_batch.txt", 350)
    acct = _lines_file(post / "ACCTFILE.out", work / "acct_from_batch.txt", 300)
    tcat = _lines_file(post / "TCATBALF.out", work / "tcat_from_batch.txt", 50)

    view = with_inputs(
        _load("carddemo-tranview"), {"AWS.M2.CARDDEMO.TRANSACT.VSAM.KSDS": tran}, CASES / "carddemo-tranview"
    )
    view["scenarios"] = [
        _screen("batch-posted-transaction", COMMAREA, {"COTRN1A": {"TRNIDINI": POSTED_TRAN}}),
        _screen("batch-rejected-transaction", COMMAREA, {"COTRN1A": {"TRNIDINI": REJECTED_TRAN}}),
    ]
    _run("carddemo-tranview", view, work, "tranview")

    bill = with_inputs(
        _load("carddemo-billpay"),
        {"AWS.M2.CARDDEMO.ACCTDATA.VSAM.KSDS": acct, "AWS.M2.CARDDEMO.TRANSACT.VSAM.KSDS": tran},
        CASES / "carddemo-billpay",
    )
    bill["datasets"]["AWS.M2.CARDDEMO.CARDXREF.VSAM.KSDS"].pop("append", None)
    pay = {"ACTIDINI": PAID_ACCOUNT, "CONFIRMI": "Y"}
    bill["scenarios"] = [
        _screen("show-balance", BILL_COMMAREA, {"COBIL0A": {"ACTIDINI": PAID_ACCOUNT}}),
        _screen("pay-the-balance", BILL_COMMAREA, {"COBIL0A": pay}),
    ]
    _run("carddemo-billpay", bill, work, "billpay")
    paid = work / "billpay" / "cobol" / "scenarios" / "pay-the-balance" / "files" / "AWS.M2.CARDDEMO.ACCTDATA.VSAM.KSDS"
    acct2 = _lines_file(paid, work / "acct_after_billpay.txt", 300)

    calc = with_inputs(_load("carddemo-intcalc"), {"ACCTFILE": acct2, "TCATBALF": tcat}, CASES / "carddemo-intcalc")
    _run("carddemo-intcalc", calc, work, "intcalc")
    balances = [
        (leg, p.read_bytes()[: 11 + 1 + 11].decode("latin-1"))
        for leg, p in (
            ("POSTTRAN", post / "ACCTFILE.out"),
            ("BILLPAY", paid),
            ("INTCALC", work / "intcalc" / "cobol" / "ACCTFILE.out"),
        )
    ]
    print("account 1 after each leg (key, active flag, balance):", balances)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run",))
    ap.add_argument("--work", type=Path, required=True)
    args = ap.parse_args()
    run_cycle(args.work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
