"""#5280: the burned-ladder programs that cannot reach L1 for a reason that is not a translator gap.

The ladder keeps every program (the denominator is fixed). These are reported in their own rows next to a reachable
denominator, with the issue and the citation, so a reader does not mistake them for core translator work:

  source_defect  source IBM's compiler rejects (the oracle refuses it too)
  not_cobol      refused whole because the member is not COBOL (an assembler member the HLASM front end does not yet
                 lower; the entry goes when the member leaves L0 and the page lists it as stale until then)
  owner_held     held by an owner ruling or by a z/OS calibration that cannot be taken from this box
  refused_by_design  outside what the port proves, for good (owner, 2026-11-03, #5106): its holes are constructs no
                 oracle can back (a model would rest on assumptions alone) or breadth work no ladder program needs;
                 the program stays at L0 as a stated boundary, not as unfinished translator work
  clone_defect   the published repository lacks a member the program needs (rule 10: independent clone evidence,
                 a plain file search, not the engine's own resolver); the code itself may be fine

Stdlib only (progress_report and evidence_report both import it).
"""

from __future__ import annotations

from typing import Any

KINDS = ("source_defect", "not_cobol", "owner_held", "refused_by_design", "clone_defect")
KIND_LABEL = {
    "source_defect": "source defect (source IBM rejects)",
    "clone_defect": "clone defect (a member the published repository does not hold)",
    "not_cobol": "refused whole: not COBOL",
    "owner_held": "held by an owner ruling or z/OS calibration",
    "refused_by_design": "refused by design (owner ruling: outside what the port proves)",
}
KIND_SHORT = {
    "source_defect": "Source bug",
    "not_cobol": "Not COBOL",
    "owner_held": "Owner hold",
    "refused_by_design": "Out of reach",
    "clone_defect": "Missing file",
    "open": "In progress",
}

_RECORD_KEY_SHORT = "RECORD KEY names a WORKING-STORAGE item; IBM's compiler rejects the source"
_RECORD_KEY = (
    "RECORD KEY names an item defined in WORKING-STORAGE, not in a record of the file; IBM requires it in a record "
    "description of that file (Enterprise COBOL Language Reference, RECORD KEY clause)"
)

# (estate, program basename lower-cased) -> entry
EXCLUSIONS: dict[tuple[str, str], dict[str, str]] = {
    ("aws-mainframe-modernization-carddemo", "cbexport.cbl"): {
        "kind": "source_defect",
        "issue": "#5866",
        "reason": _RECORD_KEY,
        "short": _RECORD_KEY_SHORT,
    },
    ("aws-mainframe-modernization-carddemo", "cbimport.cbl"): {
        "kind": "source_defect",
        "issue": "#5866",
        "reason": _RECORD_KEY,
        "short": _RECORD_KEY_SHORT,
    },
    ("zecs", "zecs002.asm"): {
        "kind": "not_cobol",
        "issue": "#5859",
        "short": "assembler member, lowered by the HLASM front end",
        "reason": "CICS Assembler member; the HLASM front end lowers it and the det translator translates it whole (slices 3b-3e: reserved-word names renamed, GGCVER stub); its equivalence case tests/equivalence/zecs-zecs002 proves the port of the lowering (11 scenarios; the VERIFY verdict is keyed by userid_hex), and tests/cobol_mainframe/test_hlasm_interp_5859.py cross-checks the lowering with an independent interpreter",
    },
    ("dbb-mortgage-application", "epsmpmt.cbl"): {
        "kind": "owner_held",
        "issue": "#5867",
        "short": "floating-point power needs captured z/OS results",
        "reason": "floating-point power and FUNCTION ANNUITY need captured z/OS results (oracle_assumptions.md C6)",
    },
}


