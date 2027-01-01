"""agc_assembly strict structural-signature coverage.

Migrated out of tests/core_engine/test_language_standards_strict.py, then
colocated here in tests/extraction/languages/ alongside the extraction
gauntlets' own test_<lang>.py files (the `_strict` suffix on this filename
avoids a basename collision between the two under pytest's default import
mode). See tests/core_engine/test_language_standards_strict.py's git history
for the original single-file layout and section banners (Issue references, etc).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

# ==============================================================================
# AGC_ASSEMBLY: STRICT STRUCTURAL SIGNATURE COVERAGE (Issue #572, part of epic #518)
# ==============================================================================
AGC_RULES = LANGUAGE_DEFINITIONS["agc_assembly"]["rules"]

_AGC_SIMPLE_CASES = [
    # (signature, positive snippet, text expected to NOT match / None to skip)
    # --- DEEP CASES: branch --- CONDITIONAL transfers only, #2764
    ("branch", "\tBZF\tTARGET", "BATCH_BZF"),
    ("branch", "  bzmf  LBL", "BZMF_VAR"),
    ("branch", "BMI\tBAR", "BMIS"),
    ("branch", "\tCCS\tTEMP", "CCSS"),
    ("branch", "\tBPL\tFOO", "BPLUS"),
    ("branch", "\tOVSK\t", "OVSKIP"),
    # #2764: unconditional transfers and returns are structure, not decisions.
    ("branch", "\tBZF\tTARGET", "\tTCF\tFOO"),
    ("branch", "\tBZF\tTARGET", "\tTC\tFOO"),
    ("branch", "\tBZF\tTARGET", "\tTCR\tFOO"),
    ("branch", "\tBZF\tTARGET", "  CALL  "),
    ("branch", "\tBZF\tTARGET", "GOTO\tLBL"),
    ("branch", "\tBZF\tTARGET", "\tRESUME\t"),
    ("branch", "\tBZF\tTARGET", "\tRETURN\t"),
    # --- DEEP CASES: args ---
    ("args", "\tCA\tA", "\tCA\tBAR"),
    ("args", "\tEBANK= 4", "XEBANK="),
    ("args", "FBANK=", "CA_A"),
    ("args", "CA\t\t\tQ", "\tAUG\tA_BAR"),
    ("args", "MULT L", "ZBANK="),
    ("args", "AUG Q", "CA\tB"),
    ("args", "\tDIM\tL", "AD \n A"),
    ("args", "INCR Z", "AD_Z"),
    ("args", "\tCCS\tA", "CCS_A"),
    ("args", "DXCH\tZ", "DXCH_ZZ"),
    # --- DEEP CASES: structural_boundaries ---
    # `\tTCF\tFOO` stopped being a usable negative in #2764, which relocated
    # the unconditional-transfer family into this rule; a real conditional
    # (`\tBZF\tFOO`) is the negative now, and CCS left this rule for `branch`.
    ("structural_boundaries", "\tCA\tBAR", "\tBZF\tFOO"),
    ("structural_boundaries", "  2OCT  ", "2OCTAL"),
    ("structural_boundaries", "XCH", "DECIMAL"),
    ("structural_boundaries", "COUNT\t", "MY_CA"),
    ("structural_boundaries", "SETLOC", "SETLOC_VAR"),
    ("structural_boundaries", "ERASE", "ERASED"),
    ("structural_boundaries", "\tCAF\tFOO", "CAFFEIN"),
    ("structural_boundaries", "DXCH\tFOO", "DXCH_VAR"),
    # the relocated family (#2764)
    ("structural_boundaries", "\tTCF\tFOO", "\tBZF\tFOO"),
    ("structural_boundaries", "\tTC\tFOO", "\tBZF\tFOO"),
    ("structural_boundaries", "\tTCR\tFOO", "\tBZF\tFOO"),
    ("structural_boundaries", "  CALL  ", "\tBZF\tFOO"),
    ("structural_boundaries", "GOTO\tLBL", "\tBZF\tFOO"),
    ("structural_boundaries", "\tRESUME\t", "\tBZF\tFOO"),
    ("structural_boundaries", "\tRETURN\t", "\tBZF\tFOO"),
    # --- DEEP CASES: func_start ---
    ("func_start", "MYLABEL\tTC\tFOO", "\tTC\tFOO"),
    ("func_start", "MY_SUB1\tCAF\tFOO", "LBL\n\tTC"),
    ("func_start", "LABEL-123\tSTORE\tBAR", " LBL\tTC"),
    ("func_start", "LBL\t\t\tRVQ", "LBL\tFOO"),
    ("func_start", "SUB\tAD\t1", "LBL\tTCR_BAR"),
    ("func_start", "label\tdas", "LBL\t"),
    ("func_start", "ROUTINE2\tINDEX\tA", "ROUTINE\n\tCA\tA"),
    ("func_start", "FUNC_NAME\tINHINT", "FUNC\tCA_FOO"),
    ("safety", "\tINHINT", "\tCA\tBAR"),
    ("safety_bypasses", "\tTC\tJOBSLEEP", "\tCA\tBAR"),
    ("high_risk_execution", "\tTC\tCURTAINS", "\tCA\tBAR"),
    ("io", "\tCHANNEL\t7", "\tCA\tBAR"),
    ("api", "MYLABEL\tEQUALS\t5", "MYLABEL\tCA\tBAR"),
    ("state_mutation", "\tTS\tBAR", "\tCA\tBAR"),
    ("dead_code", "# CA BAR", "# just a note"),
    ("doc", "# SUBROUTINE FOO", "# just a note"),
    ("test", "\tSELFCHECK", "\tCA\tBAR"),
    ("concurrency", "\tEXEC", "\tCA\tBAR"),
    ("ui_framework", "\tVERB\t37", "\tCA\tBAR"),
    ("globals", "DSPCOUNT\tERASE", "\tCA\tBAR"),  # #2859: NAME ERASE is the real erasable declaration
    ("scientific", "\tVAD\tVEC1", "\tCA\tBAR"),
    ("reflection_metaprogramming", "\tINDEX\tA", "\tCA\tBAR"),
    ("import", "\tSETLOC\tFOO", "\tCA\tBAR"),
    ("ownership", "# AUTHOR: Margaret Hamilton", "# just a note"),
    ("planned_debt", "# TODO: fix this", "# done"),
    ("fragile_debt", "# HACK: workaround", "# clean"),
    ("spec_exposure", "# LUMINARY 099", "# just a note"),
    ("events", "\tKEYRUPT", "\tCA\tBAR"),
    ("macros", "MACRO", "\tCA\tBAR"),
    ("pointers", "\tINDEX\tA", "\tCA\tBAR"),
    ("memory_alloc", "\tERASABLE", "\tCA\tBAR"),
    ("telemetry", "\tDOWNLINK", "\tCA\tBAR"),
    ("debug_prints", "\tFLASH", "\tCA\tBAR"),
    # explicit_casts is None since #2898 -- EXTEND is an opcode-mode prefix, not a
    # type conversion; tested in test_agc_assembly_explicit_casts_vs_pointers_no_false_collision.
    ("panics_and_aborts", "\tTC\tBAILOUT", "\tCA\tBAR"),
    ("thread_sleeps", "\tVARDELAY", "\tCA\tBAR"),
    ("bitwise_ops", "\tMASK\tBAR", "\tTC\tBAR"),
    ("sync_locks", "\tINHINT", "\tCA\tBAR"),
    ("immutability_locks", "\tFIXED MEMORY", "\tCA\tBAR"),
    ("cleanup", "\tENDOFJOB", "\tCA\tBAR"),
    # encapsulation is None since #2766 -- AGC has no visibility construct.
    ("listeners", "\tEVENT WAIT", "\tCA\tBAR"),
]


@pytest.mark.parametrize("signature,positive,negative", _AGC_SIMPLE_CASES)
def test_agc_assembly_signature_positive_and_negative(signature, positive, negative):
    pattern = AGC_RULES[signature]
    assert pattern is not None, f"agc_assembly's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"agc_assembly {signature!r} failed to match its own documented positive case"
    if negative is not None:
        assert not pattern.search(negative), (
            f"agc_assembly {signature!r} incorrectly matched an excluded case: {negative!r}"
        )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("# REF: GSOP 4.2", 2),
        ("#REF: x", 1),
        ("\t# REF: x", 1),
        ("# REF: x\n# REF: y", 2),
        ("X#REF: x", 0),
        ("# REFERENCE", 0),
        ("# SPEC - 12", 1),
        ("# PCR 5", 1),
        ("# just a note", 0),
    ],
)
def test_agc_assembly_spec_exposure_ref_marker_7863(text, expected):
    """#7863: a leading \\b before `#` can never match after whitespace; the REF member uses a lookbehind."""
    assert len(AGC_RULES["spec_exposure"].findall(text)) == expected


