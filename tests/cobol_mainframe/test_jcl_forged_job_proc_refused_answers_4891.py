"""#4891: the PROC answer file's `refused` and `invalid` constructs, each against the FORGED job.

`tests/equivalence/jcl/proc/scenarios.json` lists what its evaluator does not answer (`refused`) and what IBM calls
invalid (`invalid`). `test_jcl_proc_case` pins that the evaluator refuses them; `test_jcl_forged_job_proc` pins the forge
against every `resolve` / `flow` answer. This file closes the third side: for each listed construct the forged job (a
real scan, read back through `galaxy_ir`, then forged) either refuses it by a stated reason that its todo text carries,
or runs it where the evaluator also answers it (the two 15-level limits stop at 16, not at 15; a nested call under an IF
is flattened and the IF reaches the called step, as in `jcl_proc.expand_flow_rows`).

A refusal here is about the job or call, not a claim that IBM's answer would differ. The forge names a different reason
than the evaluator for some (an INCLUDE group's statements are "not applied to the forged job" whatever they hold, so the
JOB / PROC / PEND / JCLLIB group and the 16th nested group share one reason); the reason is pinned as the forge states it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "tools"))
import test_jcl_forged_job_proc as proc  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402


def _chain(levels: int) -> dict[str, list[str]]:
    """A job calling P1, which calls P2 ... which calls P<levels>, whose step runs a program. The members are `.jcl`
    under `proc/` (still procedures): the aperture drops the 16th tiny file of a directory unless its extension is
    exempt, and which one it drops follows the OS walk order, so a `.prc` chain refused a different P<n> per platform."""
    files = {"jcl/J.jcl": ["//J        JOB 1", "//S1       EXEC P1"]}
    for n in range(1, levels + 1):
        step = f"//X        EXEC P{n + 1}" if n < levels else "//X        EXEC PGM=IEFBR14"
        files[f"proc/P{n}.jcl"] = [f"//P{n}       PROC", step]
    return files


def _groups(depth: int) -> dict[str, list[str]]:
    """A job whose INCLUDE group M1 includes M2 ... down to M<depth>, which holds a SET."""
    files = {
        "jcl/J.jcl": [
            "//J        JOB 1",
            "//         JCLLIB ORDER=(A.LIB)",
            "// INCLUDE MEMBER=M1",
            "//S        EXEC PGM=X",
        ]
    }
    for n in range(1, depth + 1):
        files[f"A.LIB/M{n}.jcl"] = [f"// INCLUDE MEMBER=M{n + 1}"] if n < depth else ["// SET Q=1"]
    return files


def _group(*lines: str) -> dict[str, list[str]]:
    return {
        "jcl/J.jcl": [
            "//J        JOB 1",
            "//         JCLLIB ORDER=(A.LIB)",
            "// INCLUDE MEMBER=B",
            "//S        EXEC PGM=X",
        ],
        "A.LIB/B.jcl": list(lines),
    }


_IN_GROUP = "uses INCLUDE MEMBER="
# case -> (the repository's files, a piece of the refusal the forged job states, or None when it runs)
CASES = {
    # invalid (pp. 32, 376): up to 15 levels; the 15th runs, the 16th is refused
    "procedures_15_levels": (_chain(15), None),
    "procedures_16_levels": (_chain(16), "nests procedure P16 in itself or past 15 levels, which is invalid"),
    "include_groups_15_levels": (_groups(15), None),
    "include_groups_16_levels": (_groups(16), _IN_GROUP + "M1"),
    # invalid (p. 376): an INCLUDE group holds no JOB, PROC, PEND or JCLLIB statement
    "group_with_a_job_statement": (_group("//K        JOB 2"), _IN_GROUP + "B"),
    "group_with_a_proc_statement": (_group("//P        PROC"), _IN_GROUP + "B"),
    "group_with_a_pend_statement": (_group("//         PEND"), _IN_GROUP + "B"),
    "group_with_a_jcllib_statement": (_group("//         JCLLIB ORDER=(C.LIB)"), _IN_GROUP + "B"),
    # invalid (p. 37): a symbol assigned nowhere
    "symbol_assigned_nowhere": (
        {"jcl/J.jcl": ["//J        JOB 1", "//C        EXEC PGM=X", "//D        DD DSN=&NOPE,DISP=SHR"]},
        "leaves the symbol &NOPE unsubstituted in DD D",
    ),
    # refused: a SYSOUT override of a DD that names a DSN
    "sysout_over_a_dsn": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC PR", "//A.D      DD SYSOUT=A"],
            "proc/PR.prc": ["//PR       PROC", "//A        EXEC PGM=X", "//D        DD DSN=A.B,DISP=SHR"],
        },
        "overrides DD A.D, which names a dataset, with a statement that names none",
    ),
    # refused: a SET inside a procedure for a symbol the call or the PROC statement assigns, or whose value holds a symbol
    "set_for_a_symbol_the_call_assigns": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC P,Z=E"],
            "proc/P.prc": [
                "//P        PROC",
                "//S        SET Z=IN",
                "//A        EXEC PGM=X",
                "//D        DD DSN=&Z..X,DISP=SHR",
            ],
        },
        "is not checked against what the call passes",
    ),
    "set_for_a_symbol_the_proc_defaults": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC P"],
            "proc/P.prc": [
                "//P        PROC Z=D",
                "//S        SET Z=IN",
                "//A        EXEC PGM=X",
                "//D        DD DSN=&Z..X,DISP=SHR",
            ],
        },
        "is not checked against what the call passes",
    ),
    "set_value_holding_a_symbol": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC P,Y=1"],
            "proc/P.prc": [
                "//P        PROC",
                "//S        SET Z=&Y",
                "//A        EXEC PGM=X",
                "//D        DD DSN=&Z..X,DISP=SHR",
            ],
        },
        "leaves the symbol &Z unsubstituted in C.A",
    ),
    # refused: PARM= together with PARM.procstep= on one call
    "parm_with_and_without_procstep": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC P,PARM='X',PARM.A='Y'"],
            "proc/P.prc": ["//P        PROC", "//A        EXEC PGM=X"],
        },
        "codes a keyword both with and without .procstep on its call of P",
    ),
    # refused: a backward reference, or a modifier addressed to a step that itself calls a procedure
    "modifier_for_a_nested_call_step": (
        {
            "jcl/J.jcl": ["//J        JOB 1", "//C        EXEC PO", "//S1.S2.D   DD DSN=B"],
            "proc/PO.prc": ["//PO       PROC", "//S1       EXEC PI", "//D2       DD DSN=A"],
            "proc/PI.prc": ["//PI       PROC", "//S2       EXEC PGM=X", "//D        DD DSN=A"],
        },
        "codes DD S2.D for S1, which is not shown to be a program step of PO",
    ),
}


def _run(tmp_path: Path, files: dict[str, list[str]]):
    repo = tmp_path / "repo"
    for path, lines in files.items():
        proc._write(repo / path, lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp_path / "scan"))
    # the aperture must keep every member: a dropped one changes which procedure a refusal names, by platform
    assert {f.replace("\\", "/") for f in ir.files} == set(files), "the scan dropped a file"
    ir.source_root = repo  # JCLLIB ORDER and INCLUDE groups are read from the source
    (fact,) = (j for j in ir.job_steps() if j["file"] == "jcl/J.jcl")
    return proc._plan(fact, ir.job_dds())


@pytest.mark.parametrize("case", CASES)
def test_each_refused_or_invalid_construct_runs_or_is_refused_by_name(tmp_path, case):
    files, want = CASES[case]
    forge, planned = _run(tmp_path, files)
    whys = [
        why for st in planned.steps if (why := st.job_refused or st.call_refused or st.symbol_refused or st.refused)
    ]
    if want is None:
        assert planned.steps and not whys, whys
        return
    assert whys and all(want in why for why in whys), (case, whys)
    for st in planned.steps:
        why = st.job_refused or st.call_refused or st.symbol_refused or st.refused
        assert why in forge._step_todo(st), case


def test_a_nested_call_under_an_if_is_flattened_and_the_if_reaches_the_called_step(tmp_path):
    """The answer file's `refused` row for nested calls in IF flow is older than `expand_flow_rows`, which flattens them
    (`test_nested_calls_are_flattened_under_the_outer_call_in_if_flow`): the forge agrees, under the same key."""
    files = {
        "jcl/J.jcl": [
            "//J        JOB 1",
            "//A        EXEC PGM=X",
            "//         IF (A.RC = 0) THEN",
            "//C        EXEC PO",
            "//         ENDIF",
        ],
        "proc/PO.prc": ["//PO       PROC", "//S1       EXEC PI"],
        "proc/PI.prc": ["//PI       PROC", "//S2       EXEC PGM=Y"],
    }
    _forge, planned = _run(tmp_path, files)
    assert [st.jcl for st in planned.steps] == ["A", "C.S2"]
    assert not any(st.job_refused or st.call_refused or st.refused for st in planned.steps)
    assert planned.steps[0].if_chain == []
    assert [row[1] for row in planned.steps[1].if_chain] == ["(A.RC = 0)"]
