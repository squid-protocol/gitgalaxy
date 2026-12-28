#!/usr/bin/env python3
"""COMMAREA fill scenarios: the inputs that see a pack / unpack mutant move or drop a field's bytes (#12394).

Group typing (#10822, the det port's default since #12291) copies every COMMAREA field into a typed Java field and back
(`pack_<group>()` / `unpack_<group>()`). A mutant there that moves a field's bytes, makes them longer or drops the copy
changes nothing a scenario can see while the field is blank and its neighbours are blank too -- and most CardDemo
scenarios leave the fields a program only carries through (CDEMO-TO-TRANID, CDEMO-CUST-LNAME, ...) blank. This tool
writes, per base scenario, a copy whose every COMMAREA field the base leaves unset holds a full-width value unlike its
neighbours (`A` .. `Z`, `0` .. `9`, starting at a different place per field), so a shifted, longer or missing copy
puts different bytes on the RETURN / XCTL COMMAREA or the screen. The base's own values stay: they steer the path.

It never states an expected result: the COBOL runs on each scenario and decides, as every other input (`strengthen.py`,
`survivor_attack.py try`). A filled scenario the port gets wrong is a port gap found: `run` says so and keeps nothing.

    python tests/tools/commarea_fill.py propose CASE [--bases 4] [--out F.json]
    python tests/tools/commarea_fill.py run CASE --work DIR [--bases 4] [--apply] [--jobs N]

`run`: the case's open survivors (the published run, less stated verdicts and what `survivor_attack.py` facts settle)
are attacked with the proposals (`survivor_attack.attack`); `--apply` appends the scenarios that killed something to
case.json. The next det-mutation run then counts the kills.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
DIGITS = "123456789"
WHY = (
    "#12394 commarea_fill: every COMMAREA field {base} leaves unset holds a full-width value unlike its neighbours, so "
    "a pack / unpack mutant that moves, lengthens or drops a field's bytes is seen"
)


def _digits(pic: str) -> int | None:
    """Digits of a numeric PICTURE (`9(09)`, `S9(4)V99`, `999`), None for anything else."""
    p = pic.upper().replace("S", "")
    if not re.fullmatch(r"(?:9(?:\(\d+\))?)+(?:V(?:9(?:\(\d+\))?)+)?", p):
        return None
    return sum(int(n) if n else 1 for n in re.findall(r"9(?:\((\d+)\))?", p))


def fill_value(field: dict[str, Any], k: int) -> str | int | None:
    """The k-th field's value: alphanumeric -- `bytes` characters of ALPHABET from position 7k; numeric DISPLAY / COMP /
    COMP-3 -- every digit position set (1-9 from position k), positive; None for what this does not fill (a FILLER,
    an edited or national item, a POINTER)."""
    name, pic, usage = field["name"], (field.get("pic") or "").upper(), (field.get("usage") or "").upper()
    if name.startswith("FILLER") or not pic:
        return None
    if usage in ("", "DISPLAY") and re.fullmatch(r"(?:[XA](?:\(\d+\))?)+", pic):
        return "".join(ALPHABET[(7 * k + i) % len(ALPHABET)] for i in range(int(field["bytes"])))
    digits = _digits(pic)
    if digits is None or usage not in ("", "DISPLAY", "COMP", "COMP-4", "BINARY", "COMP-3", "PACKED-DECIMAL", "COMP-5"):
        return None
    if "V" in pic.upper():
        return None  # a scaled item: left to a hand-written input
    return int("".join(DIGITS[(k + i) % len(DIGITS)] for i in range(digits)))


def bases(case: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """Up to n scenarios that pass a COMMAREA, one per (AID, the fields they set), those setting most first: the
    paths the case already proves with a COMMAREA. A fault, a short COMMAREA or a LINK entry is left as it is."""
    seen, out = set(), []
    pool = [
        s
        for s in case.get("scenarios") or []
        if isinstance(s.get("commarea"), dict)
        and not s.get("faults")
        and s.get("commarea_length") is None
        and not s.get("plain_entry")
        and not s["name"].endswith("-fill")
    ]
    for s in sorted(pool, key=lambda s: -len(s["commarea"])):
        key = (s.get("aid"), tuple(sorted(s["commarea"])))
        if key not in seen:
            seen.add(key)
            out.append(s)
        if len(out) >= n:
            break
    return out


def propose(case: dict[str, Any], fields: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    """The fill scenario of each base: the base, its COMMAREA's unset fields filled (`fill_value`)."""
    out = []
    for base in bases(case, n):
        ca = dict(base["commarea"])
        filled = 0
        for k, f in enumerate(fields):
            v = fill_value(f, k)
            if v is not None and f["name"] not in ca:
                ca[f["name"]] = v
                filled += 1
        if not filled:
            continue
        s = {key: v for key, v in base.items() if key not in ("name", "why", "commarea")}
        out.append({"name": f"{base['name']}-fill", **s, "commarea": ca, "why": WHY.format(base=base["name"])})
    return out


