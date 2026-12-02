"""Epic #9972: AGC shapes found by the Apollo-11 hand-read (read 1), each pinned on lines from the real listings.

#9963 gate, #9964 program scope, #9965 label syntax, #9966 opcode set, #9967 routine ends,
#9968 TC capture, #9969 interpretive calls, #9970 dispatch-helper targets, #9971 (transfers part).
"""

import pytest

from gitgalaxy.core.aperture import ApertureFilter
from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS, agc_syntax


def _units(code: str) -> dict[str, dict]:
    functions = StructuralExtractor("agc_assembly", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}


# --- #9963: the monotony gate measured the comment header -------------------------------------------


def test_a_long_agc_listing_with_a_comment_header_is_kept(tmp_path):
    engine = ApertureFilter(
        root_dir=tmp_path, language_definitions=LANGUAGE_DEFINITIONS, aperture_config=APERTURE_CONFIG
    )
    header = "".join(f"# Page {i}  THE PINBALL GAME  -- BUTTONS AND LIGHTS\n" for i in range(480))
    body = "".join(f"LBL{i}\t\tCAF\tZERO\n\t\tTC\tNEXT{i}\n" for i in range(1000))
    path = tmp_path / "PINBALL_GAME_BUTTONS_AND_LIGHTS.agc"
    content = header + body
    path.write_text(content, encoding="utf-8")
    assert engine.is_in_scope(path, content=content)["is_in_scope"] is True


# --- #9965 / #9966: which labels start a routine ---------------------------------------------------


@pytest.mark.parametrize(
    "line, name",
    [
        ("M/SOUT\t\tTC\tBANKCALL", "M/SOUT"),  # Comanche PINBALL :1571
        ("CRS61.1\t\tSTQ\tCALL", "CRS61.1"),  # Comanche P20-P25 :1517
        ("R61C+L01\tCAF\tTRACKBIT", "R61C+L01"),  # Luminary P20-P25
        ("CM/DAPON\tCA\tEBAOG", "CM/DAPON"),  # Comanche CM_ENTRY_DIGITAL_AUTOPILOT :167
        ("B*RNB*B*\tEXTEND", "B*RNB*B*"),  # Luminary BURN_BABY_BURN :169
        ("SETINTG\t\tSTQ\tCALL", "SETINTG"),  # interpretive entry, Comanche P20-P25 :1185
        ("SLEFT5\t\tDOUBLE", "SLEFT5"),  # Comanche PINBALL :3406
        ("RATEAVG\t\tCOM", "RATEAVG"),  # CM_ENTRY_DIGITAL_AUTOPILOT :150
        ("P20LEMC1\tCAE\tRADMODES", "P20LEMC1"),  # Luminary P20-P25 :393
        ("KEPLERN\t\tSETPD\tBOV", "KEPLERN"),  # interpretive pair, CONIC_SUBROUTINES
        ("-1CHK\t\tCCS\tA", "-1CHK"),  # AGC_BLOCK_TWO_SELF-CHECK :184
    ],
)
def test_real_agc_entries_start_a_routine(line, name):
    assert name in _units(line + "\n\t\tTC\tQ\n")


@pytest.mark.parametrize(
    "line",
    [
        "-1\t\tLXCH\tLOC",  # a column-1 location offset (EXECUTIVE :209), not a label
        "+2\t\tTC\tPOODOO1",
        "ERASCON1\tOCTAL\t00061",  # data, not code
        "TSKOVCDR\tGENADR\tTASKOVER",
    ],
)
def test_offsets_and_data_do_not_start_a_routine(line):
    pattern = LANGUAGE_DEFINITIONS["agc_assembly"]["rules"]["func_start"]
    assert pattern.search(line) is None


def test_a_leading_minus_is_kept_in_the_name():
    assert set(_units("-1CHK\t\tCCS\tA\n\t\tTC\tQ\n")) == {"-1CHK"}


# --- #9967: where a routine ends --------------------------------------------------------------------


