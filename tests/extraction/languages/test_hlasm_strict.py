# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

"""
HLASM strict structural-signature coverage (#2503). See
gitgalaxy/standards/how_to_add_a_language.md's Strict Testing & Crucible Verification
Framework for the methodology -- an adversarial pass against the signatures registered
in languages/hlasm.py, not a continuation of the generation work.

Every snippet is a real HLASM shape: z/OS supervisor macros (ESTAE/GETMAIN/WTO/
ATTACH), the CICS command-level surface a CICS assembler program writes verbatim
(EXEC CICS ..., DFHEIENT/DFHEIRET), and the assembler's own section/macro
morphology (CSECT/DSECT/MACRO..MEND, column-1 `*`/`.*` comments, positional
remarks after the operand field).

#2503's core claims are pinned here too: `.asm` is a registered collision
(assembly vs hlasm) that never locks on extension alone, and DSECT is
class_start, NOT func_start -- the profile's documented deviation from the
issue text (#2856: a dummy section is a record layout, no executable logic).
"""

import re
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_lens import LanguageDetector
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS, LENS_CONFIG
from gitgalaxy.standards.language_standards._lazy_re import is_pattern  # #3914: rules compile lazily

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore
from _timing import assert_cpu_below  # noqa: E402

HLASM = LANGUAGE_DEFINITIONS["hlasm"]
HLASM_RULES = HLASM["rules"]

# A realistic CICS assembler member: comment banner + macro comment, a DSECT,
# two control sections, base-register setup, CICS entry/exit, native and CICS
# I/O, and the END closer. Remarks after operands are positional (no inline
# comment marker exists), so they stay in the code stream deliberately.
_REAL_MEMBER = (
    "*ACCTPGM -- ACCOUNT HANDLER\n"
    ".* MACRO-LEVEL COMMENT, COLUMN-1 '.*'\n"
    "* PURPOSE: EXERCISE THE HEADLINE SIGNATURES\n"
    "WSAREA   DSECT\n"
    "WSNAME   DS    CL8\n"
    "ACCTPGM  CSECT\n"
    "         USING WSAREA,10\n"
    "         STM   14,12,12(13)          SAVE CALLER REGISTERS\n"
    "         DFHEIENT CODEREG=12,DATAREG=13\n"
    "         L     15,=V(SUBRTN)\n"
    "         BALR  14,15\n"
    "         CLC   WSNAME,=C'CUSTOMER'\n"
    "         BE    DONE\n"
    "         BCT   4,DONE\n"
    "         EXEC CICS READ FILE('ACCTFIL') INTO(WSAREA) RIDFLD(WSNAME)\n"
    "         ABEND 777\n"
    "DONE     BR    14\n"
    "SUBRTN   RSECT\n"
    "FLAGS    DC    X'00'\n"
    "MAXLEN   EQU   256\n"
    "         BR    14\n"
    "         END\n"
)