_NEVER_PUBLISHED = (
    "not published anywhere: a search on 2026-12-16 (GitHub code search by content and by file name, the web, every "
    "corpus on this box, and a public fork of the repository) found no copy; the estate's own CSD definitions "
    "(@CDEF121) and compile JCL (@COBOL) list the sibling programs but not this callee, and the only references are "
    "the LINK statements, so nothing can be borrowed (owner, 2026-12-16, #11192)"
)

# Programs above L0 that stop below L4 by an owner decision. They are not unreachable (summarize() never counts
# them); the status slide names them beside the ladder so a reader sees a ruling, not a dropped program.
# BANKDATA, the first member, is netted by #7700.
HELD_BELOW_L4: dict[tuple[str, str], dict[str, str]] = {
    ("example-health-apis", "hcmrestw.cbl"): {
        "kind": "clone_defect",
        "issue": "#11192",
        "short": "LINKs HCM1BA01 and HCM1BU01, which were never published",
        "reason": "it LINKs HCM1BA01 and HCM1BU01, " + _NEVER_PUBLISHED,
    },
    ("example-health-apis", "hctrestw.cbl"): {
        "kind": "clone_defect",
        "issue": "#11192",
        "short": "LINKs HCT1BU01, which was never published",
        "reason": "it LINKs HCT1BU01 (2 of 21 net branch outcomes wait on it), " + _NEVER_PUBLISHED,
    },
    ("dbb-mortgage-application", "epscsmrd.cbl"): {
        "kind": "owner_held",
        "issue": "#11679",
        "short": "no oracle: its XML PARSE sibling needs z/OS calibration",
        "reason": (
            "it translates whole with no hole, but no equivalence case can run it: it statically CALLs its sibling "
            "EPSCSMRI, which parses the SOAP body with the IBM XML PARSE statement (XML-EVENT / XML-TEXT / "
            "XML-NTEXT), and GnuCOBOL 3.1.2 implements none of it, so the oracle cannot compile the source for any "
            "scenario -- not even the path that enters no converter. Modelling XML PARSE in the oracle would be an "
            "assumption-only oracle, which carries no L2+ claim without a per-program ruling (definition_of_done.md "
            "section 4, owner 2026-12-14; registers X82-X86), so the rung waits on the z/OS calibration of #6492. "
            "Deferred by the owner on 2026-12-21: the ceiling is the oracle's, not a translator gap"
        ),
    },
}


def _key(estate: str, program: str) -> tuple[str, str]:
    return (estate, program.replace("\\", "/").rsplit("/", 1)[-1].lower())


def lookup(estate: str, program: str) -> dict[str, str] | None:
    """The entry for a program (path as the evidence report names it), or None."""
    return EXCLUSIONS.get(_key(estate, program))


def held(estate: str, program: str) -> dict[str, str] | None:
    """The owner hold of a program that stops below L4 above L0, or None."""
    return HELD_BELOW_L4.get(_key(estate, program))


def summarize(reports: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    """estate -> program rows (each with `program` and `level`). Returns None when no row is listed. A listed program
    above L0 is not counted as unreachable (it is reported under `stale`: the entry no longer holds)."""
    kinds: dict[str, dict[str, Any]] = {}
    stale: list[str] = []
    for estate in sorted(reports):
        for p in reports[estate]:
            e = lookup(estate, p["program"])
            if e is None:
                continue
            name = f"{estate}/{p['program']}"
            if p["level"] != "L0":
                stale.append(name)
                continue
            k = kinds.setdefault(e["kind"], {"count": 0, "programs": [], "issues": [], "reasons": []})
            k["count"] += 1
            k["programs"].append(name)
            if e["issue"] not in k["issues"]:
                k["issues"].append(e["issue"])
            if e["reason"] not in k["reasons"]:
                k["reasons"].append(e["reason"])
    if not kinds and not stale:
        return None
    out: dict[str, Any] = {
        "kinds": {k: kinds[k] for k in KINDS if k in kinds},
        "count": sum(v["count"] for v in kinds.values()),
    }
    if stale:
        out["stale"] = sorted(stale)
    return out
