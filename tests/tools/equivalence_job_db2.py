"""A Db2 table handed from step to step of a job case (#8888, #11324 S4; see equivalence_job.py).

A step that runs SQL, a batch program, an online task or a DSNTIAUL job, starts with a table as an earlier step left it:

    "feeds": {"DB2 CARDDEMO.TRANSACTION_TYPE": {"step": "<step case>", "dd": "DB2 CARDDEMO.TRANSACTION_TYPE"}}

What is fed is the COBOL side's dump of the table (`equivalence_db2.dump_query`). Its rows are loaded once into a side table of
the same database (`side`), and one INSERT ... SELECT from it replaces the seed's own INSERTs for that table; both sides of the
next step are reset from that. (Not the rows themselves: `ggsqlrun.c`, the COBOL side's loader, reads 1 MB of a seed.) Before
the step runs, the tables are loaded and dumped again: a value that does not come back as it was left stops the job. Refused by
name:

  * a Db2 program step in a chain that does not name its own JCL job, or carries more than its feeds, inputs, PARM and `forged_job`;
  * a step that starts with a table an earlier step left, unless it is fed what the LAST such step left: the chain would
    silently go back to the seed;
  * a generated seed, and a table whose identity column has given out a number (its counter is not in the dump).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import equivalence_common as common
import equivalence_db2
import equivalence_job_ims as job_ims
from equivalence_gdg import Unsupported

PREFIX = "DB2 "
HELD = "GGHAND"  # the schema of the side tables; the Java chain of a job (`equivalence_job_java`) has its own
ROWS_TEXT = 30_000  # characters of rows in one INSERT: Db2 takes at most 2 MB of SQL text in a statement
_US_DATE = re.compile(r"\[(\d\d)/(\d\d)/(\d{4})\]")
_INSERT = re.compile(r"INSERT\s+INTO\s+([A-Z0-9_.$#@]+)", re.I)


def is_feed(dd: str) -> bool:
    return dd.startswith(PREFIX)


def dataset_feeds(step: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The step's feeds that are datasets, not databases or tables."""
    return {dd: feed for dd, feed in job_ims.dataset_feeds(step).items() if not is_feed(dd)}


def left_by(case: dict[str, Any]) -> set[str]:
    """The tables a step's run leaves for the next: the ones its case compares. A DSNTIAUL job only reads its tables."""
    return {*(case.get("db2") or {}).get("compare", []), *case.get("makes", [])}  # `makes`: a DSNTIAD job's own tables


def starts_with(case: dict[str, Any]) -> set[str]:
    db2 = case.get("db2") or {}
    return {*db2.get("compare", []), *db2.get("tables", [])}


def in_chain(step: dict[str, Any], case: dict[str, Any]) -> bool:
    """A Db2 program step a chain may hold: its JCL job's own step, named, with its feeds, inputs, PARM and generated job."""
    return (
        bool(step.get("job"))
        and step["job"] == case.get("job")
        and set(step) <= {"case", "job", "feeds", "inputs", "forged_job", "parm"}
    )


def check(job: dict[str, Any], cases: dict[str, dict[str, Any]]) -> None:
    """Every table feed of the chain names what an earlier step left, and no step goes back to its seed."""
    last: dict[str, str] = {}
    steps = job.get("steps") or []
    if job.get("restart") and any(is_feed(dd) for s in steps for dd in s.get("feeds", {})):
        raise Unsupported("a restart is not modelled for a job that hands on a Db2 table")
    for step in steps:
        name, case = step["case"], cases[step["case"]]
        fed = {dd[len(PREFIX) :]: feed for dd, feed in step.get("feeds", {}).items() if is_feed(dd)}
        starts = starts_with(case)
        for table, feed in fed.items():
            if set(feed) != {"step", "dd"} or feed["dd"] != PREFIX + table:
                raise Unsupported(
                    f"step {name}: feed {PREFIX}{table} is {{'step': a step case, 'dd': '{PREFIX}{table}'}}"
                )
            if table not in starts and not (case.get("db2") or {}).get("seed"):  # else `hand_over` reads the seed
                raise Unsupported(f"step {name}: its case starts with no table {table}, so none is fed")
            if last.get(table) != feed["step"]:
                raise Unsupported(f"step {name}: {table} was last left by {last.get(table)}, not {feed['step']}")
        if stale := sorted(t for t in starts if t in last and t not in fed):
            raise Unsupported(
                f"step {name}: {stale[0]} was left by {last[stale[0]]}; feed it, the case's seed is not it"
            )
        last |= {table: name for table in left_by(case)}