def test_agc_assembly_dependency_capture_extracts_bank_and_setloc():
    pattern = AGC_RULES["_dependency_capture"]
    m = pattern.search("\tSETLOC\tFOO")
    assert m and m.group(1) == "FOO"
    # #2875 import contract C4: a numeric bank switch names no unit -- the capture,
    # like the count, reads a symbolic operand only.
    assert pattern.search("\tBANK\t27") is None
    m2 = pattern.search("\tBANK\tLUNAR")
    assert m2 and m2.group(1) == "LUNAR"


def test_agc_assembly_func_start_cross_line_false_match_regression():
    """
    Regression test for a real bug: the lookahead's `\\s+` can cross a
    newline (Rule 5). A bare label with nothing else on its own line,
    followed by several blank lines and then an unrelated opcode, got
    falsely bound to that distant opcode -- confirmed
    "MYLABEL\\n\\n\\n\\tTC INTERNAL\\n" incorrectly captured MYLABEL. Real
    AGC label+opcode pairs are always on the same physical line
    (fixed-column YUL/GAP format).
    """
    old_pattern = re.compile(
        r"^([A-Z0-9_-]+)(?=\s+(?:TC|CA|CS|TS|DXCH|CCS|DLOAD|STORE|CALL|INDEX|EXTEND|INHINT|BZF|BZMF|BPL|BMI)\b)",
        re.M | re.I,
    )
    cross_line = "MYLABEL\n\n\n\tTC INTERNAL\n"
    old_m = old_pattern.search(cross_line)
    assert old_m and old_m.group(1) == "MYLABEL", "sanity check: bug must reproduce against the old pattern"

    func_start = AGC_RULES["func_start"]
    assert not func_start.search(cross_line), "cross-line false attribution still occurs"
    m = func_start.search("MYLABEL\tTC\tFOO")
    assert m and m.group(1) == "MYLABEL", "real same-line label form regressed"


