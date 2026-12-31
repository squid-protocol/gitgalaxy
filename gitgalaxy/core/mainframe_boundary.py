# ==============================================================================
# GitGalaxy Core: Mainframe Boundary Extraction (#3200, #3201, #3246, #3211-followup, #3250)
# (+ #3351-#3354: EXEC CICS resource operations, extracted by core/cics_resources.py
#  and returned from extract_boundary as `cics_resources`)
#
# PURPOSE:
# The counted rules tell you THAT a COBOL program calls something and THAT a JCL
# job allocates a dataset (`ipc_rpc_bridges` -> arch_ipc, `io` -> arch_io). They
# never say WHAT. This module is the named channel for the mainframe relations
# that the hit counts flatten:
#
#   1. invocation  -- COBOL `CALL`, CICS `LINK`/`XCTL PROGRAM(...)`, JCL
#                     `EXEC PGM=`: who runs whom (#3200).
#                     A CICS LINK/XCTL/RETURN TRANSID site also carries
#                     the record it passes -- `COMMAREA(x)` with its
#                     `LENGTH(...)`/`DATALENGTH(...)` as written (#3355).
#   2. dataset     -- COBOL `SELECT ... ASSIGN TO <ddname>` with the `OPEN`
#                     modes actually used, and the JCL `DD` statement that binds
#                     that ddname to a real dataset (#3201). A JCL DSN built
#                     from symbolic parameters (`SET`, PROC defaults, EXEC
#                     overrides, `&SYM.`) is also resolved where one file
#                     determines it, beside the raw DSN (#3345).
#   3. records     -- the DATA DIVISION item tree (WORKING-STORAGE / LINKAGE /
#                     LOCAL-STORAGE) and FILE SECTION `FD`/`01` record layouts:
#                     level, name, PIC, USAGE/COMP-3, OCCURS [DEPENDING ON],
#                     REDEFINES, VALUE -- the schema of the system (#3246).
#                     PL/I `DECLARE`d structures feed the same channel (#3250).
#   4. transaction -- the CICS transaction map (#3211-followup): the CSD
#                     `DEFINE TRANSACTION(TTTT) ... PROGRAM(PPPP)` records (and
#                     `DEFINE PROGRAM(PPPP) ... TRANSID(TTTT)` autoinstall
#                     pairings), from `.csd` decks and from DFHCSDUP SYSIN inside
#                     JCL; plus the in-source routing verbs a COBOL program uses
#                     to hand control to a transaction -- `EXEC CICS
#                     RETURN/START/RUN TRANSID(...)`. The transaction is the
#                     external front door: a user submits a 4-char id and CICS
#                     routes it to a program. Without it the DB has the internal
#                     call graph but not the entry points a modernizer turns into
#                     service/API boundaries.
#                     Since #3356 the same CSD records are also kept whole, one
#                     row per DEFINE of any resource type (FILE -> DSNAME,
#                     TDQUEUE -> DDNAME/DSNAME, DB2TRAN -> DB2ENTRY -> PLAN,
#                     MAPSET, LIBRARY, URIMAP, ...), as `csd_resources`.
#
# Together they are the mainframe call graph, the dataset lineage, the record
# layouts and the transaction map that `docs/refraction_engine_differential.md`
# recorded as stated absences: "program P reads DD X, job J binds DD X to dataset
# D", "no data items are extracted", and "transaction T entry-points into program
# P", were all unanswerable from the DB.
#
# SCOPE AND NON-SCOPE:
#   - Extraction only. Nothing here resolves a name to a file; that is
#     `invocation_resolver.py`, which needs the whole repository.
#   - Reads the PRISM CODE STREAM, never the raw file, so a commented-out CALL
#     or a `//* EXEC PGM=` banner cannot produce an edge. The code stream keeps
#     line numbers 1:1 with the source, so `line` is the real source line.
#   - No reachability. An `OPEN` inside an unreachable paragraph is still
#     extracted; the engine has no reachability model (docs/
#     unreferenced_by_name_contract.md corollary 3) and inventing one here would
#     repeat exactly the mistake #3198 corrected.
#   - Record layouts are SAME-FILE ONLY (#3246), like `_cobol_value_map`: a
#     copybook's items are extracted when the copybook itself is scanned, so a
#     `.cpy` carries its own layout and cross-file COPY assembly stays the
#     reader's job (mirrors how `copy_deps` works). Byte offsets, COMP-3 width
#     and REDEFINES overlay resolution are NOT computed here -- that is a
#     consumer's job on top of this tree, the same split the forge kept.
#
# WHY A STATEMENT WALKER AND NOT ONE BIG REGEX:
# Every construct here is a COBOL SENTENCE or a JCL STATEMENT, and all four span
# lines in real source (`OPEN INPUT A\n B\n OUTPUT C.`, `EXEC CICS LINK\n
# PROGRAM('CREACC')\n END-EXEC`, `//DD1 DD DSN=X,\n// UNIT=SYSDA`). A regex that
# spans lines to catch them is exactly the unbounded `[^.]*` shape #3222 had to
# go and bound. Accumulating the statement first costs one pass and leaves every
# pattern anchored inside a single bounded string.
# ==============================================================================
import bisect
import json
import re
from collections.abc import Callable
from typing import Any

# #3344: the DB2 DECLARE TABLE / DCLGEN channel lives in its own module (it is
# not a DATA DIVISION construct) and rides out of extract_boundary as `sql_tables`.
from gitgalaxy.core.bms_screen_fields import bms_screen_fields

# #3351-#3354: CICS resource operations (FILE/MAP/QUEUE/CONTAINER/CHANNEL) live in
# their own module and ride out of extract_boundary as `cics_resources`.
from gitgalaxy.core.call_using import blank_stream, call_using_args, entry_points
from gitgalaxy.core.cics_macro_tables import cics_macro_table_resources, cics_macro_table_transactions
from gitgalaxy.core.cics_resources import bll_cell_records, cobol_move_literals, extract_cics_resources
from gitgalaxy.core.cics_tasks import extract_cics_tasks
from gitgalaxy.core.cobol_conditional import active_source
from gitgalaxy.core.cobol_preprocessor import COPY_LIBRARY, COPY_OR_INCLUDE_HEAD, continued_literal
from gitgalaxy.core.cobol_preprocessor import copy_replacing as _copy_replacing  # #5648: shared with det/
from gitgalaxy.core.compiler_options import compiler_options, effective
from gitgalaxy.core.data_moves import data_moves
from gitgalaxy.core.db2_declare_table import _blank_sequence_fields, extract_sql_tables
from gitgalaxy.core.db2_sql_statements import extract_sql_statements
from gitgalaxy.core.dli_calls import extract_dli_calls
from gitgalaxy.core.file_control import cobol_file_control, jcl_vsam_defines
from gitgalaxy.core.hlasm_cics import cics_stream, dc_values
from gitgalaxy.core.ims_gen import ims_gen_macros, jcl_ims_regions
from gitgalaxy.core.jcics import jcics
from gitgalaxy.core.jcl_runners import runner_targets
from gitgalaxy.core.job_flow import jcl_assembler_instream, jcl_job_flow
from gitgalaxy.core.job_submits import cobol_job_cards, jcl_intrdr_dds
from gitgalaxy.core.mq_calls import extract_mq_calls
from gitgalaxy.core.pli_calls import blank_sequence_fields, pli_cics_stream, pli_external_calls
from gitgalaxy.core.pli_data_moves import pli_data_moves
from gitgalaxy.core.pli_on_units import pli_on_units
from gitgalaxy.core.special_names import special_names
from gitgalaxy.core.uow_handlers import extract_uow_handlers
from gitgalaxy.core.web_services import jcl_web_services
from gitgalaxy.standards.language_standards.identifiers import NATIONAL, WIDE_DIGITS, WIDE_HYPHENS

# The dialects that carry a top-level `boundary_extraction` declaration. It is
# top level rather than inside `rules` because language_lens.py re.compile()s
# every string value in `rules` (#2806). `csd` is the CICS resource-definition
# deck (#3211-followup); jcl additionally carries a DFHCSDUP SYSIN deck inline.
# `pli` carries only the record channel: its DECLAREd structures (#3250).
# `bms` carries only the screen-field channel: its map field layouts (#3347).
# `hlasm` carries only the IMS definition channel: PSB / DBD macros (#3477).
# `java` carries JCICS LINKs and CICS resource operations (#3497).
BOUNDARY_DIALECTS = ("cobol", "jcl", "csd", "pli", "bms", "hlasm", "java")

# #3211-followup: the call-site verbs whose `target` is a TRANSACTION, not a
# program. They ride in call_site_data alongside program invocations, but their
# target resolves through the CSD transaction map (transid -> program), never the
# PROGRAM-ID index -- so invocation_resolver does not program-resolve them and
# galaxy_ir.unresolved_calls does not count them as unresolved program calls.
TRANSACTION_ROUTING_VERBS = ("RETURN TRANSID", "START TRANSID", "RUN TRANSID")

# COBOL's optional sequence-number area (cols 1-6) plus the indicator column,
# the same prefix cobol.py's own anchored rules carry. Accepted source may or
# may not number its lines; both forms appear in the pinned corpora.
_COBOL_AREA_A = r"^(?:[0-9a-zA-Z" + NATIONAL + r" \t]{6}[ \-]?)?[ \t\u3000]*"

# A data description entry opens with a level number. 01-49 plus the special
# levels 66/77/88; `77` carries a VALUE as often as `01` does in real source.
# re.M because the anchor has to fire on EVERY line, not just the first of the
# buffer it is handed -- without it the entry above a blank line was invisible,
# which lost all 124 of CBSA's `VALUE`-resolved LINK targets.
# #3495 (zECS pin): a COBOL user-defined word may START with a digit as long as it
# holds a letter (`02 50702-KEY PIC X(08)`, walmartlabs/zECS ZECS001.cbl), so the
# name is any word with a letter in it -- a bare number (a continued VALUE list) is not.
_LEVEL_START = re.compile(
    _COBOL_AREA_A
    + r"(\d{1,2})[ \t\u3000]+("
    # #4265: a copybook written for COPY ... REPLACING names its entries with a pseudo-text tag
    # (`05 :TAG:-ID PIC X(6).`, replaced by `COPY PAYTPL REPLACING ==:TAG:== BY ==EMP==`): the name
    # is kept as written, tag included, and the reader applies the REPLACING (galaxy_ir).
    + r"(?=[^\s.]*:[A-Z"
    + NATIONAL
    + r"0-9][A-Z"
    + NATIONAL
    + r"0-9-]*:)(?:[A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-]|:[A-Z"
    + NATIONAL
    + r"0-9][A-Z"
    + NATIONAL
    + r"0-9-]*:)+"
    + r"|(?=[0-9"
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"-]*[A-Z"
    + NATIONAL
    + r"])[A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + r"0-9][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-]*)(?![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9:-])",
    re.I | re.M,
)

# #4246: a data description entry may omit its name -- an implicit FILLER (`2 PIC X(40) VALUE '...'`,
# DBB MortgageApplication EPSCSMRD). Its first word after the level number is then a clause keyword, which
# is a reserved word and never a data name; the entry's clauses start at that word.
_IMPLICIT_FILLER_CLAUSES = frozenset(
    {
        "PIC", "PICTURE", "USAGE", "VALUE", "VALUES", "OCCURS", "SIGN", "LEADING", "TRAILING", "JUSTIFIED",
        "JUST", "BLANK", "SYNC", "SYNCHRONIZED", "EXTERNAL", "GLOBAL", "BINARY", "PACKED-DECIMAL", "DISPLAY",
        "DISPLAY-1", "NATIONAL", "INDEX", "POINTER", "PROCEDURE-POINTER", "FUNCTION-POINTER", "COMP",
        "COMPUTATIONAL", *(f"COMP-{n}" for n in range(1, 7)), *(f"COMPUTATIONAL-{n}" for n in range(1, 7)),
    }
)  # fmt: skip

# The period that ends a data description entry (not a decimal point), and an
# entry left open mid VALUE list (#3452).
_ENTRY_END = re.compile(r"\.(?=[ \t\n\u3000]|$)")
_OPEN_VALUE_LIST = re.compile(
    r"(?:(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])VALUES?(?:[ \t\u3000]+(?:IS|ARE))?|,)[ \t\n\u3000]*$",
    re.I,
)

# A data description entry runs to the next level number. Capped so the last
# entry before PROCEDURE DIVISION cannot swallow the procedure body and read a
# `VALUE` that belongs to nothing. The longest real entry in the pinned corpora
# is 214 chars.
_ENTRY_LIMIT = 600

# `VALUE 'LIT'` / `VALUE IS "LIT"` inside one already-bounded entry. The literal
# body cannot contain the quote that opened it, so neither branch can run away.
_VALUE_LITERAL = re.compile(r"\bVALUE[ \t\u3000]+(?:IS[ \t\u3000]+)?(?:'([^']*)'|\"([^\"]*)\")", re.I)

# `SELECT <internal-file-name> ASSIGN TO <name>`, inside one accumulated
# sentence. TO is optional (IBM accepts `ASSIGN <name>`), and the assign operand
# may be a literal in some dialects, so both forms are read.
_SELECT_ASSIGN = re.compile(
    r"\bSELECT[ \t\u3000]+(?:OPTIONAL[ \t\u3000]+)?([A-Z"
    + NATIONAL
    + r"][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-]*)[ \t\n\u3000]+"
    r"ASSIGN[ \t\n\u3000]+(?:TO[ \t\n\u3000]+)?(?:'([^']*)'|\"([^\"]*)\"|([A-Z"
    + NATIONAL
    + r"][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9@#$-]*))",
    re.I,
)

# The four OPEN modes. A single OPEN carries several (`OPEN INPUT A B OUTPUT C`),
# so the operand run is walked and the mode switches at each keyword.
_OPEN_MODES = ("INPUT", "OUTPUT", "I-O", "EXTEND")

# The OPEN verb itself. `-` is a COBOL name character, so plain `\b` would fire
# inside `WS-OPEN-FLAG`; both guards exclude it explicitly.
_OPEN_ANCHOR = re.compile(
    r"(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])OPEN(?![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])"
)

# Environment-division device prefixes that are not part of the ddname
# (`ASSIGN TO UT-S-CUSTFILE` binds DD CUSTFILE). Stripped for `dd_name`; the
# operand as written is kept in `assign_name`.
_ASSIGN_DEVICE_PREFIX = re.compile(r"^(?:UT|UR|DA|UT-S|UR-S|DA-S)-(?:S-)?", re.I)

# `CALL 'PROG'` / `CALL "PROG"` -- the static, link-edited form.
_CALL_LITERAL = re.compile(r"\bCALL[ \t\n\u3000]+(?:'([^']*)'|\"([^\"]*)\")", re.I)

# `CALL WS-PROGRAM-NAME` -- the dynamic form, resolved through the data item's
# own VALUE clause when it has one. The negative lookahead keeps the literal
# form above from matching twice, and `END-CALL` cannot match because the verb
# is anchored on a word boundary that `-` does not close.
_CALL_IDENTIFIER = re.compile(
    r"(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])CALL[ \t\n\u3000]+(?!['\"])([A-Z"
    + NATIONAL
    + r"][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-]*)",
    re.I,
)

# #4304: any EXEC ... END-EXEC block (SQL, CICS, DLI, ...): a CALL inside one is not a COBOL CALL.
# A block never runs across another EXEC, so a missing END-EXEC masks nothing beyond it.
_EXEC_BLOCK = re.compile(r"(?<![\w-])EXEC\s+\w++(?:(?!(?<![\w-])EXEC\s)[\s\S])*?(?<![\w-])END-EXEC(?![\w-])", re.I)

# An `EXEC CICS LINK`/`XCTL`/`LOAD` block, up to its END-EXEC (#6876: LOAD PROGRAM names a program the
# task loads and never runs, an edge to it all the same; its LENGTH is the image's, not a COMMAREA's). The body bound is
# generous enough for the real multi-option blocks (PROGRAM/COMMAREA/RESP/
# RESP2/SYNCONRETURN) and hard-capped so an unterminated EXEC cannot scan the
# rest of the file.
_CICS_TRANSFER = re.compile(r"\bEXEC[ \t\n\u3000]+CICS[ \t\n\u3000]+(LINK|XCTL|LOAD)\b", re.I)
# #3495: the identifier form also takes HLASM symbols (`_`, `@#$`) -- zECS's
# `START TRANSID(Z_EXP)` read as `Z`. COBOL names never contain them.
# The operand of PROGRAM(...) / TRANSID(...): a quoted literal, or a data name --
# HLASM symbols included (#3495), and a PL/I qualified reference kept whole (#3491:
# DSF's `TRANSID(TRANS_OPPL_OMR.TRANSKODE)`); COBOL names contain neither `_` nor `.`.
_OPERAND_NAME = r"[A-Z" + NATIONAL + r"@#$_][A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9@#$_-]*"
_OPERAND_VALUE = (
    r"[ \t\n\u3000]*\([ \t\n\u3000]*(?:'([^']*)'|\"([^\"]*)\"|(" + _OPERAND_NAME + r"(?:\." + _OPERAND_NAME + r")*))"
)
_CICS_PROGRAM_OPERAND = re.compile(r"\bPROGRAM" + _OPERAND_VALUE, re.I)
# Longest real LINK block in the pinned corpora is 6 lines / ~220 chars; 2000
# leaves an order of magnitude of headroom without ever crossing a paragraph.
_CICS_BLOCK_LIMIT = 2000