# ==============================================================================
# TEST 1: PER-SIGNATURE POSITIVE/NEGATIVE COVERAGE
# Every positive is a form real members carry; every negative is the nearest
# realistic near-miss the rule's own documentation claims to exclude.
# ==============================================================================
_HLASM_SIMPLE_CASES = [
    ("calls_out", "         L     15,=V(PROBEBR)", "         BALR  14,15"),
    # Conditional branches only; the unconditional B/BR is structural (#2764).
    ("branch", "         BE    NOTFOUND", "         B     NOTFOUND"),
    ("branch", "         BNER  14", "         BR    14"),
    ("branch", "         BCR   8,14", "         BALR  14,15"),
    ("branch", "         BCT   4,LOOP", "         BAS   14,SUBR"),
    ("branch", "         CIJ   5,0,8,DONE", "         C     5,LIMIT"),
    ("branch", "         JNZ   RETRY", "         J     RETRY"),
    # args: the MACRO prototype's symbolic-parameter list, spanning the
    # MACRO line onto the prototype line. An invocation passes actuals.
    ("args", "         MACRO\n&LAB     PAYCALC &AMT,&RATE=5", "         PAYCALC 100,RATE=3"),
    ("structural_boundaries", "         MVC   WSNAME,=C'X'", None),
    ("structural_boundaries", "         BR    14", None),
    ("structural_boundaries", "         LTORG", None),
    ("func_start", "ACCTPGM  CSECT", "         CSECT"),
    ("func_start", "SUBSECT  RSECT", "WSAREA   DSECT"),
    ("func_start", "PGMSTART START 0", "RESTART  LA    1,4"),
    # #3495: a command-level CICS program's entry macro generates its CSECT.
    ("func_start", "ZECS002  DFHEIENT CODEREG=(R12),DATAREG=R10", "         DFHEIRET RCREG=R15"),
    ("class_start", "WSAREA   DSECT", "ACCTPGM  CSECT"),
    # ESTAE 0 CANCELS the handler -- Rule 15's documented exclusion.
    ("safety", "         ESTAEX RTNADDR", "         ESTAEX 0"),
    ("safety", "         ESPIE SET,PGMCHK,(1,15)", None),
    ("safety", "         EXEC CICS HANDLE CONDITION NOTFND(NF)", None),
    ("safety_bypasses", "         ESTAE 0", "         ESTAE RTNADDR"),
    ("safety_bypasses", "         EXEC CICS IGNORE CONDITION ERROR", None),
    ("high_risk_execution", "         ABEND 777,DUMP", "         B     ABEND777"),
    ("high_risk_execution", "         MODESET KEY=ZERO,MODE=SUP", None),
    # LOAD/DELETE need the module-operand shape; CICS DELETE is io's.
    ("high_risk_execution", "         LOAD  EP=DYNMOD", "         DELETE FILE('ACCTFIL')"),
    ("io", "         OPEN  (ACCTDCB,(INPUT))", "         OPENED DS 0H"),
    ("io", "         GET   ACCTDCB,WSNAME", "         LA    1,4 GET THE PARM ADDRESS"),
    ("io", "         EXEC CICS READQ TS QUEUE(Q1)", "         EXEC SQL INCLUDE SQLCA"),
    ("api", "ACCTPGM  CSECT", "         EXTRN OTHRPGM"),
    ("api", "         ENTRY ALTENTRY", "         WXTRN SHRDSUB"),
    ("state_mutation", "         OI    FLAGS,X'80'", "         MVI   FLAGS,X'80'"),
    ("state_mutation", "         XC    WSBAL,WSBAL", "         XR    6,7"),
    ("dead_code", "*        MVC   WSNAME,=C'OLD',", "* THE MVC BELOW COPIES THE NAME"),
    ("dead_code", "*OLDLBL  DC    X'00'", "* DC POWER SUPPLY NOTES FOLLOW"),
    ("doc", "* PURPOSE: DISPATCH EACH PROBE ONCE", "* THE PURPOSE ELUDES US"),
    ("concurrency", "         ATTACH EP=SUBTASK", None),
    ("concurrency", "         WAIT  ECB=DONEECB", "               WAIT=YES"),
    ("ui_framework", "         EXEC CICS SEND MAP('M1') MAPSET('S1')", None),
    ("ui_framework", "CUSTMAP  DFHMDI SIZE=(24,80)", None),
    ("globals", "FLAGS    DC    X'00'", "WSNAME   DS    CL8"),
    ("decorators", "ACCTPGM  AMODE 31", None),
    ("decorators", "ACCTPGM  RMODE ANY", None),
    ("scientific", "         ADB   0,DBLVAL", None),
    ("scientific", "         SQDBR 0,2", None),
    ("reflection_metaprogramming", "         EX    1,MOVEIT", "         EXEC CICS RETURN"),
    ("import", "         COPY  ACCTDSCT", "COPYRT   DC    C'COPYRIGHT ACME'"),
    ("ownership", "* Author: MAINFRAME TEAM", "* THE AUTHOR OF THIS CSECT IS UNKNOWN"),
    ("planned_debt", "* TODO: WIDEN THE ACCOUNT FIELD", None),
    ("fragile_debt", "* HACK: SELF-MODIFYING LENGTH BYTE", None),
    ("spec_exposure", "* CONTROL TAG [SPEC-2503] FOR TRACEABILITY", None),
    ("ssr_boundaries", "         EXEC CICS WEB SEND", None),
    ("events", "         EXEC CICS SIGNAL EVENT('EVT1')", None),
    ("macros", "         MACRO", None),
    ("macros", "         MEND", None),
    ("macros", "&X       SETA  1", None),
    ("macros", ".SKIP    ANOP", None),
    ("pointers", "RETADDR  DC    A(0)", "         CLC   0(4,1),=C'ABCD'"),
    ("pointers", "         L     15,=V(SUBPGM)", None),
    ("memory_alloc", "         GETMAIN RU,LV=4096", None),
    ("memory_alloc", "         STORAGE OBTAIN,LENGTH=512", None),
    ("telemetry", "         SNAP  DCB=SNAPDCB,STORAGE=(A,B)", "         SNAPPY LA 1,4"),
    ("telemetry", "         WTL   'JOB STARTED'", None),
    ("debug_prints", "         WTO   'ACCOUNT PROCESSED'", "WTOFLAG  DC    X'00'"),
    ("debug_prints", "         WTOR  'REPLY Y/N',REPLY,1,RECB", None),
    ("explicit_casts", "         CVB   6,DOUBLE", None),
    ("explicit_casts", "         PACK  DOUBLE,WSBAL", None),
    ("panics_and_aborts", "         ABEND 777", None),
    ("thread_sleeps", "         STIMER WAIT,BINTVL=INTERVAL", "         TTIMER CANCEL"),
    # Ruling 2026-12-11 (#8863): a timer call is thread_sleeps AND concurrency.
    ("thread_sleeps", "         STIMER REAL,EXIT,BINTVL=I", "         STIMERM CANCEL,ID=TMRID"),
    ("thread_sleeps", "         EXEC CICS DELAY INTERVAL(100)", None),
    ("bitwise_ops", "         SLL   6,2", None),
    ("bitwise_ops", "         NR    6,7", "         MVI   FLAGS,X'80'"),
    ("sync_locks", "         CS    8,9,LOCKWORD", None),
    ("sync_locks", "         ENQ   (QNAME,RNAME,E)", None),
    ("immutability_locks", "MAXLEN   EQU   256", "         EQU   256"),
    ("immutability_locks", "SUBSECT  RSECT", None),
    ("cleanup", "         CLOSE (ACCTDCB)", "CLOSEUP  LA    1,4"),
    ("cleanup", "         FREEMAIN RU,LV=4096,A=(1)", None),
    ("cleanup", "         EXEC SQL CLOSE C1", None),
    ("listeners", "         EXEC CICS RECEIVE MAP('M1')", None),
    ("serialization_parsing", "         EXEC CICS TRANSFORM XMLTODATA CHANNEL(CH1)", None),
    ("time_date_logic", "         TIME  DEC", "TIMEOUT  DS    F"),
    ("time_date_logic", "         STCK  CLOCKVAL", None),
    ("ipc_rpc_bridges", "         DFHEIENT CODEREG=12", None),
    ("ipc_rpc_bridges", "         DFHEIRET", None),
    ("auth_middleware", "         RACROUTE REQUEST=AUTH,CLASS='FACILITY'", "         MVC   RACROUTED,=C'X'"),
    ("auth_middleware", "         EXEC CICS SIGNON USERID(USER1)", "SIGNONFL DS    C"),
    ("ipc_rpc_bridges", "         LINK  EP=NEXTPGM", "         LR    2,3"),
    ("ipc_rpc_bridges", "         LINKX EP=NEXTPGM", "         LINKXX EP=NEXTPGM"),
    ("ipc_rpc_bridges", "         XCTLX EP=NEXTPGM", "         XCTLXX EP=NEXTPGM"),
    ("ipc_rpc_bridges", "         EXEC CICS XCTL PROGRAM('NEXTPGM')", None),
]


@pytest.mark.parametrize(("signature", "positive", "negative"), _HLASM_SIMPLE_CASES)
def test_hlasm_signature_positive_and_negative(signature, positive, negative):
    pattern = HLASM_RULES[signature]
    assert pattern is not None, f"hlasm's {signature!r} rule is unexpectedly None"
    assert pattern.search(positive), f"hlasm {signature!r} failed its documented positive case: {positive!r}"
    if negative is not None:
        assert not pattern.search(negative), f"hlasm {signature!r} matched an excluded case: {negative!r}"


def test_every_non_none_rule_has_a_simple_case():
    covered = {sig for sig, _, _ in _HLASM_SIMPLE_CASES}
    live = {k for k, v in HLASM_RULES.items() if v is not None and not k.startswith("_")}
    assert live - covered == set(), f"rules with no positive/negative case: {sorted(live - covered)}"


# ==============================================================================
# TEST 2: SCHEMA COMPLETENESS (Rule 4 / Step 4 item 9)
# ==============================================================================
_BASELINE_KEYS = [
    "calls_out",  # Epic #3264
    "branch", "args", "structural_boundaries", "func_start", "class_start",
    "safety", "safety_bypasses", "high_risk_execution", "io", "api",
    "state_mutation", "dead_code", "doc", "test",
    "concurrency", "ui_framework", "closures", "globals", "decorators",
    "generics", "comprehensions", "scientific", "reflection_metaprogramming",
    "import", "_dependency_capture", "ownership",
    "planned_debt", "fragile_debt", "hardcoded_secrets", "spec_exposure",
    "ssr_boundaries", "events", "dependency_injection",
    "macros", "pointers", "memory_alloc", "inline_asm",
    "telemetry", "debug_prints", "explicit_casts", "panics_and_aborts",
    "thread_sleeps", "bitwise_ops", "sync_locks", "immutability_locks",
    "cleanup", "encapsulation", "listeners", "test_skip",
    "serialization_parsing", "regex_execution", "time_date_logic", "ipc_rpc_bridges",
    "auth_middleware",
    "system_config_mutation",
]  # fmt: skip

# Each absence is a stated one: no anonymous callables (closures), no
# parametric types (generics), no transform form (comprehensions), no test
# framework executes assembler units (test/test_skip), no IoC (dependency_
# injection), nothing is inline in an assembler (inline_asm), no visibility
# marker below the linker surface (encapsulation -- lexical scope is not
# visibility, the perl/shell precedent), TR/TRT take no pattern
# (regex_execution), and hardcoded_secrets is the security lens's.
_EXPECTED_NONE_KEYS = {
    "closures", "generics", "comprehensions", "test", "test_skip",
    "dependency_injection", "inline_asm", "encapsulation", "regex_execution",
    "hardcoded_secrets",
    "system_config_mutation",
}  # fmt: skip