def test_agc_assembly_encapsulation_case_regression():
    """
    Regression test for a real bug: `encapsulation` required a
    lowercase-starting label, but authentic AGC assembly source is
    uppercase-only -- every other rule in this language section uses
    `re.I`, and func_start's own capture class is `[A-Z0-9_-]+`, so the
    lowercase-only requirement here was a clear outlier. Confirmed a
    realistic label ("MYLABEL") never matched at all under the old pattern.
    """
    # #2766 superseded the case fix entirely: the case-corrected pattern was a
    # catch-all matching EVERY identifier-shaped line (~12.5 hits/file of opcode
    # mnemonics), and AGC assembly has no visibility construct at all -- the rule
    # is a contract-level absence now.
    assert AGC_RULES["encapsulation"] is None


def test_agc_assembly_func_start_vs_macros_no_false_collision():
    """
    Known ambiguity pattern from the issue template (a run of macro/
    preprocessor lines fooling func_start, as seen in C++). agc_assembly's
    func_start requires a label followed by a real opcode; macros maps to
    the `MACRO`/`ENDMAC`/`DEFINE` directive keywords -- structurally
    distinct, no realistic overlap.
    """
    func_start = AGC_RULES["func_start"]
    macros = AGC_RULES["macros"]

    macro_directive = "MACRO"
    assert macros.search(macro_directive)
    assert not func_start.search(macro_directive)

    labeled_opcode = "MYLABEL\tTC\tFOO"
    assert func_start.search(labeled_opcode)
    assert not macros.search(labeled_opcode)