def test_exit_leaves_interpretive_mode_without_ending_the_routine():
    # Comanche P20-P25 PROG20 :139-141: EXIT, then the R22 job is started in basic code.
    code = "PROG20\t\tTC\tINTPRET\n\t\tCALL\n\t\t\tSETINTG\n\t\tEXIT\n\t\tTC\tFINDVAC\n\t\t2CADR\tR22\n\n\t\tTC\tENDOFJOB\n"
    unit = _units(code)["PROG20"]
    assert unit["loc"] == 8
    assert {"SETINTG", "FINDVAC", "R22", "ENDOFJOB"} <= set(unit["calls_out_to"])


def test_code_after_an_early_return_stays_in_the_routine():
    # Comanche PINBALL FIXRANGE :1399-1408: `TC Q` on one path, a CCS skip continues on another.
    code = "FIXRANGE\tCCS\tA\n\t\tTC\tQ\n\t\tTC\tQ\n\t\tINDEX\tQ\n\t\tTC\t1\n"
    assert _units(code)["FIXRANGE"]["loc"] == 5


@pytest.mark.parametrize("name", ["RESUME", "GOBACK", "EXIT"])
def test_a_label_named_like_a_return_does_not_end_itself(name):
    assert _units(f"{name}\t\tDXCH\tARUPT\n\t\tCA\tBBANK\n\t\tTC\tQ\n")[name]["loc"] == 3


def test_trailing_tables_are_not_part_of_the_routine():
    # PINBALL_NOUN_TABLES GTSFIN :179-183, then the noun tables.
    code = "GTSFIN\t\tTS\tSFTEMP1\n\t\tTCF\tSFCOM\n\nNNADTAB\t\tOCT\t00000\n\t\tOCT\t40000\n\t\t2DEC\t1.0\n"
    assert _units(code)["GTSFIN"]["loc"] == 2


def test_a_dispatch_constant_ending_a_routine_stays_with_its_call():
    unit = _units("GOP40\t\tTC\tBANKCALL\n\t\tCADR\tP40AUTO\n")["GOP40"]
    assert unit["loc"] == 2
    assert "P40AUTO" in unit["calls_out_to"]


# --- #9968: TC operands -----------------------------------------------------------------------------


def test_tc_reads_the_whole_label_and_skips_registers():
    code = (
        "CALLER\t\tTC\t2PHSCHNG\n\t\tTC\t-1CHK\n\t\tTC\tP34/P74A\n\t\tTC\tCD*TR*GS\n"
        "\t\tTC\tL\n\t\tTC\tA\n\t\tTC\tQ\n\t\tTC\t+2\n"
    )
    assert _units(code)["CALLER"]["calls_out_to"] == ["2PHSCHNG", "-1CHK", "P34/P74A", "CD*TR*GS"]


def test_an_offset_field_after_a_blank_is_not_the_operation():
    # Luminary WAITLIST :562
    assert agc_syntax.scan_calls(" +2\t\tTC\tPOODOO1\n") == ["POODOO1"]


# --- #9969: interpretive calls ----------------------------------------------------------------------


def test_interpretive_call_targets_on_the_next_operand_line():
    # Comanche P20-P25 :115-118 and :664-668
    code = "\t\tRTB\n\t\t\tLOADTIME\n\t\tSTCALL\tMARKTIME\n\t\t\tSETINTG\n\t\tCALL\n\t\t\tCRS61.1\n\t\tEXIT\n"
    assert agc_syntax.scan_calls(code) == ["LOADTIME", "SETINTG", "CRS61.1"]


def test_paired_operations_consume_their_operands_in_order():
    # CONIC_SUBROUTINES: SETPD's operand, then BOV's target; SR1 has none, BOFF takes a flag then a target.
    code = "\t\tSETPD\tBOV\n\t\t\t0\n\t\t\t+1\n\t\tSR1\tBOFF\n\t\t\tORDERSW\n\t\t\tSGNCHECK\n\t\tBPL\tDLOAD\n\t\t\t1REV\n\t\t\t-50SC\n"
    calls, transfers = agc_syntax.scan_control_flow(code)
    assert calls == []
    assert transfers == ["SGNCHECK", "1REV"]


