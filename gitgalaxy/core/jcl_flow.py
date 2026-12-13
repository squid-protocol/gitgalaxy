# jcl_flow.py -- #4891: the execution model for JCL step flow over the `job_flow` rows.
#
# Given a job's STEP rows (`job_flow.jcl_job_flow`) and, per step that starts, the return code or abend it ends with,
# `JclFlow.run` answers which steps run and which are bypassed. The rules are IBM's (z/OS MVS JCL Reference, SA23-1385:
# the EXEC COND parameter and the IF/THEN/ELSE/ENDIF construct); the level fixture
# `tests/equivalence/jcl/fixture/scenarios.json` carries answers written from that text before this module existed.
#
# ASSUMED (named in scenarios.json): A1 a step that never started is a bypassed step for a later COND test (false);
# A2 `stepname.RUN = FALSE` on a step that did not start is true; A3 after an ordinary abend an IF that does not name
# ABEND / ABENDCC starts nothing; A4 EVEN / ONLY follow IBM's prose.
# Evaluated: EXEC COND (EVEN / ONLY too), also on a step inside THEN / ELSE (the IF first, then COND; no IBM answer
# found for that pairing), and IF / THEN / ELSE / ENDIF. A bare `ABEND` or `stepname.RUN` means = TRUE.
# Refused by name (JclFlowRefused): AND and OR mixed without parentheses, more than 8 COND tests (7 with EVEN or ONLY),
# a COND test or parameter it cannot read (a null positional subparameter), a bare `RUN` with no stepname, `RC` before
# any step executed, an IF RC value or COND code that is not a number from 0 through 4095, an ABENDCC ordering
# comparison, an ABENDCC value that is not Sxxx (3 hex) or Uxxxx (4 digits), a COND test naming a step that calls a
# procedure (IBM, COND stepname: the step "must contain a PGM keyword"), a COND or
# IF naming a calling stepname whose procedure steps are expanded (only A5, on unexpanded rows, reads one), and
# `CALLSTEP.PROCSTEP` while that call is not expanded.
# ASSUMED: TYPRUN=SCAN on the JOB statement is not read. IBM: SCAN checks the syntax and runs nothing; the answer here is
# the flow of the job submitted without it. The forged job refuses a TYPRUN= other than RUN by name (#10065).
# Refused for the whole job before any step runs (`flow_refusal`, shared with the forged batch job, #10025):
# (both items below hold for the steps `jcl_proc.expand_flow_rows` splices in, as for the job's own)
# - IF or COND text that no step outcome could make answerable: the forms in the first list above other than those
#   about procedures and `RC` before any step, also in a construct the run would never have evaluated.
# - IF/THEN/ELSE/ENDIF nested past 15 levels (JCL Reference, IF/THEN/ELSE/ENDIF construct: "a maximum of 15 levels").
#   ASSUMED: a procedure's own constructs count with those around its call; IBM does not say.
#   ASSUMED (not refused): a level counts only when it encloses a step, so a 16th level holding no EXEC runs. The
#   construct page (z/OS 2.5) gives the maximum and states no rule for a construct without an EXEC.
# - a COND test or IF relation naming a stepname that is not unique (JCL Reference, EXEC name field and COND stepname:
#   "results might be unpredictable"). A calling stepname used twice is not unique, so `C.procstep` is refused also when
#   the two calls' procedures give their steps different names (`expand_flow_rows` marks those rows `repeated_call`).
# ASSUMED (not refused): a repeated stepname nothing names runs: IBM's "unpredictable" is read as about references.
# Each occurrence keeps its own outcome for COND and IF (`FlowResult.occurrences`, keyed `NAME#<position>`; `given`
# takes that key or the shared name).
# Refused when a step that starts is given it (#10025): a cancel abend, S122 or S222. JCL Reference (z/OS 3.1), "Errors
# that prevent step execution, regardless of COND specifications" and "Errors that prevent execution, regardless of IF
# statement tests": after 122 (operator cancel) or 222 (operator or TSO/E user cancel) the remaining steps do not run,
# whatever COND, EVEN, ONLY or IF say. Refused also on the job's last step.
# - a JOB statement with a COND= (#10025): the JCL Reference says a step bypassed by it bypasses all following steps, and
#   gives no answer for its timing against EXEC COND, EVEN / ONLY and IF, nor for an abended step. The engine and the
#   forged batch job both refuse by name (`job_cond_refusal`) rather than apply an unwritten rule.
# Not read here, and NOT refused: JOB RESTART= (`jcl_restart`
# resolves it, this run starts at the first step); job time expiry, an abend while scheduling, and the other system
# completion codes those two pages leave to MVS System Codes, all taken as an ordinary abend. No job completion code is
# computed.
# A procedure's step is a step named `CALLSTEP.PROCSTEP` (`jcl_proc.expand_flow_rows` splices them in, #8413): the
# IF `CALLSTEP.PROCSTEP.RC` and the COND `(4,LT,CALLSTEP.PROCSTEP)` read it like any step name.
from __future__ import annotations