def test_agc_assembly_explicit_casts_vs_pointers_no_false_collision():
    """
    Known ambiguity pattern from the issue template (C's cast syntax
    overlapping pointer-asterisk repetition). agc_assembly's explicit_casts
    maps only to the bare `EXTEND` opcode; pointers maps to
    `INDEX`/`INDIRECT`/`POINTER`/`CADR`/etc. and a leading-`*` symbol form --
    structurally distinct token shapes, verified no overlap even though
    `EXTEND` and `INDEX` commonly co-occur in real code (`EXTEND` then
    `INDEX A` as a paired instruction sequence) -- they match disjoint
    substrings, not a false collision.
    """
    explicit_casts = AGC_RULES["explicit_casts"]
    pointers = AGC_RULES["pointers"]

    # #2898: explicit_casts is a contract-level absence -- EXTEND is an
    # opcode-mode prefix, not a type conversion, and AGC assembly has no cast
    # construct. The old EXTEND/INDEX co-occurrence scenario now belongs to
    # pointers alone.
    assert explicit_casts is None

    combined = "\tEXTEND\n\tINDEX\tA"
    ptr_match = pointers.search(combined)
    assert ptr_match and ptr_match.group(0).upper() == "INDEX"


def test_agc_assembly_lexical_family_no_block_terminator_state_to_confuse():
    """
    Lexical-family audit: agc_assembly is `line_exclusive` (digitized
    source uses `#` exclusively for comments, no block syntax) -- no rule
    tracks open/close block-comment state. Confirms a stray unmatched
    comment-like token doesn't fool any rule into a false structural match.
    """
    branch = AGC_RULES["branch"]
    stray = "some text # not real code\n\tBZF\tFOO"
    assert branch.search(stray), "branch should still see BZF regardless of the preceding comment line"