# #3211-followup: the CICS in-source routing verbs whose operand is a
# TRANSACTION, not a program. `RETURN TRANSID(...)` sets the next transaction of
# a pseudo-conversational task; `START`/`RUN TRANSID(...)` dispatch one. Plain
# `EXEC CICS RETURN` (no TRANSID) is not routing and draws nothing. `START` is
# `\bSTART\b`, so `STARTBR` (a file browse) cannot match. Read as an EXEC block
# up to END-EXEC, the same bounded shape as the LINK/XCTL transfer above.
_CICS_TRANSID_VERB = re.compile(r"\bEXEC[ \t\n\u3000]+CICS[ \t\n\u3000]+(RETURN|START|RUN)\b", re.I)
# The TRANSID operand: a 4-char literal (`TRANSID('OCRA')`) or a data-name
# resolved through its working-storage VALUE (`TRANSID(WS-TRANID)` where
# `05 WS-TRANID PIC X(4) VALUE 'CC00'`). A name with no readable VALUE (populated
# at runtime, `VALUE SPACES`) resolves to None -- data, not a gap.
_CICS_TRANSID_OPERAND = re.compile(r"\bTRANSID" + _OPERAND_VALUE, re.I)

# #3355: the COMMAREA contract operands of a LINK/XCTL/RETURN block -- which
# record the call passes (`COMMAREA(x)`) and how many bytes it says it passes
# (`LENGTH(...)`, and LINK's `DATALENGTH(...)`). Each keyword is delimited by COBOL
# name-character boundaries, so `DFHCOMMAREA(` is not a COMMAREA operand and
# `DATALENGTH(` / `INPUTMSGLEN(` are not LENGTH. The operand body is read by a
# paren-balanced scan (`LENGTH(LENGTH OF X)`, `COMMAREA(WS-AREA(1:10))`) capped at
# `_CICS_OPERAND_LIMIT`, inside the already END-EXEC-bounded block.
_CICS_CONTRACT_OPERANDS = (
    (
        "commarea",
        re.compile(r"(?<![A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-])COMMAREA[ \t\n\u3000]*\(", re.I),
    ),
    (
        "commarea_length",
        re.compile(r"(?<![A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-])LENGTH[ \t\n\u3000]*\(", re.I),
    ),
    (
        "commarea_datalength",
        re.compile(r"(?<![A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-])DATALENGTH[ \t\n\u3000]*\(", re.I),
    ),
    # #3494: the region a LINK / START ships to (Distributed Program Link).
    ("sysid", re.compile(r"(?<![A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-])SYSID[ \t\n\u3000]*\(", re.I)),
)
_CICS_OPERAND_LIMIT = 160

# A JCL statement: `//name operation operands`. The name field is optional --
# unnamed DD and EXEC statements are valid and common.
# `<NAME>` is an installation placeholder of template JCL (IBM samples such as
# CICS GENAPP ship `//<CMASAPPL> JOB` / `DSN=<USRHLQ>.GENAPP.KSDSCUST`): kept as
# written, like an unresolved symbol, so the job and its datasets are not lost.
_JCL_STATEMENT = re.compile(
    r"^//([A-Z" + NATIONAL + r"0-9_#$@<>]*)[ \t\u3000]+([A-Z" + NATIONAL + r"]+)(?:[ \t\u3000]+(.*))?$", re.I
)
# `EXEC PGM=X`. `EXEC name` / `EXEC PROC=name` invoke a PROCEDURE, not a
# program: jcl.py's `api` rule already owns that relation and #3200 asks for
# PGM= specifically.
_JCL_EXEC_PGM = re.compile(r"\bPGM=([A-Z" + NATIONAL + r"0-9_#$@]+)(?![&A-Z" + NATIONAL + r"0-9_#$@])", re.I)
# #10713: a program named by a symbol (`PGM=&MOD`, `PGM=DFH&SFX`), and by the DD of an earlier step that holds its
# load module (`PGM=*.LKED.SYSLMOD`; z/OS MVS JCL Reference, PGM parameter).
_JCL_EXEC_PGM_SYMBOL = re.compile(r"\bPGM=([A-Z" + NATIONAL + r"0-9_#$@]*&[A-Z" + NATIONAL + r"0-9_#$@&.]+)", re.I)
_JCL_EXEC_PGM_BACKREF = re.compile(
    r"\bPGM=\*\.([A-Z" + NATIONAL + r"0-9#$@]+)\.([A-Z" + NATIONAL + r"0-9#$@]+)(?!\.)", re.I
)
_JCL_MEMBER = re.compile(r"\(([A-Z" + NATIONAL + r"#$@][A-Z" + NATIONAL + r"0-9#$@]{0,7})\)\Z", re.I)
# `DSN=`/`DSNAME=` on a DD. `&&NAME` is a job-local temporary dataset and `*`
# opens an in-stream payload -- neither is an external binding, and jcl.py's
# `_dependency_capture` already excludes both for the same reason. `+` is in the
# class for a relative GDG generation (`DSN=X.BKUP(+1)`), which it used to cut to
# `X.BKUP(` (#3345).
_JCL_DSN = re.compile(r"\bDSN(?:AME)?=(?!(?:&&|\*))([A-Z" + NATIONAL + r"0-9_#$@.&()+<>-]+)", re.I)

# ---- #3345: JCL symbolic-parameter resolution -------------------------------
# A symbol reference: `&NAME` (1-8 chars) with an optional delimiting period that
# substitution consumes (`&HLQ..DATA` -> `PROD.DATA`). `&&` is matched first so a
# temporary-dataset prefix is never read as a symbol. Bounded: {0,7}.
_JCL_SYMBOL_REF = re.compile(r"&&|&([A-Z" + NATIONAL + r"@#$][A-Z" + NATIONAL + r"0-9@#$]{0,7})(\.?)", re.I)
# `KEY=` at the head of one operand. A dotted key (`PARM.STEP1=`) is an EXEC
# keyword aimed at a procedure step, never a symbol; the class admits the dot so
# the caller can see and skip it.
_JCL_OPERAND_KEY = re.compile(r"([A-Z" + NATIONAL + r"@#$][A-Z" + NATIONAL + r"0-9@#$.]{0,24})=", re.I)
# EXEC keywords: an `EXEC proc,KEY=value` operand with one of these names is a
# step parameter, not a symbolic-parameter override.
_JCL_EXEC_KEYWORDS = frozenset(
    {
        "PGM",
        "PROC",
        "PARM",
        "PARMDD",
        "COND",
        "REGION",
        "REGIONX",
        "TIME",
        "ACCT",
        "ADDRSPC",
        "DPRTY",
        "PERFORM",
        "RD",
        "CCSID",
        "DYNAMNBR",
        "MEMLIMIT",
        "TVSMSG",
        "TVSAMCOM",
    }
)
# A PROC default may name other symbols (`CPYBKS=&HLQ..CPY`); resolution follows
# them at most this deep, so a self- or mutually-referencing chain ends as
# `unresolved` rather than recursing.
_JCL_RESOLVE_DEPTH = 8

# ---- #3246: DATA DIVISION record-layout clauses ----------------------------
# All of these are searched INSIDE one already-bounded data-description entry
# (`_LEVEL_START` to the next level number, capped at `_ENTRY_LIMIT`), so none
# can run away across the whole file -- the same bounding `_cobol_value_map`
# relies on. `[ \t\n\u3000]` where a clause can wrap onto a continuation line, which
# real source does constantly (`USAGE\n IS COMP-3.`, `REDEFINES\n WS-FOO.`).

# The division/section that owns the entries that follow it. Only the data
# sections matter; `FILE SECTION` additionally carries FD record layouts.
_SECTION_HEADER = re.compile(
    _COBOL_AREA_A
    + r"(FILE|WORKING-STORAGE|LOCAL-STORAGE|LINKAGE|COMMUNICATION|REPORT|SCREEN)[ \t\u3000]+SECTION[ \t\u3000]*\.",
    re.I | re.M,
)
# The DATA DIVISION / PROCEDURE DIVISION boundaries: record layouts live only
# between them (a copybook has neither header and is parsed whole).
_DATA_DIVISION = re.compile(_COBOL_AREA_A + r"DATA[ \t\u3000]+DIVISION[ \t\u3000]*\.", re.I | re.M)
_PROCEDURE_DIVISION = re.compile(_COBOL_AREA_A + r"PROCEDURE[ \t\u3000]+DIVISION", re.I | re.M)
# `FD <file>` / `SD <sort-file>` binds the `01` record(s) that follow it in the
# FILE SECTION to a logical file. It is not a data-description entry (no level
# number), so it is tracked separately and joined by position.
_FD_START = re.compile(
    _COBOL_AREA_A
    + r"(?:FD|SD)[ \t\u3000]+([A-Z"
    + NATIONAL
    + r"][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-]*)(?![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])",
    re.I | re.M,
)
# `PIC`/`PICTURE [IS] <chars>`: the whole character-string, up to the first space
# (or a `;` separator), so it cannot cross into the next clause. It used to be the
# picture-symbol class `[-A-Z0-9(),.$/*+]`, which knew only `$` as a currency sign
# (#3820): a UK `PIC £££9.99` (the default currency byte 0x5B decodes as `£` on
# CP285) read as no PIC at all, and `PIC 9(5)€` as `9(5)`, one byte short. The
# PIC is kept as written; what each symbol is worth is the reader's (galaxy_ir,
# with the program's SPECIAL-NAMES currency strings). A clause-terminating period
# is stripped by the caller.
_PIC_CLAUSE = re.compile(r"\bPIC(?:TURE)?[ \t\u3000]+(?:IS[ \t\u3000]+)?([^\s;]+)", re.I)
# USAGE, with or without the `USAGE [IS]` keyword (COBOL allows a bare `COMP-3`).
# The keyword is delimited by COBOL name-character boundaries, not `\b`: `-` is a
# name character, so `\bBINARY\b` otherwise matches inside `TWO-BYTES-BINARY`
# (the name in a `REDEFINES TWO-BYTES-BINARY` clause) and mislabels a group item.
# #3816: N / G with national editing only (fullmatch: a lookahead finds the N / G, one possessive pass reads it; #3641)
_NATIONAL_PICTURE = re.compile(r"\A(?=[B/()0-9]*[NG])[NGB/()0-9]*+")
# #3816: USAGE NATIONAL, looked for only inside the entry's own text (see _cobol_records)
_NATIONAL_USAGE = re.compile(
    r"(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])NATIONAL(?![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])",
    re.I,
)
_QUOTED = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")  # a quoted literal on one line
_USAGE_CLAUSE = re.compile(
    r"(?:\bUSAGE[ \t\n\u3000]+(?:IS[ \t\n\u3000]+)?)?"
    r"(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])(COMPUTATIONAL(?:-[1-6])?|COMP(?:-[1-6])?|BINARY|PACKED-DECIMAL|DISPLAY(?:-1)?|INDEX|PROCEDURE-POINTER|FUNCTION-POINTER|POINTER)"
    r"(?![A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-])",
    re.I,
)
# `OCCURS <n> [TO <m>] [TIMES]` plus the optional `DEPENDING [ON] <name>`.
_OCCURS_CLAUSE = re.compile(r"\bOCCURS[ \t\n\u3000]+(\d+)(?:[ \t\n\u3000]+TO[ \t\n\u3000]+(\d+))?", re.I)
_COBOL_NAME = r"[A-Z" + NATIONAL + r"][A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-]*"
# #4282: the DEPENDING ON object keeps its qualifiers (`B OF A`, `X IN Y OF Z`, cobol-check
# EXR001.CBL:5 `DEPENDING ON BETA OF ALPHA`) -- a bare `BETA` can name a different item.
_DEPENDING_CLAUSE = re.compile(
    r"\bDEPENDING[ \t\n\u3000]+(?:ON[ \t\n\u3000]+)?("
    + _COBOL_NAME
    + r"(?:[ \t\n\u3000]+(?:OF|IN)[ \t\n\u3000]+"
    + _COBOL_NAME
    + r"){0,15})",
    re.I,
)
# #4266: the clauses that shape an item without naming storage -- `SYNCHRONIZED [LEFT|RIGHT]` (slack bytes
# before a binary / floating / pointer item), `JUSTIFIED [RIGHT]` and `BLANK [WHEN] ZERO[S|ES]` -- and a 66
# entry's `RENAMES a [THRU b]` (qualifiers kept, `IN` read as `OF`). Each is read from the entry's own text
# (before its period, literals blanked) and bounded by COBOL-name boundaries, so `WS-SYNC-FLAG` is no clause.
# A COBOL-word character (national letters and #3991's full-width digits / hyphens included), so a clause
# keyword inside a longer name (`WS-SYNC-FLAG`, `#SYNC`) is not read as the clause.
_CLAUSE_EDGE = r"[A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-]"
_SYNC_CLAUSE = re.compile(
    "(?<!" + _CLAUSE_EDGE + r")SYNC(?:HRONIZED)?(?:[ \t\n\u3000]+(LEFT|RIGHT))?(?!" + _CLAUSE_EDGE + ")", re.I
)
_JUSTIFIED_CLAUSE = re.compile("(?<!" + _CLAUSE_EDGE + r")JUST(?:IFIED)?(?!" + _CLAUSE_EDGE + ")", re.I)
_BLANK_WHEN_ZERO_CLAUSE = re.compile(
    "(?<!" + _CLAUSE_EDGE + r")BLANK[ \t\n\u3000]+(?:WHEN[ \t\n\u3000]+)?ZERO(?:E?S)?(?!" + _CLAUSE_EDGE + ")", re.I
)
_RENAMES_OPERAND = _COBOL_NAME + r"(?:[ \t\n\u3000]+(?:OF|IN)[ \t\n\u3000]+" + _COBOL_NAME + r"){0,15}"
_RENAMES_CLAUSE = re.compile(
    "(?<!"
    + _CLAUSE_EDGE
    + r")RENAMES[ \t\n\u3000]+("
    + _RENAMES_OPERAND
    + r")(?:[ \t\n\u3000]+(?:THRU|THROUGH)[ \t\n\u3000]+("
    + _RENAMES_OPERAND
    + r"))?",
    re.I,
)


def _renames_operand(text: str) -> str:
    """`A IN B` / `A  OF\n B` -> `A OF B`: one spelling, as galaxy_ir's operand reader splits it."""
    return " ".join("OF" if w == "IN" else w for w in text.upper().split())


# `REDEFINES <name>` -- the storage-overlay pointer.
_REDEFINES_CLAUSE = re.compile(
    r"\bREDEFINES[ \t\n\u3000]+([A-Z" + NATIONAL + r"][A-Z" + NATIONAL + WIDE_DIGITS + WIDE_HYPHENS + r"0-9-]*)", re.I
)
# `VALUE [IS] <literal>`: a quoted string, or a numeric / figurative constant
# (`ZERO`, `SPACES`, `HIGH-VALUES`, `-1`, `12.5`). #4277: a numeric literal may open
# with its sign (`VALUE +0`, `VALUE -1`, GenApp lgicdb01.cbl:35); before, the sign could
# not start the bareword and the VALUE was dropped.
# #4354: a literal may carry a class prefix glued to its opening quote -- `G'...'` (DBCS), `N'...'`
# (national), `NX'...'` / `X'...'` (hex), `B'...'` (binary), `Z'...'` (null-terminated). The prefix is part
# of the literal, so it is kept (`G'漢字欄名'`); before, the bareword alternative read it as the value `G`.
# Group 1 prefix, 2 / 3 the single / double quoted body, 4 the bareword.
# #3943: `VALUES [ARE]` too -- the plural condition-names use (`88 OK VALUES 1, 2, 3.`); a COBOL-name
# boundary, not `\b`, so `HIGH-VALUES` is never read as the keyword.
_VALUE_CLAUSE = re.compile(
    r"(?<![A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9-])VALUES?[ \t\n\u3000]+(?:(?:IS|ARE)[ \t\n\u3000]+)?(?:(?:(NX|[BGNXZ])(?=['\"]))?(?:'([^']*)'|\"([^\"]*)\")|((?:[+-](?=\.?[0-9]))?(?:\.(?=[0-9]))?[A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + r"0-9][A-Z"
    + NATIONAL
    + WIDE_DIGITS
    + WIDE_HYPHENS
    + r"0-9+.-]*))",
    re.I,
)
# #3911: under DECIMAL-POINT IS COMMA a numeric literal's decimal point is a comma between digits
# (`VALUE 12345,67`), which the bareword above stops at. A comma followed by a space separates
# (`VALUES 1, 2, 3`), so only a comma touching a digit on both sides continues the literal.
_COMMA_FRACTION = re.compile(r",[0-9]{1,31}")


_continued_literal = continued_literal  # #5648: the one rule, shared with det/ (tests import this name)