import contextlib
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

_MAX_RC = 4095  # JCL Reference: a COND code and an IF RC value are 0 through 4095
_COND_OPS = {"GT": ">", "GE": ">=", "EQ": "==", "NE": "!=", "LT": "<", "LE": "<="}
_IF_OPS = {
    "=": "==",
    "==": "==",
    "EQ": "==",
    "NE": "!=",
    "!=": "!=",
    "<>": "!=",
    "GT": ">",
    ">": ">",
    "GE": ">=",
    ">=": ">=",
    "LT": "<",
    "<": "<",
    "LE": "<=",
    "<=": "<=",
    "NG": "<=",
    "NL": ">=",
}
_OUTCOME_KEYS = ("rc", "abend")  # the keys of a `given` outcome
_ABEND_CODE = re.compile(r"S[0-9A-F]{3}|U[0-9]{4}")
_CANCEL_ABENDS = ("S122", "S222")  # JCL Reference: no later step runs, whatever COND or IF say (#10025)
_NOT = "¬"
_TOKEN = re.compile(r"\s*(\(|\)|\||&|" + _NOT + r"[=<>]|" + _NOT + r"|<>|>=|<=|==|=|<|>|[A-Za-z0-9@#$.]+)")


class JclFlowRefused(ValueError):
    """A construct IBM's text does not settle, or that the model does not carry: refused by name, never guessed."""


@dataclass
class StepResult:
    name: str
    action: str  # "run" (started, ended with an RC or abended) or "bypass"
    rc: int | None = None
    abend: str | None = None


@dataclass
class FlowResult:
    steps: dict[str, StepResult] = field(default_factory=dict)
    # each row of a repeated (or several-times unnamed) stepname, `NAME#<position>`; `steps` keeps one entry per name
    occurrences: dict[str, StepResult] = field(default_factory=dict)

    @property
    def actions(self) -> dict[str, str]:
        return {n: s.action for n, s in self.steps.items()}

    @property
    def highest_rc(self) -> int | None:
        rcs = [s.rc for s in (*self.steps.values(), *self.occurrences.values()) if s.rc is not None]
        return max(rcs) if rcs else None


def _compare(left: Any, op: str, right: Any) -> bool:
    return {
        "==": left == right,
        "!=": left != right,
        ">": left > right,
        ">=": left >= right,
        "<": left < right,
        "<=": left <= right,
    }[op]


def _split_top(text: str) -> list[str]:
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts]


def _is_return_code(text: str) -> bool:
    return bool(re.fullmatch(r"[0-9]+", text)) and int(text) <= _MAX_RC


def parse_cond(cond: str | None) -> tuple[list[tuple[int, str, str | None]], bool, bool]:
    """`COND=` text -> (tests as (code, op, stepname or None), even, only)."""
    if not cond:
        return [], False, False
    text = cond.strip()
    if text.startswith("(") and text.endswith(")"):
        text = text[1:-1]
    items = _split_top(text)
    if items and re.fullmatch(r"\d+", items[0]):
        items = ["(" + text + ")"]  # a single bare test: COND=(4,GT)
    tests: list[tuple[int, str, str | None]] = []
    even = only = False
    for item in items:
        word = item.upper()
        if word == "EVEN":
            even = True
        elif word == "ONLY":
            only = True
        elif item.startswith("(") and item.endswith(")"):
            f = [x.strip() for x in item[1:-1].split(",")]
            if len(f) not in (2, 3) or not _is_return_code(f[0]) or f[1].upper() not in _COND_OPS:
                raise JclFlowRefused(f"COND test not understood: {item}")
            if len(f) == 3 and "&" in f[2]:  # #10065: a stepname no step has would make the test silently false
                raise JclFlowRefused(f"COND test names an unsubstituted symbol: {item}")
            tests.append((int(f[0]), _COND_OPS[f[1].upper()], f[2] if len(f) == 3 else None))
        else:
            raise JclFlowRefused(f"COND parameter not understood: {cond}")
    if len(tests) > (7 if (even or only) else 8):
        raise JclFlowRefused("more than 8 COND tests (7 with EVEN or ONLY) is invalid JCL per IBM")
    return tests, even, only