# --- #9970: the real target of a dispatch helper ----------------------------------------------------


def test_dispatch_helpers_name_their_target_in_the_next_constant():
    code = (
        "\t\tTC\tBANKCALL\n\t\tCADR\tP40AUTO\n"
        "\t\tTC\tWAITLIST\n\t\tEBANK=\tDT\n\t\t2CADR\tNBDONLY\n"
        "\t\tTC\tPOSTJUMP\n\t\tCADR\tADVAN\n"
        "\t\tTC\tPHASCHNG\n\t\tOCT\t00035\n"
    )
    assert agc_syntax.scan_calls(code) == [
        "BANKCALL",
        "P40AUTO",
        "WAITLIST",
        "NBDONLY",
        "POSTJUMP",
        "ADVAN",
        "PHASCHNG",
    ]


# --- #9971 (transfers): TCF and branches reach a routine without calling it --------------------------


def test_tcf_and_branches_are_transfers():
    code = "EJSCAN\t\tCCS\tPRIORITY\n\t\tTCF\tEJ2\n\t\tBZF\tNOVAC3\n\t\tBZMF\tEJSCAN\n"
    unit = _units(code)["EJSCAN"]
    assert {"EJ2", "NOVAC3"} <= set(unit.get("transfers_to") or [])
    assert "EJ2" not in unit["calls_out_to"]


# --- #9964: each program directory is its own namespace ---------------------------------------------