_NUMERIC_BAREWORD = re.compile(r"[+-]?[0-9]{0,31}")
# #3355: `COPY <member>` inside one data-description entry's window -- the
# copybook that expands at that point (`01 DFHCOMMAREA.` + `COPY INQCUST.`). The
# member is recorded on the entry it follows (`copy_members`); expanding it is the
# reader's job (galaxy_ir), exactly as for every other cross-file layout. Quotes
# and a trailing `OF/IN library` are allowed; the member name is what is kept.
# #4278: `EXEC SQL INCLUDE member END-EXEC` expands a member in place exactly as
# COPY does (carddemo COTRTLIC.cbl:304 `EXEC SQL INCLUDE CSDB2RWY END-EXEC`, GenApp
# `01 DFHCOMMAREA.` + `EXEC SQL INCLUDE LGCMAREA END-EXEC.`), so it is recorded the
# same way.
# #5618: a quoted GnuCOBOL file literal may carry the copybook's extension (`COPY "ws-state.cpy".`): the
# `.ext` is swallowed only when a closing quote follows it, so the member stays the stem and the
# `IN|OF` / `REPLACING` phrase after the quote still parses.
_COPY_IN_ENTRY = COPY_OR_INCLUDE_HEAD  # #5648: the one rule, in core.cobol_preprocessor
_COPY_LIBRARY = COPY_LIBRARY
# The special levels: 88 condition-names and 66 RENAMES describe the item above
# them rather than nesting by level number, so they attach to the last real
# item and are never pushed as a potential parent themselves.
_CONDITION_LEVELS = (66, 88)

# --- #3211-followup: the CICS CSD (resource-definition) deck ----------------
# A DFHCSDUP/CEDA deck runs DFHCSDUP; a JCL that does not is not a CSD deck and
# the inline pass is skipped entirely.
_DFHCSDUP = re.compile(r"\bPGM=DFHCSDUP\b", re.I)
# A CSD command opens a line (tolerating a leading blank column or JCL-inline
# indentation): DEFINE a resource, or a structural command (DELETE/ADD/LIST/...).
# Only DEFINE carries a resource we capture; the rest merely terminate the record
# that precedes them.
_CSD_COMMAND = re.compile(r"^[ \t\u3000]*(DEFINE|DELETE|ALTER|ADD|REMOVE|LIST|UPGRADE|COPY)\b", re.I)
# The head of a DEFINE record: the resource type and its name. The name run is
# permissive (a CICS transaction id is 4 chars, a program 8; an over-long name is
# DFHCSDUP's diagnostic, not ours).
_CSD_DEFINE_HEAD = re.compile(
    r"^[ \t\u3000]*DEFINE[ \t\u3000]+([A-Z"
    + NATIONAL
    + r"0-9]+)[ \t\u3000]*\([ \t\u3000]*([A-Z"
    + NATIONAL
    + r"0-9@#$]+)[ \t\u3000]*\)",
    re.I,
)
# A `KEYWORD(` attribute opener. The value is read by a paren-balanced scan
# (values carry spaces, commas `WAITTIME(0,0,0)`, slashes and quoted strings), so
# this only finds the keyword and the opening paren.
_CSD_ATTR_KEY = re.compile(r"\b([A-Z" + NATIONAL + r"][A-Z" + NATIONAL + r"0-9]*)[ \t\u3000]*\(", re.I)
# Attribute-name abbreviations DFHCSDUP accepts (seen in carddemo inline JCL).
# Only the ones that touch a field we keep need mapping; the rest pass through.
# #3356: the longest value `_csd_attributes` will scan before calling it unterminated.
_CSD_VALUE_MAX = 1024
_CSD_ATTR_SYNONYMS = {"DA": "DATALOCATION", "TASKDATAL": "TASKDATALOC", "DESC": "DESCRIPTION"}
# The two resource types the transaction map is built from, plus the DB2TRAN type
# whose `TRANSID(...)` is a DB2 attribute -- NOT a transaction definition -- and
# must be excluded.
_CSD_TXN_RESOURCE = "TRANSACTION"
_CSD_PGM_RESOURCE = "PROGRAM"
_CSD_EXCLUDED_RESOURCES = frozenset({"DB2TRAN", "DB2ENTRY", "DB2CONN"})


def _opens_inside_literal(code_stream: str, line_start: int, offset: int) -> bool:
    """Whether `offset` sits inside a quoted literal opened earlier on its own line.

    `DISPLAY 'GNP CALL FAILED :'` is not a call to FAILED. Measured on
    aws-mainframe-modernization-carddemo, which the two answer-keyed corpora do
    not cover: 5 of 102 extracted call sites were this shape, all of them an
    IMS status message naming the very verb that had just run.

    Quote state is tracked PER LINE and never across one. A COBOL literal does
    not span a physical line without a continuation indicator, and an unbalanced
    apostrophe in real source (`AUTHOR. James O'Grady.`) would otherwise swallow
    the rest of the file -- the same trap the answer-key drafter hit (#3210).
    """
    quote = None
    for ch in code_stream[line_start:offset]:
        if quote is None:
            if ch in "'\"":
                quote = ch
        elif ch == quote:
            quote = None
    return quote is not None


def _cobol_sentences(code_stream: str) -> list[tuple[int, str]]:
    """Split the code stream into (1-based start line, text) COBOL sentences.

    A sentence ends at a period. Splitting on the period rather than the newline
    is what lets every pattern above stay inside one bounded string while still
    seeing the multi-line statements real source is full of.
    """
    sentences: list[tuple[int, str]] = []
    buf: list[str] = []
    start_line = 1
    for idx, line in enumerate(code_stream.split("\n"), start=1):
        if not buf:
            start_line = idx
        buf.append(line)
        # A period ends the sentence. A period inside a literal or a decimal
        # point would end it early; that only ever truncates a sentence, never
        # merges two, so an over-split costs a missed operand and never invents
        # one. (PIC decimals use `V`, so the realistic exposure is small.)
        if "." in line:
            sentences.append((start_line, "\n".join(buf)))
            buf = []
    if buf:
        sentences.append((start_line, "\n".join(buf)))
    return sentences


def _cobol_value_map(code_stream: str) -> dict[str, str]:
    """Data-name -> its `VALUE` literal, for every data description entry that has one.

    This is how a dynamic `CALL`/`LINK` target is resolved: CBSA's dominant
    idiom is `01 WS-ABEND-PGM PIC X(8) VALUE 'ABNDPROC'.` followed by
    `EXEC CICS LINK PROGRAM(WS-ABEND-PGM)`, 124 of its 144 call sites.

    SAME FILE ONLY. The engine's worker sees one file; a copybook's VALUE clause
    is not in this stream, so a target declared in a copybook resolves to None
    and is recorded as an unresolved target rather than guessed at.
    """
    values: dict[str, str] = {}
    entries = list(_LEVEL_START.finditer(code_stream))
    for pos, level in enumerate(entries):
        # The entry ends at the next level number, or at the cap -- whichever
        # comes first. Bounding it on a real delimiter rather than on a period
        # keeps `VALUE 'A.B'` readable.
        stop = entries[pos + 1].start() if pos + 1 < len(entries) else len(code_stream)
        literal = _VALUE_LITERAL.search(code_stream[level.end() : min(stop, level.end() + _ENTRY_LIMIT)])
        if not literal:
            continue
        text = literal.group(1) if literal.group(1) is not None else literal.group(2)
        text = (text or "").strip()
        if not text or level.group(2).upper() in _IMPLICIT_FILLER_CLAUSES:
            continue  # #4246: an unnamed entry's VALUE belongs to no name
        # First declaration wins: a name redefined later in the same program is
        # ambiguous, and taking the first matches the answer key's reading.
        values.setdefault(level.group(2).upper(), text)
    return values