class _Run:
    """The state IF and COND read: each step's outcome so far, in order."""

    def __init__(self) -> None:
        self.order: list[str] = []
        self.out: dict[str, StepResult] = {}
        self.if_done: dict[int, bool] = {}  # IF construct (its line) -> its result, fixed when first evaluated
        self.names: set[str] = set()  # every step row of the job, run or not
        self.calls: set[str] = set()  # the rows that are unexpanded procedure calls

    def abended(self) -> bool:
        return any(s.abend for s in self.out.values())

    def highest_rc(self) -> int:
        rcs = [s.rc for s in self.out.values() if s.rc is not None]
        if not rcs:
            raise JclFlowRefused("IF RC before any step executed: IBM's text gives no value")
        return max(rcs)

    def check_name(self, step: str) -> None:
        """Refuse a stepname that these rows cannot answer because of a procedure call (any other unknown name is a
        step that did not execute)."""
        if step in self.names:
            return
        if any(n.startswith(step + ".") for n in self.names):
            raise JclFlowRefused(f"{step} calls a procedure whose steps are expanded: name {step}.procstepname")
        if step.partition(".")[0] in self.calls:
            raise JclFlowRefused(f"{step}: the procedure call is not expanded (jcl_proc.expand_flow_rows)")

    def started(self, name: str) -> StepResult | None:
        s = self.out.get(name)
        return s if s and s.action == "run" else None


def _check_relation(lhs: str, op: str, rhs: str) -> None:
    """Refuse a relation whose text alone cannot be answered, whatever the steps did (JCL Reference,
    IF/THEN/ELSE/ENDIF construct: relational expression keywords)."""
    step, _, key = lhs.rpartition(".")
    key, want = key.upper(), rhs.upper()
    if key == "RC":
        if not _is_return_code(rhs):
            raise JclFlowRefused(f"RC is compared with a number from 0 through {_MAX_RC}: {lhs} {op} {rhs}")
    elif key in ("ABEND", "RUN"):
        if want not in ("TRUE", "FALSE") or op not in ("==", "!="):
            raise JclFlowRefused(f"{key} is tested against TRUE or FALSE with = / NE: {lhs} {op} {rhs}")
        if key == "RUN" and not step:
            raise JclFlowRefused("RUN needs a stepname")
    elif key == "ABENDCC":
        if op not in ("==", "!="):
            raise JclFlowRefused("ABENDCC is compared with = / NE only")
        if not _ABEND_CODE.fullmatch(want):
            raise JclFlowRefused(f"ABENDCC is Sxxx (3 hex) or Uxxxx (4 digits), not {rhs}")
    else:
        raise JclFlowRefused(f"IF relation not understood: {lhs} {op} {rhs}")


def _relation(run: _Run, lhs: str, op: str, rhs: str) -> bool:
    _check_relation(lhs, op, rhs)
    step, _, key = lhs.rpartition(".")
    key = key.upper()
    if step:
        run.check_name(step)
    started = run.started(step) if step else None
    if key == "RC":
        if step:
            return bool(started and started.rc is not None and _compare(started.rc, op, int(rhs)))
        return _compare(run.highest_rc(), op, int(rhs))
    if key in ("ABEND", "RUN"):
        truth = rhs.upper() == "TRUE"
        if op == "!=":
            truth = not truth
        if key == "RUN":
            return (started is not None) == truth  # A2: not started -> RUN = FALSE is true
        if step:
            if not started:
                return False  # IBM relationexp: a step that did not execute makes the relation false
            return bool(started.abend) == truth
        return run.abended() == truth
    pool = [started] if step else [s for s in run.out.values() if s.action == "run"]  # ABENDCC
    codes = [s.abend for s in pool if s and s.abend]
    if not codes:
        return False
    return (codes[-1] == rhs.upper()) == (op == "==")