def test_hlasm_schema_completeness():
    baseline = set(_BASELINE_KEYS)
    missing = baseline - set(HLASM_RULES)
    assert not missing, f"hlasm rules dict is missing baseline keys entirely (not even None): {missing}"
    extra = set(HLASM_RULES) - baseline - {"_visibility_export_list", "_calls_out_file_pass"}
    assert extra == set(), f"unexpected non-baseline keys: {extra}"


def test_hlasm_none_keys_are_the_intended_set():
    actual_none = {k for k, v in HLASM_RULES.items() if v is None}
    assert actual_none == _EXPECTED_NONE_KEYS, f"unexpected None keys: {actual_none ^ _EXPECTED_NONE_KEYS}"


# ==============================================================================
# TEST 3: REGISTRATION -- THE #2503 .asm COLLISION ITSELF
# ==============================================================================
def test_hlasm_registration():
    assert set(HLASM["extensions"]) == {".asm", ".hlasm", ".mac", ".psb", ".dbd"}
    assert HLASM["case_insensitive_imports"] is True
    assert HLASM["lexical_family"] == "positional_anchored"
    # by_name is DELIBERATE (unlike bms/jcl): =V(name)+BALR, the CALL macro
    # and USING reach hlasm's extracted units by name, so the census applies.
    assert "invocation_model" not in HLASM
    assert "invocation_model" not in HLASM_RULES


def test_asm_extension_is_a_registered_collision():
    # `.asm` is x86/ARM assembly's in the wild at least as often as it is
    # HLASM's; it must never lock on extension alone (Tier 1 refuses
    # COLLISION_FREQUENCIES members). `.mac`/`.hlasm` are uncontested.
    assert ".asm" in LENS_CONFIG["COLLISION_FREQUENCIES"]
    assert ".asm" in LANGUAGE_DEFINITIONS["assembly"]["extensions"], "the collision needs both claimants"
    assert HLASM.get("internal_discriminator") is not None
    assert {".s", ".ld", "CMakeLists.txt"} <= set(HLASM["disqualifiers"])


_NASM_CONTENT = (
    "; x86-64 bootstrap\nsection .text\nglobal _start\n_start:\n    mov rax, 60\n    xor rdi, rdi\n    syscall\n"
)


def test_internal_discriminator_separates_hlasm_from_x86():
    disc = HLASM["internal_discriminator"]
    assert disc.search(_REAL_MEMBER)
    assert disc.search("ACCTPGM  CSECT\n")
    assert disc.search("         USING WSAREA,10\n")
    assert disc.search("         DFHEIENT CODEREG=12\n")
    assert not disc.search(_NASM_CONTENT)
    # A '*' banner mentioning CSECT mid-line is a comment, and even as raw
    # text the name-field anchor refuses the '*' in column 1.
    assert not disc.search("* THIS CSECT HANDLES THE ACCOUNT MAP\n")


def test_asm_extension_with_hlasm_content_resolves_to_hlasm():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    lang, _conf, _family = detector.focus("src/acctpgm.asm", _REAL_MEMBER)
    assert lang == "hlasm", f"real HLASM named .asm must resolve through the internal discriminator (got {lang!r})"


def test_asm_extension_with_x86_content_stays_assembly():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    lang, _conf, _family = detector.focus("src/bootstrap.asm", _NASM_CONTENT)
    assert lang == "assembly", f"x86 .asm must keep resolving to assembly (got {lang!r})"


def test_hlasm_extension_classifies_directly():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    lang, _conf, _family = detector.focus("src/acctpgm.hlasm", _REAL_MEMBER)
    assert lang == "hlasm"


_HLASM_EQU_COPYBOOK = (
    "* REGISTER EQUATES\nR0       EQU   0\nR1       EQU   1\nR2       EQU   2\nR3       EQU   3\nR15      EQU   15\n"
)

_MASM_EQU_CONTENT = (
    "; MASM style equates\n.model flat, c\n.data\nMAX_LEN  EQU   256\n.code\n         mov eax, MAX_LEN\n"
)


def test_asm_extension_with_equ_only_copybook_resolves_to_hlasm():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    lang, _conf, _family = detector.focus("ASMCOPY/REGISTRS.asm", _HLASM_EQU_COPYBOOK)
    assert lang == "hlasm", f"EQU-only register copybook must resolve to hlasm (got {lang!r})"  # noqa: S101


def test_asm_extension_with_masm_equ_stays_assembly():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    lang, _conf, _family = detector.focus("src/masm_equ.asm", _MASM_EQU_CONTENT)
    assert lang == "assembly", f"MASM file with EQU must keep resolving to assembly (got {lang!r})"  # noqa: S101


# #7064: ARM armasm shares MACRO..MEND and LTORG with HLASM; `.mac` is NASM / MASM / troff macro files as often as HLASM.
_ARMASM64 = (
    "        TTL  arm64 helpers\n"
    "        MACRO\n"
    "        LEAF_ENTRY $name\n"
    "        AREA |.text|,ALIGN=2,CODE,READONLY\n"
    "$name\n"
    "        MEND\n"
    "        LEAF_ENTRY GcProbe\n"
    "        stp fp, lr, [sp, #-16]!\n"
    "        ldr x0, =GcProbeData\n"
    "        add x1, x0, #8\n"
    "        cbz x1, done\n"
    "        bl  RhpGcPoll\n"
    "        ldp fp, lr, [sp], #16\n"
    "        ret\n"
    "        LTORG\n"
    "        END\n"
)
_HLASM_MACRO_ONLY = "         MACRO\n&NAME    ASMWAIT &B\n         STIMER WAIT,BINTVL=&B\n         MEND\n"
_HLASM_MACRO_CRLF = "    MACRO\r\n    MAC &VAR,&VAR2\r\n    LR &VAR,R2\r\n    MEND\r\n"
_HLASM_CONDASM = "&N       SETA  3\n.LOOP    AIF   (&N EQ 0).DONE\n.DONE    ANOP\n"
_NASM_MAC = "; nasm macros\n%macro  proc 1\n%1:\n  push ebp\n%endmacro\n"
_MASM_MAC = "PUSHALL MACRO\n   push ax\n   push bx\nENDM\n\nPOPALL macro\n  pop bx\nendm\n"
_DSP_MAC = '; DSP\nname "emu"\nGPR a,b,c\nmacs a, b, c, d\nEND\n'
_TROFF_MAC = '.\\" troff macros\n.de PP\n.sp .5v\n.ne 2\n..\n.de SH\n.sp 1\n.ft B\n..\n'


def test_armasm_mend_and_ltorg_do_not_lock_hlasm():
    assert not HLASM["internal_discriminator"].search(_ARMASM64)
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus("src/arm64/GcProbe.asm", _ARMASM64)[0] == "assembly"


@pytest.mark.parametrize("text", [_HLASM_MACRO_ONLY, _HLASM_MACRO_CRLF, _HLASM_CONDASM])
def test_hlasm_macro_members_still_prove_hlasm_without_csect(text):
    assert HLASM["internal_discriminator"].search(text)
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus("lib/MEMBER.asm", text)[0] == "hlasm"
    assert detector.focus("maclib/MEMBER.mac", text)[0] == "hlasm"


@pytest.mark.parametrize("text", [_NASM_MAC, _MASM_MAC, _DSP_MAC])
def test_mac_files_with_no_hlasm_evidence_are_not_hlasm(text):
    assert ".mac" in HLASM["extensions_needing_discriminator"]
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus("macros/other.mac", text)[0] != "hlasm"