def _cics_contract_operands(block: str) -> dict[str, str]:
    """The COMMAREA / LENGTH / DATALENGTH operands of one CICS block, as written (#3355).

    `block` is the text between the verb and END-EXEC. Each operand body is read
    to its balancing `)` (at most `_CICS_OPERAND_LIMIT` chars -- an unbalanced
    paren yields nothing rather than a runaway), whitespace-collapsed and
    upper-cased. Only the operands the block carries are returned, so a site with
    no COMMAREA keeps exactly the shape it had before #3355.
    """
    out: dict[str, str] = {}
    for key, pattern in _CICS_CONTRACT_OPERANDS:
        match = pattern.search(block)
        if not match:
            continue
        depth, body_end = 1, None
        limit = min(len(block), match.end() + _CICS_OPERAND_LIMIT)
        for i in range(match.end(), limit):
            ch = block[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    body_end = i
                    break
        if body_end is None:
            continue
        body = " ".join(block[match.end() : body_end].split()).upper()
        if body:
            out[key] = body
    return out


def _identifier_value(values: dict[str, str], operand: str) -> str | None:
    """The fixed value of a data name, or of a PL/I qualified reference's field
    (`TRANS_OPPL_OMR.TRANSKODE` -> the INIT of TRANSKODE): the INIT belongs to the field."""
    return values.get(operand) or (values.get(operand.rsplit(".", 1)[-1]) if "." in operand else None)


def _cobol_calls(
    code_stream: str, values: dict[str, str], cics_only: bool = False, loads: bool = False
) -> list[dict[str, Any]]:
    """Every COBOL invocation site: `CALL`, and CICS `LINK`/`XCTL PROGRAM(...)`.

    `cics_only` (#3495) reads just the EXEC CICS sites, for a host language whose
    own CALL is not COBOL's (HLASM's `CALL` macro). `loads` (#6876) also records `EXEC CICS LOAD PROGRAM` as an
    edge: COBOL hosts only, since PL/I's and HLASM's answer keys list no LOAD site."""
    calls: list[dict[str, Any]] = []

    # Line numbers come from a precomputed newline index. Counting newlines per
    # call site instead is O(file) per call, which turns a program with many
    # CALLs into a quadratic scan of itself.
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    def _shielded(offset: int) -> bool:
        """True when this verb is text inside a literal, not a statement."""
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    # #4304: a CALL inside an EXEC ... END-EXEC block is that block's language -- `EXEC SQL CALL
    # MYSCHEMA.GETCUST (...)` is a DB2 stored procedure (sql_statement_data records it), not a
    # COBOL CALL whose identifier operand is the schema.
    exec_spans = [(m.start(), m.end()) for m in _EXEC_BLOCK.finditer(code_stream) if not _shielded(m.start())]
    exec_starts = [s for s, _ in exec_spans]

    def _in_exec(offset: int) -> bool:
        i = bisect.bisect_right(exec_starts, offset) - 1
        return i >= 0 and offset < exec_spans[i][1]

    # 1. EXEC CICS LINK / XCTL. Read first so the PROGRAM(...) operand is
    #    attributed to its own verb, and recorded at the line of the EXEC.
    for match in _CICS_TRANSFER.finditer(code_stream):
        if _shielded(match.start()) or (match.group(1).upper() == "LOAD" and not loads):
            continue
        block = code_stream[match.end() : match.end() + _CICS_BLOCK_LIMIT]
        end = block.upper().find("END-EXEC")
        if end != -1:
            block = block[:end]
        operand_match = _CICS_PROGRAM_OPERAND.search(block)
        # #3355: the record this transfer passes, and its declared length(s).
        contract = {} if match.group(1).upper() == "LOAD" else _cics_contract_operands(block)
        if not operand_match:
            # A LINK with no PROGRAM operand is a CHANNEL-only transfer or
            # malformed source. Recorded with no operand: the site exists.
            calls.append(
                {
                    "verb": match.group(1).upper(),
                    "form": "unknown",
                    "operand": None,
                    "target": None,
                    "line": _line_of(match.start()),
                    **contract,
                }
            )
            continue
        literal = operand_match.group(1) if operand_match.group(1) is not None else operand_match.group(2)
        if literal is not None:
            form, operand, target = "literal", literal.strip(), literal.strip()
        else:
            operand = operand_match.group(3).upper()
            form, target = "identifier", _identifier_value(values, operand)
        calls.append(
            {
                "verb": match.group(1).upper(),
                "form": form,
                "operand": operand or None,
                "target": (target or None),
                "line": _line_of(match.start()),
                **contract,
            }
        )

    blanked: list[str] = []

    def _using(end: int) -> dict[str, str]:
        """#3454: the CALL's USING list, only when it has one (so a CALL without
        USING keeps its pre-#3454 shape). The sequence-blanked stream is built once."""
        if not blanked:
            blanked.append(blank_stream(code_stream))
        args = call_using_args(blanked[0], end)
        return {"using_args": args} if args else {}

    # 2. CALL 'LITERAL'
    for match in () if cics_only else _CALL_LITERAL.finditer(code_stream):
        if _shielded(match.start()) or _in_exec(match.start()):
            continue
        literal = match.group(1) if match.group(1) is not None else match.group(2)
        literal = (literal or "").strip()
        calls.append(
            {
                "verb": "CALL",
                "form": "literal",
                "operand": literal or None,
                "target": literal or None,
                "line": _line_of(match.start()),
                **_using(match.end()),  # #3454
            }
        )

    # 3. CALL IDENTIFIER
    for match in () if cics_only else _CALL_IDENTIFIER.finditer(code_stream):
        if _shielded(match.start()) or _in_exec(match.start()):
            continue
        operand = match.group(1).upper()
        calls.append(
            {
                "verb": "CALL",
                "form": "identifier",
                "operand": operand,
                "target": values.get(operand),
                "line": _line_of(match.start()),
                **_using(match.end()),  # #3454
            }
        )

    # 4. #3211-followup: CICS RETURN/START/RUN TRANSID -- the in-source routing
    #    to a TRANSACTION. The `verb` names the transaction target ("RETURN
    #    TRANSID"), so galaxy_ir.transaction_map joins it against the CSD map and
    #    galaxy_ir.unresolved_calls skips it (its target is a transaction id, not
    #    a program, so program resolution would only ever add a false unresolved).
    for match in _CICS_TRANSID_VERB.finditer(code_stream):
        if _shielded(match.start()):
            continue
        block = code_stream[match.end() : match.end() + _CICS_BLOCK_LIMIT]
        end = block.upper().find("END-EXEC")
        if end != -1:
            block = block[:end]
        operand_match = _CICS_TRANSID_OPERAND.search(block)
        if not operand_match:
            # A plain RETURN with no TRANSID is an ordinary return, not routing;
            # START/RUN always carry TRANSID, so a miss there is malformed source.
            continue
        literal = operand_match.group(1) if operand_match.group(1) is not None else operand_match.group(2)
        if literal is not None:
            form, operand, target = "literal", literal.strip(), literal.strip()
        else:
            operand = operand_match.group(3).upper()
            form, target = "identifier", _identifier_value(values, operand)
        calls.append(
            {
                "verb": f"{match.group(1).upper()} TRANSID",
                "form": form,
                "operand": operand or None,
                "target": (target or None),
                "line": _line_of(match.start()),
                # #3355: `RETURN TRANSID(t) COMMAREA(x)` hands x to the next task
                # of t. Plain RETURN (no TRANSID) draws no row, and none is added
                # for it: that would change the call graph (#3355 keeps it
                # byte-identical) for a COMMAREA with no named receiver.
                **_cics_contract_operands(block),
            }
        )

    calls.sort(key=lambda c: (c["line"], c["verb"], c["operand"] or ""))
    return calls


def _select_assigns(sentences: list[tuple[int, str]]) -> dict[str, dict[str, Any]]:
    """Internal file name -> {internal_name, assign_name, dd_name, line}, one per
    `SELECT [OPTIONAL] <file> ASSIGN [TO] <name | literal>`; the first SELECT of a
    name wins."""
    selects: dict[str, dict[str, Any]] = {}
    for line_no, sentence in sentences:
        match = _SELECT_ASSIGN.search(sentence)
        if not match:
            continue
        internal = match.group(1).upper()
        assign = next((g for g in (match.group(2), match.group(3), match.group(4)) if g), "")
        assign = assign.strip()
        if not assign:
            continue
        selects.setdefault(
            internal,
            {
                "internal_name": internal,
                "assign_name": assign.upper(),
                "dd_name": _ASSIGN_DEVICE_PREFIX.sub("", assign).upper(),
                "line": line_no,
            },
        )
    return selects


def cobol_select_assigns(code_stream: str) -> dict[str, str]:
    """Internal file name -> the DD (or path) it is ASSIGNed to, device prefix
    stripped: the SELECT half of dataset_data (#3998). `code_stream` must still
    carry its literals (`ASSIGN TO "./IN-FILE"`); comments should be gone. The
    refractor's no-scan lineage (cobol_dag_architect) reads it so it maps files
    exactly as the scan does."""
    return {
        k: v["dd_name"]
        for k, v in _select_assigns(_cobol_sentences(_blank_sequence_fields(code_stream, "cobol"))).items()
    }


def _cobol_datasets(code_stream: str) -> list[dict[str, Any]]:
    """`SELECT ... ASSIGN TO <dd>` with the OPEN modes each file is actually opened in."""
    # #4264: sequence fields blanked, as file_control reads them -- `ASSIGN TO` at a line's end,
    # its name on the next line behind a `003400` sequence area, otherwise captured `TO`.
    sentences = _cobol_sentences(_blank_sequence_fields(code_stream, "cobol"))
    records: dict[str, dict[str, Any]] = {}
    for internal, sel in _select_assigns(sentences).items():
        # #3348: every OPEN of the file, (mode, line), so a consumer can drop the
        # ones in unreachable code (the refractor masks dead paragraphs by line).
        records[internal] = {
            "internal_name": internal,
            "assign_name": sel["assign_name"],
            "dd_name": sel["dd_name"],
            "modes": set(),
            "line": sel["line"],
            "open_sites": set(),
        }

    # OPEN walks its operand run, switching mode at each mode keyword. Only
    # operands that a SELECT declared are credited, which is what keeps a
    # stray word in an OPEN sentence from inventing a dataset.
    for line_no, sentence in sentences:
        upper = sentence.upper()
        anchor = 0
        while True:
            found = _OPEN_ANCHOR.search(upper, anchor)
            if not found:
                break
            anchor = found.end()
            at = line_no + upper.count("\n", 0, found.start())
            mode: str | None = None
            for token in upper[found.end() :].replace(",", " ").replace(".", " ").split():
                if token in _OPEN_MODES:
                    mode = token
                elif token in records and mode:
                    records[token]["modes"].add(mode)
                    records[token]["open_sites"].add((mode, at))

    out = []
    for rec in records.values():
        rec = dict(rec)
        rec["modes"] = sorted(rec["modes"])
        rec["open_sites"] = [list(site) for site in sorted(rec["open_sites"], key=lambda s: (s[1], s[0]))]
        rec["dsn"] = None
        rec["step_name"] = None
        out.append(rec)
    out.sort(key=lambda r: (r["line"], r["internal_name"]))
    return out


# #3694: `SIGN IS LEADING SEPARATE [CHARACTER]` / `TRAILING SEPARATE`: the sign takes a byte of its own.
# SIGN [IS] [LEADING | TRAILING] SEPARATE [CHARACTER] -- TRAILING when neither is coded. (SEPARATE is a reserved
# word of the DATA DIVISION's SIGN clause only.)
_SIGN_SEPARATE_CLAUSE = re.compile(r"(?:\b(LEADING)\s+|\bTRAILING\s+|\bSIGN\s+(?:IS\s+)?)SEPARATE\b", re.IGNORECASE)


def _sign_separate(window: str) -> int | None:
    """#3694: 1 for SIGN [TRAILING] SEPARATE, 2 for SIGN LEADING SEPARATE, None for an embedded sign."""
    m = _SIGN_SEPARATE_CLAUSE.search(window)
    if not m:
        return None
    return 2 if m.group(1) else 1


def _cobol_records(
    code_stream: str, decimal_comma: bool | None = None, section_copies: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """The DATA DIVISION item tree and FD record layouts of one COBOL file (#3246).

    #4457: `section_copies`, when given, is filled with the `COPY ... REPLACING` statements no entry
    carries (`copy_replacing` rides the entry a COPY follows; a COPY after a section header / FD, or
    before the first entry of one, follows none): {member, library, replacing, line, section, fd_name,
    after_ordinal} -- `after_ordinal` the entry above it (None when no entry of its window precedes it).

    #3911: `decimal_comma` is the file's DECIMAL-POINT IS COMMA (read from its SPECIAL-NAMES when None):
    a numeric VALUE keeps its comma as written (`12345,67`); the reader of the literal applies it.

    Each entry is a flat dict; the tree is rebuilt by the reader from `ordinal`
    and `parent_ordinal`, so the row order here IS the source order:

        {section, fd_name, ordinal, parent_ordinal, level, name, pic, usage,
         occurs_min, occurs_max, occurs_depending_on, redefines, value, line}

    A data description entry runs from its level number to the next one, capped
    at `_ENTRY_LIMIT`, so every clause is read inside one bounded window -- the
    same guard `_cobol_value_map` uses. Only entries between `DATA DIVISION` and
    `PROCEDURE DIVISION` are emitted; a copybook has neither header, so its bare
    `01`/`05` items are read from the whole stream. Nesting is by level number
    (a level opens a child of the nearest shallower level still open); `66`/`88`
    describe the item above them and never become a parent.
    """
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]
    if decimal_comma is None:
        decimal_comma = any(sn["clause"] == "DECIMAL-POINT" for sn in special_names(code_stream))

    def _line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    # The data-division window. A copybook (no headers) is read whole; a program
    # is read only between its own two division headers so a numbered PROCEDURE
    # construct can never be mistaken for a level number.
    dd_match = _DATA_DIVISION.search(code_stream)
    data_start = dd_match.end() if dd_match else 0
    proc_match = _PROCEDURE_DIVISION.search(code_stream, data_start)
    data_end = proc_match.start() if proc_match else len(code_stream)
    # #4245: a source may hold several programs (nested, or batch-compiled siblings -- DBB
    # epscsmrd.cbl has 13 PROGRAM-IDs), each with its own DATA DIVISION. Every program's
    # window is read, not only the first one's; the owning program is the PROGRAM-ID the
    # entry's line falls under (derivable from `line`, as galaxy_ir does for units).
    windows: list[tuple[int, int]] = []
    if dd_match:
        for dd in _DATA_DIVISION.finditer(code_stream):
            if windows and dd.start() < windows[-1][1]:
                continue
            nxt_proc = _PROCEDURE_DIVISION.search(code_stream, dd.end())
            windows.append((dd.end(), nxt_proc.start() if nxt_proc else len(code_stream)))
    else:
        windows.append((data_start, data_end))
    window_starts = [w[0] for w in windows]

    def _window_end(offset: int) -> int | None:
        """The end of the DATA DIVISION window holding `offset`, or None when it is in none."""
        i = bisect.bisect_right(window_starts, offset) - 1
        return windows[i][1] if i >= 0 and windows[i][0] <= offset < windows[i][1] else None

    # #3942: a copybook has no SPECIAL-NAMES -- DECIMAL-POINT IS COMMA belongs to the program that COPYs it.
    # A separator comma is a comma followed by a space, so `12345,67` can only be one literal: kept as
    # written, which is right in every program that includes it (the reader applies that program's point).
    keep_comma = decimal_comma or (dd_match is None and proc_match is None)

    # Section and FD markers, joined to the entries below them by position.
    sections = [(m.start(), m.group(1).upper()) for m in _SECTION_HEADER.finditer(code_stream)]
    fds = [(m.start(), m.group(1).upper()) for m in _FD_START.finditer(code_stream)]
    section_offsets = [s[0] for s in sections]
    fd_offsets = [f[0] for f in fds]

    def _context(offset: int) -> tuple[str | None, str | None]:
        """The (section, fd_name) in force at `offset`. fd only inside FILE SECTION."""
        s_idx = bisect.bisect_right(section_offsets, offset) - 1
        section = sections[s_idx][1] if s_idx >= 0 else None
        fd_name = None
        if section == "FILE":
            f_idx = bisect.bisect_right(fd_offsets, offset) - 1
            # The FD must fall inside the current FILE SECTION, not an earlier one.
            if f_idx >= 0 and fd_offsets[f_idx] >= section_offsets[s_idx]:
                fd_name = fds[f_idx][1]
        return section, fd_name

    # A level-number-looking line that continues an unfinished entry's VALUE
    # list is not a new item -- carddemo CSUTLDWY's `88 WS-VALID-MONTH VALUES` +
    # `1 THROUGH 12.` (#3452). Only a clear continuation is skipped (a THRU range,
    # or an entry left open after VALUE(S) or a comma): a missing period alone
    # still starts a new entry, as genapp's `03 CA-CUSPOL-REQUEST` + `05 ...`.
    unquoted = re.sub(r"'[^'\n]*'|\"[^\"\n]*\"", lambda m: " " * len(m.group(0)), code_stream)
    entries: list[re.Match] = []
    for m in _LEVEL_START.finditer(code_stream):
        unfinished = bool(entries) and not _ENTRY_END.search(unquoted, entries[-1].end(), m.start())
        if unfinished and (
            m.group(2).upper() in ("THRU", "THROUGH") or _OPEN_VALUE_LIST.search(unquoted, entries[-1].end(), m.start())
        ):
            continue
        entries.append(m)
    # #3816: a bare PIC N is USAGE NATIONAL (UTF-16) unless the compiler option NSYMBOL(DBCS) makes it DISPLAY-1
    is_dbcs = effective(compiler_options(code_stream)).get("NSYMBOL") == "DBCS"

    records: list[dict[str, Any]] = []
    entry_starts: list[tuple[int, int]] = []  # (offset, ordinal) of each entry, for the #4457 section COPYs
    captured: set[int] = set()  # offsets of the COPY statements an entry carries
    stack: list[tuple[int, int, str | None]] = []  # (level, ordinal, usage) of the open group items
    last_item_ordinal: int | None = None
    open_window: int | None = None

    for pos, level_match in enumerate(entries):
        start = level_match.start()
        entry_window_end = _window_end(start)
        if entry_window_end is None:
            continue
        if entry_window_end != open_window:
            # #4245: a new program's DATA DIVISION -- nothing of the previous program stays open.
            open_window, stack, last_item_ordinal = entry_window_end, [], None
        level = int(level_match.group(1))
        name = level_match.group(2).upper()
        # The entry body: from just after the name to the next level number -- or, for an unnamed entry
        # (#4246: `2 PIC X(40)`, an implicit FILLER), from the clause keyword the name position holds.
        body = level_match.end()
        if name in _IMPLICIT_FILLER_CLAUSES:
            name, body = "FILLER", level_match.start(2)
        stop = entries[pos + 1].start() if pos + 1 < len(entries) else len(code_stream)
        window = code_stream[body : min(stop, body + _ENTRY_LIMIT)]

        ordinal = len(records)
        if level in _CONDITION_LEVELS:
            parent_ordinal: int | None = last_item_ordinal
            parent_usage = stack[-1][2] if stack else None
        else:
            while stack and (stack[-1][0] >= level or level == 77):
                stack.pop()
            parent_ordinal = stack[-1][1] if stack else None
            parent_usage = stack[-1][2] if stack else None

        pic_match = _PIC_CLAUSE.search(window)
        pic = pic_match.group(1).rstrip(".") if pic_match else None
        # #3816: NATIONAL counts only in this entry's own text -- before the period that ends it and outside
        # quoted literals: it is also prose (NIST's `VALUE "... NATIONAL INSTITUTE ..."`) and a verb option
        # (`XML PARSE ... RETURNING NATIONAL`, which the last item's window runs on into).
        # #4329: so does every other usage -- the last DATA DIVISION entry's window runs into the PROCEDURE
        # DIVISION, where a `DISPLAY` verb or a `'BINARY'` literal became its USAGE (and `PIC 9(4)` sized
        # as 2 bytes). A usage is read only from the entry's own text too.
        entry = _ENTRY_END.split(_QUOTED.sub(lambda q: " " * len(q.group(0)), window), maxsplit=1)[0]
        usage: str | None
        if _NATIONAL_USAGE.search(entry):
            usage = "NATIONAL"
        else:
            usage_match = _USAGE_CLAUSE.search(entry)
            usage = usage_match.group(1).upper() if usage_match else None

        # #3816: PIC G is always DISPLAY-1 (DBCS); PIC N is NATIONAL unless NSYMBOL(DBCS).
        if usage is None and pic and _NATIONAL_PICTURE.fullmatch(pic.upper()):
            # (a real national picture only: GnuCOBOL's malformed `PIC USAGE BINARY-SHORT` has a G in it)
            usage = "DISPLAY-1" if "G" in pic.upper() or is_dbcs else "NATIONAL"
        # #4525: a group's USAGE applies to every item under it that has none of its own (IBM Enterprise
        # COBOL, COBOL 2002): `01 COMP-VARIABLES COMP.` + `05 CR-CNT PIC S9(4).` is a 2-byte binary, not
        # 4 zoned bytes. The nearest enclosing group's (effective) usage wins -- `parent_usage` is already
        # inherited itself -- so a nested group's own USAGE overrides an outer one for its members. A
        # 66 / 88 entry (no storage) keeps the #3816 shape: only a NATIONAL / DISPLAY-1 usage rides on it.
        # An inherited DISPLAY is the default anyway: it is not recorded, but it still stops an outer
        # group's usage (`01 G COMP.` + `05 S DISPLAY.` + `10 X PIC 9.` is one zoned byte).
        in_force = usage or parent_usage
        if (
            usage is None
            and parent_usage
            and parent_usage.upper() != "DISPLAY"
            and (level not in _CONDITION_LEVELS or parent_usage in ("NATIONAL", "DISPLAY-1"))
        ):
            usage = parent_usage

        if level not in _CONDITION_LEVELS:
            stack.append((level, ordinal, in_force))
            last_item_ordinal = ordinal

        occurs_match = _OCCURS_CLAUSE.search(window)
        occurs_min = occurs_max = None
        depending = None
        if occurs_match:
            occurs_min = int(occurs_match.group(1))
            occurs_max = int(occurs_match.group(2)) if occurs_match.group(2) else occurs_min
            dep_match = _DEPENDING_CLAUSE.search(window)
            depending = " ".join(dep_match.group(1).upper().split()) if dep_match else None
        redefines_match = _REDEFINES_CLAUSE.search(window)
        redefines = redefines_match.group(1).upper() if redefines_match else None
        # #4266: SYNC / JUSTIFIED / BLANK WHEN ZERO, and a 66 entry's RENAMES range
        sync_match = _SYNC_CLAUSE.search(entry)
        sync = ("SYNC " + sync_match.group(1).upper() if sync_match.group(1) else "SYNC") if sync_match else None
        renames_match = _RENAMES_CLAUSE.search(entry) if level == 66 else None
        renames = None
        if renames_match:
            renames = _renames_operand(renames_match.group(1))
            if renames_match.group(2):
                renames += " THRU " + _renames_operand(renames_match.group(2))
        value_match = _VALUE_CLAUSE.search(window)
        value = None
        if value_match:
            if value_match.group(2) is not None or value_match.group(3) is not None:
                # A quoted literal is kept verbatim (it may legitimately end in a period).
                value = value_match.group(2) if value_match.group(2) is not None else value_match.group(3)
                if "\n" in value:
                    # #4391: a nonnumeric literal continued onto the next line(s) (`-` in column 7)
                    group = 2 if value_match.group(2) is not None else 3
                    value = _continued_literal(code_stream, body + value_match.start(group) - 1) or value
                if value_match.group(1):
                    # #4354: a prefixed literal (G / N / NX / X / B / Z) keeps its prefix and quotes, so it
                    # is not mistaken for a plain character literal of the same body.
                    quote = "'" if value_match.group(2) is not None else '"'
                    value = value_match.group(1) + quote + value + quote
            else:
                # A bareword numeric / figurative constant: strip the clause-terminating
                # period the character class swallowed (`VALUE 0.` -> `0`, not `0.`).
                value = value_match.group(4).rstrip(".")
                fraction = _COMMA_FRACTION.match(window, value_match.end(4)) if keep_comma else None
                if fraction and _NUMERIC_BAREWORD.fullmatch(value_match.group(4)):
                    value += fraction.group(0)  # #3911: `12345,67` -- the comma is the decimal point

        # #3355: the copybook(s) that expand right after this entry. Searched only
        # up to the next section header / FD and the PROCEDURE DIVISION, so a
        # section-level `LINKAGE SECTION.` + `COPY X.` (a COPY that belongs to no
        # entry) and a procedure-division COPY are never attributed to the entry
        # above them.
        copy_stop = min(stop, level_match.end() + _ENTRY_LIMIT, entry_window_end)
        for offsets in (section_offsets, fd_offsets):
            nxt = bisect.bisect_right(offsets, level_match.end())
            if nxt < len(offsets):
                copy_stop = min(copy_stop, offsets[nxt])
        copy_window = code_stream[level_match.end() : max(copy_stop, level_match.end())]
        copy_matches = list(_COPY_IN_ENTRY.finditer(copy_window))
        copy_members = [m.group(1).upper() for m in copy_matches]
        entry_starts.append((start, ordinal))
        captured.update(level_match.end() + m.start() for m in copy_matches)
        # #4265: the library-name a COPY names (`COPY DATEWS IN SHRCPY`), "" when none, per member above
        copy_libraries = [
            (lib.group(1).upper() if (lib := _COPY_LIBRARY.match(copy_window, m.end())) else "") for m in copy_matches
        ]
        # #4265: each COPY's REPLACING operands, [[from, to], ...] as written (pseudo-text without its
        # `==` delimiters), or None when the COPY replaces nothing.
        copy_replacing = [_copy_replacing(copy_window, m.end()) for m in copy_matches]

        section, fd_name = _context(start)
        records.append(
            {
                "section": section,
                "fd_name": fd_name,
                "ordinal": ordinal,
                "parent_ordinal": parent_ordinal,
                "level": level,
                "name": name,
                "pic": pic,
                "usage": usage,
                "occurs_min": occurs_min,
                "occurs_max": occurs_max,
                "occurs_depending_on": depending,
                "redefines": redefines,
                "value": value,
                "line": _line_of(start),
                # Presence-keyed: an entry with no COPY after it keeps its pre-#3355 shape.
                **({"copy_members": ",".join(copy_members)} if copy_members else {}),
                # #4265: presence-keyed -- only when a COPY names its library.
                **({"copy_libraries": ",".join(copy_libraries)} if any(copy_libraries) else {}),
                # #4265: presence-keyed likewise -- only when a COPY replaces something.
                **({"copy_replacing": json.dumps(copy_replacing)} if any(copy_replacing) else {}),
                # #3694: presence-keyed likewise -- only a SEPARATE sign is recorded.
                # (1 a TRAILING separate sign, 2 a LEADING one)
                **({"sign_separate": _sign_separate(window)} if _sign_separate(window) else {}),
                # #4266: presence-keyed likewise -- an entry without the clause keeps its pre-#4266 shape.
                **({"sync": sync} if sync else {}),
                **({"justified": True} if _JUSTIFIED_CLAUSE.search(entry) else {}),
                **({"blank_when_zero": True} if _BLANK_WHEN_ZERO_CLAUSE.search(entry) else {}),
                **({"renames": renames} if renames else {}),
            }
        )
    if section_copies is not None:
        offsets = [e[0] for e in entry_starts]
        for w_start, w_end in windows:
            for m in _COPY_IN_ENTRY.finditer(code_stream, w_start, w_end):
                if m.start() in captured:
                    continue
                # #5618: a plain COPY no entry carries is recorded too, `replacing` empty (the reader applies
                # only a REPLACING); it was dropped, so a copybook named before the first entry had no row.
                replacing = _copy_replacing(code_stream, m.end())
                lib = _COPY_LIBRARY.match(code_stream, m.end())
                section, fd_name = _context(m.start())
                above = bisect.bisect_left(offsets, m.start()) - 1
                section_copies.append(
                    {
                        "member": m.group(1).upper(),
                        "library": lib.group(1).upper() if lib else "",
                        "replacing": json.dumps(replacing) if replacing else "",
                        "line": _line_of(m.start()),
                        "section": section,
                        "fd_name": fd_name,
                        "after_ordinal": entry_starts[above][1]
                        if above >= 0 and entry_starts[above][0] >= w_start
                        else None,
                    }
                )
        # #5618: a COPY in a PROCEDURE DIVISION (paragraph text, `COPY "pd-level.cpy".`) is outside every
        # data window; recorded with section PROCEDURE so the statement and its copybook edge are not lost.
        proc_starts = [pm.start() for pm in _PROCEDURE_DIVISION.finditer(code_stream)]
        for m in _COPY_IN_ENTRY.finditer(code_stream):
            if _window_end(m.start()) is not None or not bisect.bisect_right(proc_starts, m.start()):
                continue
            replacing = _copy_replacing(code_stream, m.end())
            lib = _COPY_LIBRARY.match(code_stream, m.end())
            section_copies.append(
                {
                    "member": m.group(1).upper(),
                    "library": lib.group(1).upper() if lib else "",
                    "replacing": json.dumps(replacing) if replacing else "",
                    "line": _line_of(m.start()),
                    "section": "PROCEDURE",
                    "fd_name": None,
                    "after_ordinal": None,
                }
            )
    return records


# ---- #3250: PL/I DECLARE structures -----------------------------------------
# A PL/I `DECLARE`d structure is the direct analog of a COBOL record layout: a
# level-number hierarchy of named items with attributes. The same `record_data`
# spine carries it; the columns map where the meaning is the same and the full
# attribute text rides in `attributes` for everything that has no COBOL home:
#
#   level_number        <- level (a level-less declaration is level 1)
#   pic                 <- the PICTURE string, unquoted
#   usage               <- the data type as written, in canonical order:
#                          `FIXED DEC(7,2)`, `CHAR(10) VARYING`, `BIT(1)`, `POINTER`
#   section             <- the root's storage class as written
#                          (STATIC / AUTOMATIC / BASED / CONTROLLED), else None
#   occurs_min/max      <- the first dimension's extent; occurs_depending_on <- REFER
#   redefines           <- DEFINED/DEF base (BASED names a pointer, not an item)
#   value               <- INIT/INITIAL/VALUE content
#   attributes          <- every attribute but INIT, whitespace-collapsed
#
# Names are PL/I identifiers (`_ID` in pli.py): letters, digits, `_@#$` and the
# national letters real source uses (navikt/DSF: `DATO_ÅMD`). `\w` is Unicode on
# a str pattern. `*` is the unnamed (filler) member.
_PLI_NAME = re.compile(r"(?:[^\W\d]|[@#$])[\w@#$]*|\*")
_PLI_LEVEL = re.compile(r"(\d{1,3})(?=[ \t\r\n(])")
_PLI_DECLARE = re.compile(r"(?:DCL|DECLARE)(?![\w@#$])", re.I)
# A preprocessor procedure (`%NAME: PROCEDURE ...; ... %END;`) runs at compile
# time; a DECLARE inside it declares a macro variable, not program storage.
_PLI_MACRO_PROC = re.compile(r"%[ \t\r\n]*[\w@#$]+[ \t\r\n]*:[ \t\r\n]*PROC(?:EDURE)?(?![\w@#$])", re.I)
_PLI_MACRO_END = re.compile(r"%[ \t\r\n]*END(?![\w@#$])", re.I)
# `%INCLUDE M` / `%INCLUDE SYSLIB(M)` inside a declaration (#3728): M supplies members.
_PLI_INCLUDE = re.compile(r"%[ \t\r\n]*INCLUDE[ \t\r\n]+(?:[\w@#$]+[ \t\r\n]*\([ \t\r\n]*)?([\w@#$]+)", re.I)
# A member that is a declaration FRAGMENT -- level-numbered items with no DCL of their
# own, spliced into the declaration that %INCLUDEs it (#3728).
_PLI_FRAGMENT = re.compile(r"\d{1,3}[ \t\r\n]+(?:[^\W\d]|[@#$(*])")
# Fixed-format source carries a sequence number in columns 73-80 (navikt/DSF:
# `00000110`). Blanked in place so offsets and line numbers are unchanged. A line
# over 80 columns is free-format and left alone.
_PLI_SEQ_FIELD = re.compile(r"\A[ \t\u3000]*[A-Z" + NATIONAL + r"]{0,4}[0-9]{2,8}[ \t\u3000]*", re.I)
# PRISM removes a comment but not the sequence number after it, so a line such as
# `2 X CHAR(1), /* note */ 00000160` leaves the number at a column other than 73.
# It then sits alone before a newline at the start of the next item or statement --
# several in a row when consecutive lines each lost a comment.
_PLI_LEADING_SEQ = re.compile(r"[ \t\r\n]*[A-Z" + NATIONAL + r"]{0,4}[0-9]{2,8}[ \t\u3000]*(?=\r?\n)", re.I)
# Canonical spellings of the attribute keywords this reader interprets.
_PLI_SYNONYMS = {
    "CHARACTER": "CHAR",
    "DECIMAL": "DEC",
    "BINARY": "BIN",
    "PICTURE": "PIC",
    "INITIAL": "INIT",
    "DEFINED": "DEF",
    "PTR": "POINTER",
    "AUTO": "AUTOMATIC",
    "CTL": "CONTROLLED",
    "VAR": "VARYING",
    "DIMENSION": "DIM",
    "COND": "CONDITION",
    "WCHAR": "WIDECHAR",
}
_PLI_STORAGE_CLASSES = ("STATIC", "AUTOMATIC", "BASED", "CONTROLLED")
_PLI_STRING_TYPES = ("CHAR", "BIT", "GRAPHIC", "WIDECHAR", "UCHAR")
_PLI_LOCATOR_TYPES = ("POINTER", "OFFSET", "HANDLE", "AREA", "LABEL")
# Declarations that are not data: a file constant, a builtin, a condition, a
# generic or an entry constant (an ENTRY VARIABLE is data), a named FORMAT.
_PLI_NOT_DATA = frozenset({"FILE", "BUILTIN", "CONDITION", "GENERIC", "ENTRY", "RETURNS", "FORMAT"})


def _pli_blank_sequence_fields(code_stream: str) -> str:
    """Columns 73-80 blanked on every fixed-format line that carries a sequence number."""
    lines = code_stream.split("\n")
    for idx, line in enumerate(lines):
        body = line.rstrip("\r")
        if 72 < len(body.rstrip()) <= 80 and _PLI_SEQ_FIELD.fullmatch(body[72:]):
            lines[idx] = body[:72] + " " * (len(line) - 72)
    return "\n".join(lines)


def _pli_skip_leading(text: str) -> int:
    """The index of the first real character: past whitespace and any orphaned
    sequence numbers (one match per line, so the loop is linear)."""
    i = 0
    while True:
        lead = _PLI_LEADING_SEQ.match(text, i)
        if not lead:
            break
        i = lead.end()
    while i < len(text) and text[i].isspace():
        i += 1
    return i


def _pli_split(text: str, sep: str) -> list[tuple[int, str]]:
    """(offset, piece) for `text` split on `sep` outside quotes and parentheses."""
    pieces: list[tuple[int, str]] = []
    depth = 0
    quote: str | None = None
    start = 0
    for i, ch in enumerate(text):
        if quote is not None:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif ch == sep and depth == 0:
            pieces.append((start, text[start:i]))
            start = i + 1
    pieces.append((start, text[start:]))
    return pieces


def _pli_balanced(text: str, open_at: int) -> int:
    """The index just past the `)` closing the `(` at `open_at` (quote-aware), or len(text)."""
    depth = 0
    quote: str | None = None
    for i in range(open_at, len(text)):
        ch = text[i]
        if quote is not None:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return len(text)


def _pli_upper(text: str) -> str:
    """Upper-cased outside quoted literals, whitespace runs collapsed to one space
    and dropped just inside parentheses (`POS( 4)` reads `POS(4)`)."""
    out: list[str] = []
    quote: str | None = None
    for ch in text:
        if quote is not None:
            out.append(ch)
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
            out.append(ch)
        elif ch.isspace():
            if out and out[-1] not in " (":
                out.append(" ")
        else:
            if ch == ")" and out and out[-1] == " ":
                out.pop()
            out.append(ch.upper())
    return "".join(out).strip()


def _pli_tokens(text: str) -> list[str]:
    """The attribute tokens of one item: whitespace-separated outside quotes and
    parentheses, with a `(...)` or quoted operand glued to its keyword so `CHAR (10)`
    and `PIC '999'` read like `CHAR(10)` and `PIC'999'`."""
    raw: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    for ch in text:
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif ch.isspace() and depth == 0:
            if buf:
                raw.append("".join(buf))
                buf = []
            continue
        buf.append(ch)
    if buf:
        raw.append("".join(buf))
    tokens: list[str] = []
    for tok in raw:
        if tokens and tok[0] in "('\"":
            tokens[-1] += tok
        else:
            tokens.append(tok)
    # A bare number is a sequence field a removed comment left mid-item, never an
    # attribute (every PL/I attribute is a keyword, optionally with an operand).
    return [_pli_upper(t) for t in tokens if not t.isdigit()]


def _pli_unquote(literal: str) -> str | None:
    """The body of a single quoted literal (`''` folded to `'`), or None if it is not one."""
    literal = literal.strip()
    if len(literal) >= 2 and literal[0] in "'\"" and literal[-1] == literal[0]:
        body = literal[1:-1]
        doubled = literal[0] * 2
        if literal[0] not in body.replace(doubled, ""):
            return body.replace(doubled, literal[0])
    return None


def _pli_extent(dims: str) -> tuple[int | None, str | None]:
    """(extent, REFER name) of the first dimension of a `(...)` dimension list."""
    first = _pli_split(dims, ",")[0][1].strip()
    refer = None
    refer_at = re.search(r"(?<![\w@#$])REFER[ \t\r\n]*\(", first, re.I)
    if refer_at:
        close = _pli_balanced(first, refer_at.end() - 1)
        refer = first[refer_at.end() : close - 1].strip().upper() or None
        first = first[: refer_at.start()].strip()
    bounds = [b.strip() for _, b in _pli_split(first, ":")]
    try:
        if len(bounds) == 2:
            return int(bounds[1]) - int(bounds[0]) + 1, refer
        return int(bounds[0]), refer
    except ValueError:
        return None, refer


def _pli_item_attributes(tokens: list[str]) -> dict[str, Any] | None:
    """The record_data fields of one item from its attribute tokens, or None when
    the declaration is not data (a FILE, BUILTIN, CONDITION, ENTRY constant ...)."""
    parsed: list[tuple[str, str]] = []
    for tok in tokens:
        m = re.match(r"[A-Z" + NATIONAL + r"_]+", tok)
        keyword = m.group(0) if m else ""
        parsed.append((_PLI_SYNONYMS.get(keyword, keyword), tok[len(keyword) :]))
    keywords = {k for k, _ in parsed}
    if keywords & _PLI_NOT_DATA and "VARIABLE" not in keywords:
        return None

    scale = base = precision = None
    string_type = varying = locator = pic = value = redefines = section = None
    dims = None
    kept: list[str] = []
    skip_next = False
    for pos, (keyword, operand) in enumerate(parsed):
        if skip_next:
            skip_next = False
            kept.append(tokens[pos])
            continue
        if keyword in ("INIT", "VALUE"):
            value = operand.strip()
            if value.startswith("(") and value.endswith(")"):
                value = value[1:-1].strip()
            unquoted = _pli_unquote(value)
            value = unquoted if unquoted is not None else (value or None)
            continue
        kept.append(tokens[pos])
        if keyword in ("FIXED", "FLOAT"):
            scale = keyword
            precision = precision or (operand or None)
        elif keyword in ("DEC", "BIN"):
            base = keyword
            precision = precision or (operand or None)
        elif keyword in _PLI_STRING_TYPES and string_type is None:
            string_type = keyword + operand
        elif keyword in ("VARYING", "VARYINGZ"):
            varying = keyword
        elif keyword in _PLI_LOCATOR_TYPES and locator is None:
            locator = keyword + operand
        elif keyword == "PIC":
            pic = _pli_unquote(operand)
        elif keyword == "DEF":
            target = operand.strip()[1:-1] if operand.strip().startswith("(") else ""
            if not target and pos + 1 < len(parsed):
                target, skip_next = tokens[pos + 1], True
            name = re.match(r"[\w@#$.]+", target.strip())
            redefines = name.group(0).upper() if name else None
        elif keyword == "DIM" and operand.startswith("("):
            dims = operand[1:-1]
        if keyword in _PLI_STORAGE_CLASSES and section is None:
            section = keyword

    if scale or base:
        usage: str | None = " ".join(x for x in (scale, base) if x) + (precision or "")
    elif string_type:
        usage = string_type + (f" {varying}" if varying else "")
    else:
        usage = locator
    return {
        "usage": usage,
        "pic": pic,
        "value": value,
        "redefines": redefines,
        "section": section,
        "dims": dims,
        "attributes": " ".join(kept),
    }


def _pli_items(body: str) -> list[tuple[int, int | None, str, str | None, list[str]]]:
    """Split one DECLARE body into (offset, level, name, dims, attribute tokens) items.

    A factored declaration (`DCL (A, B) CHAR(5)`, `2 (X, Y) FIXED BIN`) expands to
    one item per name sharing the outer attributes. A macro-built name (`DCL
    FIELD%;J ...`) is not an item this file declares. A `%INCLUDE` standing in for
    members (navikt/DSF: `DCL 1 B01 BASED(P), %INCLUDE P0019921;`) is not one either:
    it comes back as a marker, (offset, None, "%INCLUDE", member, []), where it sits
    (#3728).
    """
    out: list[tuple[int, int | None, str, str | None, list[str]]] = []
    for offset, piece in _pli_split(body, ","):
        i = _pli_skip_leading(piece)
        if i >= len(piece):
            continue
        if piece[i] == "%":
            include = _PLI_INCLUDE.match(piece, i)
            if include:
                out.append((offset + i, None, "%INCLUDE", include.group(1).upper(), []))
            continue
        level = None
        level_match = _PLI_LEVEL.match(piece, i)
        if level_match:
            level = int(level_match.group(1))
            i = level_match.end()
            while i < len(piece) and piece[i].isspace():
                i += 1
        names: list[tuple[int, str, list[str]]] = []
        if i < len(piece) and piece[i] == "(":
            close = _pli_balanced(piece, i)
            for inner_offset, part in _pli_split(piece[i + 1 : close - 1], ","):
                part_tokens = _pli_tokens(part)
                if part_tokens and _PLI_NAME.fullmatch(part_tokens[0]):
                    names.append((i + 1 + inner_offset, part_tokens[0], part_tokens[1:]))
            i = close
        else:
            name_match = _PLI_NAME.match(piece, i)
            if not name_match:
                continue
            if piece[name_match.end() : name_match.end() + 1] == "%":
                continue
            names.append((i, name_match.group(0).upper(), []))
            i = name_match.end()
        while i < len(piece) and piece[i].isspace():
            i += 1
        dims = None
        if i < len(piece) and piece[i] == "(":
            close = _pli_balanced(piece, i)
            dims = piece[i + 1 : close - 1]
            i = close
        outer = _pli_tokens(piece[i:])
        dims_text = f"({_pli_upper(dims)})" if dims is not None else None
        for name_offset, name, inner in names:
            tokens = ([dims_text] if dims_text else []) + inner + outer
            out.append((offset + name_offset, level, name, dims, tokens))
    return out


def _pli_records(code_stream: str) -> list[dict[str, Any]]:
    """The DECLAREd data items of one PL/I file as a record tree (#3250).

    Same flat, source-ordered shape as `_cobol_records` (the reader rebuilds the
    tree from `ordinal`/`parent_ordinal`), plus `attributes`. Every data
    declaration is an item -- a level-less scalar is a level-1 root, the PL/I
    analog of a COBOL 77 -- and a structure's members nest by level number. The
    root's storage class is its members' `section` (PL/I allows it only on
    level 1). Statements are accumulated to their `;` outside quotes first, so
    every pattern runs inside one bounded statement, the same reason the COBOL
    walker reads whole sentences. Block scope is not modelled: two procedures
    declaring the same name yield two roots, in source order.
    """
    text = _pli_blank_sequence_fields(code_stream)
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]

    def _line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    records: list[dict[str, Any]] = []
    in_macro = False
    first = True
    for start, statement in _pli_split(text, ";"):
        i = _pli_skip_leading(statement)
        head = statement[i:]
        if in_macro:
            in_macro = not _PLI_MACRO_END.match(head)
            continue
        if _PLI_MACRO_PROC.match(head):
            in_macro = True
            continue
        if not head.strip() or head.startswith("%"):
            continue
        declare = _PLI_DECLARE.match(head)
        # #3728: a member that opens with level-numbered items is a declaration fragment;
        # its items are recorded with section `%INCLUDE`, for the includer to splice in.
        fragment = first and not declare and _PLI_FRAGMENT.match(head) is not None
        first = False
        if not declare and not fragment:
            continue
        body_start = start + i + (declare.end() if declare else 0)
        statement_first = len(records)
        stack: list[tuple[int, int, str | None]] = []  # (level, ordinal, root storage class)
        for offset, level, name, dims, tokens in _pli_items(text[body_start : start + len(statement)]):
            if name == "%INCLUDE":  # #3728: the member expands right after the item before it
                if len(records) > statement_first:
                    prev = records[-1].get("copy_members")
                    records[-1]["copy_members"] = f"{prev},{dims}" if prev else dims
                continue
            fields = _pli_item_attributes(tokens)
            if fields is None:
                continue
            level = level or 1
            while stack and stack[-1][0] >= level:
                stack.pop()
            parent_ordinal = stack[-1][1] if stack else None
            section = "%INCLUDE" if fragment else stack[0][2] if stack else fields["section"]
            ordinal = len(records)
            stack.append((level, ordinal, section))
            occurs = depending = None
            first_dims = dims if dims is not None else fields["dims"]
            if first_dims is not None:
                occurs, depending = _pli_extent(first_dims)
            records.append(
                {
                    "section": section,
                    "fd_name": None,
                    "ordinal": ordinal,
                    "parent_ordinal": parent_ordinal,
                    "level": level,
                    "name": name,
                    "pic": fields["pic"],
                    "usage": fields["usage"],
                    "occurs_min": occurs,
                    "occurs_max": occurs,
                    "occurs_depending_on": depending,
                    "redefines": fields["redefines"],
                    "value": fields["value"],
                    "attributes": fields["attributes"] or None,
                    "line": _line_of(body_start + offset),
                }
            )
    return records