def _rows(dump: bytes) -> list[str]:
    """A dump's lines without the blanks a reader may pad them with (a row ends in `]` or NULL)."""
    return [ln.rstrip() for ln in dump.decode("latin-1").splitlines() if ln.strip()]


def _same_dates(rows: list[str]) -> list[str]:
    """Rows with each date in ISO form: the command line processor writes one MM/DD/YYYY, the CLI driver YYYY-MM-DD."""
    return [_US_DATE.sub(r"[\3-\1-\2]", ln) for ln in rows]


def rows(dump: bytes) -> list[str]:
    """A dump's lines, column names first, dates in one form: what two dumps are compared by."""
    return _same_dates(_rows(dump))


def side(table: str, held: str = HELD) -> str:
    """The table that holds a fed table's rows while the step runs. No dataset and no table of an estate."""
    return f"{held}." + table.replace(".", "_")


def copy_rows(table: str, dump: bytes, held: str = HELD) -> str:
    """The seed's one statement for a fed table."""
    names = ", ".join(_rows(dump)[0].split("|"))
    return f"INSERT INTO {table} ({names}) SELECT {names} FROM {side(table, held)}"


def inserts(table: str, dump: bytes, into: str) -> list[str]:
    """The INSERTs that put a dump's rows `into` its side table, `ROWS_TEXT` at a time, each value a character string Db2 converts to the column's type."""
    head, *rows = _rows(dump)
    names = head.split("|")
    values = []
    for row in rows:
        parts = equivalence_db2.split_row(row)
        if len(parts) != len(names) or any(p != "NULL" and not (p[:1] == "[" and p[-1:] == "]") for p in parts):
            raise Unsupported(f"{PREFIX}{table}: a row that does not split into its {len(names)} columns: {row[:80]!r}")
        values.append("(" + ", ".join("NULL" if p == "NULL" else "'" + p[1:-1].replace("'", "''") + "'"
                                      for p in parts) + ")")  # fmt: skip
    head_sql = f"INSERT INTO {into} ({', '.join(names)}) VALUES\n"
    out: list[list[str]] = []
    size = 0
    for row in values:
        if not out or size + len(row) > ROWS_TEXT:
            out.append([])
            size = 0
        out[-1].append(row)
        size += len(row) + 2
    return [head_sql + ",\n".join(rows) for rows in out]


def seeded(statements: list[str], fed: dict[str, list[str]]) -> list[str]:
    """The seed with each fed table's INSERTs in place of its own, where its first one stood (parents stay ahead of their
    children); a table the seed does not fill comes first."""
    out: list[str] = []
    left = dict(fed)
    for st in statements:
        m = _INSERT.match(st.strip())
        table = next((t for t in fed if m and t.upper() == m[1].upper()), None)
        if table is None:
            out.append(st)
        elif table in left:
            out += left.pop(table)
    return [*(st for sts in left.values() for st in sts), *out]