@pytest.mark.parametrize("path", ["dos/INCLUDE/MACROS.MAC", "share/doc/usd/21.troff/m.mac", "src/Troff.mac"])
@pytest.mark.parametrize("text", [_NASM_MAC, _MASM_MAC, _TROFF_MAC])
def test_uppercase_and_troff_mac_files_are_not_hlasm(path, text):
    # #7064: MS-DOS `.MAC` (uppercase) and troff `.mac` were labelled hlasm in the corpus DB.
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus(path, text)[0] != "hlasm"


@pytest.mark.parametrize(
    "path",
    ["PAYR.ASM/ACCTPGM", "apps/sys1.maclib/GETIT", "export/USER.PROD.ASM/WORK/MEMB1"],
)
@pytest.mark.parametrize("text", [_REAL_MEMBER, _HLASM_MACRO_ONLY, _HLASM_EQU_COPYBOOK])
def test_extensionless_pds_members_under_asm_and_maclib_route_hlasm(path, text):
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus(path, text)[0] == "hlasm"


def test_extensionless_member_outside_a_library_directory_is_not_claimed():
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus("src/ACCTPGM", _REAL_MEMBER)[0] != "hlasm"


@pytest.mark.parametrize("text", ["Notes on the build\nrun it twice.\n", _NASM_MAC])
def test_extensionless_non_hlasm_text_in_a_library_directory_is_not_claimed(text):
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus("PAYR.ASM/README", text)[0] != "hlasm"


# ==============================================================================
# TEST 4: LEXICAL-FAMILY SANITY (Step 4 item 8), through the real Prism
# ==============================================================================
def test_hlasm_prism_strips_star_and_macro_comments_only():
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    streams = prism.split_streams(_REAL_MEMBER, "hlasm")
    code = streams["code_stream"]
    comments = streams["comment_stream"]

    assert "ACCOUNT HANDLER" in comments
    assert "MACRO-LEVEL COMMENT" in comments
    assert "ACCOUNT HANDLER" not in code
    # Statements stay whole: HLASM has no inline comment marker, so the
    # positional remark after STM's operands MUST remain in the code stream.
    assert "SAVE CALLER REGISTERS" in code
    assert "ACCTPGM  CSECT" in code


def test_hlasm_names_starting_with_shared_anchor_chars_survive():
    # The #1898 shape, third landing (abap #1898, bms #2505): the shared
    # positional anchor set ({'*','/','C','c','!'}) would erase any statement
    # whose column-1 name field starts with C/c/! or '/'. Real HLASM is full
    # of C-names (CHECKPT, CALCRTN...).
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    sample = "CHECKPT  LR    3,4\nclcrtn   CLC   0(4,1),0(2)\n"
    code = prism.split_streams(sample, "hlasm")["code_stream"]
    assert "CHECKPT  LR" in code
    assert "clcrtn   CLC" in code


def test_hlasm_no_inline_split_on_quote_bang_or_stargt():
    # '!', '*>' and '"' are ordinary characters inside a C'...' literal;
    # nothing may split on them (bms's #2505 guarantee, inherited verbatim).
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    sample = "MSGTXT   DC    C'ACCOUNT! *> \"INQUIRY\"'\n"
    code = prism.split_streams(sample, "hlasm")["code_stream"]
    assert "C'ACCOUNT! *> \"INQUIRY\"'" in code


def test_hlasm_debt_rules_fire_on_the_comment_stream():
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    sample = "* TODO: WIDEN THE ACCOUNT FIELD\nACCTNO   DC    CL8' '\n"
    comments = prism.split_streams(sample, "hlasm")["comment_stream"]
    assert HLASM_RULES["planned_debt"].search(comments)


# ==============================================================================
# TEST 5: REALISTIC-FORM & BOUNDARY AUDIT (Rules 9/10/15/18)
# ==============================================================================
def test_hlasm_counts_on_the_real_member_are_exact():
    counts = {k: len(list(HLASM_RULES[k].finditer(_REAL_MEMBER))) for k, v in HLASM_RULES.items() if is_pattern(v)}
    assert counts["func_start"] == 2  # ACCTPGM CSECT + SUBRTN RSECT
    assert counts["class_start"] == 1  # WSAREA DSECT
    assert counts["branch"] == 2  # BE + BCT; BALR/BR are structural
    assert counts["io"] == 1  # EXEC CICS READ
    assert counts["high_risk_execution"] == 1  # ABEND
    assert counts["globals"] == 1  # FLAGS DC (WSNAME DS is a DSECT field)
    assert counts["immutability_locks"] == 2  # MAXLEN EQU + SUBRTN RSECT
    assert counts["pointers"] == 1  # =V(SUBRTN)
    # DFHEIENT only: EXEC CICS READ is io's file command, not a bridge --
    # ipc's CICS list is the program-control/channel vocabulary (LINK/XCTL/
    # START/RETURN/CONTAINER), pli's split verbatim.
    assert counts["ipc_rpc_bridges"] == 1
    assert counts["api"] == 2  # both sections; EQU/DC publish nothing


def test_hlasm_operation_field_anchor_rejects_keyword_operands():
    # A keyword operand on a continuation line sits in statement position too
    # (empty name field + column-16 indent); only the operation field's
    # blank/EOL terminator keeps it from reading as a statement. `\b` would
    # happily fire between `WAIT` and `=` -- the exact Rule 9 trap.
    assert not HLASM_RULES["concurrency"].search("               WAIT=YES\n")
    assert not HLASM_RULES["io"].search("               GET=ADDR\n")
    assert HLASM_RULES["concurrency"].search("         WAIT  ECB=DONEECB\n")


def test_hlasm_remarks_after_operands_do_not_fire_rules():
    # Remarks are positional, not delimited: they stay in the code stream, and
    # operation-field anchoring is the only shield (Rule 18).
    line = "         LA    1,PARMLIST GET THE PARM LIST AND OPEN THE DCB\n"
    assert not HLASM_RULES["io"].search(line)
    line2 = "         LR    2,3        WAIT UNTIL THE ECB POSTS\n"
    assert not HLASM_RULES["concurrency"].search(line2)


def test_hlasm_exec_cics_inside_a_quoted_operand_does_not_fire():
    # Owner 2026-11-29/30 reversed gitgalaxy#2535 (strings counted by design): `EXEC` counts only in operation
    # position, so a danger phrase inside a C'...' literal is text, not a command.
    lit = "DECOY    DC    C'EXEC CICS ABEND decoy text'\n"
    assert not HLASM_RULES["high_risk_execution"].search(lit)
    assert not HLASM_RULES["panics_and_aborts"].search(lit)
    stmt = "         EXEC CICS ABEND ABCODE('X')\n"
    assert HLASM_RULES["high_risk_execution"].search(stmt)
    assert HLASM_RULES["panics_and_aborts"].search(stmt), "EXEC CICS ABEND is the #2878 termination dual"


def test_hlasm_abend_dual_is_deliberate():
    stmt = "         ABEND 777,DUMP\n"
    assert HLASM_RULES["high_risk_execution"].search(stmt)
    assert HLASM_RULES["panics_and_aborts"].search(stmt)