def _jcl_operand_field(text: str) -> str:
    """The operand field of one JCL line: everything up to the first blank that
    is not inside apostrophes. What follows that blank is a comment
    (`// SET HLQ='IBMUSER'   *TSO USER ID`), never an operand (#3345)."""
    quoted = False
    for idx, ch in enumerate(text):
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch in " \t":
            return text[:idx]
    return text


def _jcl_statements(code_stream: str) -> list[tuple[int, str, str, str]]:
    """Logical JCL statements as (line, name, operation, operands).

    A JCL statement continues onto the next `//` line when its operand field
    ends in a comma, so `//DD1 DD DSN=X,\\n//  UNIT=SYSDA` is one statement.
    In-stream payload (a line not starting with `//`) ends any continuation:
    it is data, not JCL, and jcl.py's own rules anchor the same way -- but it
    ENDS the statement, it does not discard it. An empty line is a `//*` comment
    PRISM blanked, so it neither ends nor breaks a continuation: `//S EXEC
    PGM=X,` / `//* note` / `//  PARM=Y` is still one EXEC. Only the operand FIELD
    is kept: a comment after it (`//P PROC M=,   NAME - REQUIRED`) neither hides
    the continuing comma nor joins the operands (#3345).
    """
    statements: list[tuple[int, str, str, str]] = []
    pending: list | None = None

    for idx, line in enumerate(code_stream.split("\n"), start=1):
        stripped = line.rstrip()
        if not stripped:
            continue
        if not stripped.startswith("//"):
            if pending:
                statements.append(tuple(pending))
            pending = None
            continue
        if stripped.startswith("//*"):
            continue

        match = _JCL_STATEMENT.match(stripped)
        if match and match.group(2).upper() not in {"DD", "EXEC", "JOB", "PROC", "PEND", "SET", "INCLUDE", "JCLLIB"}:
            match = None

        if match:
            if pending:
                statements.append(tuple(pending))
            operands = _jcl_operand_field((match.group(3) or "").strip())
            pending = [idx, match.group(1).upper(), match.group(2).upper(), operands]
            if not operands.endswith(","):
                statements.append(tuple(pending))
                pending = None
        elif pending:
            # A continuation line: `//` then blanks then more operands.
            continued = _jcl_operand_field(stripped[2:].strip())
            pending[3] = pending[3] + continued
            if not continued.endswith(","):
                statements.append(tuple(pending))
                pending = None

    if pending:
        statements.append(tuple(pending))
    return statements