def _tokens(expr: str) -> list[str]:
    toks, pos = [], 0
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m:
            raise JclFlowRefused(f"IF expression not understood: {expr}")
        toks.append(m.group(1))
        pos = m.end()
    return toks


def _norm_op(tok: str) -> str:
    if tok.startswith(_NOT):  # ¬= is NE, ¬> is NG, ¬< is NL (IBM's IF operator table)
        return {"=": "!=", ">": "<=", "<": ">="}.get(tok[1:], "")
    return _IF_OPS.get(tok.upper(), "")


def _keyword_stands_alone(nxt: str | None) -> bool:
    """True when the token after an ABEND / RUN keyword ends the relation (IBM's bare form, `IF ABEND THEN`)."""
    return nxt is None or nxt in (")", "&", "|") or nxt.upper() in ("AND", "OR")


def evaluate_if(expr: str, run: _Run) -> bool:
    """Evaluate an IF expression (the reader's `if_cond`: nested clauses are joined by ` AND `)."""
    return _walk_if(expr, lambda lhs, op, rhs: _relation(run, lhs, op, rhs))


def _walk_if(expr: str, relation: Callable[[str, str, str], bool]) -> bool:
    """Parse an IF expression, asking `relation` for each relational expression (every one is asked)."""
    toks = _tokens(expr.replace(" AND ", " & "))
    pos = 0

    def peek() -> str | None:
        return toks[pos] if pos < len(toks) else None

    def take() -> str:
        nonlocal pos
        if pos >= len(toks):
            raise JclFlowRefused(f"IF expression ends early: {expr}")
        pos += 1
        return toks[pos - 1]

    def primary() -> bool:
        t = take()
        if t.upper() == "NOT" or t == _NOT:
            return not primary()
        if t == "(":
            v = chain()
            if take() != ")":
                raise JclFlowRefused(f"IF parenthesis not closed: {expr}")
            return v
        if t.rpartition(".")[2].upper() in ("ABEND", "RUN") and _keyword_stands_alone(peek()):
            return relation(t, "==", "TRUE")  # IBM: IF ABEND THEN, IF stepname.RUN THEN mean "= TRUE"
        op = _norm_op(take())
        if not op:
            raise JclFlowRefused(f"IF operator not understood in: {expr}")
        return relation(t, op, take())

    def chain() -> bool:
        vals = [primary()]
        joins: set[str] = set()
        while peek() in ("&", "|") or (peek() or "").upper() in ("AND", "OR"):
            joins.add("&" if take().upper() in ("&", "AND") else "|")
            vals.append(primary())
        if len(joins) > 1:
            raise JclFlowRefused("AND and OR mixed in one IF without parentheses: IBM gives them one priority")
        if "|" in joins:
            return any(vals)
        return all(vals)

    v = chain()
    if pos != len(toks):
        raise JclFlowRefused(f"IF expression not understood: {expr}")
    return v


def _names_abend(expr: str) -> bool:
    return bool(re.search(r"(?<![A-Za-z0-9@#$])(?:[A-Za-z0-9@#$]+\.)?ABEND(?:CC)?(?![A-Za-z0-9@#$])", expr.upper()))


MAX_IF_NESTING = 15
_STEP_KEYS = ("RC", "ABEND", "ABENDCC", "RUN")


def _referenced_steps(cond: str | None, exprs: list[str]) -> list[str]:
    """The stepnames a step's COND tests and IF relations name. Text the evaluator cannot read is left to its refusal."""
    refs: list[str] = []
    with contextlib.suppress(JclFlowRefused):
        refs += [step for _code, _op, step in parse_cond(cond)[0] if step]
    for expr in exprs:
        try:
            toks = _tokens(expr.replace(" AND ", " & "))
        except JclFlowRefused:
            continue
        for tok in toks:
            step, _, key = tok.rpartition(".")
            if step and key.upper() in _STEP_KEYS:
                refs.append(step)
    return refs