def test_hlasm_storage_bit_updates_are_both_state_mutation_and_bitwise():
    # Ruling 2026-12-28 (#12170): a compound bitwise assignment (`flags |= 0x80`) is a bitwise_ops site AND a
    # state_mutation site; the storage forms are exactly that. A register form writes no storage: bitwise_ops alone.
    for op in ("         OI    FLAGS,X'80'", "         XC    WSBAL,WSBAL"):
        assert HLASM_RULES["state_mutation"].search(op) and HLASM_RULES["bitwise_ops"].search(op), op
    for op in ("         XR    6,7", "         OR    6,7"):
        assert HLASM_RULES["bitwise_ops"].search(op) and not HLASM_RULES["state_mutation"].search(op), op


def test_hlasm_unconditional_transfers_are_structural_not_branch():
    for stmt in ("         B     EXIT", "         BR    14", "         BAL   14,SUBR", "         BALR  14,15"):
        assert not HLASM_RULES["branch"].search(stmt), f"unconditional {stmt.strip()!r} is not a decision (#2764)"
        assert HLASM_RULES["structural_boundaries"].search(stmt)


def test_hlasm_freemain_and_close_ownership():
    # Ruling 2026-12-29 (#12170): releasing storage is cleanup's alone, memory_alloc counts requests.
    # CLOSE is cleanup's alone (#2841 C2).
    stmt = "         FREEMAIN RU,LV=4096\n"
    assert not HLASM_RULES["memory_alloc"].search(stmt)
    assert HLASM_RULES["cleanup"].search(stmt)
    close = "         CLOSE (ACCTDCB)\n"
    assert HLASM_RULES["cleanup"].search(close)
    assert not HLASM_RULES["io"].search(close)


def test_hlasm_visibility_export_list_captures_names_only():
    m = HLASM_RULES["_visibility_export_list"].search("         ENTRY ALTENTRY,OTHERENT\n")
    assert m and m.group(1).rstrip() == "ALTENTRY,OTHERENT"
    assert not HLASM_RULES["_visibility_export_list"].search("         ENTRY \n")


def test_hlasm_dependency_capture_extracts_the_member():
    m = HLASM_RULES["_dependency_capture"].search("         COPY  ACCTDSCT\n")
    assert m and m.group(1) == "ACCTDSCT"


def test_hlasm_lowercase_source_still_matches():
    assert HLASM_RULES["func_start"].search("acctpgm  csect")
    assert HLASM_RULES["branch"].search("         be    done")


# ==============================================================================
# TEST 6: `re.M` COMPLETENESS AUDIT (Rule 13)
# ==============================================================================
def test_hlasm_caret_anchored_rules_all_set_multiline_flag():
    for key, pattern in HLASM_RULES.items():
        if pattern is None or not is_pattern(pattern):
            continue
        if "^" in pattern.pattern.replace("[^", ""):
            assert pattern.flags & re.M, f"hlasm {key!r} uses '^' without re.M"
    disc = HLASM["internal_discriminator"]
    assert disc.flags & re.M, "internal_discriminator uses '^' without re.M"


# ==============================================================================
# TEST 7: ReDoS IMMUNITY (Rule 5/14), scaled adversarial payloads
# #2503's issue text names this explicitly: column-aware parsing must not
# ReDoS on long macros. Payloads: an unclosed MACRO prototype of extreme
# length, a long continuation-indent run, a long name-field token, and the
# never-terminating shapes for each bounded quantifier.
# ==============================================================================
_N = 32000