def _jcl_operands(field: str) -> list[tuple[str | None, str]]:
    """One operand field split on its top-level commas into (KEY, value) pairs.

    Commas inside apostrophes or parentheses do not split
    (`SPACE1='SYSALLDA,SPACE=(CYL,(1,1))'`). A positional operand (the procedure
    name in `EXEC MYPROC,HLQ=X`) comes back with a None key.
    """
    parts: list[str] = []
    depth = 0
    quoted = False
    start = 0
    for idx, ch in enumerate(field):
        if ch == "'":
            quoted = not quoted
        elif quoted:
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(field[start:idx])
            start = idx + 1
    parts.append(field[start:])

    out: list[tuple[str | None, str]] = []
    for part in parts:
        key = _JCL_OPERAND_KEY.match(part)
        if key:
            out.append((key.group(1).upper(), part[key.end() :]))
        elif part:
            out.append((None, part))
    return out


def _jcl_unquote(value: str) -> str:
    """`'IBMUSER'` -> `IBMUSER`, with `''` read as one apostrophe."""
    if len(value) >= 2 and value.startswith("'") and value.endswith("'"):
        return value[1:-1].replace("''", "'")
    return value


def _jcl_symbol_table(operands: str, keep_null: bool) -> dict[str, str]:
    """The `NAME=value` symbol assignments of one SET / PROC / EXEC operand field.

    `keep_null` decides what `NAME=` (a null value) means. On SET and on an EXEC
    override it nullifies the symbol, which is a real value. On a PROC statement
    it is the "caller must supply this" convention (`//BLDBAT PROC MEM=,HLQ=`),
    so it is left undefined rather than silently substituting nothing.
    """
    table: dict[str, str] = {}
    for key, value in _jcl_operands(operands):
        if not key or "." in key or len(key) > 8:
            continue
        if value == "" and not keep_null:
            continue
        table[key] = _jcl_unquote(value)
    return table


def _jcl_substitute(text: str, table: dict[str, str], depth: int = 0) -> tuple[str, bool]:
    """`text` with every `&SYM`/`&SYM.` replaced from `table`, and whether every
    reference resolved. A symbol's value is itself resolved (a PROC default may
    name another symbol) up to `_JCL_RESOLVE_DEPTH`; a missing symbol, a `&&`
    and a chain that runs too deep each leave the reference as written."""
    complete = True

    def _replace(match: "re.Match[str]") -> str:
        nonlocal complete
        name = (match.group(1) or "").upper()
        if not name or name not in table or depth >= _JCL_RESOLVE_DEPTH:
            complete = False
            return match.group(0)
        value, ok = _jcl_substitute(table[name], table, depth + 1)
        if not ok:
            complete = False
        return value

    return _JCL_SYMBOL_REF.sub(_replace, text), complete


def _jcl_resolve_dsn(dsn: str, table: dict[str, str]) -> str | None:
    """The DSN with its symbols substituted, or None unless every one resolved.

    After substitution JCL re-reads the operand, so a blank or comma a value
    carried ends the DSN (`SET MACLIB='SYS1.MACLIB   '` -> `SYS1.MACLIB`)."""
    text, complete = _jcl_substitute(dsn, table)
    if not complete:
        return None
    resolved = re.split(r"[ \t,]", text, maxsplit=1)[0].upper()
    return resolved or None


def _jcl_resolve_datasets(
    job_rows: list[tuple[dict[str, Any], dict[str, str]]],
    procs: list[dict[str, Any]],
) -> None:
    """Sets `dsn_resolved`/`dsn_resolution` on every JCL DD binding (#3345).

    `dsn` itself is never touched: it stays the DSN as written. `dsn_resolution`:

      literal       no symbol in the DSN; `dsn_resolved` is the DSN.
      resolved      every symbol resolved from this file -- job-level SETs, or an
                    in-stream PROC every one of whose in-file invocations agrees.
      proc_default  a PROC's DD resolved only through the PROC's own defaults
                    (a cataloged-PROC member, or an in-stream PROC this file never
                    invokes): a caller in another member may override them.
      ambiguous     an in-stream PROC invoked here with values that disagree.
      unresolved    some symbol has no value in this file (a system symbol such as
                    `&SYSUID`, or a value only a cross-member caller supplies).

    Precedence inside a procedure is EXEC override > PROC default > SET.
    """

    def _mark(row: dict[str, Any], resolved: str | None, status: str) -> None:
        row["dsn_resolved"] = resolved
        row["dsn_resolution"] = status

    for row, table in job_rows:
        if "&" not in row["dsn"]:
            _mark(row, row["dsn"], "literal")
            continue
        resolved = _jcl_resolve_dsn(row["dsn"], table)
        _mark(row, resolved, "resolved" if resolved else "unresolved")

    for proc in procs:
        for row, local_sets in proc["rows"]:
            if "&" not in row["dsn"]:
                _mark(row, row["dsn"], "literal")
                continue
            if not proc["invocations"]:
                table = {**proc["job_sets"], **local_sets, **proc["defaults"]}
                resolved = _jcl_resolve_dsn(row["dsn"], table)
                _mark(row, resolved, "proc_default" if resolved else "unresolved")
                continue
            results = {
                _jcl_resolve_dsn(row["dsn"], {**job_sets, **local_sets, **proc["defaults"], **overrides})
                for job_sets, overrides in proc["invocations"]
            }
            if None in results:
                _mark(row, None, "unresolved")
            elif len(results) > 1:
                _mark(row, None, "ambiguous")
            else:
                _mark(row, results.pop(), "resolved")


# #3710: what a runner step runs is a program the job runs. A load module -- RUN
# PROGRAM, TSO CALL, DFSRRC00's program -- is an `EXEC PGM` call site of its own (form
# `runner`, operand the runner and how), so the call graph, reachability and
# completeness see it; a TSO EXEC of a REXX / CLIST exec is not a program call and
# rides on the STEP row only.
_RUNNER_CALL_VIAS = frozenset({"RUN PROGRAM", "TSO CALL", "DFSRRC00"})


def _attach_runner_targets(boundary: dict[str, Any], targets: list[dict[str, Any]]) -> None:
    """The STEP rows gain `runs` / `runs_via` (comma-joined, in order) and `systsin_member`;
    each load-module target becomes an `EXEC PGM` call row."""
    by_line: dict[int, list[dict[str, Any]]] = {}
    for t in targets:
        by_line.setdefault(t["line"], []).append(t)
        if t["program"] and t["via"] in _RUNNER_CALL_VIAS:
            boundary["calls"].append(
                {
                    "verb": "EXEC PGM",
                    "form": "runner",
                    "operand": f"{t['runner']} {t['via']}",
                    "target": t["program"],
                    "line": t["at"],
                }
            )
    for row in boundary.get("job_flow", []):
        mine = by_line.get(row["line"]) if row.get("kind") == "STEP" else None
        if not mine:
            continue
        ran = [t for t in mine if t["program"]]
        if ran:
            row["runs"] = ",".join(t["program"] for t in ran)
            row["runs_via"] = ",".join(t["via"] for t in ran)
        elif any(t["via"] == "TSO commands" for t in mine):
            row["runs_via"] = "TSO commands"  # SYSTSIN holds commands only
        member = next((t["member"] for t in mine if t["member"]), None)
        if member:
            row["systsin_member"] = member


def _jcl_boundary(code_stream: str) -> dict[str, list[dict[str, Any]]]:
    """JCL `EXEC PGM=` steps and the `DD` statements that bind a ddname to a dataset.

    #3345: alongside the walk it keeps the file's symbol tables -- job-level
    `SET`s in source order, each PROC's defaults and in-body SETs, and every
    in-file invocation of an in-stream PROC with its EXEC overrides -- so each
    binding's DSN can be resolved once the whole file has been read.
    """
    calls: list[dict[str, Any]] = []
    datasets: list[dict[str, Any]] = []
    step = ""
    last_dd = ""
    job_seen = False
    job_sets: dict[str, str] = {}
    job_rows: list[tuple[dict[str, Any], dict[str, str]]] = []
    procs: list[dict[str, Any]] = []
    procs_by_name: dict[str, dict[str, Any]] = {}
    current: dict[str, Any] | None = None

    for line, name, operation, operands in _jcl_statements(code_stream):
        if operation == "JOB":
            job_seen = True
        elif operation == "SET":
            # A SET value is substituted when the SET is read, against what is
            # in effect then -- so `SET HLQ=&HLQ..X` cannot refer to itself.
            scope = current["sets"] if current is not None else job_sets
            for key, value in _jcl_symbol_table(operands, keep_null=True).items():
                scope[key] = _jcl_substitute(value, {**job_sets, **scope})[0]
        elif operation == "PROC":
            # A PROC before any JOB is a cataloged-procedure member; after one it
            # is in-stream and ends at PEND.
            current = {
                "defaults": _jcl_symbol_table(operands, keep_null=False),
                "sets": {},
                "rows": [],
                "invocations": [],
                "instream": job_seen,
                "job_sets": dict(job_sets),
            }
            procs.append(current)
            if name and job_seen:
                procs_by_name[name] = current
            step = ""
            last_dd = ""
        elif operation == "PEND":
            current = None
            step = ""
            last_dd = ""
        elif operation == "EXEC":
            step = name
            last_dd = ""
            pgm = _JCL_EXEC_PGM.search(operands)
            if pgm:
                target = pgm.group(1).upper()
                calls.append(
                    {
                        "verb": "EXEC PGM",
                        "form": "literal",
                        "operand": target,
                        "target": target,
                        "line": line,
                    }
                )
            elif (named := _JCL_EXEC_PGM_SYMBOL.search(operands)) is not None:
                held: dict[str, Any] = {"dsn": named.group(1).upper()}
                calls.append({"verb": "EXEC PGM", "form": "symbolic", "operand": held["dsn"], "line": line, "": held})
                if current is not None:
                    current["rows"].append((held, dict(current["sets"])))
                else:
                    job_rows.append((held, dict(job_sets)))
            elif (built := _JCL_EXEC_PGM_BACKREF.search(operands)) is not None:
                step_dd = (built.group(1).upper(), built.group(2).upper())
                # the last DD of that name before this step
                held = next((d for d in reversed(datasets) if (d["step_name"], d["dd_name"]) == step_dd), {})
                operand = f"*.{step_dd[0]}.{step_dd[1]}"
                calls.append({"verb": "EXEC PGM", "form": "backref", "operand": operand, "line": line, "": held})
            elif current is None:
                ops = _jcl_operands(operands)
                proc_name = next((v for k, v in ops if k == "PROC"), None) or next(
                    (v for k, v in ops if k is None), None
                )
                invoked = procs_by_name.get((proc_name or "").upper())
                if invoked is not None:
                    # Overrides are substituted in the CALLER's context, so
                    # `EXEC P,HLQ=&HLQ` passes the job's HLQ, not itself.
                    overrides = {
                        k: _jcl_substitute(v, job_sets)[0]
                        for k, v in _jcl_symbol_table(operands, keep_null=True).items()
                        if k not in _JCL_EXEC_KEYWORDS
                    }
                    invoked["invocations"].append((dict(job_sets), overrides))
        elif operation == "DD":
            # An unnamed DD concatenates onto the ddname above it, so the
            # binding belongs to that ddname rather than to nothing.
            dd_name = name or last_dd
            if name:
                last_dd = name
            dsn = _JCL_DSN.search(operands)
            if dd_name and dsn:
                row: dict[str, Any] = {
                    "internal_name": None,
                    "assign_name": None,
                    "dd_name": dd_name,
                    "modes": [],
                    "dsn": dsn.group(1).upper(),
                    "step_name": step or None,
                    "line": line,
                }
                datasets.append(row)
                if current is not None:
                    current["rows"].append((row, dict(current["sets"])))
                else:
                    job_rows.append((row, dict(job_sets)))

    _jcl_resolve_datasets(job_rows, procs)
    return {"calls": [c for c in calls if _jcl_named_program(c)], "datasets": datasets}


def _jcl_named_program(call: dict[str, Any]) -> bool:
    """Whether an `EXEC PGM=` names its program in this file; a symbol's or a back reference's `target` is set here.
    One whose value only the submission or another member supplies stays out."""
    if "" not in call:
        return True
    name = str(call.pop("").get("dsn_resolved") or "")
    if call["form"] == "backref":
        member = _JCL_MEMBER.search(name)
        name = member.group(1) if member else ""
    line = call.pop("line")
    call.update(target=name.upper(), line=line)
    return bool(re.fullmatch(r"[^\W\d][\w#$@]{0,7}|[#$@][\w#$@]{0,7}", name))