def job_cond_refusal(job_cond: str | None) -> str | None:
    """Why a JOB statement's COND= is refused, or None (#10025). IBM gives no answer for how it combines with the
    steps' own COND, EVEN / ONLY and IF, so no evaluator may apply it."""
    if job_cond is None or not job_cond.strip():
        return None
    return (
        f"the JOB statement codes COND={job_cond.strip()}: the JCL Reference says only that a step it bypasses "
        "bypasses all following steps, and gives no answer for its timing against EXEC COND, EVEN, ONLY and IF"
    )


def flow_refusal(
    steps: Iterable[tuple[str | None, str | None, list[str], int]],
    repeated_calls: Iterable[str] = (),
    job_cond: str | None = None,
) -> str | None:
    """Why a whole job's step flow is refused, or None. `steps`: per step of the job (name or `CALLSTEP.PROCSTEP`,
    COND text, IF expressions around it, IF nesting depth). `repeated_calls`: calling stepnames used more than once,
    which the expanded `CALLSTEP.PROCSTEP` names alone do not show. `job_cond`: the JOB statement's COND text."""
    if why := job_cond_refusal(job_cond):
        return why
    steps = list(steps)
    deepest = max((depth for *_rest, depth in steps), default=0)
    if deepest > MAX_IF_NESTING:
        return (
            f"IF/THEN/ELSE/ENDIF nested {deepest} levels deep: the JCL Reference allows a maximum of "
            f"{MAX_IF_NESTING} levels"
        )
    counts = Counter(name for name, *_rest in steps if name)
    calls = {name.partition(".")[0] for name in counts if "." in name}
    ambiguous = {name for name, n in counts.items() if n > 1} | (calls & set(counts)) | set(repeated_calls)
    for _name, cond, exprs, _depth in steps:
        for ref in _referenced_steps(cond, exprs):
            if ref in calls and ref not in counts:  # the engine's `_Run.check_name` refusal, stated for the whole job
                return (
                    f"COND or IF names {ref}, which calls a procedure whose steps are expanded: name {ref}.procstepname"
                )
            if ref in ambiguous or ref.partition(".")[0] in ambiguous:
                return (
                    f"COND or IF names {ref}, which is not a unique stepname: the JCL Reference (EXEC name field) "
                    "says results might be unpredictable"
                )
    for name, cond, exprs, _depth in steps:
        try:
            parse_cond(cond)
            for expr in exprs:
                _walk_if(expr, _text_only)
        except JclFlowRefused as refused:
            return f"step {name}: {refused}"
    return None


def _text_only(lhs: str, op: str, rhs: str) -> bool:
    _check_relation(lhs, op, rhs)
    return False


def _row_flow(row: dict[str, Any]) -> tuple[str | None, str | None, list[str], int]:
    chain = row.get("if_chain") or []
    exprs = [expr for _line, expr, _in_else in chain] or ([row["if_cond"]] if row.get("if_cond") else [])
    return row["step_name"], row.get("cond"), exprs, len(chain)


def _job_step(row: dict[str, Any]) -> bool:
    """A step of the job itself: not a PROC statement's definition row. A step `jcl_proc.expand_flow_rows` spliced
    in keeps `in_proc` and is told apart by its `CALLSTEP.PROCSTEP` name (a coded stepname holds no period)."""
    return not row.get("in_proc") or "." in (row["step_name"] or "")


def rows_refusal(rows: list[dict[str, Any]], job_cond: str | None = None) -> str | None:
    """`flow_refusal` over one job's STEP rows, plain or spliced by `jcl_proc.expand_flow_rows`."""
    steps = [r for r in rows if _job_step(r)]
    repeated = {r["step_name"].partition(".")[0] for r in steps if r.get("repeated_call")}
    return flow_refusal((_row_flow(r) for r in steps), repeated, job_cond)


def _row_keys(rows: list[dict[str, Any]]) -> list[str]:
    """One state key per row: the stepname, or `NAME#<position>` where the name alone would overwrite another row."""
    job_names = Counter(r["step_name"] for r in rows if not r.get("in_proc"))
    all_names = Counter(r["step_name"] for r in rows)
    keys = []
    for position, row in enumerate(rows, 1):
        name = row["step_name"]
        count = all_names[name] if row.get("in_proc") else job_names[name]
        keys.append(name if count == 1 else f"{name or ''}#{position}")
    return keys