def test_agc_assembly_redos_immunity_sweep():
    """
    ReDoS immunity sweep across agc_assembly's rules. Verified via a
    systematic scaling sweep before writing this test (5 adversarial
    payload shapes at n=2000/8000/32000 against every non-None rule):
    nothing exceeded 0.3s at n=32000 against any shape.
    """
    assert_redos_immune(AGC_RULES["func_start"], "LABEL" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(AGC_RULES["api"], "LABEL" + "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(AGC_RULES["encapsulation"], "a" * 100000, timeout_sec=3.0)
    assert_redos_immune(AGC_RULES["_dependency_capture"], "SETLOC" + " " * 100000, timeout_sec=3.0)
    assert_redos_immune(AGC_RULES["pointers"], "*" + "A" * 100000, timeout_sec=3.0)

    # sanity: all still match their real positive cases after the sweep
    assert AGC_RULES["func_start"].search("MYLABEL\tTC\tFOO")
    assert AGC_RULES["api"].search("MYLABEL\tEQUALS\t5")


def test_agc_assembly_ambiguity_doc_vs_ownership_author_no_collision():
    """
    BUG FIX (#2659): `AUTHOR` is exclusively an `ownership` trait. Including it
    in `doc` caused double-counting on standard authorship headers.
    """
    header = "# AUTHOR: Jane Doe"
    assert not AGC_RULES["doc"].search(header)
    m = AGC_RULES["ownership"].search(header)
    assert m and m.group(m.lastindex) == "Jane Doe"  # #2882 C3: the last group is the value


def test_agc_api_contract_2730():
    """
    #2730: the api rule's stated contract is *a declaration that makes a
    named function or type visible outside this file* (see
    docs/api_rule_contract.md). Two failure directions are in scope: a
    declaration the rule cannot see, and a token the rule counts where no
    declaration exists.

    `EXTEND`/`BEXT` are AGC instructions, not declarations -- 323 of the
    crucible corpus's 367 matches were the bare `EXTEND` opcode.

    Every case below was verified against the real compiled rule before
    being written down (AGENTS.md rule 3).
    """
    api = AGC_RULES["api"]

    # Declarations that publish a name -- must match.
    assert api.search("SBIT1\t\tEQUALS\tBIT1"), "EQUALS symbol equate"

    # Not declarations -- must not match.
    assert not api.search("\tEXTEND"), "EXTEND is an instruction"
    assert not api.search("EXTEND"), "EXTEND at column 0"


def test_agc_branch_counts_decisions_not_transfers_2764():
    """
    #2764 (sibling of assembly's, same issue): `branch` carried
    `TC|TCF|TCR|CALL|GOTO` -- unconditional transfers, `TC` being the
    AGC's subroutine call -- and `RESUME|RETURN`, its returns, alongside
    the real conditionals. Only BZF/BZMF/BZE/BMN/BPL/BMI/CCS/BVBZ/OVSK
    test anything, and `branch` feeds the decision-density metrics plus
    #2546's x3 cascading-flux amplifier.

    Relocated to `structural_boundaries` per #2545's "relocate, not
    delete", so `control_flow_ratio`'s denominator is unchanged. CCS --
    Count, Compare and Skip, the AGC's one real multi-way test -- was
    counted by BOTH rules and is now claimed by `branch` alone.
    """
    branch = AGC_RULES["branch"]
    linear = AGC_RULES["structural_boundaries"]

    for decision in (
        "\tBZF\tTARGET",
        "\tBZMF\tTARGET",
        "\tBZE\tTARGET",
        "\tBMN\tTARGET",
        "\tBPL\tTARGET",
        "\tBMI\tTARGET",
        "\tCCS\tTEMP",
        "\tBVBZ\tTARGET",
        "\tOVSK\t",
    ):
        assert branch.search(decision), f"{decision!r} is a decision"
        assert not linear.search(decision), f"{decision!r} must not double-count as linear"

    for transfer in (
        "\tTC\tPROBEIO",
        "\tTCF\tPROBEIO",
        "\tTCR\tPROBEIO",
        "\tCALL\tPROBEIO",
        "\tGOTO\tPROBEIO",
        "\tRESUME\t",
        "\tRETURN\t",
    ):
        assert not branch.search(transfer), f"{transfer!r} is not a decision (#2764)"
        assert linear.search(transfer), f"{transfer!r} must stay measured as structure"

    # A real probe body: the dispatch call and the fall-through transfer
    # contribute zero decisions; the one conditional contributes one.
    body = "DISPATCH\tTC\tPROBEBR\n\t\tCA\tA\nPROBEBR\t\tBZF\tPROBEIO\n"
    assert len(branch.findall(body)) == 1
    assert sorted(m.group(0) for m in linear.finditer(body)) == ["CA", "TC"]


def test_agc_resume_stays_cleanup_after_2764():
    """
    #2764 moved `RESUME` out of `branch`; `cleanup` (ENDOFJOB|RESUME|EXIT)
    is untouched, so the AGC's interrupt return keeps its Phase-4 reading
    and only stops claiming to be a decision.
    """
    resume = "\tRESUME\t"
    assert AGC_RULES["cleanup"].search(resume)
    assert AGC_RULES["structural_boundaries"].search(resume)
    assert not AGC_RULES["branch"].search(resume)


def test_agc_structural_boundaries_redos_immunity_2764():
    """ReDoS detonation for the alternation widened by #2764."""
    assert_redos_immune(AGC_RULES["structural_boundaries"], "TC" * 50000, timeout_sec=3.0)
    assert_redos_immune(AGC_RULES["branch"], "B" * 100000, timeout_sec=3.0)


def test_agc_assembly_calls_out_strict():
    """
    Epic #3264: Asserts that AGC Assembly extracts targets from TC only.
    """
    agc = LANGUAGE_DEFINITIONS["agc_assembly"]
    calls_out = agc["rules"]["calls_out"]

    # 1. Signature Tests (Positive matches)
    assert calls_out.findall("DISPATCH TC PROBEBR") == ["PROBEBR"]
    assert calls_out.findall("TC PROBEBR") == ["PROBEBR"]

    # 2. Negative Tests
    assert calls_out.findall("BZF PROBEIO") == []
    assert calls_out.findall("BZMF PROBEIO") == []
    assert calls_out.findall("CA PROBEBR") == []

    assert calls_out.groups == 1

    # 3. ReDoS Scale Testing
    payload = "TC " + ("A" * 10000)
    assert_redos_immune(calls_out, payload)


def test_agc_assembly_time_date_logic_reads_the_mission_clock_only():
    rule = AGC_RULES["time_date_logic"]

    code = "\t\tCS\tTIME1\n\t\tDCA\tTIME2\n\t\tDXCH\tTIME2 +1\t# NOTE\n"
    assert rule.findall(code) == ["TIME1", "TIME2", "TIME2"]

    # TIME3-TIME6 are countdown timers, a column-1 name is a label, and TIME1TIME2 / TIME1.1 are other symbols
    for decoy in ("\tTS\tTIME3", "\tTS\tTIME6", "TIME1\tEQUALS\t25", "\tDCA\tTIME1TIME2", "\tCA\tTIME1.1"):
        assert rule.findall(decoy) == [], decoy

    assert_redos_immune(rule, " " * 100000 + "TIME1x")