@pytest.mark.parametrize(
    ("signature", "payload"),
    [
        ("args", "         MACRO\n&LAB     ROSMAC " + "&P," * (_N // 3)),  # the long-macro detonation
        ("args", "         MACRO\n" + "A" * _N),
        ("args", " " * 71 + "MACRO" + " " * _N),
        ("branch", "A" * _N),
        ("branch", " " * _N + "B"),
        ("structural_boundaries", ("X" * 63 + " ") * (_N // 64)),
        ("func_start", "A" * _N + " CSECT"),
        ("func_start", "@" + "#" * _N),
        ("class_start", "A" * _N + " DSECT"),
        ("safety", "         ESTAEX" + " " * _N),
        ("high_risk_execution", "         LOAD  EP" + "=" * _N),
        ("io", "         EXEC  SQL" + " " * _N),
        ("io", "         OPEN  " + "(" * _N),
        ("api", "         ENTRY " + "A," * (_N // 2)),
        ("_visibility_export_list", "         ENTRY " + "A," * (_N // 2)),
        ("state_mutation", " " * _N + "OI"),
        ("dead_code", "*A       MVC   " + "A" * _N),
        ("dead_code", "*" + "A" * _N),
        ("doc", "*" * _N + " PURPOSE"),
        ("macros", "&" + "A" * _N),
        ("macros", " " * _N + "SETA"),
        ("pointers", "         DC    " + "0" * _N),
        ("pointers", "=" + "9" * _N + "V("),
        ("memory_alloc", "         STORAGE " + " " * _N),
        ("telemetry", "         WTL" + " " * _N),
        ("thread_sleeps", "         STIMER " + " " * _N + "NOTWAIT"),
        ("sync_locks", "         CS" + "G" * _N),
        ("immutability_locks", "A" * _N + " EQU 1"),
        ("cleanup", "         CLOSE " + " " * _N),
        ("ipc_rpc_bridges", "         LINK  " + "E" * _N),
        ("ownership", "* Author:" + " " * _N),
        ("spec_exposure", "*" + "A" * 199 + "[SPEC-" + "1" * _N),
        ("_dependency_capture", "X COPY " + "A" * _N),
    ],
    ids=lambda v: v if len(v) <= 30 else f"{v[:12].strip()}...x{len(v)}",
)
def test_hlasm_redos_immunity(signature, payload):
    pattern = HLASM_RULES[signature]
    assert_redos_immune(pattern, payload, timeout_sec=3.0)


def test_hlasm_internal_discriminator_redos_immune():
    assert_redos_immune(HLASM["internal_discriminator"], "A" * _N + " CSECT" + "A" * _N, timeout_sec=3.0)


# ==============================================================================
# TEST 8: FUNCTION SLICING through Mode A, DSECT through class_start
# ==============================================================================
def test_hlasm_sections_slice_through_mode_a_as_named_units():
    """hlasm is registered in detector.py's Mode A tuple (the bms/#3077 slot).
    Without it the language falls through to brace slicing -- HLASM has no
    braces -- and no CSECT would ever reach function_data."""
    from gitgalaxy.core.detector import StructuralExtractor

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    streams = prism.split_streams(_REAL_MEMBER, "hlasm")
    functions = StructuralExtractor("hlasm", LANGUAGE_DEFINITIONS).splice(
        streams["code_stream"], streams["comment_stream"]
    )["functions"]
    names = {f["name"] for f in functions}
    assert names == {"ACCTPGM", "SUBRTN"}, f"the named sections are the units; got {names}"


def test_hlasm_is_in_the_mode_a_dispatch_and_named_class_allowlist():
    from gitgalaxy.core import detector

    assert "hlasm" in detector._CLASS_START_NAMED_EXTRACTION_LANGS


def test_hlasm_dsect_is_class_start_not_func_start():
    # The documented deviation from #2503's issue text, #2856-cited: a DSECT
    # is a named storage LAYOUT (record/struct family) with no executable
    # logic. It must extract as a class, never as a function.
    assert HLASM_RULES["class_start"].search("WSAREA   DSECT")
    assert not HLASM_RULES["func_start"].search("WSAREA   DSECT")
    m = HLASM_RULES["class_start"].search("WSAREA   DSECT")
    assert m.group(1) == "WSAREA"


def test_hlasm_calls_out_strict():
    """
    Epic #3264 / #7063: calls_out names the callee of `=V(name)`, the CALL macro and `LINK`/`XCTL EP=`.
    """
    hlasm = LANGUAGE_DEFINITIONS["hlasm"]
    calls_out = hlasm["rules"]["calls_out"]

    # 1. Signature Tests (Positive matches)
    assert calls_out.findall("L 15,=V(PROBEBR)") == ["PROBEBR"]

    # 2. Negative Tests
    assert calls_out.findall("BALR 14,15") == []
    assert calls_out.findall("BR 14") == []
    assert calls_out.findall("OPEN (DCB)") == []

    assert calls_out.groups == 1

    # 3. ReDoS Scale Testing
    payload = "=V(" + ("A" * 10000) + ")"
    assert_redos_immune(calls_out, payload)
    for payload in (
        "         LINK  " + "A," * 5000 + "EP=",
        "         LINKX " + "A," * 5000 + "EP=",
        "         ATTACHX " + "A" * 10000,
        "         LINK  " + "A" * 10000,
        "         CALL  " + "A" * 10000,
        " " * 10000 + "CALL X",
        "N" * 10000 + " CALL",
    ):
        assert_redos_immune(calls_out, payload)


_CALLS_OUT_FORMS = [
    # (source, expected callees)
    ("         CALL  PAYCALC", ["PAYCALC"]),
    ("         CALL  PAYCALC,(PARMS,RESULT),VL", ["PAYCALC"]),
    ("MYLAB    CALL  PAYCALC,MF=(E,PLIST)", ["PAYCALC"]),
    ("         call  paycalc,(parms)", ["paycalc"]),
    ("         CALL  @SUB#1,(P)", ["@SUB#1"]),
    ("         LINK  EP=PAYCALC", ["PAYCALC"]),
    ("         LINK  EP=PAYCALC,PARAM=(PARMS),VL=1", ["PAYCALC"]),
    ("         LINK  PARAM=(A,B),EP=PAYCALC", ["PAYCALC"]),
    ("LNK      LINK  EP=PAYCALC,SF=(E,LIST)", ["PAYCALC"]),
    ("         XCTL  EP=NEXTPGM", ["NEXTPGM"]),
    ("         xctl  ep=nextpgm,param=(x)", ["nextpgm"]),
    ("         XCTL  (2,12),EP=NEXTPGM", ["NEXTPGM"]),
    # all three forms in one member, in source order
    (
        "         L     15,=V(SUBA)\n         CALL  SUBB\n         LINK  EP=SUBC\n         XCTL  EP=SUBD\n",
        ["SUBA", "SUBB", "SUBC", "SUBD"],
    ),
    ("         LOAD  EP=BPX1GLG", ["BPX1GLG"]),
    ("         LOAD  EP=PAYCALC,ERRET=NOLOAD", ["PAYCALC"]),
    ("         LOAD  ERRET=NOLOAD,EP=PAYCALC", ["PAYCALC"]),
    ("LD       load  ep=paycalc", ["paycalc"]),
    ("         ATTACH EP=SUBTASK,ECB=ECB1", ["SUBTASK"]),
    ("         ATTACH ECB=ECB1,EP=SUBTASK", ["SUBTASK"]),
    ("         LOAD  DE=DIRENT", []),
    ("         LOAD  EPLOC=NAMEFLD", []),
    ("         LOAD  (2)", []),
    ("         ATTACH EPLOC=NAMEFLD,ECB=ECB1", []),
    ("         DELETE EP=PAYCALC", []),
    ("         LOADX EP=PAYCALC", []),
    # #7064: the extended (31-bit / AR-mode) forms name their callee like the base forms
    ("         ATTACHX EP=SUBTASK", ["SUBTASK"]),
    ("         ATTACHX ECB=ECB1,EP=SUBTASK", ["SUBTASK"]),
    ("         attachx ep=subtask,ecb=ecb1", ["subtask"]),
    ("         ATTACHX EPLOC=NAMEFLD,ECB=ECB1", []),
    ("         LINKX EP=PAYCALC", ["PAYCALC"]),
    ("         LINKX EP=PAYCALC,PARAM=(PARMS),VL=1", ["PAYCALC"]),
    ("         LINKX PARAM=(A,B),EP=PAYCALC", ["PAYCALC"]),
    ("LNK      linkx ep=paycalc,sf=(e,list)", ["paycalc"]),
    ("         XCTLX EP=NEXTPGM", ["NEXTPGM"]),
    ("         XCTLX (2,12),EP=NEXTPGM", ["NEXTPGM"]),
    ("         xctlx ep=nextpgm,param=(x)", ["nextpgm"]),
    ("         LINKX EPLOC=NAMEFLD", []),
    ("         LINKX DE=DIRENT", []),
    ("         XCTLX (2,12),EPLOC=NAMEFLD", []),
    ("         LINKXX EP=PAYCALC", []),
    ("         XCTLXX EP=NEXTPGM", []),
    ("         LINKY EP=PAYCALC", []),
    ("         DELETEX EP=PAYCALC", []),
    ("* LOAD  EP=PAYCALC", []),
    ("         MVC   WSNAME,=C'LOAD  EP=PAYCALC'", []),
    # --- near-misses that name no literal program ---
    ("         CALL  (15)", []),
    ("         CALL  (15),(PARMS)", []),
    ("         CALL  &TARGET", []),
    ("         CALL  =V(X)", ["X"]),  # the V-constant is still its own form
    ("         LINK  EPLOC=NAMEFLD", []),
    ("         LINK  EPLOC=NAMEFLD,PARAM=(P)", []),
    ("         LINK  SF=L", []),
    ("         LINK  DE=DIRENT", []),
    ("         XCTL  (2,12),EPLOC=NAMEFLD", []),
    ("         LINK  XEP=PAYCALC", []),
    # not an operation field: a remark, a comment line, a keyword operand, a longer mnemonic
    ("* CALL  PAYCALC", []),
    ("         MVC   WSNAME,=C'CALL  PAYCALC'", []),
    ("               CALL=PAYCALC", []),
    ("         CALLX PAYCALC", []),
    ("         BAL   14,PAYCALC", []),
    ("         BASR  14,15", []),
    # macro-level CICS LINK has no EP= operand
    ("         DFHPC TYPE=LINK,PROGRAM=PAYCALC", []),
    ("         EXEC CICS LINK PROGRAM('PAYCALC')", []),
]


@pytest.mark.parametrize(("source", "expected"), _CALLS_OUT_FORMS)
def test_hlasm_calls_out_forms(source, expected):
    """#7063: one case per call form, the whole near-miss class beside it."""
    calls_out = LANGUAGE_DEFINITIONS["hlasm"]["rules"]["calls_out"]
    assert calls_out.findall(source) == expected


def test_hlasm_calls_out_is_not_the_assembly_profile():
    """#7063: the x86/ARM `assembly` profile gains no call edge from the HLASM macro forms."""
    assert (
        LANGUAGE_DEFINITIONS["assembly"]["rules"].get("calls_out")
        != LANGUAGE_DEFINITIONS["hlasm"]["rules"]["calls_out"]
    )


# ==============================================================================
# #7063: LINK / XCTL EPLOC=field through an in-file DC CL8'name' (`_calls_out_file_pass`)
# The `calls_out` regex cannot see the constant (the literal shield blanks it), so a whole-segment pass resolves it.
# Driven through `StructuralExtractor.splice()`, the path a scan takes.
# ==============================================================================


def _eploc_units(code: str) -> dict[str, list[str]]:
    functions = StructuralExtractor("hlasm", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in functions}


def _eploc_calls(code: str, unit: str = "MAIN") -> list[str]:
    return _eploc_units(code)[unit]


def _eploc_program(*lines: str, dc: str = "PGMFLD   DC    CL8'PAYCALC'") -> str:
    return "\n".join(["MAIN     CSECT", *lines, dc, "         END"]) + "\n"


@pytest.mark.parametrize("verb", ["LINK", "XCTL", "link", "xctl", "LINKX", "XCTLX", "linkx"])
def test_eploc_names_the_constant_eploc_program(verb):
    assert _eploc_calls(_eploc_program(f"         {verb}  EPLOC=PGMFLD")) == ["PAYCALC"]


@pytest.mark.parametrize("verb", ["LOAD", "load", "ATTACH", "ATTACHX", "attachx"])
def test_eploc_names_the_constant_for_load_and_attach(verb):
    # #7100: the same field-through-constant form as LINK/XCTL
    assert _eploc_calls(_eploc_program(f"         {verb}  EPLOC=PGMFLD,ECB=ECB1")) == ["PAYCALC"]
    assert _eploc_calls(_eploc_program(f"         {verb}  ERRET=NOLOAD,EPLOC=PGMFLD")) == ["PAYCALC"]


@pytest.mark.parametrize(
    "stmt",
    [
        "         LOAD  DE=PGMFLD",
        "         LOAD  EPLOC=(2)",
        "         ATTACH EPLOC=(2),ECB=ECB1",
        "         LOAD  EPLOC=OTHERFLD",
        "* LOAD  EPLOC=PGMFLD",
        "         MVC   WSNAME,=C'LOAD  EPLOC=PGMFLD'",
    ],
)
def test_load_attach_eploc_negatives(stmt):
    assert _eploc_calls(_eploc_program(stmt)) == []


@pytest.mark.parametrize(
    "operands",
    [
        "EPLOC=PGMFLD,PARAM=(PARMS),VL=1",
        "PARAM=(A,B),EPLOC=PGMFLD",
        "EPLOC=PGMFLD,SF=(E,LIST)",
        "(2,12),EPLOC=PGMFLD",
        "eploc=pgmfld",
    ],
)
def test_eploc_among_other_operands(operands):
    assert _eploc_calls(_eploc_program(f"         LINK  {operands}")) == ["PAYCALC"]


@pytest.mark.parametrize(
    ("dc", "expected"),
    [
        ("PGMFLD   DC    CL8'PAYCALC'", ["PAYCALC"]),
        ("PGMFLD   DC    CL8'A'", ["A"]),
        ("PGMFLD   DC    CL8'@SUB#1'", ["@SUB#1"]),
        ("PGMFLD   DC    C'PAYCALC '", ["PAYCALC"]),
        ("PGMFLD   DC    CL8'PAYCALC '", ["PAYCALC"]),
        ("pgmfld   dc    cl8'paycalc'", ["paycalc"]),
        # not an 8-byte program name
        ("PGMFLD   DC    CL8' '", []),
        ("PGMFLD   DC    CL8'PAY CALC'", []),
        ("PGMFLD   DC    CL8'1ABC'", []),
        ("PGMFLD   DC    C'PAYCALC'", []),
        ("PGMFLD   DC    CL5'PAYCALC'", []),
        ("PGMFLD   DC    CL8'PAY''CAL'", []),
        ("PGMFLD   DC    A(PAYCALC)", []),
        ("PGMFLD   DS    CL8", []),
        ("         DC    CL8'PAYCALC'", []),
    ],
)
def test_the_constant_forms(dc, expected):
    assert _eploc_calls(_eploc_program("         LINK  EPLOC=PGMFLD", dc=dc)) == expected


def test_the_constant_may_come_before_the_use_or_in_another_csect():
    before = "PGMFLD   DC    CL8'PAYCALC'\nMAIN     CSECT\n         LINK  EPLOC=PGMFLD\n         END\n"
    assert _eploc_calls(before) == ["PAYCALC"]
    split = "MAIN     CSECT\n         XCTL  EPLOC=PGMFLD\nDATA     CSECT\nPGMFLD   DC    CL8'NEXTPGM'\n         END\n"
    units = _eploc_units(split)
    assert units["MAIN"] == ["NEXTPGM"] and units["DATA"] == []


def test_a_field_defined_twice_is_ambiguous_unless_the_names_agree():
    clash = _eploc_program("         LINK  EPLOC=PGMFLD", dc="PGMFLD   DC    CL8'ONE'\nPGMFLD   DC    CL8'TWO'")
    assert _eploc_calls(clash) == []
    same = _eploc_program("         LINK  EPLOC=PGMFLD", dc="PGMFLD   DC    CL8'ONE'\nPGMFLD   DC    CL8'ONE'")
    assert _eploc_calls(same) == ["ONE"]
    # character constants are case-sensitive: `one` is another name than `ONE`
    case = _eploc_program("         LINK  EPLOC=PGMFLD", dc="PGMFLD   DC    CL8'ONE'\nPGMFLD   DC    CL8'one'")
    assert _eploc_calls(case) == []


@pytest.mark.parametrize(
    "line",
    [
        "         LINK  EPLOC=(2)",
        "         LINK  EPLOC=NOFIELD",
        "         LINK  EPLOC=PGMFLDX",
        "         LINK  EP=",
        "         LINK  XEPLOC=PGMFLD",
        "* LINK EPLOC=PGMFLD",
        "         MVC   WSNAME,=C'LINK EPLOC=PGMFLD'",
        "         LINK  SF=L",
        "         DFHPC TYPE=LINK,PROGRAM=PAYCALC",
    ],
)
def test_near_misses_add_no_edge(line):
    assert _eploc_calls(_eploc_program(line)) == []


def test_eploc_keeps_the_other_forms_and_adds_no_duplicate():
    code = _eploc_program(
        "         L     15,=V(SUBA)",
        "         LINK  EP=PAYCALC",
        "         LINK  EPLOC=PGMFLD",
        "         XCTL  EPLOC=PGMFLD",
    )
    assert _eploc_calls(code) == ["SUBA", "PAYCALC"]


def test_the_edge_belongs_to_the_unit_that_links():
    code = "ONE      CSECT\n         LINK  EPLOC=F\nTWO      CSECT\n         BR    14\nF        DC    CL8'PGMX'\n         END\n"
    units = _eploc_units(code)
    assert units["ONE"] == ["PGMX"] and units["TWO"] == []


def test_a_language_without_the_pass_is_unchanged():
    assert "_calls_out_file_pass" not in LANGUAGE_DEFINITIONS["assembly"]["rules"]


@pytest.mark.parametrize(
    "payload",
    [
        "MAIN     CSECT\n         LINK  " + "A," * 5000 + "EPLOC=X\n",
        "MAIN     CSECT\n         LINK  " + "A" * 10000 + "\n",
        "MAIN     CSECT\n" + "X" * 10000 + "  DC  CL8'" + "A" * 8 + "'\n",
        "MAIN     CSECT\n" + "F        DC    CL8'ABCDEFGH'\n" * 2000 + "         LINK  EPLOC=F\n",
        "MAIN     CSECT\n" + "         LINK  EPLOC=" + "N" * 10000 + "\n",
    ],
)
def test_eploc_scan_is_redos_immune(payload):
    assert_cpu_below(lambda: _eploc_units(payload), 5.0, what="EPLOC scan")


_NASM_DIRECTIVE_LINES = [
    "%macro  proc 1",
    "%define BUF 16",
    "%include 'inc.mac'",
    "%ifdef DEBUG",
    "%assign n 1",
    "%rep 3",
    "%1:",
]


@pytest.mark.parametrize("path", ["macros/nasm.mac", "dos/NASM.MAC", "std/macros.Mac"])
@pytest.mark.parametrize("line", _NASM_DIRECTIVE_LINES)
@pytest.mark.parametrize("case", [str.lower, str.upper])
def test_nasm_mac_files_route_to_no_mainframe_language(path, line, case):
    # #7064: NASM `%` directives matched easytrieve's `%name` macro-call branch.
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    text = "; nasm\n" + case(line) + "\n  push ebp\n"
    assert detector.focus(path, text)[0] not in {"hlasm", "easytrieve"}


_FOREIGN_MAC_BODIES = {
    "troff-de": ".de AB\n.ie \\n(.$ .nr x 1\n.el .nr x 0\n.sp\n..\n.TH FOO 1\n.SH NAME\nfoo \\- bar\n",
    "troff-nr": '.\\" macro file\n.de PP\n.sp .5v\n.ne 2\n..\n.nr PS 10\n.ds CH foo\n',
    "dsp": "{ DSP macros }\n#define FOO 1\nmacro_loop: MOV R0, R1\n  ADD R1, R2\n",
    "masm": "MYMAC MACRO a,b\n  mov ax,a\n  mov bx,b\n  ENDM\n",
}


@pytest.mark.parametrize("path", ["lib/foreign.mac", "DOS/FOREIGN.MAC"])
@pytest.mark.parametrize("body", list(_FOREIGN_MAC_BODIES.values()), ids=list(_FOREIGN_MAC_BODIES))
def test_foreign_mac_files_are_not_claimed_by_easytrieve_hlasm_or_plaintext(path, body):
    # #7100: NASM / troff `.mac` landed in easytrieve and DSP `.mac` in plaintext; MASM and DSP have no owner.
    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    assert detector.focus(path, body)[0] not in {"hlasm", "easytrieve", "plaintext"}


# #7064: debt markers count on a full-line comment only; operand text is not debt.
_DEBT_COMMENTS = [
    ("planned_debt", "* TODO: widen the field\n"),
    ("planned_debt", "*  todo widen\n"),
    ("planned_debt", ".* TODO macro comment\n"),
    ("fragile_debt", "* HACK: self-modifying length byte\n"),
    ("fragile_debt", "* fixme later\n"),
    ("fragile_debt", ".* XXX revisit\n"),
    ("fragile_debt", "*XXX\n"),
]
_DEBT_OPERANDS = [
    "MSG      DC    CL20'RETURN CODE xxx'\n",
    "T1       DS    CL3'xxx'\n",
    "         LR    1,1          MESSAGE xxx\n",
    "         LOAD  EP=BPX1GLG   STUB LOADER\n",
    "         LR    1,1          TODO later\n",
    "LABEL    DS    0H\n",
]


@pytest.mark.parametrize(("key", "text"), _DEBT_COMMENTS)
def test_hlasm_debt_fires_on_a_full_line_comment(key, text):
    other = "fragile_debt" if key == "planned_debt" else "planned_debt"
    assert len(HLASM_RULES[key].findall(text + text)) == 2
    assert not HLASM_RULES[other].search(text)


@pytest.mark.parametrize("text", _DEBT_OPERANDS)
def test_hlasm_debt_ignores_operand_text(text):
    assert not HLASM_RULES["planned_debt"].search(text)
    assert not HLASM_RULES["fragile_debt"].search(text)


_IMS_DBD_MEMBER = (
    "* KEEP DATABASE\n"
    "         DBD    NAME=HKEPDB,ACCESS=(HDAM,VSAM)\n"
    "         SEGM   NAME=KEEP,BYTES=40\n"
    "         DBDGEN\n"
    "         FINISH\n"
    "         END\n"
)
_IMS_PSB_MEMBER = (
    "         PCB    TYPE=DB,DBDNAME=HKEPDB,PROCOPT=G,KEYLEN=16\n"
    "         SENSEG NAME=KEEP\n"
    "         PSBGEN PSBNAME=HKEPPSB,LANG=COBOL\n"
    "         END\n"
)


@pytest.mark.parametrize("member", [_IMS_DBD_MEMBER, _IMS_PSB_MEMBER, _IMS_PSB_MEMBER.replace("PSBGEN", "psbgen")])
def test_an_ims_generation_member_named_asm_resolves_to_hlasm(member):
    # #7065 (HKEP): a DBD / PSB source has no CSECT or USING; PSBGEN / DBDGEN alone prove it is HLASM.
    lang, _conf, _family = LanguageDetector(LANGUAGE_DEFINITIONS, {}).focus("asm/HKEPPSB.asm", member)
    assert lang == "hlasm", f"an IMS generation member named .asm must resolve to hlasm (got {lang!r})"


@pytest.mark.parametrize(
    "text",
    [
        "* PSBGEN is only named in this comment\n",
        "section .text\n; DBDGEN\nglobal _start\n_start:\n    mov eax, 1\n",
        "section .data\nmsg db 'PSBGEN here', 0\n",
    ],
)
def test_psbgen_outside_the_operation_field_is_not_hlasm_evidence(text):
    assert not HLASM["internal_discriminator"].search(text)


def test_hlasm_debt_marker_must_be_on_the_comment_line():
    # the marker on the next statement, or a `*` that is not in column 1
    assert not HLASM_RULES["fragile_debt"].search("* note\nX DC CL3'xxx'\n")
    assert not HLASM_RULES["fragile_debt"].search("   * HACK\n")


# #9422: the remarks field (after the first blank outside quotes) is a comment for every EXEC rule, not just
# ssr_boundaries. Owner 2026-11-29/30 (#2535 reversed): a quoted operand does not count either.
_EXEC_REMARK_RULES = {
    "events": "EXEC CICS SIGNAL EVENT(E1)",
    "listeners": "EXEC CICS RECEIVE INTO(X)",
    "serialization_parsing": "EXEC CICS TRANSFORM DATATOXML",
    "ui_framework": "EXEC CICS SEND MAP('M')",
    "memory_alloc": "EXEC CICS GETMAIN SET(P)",
}


@pytest.mark.parametrize(("rule", "stmt"), sorted(_EXEC_REMARK_RULES.items()))
def test_hlasm_exec_rule_counts_in_operation_not_in_remarks(rule: str, stmt: str):
    pat = LANGUAGE_DEFINITIONS["hlasm"]["rules"][rule]
    assert len(pat.findall(f"         {stmt}\n")) == 1
    assert len(pat.findall(f"         LR    R1,R2      {stmt}\n")) == 0
    assert len(pat.findall(f"         WTO   'a b'   {stmt}\n")) == 0
    assert len(pat.findall(f"         MVC   OUT,=C'{stmt}'\n")) == 0