def _csd_attributes(record: str) -> dict[str, str]:
    """Every `KEYWORD(value)` attribute in one DEFINE record, first value winning.

    Paren-balanced and quote-aware because real attribute values carry commas
    (`WAITTIME(0,0,0)`), spaces and slashes (`DESCRIPTION('Credit/Debit')`) and
    the audit trailers embed spaces (`DEFINETIME(22/06/10 20:05:10)`). A flat
    `KEYWORD\\(([^)]*)\\)` would truncate the first and misread the rest.
    """
    attrs: dict[str, str] = {}
    pos = 0
    # #3356: resume the keyword search AFTER each value, so a `WORD(` inside a
    # value (`DESCRIPTION(RETRY FOR PLAN(X))`) is never read as an attribute.
    while (m := _CSD_ATTR_KEY.search(record, pos)) is not None:
        key = m.group(1).upper()
        key = _CSD_ATTR_SYNONYMS.get(key, key)
        depth = 1
        i = m.end()
        # #3356: bound the value scan. The longest CSD operand is a 255-char path
        # (URIMAP PATH, PIPELINE CONFIGFILE); a value still open after this many
        # characters is unterminated, and without the bound a record of stray
        # parens or quotes rescans to its end from every keyword (quadratic).
        stop = min(len(record), i + _CSD_VALUE_MAX)
        quote: str | None = None
        chars: list[str] = []
        while i < stop and depth > 0:
            ch = record[i]
            if quote is not None:
                if ch == quote:
                    quote = None
                chars.append(ch)
            elif ch in "'\"":
                quote = ch
                chars.append(ch)
            elif ch == "(":
                depth += 1
                chars.append(ch)
            elif ch == ")":
                depth -= 1
                if depth > 0:
                    chars.append(ch)
            else:
                chars.append(ch)
            i += 1
        # An unterminated value (a stray apostrophe: `DESCRIPTION(Bank's file)`)
        # ran to the end of the record; resume right after its keyword instead,
        # so the attributes after it are still found.
        pos = i if depth == 0 else m.end()
        # First declaration wins, matching the value-map reading elsewhere: a
        # keyword repeated in one record is DFHCSDUP-illegal, so the first is it.
        attrs.setdefault(key, "".join(chars).strip())
    return attrs


def _csd_records(code_stream: str) -> list[tuple[int, str]]:
    """Split a CSD deck into (1-based start line, record text) DEFINE records.

    A CSD record has NO continuation character: a DEFINE runs until the next
    command, a `*` (or `//*`) comment, a JCL `//` statement line, a blank line,
    or end of deck. That tolerance is what lets ONE reader serve a standalone
    `.csd` file, a hand-written DFHCSDUP SYSIN member and the inline SYSIN inside
    a JCL job -- in the last, the `SET`/`EXEC`/`DD` control lines all begin `//`
    and so cleanly separate the DEFINE records they surround.
    """
    records: list[tuple[int, list[str]]] = []
    current: tuple[int, list[str]] | None = None

    def _flush() -> None:
        nonlocal current
        if current is not None:
            records.append(current)
            current = None

    for lineno, raw in enumerate(code_stream.split("\n"), start=1):
        stripped = raw.strip()
        # A JCL control/comment line, a CSD `*` comment, or a blank line ends the
        # record in progress and is never part of one.
        if not stripped or stripped.startswith("*") or raw.lstrip().startswith("//"):
            _flush()
            continue
        command = _CSD_COMMAND.match(raw)
        if command:
            _flush()
            if command.group(1).upper() == "DEFINE":
                current = (lineno, [raw])
            # A DELETE/ADD/LIST/... command starts no record we keep; it only
            # terminated the one above.
            continue
        # A continuation/attribute line belongs to the DEFINE in progress.
        if current is not None:
            current[1].append(raw)

    _flush()
    return [(start, "\n".join(lines)) for start, lines in records]


def _csd_transactions(code_stream: str) -> list[dict[str, Any]]:
    """The CICS transaction map: transaction id -> program, from a CSD deck.

    Only `DEFINE TRANSACTION(TTTT) ... PROGRAM(PPPP)` routes a transaction (#4503).
    `DEFINE PROGRAM(PPPP) ... TRANSID(TTTT)` is NOT a route: in CICS that attribute
    is the mirror transaction for a remote DPL request, so several programs may
    carry the same one (carddemo's COCRDLIC and COSGN00C both carry CC00). It stays
    readable as a program attribute on the `csd_resources` record.
    `DEFINE DB2TRAN(...)` also carries a `TRANSID(...)`, but that is a DB2 plan
    attribute, not a CICS transaction definition, and is excluded.
    """
    out: list[dict[str, Any]] = []
    for line_no, record in _csd_records(code_stream):
        head = _CSD_DEFINE_HEAD.match(record)
        if not head:
            continue
        resource = head.group(1).upper()
        name = head.group(2).upper()
        if resource in _CSD_EXCLUDED_RESOURCES:
            continue
        attrs = _csd_attributes(record)
        if resource == _CSD_TXN_RESOURCE:
            transid, program = name, (attrs.get("PROGRAM") or "").upper() or None
        else:
            continue
        out.append(
            {
                "transid": transid,
                "program": program,
                "group": (attrs.get("GROUP") or "").upper() or None,
                "profile": (attrs.get("PROFILE") or "").upper() or None,
                "line": line_no,
            }
        )
    out.sort(key=lambda t: (t["line"], t["transid"]))
    return out


def _jcl_csd_transactions(code_stream: str) -> list[dict[str, Any]]:
    """A DFHCSDUP SYSIN deck carried inline in a JCL job, or [] if the job is not one.

    The DEFINE records sit in the in-stream `//SYSIN DD *` payload; `_csd_records`
    already treats every `//` control line as a separator, so handing it the whole
    job reads the deck and ignores the JCL around it. A job that runs DFHCSDUP but
    points SYSIN at a separate member (a `.csd` file the csd dialect reads on its
    own) simply has no inline DEFINEs and yields nothing here -- no double count.
    """
    if not _DFHCSDUP.search(code_stream):
        return []
    return _csd_transactions(code_stream)


def _csd_int(value: str | None) -> int | None:
    """A numeric CSD attribute (`KEYLENGTH(16)`), or None when absent or not a number."""
    value = (value or "").strip()
    return int(value) if value.isdigit() and len(value) <= 9 else None


def _csd_upper(value: str | None) -> str | None:
    """A name-valued CSD attribute, upper-cased, or None when absent or empty."""
    return (value or "").strip().upper() or None


def _csd_resources(code_stream: str) -> list[dict[str, Any]]:
    """Every CSD `DEFINE <type>(<name>)` record as one resource row (#3356).

    The transaction map (`_csd_transactions`) keeps only the transaction ->
    program routing. This is the whole resource inventory the same records
    declare, one generic row per DEFINE of ANY type -- FILE, MAPSET, TDQUEUE,
    DB2ENTRY/DB2TRAN/DB2CONN, LIBRARY, URIMAP, WEBSERVICE, PIPELINE,
    TCPIPSERVICE, ... and TRANSACTION/PROGRAM too, whose non-routing attributes
    (LANGUAGE, DATALOCATION, TWASIZE) the map drops. The attributes that JOIN the
    online system to something else are lifted into their own keys; everything
    else rides in `attributes`, the record's full operand text:

      - `dsname`        FILE / TDQUEUE `DSNAME`, LIBRARY `DSNAME01` (the first of
                        its concatenation) -- the dataset, joinable to JCL lineage
      - `ddname`        TDQUEUE `DDNAME` -- bound by the CICS region's own JCL
      - `record_format` / `key_length` / `record_size`  FILE and TDQUEUE shape
      - `queue_type`    TDQUEUE `TYPE` (EXTRA / INTRA / INDIRECT)
      - `plan`          DB2ENTRY / DB2CONN `PLAN`
      - `db2_entry`     DB2TRAN `ENTRY` -- the DB2ENTRY it assigns its transid to
      - `transid`       the transaction the resource names: a TRANSACTION's own
                        name, `TRANSID(...)` (PROGRAM autoinstall, DB2TRAN), or a
                        `TRANSACTION(...)` operand (TCPIPSERVICE, URIMAP)
      - `program`       a PROGRAM's own name, or a `PROGRAM(...)` operand
                        (TRANSACTION, URIMAP)

    `attributes` is the record text after `DEFINE <type>(<name>)` with every
    whitespace run folded to one blank (a CSD record has no continuation
    character, so its line breaks carry no meaning). Nothing is resolved here:
    joining a FILE's DSNAME to dataset_data or a DB2TRAN to its DB2ENTRY is the
    reader's job (galaxy_ir), as for every other channel.
    """
    out: list[dict[str, Any]] = []
    for line_no, record in _csd_records(code_stream):
        head = _CSD_DEFINE_HEAD.match(record)
        if not head:
            continue
        resource = head.group(1).upper()
        name = head.group(2).upper()
        attrs = _csd_attributes(record[head.end() :])
        if resource == _CSD_TXN_RESOURCE:
            transid: str | None = name
        else:
            transid = _csd_upper(attrs.get("TRANSID") or attrs.get("TRANSACTION"))
        program = name if resource == _CSD_PGM_RESOURCE else _csd_upper(attrs.get("PROGRAM"))
        out.append(
            {
                "resource_type": resource,
                "name": name,
                "group": _csd_upper(attrs.get("GROUP")),
                "dsname": _csd_upper(attrs.get("DSNAME") or attrs.get("DSNAME01")),
                "ddname": _csd_upper(attrs.get("DDNAME")),
                "record_format": _csd_upper(attrs.get("RECORDFORMAT")),
                "key_length": _csd_int(attrs.get("KEYLENGTH")),
                "record_size": _csd_int(attrs.get("RECORDSIZE")),
                "queue_type": _csd_upper(attrs.get("TYPE")) if resource == "TDQUEUE" else None,
                "plan": _csd_upper(attrs.get("PLAN")),
                "db2_entry": _csd_upper(attrs.get("ENTRY")) if resource == "DB2TRAN" else None,
                "transid": transid,
                "program": program,
                "attributes": " ".join(record[head.end() :].split()) or None,
                "line": line_no,
            }
        )
    return out


def _jcl_csd_resources(code_stream: str) -> list[dict[str, Any]]:
    """The CSD resources of a DFHCSDUP SYSIN deck inline in a JCL job (#3356), or [].

    Same gate as `_jcl_csd_transactions`: only a job that runs DFHCSDUP carries a
    deck, and one that points SYSIN at a separate member yields nothing here."""
    if not _DFHCSDUP.search(code_stream):
        return []
    return _csd_resources(code_stream)


def _jcl_macro_table_resources(code_stream: str) -> list[dict[str, Any]]:
    """The CICS macro tables (DFHFCT ... DFHMCT) in the inline SYSIN of a JCL assembler step (#5154), or [].

    Reads only the in-stream source an assembler step takes (`jcl_assembler_instream`), so a table in any other
    step's deck reads nothing; a step whose SYSIN is a separate member yields nothing here (that member is
    read as assembler). Row lines stay the lines of the job."""
    return cics_macro_table_resources(jcl_assembler_instream(code_stream))


def _jcl_macro_table_transactions(code_stream: str) -> list[dict[str, Any]]:
    """The DFHPCT transaction routes in the inline SYSIN of a JCL assembler step (#5154), or []."""
    return cics_macro_table_transactions(jcl_assembler_instream(code_stream))


def _pli_value_map(records: list[dict[str, Any]]) -> dict[str, str]:
    """PL/I name -> its `INIT`/`VALUE` string (first declaration wins), the PL/I
    analog of `_cobol_value_map` for CICS operand resolution (#3351-#3354).

    `_pli_records` has already unquoted a string INIT; a numeric one (`INIT(0)`)
    is never a resource name and is skipped."""
    values: dict[str, str] = {}
    for item in records:
        value = item.get("value")
        name = item.get("name")
        if not name or not isinstance(value, str):
            continue
        text = value.strip()
        # #3491: a CHARACTER item's string INIT is a value even when it is all digits
        # (DSF `STOP CHAR(4) INIT('0450')`, an ABCODE); a numeric item's is not, and a
        # bit string / repetition factor keeps its quotes and is no resource name.
        is_char = re.match(r"CHAR(?:ACTER)?\b", str(item.get("usage") or ""), re.I) is not None
        if not text or "'" in text or '"' in text:
            continue
        if is_char or not re.fullmatch(r"[-+]?[0-9.]+", text):
            values.setdefault(name.upper(), text)
    return values


def _pli_calls(code_stream: str, values: dict[str, str]) -> list[dict[str, Any]]:
    """PL/I program call sites (#3491): EXEC CICS LINK / XCTL / RETURN|START|RUN
    TRANSID through the COBOL reader (each command closed by END-EXEC, see
    core/pli_calls.py), plus `CALL` to an entry outside the compilation unit."""
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    calls = _cobol_calls(pli_cics_stream(code_stream), values, cics_only=True)
    calls += pli_external_calls(code_stream, _shielded)
    calls.sort(key=lambda c: (c["line"], c["verb"], c["operand"] or ""))
    return calls


# A procedure statement: one or more `label:` prefixes, PROC / PROCEDURE, then its
# parameter list (#3720). Labels are bounded names, so the repeat cannot backtrack.
_PLI_PROC_STMT = re.compile(
    r"\A((?:(?:[^\W\d]|[@#$])[\w@#$]*[ \t\r\n]*:[ \t\r\n]*)+)PROC(?:EDURE)?(?![\w@#$])[ \t\r\n]*", re.I
)


def _pli_entry_points(code_stream: str) -> list[dict[str, Any]]:
    """The external procedure of one PL/I file as its entry point (#3720): kind PROCEDURE,
    its (first) label, and its parameters -- `ACCTP: PROC(COMMAREA_PTR) OPTIONS(MAIN);`
    gives params `COMMAREA_PTR`, the pointer a CICS program receives its COMMAREA on.
    The same row as COBOL's PROCEDURE DIVISION USING (`params` comma-joined, None when
    there are none). Internal procedures and secondary ENTRY statements are not rows."""
    text = _pli_blank_sequence_fields(code_stream)
    in_macro = False
    for start, statement in _pli_split(text, ";"):
        i = _pli_skip_leading(statement)
        head = statement[i:]
        if in_macro:
            in_macro = not _PLI_MACRO_END.match(head)
            continue
        if _PLI_MACRO_PROC.match(head):
            in_macro = True
            continue
        proc = _PLI_PROC_STMT.match(head)
        if not proc:
            continue
        label = proc.group(1).split(":")[0].strip().upper()
        params = None
        if head[proc.end() : proc.end() + 1] == "(":
            close = _pli_balanced(head, proc.end())
            names = [p.strip().upper() for p in head[proc.end() + 1 : close - 1].split(",")]
            params = ",".join(n for n in names if n) or None
        line = text.count("\n", 0, start + i) + 1
        return [{"kind": "PROCEDURE", "entry_name": label, "params": params, "line": line}]
    return []


def _pli_uow_handlers(code_stream: str, values: dict[str, str]) -> list[dict[str, Any]]:
    """PL/I units of work and handlers (#3491): the CICS SYNCPOINT / HANDLE / ABEND /
    RESP-check rows through the COBOL reader (each command closed by END-EXEC), plus
    PL/I's own ON / REVERT / SIGNAL statements (core/pli_on_units.py)."""
    rows = _uow_handlers(pli_cics_stream(code_stream), values) + pli_on_units(code_stream)
    rows.sort(key=lambda r: r["line"])
    return rows