def hand_over(
    case: dict[str, Any],
    step: dict[str, Any],
    outputs: dict[str, dict[str, bytes]],
    corpus: Path,
    feeds: Path,
    held: str = HELD,
) -> tuple[dict[str, Any], dict[str, str]]:
    """(The case seeded with the tables its feeds name, {feed: what was fed}). `feeds`: the path stem to write beside.
    `held`: the schema of the side tables, which stay for as long as the step runs."""
    spec = case.get("db2") or {}
    seed = spec.get("seed")
    before = {dd[len(PREFIX) :].upper() for left in outputs.values() for dd in left if is_feed(dd)}
    fed = {dd[len(PREFIX) :]: feed for dd, feed in step.get("feeds", {}).items() if is_feed(dd)}
    if not spec or not (fed or before):
        return case, {}
    if fed and seed == "@generate":
        raise Unsupported(f"step {step['case']}: a table is fed to a case whose seed is generated")
    statements: list[str] = []
    if seed and seed != "@generate":
        path = common._input_path(case, corpus, seed)
        symbols = spec.get("symbols") or {}
        if path.suffix.lower() == ".jcl":  # a job's INSERTs, as `equivalence_db2.reset_script` takes them
            text = equivalence_db2.ddl_text(path, symbols)
            statements = [st for st in equivalence_db2.split_sql(text, str(seed)) if _INSERT.match(st.strip())]
        else:
            text = path.read_text(encoding="latin-1")
            for k, v in symbols.items():
                text = text.replace(k, v)
            statements = equivalence_db2.split_sql(text, str(seed))
    # a table the seed fills but the case does not name: `check` cannot see it without the corpus
    filled = {m[1].upper() for st in statements if (m := _INSERT.match(st.strip()))}
    if stale := sorted((filled & before) - {t.upper() for t in fed}):
        raise Unsupported(f"step {step['case']}: its seed fills {stale[0]}, which an earlier step left; feed it")
    if not fed:
        return case, {}
    if other := sorted(t for t in fed if t.upper() not in filled and t not in starts_with(case)):
        raise Unsupported(f"step {step['case']}: its case starts with no table {other[0]}, so none is fed")
    dumps, said = {}, {}
    for table, feed in fed.items():
        data = outputs.get(feed["step"], {}).get(PREFIX + table)
        if not data:
            raise Unsupported(f"{feed['step']} left no {PREFIX}{table}")
        dumps[table] = data
        said[PREFIX + table] = f"{feed['step']}.{PREFIX}{table} ({len(_rows(data)) - 1} rows)"
    made = seeded(statements, {t: [copy_rows(t, d, held)] for t, d in dumps.items()})
    path = feeds.parent / f"{feeds.name}-db2.sql"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(st + ";\n" for st in made), encoding="latin-1")
    case = {**case, "db2": {**spec, "seed": str(path.resolve())}}
    _come_back(case, corpus, dumps, held)
    return case, said


def _numbers(dump: bytes, column: str) -> list[int]:
    head, *rows = _rows(dump)
    at = head.split("|").index(column)
    return [int(equivalence_db2.split_row(r)[at][1:-1]) for r in rows]


def _start(table: str, column: str) -> int:
    """START WITH of an identity column. Every number below it was written by an INSERT, so the counter has not moved."""
    schema, name = equivalence_db2._key(table)
    _, out = equivalence_db2._clp(f"SELECT 'START=' || VARCHAR(START) FROM SYSCAT.COLIDENTATTRIBUTES WHERE TABSCHEMA = "
                                  f"'{schema}' AND TABNAME = '{name}' AND COLNAME = '{column}';")  # fmt: skip
    found = re.search(r"^START=(\d+)", out, re.M)
    if not found:
        raise Unsupported(f"{PREFIX}{table}: START WITH of {column} could not be read")
    return int(found[1])


def _come_back(case: dict[str, Any], corpus: Path, dumps: dict[str, bytes], held: str) -> None:
    """Fill the side tables, load the case's tables from its new seed and dump the fed ones: each must be, row for row, what
    the earlier step left."""
    equivalence_db2.hold_lock()
    equivalence_db2.create(case, corpus)
    equivalence_db2.columns(next(iter(dumps)))
    equivalence_db2._load_meta(list(dumps))
    for table, left in dumps.items():
        for c in [c for c, identity in equivalence_db2._META.get(equivalence_db2._key(table), []) if identity]:
            if max(_numbers(left, c), default=_start(table, c) - 1) >= _start(table, c):
                raise Unsupported(
                    f"{PREFIX}{table}: identity column {c} has given out numbers: its counter is not handed over"
                )
    equivalence_db2._clp(
        "".join(f"DROP TABLE {side(t, held)};\n" for t in dumps), check=False
    )  # an earlier hand-over's
    try:
        equivalence_db2._clp("".join(f"CREATE TABLE {side(t, held)} LIKE {t};\n" for t in dumps)
                             + "".join(st + ";\n" for t, d in dumps.items() for st in inserts(t, d, side(t, held))))  # fmt: skip
        equivalence_db2.reset(case, corpus)
    except RuntimeError as e:  # a row of another table that the fed one no longer allows (a foreign key), among others
        raise Unsupported(f"the tables an earlier step left do not load: {e}") from e
    back = equivalence_db2.dumps(case, list(dumps))
    for table, left in dumps.items():
        if rows(back[table]) != rows(left):
            raise Unsupported(f"{PREFIX}{table} does not come back from Db2 as the earlier step left it")