def _file(path: str, code: str) -> dict:
    functions = StructuralExtractor("agc_assembly", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {"path": path, "lang_id": "agc_assembly", "functions": functions, "classes": []}


def test_calls_resolve_inside_their_own_program_only():
    files = [
        _file("Comanche055/PINBALL.agc", "FALTON\t\tCA\tBIT7\n\t\tTC\tQ\n"),
        _file("Comanche055/EXTENDED_VERBS.agc", "GOPIN\t\tTC\tFALTON\n"),
        _file("Luminary099/PINBALL.agc", "FALTON\t\tCA\tBIT7\n\t\tTC\tQ\n"),
        _file("Luminary099/EXTENDED_VERBS.agc", "GOPIN\t\tTC\tFALTON\n"),
        _file("Luminary099/ONLY_HERE.agc", "LONER\t\tTC\tCMONLY\n"),
        _file("Comanche055/CM.agc", "CMONLY\t\tTC\tQ\n"),
    ]
    rows = resolve_calls(files)[0]
    by_caller = {(r["src_path"], r["callee"]): r for r in rows}
    for prog in ("Comanche055", "Luminary099"):
        row = by_caller[(f"{prog}/EXTENDED_VERBS.agc", "FALTON")]
        assert row["dst_path"] == f"{prog}/PINBALL.agc"
        assert row["resolution"] in ("scoped", "unique")
    loner = by_caller.get(("Luminary099/ONLY_HERE.agc", "CMONLY"))
    assert loner is None or loner.get("dst_path") is None


# --- blind batch 2: operand counts the interpretive queue got wrong ---------------------------------


def test_ssp_takes_an_address_and_a_value():
    # Comanche CONIC_SUBROUTINES PARAM :1150-1153
    code = "\t\tSSP\tCALL\n\t\t\tGEOMSGN\n\t\t\t37777\n\t\t\tGEOM\n"
    assert agc_syntax.scan_calls(code) == ["GEOM"]


def test_stq_pairs_and_takes_its_operand_on_the_next_line():
    # Comanche CONIC_SUBROUTINES PARAM :1145-1147 and P20-P25 CRS61.1
    assert agc_syntax.scan_control_flow("PARAM\t\tSTQ\tCLEAR\n\t\t\tRTNPRM\n\t\t\tNORMSW\n") == ([], [])
    assert agc_syntax.scan_calls("CRS61.1\t\tSTQ\tCALL\n\t\t\tQMIN\n\t\t\tINTSTALL\n") == ["INTSTALL"]


# --- #9971 (owner ruling 2026-12-02, option B): only called or address-named labels are routines -----


def test_program_entries_are_calls_addresses_headers_and_jumps_from_other_files():
    texts = [
        "# PROGRAM NAME: IMUMON\nIMUMON\t\tCA\tIMODES30\nLOOP\t\tTCF\tLOOP\n\t\tTC\tNOVAC\n\t\t2CADR\tJOBX\n\t\tTCF\tT4RUPTA\n",
        "T4RUPTA\t\tCA\tZERO\n\t\tTC\tQ\nJOBX\t\tCA\tONE\nNEVER\t\tCA\tTWO\n\t\tCADR\tTASKY\nALIASD\t=\tJOBX\n",
    ]
    entries = agc_syntax.program_entries(texts)
    assert {"IMUMON", "NOVAC", "JOBX", "T4RUPTA", "TASKY"} <= entries
    assert "LOOP" not in entries and "NEVER" not in entries


def test_jump_only_labels_stay_inside_their_routine(monkeypatch):
    from gitgalaxy.core import detector

    monkeypatch.setattr(detector, "_AGC_PROGRAM_ENTRIES", {"Comanche055": frozenset({"EJSCAN"})})
    ext = StructuralExtractor("agc_assembly", LANGUAGE_DEFINITIONS)
    ext.agc_source_dir = "Comanche055"
    funcs = ext.splice("EJSCAN\t\tCCS\tPRIORITY\n\t\tTCF\tEJ2\nEJ2\t\tCCS\tPRIORITY\n\t\tTCF\tEJSCAN\n", "")[
        "functions"
    ]
    assert [f["name"] for f in funcs] == ["EJSCAN"]
    assert funcs[0]["loc"] == 4


def test_a_constant_word_fills_an_operand_slot():
    # Luminary THE_LUNAR_LANDING ASTNRET :212-216: SSP's value is a FCADR word, then RTB's target
    code = "ASTNRET\t\tTC\tINTPRET\n\t\tSSP\tRTB\n\t\t\tQMAJ\n\t\tFCADR\tP63SPOT2\n\t\t\tR51P63\n"
    assert agc_syntax.scan_calls(code) == ["INTPRET", "R51P63"]


def test_an_apostrophe_is_a_label_character():
    # Luminary LUNAR_LANDING_GUIDANCE_EQUATIONS :1174
    assert agc_syntax.scan_transfers("\t\tTCF\tCOUNT'EM\n") == ["COUNT'EM"]
    assert "COUNT'EM" in _units("COUNT'EM\tCAF\tBIT13\n\t\tTC\tQ\n")


@pytest.mark.parametrize("name", ["S40.2,3", "R10,R11", "STORE,1", "BOV(B)", "X(T2)PRE"])
def test_commas_and_parentheses_are_label_characters(name):
    # Comanche P40-P47 :70 `CALL / S40.2,3`; Luminary SERVICER `2CADR R10,R11`; INTERPRETER `TC STORE,1`, `TCF BOV(B)`
    assert name in _units(f"{name}\t\tCA\tZERO\n\t\tTC\tQ\n")
    assert agc_syntax.scan_calls(f"\t\tTC\t{name}\n") == [name]


def test_an_index_register_suffix_is_not_part_of_an_interpretive_target():
    calls, transfers = agc_syntax.scan_control_flow("\t\tCALL\n\t\t\tS40.2,3\n\t\tGOTO\n\t\t\tJUMPTAB,1\n")
    assert calls == ["S40.2,3"]
    assert transfers == ["JUMPTAB"]


def test_labels_named_by_an_indexed_jump_table_are_entries():
    # Luminary INTERPRETER: `INDEX CYR` / `TCF INDJUMP`, then the opcode table of TCF words
    texts = [
        (
            "DISPATCH\tINDEX\tCYR\n\t\tTCF\tINDJUMP\nINDJUMP\t\tTCF\tLOAD\n\t\tTCF\tVLOAD\n\t\tTCF\tSTORE\n"
            "\t\tOCT\t00000\nLOAD\t\tCA\tZERO\nVLOAD\t\tCA\tONE\nSTORE\t\tCA\tTWO\nNEVER\t\tTCF\tLOAD\n"
        ),
        # a plain `TCF X` / `TC Y` pair that no indexed jump enters is not a table
        "PLAIN\t\tTCF\tAWAY\n\t\tTC\tELSEWHERE\nAWAY\t\tCA\tZERO\n",
    ]
    entries = agc_syntax.program_entries(texts)
    assert {"LOAD", "VLOAD", "STORE"} <= entries
    # the interpreter's own form: the INDEX turns a raw `7 INDJUMP -1` word into `TCF INDJUMP + op` (:132-133)
    raw = ["ITR15\t\tINDEX\tCYR\n\t\t7\tINDJUMP -1\nINDJUMP\t\tTCF\tVLOAD\n\t\tTCF\tTAD\nVLOAD\t\tCA\tZERO\n"]
    assert {"VLOAD", "TAD"} <= agc_syntax.program_entries(raw)
    assert "AWAY" not in entries and "NEVER" not in entries


def test_a_jump_through_a_two_word_constant_is_a_call():
    # Comanche PINBALL TESTNN :865-867 with LODNNLOC :905
    code = "TESTNN\t\tEXTEND\n\t\tDCA\tLODNNLOC\n\t\tDXCH\tZ\n\t\tINDEX\tMIXBR\nLODNNLOC\t2CADR\tLODNNTAB\n"
    agc_syntax.select_program(None, code)
    try:
        assert agc_syntax.scan_calls(code) == ["LODNNTAB"]
        # a DXCH Z after anything but a DCA of a known constant is a return through a saved address
        assert agc_syntax.scan_calls("\t\tDXCH\tBUF2\n\t\tDXCH\tZ\n") == []
    finally:
        agc_syntax.set_program_constants({})


def test_a_label_on_a_numbered_shift_starts_a_routine():
    # Comanche REENTRY_CONTROL :831, called by `CALL / DHOOKYQ7` at :609-611
    assert "DHOOKYQ7" in _units("DHOOKYQ7\tSR1\tDDV\n\t\t\tFACT1\n\t\tRVQ\n")


def test_an_address_stored_by_ssp_is_an_entry():
    # Comanche REENTRY_CONTROL :111-115: phase addresses stored for `GOTO GOTOADDR`
    texts = [
        "\t\tSSP\tSSP\n\t\t\tGOTOADDR\n\t\t\tINITROLL\n\t\t\tPOSEXIT\n\t\t\tSCALEPOP\n"
        # the label below the stores is STARTEN1; INITROLL is 284 lines on (a return point would come next)
        "STARTEN1\tTC\tQ\nINITROLL\tDLOAD\tX\nSCALEPOP\tDLOAD\tY\n"
    ]
    assert {"INITROLL", "SCALEPOP"} <= agc_syntax.program_entries(texts)
    assert "GOTOADDR" not in agc_syntax.program_entries(texts)


def test_an_operand_named_like_a_machine_opcode_is_still_an_operand():
    # Comanche P37_P70 :1468-1470: DSU's operand is the erasable DV, then BMN's target
    assert agc_syntax.scan_transfers("\t\tDSU\tBMN\n\t\t\tDV\n\t\t\tV2T155\n") == ["V2T155"]


def test_ita_starts_a_routine_and_takes_one_operand():
    # Comanche IMU_CALIBRATION_AND_ALIGNMENT EARTHR :338-340, called by `CALL / EARTHR` at :365-366
    assert "EARTHR" in _units("EARTHR\t\tITA\tRTB\n\t\t\tS2\n\t\t\tLOADTIME\n\t\tRVQ\n")
    assert agc_syntax.scan_calls("EARTHR\t\tITA\tRTB\n\t\t\tS2\n\t\t\tLOADTIME\n") == ["LOADTIME"]


def test_computed_goto_takes_an_index_then_its_table():
    # Luminary ORBITAL_INTEGRATION :489-492
    assert agc_syntax.scan_transfers("\t\tDMP\tCGOTO\n\t\t\t-1/12\n\t\t\tMPAC\n\t\t\tDIFEQTAB\n") == ["DIFEQTAB"]


def test_supdxchz_is_dxch_z_with_superbank_switching():
    # Luminary EXTENDED_VERBS :950-954 (call); P20-P25 :4413-4414 (one-way jump)
    code = "\t\tDCA\tV82CON\n\t\tTC\tSUPDXCHZ\nV82CON\t\t2CADR\tV82CALL\n"
    jump = "\t\tDCA\tV82CON\n\t\tTCF\tSUPDXCHZ\n"
    agc_syntax.select_program(None, code)
    try:
        assert "V82CALL" in agc_syntax.scan_calls(code)
        assert "V82CALL" in agc_syntax.scan_transfers(jump)
    finally:
        agc_syntax.set_program_constants({})


def test_a_label_may_contain_an_ampersand():
    # Luminary FINDCDUW--GUIDAP_INTERFACE :560 `BZMF TSL&TCQ`, :611 `TCF 1TO2&TCQ`
    assert agc_syntax.scan_transfers("\t\tBZMF\tTSL&TCQ\n\t\tTCF\t1TO2&TCQ\n") == ["TSL&TCQ", "1TO2&TCQ"]
    assert "TSL&TCQ" in _units("X\t\tTC\tTSL&TCQ\nTSL&TCQ\t\tTS\tA\n\t\tTC\tQ\n")


def test_a_bare_equals_label_names_the_instruction_after_it():
    # Comanche UPDATE_PROGRAM :480-482, called by `TC UPOUT +1`
    code = "UPOUT\t\tEQUALS\n\t\tTC\tINTWAKEU\n\t+1\tCAE\tUPOLDMOD\n\t\tTC\tQ\n"
    assert "UPOUT" in _units(code)
    # ... but not when the next word is data (DOWNLINK_LISTS `CMPOWEDL EQUALS` / `DNPTR ...`)
    assert "CMPOWEDL" not in _units("CMPOWEDL\tEQUALS\n\t\tDNPTR\tCMPOWE07\n")


def test_remadr_names_an_entry():
    # Luminary EXTENDED_VERBS :1185 `LDNDUMPI REMADR DNDUMPI`; DNDUMPI is DOWN_TELEMETRY_PROGRAM :393
    texts = ["LDNDUMPI\tREMADR\tDNDUMPI\n", "DNDUMPI\t\tCA\tZERO\n\t\tTS\tDUMPLOC\n"]
    assert "DNDUMPI" in agc_syntax.program_entries(texts)


def test_an_offset_before_an_address_constant_is_the_label_field():
    # Comanche TVCRESTARTS :248-250: restart-point table, entries at offsets of TVCEXADR
    texts = [
        "TVCEXADR\tOCT\t37772\n\t+1\tGENADR\tEXECCOPY +1\n\t+2\tGENADR\t1SHOTCHK\n",
        "EXECCOPY\tINCR\tTVCEXPHS\n1SHOTCHK\tCAE\tCNTR\n",
    ]
    assert {"EXECCOPY", "1SHOTCHK"} <= agc_syntax.program_entries(texts)


def test_usprcadr_calls_the_interpretive_routine_in_the_next_constant():
    # Luminary POWERED_FLIGHT_SUBROUTINES :94-109: `TC USPRCADR` / `CADR COSINE` runs COSINE and returns to L+2
    code = "\t\tTC\tUSPRCADR\n\t\tCADR\tCDULOGIC\n\t\tTC\tUSPRCADR\n\t\tCADR\tSINE \t+1\n"
    assert agc_syntax.scan_calls(code) == ["USPRCADR", "CDULOGIC", "USPRCADR", "SINE"]


def test_an_apostrophe_pair_across_code_and_comment_is_not_a_string():
    # Luminary LUNAR_LANDING_GUIDANCE_EQUATIONS :1164-1165: `TCF COUNT'EM  # Y: COUNT 'EM, ...`; AGC has no strings
    code = "REDESMON\tEXTEND\n\t\tCCS\tL\n\t\tTCF\tCOUNT'EM\t#\tY: \tCOUNT 'EM, RESET RUPT\n\t\tTCF\tPREMON1\n"
    assert _units(code)["REDESMON"]["transfers_to"] == ["COUNT'EM", "PREMON1"]


# --- owner ruling 2026-12-02: code no routine owns is a synthetic per-file unit ---------------------------------------


def test_interrupt_vectors_are_a_synthetic_unit_named_after_the_file():
    # Comanche INTERRUPT_LEAD_INS :36-49: unlabelled words at the vector addresses, then the BBCON data
    code = (
        "\t\tSETLOC\t4000\n\n\t\tINHINT\n\t\tCAF\tGOBB\n\t\tXCH\tBBANK\n\t\tTCF\tGOPROG\n\n"
        "\t\tDXCH\tARUPT\n\t\tCS\tTIME5\n\t\tAD\t.5SEC\n\t\tTCF\tT5RUPT\n\nGOBB\t\tBBCON\tGOPROG\n"
    )
    detector = StructuralExtractor("agc_assembly", LANGUAGE_DEFINITIONS)
    detector.agc_file_stem = "INTERRUPT_LEAD_INS"
    (unit,) = detector.splice(code, "")["functions"]
    assert unit["name"] == "<INTERRUPT_LEAD_INS>"
    assert (unit["start_line"], unit["loc"]) == (3, 9)
    assert unit["transfers_to"] == ["GOPROG", "T5RUPT"]


def test_each_unowned_stretch_is_its_own_unit_and_data_alone_is_none():
    # Luminary BURN_BABY_BURN :74-86: a table led by a data word, entered through `INDEX WHICH`
    code = (
        "BURNBABY\tTC\tQ\n\nP12TABLE\tVN\t0674\n\t\tTCF\tULLGNOT\n\t\tDEC\t0\n\t\tTCF\tP12IGN\n"
        "P40TABLE\tVN\t0640\n\t\tTCF\tGOPOST\n\nDATAONLY\tDEC\t5\n\t\tOCT\t3\n"
    )
    owned = [(0, code.index("\n"))]
    stretches = agc_syntax.unowned_code(code, owned)
    assert [code[s:e] for s, e in stretches] == ["\t\tTCF\tULLGNOT\n\t\tDEC\t0\n\t\tTCF\tP12IGN", "\t\tTCF\tGOPOST"]


def test_a_return_point_stored_by_ssp_is_not_an_entry():
    # Comanche INTEGRATION_INITIALIZATION :602-613: `SSP QPRET / ALOADED`, jump away, come back at ALOADED
    text = "INTEGRV2\tSSP\n\t\t\tQPRET\n\t\t\tALOADED\n\t\tGOTO\n\t\t\tPTOACSM\nALOADED\t\tDLOAD\n\t\t\tTDEC1\n"
    assert "ALOADED" not in agc_syntax.program_entries([text])
    # ... while a phase address stored above other labels still is (REENTRY_CONTROL `SSP GOTOADDR / INITROLL`)
    text = "STARTEN\tSSP\n\t\t\tGOTOADDR\n\t\t\tINITROLL\nOTHER\t\tTC\tQ\nINITROLL\tDLOAD\n\t\t\tX\n"
    assert "INITROLL" in agc_syntax.program_entries([text])
