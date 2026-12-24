"""The all-Java chain of a job case (#8888; see equivalence_job.py): `"java_chain": true` on the case.

By default both sides of a step read what the COBOL side left, so each step is judged alone and a difference the comparison
lets pass (a FILLER byte) is gone before the next step. With `java_chain` the Java side of every step reads what the Java side
of the step before wrote, through the last one; the COBOL chain runs as before and stays the reference each step is compared
with. The first step of each dataset still starts from the case's own input.

  * a program step: its fed inputs and the generations it reads are replaced by Java's bytes in the directory its Java run
    reads (`staged`); its compared outputs are what Java leaves.
  * an online task: the same for its files, on both of its Java runs (service and facade).
  * an IDCAMS step: the step is run once more on Java's bytes, the Java runtime against the model there too; what it leaves
    must also be the COBOL chain's bytes, because a utility output has no layout that could excuse a difference.

`report["java_chain"]`: every hand-over with its record count, and how many records differed in bytes from the COBOL side's.
Refused by name (`check`): what is not carried on the Java side, a database, a whole generated job, a restart, a submitted job
or a job IBM ends.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import equivalence_gdg as gdg
import equivalence_job_db2 as job_db2
from equivalence_gdg import Unsupported

KEY = "java_chain"
_STEP_KEYS = {"case", "job", "inputs", "feeds", "parm", "gdg_in", "gdg_out", "forged_job", "idcams", "cics", "assume"}


def on(job: dict[str, Any]) -> bool:
    return job.get(KEY) is True


def check(job: dict[str, Any], cases: dict[str, dict[str, Any]]) -> None:
    if KEY not in job:
        return
    if job[KEY] is not True:
        raise Unsupported(f"{KEY} is true or absent")
    if bad := sorted({"restart", "ibm_stops", "ibm_bypasses", "utility_steps"} & set(job)):
        raise Unsupported(f"{KEY}: {bad[0]} is not carried on the Java side")
    for step in job["steps"]:
        name, case = step["case"], cases[step["case"]]
        if other := sorted(set(step) - _STEP_KEYS):
            raise Unsupported(f"{KEY}: step {name}: {other[0]} is not carried on the Java side")
        if {"db2", "ims", "mq"} & set(case):
            raise Unsupported(f"{KEY}: step {name}: a database or queue is not carried on the Java side")
        if "whole_job" in step.get("forged_job", {}):
            raise Unsupported(f"{KEY}: step {name}: whole_job is staged from the COBOL side")


def differing(cobol: bytes, java: bytes, reclen: int) -> int:
    """How many records are not the same bytes; a record only one side has counts."""
    a, b = ([d[k : k + reclen] for k in range(0, len(d), reclen)] for d in (cobol, java))
    return sum(x != y for x, y in zip(a, b, strict=False)) + abs(len(a) - len(b))


class Chain:
    """What the Java side has left so far."""

    def __init__(self, catalog: gdg.Catalog) -> None:
        self.outputs: dict[str, dict[str, bytes]] = {}
        self.catalog = catalog
        self.handed: list[dict[str, Any]] = []
        self.utilities: dict[str, Any] = {"steps": []}  # the IDCAMS steps' reports on Java's bytes

    def _hand(self, step: str, dd: str, what: str, cobol: bytes, java: bytes, reclen: int) -> bytes:
        if len(java) % reclen:
            raise Unsupported(f"{KEY}: {what}: Java left {len(java)} bytes, not whole records of {reclen}")
        self.handed.append({"step": step, "dd": dd, "from": what, "records": len(java) // reclen,
                            "differing_bytes": differing(cobol, java, reclen)})  # fmt: skip
        return java

    def fed(
        self,
        step: dict[str, Any],
        reclens: dict[str, int],
        cobol: dict[str, dict[str, bytes]],
        cobol_gens: gdg.Catalog,
        recode: Any,
    ) -> dict[str, bytes]:
        """{DD: what Java's earlier step left} for each dataset the step is fed. `recode(outputs, feed)` reads a feed
        as the step's data page needs it (`equivalence_job.fed_bytes`)."""
        out: dict[str, bytes] = {}
        for dd, ref in step.get("gdg_in", {}).items():
            what, parts = self.catalog.read(ref["base"], ref["gen"])
            theirs = b"".join(cobol_gens.read(ref["base"], ref["gen"])[1])
            out[dd] = self._hand(step["case"], dd, what, theirs, b"".join(parts), reclens[dd])
        for dd, feed in job_db2.dataset_feeds(step).items():
            java, theirs = recode(self.outputs, feed), recode(cobol, feed)
            what = f"{feed['step']}.{feed['dd']}"
            if java is None:
                raise Unsupported(f"{KEY}: Java's {feed['step']} left no {feed['dd']}")
            out[dd] = self._hand(step["case"], dd, what, theirs or b"", java, reclens[dd])
        return out

    def left(self, step: dict[str, Any], outputs: dict[str, bytes]) -> None:
        """What the Java side of a step wrote, its new generations catalogued."""
        self.outputs[step["case"]] = outputs
        for dd, base in step.get("gdg_out", {}).items():
            if dd not in outputs:
                raise Unsupported(f"{KEY}: Java's {step['case']} left no {dd} for {base}")
            self.catalog.create(base, outputs[dd])

    def report(self, steps: list[dict[str, Any]], expected: int) -> dict[str, Any]:
        """`ok`: every step ran on both sides and is equal, each read what Java's earlier step left."""
        uncompared = [s["case"] for s in steps if s.get("model_only") or s.get("cobol_only")]
        ok = len(steps) == expected and all(s["ok"] for s in steps) and not uncompared and bool(self.handed)
        return {"ok": ok, "hand_overs": self.handed}


def staged(cobol_dir: Path, into: Path, java: dict[str, bytes], cobol: dict[str, bytes]) -> Path:
    """The inputs a program step's Java run reads: the ones staged for the COBOL run, the fed ones replaced by Java's bytes.
    `cobol`: what the COBOL side was fed. Its staged file must be those very bytes, or the replacement would not be one."""
    shutil.rmtree(into, ignore_errors=True)
    into.mkdir(parents=True)
    for f in [*cobol_dir.glob("*.in"), *cobol_dir.glob("*.len")]:
        shutil.copy(f, into / f.name)
    for dd, data in java.items():
        path = into / f"{dd}.in"
        if not path.is_file() or path.read_bytes() != cobol[dd]:
            raise Unsupported(f"{KEY}: DD {dd} is not staged as the bytes the COBOL side was fed")
        path.write_bytes(data)
    return into


def utility_differs(cobol: dict[str, bytes], java: dict[str, bytes]) -> list[str]:
    """The DDs an IDCAMS step left with other bytes on Java's chain than on the COBOL one."""
    return sorted(dd for dd in {*cobol, *java} if cobol.get(dd) != java.get(dd))
