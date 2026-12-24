"""An IMS database handed from step to step of a job case (#8888, #11324 S4; see equivalence_job.py).

A step that runs DL/I, a batch program or an online task, is fed a database an earlier step left:

    "feeds": {"IMS DBPAUTP0": {"step": "<step case>", "dd": "IMS DBPAUTP0"}}

What is fed is the COBOL side's database as that step left it (`<DBD>.out`, segment by segment in hierarchic sequence), the
very bytes both sides of the next step start from: the claim every other feed makes. Refused by name:

  * an IMS program step in a chain that does not name its own JCL job, or carries more than its feeds and `forged_job`;
  * a step whose case seeds a database that an earlier step left, unless it is fed what the LAST such step left: the chain
    would silently go back to the seed. A case with no seed starts empty (a load job), as its own proof does;
  * a GSAM database, a segment with a COMP-5 field (the two sides hold it in different byte orders), another data page.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import equivalence_ims
from equivalence_gdg import Unsupported

PREFIX = "IMS "


def is_feed(dd: str) -> bool:
    return dd.startswith(PREFIX)


def dataset_feeds(step: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The step's feeds that are datasets, not databases."""
    return {dd: feed for dd, feed in step.get("feeds", {}).items() if not is_feed(dd)}


def left_by(case: dict[str, Any]) -> set[str]:
    """The databases a step's run leaves for the next: the ones its case compares, never a GSAM output."""
    ims = case.get("ims") or {}
    return set(ims.get("compare", [])) - set(ims.get("gsam", {}))


def in_chain(step: dict[str, Any], case: dict[str, Any]) -> bool:
    """An IMS program step a chain may hold: its JCL job's own step, named, with nothing but feeds and its generated job."""
    return (
        bool(step.get("job")) and step["job"] == case.get("job") and set(step) <= {"case", "job", "feeds", "forged_job"}
    )


def check(job: dict[str, Any], cases: dict[str, dict[str, Any]]) -> None:
    """Every database feed of the chain names what an earlier step left, and no step goes back to its seed."""
    last: dict[str, str] = {}
    steps = job.get("steps") or []
    if job.get("restart") and any(is_feed(dd) for s in steps for dd in s.get("feeds", {})):
        raise Unsupported("a restart is not modelled for a job that hands on an IMS database")
    for step in steps:
        name, case = step["case"], cases[step["case"]]
        ims = case.get("ims") or {}
        fed = {dd[len(PREFIX) :]: feed for dd, feed in step.get("feeds", {}).items() if is_feed(dd)}
        for db, feed in fed.items():
            if set(feed) != {"step", "dd"} or feed["dd"] != PREFIX + db:
                raise Unsupported(f"step {name}: feed {PREFIX}{db} is {{'step': a step case, 'dd': '{PREFIX}{db}'}}")
            if db not in ims.get("seed", {}):
                raise Unsupported(f"step {name}: its case starts with no {db}, so none is fed")
            if last.get(db) != feed["step"]:
                raise Unsupported(f"step {name}: {db} was last left by {last.get(db)}, not {feed['step']}")
        if stale := sorted(db for db in ims.get("seed", {}) if db in last and db not in fed):
            raise Unsupported(
                f"step {name}: {stale[0]} was left by {last[stale[0]]}; feed it, the case's seed is not it"
            )
        last |= {db: name for db in left_by(case)}


def hand_over(
    case: dict[str, Any], step: dict[str, Any], outputs: dict[str, dict[str, bytes]], corpus: Path, feeds: Path
) -> tuple[dict[str, Any], dict[str, str]]:
    """(The case seeded with the databases its feeds name, {feed: what was fed}). `feeds`: the path stem to write beside."""
    seeds, said = {}, {}
    for dd, feed in step.get("feeds", {}).items():
        if not is_feed(dd):
            continue
        db = dd[len(PREFIX) :]
        data = outputs.get(feed["step"], {}).get(dd)
        if not data:
            raise Unsupported(f"{feed['step']} left no {dd}")
        for seg in case["ims"].get("segments", {}):
            fields = equivalence_ims._layout(case, corpus, seg) or []
            if swapped := [
                f["name"] for f in fields if (f.get("usage") or "").upper() in ("COMP-5", "COMPUTATIONAL-5")
            ]:
                raise Unsupported(f"{dd}: segment {seg} holds the COMP-5 field {swapped[0]}: not handed over")
        path = feeds.parent / f"{feeds.name}-{db}.dli"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        seeds[db] = {"left": str(path.resolve())}
        db_def = equivalence_ims.dbd_definitions(case, corpus)[db]
        sizes = {s["name"]: s["bytes"] for s in db_def["segments"]}
        said[dd] = f"{feed['step']}.{dd} ({len(equivalence_ims.split(data, sizes))} segments)"
    if not seeds:
        return case, {}
    return {**case, "ims": {**case["ims"], "seed": {**case["ims"]["seed"], **seeds}}}, said


def replies_not_left(replies: dict[str, str], events: list[dict[str, Any]], enc: str) -> list[str]:
    """What the queues a task left do not hold of `replies` ({queue: text}), on the COBOL side: `cics.shows` for a task a
    message starts, which has no screen."""
    left = next((e["queues"] for e in reversed(events) if e.get("event") == "MQ-QUEUES"), None) or {}
    text = {q: [bytes.fromhex(m.split(" ")[1]).decode(enc) for m in ms if " " in m] for q, ms in left.items()}
    return [f"queue {q} holds {text.get(q)!r}, not {want!r}" for q, want in replies.items()
            if not any(want in t for t in text.get(q, []))]  # fmt: skip