class JclFlow:
    """The STEP rows of each job in a `jcl_job_flow` result, ready to run against per-step outcomes."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.jobs: dict[str, list[dict[str, Any]]] = {}
        self.job_conds: dict[str, str | None] = {}
        current = None
        for row in rows:
            if row["kind"] == "JOB":
                current = row["name"]
                self.jobs[current] = []
                self.job_conds[current] = row.get("cond")
            elif row["kind"] == "STEP" and current is not None:
                self.jobs[current].append(row)

    def run(self, job: str, given: dict[str, dict[str, Any]]) -> FlowResult:
        """`given`: per step that starts, {"rc": n} or {"abend": "S0C7"}. A step the flow starts that has no entry
        raises: the caller owes an outcome for every step that runs. Raises JclFlowRefused (`flow_refusal`, or a step
        that starts and is given a cancel abend)."""
        rows = self.jobs[job]
        why = rows_refusal(rows, self.job_conds.get(job))
        if why:
            raise JclFlowRefused(why)
        state = _Run()
        state.names = {r["step_name"] for r in rows if r["step_name"]}
        state.calls = {r["step_name"] for r in rows if r.get("proc") and r["step_name"]}
        result = FlowResult()
        used: set[str] = set()
        for row, key in zip(rows, _row_keys(rows), strict=True):
            name = row["step_name"]
            if self._starts(row, state):
                source = key if key in given else name
                if source not in given:
                    raise KeyError(f"step {key} starts but no outcome was given")
                used.add(source)
                rc, abend = (given[source].get(k) for k in _OUTCOME_KEYS)
                if abend and abend.upper() in _CANCEL_ABENDS:
                    raise JclFlowRefused(
                        f"step {key}: {abend.upper()} is a cancel abend: IBM runs no remaining step, whatever COND, "
                        "EVEN, ONLY or IF say (JCL Reference, errors that prevent execution)"
                    )
                res = StepResult(name, "run", rc=rc, abend=abend)
            else:
                res = StepResult(name, "bypass")
            state.out[key] = res
            if key != name:
                result.occurrences[key] = res
            # one entry per name: a later bypass never hides a run, nor a later run an abend
            seen = result.steps.get(name)
            if seen is None or seen.action == "bypass" or (res.action == "run" and not seen.abend):
                result.steps[name] = res
        unused = set(given) - used
        if unused:
            raise KeyError(f"outcome given for steps that do not start: {sorted(unused)}")
        return result

    @staticmethod
    def _starts(row: dict[str, Any], state: _Run) -> bool:
        abended = state.abended()
        if row.get("if_chain"):
            # IBM Example 9: an IF construct's result is fixed when it is evaluated and not re-evaluated for its later steps
            for line, expr, in_else in row["if_chain"]:
                if line not in state.if_done:
                    if abended and not _names_abend(row["if_cond"]):
                        return False  # A3: the row's whole nest is read, as for a flat if_cond
                    state.if_done[line] = evaluate_if(expr, state)
                if state.if_done[line] == in_else:
                    return False
        elif row.get("if_cond"):
            expr = row["if_cond"]
            if abended and not _names_abend(expr):
                return False  # A3
            if not evaluate_if(expr, state):
                return False
        tests, even, only = parse_cond(row.get("cond"))
        in_if = bool(row.get("if_cond")) and (bool(row.get("if_chain")) or _names_abend(row["if_cond"]))
        if abended and not (even or only) and not in_if:
            return False  # after an abend: bypass unless EVEN / ONLY or an IF naming ABEND
        if only and not abended:
            return False
        for code, op, step in tests:
            if step:
                if step in state.calls:
                    raise JclFlowRefused(f"COND names {step}, a step that calls a procedure: IBM requires a PGM step")
                state.check_name(step)
            pool = [step] if step else list(state.out)
            for n in pool:
                s = state.started(n)  # a bypassed or never-started step tests false (A1)
                if s and s.rc is not None and _compare(code, op, s.rc):
                    return False
        return True