def case_inputs(case_name: str, n: int) -> list[dict[str, Any]]:
    import equivalence_cics as ec
    import mainframe_corpus as mc

    case = json.loads((Path(__file__).resolve().parent.parent / "equivalence" / case_name / "case.json").read_text())
    if case.get("kind") != "cics" or not case.get("commarea"):
        raise SystemExit(f"{case_name}: a CICS case with a typed COMMAREA only")
    (entry,) = mc.select([case["corpus"]])
    return propose(case, ec.commarea_fields(mc.require_clone(entry), case), n)


def open_survivors(case_name: str, work: Path) -> list[str]:
    """The survivors of the case's published run that no stated verdict accounts for and no fact settles."""
    import det_mutation as dm
    import survivor_attack as sa

    entry = dm.load()[case_name]
    stated, accounted = dm.stated(case_name), set(dm.ACCOUNTED)
    open_ = [
        s
        for s in entry["survived"]
        if not (
            s["id"] in stated
            and stated[s["id"]]["verdict"] in accounted
            and stated[s["id"]]["before"] == s["before"]
            and stated[s["id"]]["after"] == s["after"]
        )
    ]
    settled, *_ = sa.settle(case_name, work, open_)
    return [s["id"] for s in open_ if s["id"] not in settled]


def run(case_name: str, work: Path, n: int, jobs: int | None, apply: bool, timeout: float) -> int:
    import survivor_attack as sa

    proposals = case_inputs(case_name, n)
    if not proposals:
        print(f"{case_name}: no base scenario passes a COMMAREA with a field left to fill")
        return 0
    ids = open_survivors(case_name, work)
    if not ids:
        print(f"{case_name}: no open survivor")
        return 0
    work.mkdir(parents=True, exist_ok=True)
    inputs = work / f"{case_name}-fill.json"
    inputs.write_text(json.dumps(proposals, indent=1) + "\n", encoding="utf-8")
    print(f"{case_name}: {len(proposals)} fill scenario(s) against {len(ids)} open survivor(s)", flush=True)
    results = sa.attack(case_name, ids, inputs, work, timeout, jobs)
    killed = {i: r for i, r in results.items() if r.get("result") == "killed"}
    if results and all(r.get("result") not in ("killed", "survived", "stillborn") for r in results.values()):
        print(f"{case_name}: the port is not proven on the fill scenarios: a port gap to read, not a kill "
              f"({next(iter(results.values())).get('detail', '')[:300]})")  # fmt: skip
        return 1
    by = sorted({name for r in killed.values() for name in r.get("killed_by") or []})
    print(f"{case_name}: killed {len(killed)} of {len(ids)}; by {', '.join(by) or 'nothing'}")
    if apply and killed:
        keep = [p for p in proposals if p["name"] in by] or proposals
        chosen = work / f"{case_name}-fill-kept.json"
        chosen.write_text(json.dumps(keep, indent=1) + "\n", encoding="utf-8")
        return sa.apply_inputs(case_name, chosen)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("propose")
    p.add_argument("case")
    p.add_argument("--bases", type=int, default=4)
    p.add_argument("--out", type=Path)
    r = sub.add_parser("run")
    r.add_argument("case")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--bases", type=int, default=4)
    r.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 4))
    r.add_argument("--timeout", type=float, default=600)
    r.add_argument("--apply", action="store_true", help="append the scenarios that killed something to case.json")
    a = ap.parse_args(argv)
    if a.cmd == "propose":
        text = json.dumps(case_inputs(a.case, a.bases), indent=1) + "\n"
        if a.out:
            a.out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 0
    return run(a.case, a.work, a.bases, a.jobs, a.apply, a.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