def _cics_resources(
    code_stream: str, values: dict[str, str], dialect: str, records: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """The CICS FILE/MAP/QUEUE/CONTAINER/CHANNEL operations of one file (#3351-#3354).

    Operands resolve through the same-file VALUE map (as LINK targets do), then a
    single MOVEd literal (COBOL only); an `EXEC CICS` inside a literal is skipped.
    """
    if "CICS" not in code_stream.upper():
        return []
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    moves = cobol_move_literals(code_stream, values) if dialect == "cobol" else {}  # #3578: + MOVE chains
    cells = bll_cell_records(records) if records else None  # #5119: SET(BLL cell) -> its record
    return extract_cics_resources(code_stream, values, moves, dialect, _shielded, cells)


def _cics_tasks(
    code_stream: str, values: dict[str, str], records: list[dict[str, Any]], dialect: str
) -> list[dict[str, Any]]:
    """The CICS task-control commands of one file (#3449): RUN/START children,
    FETCH/FREE joins, RETRIEVE, CANCEL, DELAY, POST, WAIT and ENQ/DEQ.

    Operands resolve as in `_cics_resources`; a COBOL transaction id built by
    STRING becomes a pattern sized by each source's PIC (`records`).
    """
    if "CICS" not in code_stream.upper():
        return []
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    moves = cobol_move_literals(code_stream, values) if dialect == "cobol" else {}  # #3578: + MOVE chains
    pics: dict[str, str] = {}
    for r in records:
        if r.get("name") and r.get("pic"):
            pics.setdefault(str(r["name"]).upper(), str(r["pic"]))
    cells = bll_cell_records(records) if records else None  # #5119: SET(BLL cell) -> its record
    return extract_cics_tasks(code_stream, values, moves, pics, dialect, _shielded, cells or None)


def _dli_calls(code_stream: str) -> list[dict[str, Any]]:
    """IMS DL/I calls of one COBOL file (#3450): EXEC DLI and CALL 'CBLTDLI'."""
    if "DLI" not in code_stream.upper():
        return []
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    return extract_dli_calls(code_stream, _shielded)


def _uow_handlers(code_stream: str, values: dict[str, str]) -> list[dict[str, Any]]:
    """Commit / rollback points, HANDLE CONDITION / ABEND / AID handlers, explicit
    ABENDs and RESP checks of one COBOL file (#3453)."""
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    return extract_uow_handlers(code_stream, values, _shielded)


def _mq_calls(code_stream: str, values: dict[str, str]) -> list[dict[str, Any]]:
    """Every IBM MQ call of one COBOL file (#3447), with the queue each reaches
    (via its object descriptor, or the MQOPEN its handle came from)."""
    if "MQ" not in code_stream.upper():
        return []
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    return extract_mq_calls(code_stream, values, _shielded)


def _cobol_job_cards(code_stream: str) -> list[dict[str, Any]]:
    """The JCL JOB / EXEC cards a COBOL file holds as literals (#3448), kept only
    when a JOB card is among them; a quote inside another literal is skipped."""
    if "//" not in code_stream:
        return []
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

    def _shielded(offset: int) -> bool:
        index = bisect.bisect_left(newlines, offset)
        line_start = newlines[index - 1] + 1 if index else 0
        return _opens_inside_literal(code_stream, line_start, offset)

    return cobol_job_cards(code_stream, _shielded)


# #5736: SQL routine call sites (`call_site_data`). `calls_out_to` (#5635) is the function-level reading;
# this is the program-level one, as for COBOL and PL/I: a `CALL name` leaving the file. A CALL of a procedure the
# same file creates is a function-level edge only; one naming a routine defined elsewhere is a site, resolved by
# invocation_resolver against the repository's SQL routines. Only the `CALL` verb counts (`PERFORM f()` /
# `SELECT f()` are expressions). Comments are already gone from the code stream; `shielded` skips quoted text.
_SQL_ID = r"[\w#$@]"
_SQL_NAME = r'(?:"[^"\n]{1,128}"|' + _SQL_ID + r"{1,128})"
_SQL_CALL = re.compile(
    r"(?<![\w#$@.])CALL[ \t\r\n]+((?:" + _SQL_NAME + r"[ \t]*\.[ \t]*){0,2})(" + _SQL_NAME + r")(?![\w#$@])",
    re.I,
)
_SQL_DEFINED = re.compile(
    r"(?<![\w#$@.])CREATE[ \t\r\n]+(?:OR[ \t\r\n]+REPLACE[ \t\r\n]+)?(?:PROCEDURE|FUNCTION)[ \t\r\n]+"
    r"(?:" + _SQL_NAME + r"[ \t]*\.[ \t]*){0,2}(" + _SQL_NAME + r")(?![\w#$@])",
    re.I,
)


def _sql_bare(name: str) -> str:
    return name.strip('"').upper()


def sql_external_calls(code_stream: str, shielded: Callable[[int], bool] | None = None) -> list[dict[str, Any]]:
    """`CALL name` sites whose routine is not created in this file (see the header)."""
    if "CALL" not in code_stream.upper():
        return []
    local = {_sql_bare(m.group(1)) for m in _SQL_DEFINED.finditer(code_stream)}
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]
    rows = []
    for m in _SQL_CALL.finditer(code_stream):
        name = _sql_bare(m.group(2))
        if name in local or (shielded is not None and shielded(m.start())):
            continue
        rows.append(
            {
                "verb": "CALL",
                "form": "literal",
                "operand": name,
                "target": name,
                "line": bisect.bisect_left(newlines, m.start()) + 1,
            }
        )
    return rows


# CALL-REXX-019..026: TSO / ISPF / ADDRESS LINKMVS / ATTCHMVS host-command invocations.
_REXX_HOST_PATTERNS = (
    # ADDRESS LINKMVS|ATTCHMVS|LINKPGM|ATTCHPGM "MAINPGM ..."
    re.compile(
        r"(?im)^[ \t]*ADDRESS[ \t]+(?:LINKMVS|ATTCHMVS|LINKPGM|ATTCHPGM)[ \t]+['\"][ \t]*([A-Z"
        + NATIONAL
        + r"@#$][\w@#$]{0,7})\b"
    ),
    # ADDRESS ISPEXEC "SELECT PGM(MAINPGM)" or "ISPEXEC SELECT PGM(MAINPGM)"
    re.compile(
        r"(?im)^[ \t]*(?:ADDRESS[ \t]+ISPEXEC[ \t]+['\"][^'\"]*?|['\"][ \t]*ISPEXEC[ \t]+[^'\"]*?)"
        r"\bSELECT[ \t]+[^'\"\n]*?\bPGM[ \t]*\([ \t]*([A-Z" + NATIONAL + r"@#$][\w@#$]{0,7})[ \t]*\)"
    ),
    # ADDRESS ISPEXEC "SELECT CMD(%SUBPGM)" or "ISPEXEC SELECT CMD(%SUBPGM)"
    re.compile(
        r"(?im)^[ \t]*(?:ADDRESS[ \t]+ISPEXEC[ \t]+['\"][^'\"]*?|['\"][ \t]*ISPEXEC[ \t]+[^'\"]*?)"
        r"\bSELECT[ \t]+[^'\"\n]*?\bCMD[ \t]*\([ \t]*%?([A-Z" + NATIONAL + r"@#$][\w@#$]{0,7})\b"
    ),
    # ADDRESS TSO "EXEC 'USER1.EXEC(SUBPGM)'" or "EXEC 'USER1.EXEC(SUBPGM)'"
    re.compile(
        r"(?im)^[ \t]*(?:ADDRESS[ \t]+TSO[ \t]+)?[\"'][ \t]*(?:EXEC|EX)[ \t]+['\"][^'\"\n]*?\(([A-Z"
        + NATIONAL
        + r"@#$][\w@#$]{0,7})\)['\"]"
    ),
    # ADDRESS TSO "CALL 'USER1.LOAD(MAINPGM)'" or "CALL 'USER1.LOAD(MAINPGM)'"
    re.compile(
        r"(?im)^[ \t]*(?:ADDRESS[ \t]+TSO[ \t]+)?[\"'][ \t]*CALL[ \t]+['\"][^'\"\n]*?\(([A-Z"
        + NATIONAL
        + r"@#$][\w@#$]{0,7})\)['\"]"
    ),
    # Standalone TSO "%SUBPGM" invocation
    re.compile(r"(?im)^[ \t]*[\"'][ \t]*%([A-Z" + NATIONAL + r"@#$][\w@#$]{0,7})(?:[ \t][^\"'\n]*)?[\"'][ \t]*$"),
)


def _rexx_host_calls(code_stream: str) -> list[dict[str, Any]]:
    """REXX host-command invocations (TSO EXEC/%member/CALL, ADDRESS LINKMVS/ATTCHMVS, ISPF SELECT)."""
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]
    rows: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for rx in _REXX_HOST_PATTERNS:
        for m in rx.finditer(code_stream):
            target = m.group(1).upper()
            line = bisect.bisect_left(newlines, m.start()) + 1
            if (line, target) in seen:
                continue
            seen.add((line, target))
            rows.append(
                {
                    "verb": "REXX_HOST",
                    "form": "literal",
                    "operand": target,
                    "target": target,
                    "line": line,
                }
            )
    rows.sort(key=lambda r: (r["line"], r["target"]))
    return rows


def extract_boundary(dialect: str, code_stream: str) -> dict[str, list[dict[str, Any]]]:
    """The named invocation, dataset, record-layout and transaction facts for one mainframe file.

    `dialect` is the language's `boundary_extraction` declaration, not its
    language id, so a future dialect can share COBOL's reading without being
    named cobol. Every return carries all four keys (`calls`, `datasets`,
    `records`, `transactions`) so the caller reads a uniform shape; a dialect that
    carries only some channels (JCL has no record layouts; CSD only transactions;
    PL/I only records, #3250) fills the rest with empty lists, and an unrecognised
    declaration degrades to "no facts" rather than raising in a worker.

    #3356: csd (and jcl, for an inline DFHCSDUP deck) additionally carry
    `csd_resources` -- every CSD DEFINE record, of any resource type.

    #3344: cobol and pli additionally carry `sql_tables` -- the DB2 `EXEC SQL
    DECLARE <table> TABLE (...)` columns (db2_declare_table). Callers read it
    with a default, so the dialects that cannot embed SQL simply omit it.
    #3446: cobol and pli also carry `sql_statements` -- every embedded SQL
    statement with the tables it reads / inserts / updates / deletes, its
    cursor and host variables (db2_sql_statements), read with a default.
    #3351-#3354: cobol and pli also carry `cics_resources` -- every EXEC CICS
    command naming a FILE, MAP, QUEUE, CONTAINER or passed CHANNEL
    (cics_resources), read with a default the same way.
    #3449: cobol and pli also carry `cics_tasks` -- every CICS task-control
    command (RUN/START/FETCH/FREE/RETRIEVE/CANCEL/DELAY/POST/WAIT/ENQ/DEQ,
    cics_tasks), read with a default.
    #3448: cobol (JCL JOB/EXEC card literals) and jcl (DDs routed to the
    internal reader, SYSOUT=(x,INTRDR)) carry `job_submits` (job_submits).
    #3447: cobol also carries `mq_calls` -- every IBM MQ call with its queue,
    direction, handle and options (mq_calls), read with a default.
    #3453: cobol also carries `uow_handlers` -- commit / rollback points,
    condition / abend / AID handlers, explicit ABENDs and RESP checks.
    #3455: cobol also carries `file_control` (each SELECT's organisation, access
    mode and keys) and jcl `vsam_defines` (IDCAMS DEFINE CLUSTER / AIX / PATH).
    #3452: cobol also carries `data_moves` -- one source -> target pair per MOVE /
    COMPUTE / ADD / SUBTRACT / MULTIPLY / DIVIDE / STRING / UNSTRING / INITIALIZE.
    #3820: cobol also carries `special_names` -- the SPECIAL-NAMES CURRENCY and
    DECIMAL-POINT clauses, which change what a PIC's symbols are worth.
    #3828: cobol also carries `compiler_options` -- the CBL / PROCESS card options
    (INTDATE, TRUNC, ARITH, NUMPROC ...), which change what some statements compute.
    #3496: jcl also carries `web_services` -- the web-services assistant steps
    (DFHLS2WS / DFHLS2JS providers, DFHWS2LS / DFHJS2LS requesters).
    #3497: java carries JCICS `calls` (Program.link) and `cics_resources`.
    #3477: hlasm carries `ims_gen` (IMS PSB / DBD macros) and jcl adds the IMS
    region steps (DFSRRC00 PARM) to it.
    #5120: hlasm also carries `csd_resources` from the DFHFCT / DFHPCT / DFHPPT /
    DFHDCT / DFHTST macro tables, with `source` / `macro_table` provenance.
    #3451: jcl also carries `job_flow` -- job / step order, COND / IF conditions,
    PROC calls, and each DSN DD's disposition and GDG generation (job_flow).
    """
    if not code_stream:
        return {"calls": [], "datasets": [], "records": [], "transactions": []}
    if dialect == "cobol":
        options = compiler_options(code_stream)  # read before >>IF drops anything
        code_stream = active_source(code_stream)  # #5648: a branch `>>IF` does not take is not source
        values = _cobol_value_map(code_stream)
        specials = special_names(code_stream)
        section_copies: list[dict[str, Any]] = []
        records = _cobol_records(code_stream, any(sn["clause"] == "DECIMAL-POINT" for sn in specials), section_copies)
        return {
            "section_copies": section_copies,  # #4457
            "calls": _cobol_calls(code_stream, values, loads=True),
            "datasets": _cobol_datasets(code_stream),
            "records": records,
            "transactions": [],
            "sql_tables": extract_sql_tables(code_stream, "cobol"),  # #3344
            "sql_statements": extract_sql_statements(code_stream, "cobol"),  # #3446
            "cics_resources": _cics_resources(code_stream, values, "cobol", records),  # #3351-#3354
            "entry_points": entry_points(code_stream),  # #3454
            "dli_calls": _dli_calls(code_stream),  # #3450
            "cics_tasks": _cics_tasks(code_stream, values, records, "cobol"),  # #3449
            "job_submits": _cobol_job_cards(code_stream),  # #3448
            "mq_calls": _mq_calls(code_stream, values),  # #3447
            "uow_handlers": _uow_handlers(code_stream, values),  # #3453
            "file_control": cobol_file_control(code_stream),  # #3455
            "data_moves": data_moves(code_stream),  # #3452
            "special_names": specials,  # #3820
            "compiler_options": options,  # #3828
        }
    if dialect == "jcl":
        boundary = _jcl_boundary(code_stream)
        boundary["records"] = []
        boundary["transactions"] = _jcl_csd_transactions(code_stream) + _jcl_macro_table_transactions(code_stream)
        boundary["csd_resources"] = _jcl_csd_resources(code_stream) + _jcl_macro_table_resources(
            code_stream
        )  # #3356, #5154
        boundary["job_submits"] = jcl_intrdr_dds(_jcl_statements(code_stream))  # #3448
        boundary["vsam_defines"] = jcl_vsam_defines(code_stream)  # #3455
        boundary["job_flow"] = jcl_job_flow(code_stream)  # #3451
        _attach_runner_targets(boundary, runner_targets(code_stream))  # #3710
        boundary["ims_gen"] = jcl_ims_regions(_jcl_statements(code_stream))  # #3477
        boundary["web_services"] = jcl_web_services(code_stream)  # #3496
        return boundary
    if dialect == "java":
        # #3497: JCICS -- Program.link() as CICS LINK call sites, KSDS / TSQ / TDQ /
        # Channel / Container operations as cics_resources rows.
        jc = jcics(code_stream)
        return {"calls": jc["calls"], "datasets": [], "records": [], "transactions": [],
                "cics_resources": jc["cics_resources"]}  # fmt: skip
    if dialect == "hlasm":
        # #3477: IMS PSB / DBD generation macros (PSBGEN, PCB, SENSEG, DBD, SEGM, ...).
        # #3495: command-level EXEC CICS, rewritten into the END-EXEC shape the
        # COBOL walkers read (core/hlasm_cics.py); operands resolve through DC constants.
        stream, dc = cics_stream(code_stream), dc_values(code_stream)
        return {
            "calls": _cobol_calls(stream, dc, cics_only=True, loads=True),
            "datasets": [],
            "records": [],
            "transactions": cics_macro_table_transactions(code_stream),
            "ims_gen": ims_gen_macros(code_stream),
            # #5120: DFHFCT / DFHPCT / DFHPPT / DFHDCT / DFHTST macro tables, as CSD-shaped rows.
            "csd_resources": cics_macro_table_resources(code_stream),
            "cics_resources": _cics_resources(stream, dc, "hlasm"),
            "cics_tasks": _cics_tasks(stream, dc, [], "hlasm"),
            "uow_handlers": _uow_handlers(stream, dc),
        }
    if dialect == "rexx":
        return {
            "calls": _rexx_host_calls(code_stream),
            "datasets": [],
            "records": [],
            "transactions": [],
        }
    if dialect == "csd":
        return {
            "calls": [],
            "datasets": [],
            "records": [],
            "transactions": _csd_transactions(code_stream),
            # #3356: every DEFINE as a resource row (FILE, TDQUEUE, DB2..., ...).
            "csd_resources": _csd_resources(code_stream),
        }
    if dialect == "pli":
        pli_records = _pli_records(code_stream)
        return {
            "calls": _pli_calls(code_stream, _pli_value_map(pli_records)),  # #3491
            "datasets": [],
            "records": pli_records,
            "transactions": [],
            "sql_tables": extract_sql_tables(code_stream, "pli"),  # #3344
            "sql_statements": extract_sql_statements(code_stream, "pli"),  # #3446
            # #3577: sequence fields blanked (offsets kept) -- a DSF operand continued onto the
            # next line, `MAPSET (  00001010` / `'S001013')`, read its sequence number as a value.
            "cics_resources": _cics_resources(blank_sequence_fields(code_stream), _pli_value_map(pli_records), "pli"),
            "cics_tasks": _cics_tasks(blank_sequence_fields(code_stream), _pli_value_map(pli_records), [], "pli"),
            "uow_handlers": _pli_uow_handlers(code_stream, _pli_value_map(pli_records)),  # #3491
            "data_moves": pli_data_moves(code_stream),  # #3491 part 3
            "entry_points": _pli_entry_points(code_stream),  # #3720
        }
    if dialect == "sql":
        # #5736: `CALL name` to a routine the file does not create (db2_sql).
        newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]

        def _sql_shielded(offset: int) -> bool:
            index = bisect.bisect_left(newlines, offset)
            return _opens_inside_literal(code_stream, newlines[index - 1] + 1 if index else 0, offset)

        return {
            "calls": sql_external_calls(code_stream, _sql_shielded),
            "datasets": [],
            "records": [],
            "transactions": [],
        }
    if dialect == "bms":
        # #3347: BMS map field layouts ride their own key (`screen_fields`), read
        # by the caller with a default -- no other dialect carries it.
        return {
            "calls": [],
            "datasets": [],
            "records": [],
            "transactions": [],
            "screen_fields": bms_screen_fields(code_stream),
        }
    return {"calls": [], "datasets": [], "records": [], "transactions": []}
