#!/usr/bin/env python3
# ==============================================================================
# galaxyscope:ignore sec_db_hooks, sec_io, sec_high_risk_execution
# GitGalaxy Tool: Galaxy IR Reader (#3120)
#
# PURPOSE:
# Reads the engine's `<repo>_galaxy_master.db` as an Intermediate Representation
# source for the refraction pipeline, so the modernization suite consumes what
# the audited engine already extracted instead of re-parsing it.
#
# SCOPE (read before extending):
# The master DB now carries almost everything the forge parsers derive. Taken
# from the DB here: the per-language file inventory, PROGRAM-ID (class_data),
# the paragraph/section inventory (function_data), resolved COPY/INCLUDE edges
# (edge_data, edge_kind 'import'), subsystem hit counts, since #3200/#3201 the
# mainframe call graph (call_site_data, plus edge_data kinds 'call'/'exec') and
# dataset boundary (dataset_data), since #3246 the DATA DIVISION item tree + FD
# record layouts (record_data; since #3250 also PL/I DECLAREd structures, with
# their full attribute text in `attributes`), and since #3211-followup the CICS transaction
# map (transaction_data: which transaction id entry-points into which program,
# plus the in-source routing verbs 'RETURN/START/RUN TRANSID' carried in
# call_site_data), since #3344 the DB2 table shapes programs bind to
# (sql_table_data: every `EXEC SQL DECLARE <table> TABLE (...)` column -- SQL
# type, length/scale, nullability -- inline or DCLGEN-generated, per
# EngineFile.sql_tables), since #3446 what programs DO to those tables
# (sql_statement_data: every embedded SQL statement with its verb, the tables
# it reads/inserts/updates/deletes, cursor and host variables, per
# EngineFile.sql_statements, joined into GalaxyIR.sql_table_access()),
# since #3347 the BMS screen-field layouts
# (screen_field_data: every mapset/map/field with POS, LENGTH, ATTRB,
# PICIN/PICOUT, INITIAL, OCCURS -- the source of the symbolic-map copybooks, per
# EngineFile.screen_fields), and since #3345 each JCL DD's DSN with its symbolic
# parameters (SET / PROC defaults / EXEC overrides) resolved where one file
# determines it (dataset_data.dsn_resolved + dsn_resolution; cross-member
# cataloged-PROC callers are left `unresolved`/`proc_default`, never guessed),
# and since #3356 every CSD resource definition beyond the transaction map
# (csd_resource_data: FILE -> DSNAME, TDQUEUE TYPE/DDNAME/DSNAME, DB2TRAN ->
# DB2ENTRY -> PLAN, MAPSET, LIBRARY, URIMAP/WEBSERVICE..., per
# EngineFile.csd_resources; joined by cics_file_datasets (CICS file -> dataset
# -> the batch lineage), tdqueue_datasets and transaction_db2_plans),
# and since #3355 the COMMAREA contract: each CICS LINK/XCTL/RETURN TRANSID
# site's `COMMAREA(x)` and `LENGTH(...)`/`DATALENGTH(...)` operands as written
# (call_site_data.commarea/commarea_length/commarea_datalength, per
# EngineCall), plus the COPY member(s) expanding after each data entry
# (record_data.copy_members). The join itself -- the caller's record x, COPY
# expanded, against the callee's LINKAGE DFHCOMMAREA, with byte lengths and a
# field-shape comparison -- is computed HERE (GalaxyIR.commarea_contracts), not
# stored: a length or shape mismatch is reported as data, never adjudicated,
# and since #3351-#3354 every EXEC CICS command that names a resource
# (cics_resource_data, per EngineFile.cics_resources): FILE I/O, SEND/RECEIVE
# MAP (joined to the BMS map's screen fields by GalaxyIR.screen_bindings), TS/TD
# queues and channels/containers (producer -> consumer programs by
# GalaxyIR.queue_flows / container_flows; FILE and TD-queue operations joined to
# the #3356 CSD DSNAME and on to batch lineage by cics_file_lineage /
# tdqueue_lineage), each name read through its VALUE (or a single MOVEd
# literal) the way LINK targets are, and since #3449 CICS task control
# (cics_task_data, per EngineFile.cics_tasks): RUN/START children with their
# transid -- or the fnmatch pattern a STRING builds it from (`OCR[0-9]`) -- the
# channel and CHILD/REQID token, FETCH/FREE joins, RETRIEVE, DELAY, POST, WAIT
# and ENQ/DEQ; GalaxyIR.async_tasks joins each spawn to the CSD transactions and
# programs it reaches, the containers it passes and the FETCHes that collect it.
# Since #3448, job submission through the internal reader (job_submit_data, per
# EngineFile.job_submits): the JCL JOB/EXEC cards a COBOL program holds as
# literals and the JCL DDs routed to SYSOUT=(x,INTRDR); GalaxyIR.job_submissions
# joins a CICS `WRITEQ TD` to an extrapartition TDQUEUE and on to the job it
# submits, and a batch INTRDR step to the JCL member it copies there.
# Since #3447, IBM MQ calls (mq_call_data, per EngineFile.mq_calls): each
# MQOPEN/MQPUT/MQPUT1/MQGET/MQCLOSE with the queue read through its object
# descriptor (or the MQOPEN its handle came from), the direction and options;
# GalaxyIR.mq_queues lists every program's queue endpoints -- `trigger` and
# `reply_to` named as runtime queues -- and mq_flows pairs producers with
# consumers of the same named queue.
# Since #3453, units of work and error handling (uow_handler_data, per
# EngineFile.uow_handlers): SYNCPOINT / SQL COMMIT / ROLLBACK points, HANDLE
# CONDITION / ABEND / AID handlers, explicit ABENDs and the DFHRESP conditions
# each RESP-coded command's result is tested for; GalaxyIR.units_of_work,
# error_handlers and unchecked_responses place them in their owning paragraph.
# tdq_trigger_starts joins a WRITEQ TD to a CSD TDQUEUE with TRIGGERLEVEL and
# TRANSID -- the transaction CICS starts when the queue fills.
# Since #3820, the SPECIAL-NAMES clauses that change what a PIC is worth
# (special_names_data, per EngineFile.special_names): each CURRENCY [SIGN] string
# with the PICTURE SYMBOL that stands for it, and DECIMAL-POINT IS COMMA. Every
# COBOL item whose PIC uses a declared currency symbol carries the string
# (EngineDataItem.currency) -- from its own program, else from the one string the
# estate declares for that symbol -- and record_layout sizes a multi-character
# currency string by its length.
# Since #3828, the CBL / PROCESS compiler options (compiler_options_data, per
# EngineFile.compiler_options; EngineFile.compiler_option(name) is the effective
# value, the last card winning): INTDATE, TRUNC, ARITH, NUMPROC ... change what a
# program computes, so the Java conversion's port tickets carry them.
# Since #11519, scarcity bounds (scarcity_bound_data, per EngineFile.scarcity_bounds):
# the numeric or symbolic bounds attached to pools, queues, timeouts, retries,
# iteration caps and intervals (Go, Java, Python, JavaScript/TypeScript).
# Since #11521, language-neutral temporal verbs (temporal_verb_data, per
# EngineFile.temporal_verbs): the seven canonical verbs (defer, await_event,
# serialise, spawn_detached, collect, cancel, step_guard) mapped losslessly
# from CICS/JCL rows and extracted from Go, Python, Java, JS/TS, C/C++, C#,
# Rust, and AGC assembly.
# Since #12650, wait sites (wait_site_data, per EngineFile.wait_sites): each Python or Go call that waits on a
# network, a process or a queue, and what limits it.
#
# Since #11520, guest-or-host dispatch role evidence sites (dispatch_role_data,
# per EngineFile.dispatch_role_sites): per-file host, delegated, and guest
# dispatch-loop evidence sites for the time-management axis (#11518).
# Since #3455, file definitions: each FILE-CONTROL SELECT's organisation,
# access mode and keys (file_control_data, per EngineFile.file_control) and each
# IDCAMS DEFINE CLUSTER / AIX / PATH in JCL (vsam_define_data, per
# EngineFile.vsam_defines); GalaxyIR.vsam_files puts a SELECT's RECORD KEY at its
# byte offset in the FD record and checks it against the KEYS(l o) of the cluster
# (or the AIX behind a PATH) its DD is bound to, and against the CSD FILE.
# Since #3451, JCL job flow (job_flow_data, per EngineFile.job_flow): each job's
# steps in order with COND= / IF conditions and PROC calls, and each DSN DD's
# DISP and GDG generation; GalaxyIR.job_steps expands PROC calls into the
# procedure's steps and job_dataset_flow pairs the DDs that create a dataset with
# the DDs (of later steps, or of other jobs) that read it. Scheduler order is not
# in the repository, so cross-job edges are candidates.
# Since #3454, batch CALL USING contracts: each CALL's USING list
# (call_site_data.using_args) and each program's PROCEDURE DIVISION / ENTRY USING
# parameters (entry_point_data, per EngineFile.entry_points); GalaxyIR.call_contracts
# pairs them by position -- arity, and each argument's byte length through
# record_layout -- the batch counterpart of commarea_contracts.
# Since #3450, IMS DL/I calls (dli_call_data, per EngineFile.dli_calls): EXEC DLI
# commands and CALL 'CBLTDLI' with their operands as written; GalaxyIR.ims_calls
# resolves a CBLTDLI function code and each SSA's segment / qualification
# through the COPY-expanded working-storage VALUEs, and ims_segment_access is the
# program x segment matrix (the IMS counterpart of sql_table_access).
# Since #3477, IMS PSB / DBD generation macros and JCL IMS region steps
# (ims_gen_data, per EngineFile.ims_gen); GalaxyIR.ims_access_check joins each
# program's segment access to its PSB (the DFSRRC00 PARM, or an EXEC DLI SCHD
# PSB), the PCB whose SENSEGs include the segment, that PCB's DBD and PROCOPT.
# Since #3452, field-level data movement (data_move_data, per
# EngineFile.data_moves): GalaxyIR.data_flows resolves each MOVE / COMPUTE /
# STRING ... operand to its storage span (record, offset, bytes -- so group moves
# and REDEFINES overlays meet by storage, not by name), and field_lineage follows
# a field through the program, across CALL USING / COMMAREA storage, to the
# channel endpoints (FD records, SQL host variables, DL/I I/O areas, CICS
# FILE / MAP / QUEUE / CONTAINER records).
# Since #3490, a COBOL `COPY <mapset>` that no real copybook answers gets the
# symbolic map its BMS source generates (core/bms_symbolic.py, parsed by the
# record parser; EngineFile.symbolic_copies, never in `files`), so screen fields
# resolve to storage; GalaxyIR.symbolic_map_layouts lists every generated map.
# Since #3496, the web-services assistant JCL (web_service_data, per
# EngineFile.web_services): GalaxyIR.api_surface joins each service's program
# and request / response copybooks, with the CSD's URIMAP / PIPELINE /
# WEBSERVICE / TCPIPSERVICE definitions.
# Since #4457, section-level COPY ... REPLACING statements (copy_statement_data,
# per EngineFile.copy_statements) that close the record entry above them.
# Since #3494, the CSD's REMOTESYSTEM definitions and call sites' SYSID
# (call_site_data.sysid): GalaxyIR.remote_programs / remote_calls (DPL, remote
# START) / remote_resources (function-shipped FILE / TD / TS queues).
# Since #3493, GalaxyIR.dynamic_call_targets lists the programs a data-name LINK /
# XCTL / CALL can name (its VALUE, an OCCURS table over a VALUE-filled REDEFINES,
# MOVEd literals), GalaxyIR.navigation is the CICS program-to-program flow, and
# completeness counts a data-name site as resolved when a candidate is here.
# Since #3492 the file-I/O verbs are data moves too (READ INTO: the FD record ->
# the area; WRITE FROM: the area -> the record), an FD's 01 records share one
# storage key, and they carry a field's offset as a group MOVE does.
# Since #3348 the refractor CONSUMES these channels, not only stores and compares
# them: with a DB, cobol_refractor_controller.process_payload takes a program's DD
# lineage and dynamic CALLs (dataset_data, with each OPEN's line -- open_sites --
# and call_site_data) and its schemas (record_data) from here via
# engine_sourcing.py, and records the source per field (metadata.ir_sources); the
# forge readers are the fallback for a DB from before a channel.
# NOT in the DB, so still owned by the forge tools:
# reachability-based dead code. `usage_status` is a same-file "name mentioned
# elsewhere" test, not reachability -- it is carried as data and must not be fed
# to dead-code masking. See docs/refraction_engine_differential.md for the
# measured deltas.
# ==============================================================================
import bisect
import dataclasses
import fnmatch
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from gitgalaxy.core.cobol_preprocessor import replace_text as _replace_text  # #5648: shared with det/
from gitgalaxy.core.compiler_options import effective as effective_options
from gitgalaxy.core.copy_libraries import copy_member_stem
from gitgalaxy.core.invocation_resolver import SQL_ROUTINE_LANGUAGES
from gitgalaxy.core.jcl_proc import JclProcRefused, _jcllib_order
from gitgalaxy.core.jcl_proc import _substitute as _jcl_symbols
from gitgalaxy.core.jcl_runners import _IMS_RUNNERS, _TSO_RUNNERS, systsin_programs
from gitgalaxy.core.job_flow import ASSEMBLER_PROCS, ASSEMBLER_PROGRAMS, _statements
from gitgalaxy.core.source_text import read_source
from gitgalaxy.core.unicode_paths import nfc
from gitgalaxy.security.redaction import KEEP_SOURCE_LITERALS
from gitgalaxy.security.secret_text import REDACTED
from gitgalaxy.standards.vendor_catalog import (
    VENDOR_PRODUCT_META,
    lookup_vendor,
    system_copybook_regex,
    system_program_regex,
    verb_to_context,
)
from gitgalaxy.tools.cobol_to_cobol import pli_mapping

# Subsystem hit columns carried per file. They are rule-hit counts, not block
# counts: arch_io/arch_ipc mix EXEC SQL, EXEC DLI, CICS verbs and CALL.
# raw_arch_api (#3576): a PL/I file's `api` hit is its PROC OPTIONS(MAIN | FETCHABLE)
# (or EXPORTS / label: ENTRY) -- what makes a PL/I member a program, not an include.
SIGNAL_COLUMNS = ("arch_io", "arch_ipc", "arch_ui_framework", "arch_concurrency", "def_listeners", "raw_arch_api")

# The IBM mainframe language family (#2516). hlasm is detected but is a
# wrap-or-retire boundary, not a migration target (#3122 scope note 1).
MAINFRAME_LANGUAGES = ("cobol", "jcl", "bms", "pli", "db2_sql", "rexx", "hlasm", "csd")

# #3211-followup: the call_site_data verbs whose target is a TRANSACTION, not a
# program. They ride in call_site_data next to program invocations, so
# unresolved_calls() must not count them as unresolved program calls -- their
# target resolves through the transaction map, never the PROGRAM-ID index.
# Kept local (not imported from gitgalaxy.core) so this reader stays loadable
# against any master DB without pulling in the engine; the producer's canonical
# copy is mainframe_boundary.TRANSACTION_ROUTING_VERBS.
TRANSACTION_ROUTING_VERBS = ("RETURN TRANSID", "START TRANSID", "RUN TRANSID")


@dataclass
class EngineUnit:
    name: str
    start_line: int
    loc: int
    usage_status: int
    # #4404: the owning program of a unit in a multi-program source (_attribute_programs); None
    # in a one-program source.
    program: str | None = None


@dataclass
class EngineCall:
    """One invocation site (#3200): COBOL CALL, CICS LINK/XCTL, JCL EXEC PGM=.

    `target` is the program NAME (a literal as written, or an identifier read
    through its working-storage VALUE clause) and is None when even the name
    could not be determined. `resolves_to` is the repository file declaring that
    PROGRAM-ID, and is None for a Language Environment service, a system utility
    or any program that simply is not in this repository. Both Nones are data,
    not gaps: they are what the old pipeline's `unresolved_calls` was about.
    """

    verb: str
    form: str
    operand: str | None
    target: str | None
    resolves_to: str | None
    line: int
    # #3355: the COMMAREA contract operands of a CICS LINK/XCTL/RETURN TRANSID
    # site, as written (upper-cased, whitespace-collapsed): the record passed and
    # the LENGTH/DATALENGTH expressions. None when the site states none, and on a
    # DB written before the columns existed.
    commarea: str | None = None
    commarea_length: str | None = None
    commarea_datalength: str | None = None
    # #3454: a batch CALL's USING list, comma-joined by position (call_using.py).
    using_args: str | None = None
    # #3494: a CICS LINK / START's SYSID(...) as written (the region it ships to).
    sysid: str | None = None

    @property
    def using(self) -> list:
        """The USING arguments in order (`CONTENT:X` / `VALUE:X` keep their mode)."""
        return [a for a in (self.using_args or "").split(",") if a]


@dataclass
class EngineEntryPoint:
    """A program entry point (#3454), from `entry_point_data`: the PROCEDURE
    DIVISION or an `ENTRY 'X'`, with its USING `params` (comma-joined, or None)."""

    kind: str
    entry_name: str | None
    params: str | None
    line: int

    @property
    def parameters(self) -> list:
        return [p for p in (self.params or "").split(",") if p]


@dataclass
class EngineDataset:
    """One dataset boundary fact (#3201).

    A COBOL row is a `SELECT ... ASSIGN` with the OPEN modes actually used
    (`internal_name`, `dd_name`, `modes`); a JCL row is a DD binding
    (`step_name`, `dd_name`, `dsn`). Joining the two on `dd_name` is the
    dataset lineage -- see `GalaxyIR.dataset_lineage`.
    """

    step_name: str | None
    internal_name: str | None
    assign_name: str | None
    dd_name: str
    modes: list
    dsn: str | None
    line: int
    # #3345: the JCL DSN with its symbols resolved (None unless every one did) and
    # how -- literal / resolved / proc_default / ambiguous / unresolved. Both None
    # on a COBOL row and on a DB written before the columns existed.
    dsn_resolved: str | None = None
    dsn_resolution: str | None = None
    # #3348: a COBOL row's OPEN sites, [(mode, line)] in line order; None on a JCL row
    # and on a DB written before the column existed (the refractor then keeps the forge).
    open_sites: list | None = None

    @property
    def is_binding(self) -> bool:
        """True for a JCL DD -> dataset binding, False for a COBOL SELECT."""
        return self.dsn is not None

    @property
    def dataset_name(self) -> str | None:
        """The dataset this binding names, for joining bindings ACROSS jobs (#3345).

        The resolved DSN when this file determined it (`literal`/`resolved`), the
        raw DSN when it names no symbol (a DB written before #3345), and None
        otherwise: a `proc_default`, `ambiguous` or `unresolved` DSN is not a name
        two jobs can be said to share -- a caller elsewhere may bind something else.
        """
        if not self.is_binding:
            return None
        if self.dsn_resolution in ("literal", "resolved"):
            return self.dsn_resolved
        if self.dsn_resolution is None and "&" not in (self.dsn or ""):
            return self.dsn
        return None


@dataclass
class EngineDataItem:
    """One DATA DIVISION data description entry (#3246).

    A flat record straight out of `record_data`, plus the `children` the reader
    threads onto it so callers can walk the `01/05/10/...` tree. `section` is the
    owning DATA DIVISION section (WORKING-STORAGE / LINKAGE / LOCAL-STORAGE /
    FILE); `fd_name` is the FILE SECTION `FD`/`SD` a `01` binds to, None outside
    the FILE SECTION. `pic`/`usage`/`value` are None on a group item; `occurs_max`
    is None when the item is not a table, and `occurs_depending_on` names the
    controlling item of a variable-length OCCURS. `redefines` names the item this
    one overlays. Levels 66/88 describe the item above them and never carry
    children.

    PL/I DECLAREd structures (#3250) ride the same shape: `usage` is the data type
    as written (`FIXED DEC(7,2)`, `CHAR(10) VARYING`), `section` the root's storage
    class, `redefines` the DEFINED base, `occurs_depending_on` the REFER name, and
    `attributes` the item's full attribute text (None for COBOL).
    """

    ordinal: int
    parent_ordinal: int | None
    level: int
    name: str
    section: str | None
    fd_name: str | None
    pic: str | None
    usage: str | None
    occurs_min: int | None
    occurs_max: int | None
    occurs_depending_on: str | None
    redefines: str | None
    value: str | None
    line: int
    children: list = field(default_factory=list)  # EngineDataItem
    attributes: str | None = None  # #3250: PL/I attribute text; None for COBOL
    # #3355: the COPY member(s) that expand right after this entry, comma-separated
    # (`01 DFHCOMMAREA.` + `COPY INQCUST.` -> 'INQCUST'); None when no COPY follows.
    copy_members: str | None = None
    # #4265: the library-name each `copy_members` COPY names (`COPY DATEWS IN SHRCPY`), comma-separated in
    # the same order, "" for an unqualified COPY; None when none names one (record_data.copy_libraries).
    copy_libraries: str | None = None
    # #4265: each `copy_members` COPY's REPLACING operands (record_data.copy_replacing, JSON): None, or a
    # list parallel to the members of None / [[from, to(, LEADING|TRAILING)], ...].
    copy_replacing: str | None = None
    # #3694: the item codes SIGN ... SEPARATE, so a DISPLAY sign takes a byte of its own --
    # before the digits when `sign_leading` (SIGN LEADING SEPARATE), else after them.
    sign_separate: bool = False
    sign_leading: bool = False
    # #4266: SYNCHRONIZED ('SYNC' / 'SYNC LEFT' / 'SYNC RIGHT'; None without it) -- a binary, floating or
    # pointer item then starts on its boundary, after slack bytes (_sync_boundary); JUSTIFIED and BLANK
    # WHEN ZERO as coded; a 66 entry's RENAMES operands (`A` / `A THRU B`, qualifiers as `X OF Y`).
    sync: str | None = None
    justified: bool = False
    blank_when_zero: bool = False
    renames: str | None = None
    # #3820: {symbol: currency string} for each declared currency symbol the PIC
    # uses; a string of None means the estate declares that symbol with different
    # strings, so its width is unknown. Empty when the PIC uses none.
    currency: dict = field(default_factory=dict)
    # #4245: the PROGRAM-ID whose DATA DIVISION declares the item, in a source holding several
    # programs (nested, or batch-compiled siblings); None in a one-program source or a copybook.
    # Derived from `line` and the programs' PROCEDURE DIVISION lines (_attribute_programs).
    program: str | None = None

    @property
    def is_group(self) -> bool:
        """A group item has subordinate items and no PIC or data type of its own.

        A PL/I elementary item carries its type in `usage` with no PIC
        (`2 NAME CHAR(17)`, #3250), so a missing PIC alone does not make a group;
        a childless root with no type of its own (`01 REC.` + COPY, a PL/I
        `1 B01 BASED(P), %INCLUDE ...`) still does.
        """
        if self.level in (66, 88):
            return False
        return bool(self.children) or not (self.pic or self.usage)

    @property
    def occurs(self) -> int | None:
        """The (max) table size, or None when the item is not a table."""
        return self.occurs_max


@dataclass
class EngineTransaction:
    """One CICS transaction definition (#3211-followup).

    A `DEFINE TRANSACTION(TTTT) ... PROGRAM(PPPP)` in a CSD deck (a PROGRAM's
    `TRANSID(...)` attribute is the remote-DPL mirror, not a route, #4503). `transid` is the 4-char id a user
    submits; `program` is the PROGRAM-ID it routes to as written; `resolves_to`
    is the repository file declaring that PROGRAM-ID, or None for a program this
    repository does not contain (a system transaction or an external module).
    This dataclass hangs off the DEFINING deck's EngineFile; the join to the
    program it entry-points is `GalaxyIR.transaction_map`.
    """

    transid: str
    program: str | None
    group: str | None
    profile: str | None
    resolves_to: str | None
    line: int


@dataclass
class EngineSqlColumn:
    """One column of a DB2 `EXEC SQL DECLARE <table> TABLE (...)` (#3344).

    `colno` is the 1-based column position (SYSCOLUMNS.COLNO). `sql_type` is the
    type as written (`DECIMAL`, `VARCHAR`, `TIMESTAMP WITH TIME ZONE`); `length`
    the length/precision (LOB K/M/G applied) and `scale` the DECIMAL scale, both
    None when the source writes none. `attributes` is the column-option text
    after the type (`NOT NULL WITH DEFAULT`, `FOR BIT DATA`).
    """

    colno: int
    name: str
    sql_type: str
    length: int | None
    scale: int | None
    nullable: bool
    attributes: str | None
    line: int


@dataclass
class EngineSqlTable:
    """One declared DB2 table (#3344): its name as declared and its columns in order.

    Hangs off the file that DECLAREs it -- usually a DCLGEN copybook/include
    member, which a program reaches through its `EXEC SQL INCLUDE` edge
    (copy_deps); joining the two is the consumer's job, as for record layouts.
    """

    name: str
    line: int
    columns: list = field(default_factory=list)  # EngineSqlColumn


@dataclass
class EngineSqlStatement:
    """One (embedded SQL statement, table) row (#3446), flat out of
    `sql_statement_data`. `table` is None for a statement naming none (OPEN /
    FETCH / CLOSE a cursor, COMMIT, CALL); `access` is read / insert / update /
    delete / merge / lock. Rows of one statement share `ordinal`."""

    ordinal: int
    verb: str
    table: str | None
    access: str | None
    cursor: str | None
    host_variables: list
    line: int
    # #3618: the statement text (comments stripped, whitespace collapsed, literals
    # kept); None on a DB written before the column existed.
    statement: str | None = None


@dataclass
class EngineScreenField:
    """One BMS macro statement of a map source (#3347): a DFHMSD mapset, a DFHMDI
    map or a DFHMDF field, flat out of `screen_field_data`.

    `kind` is 'mapset' | 'map' | 'field'; `parent_ordinal` is a map's mapset and a
    field's map. `name` is None for an unnamed field -- a screen literal, which
    occupies a position but never reaches the symbolic map (`is_symbolic`).
    `pos_line`/`pos_column` come from `POS=(line,col)` (a scalar `POS=n` stays in
    `attributes`), `attrb` is the ATTRB list without parentheses, `initial` the
    INITIAL literal's content. `attributes` keeps every other operand as written
    (COLOR=, HILIGHT=, a map's SIZE=, a mapset's MODE=/LANG=, ...).
    """

    kind: str
    ordinal: int
    parent_ordinal: int | None
    name: str | None
    pos_line: int | None
    pos_column: int | None
    length: int | None
    attrb: str | None
    picin: str | None
    picout: str | None
    initial: str | None
    occurs: int | None
    attributes: str | None
    line: int

    @property
    def is_symbolic(self) -> bool:
        """A named field: one that becomes `<name>L/F/A/I/O` in the symbolic map."""
        return self.kind == "field" and bool(self.name)


@dataclass
class EngineCsdResource:
    """One CSD `DEFINE <type>(<name>)` record, of any resource type (#3356).

    Hangs off the DEFINING deck (a `.csd` file, or a JCL job carrying a DFHCSDUP
    SYSIN deck inline). The attributes that join the online system to something
    else are lifted out -- `dsname` (FILE/TDQUEUE DSNAME, LIBRARY DSNAME01),
    `ddname` (TDQUEUE), `record_format`/`key_length`/`record_size`, `queue_type`
    (TDQUEUE TYPE), `plan` (DB2ENTRY/DB2CONN), `db2_entry` (DB2TRAN ENTRY),
    `transid` and `program` -- and `attributes` is the record's full operand text.
    Nothing is resolved: the joins are `GalaxyIR.cics_file_datasets`,
    `tdqueue_datasets` and `transaction_db2_plans`.
    """

    resource_type: str
    name: str
    group: str | None
    dsname: str | None
    ddname: str | None
    record_format: str | None
    key_length: int | None
    record_size: int | None
    queue_type: str | None
    plan: str | None
    db2_entry: str | None
    transid: str | None
    program: str | None
    attributes: str | None
    line: int
    # #5120: where the definition came from -- "CSD" (a deck) or "MACRO" (an assembled
    # DFHFCT / DFHPCT / DFHPPT / DFHDCT / DFHTST table, `macro_table` naming it).
    source: str = "CSD"
    macro_table: str | None = None


@dataclass
class EngineCicsResource:
    """One EXEC CICS command that names a resource (#3351-#3354), from `cics_resource_data`.

    `kind` is FILE | MAP | QUEUE | CONTAINER | CHANNEL -- or WEB | SERVICE |
    TRANSFORM (#3512; a WEB row's qualifier is CLIENT | SERVER) -- and `access` its
    direction (read | write | update | delete | browse | unlock | move | pass;
    open | converse | close | invoke | encode | decode). `operand` is
    the name operand as written; `name` its resolved value -- the literal, the
    data-name's VALUE, or the single literal MOVEd to it (`resolution` says which)
    -- and None when that is `ambiguous` (the MOVEd literals are in `candidates`),
    `unresolved` or an `expression`. `qualifier` is a MAP's mapset, a QUEUE's
    TS/TD, a CONTAINER's channel, or the program/transaction a CHANNEL is passed
    to; `qualifier_operand` the same operand as written (None for a QUEUE).
    `record` is the INTO/FROM/SET data area (`record_clause` says which).
    """

    verb: str
    kind: str
    access: str
    operand: str | None
    name: str | None
    resolution: str | None
    candidates: str | None
    qualifier_operand: str | None
    qualifier: str | None
    record_clause: str | None
    record: str | None
    attributes: str | None
    line: int
    record_cell: str | None = None  # #5119: the BLL cell of a SET(cell) command; `record` is the record it addresses

    @property
    def names(self) -> set:
        """Every name this command can touch: its resolved name, or its MOVE candidates."""
        if self.name:
            return {self.name.upper()}
        return {c.upper() for c in (self.candidates or "").split(",") if c}

    @property
    def mapset(self) -> str | None:
        """A MAP's mapset: MAPSET as resolved, or -- when the command writes no
        MAPSET -- the map name itself, which is the CICS default."""
        if self.kind != "MAP":
            return None
        return self.qualifier if self.qualifier_operand else self.name


@dataclass
class EngineCicsTask:
    """One CICS task-control command (#3449), flat out of `cics_task_data`.

    `verb` is RUN | START | START ATTACH | FETCH CHILD | FETCH ANY | FREE CHILD |
    RETRIEVE | CANCEL | DELAY | POST | WAIT EVENT | WAIT EXTERNAL | WAITCICS |
    ENQ | DEQ. `target_kind` is TRANSID or RESOURCE; `name` the target resolved
    (literal / VALUE / MOVE / the one literal a STRING builds) and None when
    `resolution` is `pattern` / `ambiguous` / `unresolved` / `expression` --
    `candidates` then holds the MOVEd literals and STRING-built fnmatch patterns.
    `channel` is CHANNEL resolved (passed by RUN/START, returned by FETCH),
    `token` the CHILD / ANY / REQID data-name, `record` the FROM/INTO/SET area.
    """

    verb: str
    target_kind: str | None
    operand: str | None
    name: str | None
    resolution: str | None
    candidates: str | None
    channel_operand: str | None
    channel: str | None
    token: str | None
    record_clause: str | None
    record: str | None
    timing: str | None
    attributes: str | None
    line: int
    record_cell: str | None = None  # #5119: as EngineCicsResource

    def matches(self, name: str) -> bool:
        """Whether `name` can be this command's target: the resolved name, or a
        candidate literal / fnmatch pattern."""
        want = name.upper()
        if self.name:
            return self.name.upper() == want
        return any(fnmatch.fnmatchcase(want, c.upper()) for c in (self.candidates or "").split(",") if c)


@dataclass
class EngineJobSubmit:
    """One piece of job-submission evidence (#3448), from `job_submit_data`.

    `kind` JOB: a COBOL literal job card, `name` the job name. `kind` EXEC: a
    COBOL literal EXEC card, `step` its step and `target` the PROC / PGM
    (`target_kind`). `kind` INTRDR: a JCL DD routed to the internal reader,
    `step` / `name` its step and ddname, `target` the step's SYSUT1 DSN.
    """

    kind: str
    step: str | None
    name: str | None
    target_kind: str | None
    target: str | None
    line: int


@dataclass
class EngineMqCall:
    """One IBM MQ call (#3447), from `mq_call_data`.

    `queue` is the queue name when one literal determines it; otherwise
    `resolution` says why not -- `trigger` (the queue whose MQ trigger started the
    transaction, MQTM-QNAME), `reply_to` (the requester's MQMD-REPLYTOQ),
    `ambiguous` (`candidates`) or `unresolved`. A PUT/GET/CLOSE inherits both from
    the MQOPEN its `handle` was matched to (`open_line`).
    """

    verb: str
    direction: str | None
    operand: str | None
    queue: str | None
    resolution: str | None
    candidates: str | None
    handle: str | None
    open_line: int | None
    options: str | None
    line: int


@dataclass
class EngineUowHandler:
    """One unit-of-work point, handler, explicit ABEND or RESP check (#3453),
    from `uow_handler_data` (see core/uow_handlers.py for the kinds).

    `condition` is the handled condition / AID key, an ABEND's ABCODE, or a
    RESP_CHECK's tested DFHRESP names comma-joined (None: the result is never
    tested). `target` is a handler paragraph (`target_kind` LABEL) or program.
    """

    kind: str
    source: str
    verb: str
    condition: str | None
    target: str | None
    target_kind: str | None
    resp_var: str | None
    attributes: str | None
    line: int


@dataclass
class EngineSpecialName:
    """One SPECIAL-NAMES clause (#3820), from `special_names_data`: CURRENCY
    (`value` the currency string, `symbol` the PICTURE SYMBOL for it) or
    DECIMAL-POINT (`value` COMMA, no symbol)."""

    clause: str
    value: str | None
    symbol: str | None
    line: int


@dataclass
class EngineCopyStatement:
    """A section-level `COPY member [IN library] REPLACING ...` (#4457): one no record_data entry carries
    (`copy_statement_data`), or one carried by the entry above it whose member opens its own 01 (`moved`).
    `replacing` is [[from, to(, LEADING|TRAILING)], ...]; `after_ordinal` the entry above it, if any."""

    member: str
    library: str | None
    replacing: list
    section: str | None
    fd_name: str | None
    after_ordinal: int | None
    line: int
    moved: bool = False


@dataclass
class EngineCompilerOption:
    """One CBL / PROCESS card option (#3828), from `compiler_options_data`: the full option
    name (abbreviations spelled out), its parenthesised value as written, the option as written."""

    option: str
    value: str | None
    written: str
    line: int


@dataclass
class EngineScarcityBound:
    """One scarcity bound (#11519), from `scarcity_bound_data`: bound kind (pool / queue /
    timeout / retry / iteration / interval), construct, literal as written, optional unit,
    whether the bound is symbolic, and line number."""

    bound_kind: str
    construct: str
    literal: str
    unit: str | None
    symbolic: bool
    line: int


@dataclass
class EngineTemporalVerb:
    """One language-neutral temporal verb (#11521), from `temporal_verb_data`:
    canonical verb (defer / await_event / serialise / spawn_detached / collect /
    cancel / step_guard), language-specific source_verb, optional target, pairing
    token, timing expression, detail qualifier, and line number."""

    verb: str
    source_verb: str
    target: str | None
    token: str | None
    timing: str | None
    detail: str | None
    line: int


@dataclass
class EngineWaitSite:
    """One Python or Go call that waits (#12650), from `wait_site_data`: what it waits on (network / process / queue),
    the call, and what limits it (own / passed_in / configured / library / unknown / unlimited / none)."""

    wait_kind: str
    construct: str
    limit: str
    line: int


@dataclass
class EngineDispatchRoleSite:
    """One guest/host/delegated dispatch-role evidence site (#11520), from `dispatch_role_data`."""

    role: str
    kind: str
    construct: str
    runtime: str | None
    line: int


@dataclass
class EngineFileControl:
    """One FILE-CONTROL SELECT (#3455), from `file_control_data`. `organization`
    is None when the clause is absent (COBOL's default is SEQUENTIAL);
    `alternate_keys` is a list of (data-name, with_duplicates)."""

    select_name: str
    assign: str | None
    organization: str | None
    access_mode: str | None
    record_key: str | None
    alternate_keys: list
    relative_key: str | None
    file_status: str | None
    fd_copies: list
    line: int
    rerun: dict | None = None  # I-O-CONTROL RERUN clause naming the file: {assign, every} (#7065)
    # The FD's written record-size clauses: {record_contains: [min, max], varying: {from, to, depending},
    # recording_mode}, only those present; None when the FD writes none (#4890).
    fd_clauses: dict | None = None


@dataclass
class EngineVsamDefine:
    """One IDCAMS DEFINE CLUSTER / AIX / PATH (#3455), from `vsam_define_data`.
    `related` is an AIX's RELATE base cluster or a PATH's PATHENTRY."""

    kind: str
    name: str | None
    organization: str | None
    key_length: int | None
    key_offset: int | None
    record_avg: int | None
    record_max: int | None
    related: str | None
    unique_key: str | None
    upgrade: str | None
    step: str | None
    line: int


@dataclass
class EngineJobFlow:
    """One JOB / STEP / DD row of a JCL file's job flow (#3451), from `job_flow_data`
    (see core/job_flow.py). `dsn` is as written without its GDG `generation`."""

    kind: str
    name: str | None
    step_ordinal: int | None
    step_name: str | None
    program: str | None
    proc: str | None
    cond: str | None
    if_cond: str | None
    in_proc: str | None
    dd_name: str | None
    dsn: str | None
    disp: str | None
    generation: str | None
    line: int
    disp_normal: str | None = None  # #3622: DISP's normal-end disposition (KEEP / CATLG / DELETE / ...)
    disp_abnormal: str | None = None  # #4891: DISP's abnormal-end disposition, None when not coded
    gdgbias: str | None = None  # #4891: a JOB row's GDGBIAS=, as written
    restart: str | None = None  # #4891: a JOB row's RESTART= step, as written (no checkid)
    restart_checkid: str | None = None  # #12139: a JOB row's RESTART=(step,checkid) checkid
    typrun: str | None = None  # #10065: a JOB row's TYPRUN=, upper-cased
    rd: str | None = None  # #4891: an EXEC row's RD=, as written
    chkpt: str | None = None  # #4891: a DD row's CHKPT=, upper-cased
    # #3710: a runner step (IKJEFT01 / DFSRRC00): the programs it runs and how (comma-joined,
    # in order: RUN PROGRAM / TSO CALL / TSO EXEC / DFSRRC00), and a SYSTSIN read from a member.
    runs: str | None = None
    runs_via: str | None = None
    systsin_member: str | None = None
    parm: str | None = None  # #3624: the text EXEC PARM= passes the program
    instream: str | None = None  # #4268: an INSTREAM row's SYSIN / SYMNAMES / SORTCNTL / DFSPARM body, as written
    lrecl: int | None = None  # #4268: the record length a DD row states (DCB / LRECL=), None when not stated
    recfm: str | None = None  # #4268: the record format a DD row states (FB / VB / ...), None when not stated
    # #8886: a STEP row's enclosing IF constructs, outermost first: [line of the IF, its condition, in its ELSE clause]
    if_chain: list | None = None
    # #7065: a PROC call's `PARM.procstep=` [{step, parm}] and `COND.procstep=` [{step, cond}], in coded order
    parm_overrides: list | None = None
    cond_overrides: list | None = None
    # #4891: a SYSOUT row's class as written (`*` is the job's MSGCLASS, None when omitted) and its OUTPUT= references
    sysout: str | None = None
    output_refs: list | None = None
    # #4891: a STEP row's {"call": the symbols its EXEC of a procedure assigns, "defaults": its PROC statement's}
    symbols: dict | None = None
    # #4891: a DD row whose `dsn` was bound from the symbol values in force where an INCLUDE group put it (not the
    # scan's own resolution, which reads the member's lines, not the job's)
    bound: bool = False


@dataclass
class EngineDliCall:
    """One IMS DL/I call (#3450), from `dli_call_data`, operands as written
    (see core/dli_calls.py); resolution is GalaxyIR.ims_calls'."""

    interface: str
    function: str | None
    function_operand: str | None
    pcb: str | None
    io_area: str | None
    segments: str | None
    ssas: str | None
    where: str | None
    psb: str | None
    line: int


@dataclass
class EngineDataMove:
    """One source -> target pair of a data-moving statement (#3452), from
    `data_move_data` (see core/data_moves.py for the verbs and operand forms)."""

    verb: str
    source: str | None
    source_kind: str | None
    target: str
    corresponding: bool
    source_refmod: bool
    target_refmod: bool
    line: int
    # #3655: the reference modifications as written (`1:LENGTH OF X`); None without
    # one, and on a DB written before the columns existed.
    source_refmod_text: str | None = None
    target_refmod_text: str | None = None


_WEB_FIELDS = ("assistant", "direction", "program", "uri", "request", "response", "interface", "container", "binding",
               "document", "transaction")  # fmt: skip


@dataclass
class EngineWebService:
    """One web-services assistant step (#3496), from `web_service_data` (see
    core/web_services.py): the program a provider exposes at `uri` (or a requester
    calls out from), its request / response copybook members, and the rest."""

    assistant: str | None
    direction: str | None
    program: str | None
    uri: str | None
    request: str | None
    response: str | None
    interface: str | None
    container: str | None
    binding: str | None
    document: str | None
    transaction: str | None
    line: int


@dataclass
class EngineImsGen:
    """One IMS PSB / DBD macro statement or JCL IMS region step (#3477), from
    `ims_gen_data` (see core/ims_gen.py for the kinds)."""

    kind: str
    name: str | None
    parent: str | None
    owner: str | None
    dbd_name: str | None
    procopt: str | None
    pcb_type: str | None
    access: str | None
    bytes: int | None
    start: int | None
    psb_name: str | None
    program: str | None
    attributes: str | None
    line: int


@dataclass
class EngineFile:
    file_path: str
    language: str
    total_loc: int
    program_ids: list[str] = field(default_factory=list)
    units: list[EngineUnit] = field(default_factory=list)
    copy_deps: list[str] = field(default_factory=list)
    # #4265: per copy_deps path, the COPY forms its edge carries when the scan declared copy libraries
    # (library-names, "" for an unqualified COPY): `COPY X` and `COPY X IN LIB` can reach two files.
    copy_dep_libraries: dict[str, list[str]] = field(default_factory=dict)
    # #4265: the record tree of a COPY ... REPLACING template copybook (names with a pseudo-text tag,
    # `:TAG:-ID`); its data_items / records stay empty -- the entries exist only once replaced.
    template_records: list = field(default_factory=list)
    # #3720: every %INCLUDE member a PL/I file names, found or not (file_data.raw_imports);
    # copy_deps holds only the ones the scan resolved to a file. Empty for other languages.
    includes: list[str] = field(default_factory=list)
    signals: dict[str, int] = field(default_factory=dict)
    calls: list = field(default_factory=list)  # EngineCall, #3200
    datasets: list = field(default_factory=list)  # EngineDataset, #3201
    data_items: list = field(default_factory=list)  # EngineDataItem, flat source order, #3246
    # #4330: COPY members that stand at section level, not inside the entry above them: a member whose
    # own first entry is an 01 / 77 (it opens a record of its own), or a later member of a run that did
    # not resolve. Moved out of that entry's `copy_members` by GalaxyIR._settle_copy_members, as
    # (member, ordinal of the entry the COPY follows) -- `_copy_extension` still finds a copied record
    # continued in the program from there.
    section_copies: list = field(default_factory=list)
    # #4457: the section-level COPY ... REPLACING statements (EngineCopyStatement, source order). GalaxyIR
    # materializes each one's replaced records: their roots join `records` (in source order), every entry
    # of them is in `copied_items` -- never in `data_items`, which stays the text the program itself holds.
    # `replaced_members` are the (NFC) members whose unreplaced copybook records the program must not also
    # see under their own names.
    copy_statements: list = field(default_factory=list)
    copied_items: list = field(default_factory=list)
    replaced_members: set = field(default_factory=set)
    records: list = field(default_factory=list)  # EngineDataItem tree roots (01/77), #3246
    # #3348: the DB has record_data, so an empty `data_items` means "no items", not "not read".
    records_read: bool = False
    transactions: list = field(default_factory=list)  # EngineTransaction, #3211-followup
    sql_tables: list = field(default_factory=list)  # EngineSqlTable, #3344
    sql_statements: list = field(default_factory=list)  # EngineSqlStatement, source order, #3446
    screen_fields: list = field(default_factory=list)  # EngineScreenField, flat source order, #3347
    csd_resources: list = field(default_factory=list)  # EngineCsdResource, source order, #3356
    cics_resources: list = field(default_factory=list)  # EngineCicsResource, source order, #3351-#3354
    cics_tasks: list = field(default_factory=list)  # EngineCicsTask, source order, #3449
    job_submits: list = field(default_factory=list)  # EngineJobSubmit, source order, #3448
    mq_calls: list = field(default_factory=list)  # EngineMqCall, source order, #3447
    uow_handlers: list = field(default_factory=list)  # EngineUowHandler, source order, #3453
    file_control: list = field(default_factory=list)  # EngineFileControl, source order, #3455
    vsam_defines: list = field(default_factory=list)  # EngineVsamDefine, source order, #3455
    job_flow: list = field(default_factory=list)  # EngineJobFlow, source order, #3451
    entry_points: list = field(default_factory=list)  # EngineEntryPoint, source order, #3454
    dli_calls: list = field(default_factory=list)  # EngineDliCall, source order, #3450
    ims_gen: list = field(default_factory=list)  # EngineImsGen, source order, #3477
    data_moves: list = field(default_factory=list)  # EngineDataMove, source order, #3452
    web_services: list = field(default_factory=list)  # EngineWebService, source order, #3496
    special_names: list = field(default_factory=list)  # EngineSpecialName, source order, #3820
    compiler_options: list = field(default_factory=list)  # EngineCompilerOption, source order, #3828
    scarcity_bounds: list = field(default_factory=list)  # EngineScarcityBound, source order, #11519
    temporal_verbs: list = field(default_factory=list)  # EngineTemporalVerb, source order, #11521
    dispatch_role_sites: list = field(default_factory=list)  # EngineDispatchRoleSite, source order, #11520
    wait_sites: list = field(default_factory=list)  # EngineWaitSite, source order, #12650
    # #3490: symbolic maps generated from BMS source for COPY members no real
    # copybook answers (EngineFile, file_path `<bms>#<MAPSET>`); never in `files`.
    symbolic_copies: list = field(default_factory=list)
    # #5649: GitGalaxy's stand-in copybooks (core/copy_libraries) for registered system members the
    # repository does not ship (file_path `stand-in#<MEMBER>`); read only by _copybook_file.
    stand_in_copies: list = field(default_factory=list)

    @property
    def is_program(self) -> bool:
        """A program carries a PROGRAM-ID (class_data). Units alone are not enough: a
        procedure copybook has paragraphs but is compiled into its includer."""
        return bool(self.program_ids)

    def compiler_option(self, name: str, default: str | None = None) -> str | None:
        """#3828: an option's effective value on this file's CBL / PROCESS cards (the last card
        wins; `compiler_option("INTDATE", "ANSI")`), else `default`."""
        options = effective_options([{"option": o.option, "value": o.value} for o in self.compiler_options])
        return options.get(name.upper()) or default


# #4891: the symbol values a procedure step takes unread: one carrying a delimiter would change how the statement
# parses once substituted, so it is left to be refused
_PLAIN_VALUE = re.compile("[A-Z0-9@#$." + "-]*|" + r"\+[0-9]{1,3}")  # `+n`: a GDG generation
_PARM_VALUE = re.compile("[^&'(), ]*")
_QUALIFIER = "[A-Z@#$]" + "[A-Z0-9@#$-]{0,7}"
# a name a symbol formed: IBM's own nested-symbols example (JCL Reference, Table 13) binds `X&A..&B..&C` to X.456.789, so
# a qualifier AFTER the first may start with a digit when its symbol gave it; the first still starts with a letter
_BOUND_QUALIFIER = "[A-Z0-9@#$-]{1,8}"
_BOUND_DSNAME = re.compile(
    rf"(?=[^(]{{1,44}}(?:\(|$)){_QUALIFIER}(?:\.{_BOUND_QUALIFIER})*(?:\([A-Z0-9@#$+-]{{1,8}}\))?"
)


def _substituted(text: str | None, values: dict[str, str], allowed: re.Pattern) -> str | None:
    """#4891: `text` with each `&name` / `&name.` replaced from `values` (`&&` left as written), or `text` as written
    when any name it holds has no value of the `allowed` shape."""
    if not text or "&" not in text:
        return text
    try:
        return _jcl_symbols(text, {k: v for k, v in values.items() if allowed.fullmatch(v)})
    except JclProcRefused:
        return text


# #4891: what a substituted field must read as to replace the text as written. A PGM that turns out to be a runner
# stays unread: what the runner runs is found from the PGM as written.
_PROGRAM = re.compile("[A-Z@#$][A-Z0-9@#$]{0,7}")
_COND_VALUE = re.compile("[A-Z0-9@#$.]+")
_DISP_STATUS = re.compile("NEW|OLD|SHR|MOD")
_DISP_END = re.compile("KEEP|CATLG|DELETE|PASS|UNCATLG")
_SYSOUT_CLASS = re.compile("[A-Z0-9*]")
_RUNNER_PROGRAMS = _TSO_RUNNERS | _IMS_RUNNERS


def _output_named(ref: str, step: str, named: set) -> bool:
    """#10086: whether `OUTPUT=ref` names an OUTPUT statement (`*.NAME`: this step's, else the job's; `*.STEP.NAME`).
    A reference of another shape (a symbol, a deeper qualification) is not judged here: True."""
    parts = ref[2:].split(".") if ref.startswith("*.") else []
    if len(parts) == 1:
        return (step or None, parts[0]) in named or (None, parts[0]) in named
    if len(parts) == 2:
        return (parts[0], parts[1]) in named
    return True


_SYMBOL_NAME = re.compile(r"&([A-Z@#$][A-Z0-9@#$]*)", re.I)  # #4891: a JCL symbol's name
_NEST_LEVELS = 15  # JCL Reference: procedures nest up to 15 levels
_COND_ON_STEP = re.compile(r"[0-9][ \t]*,[ \t]*[A-Z]{2}[ \t]*,")  # a COND test that names a step
_DD_KINDS = ("DD", "DUMMY", "SYSOUT", "TEMP", "UNCARRIED")


def _bound_field(text: str | None, values: dict[str, str], result: re.Pattern) -> str | None:
    """#4891: `text` with its symbols replaced when that gives a whole `result`, else `text` as written."""
    bound = _substituted(text, values, _PARM_VALUE)
    return bound if bound and result.fullmatch(bound) else text


def _symbolic_pattern(dsn: str) -> re.Pattern | None:
    symbol_rx = re.compile(r"(@[^@.]+@|<[^>.]+>|&[^.]+\.?)")
    if not symbol_rx.search(dsn):
        return None
    regex_parts = []
    matches = list(symbol_rx.finditer(dsn))
    last_idx = 0
    for i, m in enumerate(matches):
        start, end = m.span()
        symbol_text = m.group(1)
        regex_parts.append(re.escape(dsn[last_idx:start]))
        is_first_qualifier = (
            i == 0
            and start == 0
            and (
                end == len(dsn) or (symbol_text.endswith(".") and end < len(dsn) and dsn[end] == ".") or dsn[end] == "."
            )
        )
        if is_first_qualifier:
            regex_parts.append(r"(?:[A-Z0-9@#$-]+\.)*[A-Z0-9@#$-]+")
        else:
            regex_parts.append(r"[A-Z0-9@#$-]+")
        last_idx = end
    regex_parts.append(re.escape(dsn[last_idx:]))
    return re.compile("^" + "".join(regex_parts) + "$")


@dataclass
class GalaxyIR:
    db_path: Path
    repo_name: str
    commit_hash: str
    files: dict[str, EngineFile]
    # #3710: the scanned source tree, when the caller has it: a runner step's SYSTSIN read
    # from a dataset member (a `.ctl` file the scan does not record) is read from here.
    source_root: Path | None = None
    # #3909: {file_path: code page} of each file the scan decoded with the estate's declared page
    # (file_data.source_decode 'declared'), so every later read of it decodes it the same way.
    source_pages: dict[str, str] = field(default_factory=dict)
    # #4421: the --copy-libraries reports persisted with the snapshot (repo_data): the members a
    # program's search order finds in several libraries (#4265) and the COPYs no declared library
    # holds (#4420). None: the scan declared no copy libraries (or the DB predates the columns).
    copy_member_collisions: list[dict[str, Any]] | None = None
    copy_member_gaps: list[dict[str, Any]] | None = None

    def source_page(self, file_path: str) -> str | None:
        """#3909: the declared code page the scan decoded `file_path` (repo-relative) with; None for a
        file it read as UTF-8 or by a guess -- a later read then takes the same ladder unaided."""
        return self.source_pages.get(nfc(file_path.replace("\\", "/")))

    def programs(self, language: str = "cobol") -> list[EngineFile]:
        return sorted(
            (f for f in self.files.values() if f.language == language and f.is_program),
            key=lambda f: f.file_path,
        )

    def inventory(self, languages: tuple[str, ...] = MAINFRAME_LANGUAGES) -> dict[str, dict[str, int]]:
        """Per-language file and unit counts over `languages`, for files the engine extracted units from."""
        out: dict[str, dict[str, int]] = {}
        for f in self.files.values():
            if f.language not in languages or (not f.units and not f.program_ids):
                continue
            row = out.setdefault(f.language, {"files": 0, "units": 0})
            row["files"] += 1
            row["units"] += len(f.units)
        return dict(sorted(out.items(), key=lambda kv: -kv[1]["units"]))

    def dataset_lineage(self, language: str = "cobol") -> list:
        """Program P opens DD X for MODE; job J step S binds DD X to dataset D.

        #3201's question, answered from the DB alone. Each entry is a dict with
        `program`, `dd_name`, `modes`, `job`, `step` and `dsn`, plus (#3345)
        `dsn_resolved`/`dsn_resolution` and `dataset` -- the joinable name
        (`EngineDataset.dataset_name`), None unless this job determined it. A program DD
        that no job in the repository binds still appears, with `job`/`dsn`
        None: an unbound DD is a real finding (the dataset is allocated by a
        job that is not in this repository), not something to drop silently.

        The job is found through the `EXEC PGM=` call sites that resolve to the
        program, so this only reports a binding a real step actually made.
        """
        # ddname -> the JCL bindings for it, per (job path, job in the file (#10008), step).
        bindings: dict[tuple[str, int, str | None, str], list] = {}
        for f in self.files.values():
            for ds in f.datasets:
                if ds.is_binding:
                    key = (f.file_path, self._job_at(f, ds.line), ds.step_name, ds.dd_name)
                    bindings.setdefault(key, []).append(ds)

        # #5072: the step an EXEC PGM= sits in. The call row has no step name, but its line is the STEP row's line.
        # Only a top-level step counts: a PROC step (`in_proc`) keeps the whole job (step None).
        step_at: dict[tuple[str, int], str] = {}
        job_steps: dict[tuple[str, int], set] = {}
        for f in self.files.values():
            for r in f.job_flow:
                if r.kind == "STEP" and not r.in_proc and r.step_name:
                    step_at[(f.file_path, r.line)] = r.step_name
                    job_steps.setdefault((f.file_path, self._job_at(f, r.line)), set()).add(r.step_name)

        # program path -> the (file, job in it, step) that EXEC PGM= it (step None: not known, so the whole job).
        runners: dict[str, list] = {}
        for f in self.files.values():
            for call in f.calls:
                if call.verb == "EXEC PGM" and call.resolves_to:
                    runners.setdefault(call.resolves_to, []).append(
                        (f.file_path, self._job_at(f, call.line), step_at.get((f.file_path, call.line)))
                    )
        # #5034: a statically CALLed subprogram runs in its caller's step, under that step's DDs (CardDemo CBSTM03B,
        # called by CBSTM03A): every job that runs a program also runs what it CALLs, however deep. A CALL through a
        # data item is followed only on one provable value (below).
        callees: dict[str, set] = {}
        for f in self.files.values():
            for call in f.calls:
                # a CALL through a data item the resolver bound through its VALUE is judged below (#5072): a MOVE of
                # another value into it makes the target a run-time choice
                if call.verb == "CALL" and call.resolves_to and call.form != "identifier":
                    callees.setdefault(f.file_path, set()).add(call.resolves_to)
        # #5072: a CALL through a data item is followed only where the item has ONE provable value: a single
        # candidate (VALUE, one MOVE literal) and no MOVE from an item whose content is unknown. Several values, a
        # table or an unknown source stay unfollowed (the target is chosen at run time). Costly (data_flows over the
        # whole IR), so only when some job runs a program at all.
        if runners:
            for d in self.dynamic_call_targets():
                cands = d["candidates"]
                if d["verb"] == "CALL" and len(cands) == 1 and not d["other_sources"] and cands[0]["resolves_to"]:
                    callees.setdefault(d["file"], set()).add(cands[0]["resolves_to"])
        for prog, runs in list(runners.items()):
            seen, todo = {prog}, [prog]
            while todo:
                for callee in sorted(callees.get(todo.pop(), ())):
                    if callee not in seen:
                        seen.add(callee)
                        todo.append(callee)
                        known = runners.setdefault(callee, [])
                        known.extend(r for r in runs if r not in known)

        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            if f.language != language:
                continue
            for ds in f.datasets:
                if ds.is_binding:
                    continue
                matched = False
                for job_path, run_job, run_step in runners.get(f.file_path, []):
                    for (bj, bn, bstep, bdd), bound in bindings.items():
                        if bj != job_path or bn != run_job or bdd != ds.dd_name:
                            continue
                        # #5072: IBM gives a step only its own DDs; a binding of another top-level step of the job
                        # is not this run unit's. A binding in a PROC step or override is kept (not scoped here).
                        if run_step and bstep != run_step and bstep in job_steps.get((bj, bn), ()):
                            continue
                        for b in bound:
                            matched = True
                            out.append(
                                {
                                    "program": f.file_path,
                                    "dd_name": ds.dd_name,
                                    "modes": list(ds.modes),
                                    "job": bj,
                                    "step": bstep,
                                    "dsn": b.dsn,
                                    "dsn_resolved": b.dsn_resolved,
                                    "dsn_resolution": b.dsn_resolution,
                                    "dataset": b.dataset_name,
                                }
                            )
                if not matched:
                    out.append(
                        {
                            "program": f.file_path,
                            "dd_name": ds.dd_name,
                            "modes": list(ds.modes),
                            "job": None,
                            "step": None,
                            "dsn": None,
                            "dsn_resolved": None,
                            "dsn_resolution": None,
                            "dataset": None,
                        }
                    )
        return out

    def shared_datasets(self) -> dict[str, list]:
        """Dataset -> every JCL binding of it, for datasets bound by 2+ jobs (#3345).

        The job-to-job half of lineage: `JOB1 //OUT DD DSN=&HLQ..DAILY` and `JOB2
        //IN DD DSN=PROD.DAILY` are the same dataset once JOB1's HLQ resolves, and
        only then. Keyed by the dataset NAME with any member/generation suffix
        dropped (`LIB(SAM1)` and `LIB(SAM2)` are one library; `X(+1)`/`X(0)` one
        GDG). Each binding: `job`, `step`, `dd_name`, `dsn` (as written) and
        `dsn_resolved`. Only joinable names take part (`EngineDataset.dataset_name`).
        """
        by_name: dict[str, list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for ds in f.datasets:
                name = ds.dataset_name
                if name:
                    by_name.setdefault(name.split("(", 1)[0], []).append(
                        {
                            "job": f.file_path,
                            "step": ds.step_name,
                            "dd_name": ds.dd_name,
                            "dsn": ds.dsn,
                            "dsn_resolved": ds.dsn_resolved,
                            **self._job_key(f, ds.line),  # #10008
                        }
                    )
        return {n: b for n, b in sorted(by_name.items()) if len({(x["job"], x.get("job_index")) for x in b}) > 1}

    def dataset_flows(self, language: str = "cobol") -> list:
        """Program -> program data flow through a shared dataset (#3345).

        Writer W opens a DD for OUTPUT/EXTEND/I-O and its job binds that DD to
        dataset D; reader R opens a DD for INPUT/I-O and ITS job binds that DD to
        the same D. Built on `dataset_lineage`, joined on the resolved dataset
        name, so two programs whose jobs spell D through different symbols
        (`&HLQ..DAILY` under `SET HLQ=PROD`, and `PROD.DAILY`) are linked, and two
        whose DSNs could not be resolved are not. Each flow: `dataset`, `writer`,
        `reader`, and the `writer_job`/`reader_job` that made each binding.
        """
        writers: dict[str, list] = {}
        readers: dict[str, list] = {}
        for e in self.dataset_lineage(language):
            if not e["dataset"]:
                continue
            name = e["dataset"].split("(", 1)[0]
            modes = set(e["modes"])
            if modes & {"OUTPUT", "EXTEND", "I-O"}:
                writers.setdefault(name, []).append(e)
            if modes & {"INPUT", "I-O"}:
                readers.setdefault(name, []).append(e)
        flows = []
        for name in sorted(writers):
            for w in writers[name]:
                for r in readers.get(name, []):
                    if w["program"] == r["program"]:
                        continue
                    flows.append(
                        {
                            "dataset": name,
                            "writer": w["program"],
                            "writer_job": w["job"],
                            "reader": r["program"],
                            "reader_job": r["job"],
                        }
                    )
        return flows

    def unresolved_calls(self) -> list:
        """Every call site that did not reach a file in this repository (#3200).

        Each entry carries `file`, `verb`, `form`, `operand`, `target` and
        `line`. `target is None` means the program name itself was unreadable (a
        dynamic CALL whose VALUE clause is in a copybook); a `target` with no
        resolution is an external program -- an LE service, a system utility, or
        a module this repository does not contain.
        """
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for call in f.calls:
                if call.resolves_to:
                    continue
                # A TRANSID-routing verb's target is a transaction, not a
                # program: it is never an unresolved PROGRAM call. Its
                # transaction is joined by transaction_map, not counted here.
                if call.verb in TRANSACTION_ROUTING_VERBS:
                    continue
                out.append(
                    {
                        "file": f.file_path,
                        "verb": call.verb,
                        "form": call.form,
                        "operand": call.operand,
                        "target": call.target,
                        "line": call.line,
                    }
                )
        return out

    def transaction_map(self, language: str = "cobol") -> list:
        """The CICS transaction map: which transaction entry-points into which program.

        #3211-followup's question, answered from the DB alone. Each entry is a
        dict with `transid`, `program` (the PROGRAM-ID as the CSD wrote it),
        `resolves_to` (the program's file, or None when the program is not in
        this repository), `group`, `profile`, `defined_in` (the CSD/JCL deck the
        DEFINE lives in) and `line`.

        `language` filters the RESOLVED program's language: with the default a
        transaction whose program is a COBOL file in the repo is reported, and so
        is one whose program does not resolve at all (an external module is still
        a real front door). A transaction that resolves to a non-`language` file
        is dropped. The COBOL in-source routing (RETURN/START/RUN TRANSID) is the
        other half and reads directly off each program's `EngineFile.calls`.
        """
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for txn in f.transactions:
                if txn.resolves_to is not None:
                    target = self.files.get(txn.resolves_to)
                    if target is not None and target.language != language:
                        continue
                out.append(
                    {
                        "transid": txn.transid,
                        "program": txn.program,
                        "resolves_to": txn.resolves_to,
                        "group": txn.group,
                        "profile": txn.profile,
                        "defined_in": f.file_path,
                        "line": txn.line,
                    }
                )
        out.sort(key=lambda t: (t["transid"], t["program"] or "", t["defined_in"]))
        return out

    def csd_resources(self, resource_type: str | None = None) -> list:
        """Every CSD resource definition in the repository (#3356), optionally one type.

        Each entry is a dict of the EngineCsdResource fields plus `defined_in` (the
        deck). `resource_type` is matched upper-case (`"FILE"`, `"DB2TRAN"`).
        """
        want = resource_type.upper() if resource_type else None
        return [
            {**r.__dict__, "defined_in": f.file_path}
            for f in sorted(self.files.values(), key=lambda x: x.file_path)
            for r in f.csd_resources
            if want is None or r.resource_type == want
        ]

    # #5120: the lifted fields two definitions of one resource can disagree on.
    _RESOURCE_COMPARED = (
        "dsname",
        "ddname",
        "record_format",
        "key_length",
        "record_size",
        "queue_type",
        "plan",
        "db2_entry",
        "program",
        "transid",
    )

    def resource_map(self) -> list:
        """One entry per (resource_type, name) merging every CSD deck and macro table (#5120).

        `definitions` lists each defining statement with its provenance (`source`
        "CSD" | "MACRO", `macro_table`, `defined_in`, `line`); `sources` is the sorted
        set of sources. `merged` holds each lifted field's value when every
        definition that states it agrees -- and None where they disagree: no source
        silently wins, the disagreement is in `resource_conflicts`. A field a
        definition does not state (a macro table with no RECSIZE) never conflicts.
        """
        grouped: dict[tuple[str, str], list] = {}
        for r in self.csd_resources():
            grouped.setdefault((r["resource_type"], r["name"]), []).append(r)
        out = []
        for (rtype, name), defs in sorted(grouped.items()):
            merged: dict[str, Any] = {}
            for fld in self._RESOURCE_COMPARED:
                values = {d[fld] for d in defs if d.get(fld) is not None}
                merged[fld] = next(iter(values)) if len(values) == 1 else None
            out.append(
                {
                    "resource_type": rtype,
                    "name": name,
                    "sources": sorted({d.get("source") or "CSD" for d in defs}),
                    "merged": merged,
                    "definitions": [
                        {
                            "source": d.get("source") or "CSD",
                            "macro_table": d.get("macro_table"),
                            "defined_in": d["defined_in"],
                            "line": d["line"],
                            **{fld: d.get(fld) for fld in self._RESOURCE_COMPARED},
                            "group": d.get("group"),
                        }
                        for d in defs
                    ],
                }
            )
        return out

    def resource_conflicts(self) -> list:
        """Where the definitions of one resource disagree, named (#5120).

        `kind` "attribute": two definitions state different values for `field`
        (`values`: each distinct value with the definitions that state it). `kind`
        "only_in": the repository defines resources through both a CSD and macro
        tables, and this resource appears in just one of them (`only_in` names it).
        Nothing is resolved: CICS installs whichever is loaded last, which the
        source tree cannot say.
        """
        entries = self.resource_map()
        out: list = []
        for e in entries:
            for fld in self._RESOURCE_COMPARED:
                by_value: dict[Any, list] = {}
                for d in e["definitions"]:
                    if d[fld] is not None:
                        by_value.setdefault(d[fld], []).append(
                            {k: d[k] for k in ("source", "macro_table", "defined_in", "line")}
                        )
                if len(by_value) > 1:
                    out.append(
                        {
                            "kind": "attribute",
                            "resource_type": e["resource_type"],
                            "name": e["name"],
                            "field": fld,
                            "values": [{"value": v, "defined": by_value[v]} for v in sorted(by_value, key=str)],
                        }
                    )
        seen = {s for e in entries for s in e["sources"]}
        if {"CSD", "MACRO"} <= seen:
            out.extend(
                {
                    "kind": "only_in",
                    "resource_type": e["resource_type"],
                    "name": e["name"],
                    "only_in": e["sources"][0],
                    "defined": [
                        {k: d[k] for k in ("source", "macro_table", "defined_in", "line")} for d in e["definitions"]
                    ],
                }
                for e in entries
                if len(e["sources"]) == 1
            )
        return out

    def _bindings_by_dataset(self) -> dict[str, list]:
        """Joinable dataset name (member/generation suffix dropped) -> its JCL DD bindings."""
        by_name: dict[str, list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for ds in f.datasets:
                name = ds.dataset_name
                if name:
                    by_name.setdefault(name.split("(", 1)[0], []).append(
                        {
                            "job": f.file_path,
                            "step": ds.step_name,
                            "dd_name": ds.dd_name,
                            "dsn": ds.dsn,
                            "dsn_resolved": ds.dsn_resolved,
                        }
                    )
        return by_name

    def _programs_by_dataset(self) -> dict[str, list]:
        """Joinable dataset name -> the batch programs whose lineage reaches it."""
        by_name: dict[str, list] = {}
        for e in self.dataset_lineage():
            if e["dataset"]:
                by_name.setdefault(e["dataset"].split("(", 1)[0], []).append(
                    {"program": e["program"], "dd_name": e["dd_name"], "modes": e["modes"], "job": e["job"]}
                )
        return by_name

    def cics_file_datasets(self) -> list:
        """CICS file name -> dataset, joined to the batch dataset lineage (#3356).

        A CSD `DEFINE FILE(F) ... DSNAME(D)` is how CICS names a dataset: an
        online program's `EXEC CICS READ FILE('F')` reads D. Each entry carries the
        CICS side (`file`, `group`, `dsname`, `record_format`, `key_length`,
        `record_size`, `defined_in`, `line`) and the batch side joined on the
        dataset NAME (`dataset_data`, #3201, through the #3345 resolved DSN):
        `bindings` -- every JCL DD that binds D (`job`, `step`, `dd_name`, `dsn`,
        `dsn_resolved`) -- and `batch_programs` -- every program whose
        `dataset_lineage` reaches D (`program`, `dd_name`, `modes`, `job`). A FILE
        no job in the repository binds still appears with both lists empty: the
        dataset is maintained outside this repository, a real finding. A FILE
        with no DSNAME (resolved at run time from the region's DD) has
        `dsname` None and joins nothing.
        """
        bindings = self._bindings_by_dataset()
        programs = self._programs_by_dataset()
        out = []
        for r in self.csd_resources("FILE"):
            key = (r["dsname"] or "").split("(", 1)[0]
            out.append(
                {
                    "file": r["name"],
                    "group": r["group"],
                    "dsname": r["dsname"],
                    "record_format": r["record_format"],
                    "key_length": r["key_length"],
                    "record_size": r["record_size"],
                    "defined_in": r["defined_in"],
                    "line": r["line"],
                    "bindings": list(bindings.get(key, [])) if key else [],
                    "batch_programs": list(programs.get(key, [])) if key else [],
                }
            )
        return out

    def tdqueue_datasets(self) -> list:
        """Extrapartition transient-data queue -> dataset (#3356).

        A `DEFINE TDQUEUE(Q) TYPE(EXTRA)` is a sequential dataset CICS writes or
        reads: either named outright (`DSNAME(D)`, `via` "dsname", joined to JCL
        bindings of D exactly as `cics_file_datasets` does) or through a DD of the
        CICS region's own startup JCL (`DDNAME(X)`, `via` "ddname"). For the
        latter, `bindings` lists every JCL DD in the repository named X -- CANDIDATE
        region bindings, since nothing in the CSD says which job starts the region;
        empty when the region JCL is not in the repository (the usual case). Only
        TYPE(EXTRA) queues: an intrapartition queue lives in CICS's own DFHINTRA
        and an INDIRECT one names another queue, not a dataset.
        """
        by_name = self._bindings_by_dataset()
        by_dd: dict[str, list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for ds in f.datasets:
                if ds.is_binding:
                    by_dd.setdefault(ds.dd_name.upper(), []).append(
                        {
                            "job": f.file_path,
                            "step": ds.step_name,
                            "dd_name": ds.dd_name,
                            "dsn": ds.dsn,
                            "dsn_resolved": ds.dsn_resolved,
                        }
                    )
        out = []
        for r in self.csd_resources("TDQUEUE"):
            if r["queue_type"] != "EXTRA":
                continue
            if r["dsname"]:
                via, bound = "dsname", by_name.get(r["dsname"].split("(", 1)[0], [])
            elif r["ddname"]:
                via, bound = "ddname", by_dd.get(r["ddname"], [])
            else:
                via, bound = None, []
            out.append(
                {
                    "queue": r["name"],
                    "group": r["group"],
                    "dsname": r["dsname"],
                    "ddname": r["ddname"],
                    "record_format": r["record_format"],
                    "record_size": r["record_size"],
                    "via": via,
                    "bindings": list(bound),
                    "defined_in": r["defined_in"],
                    "line": r["line"],
                }
            )
        return out

    def transaction_db2_plans(self) -> list:
        """Transaction -> DB2 plan, through DB2TRAN -> DB2ENTRY (#3356).

        `DEFINE DB2TRAN(N) ENTRY(E) TRANSID(T)` assigns transaction T to the
        DB2ENTRY E, and `DEFINE DB2ENTRY(E) PLAN(P)` gives E its plan; a DB2ENTRY
        may also name one transaction itself (`DB2ENTRY(E) TRANSID(T) PLAN(P)`,
        `via` "db2entry" -- `db2tran` None). Each entry: `transid` (possibly
        generic: `*` any run, `+` one character, as CICS matches them), `db2tran`,
        `db2_entry`, `plan` (None when no DB2ENTRY of that name is defined, or it
        names its plan through PLANEXITNAME), `programs` -- the programs the
        matching transactions route to per `transaction_map` (empty when none is
        defined in this repository) -- and `group`/`defined_in`/`line` of the
        assigning record. A DB2ENTRY of the same GROUP is preferred when names
        collide across groups. A transaction with no DB2TRAN/DB2ENTRY runs on the
        DB2CONN pool thread; that plan is not attributed here -- which
        transactions issue SQL at all is not a CSD fact.
        """
        entries: dict[str, list] = {}
        for r in self.csd_resources("DB2ENTRY"):
            entries.setdefault(r["name"], []).append(r)
        routes: dict[str, list] = {}
        for t in self.transaction_map():
            if t["program"] and t["program"] not in routes.setdefault(t["transid"], []):
                routes[t["transid"]].append(t["program"])

        def _programs(transid: str | None) -> list:
            if not transid:
                return []
            if "*" not in transid and "+" not in transid:
                return list(routes.get(transid, []))
            pattern = transid.replace("+", "?")  # CICS `+` is fnmatch `?`; `*` is the same
            matched: list = []
            for tid in sorted(routes):
                if fnmatch.fnmatchcase(tid, pattern):
                    matched += [p for p in routes[tid] if p not in matched]
            return matched

        out = []
        assignments = [(r, "db2tran", r["db2_entry"]) for r in self.csd_resources("DB2TRAN")]
        assignments += [(r, "db2entry", r["name"]) for r in self.csd_resources("DB2ENTRY") if r["transid"]]
        for r, via, entry_name in assignments:
            candidates = entries.get(entry_name or "", [])
            same_group = [e for e in candidates if e["group"] == r["group"]]
            entry = (same_group or candidates or [None])[0]
            out.append(
                {
                    "transid": r["transid"],
                    "via": via,
                    "db2tran": r["name"] if via == "db2tran" else None,
                    "db2_entry": entry_name,
                    "plan": entry["plan"] if entry else None,
                    "programs": _programs(r["transid"]),
                    "group": r["group"],
                    "defined_in": r["defined_in"],
                    "line": r["line"],
                }
            )
        out.sort(key=lambda e: (e["transid"] or "", e["defined_in"], e["line"]))
        return out

    # ---- #3355: the COMMAREA contract ----------------------------------------
    def _copybook_file(self, member: str, *contexts: EngineFile, library: str | None = None) -> EngineFile | None:
        """The copybook file a `COPY member` in one of `contexts` resolved to.

        Read off each context's resolved COPY edges (copy_deps) by file stem, in
        order -- the file holding the COPY first, then the program it expands
        into. None when no edge names it (a system copybook, or one not in the
        repository): the layout is then reported unexpanded, never guessed.
        """
        member = nfc(member)  # #3815: a member name and a file stem meet in NFC
        for ctx in contexts:
            hits = [p for p in ctx.copy_deps if nfc(Path(p).stem.upper()) == member]
            if len(hits) > 1 and library is not None and ctx.copy_dep_libraries:
                # #4265: the edge the COPY's own form (its library-name, or none) resolved to
                hits = [p for p in hits if library in ctx.copy_dep_libraries.get(p, ())] or hits
            if len(hits) == 1 and hits[0] in self.files:
                return self.files[hits[0]]
        for ctx in contexts:  # #3490: a symbolic map generated from BMS source
            for sym in ctx.symbolic_copies:
                if sym.file_path.rsplit("#", 1)[-1] == member:
                    return sym
        for ctx in contexts:  # #5649: a stand-in, only where the repository has no such member
            for sym in ctx.stand_in_copies:
                if sym.file_path.rsplit("#", 1)[-1] == member:
                    return sym
        return None

    # ---- #3498: skeleton completeness -------------------------------------------
    def completeness(self) -> dict:
        """How complete this scan's mainframe skeleton is, channel by channel (#3498).

        Each channel counts facts that resolved against everything else the scan
        holds, and splits the rest into `system` (a name the runtime or IBM
        supplies -- IDCAMS, DFHAID, EIBCALEN: not a gap) and named `gaps`:

          program calls   CALL / LINK / XCTL / EXEC PGM sites reaching a program in
                          the repository (a data-item target counts when a candidate
                          it can hold does, #3493); gaps: missing program, dynamic target,
                          non-COBOL program not linked (an engine gap)
          copybooks       COBOL COPY members answered by a copybook (or a generated
                          symbolic map, #3490); gap: missing copybook
          transactions    CICS programs (COBOL, PL/I and command-level assembler,
                          #3576) a transaction, a LINK / XCTL / START or a
                          web service (#3496) reaches, and CSD transactions whose
                          program exists;
                          gaps: CICS program no transaction reaches, transaction to
                          a missing program
          screens         SEND / RECEIVE MAP commands whose BMS source is scanned;
                          gaps: missing BMS source, dynamic map name
          data flows      data moves (#3452) with both operands resolved to storage
          IMS PSBs        DL/I programs whose PSB is defined in the repository
          batch entry     batch main programs (COBOL and PL/I; no CICS, not CALLed)
                          a JCL step runs

        `missing_inputs` turns the gaps into what to ask the estate owner for
        (docs/mainframe_ingestion_checklist.md): per input the gap count and up to
        five examples. `score` is the mean of the channel ratios (channels with no
        facts are left out), a coarse 0-1 summary -- read the channels.
        """
        cobol = [f for f in self.files.values() if f.language == "cobol"]
        programs = [f for f in cobol if f.is_program]
        # #3576: a PL/I program is a member with an entry point (PROC OPTIONS(MAIN), the pli
        # `api` signal) -- not a %INCLUDE fragment -- and joins the transaction and batch
        # channels like a COBOL one. A command-level CICS assembler program joins the
        # transaction channel only: a CSECT is as often a link-edited subroutine as a batch
        # main, so assembler is never scored as batch entry.
        pli = [f for f in self.files.values() if f.language == "pli" and f.signals.get("raw_arch_api")]
        hlasm = [f for f in self.files.values() if f.language == "hlasm" and f.is_program]
        channels: dict = {}
        examples: dict = {}
        vendor_hits: dict[str, list[dict[str, Any]]] = {}

        def note(inp: str, example: str) -> None:
            examples.setdefault(inp, []).append(example)

        def note_vendor(product: str, target: str, file_path: str, line: int | None, verb: str) -> None:
            vendor_hits.setdefault(product, []).append(
                {"target": target, "file": file_path, "line": line, "verb": verb}
            )

        # Program calls (JCL EXEC PGM included).
        # #5736: a SQL `CALL` names a database routine, never a program: it is no program-call gap.
        calls = [
            (f, c)
            for f in self.files.values()
            if f.language not in SQL_ROUTINE_LANGUAGES
            for c in f.calls
            if c.verb not in TRANSACTION_ROUTING_VERBS
        ]
        # A callee in a language calls are not resolved to (not a copybook or JCL
        # of the same name -- CBSA ships NEWACCNO.cpy and NEWACCNO.jcl, not the program).
        any_stem = {Path(p).stem.upper() for p, f in self.files.items() if f.language in _CALLEE_LANGUAGES}
        # #11992 estate-first rule: any program present in the estate wins over the vendor catalog.
        estate_members = any_stem | {
            pid.upper() for f in self.files.values() if _declares_programs(f) for pid in f.program_ids
        }
        dynamic = self.dynamic_call_targets()
        # A data-item target resolves when some candidate it can hold is a program here (#3493).
        dyn_ok = {
            (d["copybook"] or d["file"], d["line"]) for d in dynamic if any(c["resolves_to"] for c in d["candidates"])
        }
        ch: dict = {"resolved": 0, "total": 0, "system": 0, "vendor": 0,
              "gaps": {"missing program": 0, "dynamic target": 0, "non-COBOL program not linked": 0}}  # fmt: skip
        for f, c in calls:
            if c.resolves_to:
                ch["resolved"] += 1
            elif c.target and _SYSTEM_PROGRAM.match(c.target.upper()):
                ch["system"] += 1
                continue
            elif c.target and c.target.upper() in any_stem:
                # The program IS in the repository, in a language calls are not
                # resolved to (assembler, PL/I): an engine gap, not a missing input.
                ch["gaps"]["non-COBOL program not linked"] += 1
            elif (
                c.target
                and c.target.upper() not in estate_members
                and (entry := lookup_vendor(c.target, verb_to_context(c.verb))) is not None
            ):
                ch["vendor"] += 1
                note_vendor(entry.product, c.target.upper(), f.file_path, c.line, c.verb)
                continue
            elif c.target:
                ch["gaps"]["missing program"] += 1
                note("application programs (source or load-module list)", f"{c.target} ({f.file_path}:{c.line})")
            elif (f.file_path, c.line) in dyn_ok:
                ch["resolved"] += 1
            else:
                ch["gaps"]["dynamic target"] += 1
            ch["total"] += 1
        channels["program calls"] = ch

        # Copybooks.
        stems = {copy_member_stem(p) for p, f in self.files.items() if f.language == "cobol"}
        ch = {"resolved": 0, "total": 0, "system": 0, "vendor": 0, "gaps": {"missing copybook": 0}}
        for f in cobol:
            members = {m for it in f.data_items for m in (it.copy_members or "").split(",") if m}
            members |= {m for m, _ in f.section_copies}  # #4330
            sym = {s.file_path.rsplit("#", 1)[-1] for s in f.symbolic_copies}
            for m in sorted(members):
                if m in stems or m in sym:
                    ch["resolved"] += 1
                elif _SYSTEM_COPYBOOK.match(m):
                    ch["system"] += 1
                    continue
                elif (entry := lookup_vendor(m, "copybook")) is not None:
                    ch["vendor"] += 1
                    note_vendor(entry.product, m.upper(), f.file_path, None, "COPY")
                    continue
                else:
                    ch["gaps"]["missing copybook"] += 1
                    note("copybook libraries", f"{m} ({f.file_path})")
                ch["total"] += 1
        channels["copybooks"] = ch

        # Transactions: CICS programs reachable, CSD programs present.
        tmap = self.transaction_map()
        reached = {t["resolves_to"] for t in tmap if t["resolves_to"]}
        reached |= {c.resolves_to for f in self.files.values() for c in f.calls if c.resolves_to and c.verb != "CALL"}
        reached |= {
            c["resolves_to"] for d in dynamic if d["verb"] != "CALL" for c in d["candidates"] if c["resolves_to"]
        }
        # #3496: a program a web / JSON service exposes is a front door too.
        reached |= {
            s["program_file"]
            for s in self.api_surface()["services"]
            if s["program_file"] and s["direction"] == "provider"
        }
        for c in (c for f in self.files.values() for c in f.calls if c.verb in TRANSACTION_ROUTING_VERBS):
            prog = self._transaction_program(c.target) if c.target else None
            if prog:
                reached.add(prog)

        def issues_cics(f: EngineFile) -> bool:
            return bool(f.cics_resources or f.cics_tasks or any(c.verb in _CONTRACT_VERBS for c in f.calls)
                        or any(r.name == "DFHCOMMAREA" for r in f.records))  # fmt: skip

        def pli_cics(f: EngineFile) -> bool:
            """A PL/I program is CICS when it, or a member it %INCLUDEs, issues CICS."""
            seen, todo = {f.file_path}, [f]
            while todo:
                g = todo.pop()
                if issues_cics(g):
                    return True
                for p in g.copy_deps:
                    if p not in seen and p in self.files:
                        seen.add(p)
                        todo.append(self.files[p])
            return False

        cics = [f for f in programs if issues_cics(f)] + [f for f in pli if pli_cics(f)]
        cics += [f for f in hlasm if issues_cics(f)]
        ch = {"resolved": 0, "total": 0, "system": 0,
              "gaps": {"CICS program no transaction reaches": 0, "transaction to a missing program": 0}}  # fmt: skip
        for f in cics:
            ch["total"] += 1
            if f.file_path in reached:
                ch["resolved"] += 1
            else:
                ch["gaps"]["CICS program no transaction reaches"] += 1
                note("CSD extract (DFHCSDUP LIST / CICSPlex SM), or the web / API layer that LINKs it", f.file_path)
        for t in tmap:
            ch["total"] += 1
            if t["resolves_to"]:
                ch["resolved"] += 1
            elif t["program"] and _SYSTEM_PROGRAM.match(t["program"].upper()):
                ch["system"] += 1
                ch["total"] -= 1
            else:
                ch["gaps"]["transaction to a missing program"] += 1
                note(
                    "application programs (source or load-module list)", f"{t['program']} (transaction {t['transid']})"
                )
        channels["transactions"] = ch

        # Screens.
        ops = self.screen_bindings()
        ch = {"resolved": sum(1 for o in ops if o["bms_file"]), "total": len(ops), "system": 0,
              "gaps": {"missing BMS source": 0, "dynamic map name": 0}}  # fmt: skip
        for o in ops:
            if o["bms_file"]:
                continue
            if not o["map"]:
                ch["gaps"]["dynamic map name"] += 1  # MAP(ws-item): nothing to ask for
            else:
                ch["gaps"]["missing BMS source"] += 1
                note("BMS map sources", f"{o['mapset']}/{o['map']} ({o['program']}:{o['line']})")
        channels["screens"] = ch

        # Data flows.
        flows = self.data_flows()
        status = {k: sum(1 for fl in flows if fl["status"] == k) for k in ("resolved", "system")}
        ch = {"resolved": status["resolved"], "total": len(flows) - status["system"], "system": status["system"],
              "gaps": {"unresolved operand": sum(1 for fl in flows if fl["status"] not in ("resolved", "system"))}}  # fmt: skip
        channels["data flows"] = ch

        # IMS PSBs.
        checks = self.ims_access_check()
        progs: dict = {}
        for c in checks:
            progs[c["file"]] = progs.get(c["file"], True) and c["status"] != "no_psb"
        ch = {"resolved": sum(1 for ok in progs.values() if ok), "total": len(progs), "system": 0,
              "gaps": {"DL/I program with no PSB": sum(1 for ok in progs.values() if not ok)}}  # fmt: skip
        for path, ok in sorted(progs.items()):
            if not ok:
                note("PSB / DBD generation sources", path)
        channels["IMS PSBs"] = ch

        # Batch entry: batch main programs a JCL step runs.
        run = set()
        for job in self.job_steps():
            for st in job["steps"]:
                for step in [st, *(st.get("expands_to") or [])]:
                    if step.get("program"):
                        run.add(step["program"].upper())
                    # #3710: the program a runner (IKJEFT01 RUN PROGRAM, DFSRRC00 PARM) runs
                    run |= {r["program"].upper() for r in step.get("runner_programs") or []
                            if r.get("program") and r.get("via") != "TSO EXEC"}  # fmt: skip
        called = {c.resolves_to for f in self.files.values() for c in f.calls if c.resolves_to and c.verb == "CALL"}
        batch = [f for f in programs + pli if f not in cics and f.file_path not in called]
        ch = {"resolved": 0, "total": 0, "system": 0, "gaps": {"batch program no JCL step runs": 0}}
        for f in batch:
            ch["total"] += 1
            # A PL/I load module is named after its member (#3491's resolver rule).
            names = f.program_ids if f.language != "pli" else [Path(f.file_path).stem]
            if any(pid.upper() in run for pid in names):
                ch["resolved"] += 1
            else:
                ch["gaps"]["batch program no JCL step runs"] += 1
                note("JCL and PROC libraries", f.file_path)
        channels["batch entry"] = ch

        for ch in channels.values():
            ch["ratio"] = round(ch["resolved"] / ch["total"], 4) if ch["total"] else None
        ratios = [c["ratio"] for c in channels.values() if c["ratio"] is not None]
        missing = [
            {"input": inp, "count": len(ex), "examples": sorted(set(ex))[:5]}
            for inp, ex in sorted(examples.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ]
        if len(self.job_steps()) > 1:
            missing.append({"input": "scheduler export (CA-7 / Control-M / TWS)", "count": len(self.job_steps()),
                            "examples": ["cross-job order is not in the repository"]})  # fmt: skip
        vendor_products: list[dict[str, Any]] = []
        for product, sites in sorted(vendor_hits.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            meta = VENDOR_PRODUCT_META[product]
            ordered_sites = sorted(
                sites, key=lambda s: (s["file"], s["line"] if s["line"] is not None else -1, s["target"])
            )
            vp: dict[str, Any] = {
                "product": product,
                "count": len(ordered_sites),
                "purpose": meta["purpose"],
                "action": meta["action"],
                "sources": list(meta["sources"]),
                "call_sites": ordered_sites,
            }
            if meta["action_note"]:
                vp["action_note"] = meta["action_note"]
            if meta["generated_code"]:
                vp["generated_code"] = True
                vp["model_note"] = meta["model_note"]
            vendor_products.append(vp)
        return {
            "score": round(sum(ratios) / len(ratios), 4) if ratios else None,
            "channels": channels,
            "vendor_products": vendor_products,
            "missing_inputs": missing,
        }

    # ---- #3496: the web / API surface --------------------------------------------
    def api_surface(self) -> dict:
        """The estate's web / API surface (#3496).

        `services`: one entry per web-services assistant step (core/web_services.py)
        -- `defined_in`, `line`, `assistant`, `direction` (provider | requester),
        `uri`, `program` and `program_file` (the PROGRAM-ID's file, or None),
        `request` / `response` (copybook members) with `request_file` /
        `response_file` (the copybook, or None), `interface`, `binding`,
        `document`. `csd`: the CSD definitions that serve HTTP -- every URIMAP,
        PIPELINE, WEBSERVICE and TCPIPSERVICE, with `name`, `group`, `defined_in`
        and its kept `attributes` (a URIMAP's PATH / PROGRAM / PIPELINE).

        #3512, the program side. `invocations`: one per EXEC CICS INVOKE SERVICE /
        WEBSERVICE -- `defined_in`, `line`, `verb`, `service` (resolved, else None),
        `operand`, `channel`, `requester` (the `defined_in:line` of every requester
        step whose WSBIND file is named after the service: an installed web service
        takes its wsbind file's name) and `csd` (the file defining a CSD WEBSERVICE
        of that name, or None). Each service carries `invoked_by`, the files that
        INVOKE it (a requester's callers; empty for a provider). `http`: one per
        program and side of a hand-coded EXEC CICS WEB exchange -- `file`, `side`
        (SERVER: a hand-written HTTP provider; CLIENT: an outbound session),
        `commands` and the resolved `endpoints` (URIMAP / HOST / PATH / header names)."""
        by_pid = self._program_index()
        copybooks: dict = {}
        for path, f in self.files.items():
            if f.language == "cobol" and not f.is_program:
                copybooks.setdefault(nfc(Path(path).stem.upper()), []).append(path)  # #3815: NFC keys

        def book(member: str | None) -> str | None:
            hits = copybooks.get(nfc((member or "").upper()), [])
            return hits[0] if len(hits) == 1 else None

        services = [
            {"defined_in": f.file_path, "line": w.line, "assistant": w.assistant, "direction": w.direction,
             "uri": w.uri, "program": w.program, "program_file": by_pid.get((w.program or "").upper()),
             "request": w.request, "request_file": book(w.request), "response": w.response,
             "response_file": book(w.response), "interface": w.interface, "binding": w.binding,
             "document": w.document, "invoked_by": []}
            for f in sorted(self.files.values(), key=lambda x: x.file_path)
            for w in f.web_services
        ]  # fmt: skip
        csd = [
            {
                "type": r.resource_type,
                "name": r.name,
                "group": r.group,
                "defined_in": f.file_path,
                "attributes": r.attributes,
            }
            for f in sorted(self.files.values(), key=lambda x: x.file_path)
            for r in f.csd_resources
            if (r.resource_type or "").upper() in ("URIMAP", "PIPELINE", "WEBSERVICE", "TCPIPSERVICE")
        ]
        requesters: dict = {}
        for svc in services:
            if svc["direction"] == "requester" and svc["binding"]:
                stem = re.split(r"[/\\]", svc["binding"])[-1].rsplit(".", 1)[0].upper()
                requesters.setdefault(stem, []).append(svc)
        csd_ws = {(c["name"] or "").upper(): c["defined_in"] for c in csd if (c["type"] or "").upper() == "WEBSERVICE"}
        invocations = []
        http: dict = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind == "WEB":
                    entry = http.setdefault((f.file_path, op.qualifier), {"commands": 0, "endpoints": set()})
                    entry["commands"] += 1
                    if op.name:
                        entry["endpoints"].add(op.name)
                if op.kind != "SERVICE":
                    continue
                key = (op.name or "").upper()
                steps = requesters.get(key, []) if key else []
                for svc in steps:
                    if f.file_path not in svc["invoked_by"]:
                        svc["invoked_by"].append(f.file_path)
                invocations.append(
                    {
                        "defined_in": f.file_path,
                        "line": op.line,
                        "verb": op.verb,
                        "service": op.name,
                        "operand": op.operand,
                        "channel": op.qualifier,
                        "requester": [f"{s['defined_in']}:{s['line']}" for s in steps],
                        "csd": csd_ws.get(key) if key else None,
                    }
                )
        http_rows = [
            {"file": path, "side": side, "commands": e["commands"], "endpoints": sorted(e["endpoints"])}
            for (path, side), e in sorted(http.items(), key=lambda kv: (kv[0][0], kv[0][1] or ""))
        ]
        return {"services": services, "csd": csd, "invocations": invocations, "http": http_rows}

    def symbolic_map_layouts(self) -> dict:
        """Mapset -> {`file` (the BMS source), `items`: sorted `NAME @offset+bytes`}
        of every generated COBOL symbolic map (#3490): each named item, the I / O
        records included, at its byte offset from the start of the map record (an
        O item overlays the I record it REDEFINES; an OCCURS item's first
        occurrence, its group the whole array)."""
        out: dict = {}
        for mapset, sym in sorted(_symbolic_map_files(self.files).items()):
            spans = self._storage_spans(sym)
            items = {
                f"{it.name} @{spans[id(it)][1]}+{spans[id(it)][2]}"
                for it in sym.data_items
                if it.name != "FILLER" and it.level not in (66, 88) and id(it) in spans
            }
            out[mapset] = {"file": sym.file_path.rsplit("#", 1)[0], "items": sorted(items)}
        return out

    def copy_resolution(self, path: str) -> dict:
        """#4468: the engine's resolution of every COPY the program at `path` reaches -- for a consumer that
        expands the source itself (the det translator) and must take the member the engine chose, not search for
        one. `edges`: importer (the program, then every copybook its COPYs reach, repo-relative) -> {resolved
        file: the COPY forms' library-names (#4265; "" an unqualified COPY, empty when no libraries were
        declared)}; BMS symbolic maps (`map.bms#MAPSET`) are left out. `gaps`: the sorted [importer, member] pairs
        of those importers the scan reported (#4420). `collisions` (#4421): the sorted [importer, member, the
        library the search order took it from, [the other libraries holding it, in search order]] rows (#4486:
        the det translator takes the first library's member, as the compiler does, and warns with these)."""
        edges: dict[str, dict[str, list[str]]] = {}
        todo = [path]
        while todo:
            f = todo.pop()
            ef = self.files.get(f)
            if f in edges or ef is None:
                continue
            edges[f] = {
                d: sorted(ef.copy_dep_libraries.get(d, ())) for d in ef.copy_deps if not _SYMBOLIC_MAP.search(d)
            }
            todo += [d for d in edges[f] if d not in edges]

        def pick(rows: list[dict[str, Any]] | None) -> list[list[str]]:
            return [list(t) for t in sorted({(r["importer"], str(r["member"]).upper()) for r in rows or []
                                             if r.get("importer") in edges})]  # fmt: skip

        libraries: dict[tuple[str, str], list[Any]] = {}
        for r in self.copy_member_collisions or []:
            if r.get("importer") in edges:
                libraries.setdefault((r["importer"], str(r["member"]).upper()), [
                    r.get("library"), [str(x.get("library")) for x in r.get("shadowed") or []]])  # fmt: skip
        collisions = [[i, m, *libraries[(i, m)]] for i, m in pick(self.copy_member_collisions)]
        return {"edges": edges, "gaps": pick(self.copy_member_gaps), "collisions": collisions}

    def copy_pages(self, path: str) -> dict[str, str]:
        """#4462: {file: declared code page} over the program at `path` and every copybook its COPYs reach, for
        the files the scan decoded with the estate's declaration (`source_page`); empty when it declared none. A
        consumer that reads the sources again (the det translator) decodes them as the scan did."""
        return {f: p for f in self.copy_resolution(path)["edges"] if (p := self.source_page(f))}

    def _copy_files(self, ef: EngineFile) -> list:
        """The copybooks program `ef` COPYs: its resolved COPY edges, then the
        symbolic maps generated for the BMS mapsets it COPYs (#3490)."""
        return [self.files[p] for p in ef.copy_deps if p in self.files] + ef.symbolic_copies

    def _settle_copy_members(self) -> None:
        """#4330: the COPY members that belong to the entry they follow.

        The extractor lists every COPY between an entry and the next level number on that entry
        (`copy_members`); it cannot see the members' own levels. A level-01 (or 77) entry in copied
        text begins a new record (Enterprise COBOL), so a member whose first data entry is an 01 / 77
        ends the entry above it -- CICS `01 WS-COMMAREA.` + `COPY CUSTCOMM.` + `COPY CUSTMS.` (a
        symbolic map) + `COPY DFHAID.`: only CUSTCOMM is WS-COMMAREA's. A member that does not
        resolve to records is not guessed at: the first one stays with the entry (a gap in its
        layout, as before), a later one is a section-level copy. Every member after a moved one
        moves too (it follows the record the moved one opened). Moved members are kept on
        `EngineFile.section_copies` with the entry they follow, where they still close the record
        above them (`_expanded_children`) and a copied record continued in the program is still
        found (`_copy_extension`)."""
        for ef in self.files.values():
            if ef.language != "cobol":
                continue
            for it in ef.data_items:
                forms = [(*f, r) for f, r in zip(_copy_forms(it), _copy_replacings(it), strict=True) if f[0]]
                if not forms:
                    continue
                keep: list = []
                for i, (member, library, replacing) in enumerate(forms):
                    cb, roots = self._copy_roots(member, ef, ef, 0, library)
                    if replacing and cb is not None and not roots:
                        roots = cb.template_records  # #4265: a REPLACING template's levels are its own
                    # once one member stands at section level, the ones after it follow it there
                    if len(keep) == i and ((roots[0].level not in (1, 77)) if roots else i == 0):
                        keep.append((member, library, replacing))
                    else:
                        ef.section_copies.append((member, it.ordinal))
                        if replacing:  # #4457: the REPLACING rode the entry above; it is still this COPY's
                            ef.copy_statements.append(
                                EngineCopyStatement(
                                    member,
                                    library or None,
                                    replacing,
                                    it.section,
                                    it.fd_name,
                                    it.ordinal,
                                    it.line,
                                    True,
                                )
                            )
                if len(keep) != len(forms):
                    it.copy_members = ",".join(m for m, _, _ in keep) or None
                    # #4265: the library-names and REPLACING operands stay parallel to the members kept
                    it.copy_libraries = ",".join(lib or "" for _, lib, _ in keep) if any(k[1] for k in keep) else None
                    it.copy_replacing = json.dumps([r for _, _, r in keep]) if any(k[2] for k in keep) else None
            self._materialize_replaced_copies(ef)

    def _materialize_replaced_copies(self, ef: EngineFile) -> None:
        """#4457: the records a section-level `COPY member REPLACING ...` brings into program `ef`.

        The copybook keeps its own names (`01 INQACC-COMMAREA`, or a `:TAG:` template whose entries are no
        data-names until replaced): the program's records are those entries with the REPLACING applied
        (`COPY INQACC REPLACING INQACC-COMMAREA BY DFHCOMMAREA` -> `01 DFHCOMMAREA`), in the section and FD
        the COPY stands in. Each becomes a root in `ef.records` in source order (its entries in
        `copied_items`, with ordinals of their own). The copybook's unreplaced records are hidden from `ef` (`replaced_members`) unless a plain
        COPY of the same member also stands in it."""
        if not ef.copy_statements:
            return
        bounds = _program_bounds(ef)
        next_ordinal = max((it.ordinal for it in ef.data_items), default=-1) + 1
        plain: dict = {}
        for it in ef.data_items:
            for m in filter(None, (it.copy_members or "").split(",")):
                plain[nfc(m)] = plain.get(nfc(m), 0) + 1
        for m, _ in ef.section_copies:
            plain[nfc(m)] = plain.get(nfc(m), 0) + 1
        for st in ef.copy_statements:
            if st.moved:
                plain[nfc(st.member)] = plain.get(nfc(st.member), 0) - 1
        done: set = set()
        groups: list = []  # (statement line, the replaced entries, root first)
        for st in sorted(ef.copy_statements, key=lambda c: c.line):
            if not st.replacing or st.section == "PROCEDURE":
                continue  # #5618: a plain or procedure-division COPY row records the statement; it expands no data here
            cb, roots = self._copy_roots(st.member, ef, ef, 0, st.library)
            roots = roots or (cb.template_records if cb is not None else [])
            if cb is None or not roots:
                continue
            program = ef.program_ids[min(bisect.bisect_left(bounds, st.line), len(bounds) - 1)] if bounds else None
            flat: list = []

            def adopt(it: EngineDataItem, parent: int | None, st=st, program=program, flat=flat) -> None:
                nonlocal next_ordinal
                it.ordinal, it.parent_ordinal, next_ordinal = next_ordinal, parent, next_ordinal + 1
                it.section, it.fd_name, it.line, it.program = st.section, st.fd_name, st.line, program
                flat.append(it)
                for child in it.children:
                    adopt(child, it.ordinal)

            for root in roots:
                new = _replaced(root, st.replacing)
                adopt(new, None)
                ef.records.insert(bisect.bisect_right([r.line for r in ef.records], st.line), new)
            groups.append((st.line, flat))
            done.add(nfc(st.member))
        for _, flat in groups:
            ef.copied_items += flat
        ef.replaced_members |= {m for m in done if plain.get(m, 0) <= 0}

    def _copy_roots(
        self, member: str, ef: EngineFile, origin: EngineFile, depth: int, library: str | None = None
    ) -> tuple:
        """(copybook file, its record roots) for `COPY member [IN library]`, or (None, [])."""
        cb = self._copybook_file(member, ef, origin, library=library) if depth < _COPY_DEPTH else None
        if cb is None:
            return None, []
        return cb, [r for r in cb.records if r.level not in (66, 88)]

    def _expanded_children(self, ef: EngineFile, item: EngineDataItem, origin: EngineFile, depth: int) -> list:
        """(file, item) children of `item` with every COPY member expanded in place.

        A COPY in a group's own window expands before that group's children
        (`01 DFHCOMMAREA.` + `COPY INQCUST.`); a COPY after an elementary child
        expands as that child's following siblings. Only copybook roots deeper
        than `item` join it. A COPY of records at `item`'s level or above CLOSES
        it: the copybook opened a new record, so the entries after the COPY
        belong to that record, not to `item` -- carddemo's `COPY COCOM01Y.` +
        `05 CDEMO-CPVD-INFO.` below `WS-FRAUD-DATA`, which the engine's same-file
        level stack (it cannot see the copybook's levels) threads under
        WS-FRAUD-DATA. A member that did not resolve comes back as (None, member)
        when it sits in `item`'s own window, so the caller can report it.
        """
        kids: list = []

        def _copies(owner: EngineDataItem, owner_ef: EngineFile, d: int) -> bool:
            """Append `owner`'s COPY members; True when one closes `item`. A copied root that is elementary and is
            followed in its copybook by a COPY of its own (IBM DBB EPSMTCOM: `10 PROCESS-INDICATOR` then `COPY
            EPSMTINP.` and `COPY EPSMTOUT.`) has those members after it, as its siblings, resolved from the copybook."""
            # #4330: section-level members the extractor recorded on `owner` close `item` after the kept ones
            moved = any(o == owner.ordinal for _, o in owner_ef.section_copies)
            for (member, library), replacing in zip(_copy_forms(owner), _copy_replacings(owner), strict=True):
                if not member:
                    continue
                cb, roots = self._copy_roots(member, owner_ef, origin, d, library)
                if replacing and cb is not None:
                    roots = self._replaced_roots(cb, roots or cb.template_records, replacing)
                if cb is None:
                    if owner is not item and _SYSTEM_COPYBOOK.match(nfc(member)):
                        # #4278: a runtime member after an entry (`EXEC SQL INCLUDE SQLCA`,
                        # `COPY DFHAID`) is its own 01 record: it closes `item`.
                        return True
                    # #4278: any other member that did not resolve is a gap in `item` --
                    # reported, never silently skipped (the fields after it would sit early).
                    kids.append((None, member))
                    continue
                if roots and all(r.level > item.level for r in roots):
                    for root in roots:
                        kids.append((cb, root))
                        if _is_elementary(root) and root.copy_members and _copies(root, cb, d + 1):
                            return True
                elif roots:
                    return True
            return moved

        if not _is_elementary(item) and _copies(item, ef, depth):
            return kids
        for child in item.children:
            kids.append((ef, child))
            if _is_elementary(child):
                # #4278: a COPY after the item's 88 conditions is recorded on the last 88.
                cond = _last_entry(child)
                if _copies(child, ef, depth) or (cond is not child and _copies(cond, ef, depth)):
                    break
                continue
            # #4278: a COPY after the LAST entry of a group child's subtree (carddemo COTRTLIC:
            # `15 FILLER ... VALUE ')'.` then `EXEC SQL INCLUDE CSDB2RWY` of `05` roots) closes
            # every group deeper than its roots, so the child's own expansion stops there. Its
            # roots land at the first level that holds them: here, as `item`'s children after
            # `child` -- or, when they are no deeper than `item`, they close `item` too.
            leaf = _last_entry(child)
            # #4458: a member that opens its own 01 was moved off `leaf.copy_members` to `section_copies`
            # (#4330); it closes `child` and `item` all the same (CardDemo COTRN02C: `10 CSUTLDTC-RESULT-MSG`,
            # `COPY COCOM01Y.`, then the `05 CDEMO-CT02-INFO` that continues the copied record)
            if (
                leaf is not child
                and (
                    (leaf.copy_members and self._copy_closes(leaf, child, ef, origin, depth))
                    or any(o == leaf.ordinal for _, o in ef.section_copies)
                )
                and _copies(leaf, ef, depth)
            ):
                break
        return kids

    def _replaced_roots(self, cb: EngineFile, roots: list, replacing: list) -> list:
        """#4265: `cb`'s roots as one COPY ... REPLACING sees them (cached, so a layout is stable)."""
        cache = self.__dict__.setdefault("_replaced_cache", {})
        key = (cb.file_path, json.dumps(replacing))
        if key not in cache:
            cache[key] = [_replaced(r, replacing) for r in roots]
        return cache[key]

    def _copy_closes(
        self, leaf: EngineDataItem, group: EngineDataItem, ef: EngineFile, origin: EngineFile, depth: int
    ) -> bool:
        """Whether a resolved COPY recorded on `leaf` (the last entry of `group`'s subtree) has
        roots no deeper than `group` -- the copybook opened entries at `group`'s level or above."""
        for member, library in _copy_forms(leaf):
            if member:
                _, roots = self._copy_roots(member, ef, origin, depth, library)
                if roots and not all(r.level > group.level for r in roots):
                    return True
        return False

    def _copy_extension(self, ef: EngineFile, cb: EngineFile) -> list:
        """The entries of program `ef` that continue copybook `cb`'s LAST record.

        `COPY COCOM01Y.` (whose `01 CARDDEMO-COMMAREA` ends mid-record) followed
        by `05 CDEMO-CPVD-INFO.` in the program: the 05 continues the copied
        record. The engine threads it under whatever group was open before the
        COPY; this finds the entries after the closing COPY (see
        `_expanded_children`) so the copied record's layout can carry them.
        """
        member = nfc(copy_member_stem(cb.file_path))  # #3815 / #11988: compared in NFC
        roots = [r for r in cb.records if r.level not in (66, 88)]
        if not roots:
            return []
        by_ordinal = {it.ordinal: it for it in ef.data_items}
        # #4330: a member that opens its own 01 is a section-level copy now, kept with its entry's ordinal
        moved = {o for m, o in ef.section_copies if nfc(m) == member}
        for it in ef.data_items:
            if member not in nfc(it.copy_members or "").split(",") and it.ordinal not in moved:
                continue
            # The COPY is recorded on the entry just before it. A 66 / 88 there (COUSR02C: `88 USR-MODIFIED-NO`
            # right above `COPY COCOM01Y`) has no PIC but is no group: the record continues after the data item
            # the condition belongs to, so climb to that item first.
            climbed = False
            while it is not None and it.level in (66, 88):
                it, climbed = by_ordinal.get(it.parent_ordinal), True
            if it is None:
                continue
            group = it if not (climbed or _is_elementary(it)) else by_ordinal.get(it.parent_ordinal)
            if group is None or not all(r.level <= group.level for r in roots):
                continue
            if group is it:
                return [(ef, c) for c in it.children]
            # The entries after the COPY follow `it` -- or, when `it` closes its group (COTRN02C: `10
            # CSUTLDTC-RESULT-MSG` is the last of `05 CSUTLDTC-RESULT`, then `COPY COCOM01Y` and its own `05
            # CDEMO-CT02-INFO`), follow the nearest enclosing group that has entries after it.
            node = it
            while group is not None and all(r.level <= group.level for r in roots):
                siblings = group.children
                after = siblings[siblings.index(node) + 1 :] if node in siblings else []
                if after:
                    return [(ef, c) for c in after]
                node, group = group, by_ordinal.get(group.parent_ordinal)
            return []
        return []

    def _pli_fragment(self, ef: EngineFile | None, member: str) -> EngineFile | None:
        """#3728: the PL/I declaration fragment `%INCLUDE member` names -- a scanned member whose
        items carry section `%INCLUDE` -- preferring the includer's resolved include edges."""
        if ef is None:
            return None
        want = nfc(member.upper())  # #3815: a member name and a file stem meet in NFC
        paths = [p for p in ef.copy_deps if nfc(copy_member_stem(p)) == want]
        paths += sorted(p for p, f in self.files.items() if f.language == "pli" and nfc(Path(p).stem.upper()) == want)
        for p in paths:
            f = self.files.get(p)
            if f is not None and any(r.section == "%INCLUDE" for r in f.records):
                return f
        return None

    def _pli_mapping(self, root: EngineDataItem, ef: EngineFile | None = None) -> tuple[dict | None, dict]:
        """(pli_mapping.layout of PL/I record `root` -- id(item) -> (bit offset, bits) -- or None
        when a width inside is unknown, the children map it used). Cached per record.

        #3728: an `%INCLUDE` inside the declaration (`copy_members` on the item it follows)
        splices the member's fragment in where it stands, the whole structure then nesting by
        level number as the compiler sees it; a member not in the repository leaves the
        layout unknown and is named in `_pli_unexpanded`.
        `x LIKE s` takes the structuring of structure `s` (its members, not its dimension):
        found in `ef` or its %INCLUDE members, its members are `x`'s children here. Spliced and
        borrowed items are the member's / `s`'s own objects, not `x`'s."""
        cache = self.__dict__.setdefault("_pli_cache", {})
        if id(root) not in cache:
            unexpanded: list = []
            owners: dict = {}

            def flat(it: EngineDataItem, owner: EngineFile | None, depth: int) -> list:
                owners[id(it)] = owner.file_path if owner is not None else None
                out = [it]
                for k in it.children:
                    if not k.redefines and k.level not in (66, 88):
                        out += flat(k, owner, depth)
                for member in [m for m in (it.copy_members or "").split(",") if m]:
                    frag = self._pli_fragment(ef, member) if depth < 8 else None
                    if frag is None:
                        unexpanded.append(member)
                        continue
                    for r in frag.records:
                        if r.section == "%INCLUDE" and not r.redefines:
                            out += flat(r, frag, depth + 1)
                return out

            children: dict = {}
            stack: list = []
            malformed = False
            items = flat(root, ef, 0)
            for it in items:
                children.setdefault(id(it), [])
                while stack and stack[-1].level >= it.level:
                    stack.pop()
                if stack:
                    children[id(stack[-1])].append(it)
                elif it is not root:
                    malformed = True  # a spliced item at or above the root's level
                stack.append(it)
            todo: list[tuple[EngineDataItem, frozenset]] = [(it, frozenset()) for it in items if not children[id(it)]]
            while todo:
                node, seen = todo.pop()
                like = _PLI_LIKE.search(node.attributes or "")
                if not like or ef is None or id(node) in seen or children.get(id(node)):
                    continue
                *qual, name = [p.strip() for p in like.group(1).upper().split(".")]
                found = self._find_item(ef, name, qual[-1] if qual else None)
                target = found[0][1] if found else None
                own = target.children if target is not None and target is not node else []
                kids = [k for k in own if not k.redefines and k.level not in (66, 88)]
                children[id(node)] = kids
                for k in kids:
                    children.setdefault(id(k), [c for c in k.children if not c.redefines and c.level not in (66, 88)])
                    todo.append((k, seen | {id(node)}))
            lay = None if unexpanded or malformed else pli_mapping.layout(root, children)
            cache[id(root)] = (lay, children, root, sorted(set(unexpanded)), owners)
        lay, children, _, _, _ = cache[id(root)]
        return lay, children

    def _pli_record_layout(self, ef: EngineFile, item: EngineDataItem) -> dict:
        """record_layout for a PL/I record (#3720): the same shape, offsets from PL/I's
        structure mapping (pli_mapping). A bit string also carries `bit_offset` / `bits`.
        #3728: `unexpanded` names the %INCLUDE members inside its declaration the repository
        lacks (the width is then unknown); `copybooks` the ones spliced in."""
        lay, children = self._pli_mapping(item, ef)
        _, _, _, unexpanded, owners = self.__dict__["_pli_cache"][id(item)]
        fields: list = []
        variable = False

        def walk(it: EngineDataItem) -> None:
            nonlocal variable
            if re.search(r"\bREFER\b", (it.attributes or "").upper()):
                variable = True
            kids = children.get(id(it), [])
            if kids:
                for kid in kids:
                    walk(kid)
                return
            off, bits = lay.get(id(it), (None, None)) if lay else (None, None)
            if bits is None:  # the record's mapping is unknown (an AREA, an unresolved LIKE): its own width may not be
                unit = pli_mapping.map_item(it, children)
                bits = None if unit is None else unit.length
            entry = {"name": it.name, "level": it.level, "pic": it.pic, "usage": it.usage, "class": _item_class(it),
                     "offset": None if off is None else off // 8,
                     "bytes": None if bits is None else ((off or 0) % 8 + bits + 7) // 8,
                     "occurs": it.occurs_max, "file": owners.get(id(it)) or ef.file_path, "dialect": "pli"}  # fmt: skip
            if off is not None and bits is not None and (off % 8 or bits % 8):
                entry["bit_offset"], entry["bits"] = off, bits
            fields.append(entry)

        walk(item)
        total = lay.get(id(item), (0, None))[1] if lay else None
        spliced = sorted({p for p in owners.values() if p and p != ef.file_path})
        return {"bytes": None if total is None else (total + 7) // 8, "variable": variable, "fields": fields,
                "unexpanded": list(unexpanded), "copybooks": spliced, "dialect": "pli"}  # fmt: skip

    def record_layout(
        self, ef: EngineFile, item: EngineDataItem, extension: list | None = None, pointer_bytes: int | None = None
    ) -> dict:
        """One record's storage layout, COPY-expanded, from the DB alone (#3355).

        Returns `bytes` (None when any width is unknown), `variable` (an OCCURS
        DEPENDING ON inside it), `fields` (every elementary item in storage order:
        `name`, `level`, `pic`, `usage`, `class`, `offset`, `bytes`, `occurs`,
        `file`), `unexpanded` (COPY members that did not resolve to a copybook in
        the repository) and `copybooks` (the ones that did). A REDEFINES item
        overlays storage and is skipped, like 66/88 entries, but an overlay wider
        than its target widens the shared storage (#4280). Fields inside an
        OCCURS group are listed once, at the offsets of its first occurrence, with `tables`:
        the groups that repeat them, outermost first (`name`, `offset`, `stride`, `times`).
        `extension` is (file, item) entries appended to the record's own children
        (a copied record continued in the program -- `_copy_extension`).

        #5649: `pointer_bytes` is a POINTER's width (and SYNC boundary): z/OS's 4 by default, the
        translator's target width when its storage is what is being compared. `stand_ins` lists the
        GitGalaxy-written stand-in copybooks (core/copy_libraries) the layout read, only when it read one.
        """
        if ef.language == "pli" and not extension:
            return self._pli_record_layout(ef, item)  # #3720: PL/I structure mapping
        fields: list = []
        unexpanded: list = []
        copybooks: list = []
        state = {"variable": False, "unknown": False, "align": 1}
        extension_files = sorted({f.file_path for f, _ in extension or []})

        def _walk(
            owner: EngineFile,
            it: EngineDataItem,
            offset: int,
            depth: int,
            sink: list | None = None,
            inherited: str | None = None,
        ) -> int:
            """`it`'s width; its elementary fields go to `sink` (`fields`, or a throwaway list
            when only an overlay's width is wanted). `inherited` is the enclosing group's USAGE (#4525)."""
            out = fields if sink is None else sink
            if it.level in (66, 88):
                return 0
            if it.occurs_depending_on:
                state["variable"] = True
            times = it.occurs_max or 1
            usage = _usage_under(it, inherited)
            # An elementary item's only children are its 88/66 conditions.
            kids = [] if _is_elementary(it, usage) else self._expanded_children(owner, it, ef, depth)
            if it is item and extension:
                kids = kids + list(extension)
            if kids:
                size, first = 0, len(out)
                outer_align, state["align"] = state["align"], 1  # #4266: the largest boundary under `it`
                # #4280: the storage a REDEFINES group shares -- (start, width) of the item last
                # redefined. An overlay WIDER than its target extends it: the region is the max of
                # the target and all its overlays (carddemo COADM02Y: 6 option rows of data, a
                # 9-row OCCURS overlay -- 272 -> 407 bytes; CORPT00C JOB-DATA-2's 1000 x 80 lines).
                region: list | None = None
                for kid_file, kid in kids:
                    if kid_file is None:
                        unexpanded.append(kid)
                        state["unknown"] = True
                        continue
                    if kid_file is not owner and kid_file.file_path not in copybooks + extension_files:
                        copybooks.append(kid_file.file_path)
                    if kid.level in (66, 88):
                        continue
                    kid_depth = depth + (kid_file is not owner)
                    if kid.redefines:
                        if region is not None and region[2] == kid.redefines.upper():
                            wide = _walk(kid_file, kid, region[0], kid_depth, [], usage)
                            if wide > region[1]:
                                size += wide - region[1]
                                region[1] = wide
                        continue
                    size += _slack(kid, usage, offset + size, pointer_bytes)  # #4266: SYNCHRONIZED
                    kid_width = _walk(kid_file, kid, offset + size, kid_depth, sink, usage)
                    region = [offset + size, kid_width, kid.name.upper()]
                    size += kid_width
                if it.occurs_max:
                    size += -size % state["align"]  # #4266: slack ends each occurrence of a table group
                    table = {"name": it.name, "offset": offset, "stride": size, "times": times}
                    for entry in out[first:]:  # #10900: presence-keyed, a field outside a table keeps the old shape
                        entry["tables"] = [table, *entry.get("tables", [])]
                state["align"] = max(outer_align, state["align"])
                return size * times
            state["align"] = max(state["align"], _sync_boundary(it, usage, pointer_bytes))
            width = _elementary_bytes(it, usage, pointer_bytes)
            if width is None:
                state["unknown"] = True
                width = 0
            out.append(
                {
                    "name": it.name,
                    "level": it.level,
                    "pic": it.pic,
                    "usage": usage,
                    "class": _item_class(it, usage),
                    "offset": offset,
                    "bytes": width * times,
                    "occurs": it.occurs_max,
                    "file": owner.file_path,
                    # #3694: a separate sign's place -- presence-keyed, an embedded sign keeps the old shape
                    **({"sign": "leading" if it.sign_leading else "trailing"} if it.sign_separate else {}),
                }
            )
            return width * times

        total = _walk(ef, item, 0, 0)
        stand_ins = [p for p in copybooks if p.startswith(STAND_IN_PREFIX)]
        return {
            "bytes": None if state["unknown"] else total,
            "variable": state["variable"],
            "fields": fields,
            "unexpanded": unexpanded,
            "copybooks": copybooks,
            **({"stand_ins": stand_ins} if stand_ins else {}),
        }

    def _program_at(self, ef: EngineFile, line: int | None) -> str | None:
        """#4245: the program of a multi-program source whose PROCEDURE DIVISION holds a statement
        at `line`, or None in a one-program source (or with no line)."""
        bounds = _program_bounds(ef)
        if not bounds or not line:
            return None
        return ef.program_ids[max(bisect.bisect_right(bounds, line) - 1, 0)]

    @staticmethod
    def _program_scope(ef: EngineFile, program: str | None) -> list:
        """#4245: the programs whose storage a name written in `program` can mean, in the order
        COBOL looks: the program itself, then the programs before it in the source, nearest
        first -- the candidates for the containing programs whose GLOBAL items a nested program
        sees (IC228A-1 reads IC228A's `01 GLOBAL-DATA IS GLOBAL`). A name a program does not
        declare can only be such a GLOBAL item (the compiler rejects anything else), so the
        nearest earlier declaration is taken only when the program's own storage has none.
        [None] when there is no program to scope by."""
        if not program:
            return [None]
        ids = [p.upper() for p in ef.program_ids]
        at = ids.index(program.upper()) if program.upper() in ids else 0
        return [ef.program_ids[i] for i in range(at, -1, -1)]

    def _find_item(
        self, ef: EngineFile, name: str, qualifier: str | None, program: str | None = None, exact: bool = False
    ) -> list:
        """Every (file, item, extension) named `name` visible to program `ef`: its
        own DATA DIVISION first, then the copybooks it COPYs (an 01-level COPY
        carries the record's name only in the copybook -- carddemo's `COPY
        COCOM01Y`), with the entries `ef` continues that record with
        (`_copy_extension`) or None.

        #4245: with `program` (a PROGRAM-ID of a multi-program source), only that
        program's own items answer -- a sibling's same-named item is other storage --
        else the nearest earlier program's (`_program_scope`); `exact` stops there."""
        if program and not exact:
            for scope in self._program_scope(ef, program):
                found = self._find_item(ef, name, qualifier, scope, exact=True)
                if found:
                    return found
            return []

        def _matches(owner: EngineFile) -> list:
            items = [*owner.data_items, *owner.copied_items]  # #4457: a COPY ... REPLACING's records too
            by_ordinal = {it.ordinal: it for it in items}
            out = []
            for it in items:
                if it.name != name or it.level in (66, 88):
                    continue
                if program and it.program and it.program != program:
                    continue
                if qualifier:
                    parent, seen = by_ordinal.get(it.parent_ordinal), 0
                    while parent is not None and parent.name != qualifier and seen < 64:
                        parent, seen = by_ordinal.get(parent.parent_ordinal), seen + 1
                    if parent is None:
                        continue
                out.append((owner, it, None))
            return out

        found = _matches(ef)
        if found:
            return found
        for cb in self._copy_files(ef):
            if nfc(Path(cb.file_path).stem.upper()) in ef.replaced_members:
                continue  # #4457: its records are the program's, under their replaced names
            for owner, it, _ in _matches(cb):
                # The copied record the program continues past the COPY (its last root).
                last = [r for r in cb.records if r.level not in (66, 88)][-1:]
                found.append((owner, it, self._copy_extension(ef, cb) if last == [it] else None))
        return found

    def _dfhcommarea(self, callee: EngineFile) -> EngineDataItem | None:
        """The callee's LINKAGE SECTION `01 DFHCOMMAREA`, or None.

        #3720: a PL/I program's is its external procedure's first parameter -- the structure
        `BASED` on it when it is a pointer (`R001B1: PROC(COMMAREA_PEKER)` + `DCL 1 KOMMAREA
        BASED(COMMAREA_PEKER)`, how CICS hands a PL/I program its COMMAREA), or the parameter
        itself when it is a structure. Several structures BASED on the pointer overlay the
        same storage, as REDEFINES do: the first in source order, like COBOL's `01`. Only for
        a program with CICS evidence (`_pli_is_cics`): a batch main procedure's parameter is
        its JCL PARM, not a COMMAREA."""
        if callee.language == "pli":
            return self._pli_parameter_area(callee) if self._pli_is_cics(callee) else None
        for it in callee.records:
            if it.name == "DFHCOMMAREA" and (it.section or "LINKAGE") == "LINKAGE":
                return it
        return None

    def _pli_is_cics(self, ef: EngineFile) -> bool:
        """A PL/I program with CICS evidence: an EXEC CICS resource, task or unit-of-work /
        handler command, a LINK / XCTL / RETURN TRANSID of its own, or a LINK / XCTL reaching it."""
        linked = self.__dict__.get("_cics_linked")
        if linked is None:
            linked = {c.resolves_to for f in self.files.values() for c in f.calls if c.verb != "CALL" and c.resolves_to}
            self.__dict__["_cics_linked"] = linked
        return bool(
            ef.cics_resources
            or ef.cics_tasks
            or any(u.source == "CICS" for u in ef.uow_handlers)
            or any(c.verb != "CALL" for c in ef.calls)
            or ef.file_path in linked
        )

    def _pli_parameter_area(self, ef: EngineFile) -> EngineDataItem | None:
        entry = next((e for e in ef.entry_points if e.kind == "PROCEDURE"), None)
        if entry is None or not entry.parameters:
            return None
        param = entry.parameters[0].upper()
        declared = next((it for it in ef.records if it.name.upper() == param), None)
        if declared is not None and declared.children:
            return declared  # a structure parameter
        based = re.compile(rf"\bBASED\s*\(\s*{re.escape(param)}\s*\)", re.I)
        for f in [ef, *self._copy_files(ef)]:  # the program, then its %INCLUDE members
            hit = next((it for it in f.records if it.children and based.search(it.attributes or "")), None)
            if hit is not None:
                return hit
        return None

    def _pli_area_gap(self, ef: EngineFile) -> str:
        """Why a PL/I program has no parameter area: no parameter, or the pointer's BASED
        structure is not in what was scanned -- naming the %INCLUDE members the scan could not
        resolve (DSF's KOM_OMR comes from P0019908, which the public repository lacks)."""
        if not self._pli_is_cics(ef):
            return "no CICS evidence: a batch main procedure's parameter is its PARM, not a COMMAREA"
        entry = next((e for e in ef.entry_points if e.kind == "PROCEDURE"), None)
        if entry is None or not entry.parameters:
            return "the main procedure takes no parameter, and no resolved caller passes this program a COMMAREA"
        found = {nfc(Path(p).stem.upper()) for p in ef.copy_deps}  # #3815: compared in NFC
        missing = [m for m in ef.includes if nfc(m) not in found and not _SYSTEM_COPYBOOK.match(m)]
        where = f"; %INCLUDE members not in the repository: {', '.join(missing)}" if missing else ""
        return (
            f"no structure parameter, or structure BASED on the main procedure's parameter {entry.parameters[0]}, "
            f"is declared in the program or its %INCLUDE members{where}; no resolved caller passes a COMMAREA"
        )

    def _transaction_program(self, transid: str | None) -> str | None:
        """The one program file a transaction id routes to, via the CSD map."""
        if not transid:
            return None
        hits = {t["resolves_to"] for t in self.transaction_map() if t["transid"] == transid and t["resolves_to"]}
        return hits.pop() if len(hits) == 1 else None

    def commarea_contracts(self, language: str = "cobol") -> list:
        """The COMMAREA contract of every CICS LINK/XCTL (and RETURN TRANSID) site (#3355).

        The caller passes record x (`COMMAREA(x)`); the callee receives it as its
        LINKAGE `DFHCOMMAREA`. Both are read from record_data with COPY members
        expanded (`record_layout`), and the callee is the site's existing call
        resolution (`EngineCall.resolves_to`; for RETURN TRANSID the transaction's
        program through the CSD map). One entry per site:

          caller, line, verb, target, callee, commarea, commarea_length,
          commarea_datalength,
          status          -- paired | no_commarea | callee_unresolved |
                             caller_record_unresolved | callee_no_dfhcommarea
          caller_record / callee_record
                          -- {name, file, bytes, variable, fields, unexpanded,
                             copybooks} (fields = elementary-item count), or None
          declared_length -- the LENGTH operand's byte count when it is a literal
          same_copybook   -- both layouts expand the same copybook(s)
          mismatches      -- [{kind, caller, callee}], kind in length |
                             declared_length | shape

        `paired` means both layouts were found; a mismatch is DATA for a
        modernizer to read, not a verdict -- a callee that declares
        `PIC X OCCURS 1 TO 32767 DEPENDING ON EIBCALEN` legitimately accepts any
        length, which is why `variable` rides beside every byte count and no
        length/shape mismatch is claimed against a variable-length side.
        """
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            if f.language != language:
                continue
            for call in f.calls:
                if call.verb not in _CONTRACT_VERBS:
                    continue
                if call.verb == "RETURN TRANSID" and not call.commarea:
                    continue
                callee_path = (
                    self._transaction_program(call.target) if call.verb == "RETURN TRANSID" else call.resolves_to
                )
                entry: dict = {
                    "caller": f.file_path,
                    "line": call.line,
                    "verb": call.verb,
                    "target": call.target,
                    "callee": callee_path,
                    "commarea": call.commarea,
                    "commarea_length": call.commarea_length,
                    "commarea_datalength": call.commarea_datalength,
                    "status": None,
                    "caller_record": None,
                    "callee_record": None,
                    "declared_length": None,
                    "same_copybook": None,
                    "mismatches": [],
                }
                out.append(entry)
                name, qualifier = _operand_name(call.commarea)
                caller_layout = None
                if name:
                    found = self._find_item(f, name, qualifier)
                    if found:
                        owner, item, extension = found[0]
                        caller_layout = self.record_layout(owner, item, extension)
                        entry["caller_record"] = {
                            "name": item.name,
                            "file": owner.file_path,
                            **{k: caller_layout[k] for k in ("bytes", "variable", "unexpanded", "copybooks")},
                            "fields": len(caller_layout["fields"]),
                        }
                callee = self.files.get(callee_path) if callee_path else None
                callee_item = self._dfhcommarea(callee) if callee is not None else None
                callee_layout = None
                if callee is not None and callee_item is not None:
                    callee_layout = self.record_layout(callee, callee_item)
                    entry["callee_record"] = {
                        "name": callee_item.name,
                        "file": callee.file_path,
                        **{k: callee_layout[k] for k in ("bytes", "variable", "unexpanded", "copybooks")},
                        "fields": len(callee_layout["fields"]),
                    }
                if not call.commarea:
                    entry["status"] = "no_commarea"
                elif callee is None:
                    entry["status"] = "callee_unresolved"
                elif caller_layout is None:
                    entry["status"] = "caller_record_unresolved"
                elif callee_layout is None:
                    entry["status"] = "callee_no_dfhcommarea"
                else:
                    entry["status"] = "paired"

                declared, _ = _declared_length(call.commarea_length, name)
                entry["declared_length"] = declared
                if caller_layout and declared is not None and caller_layout["bytes"] not in (None, declared):
                    entry["mismatches"].append(
                        {"kind": "declared_length", "caller": caller_layout["bytes"], "callee": declared}
                    )
                if caller_layout is not None and callee_layout is not None and entry["status"] == "paired":
                    entry["same_copybook"] = bool(caller_layout["copybooks"]) and (
                        caller_layout["copybooks"] == callee_layout["copybooks"]
                    )
                    entry["mismatches"] += _layout_mismatches(caller_layout, callee_layout)
        return out

    def _length_expr(self, ef: EngineFile, expr: str) -> int | None:
        """The value of a reference-modification operand: integers, `LENGTH OF item` (its
        byte width, COPY-expanded), `+` and `-`. None for anything else -- `EIBCALEN`, a data
        name -- whose value is only known at run time."""
        total, sign = 0, 1
        tokens = re.findall(r"LENGTH\s+OF\s+[A-Z0-9][A-Z0-9-]*(?:\s+(?:OF|IN)\s+[A-Z0-9][A-Z0-9-]*)*|[0-9]+|[+-]|\S+",
                            expr.upper())  # fmt: skip
        expect_term = True
        for tok in tokens:
            if tok in "+-" and not expect_term:
                sign, expect_term = (1 if tok == "+" else -1), True
                continue
            if not expect_term:
                return None
            if tok.isdigit():
                value = int(tok)
            elif tok.startswith("LENGTH"):
                name, qualifier = _operand_name(re.sub(r"^LENGTH\s+OF\s+", "", tok))
                found = self._find_item(ef, name, qualifier) if name else []
                if not found:
                    return None
                owner, item, extension = found[0]
                value = self.record_layout(owner, item, extension)["bytes"]
                if value is None:
                    return None
            else:
                return None
            total += sign * value
            expect_term = False
        return None if expect_term else total

    def _commarea_unpack(self, ef: EngineFile) -> dict | None:
        """How program `ef` reads its own DFHCOMMAREA (#3655): every `MOVE DFHCOMMAREA
        [(start:length)] TO record`, as `segments` (`offset`, `bytes`, `record`, `file`,
        `layout`, `line`, `refmod`) in offset order. A length of `EIBCALEN` (whatever the
        caller passed) is the receiving record's width. `tiled` is True when the segments
        cover the area from offset 0 without a gap or an overlap -- then they ARE the
        COMMAREA's layout. None when the program never moves out of DFHCOMMAREA.

        Only an OPAQUE area is read this way: a LINKAGE DFHCOMMAREA that declares its own
        fields (GENAPP's `COPY LGCMAREA`) is read through them, so a MOVE out of it is a
        copy -- GENAPP dumps `DFHCOMMAREA(1:90)` into an error message -- and `opaque` is
        False. And a segment's receiving item must be a group record: moving into one
        elementary `PIC X(n)` is a copy, not a reading."""
        own = self._dfhcommarea(ef)
        area = (own.name if own else "DFHCOMMAREA").upper()
        own_fields = self.record_layout(ef, own)["fields"] if own is not None else []
        opaque = len(own_fields) <= 1  # absent, or one (usually OCCURS ... DEPENDING ON EIBCALEN) item
        segments: dict[tuple, dict] = {}
        for m in ef.data_moves:
            if m.verb != "MOVE" or (m.source or "").upper() != area or m.target_refmod:
                continue
            name, qualifier = _operand_name(m.target)
            found = self._find_item(ef, name, qualifier) if name else []
            if not found:
                continue
            owner, item, extension = found[0]
            if _is_elementary(item):
                continue  # a PIC X(n) receiving field: a copy of the bytes, not a record
            layout = self.record_layout(owner, item, extension)
            width = layout["bytes"]
            offset, length = 0, width
            if m.source_refmod_text:
                start_s, _, len_s = m.source_refmod_text.partition(":")
                start = self._length_expr(ef, start_s)
                if start is None:
                    continue  # a start known only at run time: not a fixed segment
                offset = start - 1
                given = self._length_expr(ef, len_s) if len_s.strip() else None
                length = given if given is not None else width
            if length is None or width is None or length != width:
                continue  # a partial or unknown-width move is not a record-shaped segment
            segments.setdefault((offset, item.name), {
                "offset": offset, "bytes": length, "record": item.name, "file": owner.file_path,
                "layout": layout, "line": m.line, "refmod": m.source_refmod_text,
            })  # fmt: skip
        if not segments:
            return None
        ordered = [segments[k] for k in sorted(segments)]
        pos, tiled = 0, opaque
        for sg in ordered:
            if sg["offset"] != pos:
                tiled = False
                break
            pos += sg["bytes"]
        return {"segments": ordered, "tiled": tiled, "opaque": opaque, "bytes": pos if tiled else None}

    def _declared_over_callers(self, ef: EngineFile, options: list) -> dict | None:
        """#3688: the program's own DFHCOMMAREA as its COMMAREA when it is concrete and the
        best caller record is of unknown width or disagrees with it; else None (the caller
        record stands). `options` is program_interfaces' sorted caller-record list."""
        own = self._dfhcommarea(ef)
        if own is None:
            return None
        layout = self.record_layout(ef, own)
        if layout["variable"] or not layout["bytes"]:
            return None  # opaque (`PIC X OCCURS ... DEPENDING ON EIBCALEN`): callers define it
        unusable, _, _, _, best, _ = options[0]
        if len(layout["fields"]) < 2 and (unusable or best["bytes"] <= layout["bytes"]):
            # one PIC X(n): a caller record inside its n bytes is a finer view of them, so the callers define it. A
            # WIDER one is not: the program reads only its first n bytes, and the caller's fields need not line up
            # with them (GenApp LGSTSQ reads COMMA-DATA X(90) from byte 0 of the 99-byte CA-ERROR-MSG its callers
            # pass, whose CA-DATA starts at byte 9 behind a 'COMMAREA=' FILLER)
            return None
        if not unusable and (not _layout_mismatches(best, layout) or _coarser_view(layout, best)):
            return None  # the callers pass what the program declares (or a finer view of it): keep theirs

        def verdict(o: tuple) -> dict:
            if _coarser_view(o[4], layout):  # the same bytes, some kept as one opaque block: compatible
                return {"mismatches": [], "view": "coarser"}
            return {"mismatches": _layout_mismatches(o[4], layout), "variable": bool(o[4]["variable"])}

        return {
            "record": own.name,
            "file": ef.file_path,
            "basis": _own_basis(ef),
            "sources": [s for o in options for s in o[5]],
            **layout,
            "extended": False,
            "alternatives": [
                {"record": o[3], "file": o[2], "bytes": o[4]["bytes"], "sources": o[5], **verdict(o)} for o in options
            ],
        }

    def program_interfaces(self, language: str = "cobol") -> dict[str, dict]:
        """What each CICS program receives and hands back (#3615), per program file.

        `commarea` -- the layout the program's COMMAREA carries (record_layout
        `fields` plus `record`, `file`, `bytes`, `variable`, and `extended` -- the
        caller continues a copied record past its COPY, so the layout is that
        program's, not the copybook's) and where it comes from:
        `basis` is `caller_record` when a resolved LINK / XCTL / RETURN TRANSID
        passes this program a record (`sources` lists those sites; when callers
        pass different records the one most sites pass is chosen -- ties by file,
        name -- and the rest are `alternatives`), else `dfhcommarea`, the program's
        own fixed-length LINKAGE DFHCOMMAREA. #3688: a CONCRETE own DFHCOMMAREA
        (fixed length, known width, two or more elementary fields -- not an opaque
        byte area) outranks the callers' record when that record's width is unknown
        or its layout disagrees with it (`_layout_mismatches`: length or field
        shape): the program reads its own declaration, so `basis` is `dfhcommarea`
        and every caller's record is an `alternative` carrying its `mismatches`
        (empty when its width is unknown) -- a conflict for a person to settle, not
        a choice made silently. A caller record that matches the declaration keeps
        `caller_record` (same bytes, the caller's names). A one-field fixed DFHCOMMAREA
        (`PIC X(n)`) leaves the layout to a caller record of known width that fits in its n
        bytes, and outranks one WIDER than n the same way. None when neither is known, with
        the reason in `commarea_gap`: a variable-length DFHCOMMAREA (`OCCURS ...
        DEPENDING ON EIBCALEN`) no caller pairs with, or no DFHCOMMAREA at all.
        `containers` -- every GET / PUT CONTAINER naming a resolved container:
        `container`, `channel` (None = the current channel), `direction` (`in`
        for a GET, `out` for a PUT / MOVE), `record` (the INTO / FROM area) and
        its `layout` (None when that area is not found).
        #3655: `commarea_unpack` -- how the program reads its own DFHCOMMAREA
        (`_commarea_unpack`: `segments`, `tiled`, `opaque`, `bytes`); when the segments tile the
        area, `commarea.basis` is `unpack` and `commarea.segments` lists them, ahead of
        the caller-record and own-DFHCOMMAREA rules. `inbound` -- every site that can
        enter the program, resolved (`via` static) or data-driven (`via` value / table /
        moves), with the record it `passes`.
        `parameters` (#3616) -- the PROCEDURE DIVISION USING items in order, each
        `position`, `name`, `mode` (REFERENCE / CONTENT / VALUE), `record`, `file`
        and `layout` (None when the item is not found): what a CALL passes. Facts
        only: nothing here is inferred from names.
        """
        incoming: dict[str, dict[tuple, dict]] = {}
        for row in self.commarea_contracts(language):
            rec = row["caller_record"]
            if not row["callee"] or rec is None:
                continue
            key = (rec["file"], rec["name"])
            slot = incoming.setdefault(row["callee"], {}).setdefault(key, {"sources": [], "commarea": row["commarea"]})
            slot["sources"].append({"caller": row["caller"], "line": row["line"], "verb": row["verb"]})
        # #3655: every site that can enter a program -- resolved or data-driven (a menu table's
        # XCTL) -- with the record it passes. Data-driven sites do not choose the layout (a
        # candidate is not a resolution); they are reported as `inbound`.
        inbound: dict[str, list] = {}
        for row in self.commarea_contracts(language):
            if row["callee"]:
                inbound.setdefault(row["callee"], []).append(
                    {
                        "caller": row["caller"],
                        "line": row["line"],
                        "verb": row["verb"],
                        "via": "static",
                        "passes": (row["caller_record"] or {}).get("name"),
                        "bytes": (row["caller_record"] or {}).get("bytes"),
                    }
                )
        passed_at = {(f.file_path, c.line, c.verb): c.commarea for f in self.files.values() for c in f.calls}
        for d in self.dynamic_call_targets():
            if d["verb"] not in ("LINK", "XCTL"):
                continue
            for cand in d["candidates"]:
                if cand["resolves_to"]:
                    name, _q = _operand_name(passed_at.get((d["file"], d["line"], d["verb"])))
                    inbound.setdefault(cand["resolves_to"], []).append(
                        {
                            "caller": d["file"],
                            "line": d["line"],
                            "verb": d["verb"],
                            "via": cand["via"],
                            "passes": name,
                            "bytes": None,
                        }
                    )

        def layout_of(ef: EngineFile, operand: str | None) -> tuple | None:
            name, qualifier = _operand_name(operand)
            found = self._find_item(ef, name, qualifier) if name else []
            if not found:
                return None
            owner, item, extension = found[0]
            return (
                owner.file_path,
                item.name,
                {**self.record_layout(owner, item, extension), "extended": bool(extension)},
            )

        out: dict[str, dict] = {}
        for ef in self.programs(language):
            commarea, gap = None, None
            unpack = self._commarea_unpack(ef)
            options = []
            for (file, name), slot in incoming.get(ef.file_path, {}).items():
                caller = self.files.get(slot["sources"][0]["caller"])
                found = layout_of(caller, slot["commarea"]) if caller is not None else None
                if found is None:
                    continue
                _, _, layout = found
                usable = layout["bytes"] is not None and not layout["variable"]
                options.append((not usable, -len(slot["sources"]), file, name, layout, slot["sources"]))
            options.sort(key=lambda o: o[:4])
            if unpack and unpack["tiled"]:
                # The program's own reading of DFHCOMMAREA wins: it says which bytes are which record.
                commarea = {
                    "record": "DFHCOMMAREA",
                    "file": ef.file_path,
                    "basis": "unpack",
                    "sources": [s for o in options for s in o[5]],
                    "alternatives": [
                        {"record": o[3], "file": o[2], "bytes": o[4]["bytes"], "sources": o[5]} for o in options
                    ],
                    "segments": unpack["segments"],
                    "bytes": unpack["bytes"],
                    "variable": False,
                    "extended": False,
                    "unexpanded": [u for sg in unpack["segments"] for u in sg["layout"].get("unexpanded", [])],
                    "copybooks": sorted({c for sg in unpack["segments"] for c in sg["layout"].get("copybooks", [])}),
                    "fields": [
                        {**fld, "offset": fld["offset"] + sg["offset"]}
                        for sg in unpack["segments"]
                        for fld in sg["layout"].get("fields", [])
                    ],
                }
            elif options and (declared := self._declared_over_callers(ef, options)) is not None:
                commarea = declared  # #3688: the program's own concrete layout; the callers disagree
            elif options:
                _, _, file, name, layout, sources = options[0]
                commarea = {"record": name, "file": file, "basis": "caller_record", "sources": sources, **layout}
                commarea["alternatives"] = [
                    {"record": o[3], "file": o[2], "bytes": o[4]["bytes"], "sources": o[5]} for o in options[1:]
                ]
                own = self._dfhcommarea(ef)
                if own is not None and any(src["verb"] in ("LINK", "XCTL") for src in sources):
                    # a LINKed / XCTLed-to program only knows its own LINKAGE: its DTO is named after this, whatever
                    # the caller passes (a RETURN TRANSID hands the next task the caller's own record: that name stays)
                    commarea["declared_record"] = own.name
            else:
                own = self._dfhcommarea(ef)
                area = "the main procedure's parameter area" if ef.language == "pli" else "DFHCOMMAREA"
                if own is None:
                    gap = (
                        self._pli_area_gap(ef)
                        if ef.language == "pli"
                        else "no LINKAGE DFHCOMMAREA, and no resolved caller passes this program a COMMAREA"
                    )
                else:
                    layout = self.record_layout(ef, own)
                    if layout["variable"] or layout["bytes"] is None:
                        gap = (
                            f"{area} is variable-length or of unknown width, and no resolved LINK / XCTL / "
                            "RETURN TRANSID passes this program a record"
                        )
                    else:
                        commarea = {"record": own.name, "file": ef.file_path, "basis": _own_basis(ef), "sources": [],
                                    "alternatives": [], **layout, "extended": False}  # fmt: skip
            containers = []
            for op in ef.cics_resources:
                if op.kind != "CONTAINER" or not op.name or op.access not in ("read", "write", "move"):
                    continue
                found = layout_of(ef, op.record) if op.record else None
                containers.append(
                    {
                        "container": op.name.upper(),
                        "channel": (op.qualifier or "").upper() or None,
                        "direction": "in" if op.access == "read" else "out",
                        "verb": op.verb,
                        "record": found[1] if found else op.record,
                        "layout": found[2] if found else None,
                        "line": op.line,
                    }
                )
            parameters = []
            entry = next((e for e in ef.entry_points if e.kind == "PROCEDURE"), None)
            for position, raw in enumerate(entry.parameters if entry else [], 1):
                mode, _, name = raw.rpartition(":")  # `CONTENT:X` / `VALUE:X`; reference by default
                found = layout_of(ef, name)
                parameters.append(
                    {
                        "position": position,
                        "name": name,
                        "mode": (mode or "REFERENCE").upper(),
                        "record": found[1] if found else name,
                        "file": found[0] if found else None,
                        "layout": found[2] if found else None,
                    }
                )
            out[ef.file_path] = {
                "commarea": commarea,
                "commarea_gap": gap,
                "commarea_unpack": unpack,
                "inbound": sorted(inbound.get(ef.file_path, []), key=lambda r: (r["caller"], r["line"])),
                "containers": containers,
                "parameters": parameters,
            }
        return out

    # ---- #3351-#3354: CICS resource joins ------------------------------------
    def cics_resource_users(self, kind: str) -> dict[str, dict[str, list]]:
        """Resource name -> access -> the files that touch it, for one CICS `kind`
        (FILE | MAP | QUEUE | CONTAINER | CHANNEL). A QUEUE is keyed `TS:NAME` /
        `TD:NAME` (the two are separate namespaces). An `ambiguous` name counts
        under each of its MOVE candidates; an unresolved one under no name."""
        out: dict[str, dict[str, list]] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind != kind:
                    continue
                for name in sorted(op.names):
                    key = f"{op.qualifier}:{name}" if kind == "QUEUE" else name
                    users = out.setdefault(key, {}).setdefault(op.access, [])
                    if f.file_path not in users:
                        users.append(f.file_path)
        return dict(sorted(out.items()))

    def screen_bindings(self) -> list:
        """Program -> BMS map: every SEND/RECEIVE MAP joined to the map's screen fields.

        Each entry: `program`, `verb`, `map`, `mapset` (MAPSET, or the map name when
        the command writes none -- the CICS default), `record` (the FROM/INTO
        symbolic map), `line`, `bms_file` (the one BMS source defining that
        mapset's map, else None), `bms_candidates` (every such source) and
        `fields` (that map's EngineScreenField rows when `bms_file` is set). A map
        whose name did not resolve, or whose mapset no scanned BMS source defines,
        still appears with `bms_file` None -- that is a finding, not noise.
        """
        index: dict[tuple[str, str], list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            if not f.screen_fields:
                continue
            by_ordinal = {sf.ordinal: sf for sf in f.screen_fields}
            for sf in f.screen_fields:
                if sf.kind != "map":
                    continue
                parent = by_ordinal.get(sf.parent_ordinal)
                mapset = (parent.name or "") if parent is not None and parent.kind == "mapset" else ""
                fields = [x for x in f.screen_fields if x.kind == "field" and x.parent_ordinal == sf.ordinal]
                index.setdefault((mapset.upper(), (sf.name or "").upper()), []).append((f.file_path, fields))
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind != "MAP":
                    continue
                mapset = op.mapset
                hits = index.get(((mapset or "").upper(), (op.name or "").upper()), []) if op.name and mapset else []
                out.append(
                    {
                        "program": f.file_path,
                        "verb": op.verb,
                        "map": op.name,
                        "mapset": mapset,
                        "record": op.record,
                        "line": op.line,
                        "bms_file": hits[0][0] if len(hits) == 1 else None,
                        "bms_candidates": [h[0] for h in hits],
                        "fields": hits[0][1] if len(hits) == 1 else [],
                    }
                )
        return out

    def sql_table_access(self) -> list:
        """The program x DB2 table read/write matrix (#3446).

        One entry per (file, table): `file`, `table`, `accesses` (sorted: read /
        insert / update / delete / merge / lock), `lines` and `via_cursor` (the
        cursors through which the file reads it). A cursor's reads are counted
        where it is DECLAREd; an OPEN / FETCH of that cursor in the same file adds
        its lines. Statements in a copybook stay on the copybook, and joining
        them to the includer is the consumer's job (copy_deps), as for records.
        """
        out: list[dict] = []
        for f in self.files.values():
            if not f.sql_statements:
                continue
            cursor_tables: dict[str, list[str]] = {}
            for st in f.sql_statements:
                if st.verb == "DECLARE CURSOR" and st.cursor and st.table:
                    cursor_tables.setdefault(st.cursor, []).append(st.table)
            by_table: dict[str, dict] = {}
            for st in f.sql_statements:
                targets = [(st.table, st.access)] if st.table else []
                if not st.table and st.verb in ("OPEN", "FETCH") and st.cursor in cursor_tables:
                    targets = [(t, "read") for t in cursor_tables[st.cursor]]
                for table, access in targets:
                    row = by_table.setdefault(
                        table,
                        {"file": f.file_path, "table": table, "accesses": set(), "lines": [], "via_cursor": set()},
                    )
                    if access:
                        row["accesses"].add(access)
                    row["lines"].append(st.line)
                    if st.cursor and access == "read":
                        row["via_cursor"].add(st.cursor)
            for row in by_table.values():
                row["accesses"] = sorted(row["accesses"])
                row["via_cursor"] = sorted(row["via_cursor"])
                row["lines"] = sorted(set(row["lines"]))
                out.append(row)
        return out

    def db2_tables(self) -> list:
        """Every DB2 table as one unit, its shape and every statement against it (#3618).

        Keyed by the unqualified table name (`CARDDEMO.AUTHFRDS` and `AUTHFRDS` are
        one table; `names` lists every spelling seen). `declared_in` / `line` /
        `columns` come from the `EXEC SQL DECLARE ... TABLE` (#3344, usually a DCLGEN
        member; None / [] when no DECLARE is in the repository; the first by path when
        several). `statements`: one per embedded statement that names the table --
        `file`, `line`, `verb`, `access`, `cursor`, `host_variables`, `statement`
        (the text, #3618) -- plus, for a DECLARE CURSOR, `cursor_use`: the OPEN /
        FETCH / CLOSE lines of that cursor in the same file, and, for a statement in a
        member a program COPYs or EXEC SQL INCLUDEs (CardDemo's CSDB2RPY: a priming
        query), `included_by`: the programs that include it, directly or through other
        members (presence-keyed). Facts only.
        """
        tables: dict[str, dict] = {}
        includers: dict[str, set] = {}  # a member's path -> the programs (files with PROGRAM-IDs) that include it
        for f in self.files.values():
            if not f.program_ids:
                continue
            todo, seen_members = list(f.copy_deps), set()
            while todo:
                m = todo.pop()
                if m in seen_members:
                    continue
                seen_members.add(m)
                includers.setdefault(m, set()).add(f.file_path)
                if m in self.files:
                    todo += self.files[m].copy_deps

        def entry(name: str) -> dict:
            key = name.upper().split(".")[-1]
            e = tables.setdefault(
                key,
                {"table": key, "names": set(), "declared_in": None, "line": None, "columns": [], "statements": []},
            )
            e["names"].add(name.upper())
            return e

        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for t in f.sql_tables:
                e = entry(t.name)
                if e["declared_in"] is None:
                    e["declared_in"], e["line"] = f.file_path, t.line
                    e["columns"] = [asdict(c) for c in t.columns]
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            uses: dict[str, list] = {}
            for st in f.sql_statements:
                if st.verb in ("OPEN", "FETCH", "CLOSE") and st.cursor:
                    uses.setdefault(st.cursor, []).append({"verb": st.verb, "line": st.line})
            seen: set = set()
            for st in f.sql_statements:
                if not st.table or (st.ordinal, st.table) in seen:
                    continue
                seen.add((st.ordinal, st.table))
                row = {
                    "file": f.file_path,
                    "line": st.line,
                    "verb": st.verb,
                    "access": st.access,
                    "cursor": st.cursor,
                    "host_variables": list(st.host_variables),
                    "statement": st.statement,
                }
                if st.verb == "DECLARE CURSOR" and st.cursor:
                    row["cursor_use"] = uses.get(st.cursor, [])
                if not f.program_ids and includers.get(f.file_path):
                    row["included_by"] = sorted(includers[f.file_path])
                entry(st.table)["statements"].append(row)
        out = []
        for key in sorted(tables):
            e = tables[key]
            e["names"] = sorted(e["names"])
            out.append(e)
        return out

    def db2_values(self) -> list:
        """Every embedded statement that sets host variables from an expression and names no table -- `SET :H =
        expr` (GenApp's `SET :DB2-CUSTOMERNUM-INT = IDENTITY_VAL_LOCAL()`) -- which db2_tables, being per table,
        leaves out. One row per statement, the keys of a db2_tables statement (`file`, `line`, `verb`,
        `host_variables`, `statement`, `included_by` for a statement in an included member). Facts only."""
        includers: dict[str, set] = {}
        for f in self.files.values():
            if not f.program_ids:
                continue
            todo, seen_members = list(f.copy_deps), set()
            while todo:
                m = todo.pop()
                if m in seen_members:
                    continue
                seen_members.add(m)
                includers.setdefault(m, set()).add(f.file_path)
                if m in self.files:
                    todo += self.files[m].copy_deps
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for st in f.sql_statements:
                if st.table or st.verb != "SET" or not re.match(r"\A\s*SET\s*+\(?\s*:", st.statement or "", re.I):
                    continue  # SET CURRENT ... (a special register) sets no host variable
                row = {"file": f.file_path, "line": st.line, "verb": st.verb, "access": None, "cursor": None,
                       "host_variables": list(st.host_variables), "statement": st.statement}  # fmt: skip
                if not f.program_ids and includers.get(f.file_path):
                    row["included_by"] = sorted(includers[f.file_path])
                out.append(row)
        return out

    def queue_flows(self) -> list:
        """Program -> program data flow through a CICS TS/TD queue (#3353).

        Producer P WRITEQs queue Q and consumer C READQs the same queue of the same
        type (TS and TD are separate namespaces); P != C. Each flow: `queue`,
        `queue_type`, `producer`, `consumer`. Joined on the resolved name (or a
        MOVE candidate), so an unresolved queue name draws no flow."""
        flows: list[dict] = []
        for key, users in self.cics_resource_users("QUEUE").items():
            qtype, name = key.split(":", 1)
            # `users` is keyed by access direction: writers produce, readers consume.
            producers = [f for access, files in users.items() if access == "write" for f in files]
            consumers = [f for access, files in users.items() if access == "read" for f in files]
            flows.extend(
                {"queue": name, "queue_type": qtype, "producer": producer, "consumer": consumer}
                for producer in producers
                for consumer in consumers
                if producer != consumer
            )
        return flows

    _TEMPLATE_WILD = re.compile(r"@[^@.\s]+@|#+")
    _TEMPLATE_FIGURATIVE = frozenset({"SPACE", "SPACES", "ZERO", "ZEROS", "ZEROES", "LOW-VALUE", "LOW-VALUES", "HIGH-VALUE",
                                      "HIGH-VALUES", "QUOTE", "QUOTES", "NULL", "NULLS"})  # fmt: skip

    _RUNTIME_CHAR = "\x00"  # one character a task fills in at run time (a blank X leaf of a file-name group)

    def _group_template(self, ef: EngineFile, operand: str | None, runtime: bool = False) -> str | None:
        """#4771: the name a group operand spells, from its elementary items' VALUEs in order (zECS's
        `01 ZF-FCT. 02 ZF-TRANID PIC X(04) VALUE 'ZC##'. 02 FILLER PIC X(04) VALUE 'FILE'.` -> `ZC##FILE`, the `##`
        the install's table suffix). None unless the item is a group of plain, valued, single-occurrence X items.
        #5089: with `runtime`, an X item with no VALUE (or VALUE SPACES) is a run-time part of the name, one
        `_RUNTIME_CHAR` per character (ZECS000's `ZF-TRANID PIC X(04)` MOVEd from the RETRIEVEd transaction id)."""
        item, qual = _operand_name(operand)
        found = self._find_item(ef, item, qual) if item else []
        if not found or not found[0][1].children:
            return None
        parts: list[str] = []

        def leaves(it: EngineDataItem) -> bool:
            for c in it.children:
                if c.level == 88:
                    continue
                if c.redefines or c.occurs_max:
                    return False
                if c.children:
                    if not leaves(c):
                        return False
                    continue
                size = re.fullmatch(r"X\((\d+)\)|(X+)", (c.pic or "").upper().replace(" ", ""))
                value = c.value
                if size is None:
                    return False
                width = int(size.group(1)) if size.group(1) else len(size.group(2))
                if runtime and (value is None or value.upper() in ("SPACE", "SPACES")):
                    parts.append(self._RUNTIME_CHAR * width)
                    continue
                if value is None or value.upper() in self._TEMPLATE_FIGURATIVE:
                    return False
                parts.append(value[:width].ljust(width))
            return True

        if not leaves(found[0][1]):
            return None
        return "".join(parts).rstrip().upper() or None

    def _template_names(self, ef: EngineFile, op: EngineCicsResource, defined: Sequence[str]) -> set[str]:
        """#4771: the CSD file name(s) a FILE operand with no resolved name stands for -- its group's template
        (`_group_template`) read against the defined names with every `#` run and `@SYMBOL@` one wildcard
        (`ZC##FILE` ~ `ZC@ID@FILE`). Exactly one definition or none: two would be a guess."""
        if op.name or op.candidates or op.resolution not in ("unresolved", None):
            return set()
        template = self._group_template(ef, op.operand)
        if not template:
            return self._runtime_names(ef, op, defined)
        shape = self._TEMPLATE_WILD.sub("*", template)
        hits = {d.upper() for d in defined if self._TEMPLATE_WILD.sub("*", d.upper()) == shape}
        return hits if len(hits) == 1 else set()

    def _runtime_names(self, ef: EngineFile, op: EngineCicsResource, defined: Sequence[str]) -> set[str]:
        """#5089 (#4771): a group with run-time parts (`_group_template(runtime=True)`: ZECS000's `ZF-FCT` = the
        transaction id MOVEd into a blank X(04) + 'FILE') read against the defined names: the one whose fixed
        characters agree at every position, a `#` run or an `@SYMBOL@` standing for characters the install chooses.
        At least three fixed characters, and exactly one definition: a pattern that fits several names, or that
        says too little, names no file."""
        pattern = self._group_template(ef, op.operand, runtime=True)
        if not pattern or pattern.count(self._RUNTIME_CHAR) == 0:
            return set()
        if sum(c not in (self._RUNTIME_CHAR, "#") for c in pattern) < 3:
            return set()
        hits = {d.upper() for d in defined if self._fits(pattern, d.upper())}
        return hits if len(hits) == 1 else set()

    def _fits(self, pattern: str, name: str) -> bool:
        """`name` (with `#` runs and `@SYMBOL@` wildcards) can spell `pattern` (run-time characters, `#` any)."""
        toks: list[tuple[str, int]] = []
        pos = 0
        for m in self._TEMPLATE_WILD.finditer(name):
            toks += [(ch, 0) for ch in name[pos : m.start()]]
            toks.append(("#", len(m.group()) if m.group().startswith("#") else -1))
            pos = m.end()
        toks += [(ch, 0) for ch in name[pos:]]
        any_char = (self._RUNTIME_CHAR, "#")

        def go(t: int, p: int) -> bool:
            if t == len(toks):
                return p == len(pattern)
            ch, width = toks[t]
            if width == 0:  # a literal character
                return p < len(pattern) and pattern[p] in (ch, *any_char) and go(t + 1, p + 1)
            if width > 0:  # a `#` run: that many characters the install chooses
                return p + width <= len(pattern) and go(t + 1, p + width)
            return any(go(t + 1, p + k) for k in range(1, len(pattern) - p + 1))  # @SYMBOL@: one or more

        return go(0, 0)

    def _cics_ops_lineage(self, kind: str, csd_join: str, key: str) -> list:
        """Program -> CICS resource of `kind` -> the CSD join `csd_join` (#3356).

        One entry per (program, resource name): `program`, `name`, `accesses` and
        `verbs` (sorted), `lines`, and `definitions` -- the `csd_join` rows whose
        `key` names this resource (their DSNAME, JCL `bindings` and, for files,
        `batch_programs`). `definitions` is empty when no CSD DEFINE in the
        repository names the resource.
        """
        by_name: dict[str, list] = {}
        for d in getattr(self, csd_join)():
            by_name.setdefault(str(d.get(key) or "").upper(), []).append(d)
        grouped: dict[tuple[str, str], dict] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind != kind or (kind == "QUEUE" and op.qualifier != "TD"):
                    continue
                names = op.names or (self._template_names(f, op, list(by_name)) if kind == "FILE" else set())
                for name in sorted(names):
                    entry = grouped.setdefault(
                        (f.file_path, name),
                        {"program": f.file_path, "name": name, "accesses": set(), "verbs": set(), "lines": []},
                    )
                    entry["accesses"].add(op.access)
                    entry["verbs"].add(op.verb)
                    entry["lines"].append(op.line)
        out = []
        for (_, name), e in sorted(grouped.items()):
            out.append(
                {
                    **e,
                    "accesses": sorted(e["accesses"]),
                    "verbs": sorted(e["verbs"]),
                    "definitions": list(by_name.get(name, [])),
                }
            )
        return out

    def cics_file_lineage(self) -> list:
        """Online program -> CICS FILE -> dataset -> batch jobs and programs (#3351 + #3356).

        Every program's EXEC CICS file operations, grouped per (program, file),
        joined on the file name to `cics_file_datasets()` (the CSD `DEFINE FILE ...
        DSNAME` and, through the dataset name, the JCL bindings and batch programs
        that touch the same dataset). This closes transaction -> program -> file ->
        dataset. A file no CSD defines keeps `definitions` empty.
        """
        return self._cics_ops_lineage("FILE", "cics_file_datasets", "file")

    def tdqueue_lineage(self) -> list:
        """Online program -> TD queue -> extrapartition dataset (#3353 + #3356).

        Every WRITEQ/READQ/DELETEQ TD grouped per (program, queue), joined on the
        queue name to `tdqueue_datasets()` (TYPE(EXTRA) queues: DSNAME, or the
        region DDNAME with candidate JCL bindings). Intrapartition and undefined
        queues keep `definitions` empty.
        """
        return self._cics_ops_lineage("QUEUE", "tdqueue_datasets", "queue")

    def _program_index(self) -> dict[str, str]:
        """PROGRAM-ID (upper-cased) -> the file declaring it: executable sources only
        (`_declares_programs`), the first by path when two do. A caller-relative lookup
        is `_nearest_program`."""
        out: dict[str, str] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            if _declares_programs(f):
                for pid in f.program_ids:
                    out.setdefault(pid.upper(), f.file_path)
        return out

    def _nearest_program(self, name: str, from_file: str) -> str | None:
        """The file declaring PROGRAM-ID `name` as seen from `from_file`: the only
        declarer, else the one sharing the longest directory prefix with `from_file`
        (zOE's COBOL/SAM1 -> COBOL/SAM2, not multiroot/sam/SAM2); None when none
        declares it or the nearest are tied."""
        hits = sorted(
            f.file_path
            for f in self.files.values()
            if _declares_programs(f) and name.upper() in {p.upper() for p in f.program_ids}
        )
        if len(hits) <= 1:
            return hits[0] if hits else None
        home = Path(from_file).parent.parts

        def shared(path: str) -> int:
            n = 0
            for a, b in zip(home, Path(path).parent.parts, strict=False):  # reason: path parts may differ in length
                if a != b:
                    break
                n += 1
            return n

        best = max(shared(h) for h in hits)
        nearest = [h for h in hits if shared(h) == best]
        return nearest[0] if len(nearest) == 1 else None

    def _program_file(self, name: str | None) -> str | None:
        """The file declaring PROGRAM-ID `name`, when exactly one does."""
        if not name:
            return None
        hits = [
            f.file_path
            for f in self.files.values()
            if _declares_programs(f) and name.upper() in {p.upper() for p in f.program_ids}
        ]
        return hits[0] if len(hits) == 1 else None

    def _transaction_file(self, transid: str | None) -> str | None:
        """The program file a transaction id routes to (CSD map), when exactly one."""
        if not transid:
            return None
        hits = {
            t.resolves_to
            for f in self.files.values()
            for t in f.transactions
            if t.resolves_to and t.transid.upper() == transid.upper()
        }
        return next(iter(hits)) if len(hits) == 1 else None

    def container_flows(self) -> list:
        """Program -> program data flow through a CICS channel's containers (#3354).

        Producer P PUTs (or MOVEs) container K and consumer C GETs K; P != C. Each
        flow: `container`, `channel`, `producer`, `consumer` and `match`, how sure
        the channel side is:
          - `channel`: both commands name the same resolved channel;
          - `handoff`: C reads its CURRENT channel (no CHANNEL operand) and P hands
            a channel to C by LINK/XCTL PROGRAM(...) or START/RUN/RETURN TRANSID(...)
            with that channel -- or, the return leg, P writes its current channel
            and C handed P that channel; the invocation is resolved via PROGRAM-ID
            / the CSD transaction map;
          - `unverified`: the container names match but a channel is unresolved,
            or C reads its current channel and no handoff from P was resolved.
        Two resolved channels that differ never match. Containers match on the
        resolved name or a MOVE candidate (an `ambiguous` producer that PUTs one
        of CIPA..CIPI in a loop reaches every consumer of one of them).
        """
        handoffs: set[tuple[str, str, str | None]] = set()
        for f in self.files.values():
            for op in f.cics_resources:
                if op.kind != "CHANNEL":
                    continue
                if op.verb in ("LINK", "XCTL"):
                    target = self._program_file(op.qualifier)
                else:
                    target = self._transaction_file(op.qualifier)
                if target:
                    handoffs.add((f.file_path, target, (op.name or "").upper() or None))
        puts, gets = [], []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind != "CONTAINER" or not op.names:
                    continue
                channel = (op.qualifier or "").upper() or None
                entry = (f.file_path, op.names, channel, op.qualifier_operand is not None)
                if op.access in ("write", "move"):
                    puts.append(entry)
                elif op.access == "read":
                    gets.append(entry)
        rank = {"channel": 0, "handoff": 1, "unverified": 2}
        best: dict[tuple[str, str, str], dict] = {}

        def handed(src: str, dst: str, chan: str | None) -> bool:
            return any(a == src and b == dst and (chan is None or c in (None, chan)) for a, b, c in handoffs)

        for p_file, p_names, p_chan, p_explicit in puts:
            for c_file, c_names, c_chan, c_explicit in gets:
                if p_file == c_file:
                    continue
                common = p_names & c_names
                if not common:
                    continue
                if p_chan and c_chan:
                    if p_chan != c_chan:
                        continue
                    match = "channel"
                elif (not c_explicit and handed(p_file, c_file, p_chan)) or (
                    not p_explicit and handed(c_file, p_file, c_chan)
                ):
                    match = "handoff"
                else:
                    match = "unverified"
                for name in common:
                    # One flow per (container, producer, consumer): the strongest match wins.
                    prior = best.get((name, p_file, c_file))
                    if prior is None or rank[match] < rank[prior["match"]]:
                        best[(name, p_file, c_file)] = {
                            "container": name,
                            "channel": p_chan or c_chan,
                            "producer": p_file,
                            "consumer": c_file,
                            "match": match,
                        }
        return [best[k] for k in sorted(best)]

    def async_tasks(self) -> list:
        """Every RUN / START / START ATTACH of a child transaction, joined (#3449).

        Each entry: `parent` (file), `verb`, `line`, `operand`, `resolution` and
        `candidates` as extracted, then
          - `children`: the CSD transactions the target can be -- the resolved
            name, or every defined transaction a candidate literal / pattern
            matches (`OCR[0-9]` -> OCR1..OCR5, never OCRA) -- each with its
            `transid`, `program` and `resolves_to` (the program's file or None);
          - `channel` and `containers`: the channel passed and the containers the
            parent PUTs/MOVEs on it (same resolved channel name);
          - `token` and `joins`: the FETCH CHILD / FREE CHILD with the same token,
            and every FETCH ANY in the parent (it can collect any child it RAN);
          - `retrieves`: for a START / START ATTACH, each child program's
            RETRIEVE (file, line, record) -- the other end of the START's data.
        A target no transaction matches keeps `children` empty: the child is
        outside this repository, or its id is not determined by the source.
        """
        txns = [(t, f) for f in self.files.values() for t in f.transactions]
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_tasks:
                if op.verb not in ("RUN", "START", "START ATTACH"):
                    continue
                children = []
                seen = set()
                for t, _deck in sorted(txns, key=lambda x: (x[0].transid, x[1].file_path)):
                    key = (t.transid.upper(), (t.program or "").upper())
                    if key in seen or not op.matches(t.transid):
                        continue
                    seen.add(key)
                    children.append({"transid": t.transid, "program": t.program, "resolves_to": t.resolves_to})
                channel = (op.channel or "").upper() or None
                containers = sorted(
                    {
                        n
                        for r in f.cics_resources
                        if r.kind == "CONTAINER"
                        and r.access in ("write", "move")
                        and channel
                        and (r.qualifier or "").upper() == channel
                        for n in r.names
                    }
                )
                joins = []
                for j in f.cics_tasks:
                    if j.verb == "FETCH ANY" and op.verb == "RUN":
                        joins.append({"verb": j.verb, "line": j.line, "token": j.token, "match": "any"})
                    elif j.verb in ("FETCH CHILD", "FREE CHILD") and op.token and j.token == op.token:
                        joins.append({"verb": j.verb, "line": j.line, "token": j.token, "match": "token"})
                retrieves: list[dict] = []
                if op.verb != "RUN":
                    for c in children:
                        cf = self.files.get(c["resolves_to"] or "")
                        if cf is not None:
                            retrieves.extend(
                                {"file": cf.file_path, "line": r.line, "record": r.record}
                                for r in cf.cics_tasks
                                if r.verb == "RETRIEVE"
                            )
                out.append(
                    {
                        "parent": f.file_path,
                        "verb": op.verb,
                        "line": op.line,
                        "operand": op.operand,
                        "resolution": op.resolution,
                        "candidates": op.candidates,
                        "children": children,
                        "channel": op.channel,
                        "containers": containers,
                        "token": op.token,
                        "joins": joins,
                        "retrieves": retrieves,
                    }
                )
        return out

    def _jcl_member(self, name: str | None, proc: bool, order: Sequence[str] = ()) -> tuple[str | None, list]:
        """(the one JCL file named `name`, every candidate). A PROC prefers a
        procedure member (`.prc`/`.proc`, or a `proc` directory); a job the rest. Where that leaves several, `order`
        (the job's JCLLIB ORDER, #4891) picks: see `_ordered_member`."""
        if not name:
            return None, []
        hits = sorted(
            f.file_path
            for f in self.files.values()
            if f.language == "jcl" and Path(f.file_path).stem.upper() == name.upper()
        )

        def is_proc(p: str) -> bool:
            return Path(p).suffix.lower() in (".prc", ".proc") or "proc" in {x.lower() for x in Path(p).parts[:-1]}

        preferred = [p for p in hits if is_proc(p) == proc] or hits
        if len(preferred) == 1:
            return preferred[0], hits
        return self._ordered_member(hits, order), hits

    def _ordered_member(self, hits: list, order: Sequence[str]) -> str | None:
        """#4891: JCL Reference, JCLLIB: "The system searches the libraries in the order in which you specify them".
        A library is a directory named for it. A library with no such directory may hold the member unseen, and two
        copies under one library name leave it open: neither is answered (None)."""
        if not hits or not order:
            return None
        libraries = {Path(f.file_path).parent.name.upper() for f in self.files.values() if f.language == "jcl"}
        for library in order:
            if library not in libraries:
                return None
            found = [p for p in hits if Path(p).parent.name.upper() == library]
            if found:
                return found[0] if len(found) == 1 else None
        return None

    def _jcl_text(self, ef: EngineFile) -> str | None:
        """The source of a scanned JCL file, when the caller has the tree (`source_root`)."""
        if self.source_root is None or not (path := self.source_root / ef.file_path).is_file():
            return None
        return read_source(path, declared=self.source_page(ef.file_path)).text

    def _jcllib(self, ef: EngineFile, rows: list) -> list[str]:
        """#4891: the libraries the JCLLIB ORDER of the job whose rows are `rows` names, in coded order. [] when it
        codes none, the source is not at hand, or its symbols do not resolve."""
        job = next((r for r in rows if r.kind == "JOB"), None)
        text = self._jcl_text(ef) if job else None
        if job is None or text is None:
            return []
        cards = sorted(r.line for r in ef.job_flow if r.kind == "JOB")
        end = next((n for n in cards if n > job.line), None)
        first = 0 if job.line == cards[0] else job.line
        try:
            return _jcllib_order([s for s in _statements(text) if first <= s[0] and (end is None or s[0] < end)])
        except JclProcRefused:
            return []

    @staticmethod
    def _apply_set(table: dict[str, str], r: EngineJobFlow) -> None:
        """#4891: a SET row's value into `table`, read through the values already in it; one still holding a symbol
        takes the name out (never a value from a lower layer)."""
        value = _substituted(r.parm or "", table, _PARM_VALUE) or ""
        if "&" in value:
            table.pop((r.name or "").upper(), None)
        else:
            table[(r.name or "").upper()] = value

    @staticmethod
    def _bound_dd(r: EngineJobFlow, table: dict[str, str]) -> EngineJobFlow | None:
        """#4891: DD row `r` with the symbols of its dataset name, DISP and SYSOUT replaced from `table`, or None when
        one is left (a `&&` temporary, an unset or unusable symbol): the row is then not carried."""
        if "&" not in str((r.dsn, r.disp, r.disp_normal, r.disp_abnormal, r.sysout)):
            return r
        dsn = r.dsn
        if dsn and "&" in dsn:
            dsn = (_substituted(dsn, table, _PLAIN_VALUE) or "").upper()
            if not _BOUND_DSNAME.fullmatch(dsn) or dsn.split("(")[0] == "NULLFILE":
                return None
        out = dataclasses.replace(
            r,
            dsn=dsn,
            bound=True,
            disp=_bound_field(r.disp, table, _DISP_STATUS),
            disp_normal=_bound_field(r.disp_normal, table, _DISP_END),
            disp_abnormal=_bound_field(r.disp_abnormal, table, _DISP_END),
            sysout=_bound_field(r.sysout, table, _SYSOUT_CLASS),
        )
        return None if "&" in str((out.dsn, out.disp, out.disp_normal, out.disp_abnormal, out.sysout)) else out

    @staticmethod
    def _symbols_before(rows: Sequence[EngineJobFlow], line: int) -> dict[str, str]:
        """#4891: the job-level SET values in force at `line` (a group's SETs carry the line of its INCLUDE)."""
        table: dict[str, str] = {}
        for r in rows:
            if r.kind == "SET" and not r.in_proc and r.name and r.line < line:
                GalaxyIR._apply_set(table, r)
        return table

    def _group_sets(
        self,
        name: str | None,
        order: Sequence[str],
        depth: int = 1,
        values: dict[str, str] | None = None,
        allow_exec: bool = False,
    ) -> list | None:
        """#4891: the SET, DD and (`allow_exec`) EXEC rows INCLUDE group `name` holds, nested groups in place, for a
        group that holds nothing but SET, OUTPUT, DD, INCLUDE and EXEC statements; else None (not spliced). `values`
        are the symbols in force at the INCLUDE: a DD of the group takes them, and the SETs before it in the group.
        Read from the member's source: a statement the scan records no row for must not pass unseen. Without the
        source only an OUTPUT-only group is answered."""
        member, _cands = self._jcl_member(name, False, order)
        mf = self.files.get(member or "")
        if mf is None or depth > _NEST_LEVELS:
            return None
        text = self._jcl_text(mf)
        if text is None:
            return [] if mf.job_flow and all(r.kind == "OUTPUT" for r in mf.job_flow) else None
        ops = [s[2] for s in _statements(text)]
        if set(ops) - {"SET", "OUTPUT", "INCLUDE", "DD", "EXEC"} or ("EXEC" in ops and not allow_exec):
            return None
        # a step the scan records no row for is not carried; a DD that names another step is not either
        steps = [r for r in mf.job_flow if r.kind == "STEP"]
        dds = [r for r in mf.job_flow if r.kind in _DD_KINDS]
        if len(steps) != ops.count("EXEC") or len(dds) != ops.count("DD"):
            return None
        if any(line.strip() and not line.startswith(("//", "/*")) for line in text.splitlines()):
            return None  # in-stream data
        table = dict(values or {})
        out: list = []
        current = None  # the step in this group a DD follows
        for r in mf.job_flow:
            if r.kind == "SET":
                self._apply_set(table, r)
                out.append(r)
            elif r.kind == "STEP":
                if r.in_proc or r.if_cond or r.if_chain:
                    return None
                current = r
                out.append(r)
            elif r.kind in _DD_KINDS:
                if r.step_name and (current is None or r.step_name.upper() != (current.step_name or "").upper()):
                    return None
                if (bound := self._bound_dd(r, table)) is None:
                    return None
                out.append(bound)
            elif r.kind == "INCLUDE":
                inner = self._group_sets(r.name, order, depth + 1, table, allow_exec)
                if inner is None:
                    return None
                for x in inner:
                    if x.kind == "SET":
                        self._apply_set(table, x)
                    elif x.kind == "STEP":
                        current = None  # a DD after it is the scan's guess at which step it follows
                out += inner
        return out

    def job_submissions(self) -> list:
        """Every job submission to the internal reader the repository shows (#3448).

        Online -> batch (`via` 'tdq'): program P writes (`WRITEQ TD`) queue Q, and
        the CSD defines Q as an extrapartition TDQUEUE (TYPE(EXTRA)). That is a
        submission when either
          - `region_jcl`: some JCL in the repository routes Q's DDNAME to
            SYSOUT=(x,INTRDR) (the CICS region's own startup JCL), or
          - `job_card`: P holds a literal JCL job card -- it builds the job it
            writes (CardDemo CORPT00C: `//TRNRPT00 JOB`, `EXEC PROC=TRANREPT`).
        An extrapartition queue with neither is an ordinary output queue and is
        not reported.
        Batch -> batch (`via` 'intrdr_dd'): a JCL step routes a DD to
        SYSOUT=(x,INTRDR); the job it submits is the member of that step's SYSUT1
        library (`LIB(INTRDRJ2)`), resolved to the JCL file of that name.

        Each entry: `submitter` (file), `via`, `line`, `queue` / `ddname` (tdq) or
        `step` / `dd` / `source` (intrdr_dd), `transactions` (the CSD transactions
        that enter the submitter), `jobs` (job names), `runs` (each EXEC target
        with `kind`, `name`, `resolves_to`, `candidates`) and `evidence`.
        """
        intrdr_ddnames = {
            (j.name or "").upper() for f in self.files.values() for j in f.job_submits if j.kind == "INTRDR"
        }
        tdqs = {
            r.name.upper(): r
            for f in self.files.values()
            for r in f.csd_resources
            if r.resource_type == "TDQUEUE" and (r.queue_type or "").upper().startswith("EXTRA")
        }
        entry: dict[str, set[str]] = {}
        for f in self.files.values():
            for t in f.transactions:
                if t.resolves_to:
                    entry.setdefault(t.resolves_to, set()).add(t.transid.upper())
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            jobs = [j.name for j in f.job_submits if j.kind == "JOB" and j.name]
            runs = []
            for j in f.job_submits:
                if j.kind == "EXEC":
                    one, cands = self._jcl_member(j.target, j.target_kind == "PROC")
                    runs.append({"kind": j.target_kind, "name": j.target, "resolves_to": one, "candidates": cands})
            for op in f.cics_resources:
                if op.kind != "QUEUE" or op.access != "write" or (op.qualifier or "").upper() != "TD":
                    continue
                for qname in sorted(op.names & set(tdqs)):
                    tdq = tdqs[qname]
                    evidence = []
                    if (tdq.ddname or "").upper() in intrdr_ddnames:
                        evidence.append("region_jcl")
                    if jobs:
                        evidence.append("job_card")
                    if not evidence:
                        continue
                    out.append(
                        {
                            "submitter": f.file_path,
                            "via": "tdq",
                            "line": op.line,
                            "queue": qname,
                            "ddname": tdq.ddname,
                            "transactions": sorted(entry.get(f.file_path, set())),
                            "jobs": jobs,
                            "runs": runs,
                            "evidence": evidence,
                        }
                    )
            for j in f.job_submits:
                if j.kind != "INTRDR":
                    continue
                member = None
                if j.target and "(" in j.target and j.target.endswith(")"):
                    member = j.target.rsplit("(", 1)[1][:-1]
                    member = None if member.lstrip("+-").isdigit() else member  # a GDG generation
                one, cands = self._jcl_member(member, False)
                out.append(
                    {
                        "submitter": f.file_path,
                        "via": "intrdr_dd",
                        "line": j.line,
                        "step": j.step,
                        "dd": j.name,
                        "source": j.target,
                        "transactions": [],
                        "jobs": [member] if member else [],
                        "runs": [{"kind": "JOB", "name": member, "resolves_to": one, "candidates": cands}]
                        if member
                        else [],
                        "evidence": ["sysout_intrdr"],
                    }
                )
        return out

    def mq_queues(self) -> list:
        """Every program's MQ queue endpoints (#3447): one entry per (file, queue,
        direction) for the calls that move messages -- MQPUT / MQPUT1 (`put`) and
        MQGET (`get`, or `browse` when opened for browse). `queue` is the name, or
        `<trigger>` / `<reply_to>` / `<ambiguous>` / `<unresolved>` for a queue the
        source does not name; `lines` are the calls."""
        out: dict[tuple[str, str, str], dict] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            opened = {q.line: q for q in f.mq_calls if q.verb == "MQOPEN"}
            for q in f.mq_calls:
                if q.verb not in ("MQPUT", "MQPUT1", "MQGET"):
                    continue
                direction = q.direction or ""
                if q.verb == "MQGET" and q.open_line in opened and opened[q.open_line].direction == "browse":
                    direction = "browse"
                name = q.queue or f"<{q.resolution or 'unresolved'}>"
                e = out.setdefault(
                    (f.file_path, name, direction),
                    {
                        "file": f.file_path,
                        "queue": name,
                        "direction": direction,
                        "resolution": q.resolution,
                        "lines": [],
                    },
                )
                e["lines"].append(q.line)
        return [out[k] for k in sorted(out)]

    def mq_flows(self) -> list:
        """Producer -> consumer pairs through a NAMED queue (#3447): a program that
        puts to Q and a different program that gets (or browses) Q. Runtime queues
        (`<trigger>`, `<reply_to>`) never pair: their names are not in the source."""
        ends = [e for e in self.mq_queues() if not e["queue"].startswith("<")]
        return [
            {"queue": p["queue"], "producer": p["file"], "consumer": c["file"], "mode": c["direction"]}
            for p in ends
            if p["direction"] == "put"
            for c in ends
            if c["direction"] in ("get", "browse") and c["queue"] == p["queue"] and c["file"] != p["file"]
        ]

    @staticmethod
    def _owning_unit(ef: EngineFile, line: int) -> str | None:
        """The paragraph / section a line belongs to: the last unit starting at or before it."""
        owner = None
        for u in sorted(ef.units, key=lambda x: x.start_line):
            if u.start_line > line:
                break
            owner = u.name
        return owner

    def units_of_work(self) -> list:
        """Every commit / rollback point (#3453): `file`, `kind` (COMMIT |
        ROLLBACK), `source` (CICS | SQL), `verb`, `line` and the owning `unit`.
        The implicit commit at task end (EXEC CICS RETURN) is not a row."""
        return [
            {
                "file": f.file_path,
                "kind": u.kind,
                "source": u.source,
                "verb": u.verb,
                "line": u.line,
                "unit": self._owning_unit(f, u.line),
            }
            for f in sorted(self.files.values(), key=lambda x: x.file_path)
            for u in f.uow_handlers
            if u.kind in ("COMMIT", "ROLLBACK")
        ]

    def error_handlers(self) -> list:
        """Every HANDLE CONDITION / HANDLE ABEND / HANDLE AID (#3453) and PL/I ON unit (#3491): `file`,
        `kind`, `condition`, `target`, `target_kind`, `line`, the owning `unit`,
        and `handler_found` -- whether a LABEL target is a paragraph / section of
        the same program (None for a non-LABEL target)."""
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            names = {u.name.upper() for u in f.units}
            for u in f.uow_handlers:
                # #3491: a PL/I ON unit is a handler too (target_kind SYSTEM / NULL /
                # BLOCK / PROCEDURE / LABEL / STATEMENT).
                if u.kind not in ("HANDLE_CONDITION", "HANDLE_ABEND", "HANDLE_AID", "ON_UNIT"):
                    continue
                # A PROCEDURE target, or a COBOL LABEL, is a unit; PL/I statement labels
                # are not, and nothing else has a target to look up.
                if u.target_kind == "PROCEDURE" or (u.target_kind == "LABEL" and f.language != "pli"):
                    found = (u.target or "").upper() in names
                else:
                    found = None
                out.append(
                    {
                        "file": f.file_path,
                        "kind": u.kind,
                        "condition": u.condition,
                        "target": u.target,
                        "target_kind": u.target_kind,
                        "line": u.line,
                        "unit": self._owning_unit(f, u.line),
                        "handler_found": found,
                    }
                )
        return out

    def unchecked_responses(self) -> list:
        """RESP-coded CICS commands whose result is never tested (#3453): `file`,
        `verb`, `resp_var`, `line` and the owning `unit`."""
        return [
            {
                "file": f.file_path,
                "verb": u.verb,
                "resp_var": u.resp_var,
                "line": u.line,
                "unit": self._owning_unit(f, u.line),
            }
            for f in sorted(self.files.values(), key=lambda x: x.file_path)
            for u in f.uow_handlers
            if u.kind == "RESP_CHECK" and not u.condition
        ]

    def tdq_trigger_starts(self) -> list:
        """Transactions CICS starts because a TD queue fills (#3453 add-on).

        A CSD `DEFINE TDQUEUE(Q) TRIGGERLEVEL(n) TRANSID(T)` makes CICS start T
        once n records sit on intrapartition queue Q, so every program that
        `WRITEQ TD`s Q implicitly starts T. Each entry: `writer` (file), `line`
        (the WRITEQ), `queue`, `trigger_level`, `transid`, `program` (the CSD
        transaction's program) and `resolves_to` (its file, or None).
        """
        triggered: dict[str, tuple[str, int | None]] = {}
        for f in self.files.values():
            for r in f.csd_resources:
                if r.resource_type != "TDQUEUE" or not r.transid:
                    continue
                found = re.search(r"TRIGGERLEVEL\(\s*(\d+)\s*\)", r.attributes or "", re.I)
                triggered[r.name.upper()] = (r.transid.upper(), int(found.group(1)) if found else None)
        programs: dict[str, tuple] = {}
        for f in self.files.values():
            for t in f.transactions:
                programs.setdefault(t.transid.upper(), (t.program, t.resolves_to))
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                if op.kind != "QUEUE" or op.access != "write" or (op.qualifier or "").upper() != "TD":
                    continue
                for q in sorted(op.names & set(triggered)):
                    transid, level = triggered[q]
                    program, resolves_to = programs.get(transid, (None, None))
                    out.append(
                        {
                            "writer": f.file_path,
                            "line": op.line,
                            "queue": q,
                            "trigger_level": level,
                            "transid": transid,
                            "program": program,
                            "resolves_to": resolves_to,
                        }
                    )
        return out

    def _key_position(
        self, ef: EngineFile, fd_name: str, key: str | None, copies: list | None = None
    ) -> tuple[int | None, int | None]:
        """(byte offset, length) of data-name `key` inside the FD `fd_name`'s record:
        a 01 of the FD in the program, or a record of a COPY member inside the FD
        entry (`FD X. COPY Y.`). Offsets are from the record's start."""
        if not key:
            return None, None
        want = key.upper()
        roots = [(ef, r) for r in ef.records if (r.fd_name or "").upper() == fd_name.upper()]
        for member in copies or []:
            cb = self._copybook_file(member, ef)
            if cb is not None:
                roots += [(cb, r) for r in cb.records if r.level == 1]
        for owner, root in roots:
            layout = self.record_layout(owner, root)
            hit = next((x for x in layout["fields"] if x["name"].upper() == want), None)
            if hit:
                return hit["offset"], hit["bytes"]
            # A group key: the span of its elementary items.
            stack, target = [root], None
            while stack and target is None:
                it = stack.pop()
                if it.name.upper() == want:
                    target = it
                stack.extend(it.children)
            if target is None:
                continue
            names, stack = set(), list(target.children)
            while stack:
                it = stack.pop()
                names.add(it.name.upper())
                stack.extend(it.children)
            parts = [x for x in layout["fields"] if x["name"].upper() in names]
            if parts and all(x["bytes"] is not None for x in parts):
                return min(x["offset"] for x in parts), sum(x["bytes"] for x in parts)
            return None, None
        return None, None

    def vsam_files(self) -> list:
        """Every keyed FILE-CONTROL SELECT, checked against the VSAM it reads (#3455).

        For each SELECT with a RECORD KEY or RELATIVE KEY: `program`, `select`,
        `dd`, `organization`, `access_mode`, `record_key` with its `key_offset` /
        `key_length` in the FD record (None when unknown), `key_in_record` (False
        when the FD's record is known and the key is not one of its fields --
        a definition COBOL does not allow), `alternate_keys`
        (name, duplicates, offset, length), `datasets` (the datasets the DD is
        bound to by a job that runs the program), `defines` (every IDCAMS object of
        that name -- a PATH resolved to the AIX it opens), `key_match` (True / False
        when a CLUSTER or AIX key and the program key are both known, else None)
        and `csd_files` (CSD FILEs on that dataset with their key length).
        """
        defines: dict[str, list] = {}
        for f in self.files.values():
            for d in f.vsam_defines:
                if d.name:
                    defines.setdefault(d.name.upper(), []).append((d, f.file_path))
        csd_by_dsn: dict[str, list] = {}
        for f in self.files.values():
            for r in f.csd_resources:
                if r.resource_type == "FILE" and r.dsname:
                    csd_by_dsn.setdefault(r.dsname.upper(), []).append(r)
        lineage: dict[tuple[str, str], set] = {}
        for e in self.dataset_lineage():
            if e["dataset"]:
                lineage.setdefault((e["program"], e["dd_name"].upper()), set()).add(e["dataset"].upper())
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for sel in f.file_control:
                key = sel.record_key or sel.relative_key
                if not key:
                    continue
                offset, length = self._key_position(f, sel.select_name, key, sel.fd_copies)
                # COBOL requires the RECORD KEY to be a field of the file's own record.
                # False: the FD record is known and the key is not in it (CardDemo
                # CBEXPORT keys EXPORT-OUTPUT on a WORKING-STORAGE item).
                fd_known = any((r.fd_name or "").upper() == sel.select_name.upper() for r in f.records) or bool(
                    sel.fd_copies
                )
                key_in_record = True if offset is not None else (False if fd_known else None)
                alternates = []
                for name, dup in sel.alternate_keys:
                    a_off, a_len = self._key_position(f, sel.select_name, name, sel.fd_copies)
                    alternates.append({"name": name, "duplicates": dup, "offset": a_off, "length": a_len})
                datasets = sorted(lineage.get((f.file_path, (sel.assign or "").upper()), set()))
                found = []
                for ds in datasets:
                    for d, where in defines.get(ds, []):
                        # A PATH opens its AIX: its key is the AIX's key.
                        keyed = d
                        if d.kind == "PATH" and d.related:
                            keyed = next((a for a, _ in defines.get(d.related.upper(), []) if a.kind == "AIX"), d)
                        found.append(
                            {
                                "kind": d.kind,
                                "name": d.name,
                                "defined_in": where,
                                "key_length": keyed.key_length,
                                "key_offset": keyed.key_offset,
                            }
                        )
                comparable = [x for x in found if x["key_length"] is not None and length is not None]
                key_match = (
                    all(x["key_length"] == length and x["key_offset"] == offset for x in comparable)
                    if comparable
                    else None
                )
                csd = [
                    {
                        "file": r.name,
                        "key_length": r.key_length,
                        "match": (r.key_length == length) if r.key_length and length else None,
                    }
                    for ds in datasets
                    for r in csd_by_dsn.get(ds, [])
                ]
                out.append(
                    {
                        "program": f.file_path,
                        "select": sel.select_name,
                        "dd": sel.assign,
                        "organization": sel.organization,
                        "access_mode": sel.access_mode,
                        "record_key": key,
                        "key_in_record": key_in_record,
                        "key_offset": offset,
                        "key_length": length,
                        "alternate_keys": alternates,
                        "datasets": datasets,
                        "defines": found,
                        "key_match": key_match,
                        "csd_files": csd,
                    }
                )
        return out

    def _record_areas(self, ef: EngineFile, select: str, fd: dict) -> list[dict]:
        """#10900: the areas of the FD record's length the program READs the file `select` INTO or WRITEs /
        REWRITEs it FROM: `record`, `file`, `layout` and `area` (`INTO` / `FROM`)."""
        names = {r.name.upper() for r in ef.records if (r.fd_name or "").upper() == select and r.name}
        areas: dict[tuple, dict] = {}
        for m in ef.data_moves:
            if m.source_refmod or m.target_refmod:
                continue
            if m.verb == "READ" and m.source_kind == "file" and (m.source or "").upper() == select:
                area, how = m.target, "INTO"
            elif m.verb in ("WRITE", "REWRITE") and m.source_kind == "item" and m.target.upper() in names:
                area, how = m.source, "FROM"
            else:
                continue
            item, qualifier = _operand_name(area)
            found = self._find_item(ef, item, qualifier) if item else []
            if not found:
                continue
            owner, it, extension = found[0]
            layout = self.record_layout(owner, it, extension)
            if layout.get("bytes") is not None and layout["bytes"] == fd["layout"].get("bytes"):
                areas.setdefault(
                    (owner.file_path, it.name),
                    {"record": it.name, "file": owner.file_path, "layout": layout, "area": how},
                )
        return list(areas.values())

    def sequential_files(self) -> list:
        """#10900: every FILE-CONTROL SELECT of a sequential file with its records, one entry per program and file:
        `program`, `name` (the SELECT), `assign`, and `records` -- each 01 record of its FD (`record`, `file`,
        `layout`), then each area of a record's length the program READs it INTO or WRITEs it FROM (`area`)."""
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for sel in f.file_control:
                if (sel.organization or "SEQUENTIAL").upper() not in ("SEQUENTIAL", "LINE SEQUENTIAL"):
                    continue
                name = sel.select_name.upper()
                records = [
                    {"record": r.name, "file": f.file_path, "layout": self.record_layout(f, r)}
                    for r in f.records
                    if (r.fd_name or "").upper() == name and r.name
                ]
                seen: dict[tuple, dict] = {}
                for fd in records:
                    for area in self._record_areas(f, name, fd):
                        seen.setdefault((area["file"], area["record"]), area)
                out.append({"program": f.file_path, "name": name, "assign": sel.assign, "line": sel.line,
                            "records": [*records, *seen.values()]})  # fmt: skip
        return out

    def vsam_stores(self) -> list:
        """Every VSAM data store as one unit, CICS and batch together (#3617).

        A store is a base cluster. Its IDCAMS DEFINE CLUSTER gives `organization`,
        `key_offset` / `key_length` and `record_max`, with `defined_in` / `line`;
        None when the repository holds no DEFINE (`defined` False). Its
        `alternate_indexes` are each AIX RELATEd to it: `aix`, `paths` (PATH
        names), key offset / length and `unique`. Its `cics_files` are the CSD
        FILE definitions whose DSNAME is the cluster or one of its paths (`via`
        names the path). Its `users` are the programs that touch it:
          - `cics`: `program`, `name` (the CICS file), `via` (the AIX path, or
            None), `verbs`, `lines`, `records` (each INTO / FROM area: `record`,
            `file`, `layout`; a FROM area written with a LENGTH that is not its
            size is the window of that many bytes from it -- `length`,
            `window_of` / `window_offset` its 01 record and offset, `overlay` the
            REDEFINES that lays out the window's end) and `ridflds` (each RIDFLD with its `offset` /
            `length` in the program's record, None when not a field of it);
          - `batch`: `program`, `name` (the SELECT), `dd`, `access_mode`,
            `modes` (OPEN modes from the JCL lineage), `record_key` with its
            `key_offset` / `key_length`, `alternate_keys`, and `records`: the FD
            record, then each area of its length the program READs it INTO or
            WRITEs / REWRITEs it FROM (`area`: `INTO` / `FROM`), often the copybook
            that names what the FD holds as one FILLER.
        A CICS file with no CSD DSNAME in the repository is its own store,
        `dataset` None and `name` the CICS file.
        An INDEXED SELECT whose DD name no JCL in the repository binds (#11410, P148)
        is its own store, listed last: `dataset` None, `name` the DD name,
        `organization` INDEXED and the key the program's RECORD KEY (`_unbound_ksds`).
        `defined_by` says how the store's
        DEFINE was found: `{"match": "exact"}`, None (no DEFINE), or -- #3656 -- a
        CANDIDATE join `{"match": "symbolic", "pattern", "evidence"}`: an IDCAMS name
        written with installation symbols (`@BANK_PREFIX@.CUSTOMER`, `<USRHLQ>.X`,
        `&HLQ..X`) uniquely matching one concrete, undefined store, merged only when a
        RIDFLD equals its KEYS or a program record equals its RECORDSIZE, and never when
        a RIDFLD disagrees or every record exceeds the maximum. A refused candidate
        leaves both stores and notes `symbolic_candidate_rejected` (`pattern`, `why`).
        Facts only: a key or layout that is not known is None, never guessed.
        """
        defines: dict[str, list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for d in f.vsam_defines:
                if d.name:
                    defines.setdefault(d.name.upper(), []).append((d, f.file_path))

        def first(name: str, kind: str):
            return next(((d, w) for d, w in defines.get(name.upper(), []) if d.kind == kind), (None, None))

        def base_of(dsn: str) -> tuple[str, str | None]:
            """(base cluster, the path it is opened through) for a dataset name."""
            dsn = dsn.upper()
            path, _ = first(dsn, "PATH")
            if path is not None and path.related:
                aix, _ = first(path.related, "AIX")
                return ((aix.related or path.related).upper() if aix else path.related.upper()), dsn
            aix, _ = first(dsn, "AIX")
            if aix is not None and aix.related:
                return aix.related.upper(), dsn
            return dsn, None

        stores: dict[str, dict] = {}

        def store(key: str, dataset: str | None, name: str | None = None) -> dict:
            if key not in stores:
                cluster, where = first(dataset, "CLUSTER") if dataset else (None, None)
                stores[key] = {
                    "dataset": dataset,
                    "name": name,
                    "defined": cluster is not None,
                    "organization": cluster.organization if cluster else None,
                    "key_offset": cluster.key_offset if cluster else None,
                    "key_length": cluster.key_length if cluster else None,
                    "record_max": cluster.record_max if cluster else None,
                    "defined_in": where,
                    "line": cluster.line if cluster else None,
                    "alternate_indexes": [],
                    "cics_files": [],
                    "users": [],
                }
            return stores[key]

        for name, entries in sorted(defines.items()):
            for d, _where in entries:
                if d.kind == "CLUSTER":
                    store(name, name)
        for name, entries in sorted(defines.items()):
            for d, _where in entries:
                if d.kind == "AIX" and d.related:
                    paths = sorted(
                        p
                        for p, es in defines.items()
                        for x, _ in es
                        if x.kind == "PATH" and (x.related or "").upper() == name
                    )
                    store(d.related.upper(), d.related.upper())["alternate_indexes"].append(
                        {
                            "aix": name,
                            "paths": paths,
                            "key_offset": d.key_offset,
                            "key_length": d.key_length,
                            "unique": (d.unique_key or "").upper() == "UNIQUEKEY",
                        }
                    )

        csd_files: dict[str, list] = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for r in f.csd_resources:
                if r.resource_type == "FILE" and r.name:
                    csd_files.setdefault(r.name.upper(), []).append((r, f.file_path))
                    if r.dsname:
                        base, via = base_of(r.dsname)
                        store(base, base)["cics_files"].append(
                            {
                                "file": r.name.upper(),
                                "dsname": r.dsname.upper(),
                                "via": via,
                                "group": r.group,
                                "defined_in": f.file_path,
                                "line": r.line,
                            }
                        )

        def record_of(ef: EngineFile, name: str | None, op: EngineCicsResource | None = None) -> dict | None:
            item, _q = _operand_name(name)
            found = self._find_item(ef, item, _q) if item else []
            if not found:
                return None
            owner, it, extension = found[0]
            layout = self.record_layout(owner, it, extension)
            rec = {"record": it.name, "file": owner.file_path, "layout": layout}
            # A WRITE / REWRITE FROM(area) LENGTH(n) writes the n bytes AT the area: when n is more
            # than the area's own size (GenApp's FROM(CA-CUSTOMER-NUM) LENGTH(CUSTOMER-RECORD-SIZE) =
            # 225 bytes from a 10-byte field), the record is that window of the area's 01 record.
            if op is not None and (op.record_clause or "").upper() == "FROM":
                n = self._length_value(ef, op.attributes)
                if n is not None and layout.get("bytes") is not None and n > layout["bytes"]:
                    window = self._record_window(ef, owner, it, it.name, _q, n)
                    if window is not None:
                        rec.update(window)
            return rec

        # CICS: every EXEC CICS FILE command, per (program, file)
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            per: dict[str, dict] = {}
            for op in f.cics_resources:
                if op.kind != "FILE":
                    continue
                if op.name:
                    fname = op.name.upper()
                else:  # #4771: a group operand spelling a template (ZC##FILE) is the CSD file it matches (ZC@ID@FILE)
                    template_hit = self._template_names(f, op, list(csd_files))
                    if not template_hit:
                        continue
                    (fname,) = template_hit
                u = per.setdefault(fname, {"verbs": set(), "lines": [], "records": {}, "ridflds": {}})
                u["verbs"].add(op.verb)
                u["lines"].append(op.line)
                rec = record_of(f, op.record, op) if op.record else None
                if rec:
                    u["records"].setdefault((rec["file"], rec["record"], rec["layout"].get("bytes")), rec)
                m = re.search(r"\bRIDFLD\(([^)]*)\)", op.attributes or "")
                if m:
                    u["ridflds"].setdefault(m.group(1).strip().upper(), rec)
            for fname, u in sorted(per.items()):
                defs = [(r, w) for r, w in csd_files.get(fname, []) if r.dsname]
                targets: list[tuple[str | None, str | None]] = sorted({base_of(r.dsname) for r, _ in defs})
                if not targets:
                    targets = [(None, None)]
                ridflds = []
                for rid, rec in sorted(u["ridflds"].items()):
                    offset, length = self._position_in(f, rid, (rec or {}).get("layout"))
                    ridflds.append({"ridfld": rid, "offset": offset, "length": length})
                for cluster, via in targets:
                    store_key = cluster if cluster else f"CICS FILE {fname}"
                    store(store_key, cluster, None if cluster else fname)["users"].append(
                        {
                            "kind": "cics",
                            "program": f.file_path,
                            "name": fname,
                            "via": via,
                            "verbs": sorted(u["verbs"]),
                            "lines": sorted(u["lines"]),
                            "records": list(u["records"].values()),
                            "ridflds": ridflds,
                        }
                    )

        # batch: every keyed SELECT, through the datasets the JCL binds its DD to
        unbound: list[tuple[dict, dict]] = []
        modes: dict[tuple[str, str], set] = {}
        for e in self.dataset_lineage():
            modes.setdefault((e["program"], (e["dd_name"] or "").upper()), set()).update(e["modes"] or [])
        for v in self.vsam_files():
            f = self.files[v["program"]]
            fd = next((r for r in f.records if (r.fd_name or "").upper() == v["select"].upper()), None)
            rec = None
            if fd is not None:
                rec = {"record": fd.name, "file": f.file_path, "layout": self.record_layout(f, fd)}
            user = {
                "kind": "batch",
                "program": v["program"],
                "name": v["select"],
                "via": None,
                "dd": v["dd"],
                "access_mode": v["access_mode"],
                "modes": sorted(modes.get((v["program"], (v["dd"] or "").upper()), set())),
                "record_key": v["record_key"],
                "key_offset": v["key_offset"],
                "key_length": v["key_length"],
                "alternate_keys": v["alternate_keys"],
                "records": [rec, *self._record_areas(f, v["select"].upper(), rec)] if rec else [],
            }
            for ds in v["datasets"] or []:
                base, via = base_of(ds)
                store(base, base)["users"].append({**user, "via": via})
            if not v["datasets"]:
                unbound.append((v, user))

        for s in stores.values():
            if s.get("defined"):
                s["defined_by"] = {"match": "exact"}
            else:
                s["defined_by"] = None

        symbolic_stores = [
            k for k, s in stores.items() if s.get("defined") and s.get("dataset") and _symbolic_pattern(s["dataset"])
        ]
        to_drop = set()

        for sym_key in symbolic_stores:
            sym = stores[sym_key]
            pat = _symbolic_pattern(sym["dataset"])
            if pat is None:
                continue
            candidates = [
                k
                for k, s in stores.items()
                if not s.get("defined")
                and s.get("dataset")
                and not _symbolic_pattern(s["dataset"])
                and pat.match(s["dataset"])
            ]

            if len(candidates) != 1:
                continue

            cand_key = candidates[0]
            cand = stores[cand_key]
            reject_reason = None
            evidence: list = []
            widths: set = set()
            for u in cand["users"]:
                for r in u.get("records", []):
                    w = (r.get("layout") or {}).get("bytes")
                    if w is not None:
                        widths.add(w)
                for r in u.get("ridflds", []) if u["kind"] == "cics" else []:
                    offset, length = r.get("offset"), r.get("length")
                    if None in (offset, length, sym.get("key_offset"), sym.get("key_length")):
                        continue
                    note = f"RIDFLD {r.get('ridfld')} at {offset}/{length}"
                    if (offset, length) != (sym["key_offset"], sym["key_length"]):
                        reject_reason = f"{note} disagrees with KEYS({sym['key_length']} {sym['key_offset']})"
                    else:
                        evidence.append(f"{note} equals KEYS({sym['key_length']} {sym['key_offset']})")
            # VSAM record lengths: a record may be shorter than RECORDSIZE's maximum, never longer.
            rmax = sym.get("record_max")
            if not reject_reason and rmax is not None and widths:
                if min(widths) > rmax:
                    reject_reason = f"every program record ({sorted(widths)} bytes) exceeds RECORDSIZE max {rmax}"
                elif rmax in widths:
                    evidence.append(f"program record of {rmax} bytes equals RECORDSIZE max {rmax}")
                else:
                    evidence.append(f"program records of {sorted(widths)} bytes fit RECORDSIZE max {rmax}")
            # The name pattern alone is not enough: a key or an exact record size must corroborate it.
            if not reject_reason and not any("equals" in ev for ev in evidence):
                reject_reason = "no key or exact record size corroborates the name pattern"
            evidence = list(dict.fromkeys(evidence))

            if reject_reason:
                cand["symbolic_candidate_rejected"] = {"pattern": sym["dataset"], "why": reject_reason}
            else:
                cand["organization"] = sym.get("organization")
                cand["key_offset"] = sym.get("key_offset")
                cand["key_length"] = sym.get("key_length")
                cand["record_max"] = sym.get("record_max")
                cand["defined_in"] = sym.get("defined_in")
                cand["line"] = sym.get("line")
                cand["alternate_indexes"] = sym.get("alternate_indexes", [])
                cand["defined"] = True

                cand["defined_by"] = {"match": "symbolic", "pattern": sym["dataset"], "evidence": evidence}
                # #4949: the programs the JCL binds to the symbolic dataset (a batch step's DD) are users of the merged
                # store; dropping them left the batch SELECT with no repository in the generated project
                cand["users"].extend(sym["users"])
                cand["cics_files"].extend(c for c in sym["cics_files"] if c not in cand["cics_files"])
                to_drop.add(sym_key)

        # Last, so that a consumer naming the stores in order keeps the names of the others.
        return [stores[k] for k in sorted(stores) if k not in to_drop] + self._unbound_ksds(unbound)

    def _unbound_ksds(self, unbound: list) -> list:
        """The stores of the INDEXED SELECTs that no JCL gives a data set (#11410, P148).

        IBM: SELECT, RECORD KEY and FD describe the file completely; the data set is the one the DD
        name is given at run time. So the program's own entry is enough for a store when the ASSIGN
        is a DD name (not a data item: a dynamic assignment) and the key is a field of the FD's
        record. A DD name that any JCL in the repository gives, even to an unknown data set or DUMMY,
        is left alone. Programs share a store when DD name, key and record length agree (one DD of a
        step is one data set); other shapes are stores of their own."""
        given = {
            d.dd_name.upper().split(".")[-1]
            for f in self.files.values()
            for d in [*(x for x in f.datasets if x.is_binding), *f.job_flow]
            if d.dd_name
        }
        found: dict[tuple, dict] = {}
        for v, user in unbound:
            # assignment-name is [label-][S-|AS-]ddname
            dd = (v["dd"] or "").upper().split("-")[-1]
            records = user["records"]
            if (
                v["organization"] != "INDEXED"
                or not records
                or v["key_offset"] is None
                or not re.fullmatch(r"[A-Z@#$][A-Z0-9@#$]{0,7}", dd)
                or dd in ("DYNAMIC", "EXTERNAL")
                or self._find_item(self.files[v["program"]], v["dd"], None)
                or dd in given
            ):
                continue
            shape = (dd, v["key_offset"], v["key_length"], records[0]["layout"].get("bytes"))
            found.setdefault(
                shape,
                {
                    "dataset": None,
                    "name": dd,
                    "defined": False,
                    "organization": "INDEXED",
                    "key_offset": None,
                    "key_length": None,
                    "record_max": None,
                    "defined_in": None,
                    "line": None,
                    "alternate_indexes": [],
                    "cics_files": [],
                    "users": [],
                    "defined_by": None,
                },
            )["users"].append(user)
        return [found[k] for k in sorted(found, key=str)]

    @staticmethod
    def _length_value(ef: EngineFile, attributes: str | None) -> int | None:
        """The byte count of an EXEC CICS command's LENGTH(...): an integer literal, or a data-name
        whose VALUE is one (GenApp's `CUSTOMER-RECORD-SIZE PIC S9(4) BINARY VALUE 0225`) and that the
        program does not change -- no data move targets it and no INTO / SET command returns a length
        in it. None for `LENGTH OF x`, an expression, or a data-name with no numeric VALUE. (A COMPUTE
        whose expression names no data item -- `COMPUTE L = LENGTH OF X` -- leaves no data move row, so
        such a VALUE must not be trusted alone: callers use it only where it exceeds the area.)"""
        m = re.search(r"(?<![A-Z0-9-])LENGTH\(\s*+((?:[^()]*?[^()\s])??)\s*+\)", attributes or "", re.I)
        if not m:
            return None
        arg = m.group(1)
        if re.fullmatch(r"\+?[0-9]{1,9}", arg):
            return int(arg)
        name, qualifier = _operand_name(arg)
        if not name or not re.fullmatch(r"[A-Z0-9][A-Z0-9-]*", name, re.I):
            return None
        hits = [it for it in ef.data_items if it.name.upper() == name.upper() and it.level not in (66, 88)]
        if len(hits) != 1 or qualifier:
            return None
        value = (hits[0].value or "").strip()
        if not re.fullmatch(r"\+?[0-9]{1,9}", value) or int(value.lstrip("+")) == 0:
            return None
        if any((_operand_name(m.target)[0] or "").upper() == name.upper() for m in ef.data_moves):
            return None
        for op in ef.cics_resources:
            if (op.record_clause or "").upper() in ("INTO", "SET"):
                m2 = re.search(r"(?<![A-Z0-9-])LENGTH\(\s*+((?:[^()]*?[^()\s])??)\s*+\)", op.attributes or "", re.I)
                if m2 and (_operand_name(m2.group(1))[0] or "").upper() == name.upper():
                    return None
        return int(value.lstrip("+"))

    def _record_window(self, ef: EngineFile, owner: EngineFile, item: EngineDataItem, name: str,
                       qualifier: str | None, length: int) -> dict | None:  # fmt: skip
        """The `length` bytes of storage that start at data item `item`, as a record layout (offsets from
        the item), or None when they cannot be laid out exactly.

        The bytes come from the 01 record that holds the item in program `ef`. Where the window ends
        inside an item that other items REDEFINE, the first redefinition (in source order) whose
        fields end exactly at the window's end lays that part out: GenApp's 225 bytes from
        CA-CUSTOMER-NUM end inside CA-REQUEST-SPECIFIC, and CA-CUSTOMER-REQUEST (FIRST-NAME ..
        EMAIL-ADDRESS) is the one of its redefinitions that ends there. None when no root holds the
        item, a width is unknown, the window runs past the record, or a field straddles its end."""
        if owner is ef:
            by_ordinal = {it.ordinal: it for it in ef.data_items}
            root, seen = item, 0
            while root.parent_ordinal is not None and root.parent_ordinal in by_ordinal and seen < 64:
                root, seen = by_ordinal[root.parent_ordinal], seen + 1
            roots = [root]
        else:
            roots = [r for r in ef.records if r.level not in (66, 88)]
        for root in roots:
            layout = self.record_layout(ef, root)
            if layout.get("bytes") is None or layout.get("variable"):
                continue
            fields = layout["fields"]
            if owner is not ef and not any(
                (f.get("name") or "").upper() == name.upper() and f.get("file") == owner.file_path for f in fields
            ):
                continue
            start, _width = self._position_in(ef, name if not qualifier else f"{name} OF {qualifier}", layout)
            if start is None:
                continue
            end = start + length
            if end > layout["bytes"]:
                return None
            overlay = None
            for _ in range(8):  # a redefinition may itself end inside a redefined item
                cut = next((f for f in fields if f["offset"] < end < f["offset"] + f["bytes"]), None)
                if cut is None:
                    break
                swap = self._overlay_at(ef, root, cut["offset"], end)
                if swap is None:
                    return None
                lo, hi, overlay, sub = swap
                fields = sorted([f for f in fields if not lo <= f["offset"] < hi] + sub, key=lambda f: f["offset"])
            else:
                return None
            inside = [dict(f, offset=f["offset"] - start) for f in fields if start <= f["offset"] < end]
            if any(f["offset"] + f["bytes"] > length for f in inside):
                return None
            window = {"bytes": length, "variable": False, "fields": inside,
                      "unexpanded": layout.get("unexpanded", []), "copybooks": layout.get("copybooks", [])}  # fmt: skip
            out: dict = {"layout": window, "length": length, "window_of": root.name, "window_offset": start}
            if overlay:
                out["overlay"] = overlay
            return out
        return None

    def _overlay_at(self, ef: EngineFile, root: EngineDataItem, at: int, end: int) -> tuple | None:
        """(lo, hi, redefining item's name, its fields at lo) for the innermost item of `root` that
        holds offset `at` and is REDEFINEd by an item whose own fields end exactly at `end`; None when none."""
        junctions: list = []  # (offset, bytes, [(file, redefining item)])

        def walk(owner: EngineFile, it: EngineDataItem, offset: int, depth: int) -> bool:
            if _is_elementary(it) or it.occurs_max:
                return True
            placed: dict = {}
            pos = offset
            for kid_file, kid in self._expanded_children(owner, it, ef, depth):
                if kid_file is None or kid.level in (66, 88):
                    continue
                if kid.redefines:
                    base = placed.get(kid.redefines.upper())
                    if base is not None:
                        base[2].append((kid_file, kid))
                    continue
                size = self.record_layout(kid_file, kid).get("bytes")
                if size is None:
                    return False
                entry: tuple[int, int, list] = (pos, size, [])
                placed[kid.name.upper()] = entry
                junctions.append(entry)
                if pos <= at < pos + size and not walk(kid_file, kid, pos, depth + (kid_file is not owner)):
                    return False
                pos += size
            return True

        if not walk(ef, root, 0, 0):
            return None
        for lo, size, redefiners in sorted((j for j in junctions if j[2] and j[0] <= at < end < j[0] + j[1]),
                                           key=lambda j: j[1]):  # fmt: skip
            for rfile, ritem in redefiners:
                sub = self.record_layout(rfile, ritem)
                if sub.get("bytes") is None or sub["bytes"] < end - lo:
                    continue
                shifted = [dict(f, offset=f["offset"] + lo) for f in sub["fields"]]
                if not any(f["offset"] < end < f["offset"] + f["bytes"] for f in shifted):
                    return lo, lo + size, ritem.name, shifted
        return None

    def _position_in(self, ef: EngineFile, operand: str, layout: dict | None) -> tuple[int | None, int | None]:
        """(offset, length) of data item `operand` inside a record layout: an elementary
        field by name, or a group whose own elementary fields appear, in order, as one
        run of the record's (CBSA's RIDFLD CUSTOMER-KEY = SORTCODE + NUMBER). None
        when the item is not part of that record."""
        if not layout:
            return None, None
        fields = layout.get("fields", [])
        name, qualifier = _operand_name(operand)
        if not name:
            return None, None
        for fld in fields:
            if (fld.get("name") or "").upper() == name.upper():
                return fld["offset"], fld["bytes"]
        found = self._find_item(ef, name, qualifier)
        if not found:
            return None, None
        owner, item, extension = found[0]
        sub = self.record_layout(owner, item, extension)
        names = [(x.get("name") or "").upper() for x in sub.get("fields", [])]
        if not names or sub.get("bytes") is None:
            return None, None
        rec_names = [(x.get("name") or "").upper() for x in fields]
        for i in range(len(rec_names) - len(names) + 1):
            if rec_names[i : i + len(names)] == names:
                return fields[i]["offset"], sub["bytes"]
        return None, None

    def _jobs_of(self, ef: EngineFile) -> list:
        """(job key, JOB row, that job's rows) per JOB card of `ef`, in file order (#10008). A job runs
        from its card to the next one; rows above the first card stay with the first. The job key is
        {} for a one-job file, else {"job_index": n} (1-based): job names may repeat or be absent."""
        rows = ef.job_flow
        starts = [i for i, r in enumerate(rows) if r.kind == "JOB"]
        ends = [*starts[1:], len(rows)] if starts else []
        return [
            ({"job_index": n + 1} if len(starts) > 1 else {}, rows[i], self._with_group_sets(ef, rows[a:end]))
            for n, (i, end) in enumerate(zip(starts, ends, strict=True))
            for a in (0 if n == 0 else i,)
        ]

    def _with_group_sets(self, ef: EngineFile, rows: list) -> list:
        """#4891: `rows` with, after each job-level INCLUDE row, the SETs, DDs and EXEC steps its group holds, as if
        coded on the INCLUDE's line: "the values are valid for use on subsequent JCL statements" (JCL Reference,
        INCLUDE). The steps after it are numbered on; a dataset name of the job after a group that assigns a symbol is
        bound from the values then in force (the scan read it before the group)."""
        if not any(r.kind == "INCLUDE" for r in rows):
            return rows
        order = self._jcllib(ef, rows)
        allow_exec = not any(r.kind == "STEP" and (r.if_cond or r.if_chain) for r in rows)
        base = next((x.step_ordinal for x in rows if x.kind == "STEP" and not x.in_proc and x.step_ordinal), 1)
        table: dict[str, str] = {}
        assigned = False
        count = 0
        out: list = []
        ptable: dict[str, dict[str, str]] = {}  # in-stream procedure -> the symbols its INCLUDE groups assign
        plast: dict[str, int] = {}  # ... the ordinal of its last step so far
        own_sets = {(x.in_proc or "").upper() for x in rows if x.kind == "SET" and x.in_proc}
        for r in rows:
            if r.in_proc:
                out += self._proc_row_with_group(r, order, allow_exec, ptable, plast, own_sets)
                continue
            if r.kind == "SET" and r.name:
                self._apply_set(table, r)
            elif r.kind == "STEP":
                r = dataclasses.replace(r, step_ordinal=base + count) if r.step_ordinal else r
                count += 1
            elif assigned and r.kind == "DD" and "&" in (r.dsn or ""):
                r = self._bound_dd(r, table) or r
            out.append(r)
            if r.kind == "INCLUDE":
                sets = self._group_sets(r.name, order, 1, table, allow_exec) or []
                for s in sets:
                    s = dataclasses.replace(s, line=r.line, in_proc=None)
                    if s.kind == "SET":
                        self._apply_set(table, s)
                        assigned = True
                    elif s.kind == "STEP":
                        s = dataclasses.replace(s, step_ordinal=base + count)
                        count += 1
                    out.append(s)
        return out

    def _proc_row_with_group(
        self, r: EngineJobFlow, order: Sequence[str], allow_exec: bool, ptable: dict, plast: dict, own_sets: set
    ) -> list:
        """#4891: row `r` of an in-stream procedure, and after an INCLUDE its group's DD and EXEC rows as coded in the
        procedure (JCL Reference, INCLUDE: the group replaces the statement; a cataloged procedure may hold INCLUDE).
        The steps are numbered on within the procedure. A SET of the group is not carried as a row (a procedure with a
        SET has no symbol table): the dataset names after it are bound from it here, and `_include_refusal` refuses
        a later statement that reads the symbol any other way."""
        proc = (r.in_proc or "").upper()
        table = ptable.setdefault(proc, {})
        if r.kind == "STEP":
            r = dataclasses.replace(r, step_ordinal=plast[proc] + 1) if r.step_ordinal and proc in plast else r
            plast[proc] = r.step_ordinal or plast.get(proc, 0)
        elif table and r.kind == "DD" and "&" in (r.dsn or ""):
            r = self._bound_dd(r, table) or r
        if r.kind != "INCLUDE":
            return [r]
        if proc in own_sets:
            return [r]
        sets = self._group_sets(r.name, order, 1, table, allow_exec) or []
        out = [r]
        step = r.step_name
        for s in sets:
            s = dataclasses.replace(s, line=r.line, in_proc=r.in_proc)
            if s.kind == "SET":
                self._apply_set(table, s)
                continue
            if s.kind == "STEP":
                plast[proc] = plast.get(proc, 0) + 1
                s = dataclasses.replace(s, step_ordinal=plast[proc])
                step = s.step_name
            elif s.kind in _DD_KINDS and not s.step_name:
                s = dataclasses.replace(s, step_name=step)
            out.append(s)
        return out

    def _job_at(self, ef: EngineFile, line: int) -> int:
        """Which job of `ef` a line is in (1-based, #10008); 1 above the first card or with no card."""
        return max(1, sum(1 for r in ef.job_flow if r.kind == "JOB" and r.line <= line))

    def _job_key(self, ef: EngineFile, line: int) -> dict:
        """The presence-keyed `job_index` of a line (#10008): {} unless `ef` has several JOB cards."""
        several = sum(1 for r in ef.job_flow if r.kind == "JOB") > 1
        return {"job_index": self._job_at(ef, line)} if several else {}

    def _proc_steps(self, ef: EngineFile, proc: str, rows: list) -> tuple[str | None, list]:
        """(defining file, STEP rows) of procedure `proc` called by the job whose rows are `rows`:
        in-stream in that job (#10008: another job's PROC is not visible), else the cataloged member of
        that name (a procedure member preferred)."""
        own = [r for r in rows if r.kind == "STEP" and (r.in_proc or "").upper() == proc.upper()]
        if own:
            return ef.file_path, own
        member, _cands = self._jcl_member(proc, True, self._jcllib(ef, rows))
        mf = self.files.get(member or "")
        if mf is None:
            return None, []
        return mf.file_path, [r for r in mf.job_flow if r.kind == "STEP" and r.in_proc]

    @staticmethod
    def _call_symbols(
        call: EngineJobFlow, rows: list, proc_rows: list, inner: list, outer: dict[str, str] | None = None
    ) -> dict[str, str]:
        """#4891: the symbol values in force in the procedure steps one EXEC runs: what the EXEC assigns, over the
        PROC statement's defaults, over the job's SETs coded before it (JCL Reference, SA23-1385). A name whose value
        holds another symbol is left out, never taken from a lower layer; a procedure with a SET of its own has no
        table at all (`core/jcl_proc.py` does not answer every such SET). What is not in the table stays as written,
        so the forged job refuses the call by name. For an EXEC inside a procedure, `outer` is the calling level's
        table and stands where the job's SETs do (symbols in nested procedures)."""
        if not inner:
            return {}
        proc = (inner[0].in_proc or "").upper()
        if any(r.kind == "SET" and (r.in_proc or "").upper() == proc for r in proc_rows):
            return {}
        sets: dict[str, str | None] = dict(outer or {})
        # a group's SET and the call after it carry the INCLUDE's line: the order of the rows then decides
        at = next((i for i, x in enumerate(rows) if x is call), None)
        for i, r in enumerate(rows if outer is None else []):
            before = i < at if at is not None and r.line == call.line else r.line < call.line
            if r.kind == "SET" and not r.in_proc and before and r.name:
                value = r.parm or ""
                sets[r.name.upper()] = None if "&" in value else value
        known = {k: v for k, v in sets.items() if v is not None}
        table = dict(sets)
        table.update({k: None if "&" in v else v for k, v in ((inner[0].symbols or {}).get("defaults") or {}).items()})
        for k, v in ((call.symbols or {}).get("call") or {}).items():
            value = _substituted(v, known, _PARM_VALUE) or ""
            table[k] = None if "&" in value else value
        return {k: v for k, v in table.items() if v is not None}

    def _include_refusal(self, ef: EngineFile, job_rows: list, rows: list) -> str | None:
        """#4891: why an INCLUDE among `rows` (the job's statements, `job_rows`, and those of the procedures it calls)
        is not applied. Only a group `_group_sets` reads is; inside a procedure only in an in-stream one with no SET of its
        own (`_proc_row_with_group`). A symbol a group assigns is carried to the procedures called after it, not to the job's own
        statements (`_with_group_sets`), so one that uses it is not answered."""
        order = self._jcllib(ef, job_rows)
        allow_exec = not any(r.kind == "STEP" and (r.if_cond or r.if_chain) for r in job_rows)
        assigned: dict[str, int] = {}  # symbol -> the line of the first INCLUDE whose group sets it
        in_values: dict[str, dict[str, str]] = {}  # in-stream procedure -> the symbols its groups assign
        in_assigned: dict[str, dict[str, int]] = {}  # ... and the line of the first INCLUDE that sets each
        last_step = None  # the job-level step a group's DD statements follow
        for r in rows:
            if r.kind == "STEP" and not r.in_proc:
                last_step = r
            if r.kind != "INCLUDE":
                continue
            proc = (r.in_proc or "").upper()
            # a group in a procedure is spliced only into an in-stream one with no SET of its own
            # (`_proc_row_with_group`); one in a cataloged member is not
            if r.in_proc and (
                all(r is not x for x in job_rows)
                or any(x.kind == "SET" and (x.in_proc or "").upper() == proc for x in job_rows)
            ):
                return f"uses INCLUDE MEMBER={r.name}, whose statements are not applied to the forged job"
            values = dict(in_values.setdefault(proc, {})) if r.in_proc else self._symbols_before(job_rows, r.line)
            sets = self._group_sets(r.name, order, 1, values, allow_exec)
            if sets is None:
                return f"uses INCLUDE MEMBER={r.name}, whose statements are not applied to the forged job"
            # a DD after a procedure call overrides that call's DD, and one before any step belongs to none
            current = last_step
            if r.in_proc:
                current = next(
                    (
                        x
                        for x in job_rows
                        if x.kind == "STEP" and (x.in_proc or "").upper() == proc and x.step_name == r.step_name
                    ),
                    None,
                )
                for x in sets:
                    if x.kind == "SET":
                        self._apply_set(in_values[proc], x)
                        in_assigned.setdefault(proc, {}).setdefault((x.name or "").upper(), r.line)
            for x in sets:
                if x.kind == "STEP":
                    current = x
                elif x.kind in _DD_KINDS and (current is None or current.proc):
                    return f"uses INCLUDE MEMBER={r.name}, whose statements are not applied to the forged job"
            for x in sets:
                if x.kind == "SET" and x.name:
                    assigned.setdefault(x.name.upper(), r.line)
        own = {x.name.upper() for x in ef.job_flow if x.kind == "SET" and x.name}
        for r in job_rows:
            if r.kind not in ("STEP", *_DD_KINDS):
                continue
            for value in (r.program, r.parm, r.cond, r.dsn, r.disp, r.sysout):
                used = {n.upper() for n in _SYMBOL_NAME.findall(str(value or "").replace("&&", ""))}
                # an in-stream procedure's own statements take the call's table, unless the engine read an older SET
                # a statement coded before the group has the values the job's own SETs gave it
                late = set(assigned) & own if r.in_proc else {n for n, line in assigned.items() if r.line >= line}
                if hit := sorted(used & late):
                    return f"uses the symbol &{hit[0]}, which an INCLUDE group sets, on a statement of the job file"
                # a group's SET in a procedure binds only the DD statements after it (`_proc_row_with_group`)
                mine = in_assigned.get((r.in_proc or "").upper(), {}) if r.in_proc and not r.bound else {}
                if hit := sorted(used & {n for n, line in mine.items() if r.line > line}):
                    return f"uses the symbol &{hit[0]}, which an INCLUDE group sets, on a statement of the job file"
        return None

    @staticmethod
    def _unqualified_dds(call: EngineJobFlow, rows: list, inner: list) -> list:
        """#10086: `rows` with each DUMMY / SYSOUT / in-stream DD coded on `call` without a procstepname re-pointed at
        the step it belongs to. JCL Reference, "Adding an OUTPUT JCL or DD statement": the step named by the previous DD / OUTPUT
        statement that named one, else the procedure's first step. A qualifier spelled like the calling step reads as
        unqualified unless the procedure has a step of that name (job_flow rows do not keep the difference)."""
        if not inner:
            return rows
        names = {(s.step_name or "").upper() for s in inner}
        scope, caller = (call.in_proc or "").upper(), (call.step_name or "").upper()
        step, mine, out = inner[0].step_name, False, []
        for r in rows:
            if (r.in_proc or "").upper() == scope:
                if r.kind == "STEP":
                    mine = r is call
                elif mine:
                    qualifier = (r.step_name or "").upper()
                    if qualifier in names or (r.dd_name and qualifier != caller):
                        step = r.step_name
                    elif r.dd_name and (
                        r.kind in ("DUMMY", "SYSOUT", "INSTREAM") or (r.kind == "UNCARRIED" and r.name)
                    ):
                        r = dataclasses.replace(r, step_name=step)
            out.append(r)
        return out

    @staticmethod
    def _override_refusal(call: EngineJobFlow, rows: list, proc_rows: list, inner: list) -> str | None:
        """#4891: why `job_dds` cannot carry a DD statement coded after the EXEC of a procedure: one naming no
        dataset (in-stream, DISP only; not DUMMY, NULLFILE or SYSOUT, which `job_dds` carries as the DD's replacement, #10086) over a
        procedure DD that names one, which would stay bound; one naming a dataset that is not qualified by a step of the procedure, which is dropped; or one
        addressed to a step the procedure does not hold (JCL Reference, "Modifying nested procedures": invalid).
        Also why the call itself is not run: its in-stream procedure is coded after it, where JCL Reference says an
        in-stream procedure must come before the EXEC that calls it."""
        if not inner:
            return None
        if proc_rows is rows and not call.in_proc and inner[0].line > call.line:
            return f"calls procedure {call.proc} before the in-stream PROC statement that defines it"
        rows = GalaxyIR._unqualified_dds(call, rows, inner)
        names = [(s.step_name or "").upper() for s in inner]
        scope = (call.in_proc or "").upper()  # the job's statements, or the calling procedure's
        bound: dict[str, set] = {}
        current = None
        for r in proc_rows:
            if (r.in_proc or "").upper() != (inner[0].in_proc or "").upper():
                continue
            if r.kind == "STEP":
                current = (r.step_name or "").upper()
            elif r.kind == "DD" and current is not None:
                bound.setdefault(current, set()).add(r.dd_name)
        after: dict[tuple, bool] = {}  # (qualifier, ddname) -> the override names a dataset
        dummy: dict[tuple, bool] = {}  # ... or is a DUMMY
        sysout: dict[tuple, bool] = {}  # ... or is a SYSOUT (#10086: mutually exclusive with DSN, replaces it)
        disp_only: set[tuple] = set()  # ... or codes only a DISP
        mine = False
        for r in rows:
            if (r.in_proc or "").upper() != scope:
                continue
            if r.kind == "STEP":
                mine = r is call
            elif mine and r.dd_name and r.kind == "DD_DISP":  # #10086: merged into the DD it names (`overlaid`)
                disp_only.add(((r.step_name or "").upper(), r.dd_name))
            elif mine and r.dd_name:
                key = ((r.step_name or "").upper(), r.dd_name)
                # DUMMY (and DSN=NULLFILE) replaces the DD in place as a dummy: `job_dds` carries it as one (JCL
                # Reference, DD DUMMY nullifies the procedure DD's DSN), so only SYSOUT, in-stream, DISP only stay
                after[key] = after.get(key, False) or (r.kind == "DD" and bool(r.dsn))
                dummy[key] = dummy.get(key, False) or r.kind == "DUMMY"
                sysout[key] = sysout.get(key, False) or r.kind == "SYSOUT"
        for (qualifier, dd), has_dsn in after.items():
            known = qualifier in names
            # an unqualified DD applies to the procedure's first step
            target = qualifier if known else names[0] if qualifier == (call.step_name or "").upper() else None
            if has_dsn and not known:
                return f"codes DD {dd} on a call of {call.proc} without a step of it, which the forged job drops"
            # a procedure that nests leaves this to `_nested_call`: a deeper step is not "no step"
            if not known and qualifier != (call.step_name or "").upper() and not any(s.proc for s in inner):
                return f"codes DD {dd} for step {qualifier}, which procedure {call.proc} has no step named"
            if (
                not has_dsn
                and not dummy[(qualifier, dd)]
                and not (sysout[(qualifier, dd)] and known)
                and dd in bound.get(target or "", set())
            ):
                return f"overrides DD {target}.{dd}, which names a dataset, with a statement that names none"
        for qualifier, dd in sorted(disp_only):
            if qualifier not in names or dd not in bound.get(qualifier, set()):
                return f"codes a DISP-only override of DD {qualifier}.{dd}, which procedure {call.proc} does not hold"
        return None

    def _nested_call(self, f: EngineFile, call: EngineJobFlow, rows: list) -> tuple[list, str | None, list]:
        """#4891: the PGM steps one job EXEC runs when its procedure calls procedures, levels flattened under the
        calling step (`CALL.PGMSTEP`): (leaves, why it is refused, the rows of every procedure read). A leaf is
        (its file, its STEP row, its level's symbol values, the file of the EXEC that calls its procedure, that
        EXEC's override DD rows for it). What is not answered is refused by name for the whole call."""
        leaves: list = []
        read: list = []

        def walk(
            exec_row: EngineJobFlow, sf: EngineFile, scope_rows: list, outer: dict | None, chain: tuple
        ) -> str | None:
            where, inner = self._proc_steps(f, exec_row.proc or "", rows)
            pf = self.files.get(where or "")
            if pf is None or not inner:
                return f"nests a call of procedure {exec_row.proc}, which is not expanded"
            proc_rows = rows if pf is f else pf.job_flow
            proc = (inner[0].in_proc or "").upper()
            if (where, proc) in chain or len(chain) >= _NEST_LEVELS:
                return f"nests procedure {exec_row.proc} in itself or past {_NEST_LEVELS} levels, which is invalid"
            read.extend(proc_rows)
            if any(r.kind == "SET" and (r.in_proc or "").upper() == proc for r in proc_rows):
                return f"nests procedures and {exec_row.proc} holds a SET statement: not answered"
            if why := self._override_refusal(exec_row, scope_rows, proc_rows, inner):
                return why
            scope_rows = self._unqualified_dds(exec_row, scope_rows, inner)
            over: list = []  # the DD statements coded after this EXEC, in-stream data included
            aimed: list = []  # its qualified DD * / DATA statements: only their target step is checked
            mine = False
            for r in scope_rows:
                if (r.in_proc or "").upper() != (exec_row.in_proc or "").upper():
                    continue
                if r.kind == "STEP":
                    mine = r is exec_row
                elif mine and r.kind == "INSTREAM" and exec_row.in_proc:
                    return f"nests a call of {exec_row.proc} with in-stream data inside a procedure: not answered"
                elif mine and r.kind == "DD_DISP":
                    return f"nests procedures and codes a DISP-only override of DD {r.dd_name}: not answered"
                elif mine and r.kind in (*_DD_KINDS, "INSTREAM"):
                    over.append(r)
                elif mine and r.kind == "DD_STAR":  # #10065: no body kept
                    aimed.append(r)
            direct = {(s.step_name or "").upper() for s in inner if not s.proc}
            for r in (*over, *aimed):
                to = (r.step_name or "").upper()
                if to not in direct or to == (exec_row.step_name or "").upper():
                    return (f"nests procedures and codes DD {r.dd_name} for {to}, which is not shown to be a program "
                            f"step of {exec_row.proc}: not answered")  # fmt: skip
            values = self._call_symbols(exec_row, rows, proc_rows, inner, outer)
            for s in inner:
                if s.if_cond or s.if_chain:
                    return f"nests procedures and {exec_row.proc} holds an IF construct: not answered"
                if s.proc:
                    if s.parm or s.cond or s.parm_overrides or s.cond_overrides:
                        return f"codes PARM= / COND= on the nested call {s.step_name} of {s.proc}: not answered"
                    if why := walk(s, pf, proc_rows, values, (*chain, (where, proc))):
                        return why
                    continue
                if _COND_ON_STEP.search(_substituted(s.cond, values, _COND_VALUE) or ""):
                    return f"nests procedures and the COND of {s.step_name} names a step: not answered"
                to = (s.step_name or "").upper()
                dd_over = [r for r in over if r.kind != "INSTREAM" and (r.step_name or "").upper() == to]
                leaves.append((pf, s, values, sf, dd_over))  # `job_sysin` carries the in-stream data
            return None

        why = walk(call, f, rows, None, ())
        names = Counter((leaf[1].step_name or "").upper() for leaf in leaves)
        if not why and (twice := sorted(n for n, count in names.items() if count > 1)):
            why = f"runs two steps named {', '.join(twice)} once its nested procedures are flattened: not answered"
        return leaves, why, read

    def _proc_step_entry(self, f: EngineFile, s_: EngineJobFlow, where: str | None, values: dict) -> dict:
        """One `expands_to` row of `job_steps`: a procedure step, with its level's symbol values (#4891)."""
        return {
            "step": s_.step_name,
            "program": s_.program if (pgm := _bound_field(s_.program, values, _PROGRAM)) in _RUNNER_PROGRAMS else pgm,
            "cond": _substituted(s_.cond, values, _COND_VALUE),
            "if_cond": s_.if_cond,
            # #4891: unless the PARM names the program a runner runs, read as written
            "parm": s_.parm
            if any(x["source"] == "parm" for x in self.runner_runs(s_, where or f.file_path))
            else _substituted(s_.parm, values, _PARM_VALUE),
            "runner_programs": self.runner_runs(s_, where or f.file_path),
            **({"if_chain": s_.if_chain} if s_.if_chain else {}),
            **({"rd": s_.rd} if s_.rd else {}),  # #4891: presence-keyed
            **({"proc": s_.proc} if s_.proc else {}),  # a nested call that `nest_refused` leaves unexpanded
        }

    def job_steps(self) -> list:
        """Every job's steps in order (#3451): per JOB card of a JCL file (#10008; a file with
        several gives each row a 1-based `job_index`), `file`, `job`, `cond` (JOB COND=) and `steps` -- `ordinal`, `step`, `program`, `proc`,
        `cond`, `if_cond`, `line`, and for a PROC call `proc_file` plus `expands_to`
        (the procedure's own steps with their program and conditions, as the procedure writes them; the
        call's `cond`, `parm`, `parm_overrides` and `cond_overrides` are not applied to them, the reader does that).
        The call's symbol values (`_call_symbols`) are substituted in each such step's `parm`, `program` (not when
        it names a runner) and `cond`, #4891. A procedure that calls procedures has `nested`, and `expands_to` the
        program steps of every level (`_nested_call`), or `nest_refused` says why not."""
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for job_key, job, rows in self._jobs_of(f):
                if job.gdgbias:  # #4891: presence-keyed, carried on the job's own entry
                    job_key = {**job_key, "gdgbias": job.gdgbias}
                if job.typrun:  # #10065: presence-keyed; the forge refuses the job by name
                    job_key = {**job_key, "typrun": job.typrun}
                if job.restart:  # #4891: presence-keyed; the forge starts the job there (#12139)
                    job_key = {**job_key, "restart": job.restart}
                if job.restart_checkid:  # #12139: a deferred checkpoint restart, and whether SYSCHK is there for it
                    syschk = any(r.kind == "DD" and r.dd_name == "SYSCHK" for r in rows)
                    job_key = {**job_key, "restart_checkid": job.restart_checkid, "syschk": syschk}
                steps = []
                included = list(rows)  # #4891: the job's statements and those of the procedures it calls
                for r in rows:
                    if r.kind != "STEP" or r.in_proc:
                        continue
                    entry = {
                        "ordinal": r.step_ordinal,
                        "step": r.step_name,
                        "program": r.program,
                        "proc": r.proc,
                        "cond": r.cond,
                        "if_cond": r.if_cond,
                        "line": r.line,
                        "parm": r.parm,  # #3624
                        "runner_programs": self.runner_runs(r, f.file_path),  # #3710
                        **({"if_chain": r.if_chain} if r.if_chain else {}),  # #8886: presence-keyed
                        **({"rd": r.rd} if r.rd else {}),  # #4891: presence-keyed
                    }
                    if r.proc:
                        for key in ("parm_overrides", "cond_overrides"):  # presence-keyed
                            if getattr(r, key):
                                entry[key] = getattr(r, key)
                        where, inner = self._proc_steps(f, r.proc, rows)
                        entry["proc_file"] = where
                        pf = self.files.get(where or "")
                        proc_rows = rows if pf is None or pf is f else pf.job_flow
                        if proc_rows is not rows:
                            included += proc_rows
                        values = self._call_symbols(r, rows, proc_rows, inner)
                        steps_of = [(s_, where, values) for s_ in inner]
                        if any(s_.proc for s_ in inner):
                            entry["nested"] = True  # presence-keyed, #4891
                            leaves, why, read = self._nested_call(f, r, rows)
                            included += [x for x in read if all(x is not y for y in included)]
                            if why:
                                entry["nest_refused"] = why
                            else:
                                steps_of = [(leaf[1], leaf[0].file_path, leaf[2]) for leaf in leaves]
                        elif why := self._override_refusal(r, rows, proc_rows, inner):
                            entry["dd_override_refused"] = why  # presence-keyed, #4891
                        entry["expands_to"] = [self._proc_step_entry(f, *x) for x in steps_of]
                    steps.append(entry)
                why = self._include_refusal(f, rows, included)
                out.append({"file": f.file_path, "job": job.name, **job_key, "cond": job.cond, "steps": steps,
                            **({"include_refused": why} if why else {})})  # fmt: skip
        return out

    def runner_runs(self, step: EngineJobFlow, from_file: str) -> list:
        """#3710: what a runner step (IKJEFT01 / 1A / 1B, DFSRRC00) runs -- one entry per program:
        `program`, `via` (RUN PROGRAM / TSO CALL / TSO EXEC / DFSRRC00), `resolves_to` (the program
        file, when a load module and in the repository) and `source` (`systsin` / `parm`, or
        `member` for a SYSTSIN read from a dataset member). A member's commands are read from
        `source_root` when the member is there; else one entry names the `member` with `program`
        None -- a finding, not a guess; a member that runs no program (DSN FREE / BIND commands) has
        `via` "TSO commands". [] for a step that runs no runner, or whose in-stream SYSTSIN holds
        commands only."""
        out: list = []
        for prog, via in zip(
            (step.runs or "").split(","), (step.runs_via or "").split(","), strict=False
        ):  # reason: malformed JCL commands
            if prog:
                out.append({"program": prog, "via": via, "source": "parm" if via == "DFSRRC00" else "systsin"})
        if not step.runs and step.runs_via == "TSO commands":
            out.append({"program": None, "via": "TSO commands", "source": "systsin"})
        if step.systsin_member:
            text = self._systsin_member_text(step.systsin_member, from_file)
            if text is None:
                out.append({"program": None, "via": None, "source": "member", "member": step.systsin_member})
            elif not systsin_programs(text):  # FREE / BIND / RACF commands: it runs no program
                out.append({"program": None, "via": "TSO commands", "source": "member", "member": step.systsin_member})
            out += [
                {"program": r["program"], "via": r["via"], "source": "member", "member": step.systsin_member}
                for r in systsin_programs(text or "")
            ]
        for e in out:
            load_module = e["program"] and e["via"] != "TSO EXEC"
            e["resolves_to"] = self._nearest_program(e["program"], from_file) if load_module else None
        return out

    def _systsin_member_text(self, member: str, from_file: str = "") -> str | None:
        """The text of the one file under `source_root` whose name is `member` (any extension),
        else None: no root, no such file, or two of them."""
        if self.source_root is None:
            return None
        index = self.__dict__.get("_member_index")
        if index is None:
            index = {}
            for p in self.source_root.rglob("*"):
                if p.is_file() and ".git" not in p.relative_to(self.source_root).parts:
                    index.setdefault(nfc(p.stem.upper()), []).append(p)  # #3815: an NFD file name too
            self.__dict__["_member_index"] = index
        hits = index.get(nfc(member.upper()), [])
        # #3909: a member the scan did not record is in the page of the job that reads it
        return read_source(hits[0], declared=self.source_page(from_file)).text if len(hits) == 1 else None

    def job_sysin(self) -> list:
        """The in-stream control decks of each job step (#4268): per JOB card (#10008, `job_index`), one row per
        in-stream DD core/job_flow.py keeps as an INSTREAM row (control decks such as SYSIN, and a step's data DDs,
        #10086; `jcl_dataflow` / the forge tell them apart by DD name), with `file`, `job`, `step` (the job step the DD follows), `ordinal`,
        `program` (EXEC PGM=, None for a PROC call), `proc_step` (the procedure step of a `//PROCSTEP.SYSIN`
        override, else None; for a PROC call, an override with no procstepname is listed under the step IBM gives it,
        `_unqualified_dds`), `dd`, `line`, `body` (as written) and `lines`. `not_kept` (only when true, #10086) marks an
        in-stream DD whose body is not carried (`body` is then ""; an empty deck has no such key). A deck inside a PROC definition (#4890)
        is listed under the job step that calls the procedure, with `proc_step` the procedure step it follows and
        `in_proc` the procedure; a job-level `//PROCSTEP.DD *` override of the same DD replaces it. `symbolic` (only
        when true) marks a procedure deck that holds `&NAME`: IBM substitutes symbols in it, which is not applied here.
        Nested procedures are not listed (job_dds does not flatten them as one level).

        A call override that is not in-stream and names another source for a procedure's deck: DUMMY is mutually
        exclusive with `*` / DATA and nullifies it, so the deck is not listed. DSNAME, SYSOUT, PATH, SUBSYS, a
        temporary or a qualified in-stream override whose body is not kept (`DD_STAR`): the deck is listed with `overridden` (the override's row kind), `not_kept` and no body: the
        procedure's cards are not what the step is known to read (DSNAME may be coded with `*`). Only the first DD of a
        concatenation is replaced."""
        out: list[dict] = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for key, job, rows in self._jobs_of(f):
                step = None
                job_start = len(out)
                applied: dict[int, str | None] = {}  # #10086: {id(row): procedure step} of a PROC call's DDs
                replaced: dict[tuple, str] = {}  # #10086: {(ordinal, PROCSTEP, DD): kind} of the call's overrides
                seen: set[tuple] = set()
                firsts: set[tuple] = set()  # #10086: (ordinal, PROCSTEP, DD, line) of each procedure DD's first deck
                for r in rows:
                    if r.in_proc:
                        continue
                    if r.kind == "STEP":
                        step = r
                        if r.proc:  # #4890: the procedure's own in-stream decks, per procedure step
                            where, inner = self._proc_steps(f, r.proc, rows)
                            pf = self.files.get(where or "")
                            if pf is None:
                                continue
                            for old, new in zip(rows, self._unqualified_dds(r, rows, inner), strict=True):
                                if new is not old:  # re-pointed
                                    applied[id(old)] = new.step_name
                            for ps in inner:
                                if ps.proc:
                                    continue
                                mine = [x for x in (rows if pf is f else pf.job_flow)
                                        if x.kind in (*_DD_KINDS, "INSTREAM")
                                        and (x.in_proc or "").upper() == (ps.in_proc or "").upper()
                                        and (x.step_name or "").upper() == (ps.step_name or "").upper()]  # fmt: skip
                                for d in (x for x in mine if x.kind == "INSTREAM"):
                                    name = (d.dd_name or "").upper()
                                    if d.line <= min(x.line for x in mine if (x.dd_name or "").upper() == name):
                                        firsts.add((r.step_ordinal, (ps.step_name or "").upper(), name, d.line))
                                    body = d.instream or ""
                                    out.append({"file": f.file_path, "job": job.name, **key, "step": r.step_name,
                                                "ordinal": r.step_ordinal, "program": r.program,
                                                "proc_step": ps.step_name, "dd": d.dd_name, "line": d.line,
                                                "body": body, "lines": len(body.splitlines()),
                                                "in_proc": ps.in_proc,
                                                **({"not_kept": True} if d.instream is None else {}),
                                                **({"symbolic": True} if "&" in body else {})})  # fmt: skip
                    elif r.kind == "INSTREAM" and step is not None:
                        own = (r.step_name or "").upper() == (step.step_name or "").upper()
                        proc_step = applied.get(id(r), None if own else r.step_name)
                        body = r.instream or ""
                        out.append({"file": f.file_path, "job": job.name, **key, "step": step.step_name,
                                    "ordinal": step.step_ordinal, "program": step.program,
                                    "proc_step": proc_step, "dd": r.dd_name, "line": r.line,
                                    "body": body, "lines": len(body.splitlines()),
                                    **({"not_kept": True} if r.instream is None else {})})  # fmt: skip
                    elif step is not None and step.proc and r.kind in (*_DD_KINDS, "DD_DISP", "DD_STAR"):
                        at = applied.get(id(r), r.step_name) or ""
                        key_ = (step.step_ordinal, at.upper(), (r.dd_name or "").upper())
                        if key_ in seen or at.upper() == (step.step_name or "").upper():
                            continue  # a later member of the override's concatenation
                        seen.add(key_)
                        # bare `SYSOUT=` nullifies only a SYSOUT; DISP alone and an unnamed mark replace nothing
                        named = (r.kind == "SYSOUT" and r.name != "NULLSYSOUT") or (r.kind == "UNCARRIED" and r.name)
                        if r.kind in ("DD", "DUMMY", "TEMP", "DD_STAR") or named:  # UNCARRIED named: PATH=, SUBSYS=
                            replaced[key_] = r.kind
                kept = []
                for d in out[job_start:]:
                    at_ = (d["ordinal"], (d["proc_step"] or "").upper(), (d["dd"] or "").upper())
                    kind = replaced.get(at_) if "in_proc" in d and (*at_, d["line"]) in firsts else None
                    if kind == "DUMMY":
                        continue
                    if kind:
                        d.pop("symbolic", None)
                        d.update(body="", lines=0, not_kept=True, overridden=kind)
                    kept.append(d)
                out[job_start:] = kept
                over = {(d["ordinal"], (d["proc_step"] or "").upper(), (d["dd"] or "").upper())
                        for d in out[job_start:] if "in_proc" not in d and d["proc_step"]}  # fmt: skip
                out[job_start:] = [d for d in out[job_start:]
                                   if "in_proc" not in d or (d["ordinal"], d["proc_step"].upper(), (d["dd"] or "").upper()) not in over]  # fmt: skip
        return out

    def job_dds(self) -> list:
        """Every job step's DD statements (#3622): per JOB card (#10008, `job_index`), one row per
        DD of each step -- a PROC call's DDs are its procedure's, per procedure step -- with
        `file`, `job`, `step` (the job step), `proc_step` (the procedure step, else None),
        `ordinal`, `dd`, `dsn` (resolved where the engine resolved it, GDG generation apart; a name
        resolved only through the PROC's own defaults is not one a caller binds, so `dsn` is then the
        DD's text as written, `&name` and all, and `proc_default` the name the defaults would give, #10065; a
        procedure DD of a call is instead named with the call's own symbol values when they form a data set name, #4891;
        its `disp`, `disp_normal` and `sysout` take them too),
        `disp`, `generation`, `line`, `source` (the file the DD is written in) and, only when the DD
        states them, `lrecl` / `recfm` (#4268). A DD that names no dataset (#4891) has `dsn` None and `kind`:
        "DUMMY" (or DSN=NULLFILE), "TEMP" (a system-named temporary; its DISP is not recorded) or "SYSOUT", the last
        with `sysout` (the class as written, `*` the job's MSGCLASS, None when omitted) and `output_refs` (OUTPUT=
        as written, only when coded), or "UNCARRIED" (a concatenation member naming no dataset, e.g. `DD *` or PATH=, or an
        in-stream override of a procedure DUMMY, SYSOUT or temporary whose body is not kept; a kept one drops a DUMMY or
        SYSOUT row, #10086), or a call override's PATH= / SUBSYS= (it replaces the procedure's DD; PATH=/dev/null
        and a bare SYSOUT= leave a DUMMY).
        A dataset DD has no `kind` key. The rows are job_flow's DD, DUMMY, TEMP, SYSOUT and UNCARRIED rows; a PROC call's override DD (`//PROCSTEP.DD` after the EXEC, #8886) replaces the
        procedure DD of that name for that procedure step (else is added), its `source` the job file."""
        resolved: dict[tuple[str, int], str] = {}
        defaulted: set[tuple[str, int]] = set()
        for f in self.files.values():
            for ds in f.datasets:
                if ds.dsn_resolved:
                    resolved[(f.file_path, ds.line)] = ds.dsn_resolved.upper()
                    if ds.dsn_resolution == "proc_default":
                        defaulted.add((f.file_path, ds.line))

        def row(
            f: EngineFile,
            job: str,
            step: str,
            proc_step: str | None,
            ordinal: int,
            r: EngineJobFlow,
            values: dict[str, str] | None = None,  # #4891: the call's symbols, for a procedure's own DD
            as_written: bool = False,  # #4891: a nested level's DD: only this level's symbols may name it
        ) -> dict:
            # #4891: only a DD row names a dataset (`DUMMY,DSN=X` creates nothing); the others say what they are
            dsn = (r.dsn if r.bound else resolved.get((f.file_path, r.line), r.dsn)) if r.kind == "DD" else None
            if as_written and dsn and r.dsn and "&" in r.dsn:
                dsn = r.dsn
            # #10065: a PROC's own default is not what a caller binds (EngineDataset.dataset_name)
            default = None
            if proc_step and dsn and not as_written and (f.file_path, r.line) in defaulted:
                default, dsn = dsn, r.dsn
            if values is not None and r.kind == "DD" and r.dsn and "&" in r.dsn:
                bound = (_substituted(r.dsn, values, _PLAIN_VALUE) or "").upper()
                if _BOUND_DSNAME.fullmatch(bound) and bound.split("(")[0] != "NULLFILE":
                    default, dsn = None, bound
            disp, disp_normal, sysout = r.disp, r.disp_normal, r.sysout
            if values is not None:  # #4891
                disp = _bound_field(disp, values, _DISP_STATUS)
                disp_normal = _bound_field(disp_normal, values, _DISP_END)
            abnormal = r.disp_abnormal
            if values is not None:
                abnormal = _bound_field(abnormal, values, _DISP_END)
                sysout = _bound_field(sysout, values, _SYSOUT_CLASS)
            unnamed: dict[str, object] = {} if r.kind == "DD" else {"kind": r.kind}
            if r.kind == "SYSOUT":
                unnamed.update({"sysout": sysout}, **({"output_refs": r.output_refs} if r.output_refs else {}))
            if r.name in ("NULLSYSOUT", "NULLPATH"):  # #10086: read and removed by `overlaid`
                unnamed["keeps_dummy"] = True
            gen = r.generation
            gdg = r"^(.*)\(([+-]?[0-9]{1,3})\)$"  # a resolved GDG keeps its generation
            if dsn and (m := re.match(gdg, dsn)):
                dsn, gen = m.group(1), gen or m.group(2)
            if default and (m := re.match(gdg, default)):
                default, gen = m.group(1), gen or m.group(2)
            return {**unnamed, "file": job_file, "job": job, **job_key, "step": step, "proc_step": proc_step, "ordinal": ordinal,
                    "dd": r.dd_name, "dsn": dsn, "disp": disp, "disp_normal": disp_normal, "generation": gen,
                    "line": r.line,
                    "source": f.file_path,
                    **({"disp_abnormal": abnormal} if abnormal else {}),  # #4891: presence-keyed
                    **({"chkpt": r.chkpt} if r.chkpt else {}),  # #4891: presence-keyed
                    # #4891: presence-keyed -- the name a procedure's own default would give, whatever its caller passes
                    **({"proc_default": default} if default else {}),
                    # #4268: presence-keyed -- a DD that states no record length / format keeps its shape
                    **({"lrecl": r.lrecl} if r.lrecl else {}),
                    **({"recfm": r.recfm} if r.recfm else {})}  # fmt: skip

        def overlaid(rows_: list, new_rows: list) -> list:
            """#8886: each override replaces the proc's DD of that name in place, else is added. #10086: a DISP-only
            override (`DD_DISP`) replaces the whole DISP of the DD it names (JCL Reference: a parameter coded on an
            override replaces the procedure's) and adds no row of its own."""
            for new in new_rows:
                at = next((i for i, x in enumerate(rows_) if x["dd"] == new["dd"]), None)
                # #10086: `SYSOUT=` with no value and PATH=/dev/null leave a procedure DUMMY in effect
                if new.pop("keeps_dummy", False) and at is not None and rows_[at].get("kind") == "DUMMY":
                    continue
                if new.get("kind") == "DD_DISP":
                    if at is not None:
                        merged = {k: v for k, v in rows_[at].items() if k != "disp_abnormal"}
                        merged.update(disp=new["disp"], disp_normal=new["disp_normal"])
                        if new.get("disp_abnormal"):
                            merged["disp_abnormal"] = new["disp_abnormal"]
                        rows_[at] = merged
                elif at is None:
                    rows_.append(new)
                else:
                    rows_[at] = new
            return rows_

        def by_step(rows: list, in_proc: str | None, kinds: tuple = (*_DD_KINDS, "DD_DISP")) -> dict:
            """A DD belongs to the STEP row it follows (DD rows carry no ordinal)."""
            out_: dict[int, list] = {}
            current = None
            for r in rows:
                if (r.in_proc or "").upper() != (in_proc or "").upper():
                    continue
                if r.kind == "STEP":
                    current = id(r)
                elif r.kind in kinds and current is not None:  # #4891, #10086
                    out_.setdefault(current, []).append(r)
            return out_

        out: list[dict] = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            job_file = f.file_path
            for job_key, job, rows in self._jobs_of(f):  # noqa: B007 -- row() reads job_key
                first = len(out)
                mine = by_step(rows, None)
                # #10086: OUTPUT=*.NAME (this step's OUTPUT statement, else the job's) / *.STEP.NAME must name one
                named = {((r.step_name or "").upper() or None, (r.name or "").upper())
                         for r in rows if r.kind == "OUTPUT" and r.name and not r.in_proc}  # fmt: skip

                def job_stream(over_rows: list, exec_step: str | None, named: set = named) -> list:
                    """#10086: a `//PROCSTEP.DD` override sits in the calling job stream, so its OUTPUT=*.NAME reaches
                    the calling EXEC step's OUTPUT statement or the job's, not the procedure's."""
                    for d_ in over_rows:
                        if d_.get("kind") == "SYSOUT" and d_.get("output_refs"):
                            none = [x for x in d_["output_refs"]
                                    if not _output_named(x, (exec_step or "").upper(), named)]  # fmt: skip
                            if none:
                                d_["output_unresolved"] = none
                    return over_rows

                def proc_outputs(d_rows: list, src: list, pjf: list) -> None:
                    """#10086: a procedure's sysout DD reaches only an OUTPUT statement of the procedure that precedes
                    it (JCL Reference, DD OUTPUT "Location in the JCL"), never the calling job's. Applies to a DD of
                    a simple call and of every level of a nested one (`pjf` holds the procedure's rows)."""
                    for d_, r in zip(d_rows, src, strict=True):
                        if r.kind == "SYSOUT" and r.output_refs:
                            here = {(o.name or "").upper() for o in pjf if o.kind == "OUTPUT" and o.name
                                    and (o.in_proc or "").upper() == (r.in_proc or "").upper()
                                    and o.line < r.line}  # fmt: skip
                            qual = {((o.step_name or "").upper(), (o.name or "").upper()) for o in pjf
                                    if o.kind == "OUTPUT" and o.name and (o.in_proc or "").upper() == (r.in_proc or "").upper()
                                    and o.line < r.line}  # fmt: skip
                            # `*.STEP.NAME` from a procedure DD: an earlier OUTPUT statement of one of the procedure's
                            # steps (JCL Reference, DD OUTPUT "Subparameter definition" and "Location in the JCL")
                            none = [x for x in r.output_refs if x.startswith("*.")
                                    and ((x.count(".") == 1 and x[2:].upper() not in here)
                                         or (x.count(".") == 2 and tuple(x[2:].upper().split(".")) not in qual))]  # fmt: skip
                            if none:
                                d_["output_unresolved"] = none

                for st in (r for r in rows if r.kind == "STEP" and not r.in_proc):
                    if st.proc:
                        where, inner = self._proc_steps(f, st.proc, rows)
                        if any(ps.proc for ps in inner):  # #4891: nested procedures, levels flattened
                            leaves, why, _read = self._nested_call(f, st, rows)
                            if not why:
                                for lf, ps, values, sf, over in leaves:
                                    lf_rows = rows if lf is f else lf.job_flow
                                    own = by_step(lf_rows, ps.in_proc).get(id(ps), [])
                                    at = (st.step_name, ps.step_name, st.step_ordinal)
                                    own_rows = [row(lf, job.name, *at, r, values, True) for r in own]
                                    proc_outputs(own_rows, own, lf_rows)
                                    out += overlaid(
                                        own_rows,
                                        job_stream(
                                            [row(sf, job.name, *at, r, None, bool(r.in_proc)) for r in over],
                                            st.step_name,
                                        ),
                                    )
                                continue
                        pf = self.files.get(where or "")
                        if pf is None:
                            continue
                        theirs = by_step(rows if pf is f else pf.job_flow, inner[0].in_proc if inner else st.proc)
                        stream = self._unqualified_dds(st, rows, inner)
                        over = by_step(stream, None).get(id(st), [])  # #8886: `//PROCSTEP.DD` overrides the proc's DD
                        decks = by_step(stream, None, ("INSTREAM", "DD_STAR")).get(id(st), [])  # #10086: in-stream data
                        values = self._call_symbols(st, rows, rows if pf is f else pf.job_flow, inner)
                        for ps in inner:
                            mine_ps = [r for r in over if (r.step_name or "").upper() == (ps.step_name or "").upper()]
                            rows_ = [row(pf, job.name, st.step_name, ps.step_name, st.step_ordinal, r, values)
                                     for r in theirs.get(id(ps), [])]  # fmt: skip
                            proc_outputs(rows_, theirs.get(id(ps), []), rows if pf is f else pf.job_flow)
                            # #10086: a `*` / DATA override nullifies the procedure DD's DUMMY (JCL Reference, DD DUMMY,
                            # "Overriding a procedure DD statement") or SYSOUT (mutually exclusive: "the override
                            # operation automatically nullifies the procedure parameter"), first member only. A body
                            # not kept is refused by name, over a system-named temporary too.
                            for deck in decks:
                                if (deck.step_name or "").upper() != (ps.step_name or "").upper():
                                    continue
                                pos = next((i for i, x in enumerate(rows_) if x["dd"] == deck.dd_name), None)
                                if pos is None:
                                    continue
                                kind = rows_[pos].get("kind")
                                if deck.kind == "INSTREAM" and kind in (
                                    "DUMMY",
                                    "SYSOUT",
                                ):  # `job_sysin` lists the deck
                                    del rows_[pos]
                                elif deck.kind == "DD_STAR" and kind in ("DUMMY", "SYSOUT", "TEMP"):  # no body kept
                                    gone = ("sysout", "output_refs", "output_unresolved", "intrdr")
                                    refused = {k: v for k, v in rows_[pos].items() if k not in gone}
                                    rows_[pos] = {**refused, "kind": "UNCARRIED", "line": deck.line}
                            out += overlaid(
                                rows_,
                                job_stream(
                                    [row(f, job.name, st.step_name, ps.step_name, st.step_ordinal, r) for r in mine_ps],
                                    st.step_name,
                                ),
                            )
                        continue
                    out += [row(f, job.name, st.step_name, None, st.step_ordinal, r)
                            for r in mine.get(id(st), []) if r.kind != "DD_DISP"]  # fmt: skip
                for d in out[first:]:
                    if d.get("kind") == "SYSOUT" and d.get("proc_step") is None and d.get("output_refs"):
                        none = [x for x in d["output_refs"] if not _output_named(x, (d["step"] or "").upper(), named)]
                        if none:
                            d["output_unresolved"] = none
        return out

    # #5154: the programs a JCL assembler step runs, and the procs that wrap it (their SYSIN is a job-level
    # `//STEP.SYSIN` override DD): one set, shared with the inline-SYSIN reader.
    _ASSEMBLER_PROGRAMS = ASSEMBLER_PROGRAMS
    _ASSEMBLER_PROCS = ASSEMBLER_PROCS

    def job_macro_tables(self) -> list:
        """The CICS macro tables an assembler step reads from a separate SYSIN member (#5154).

        One entry per `SYSIN DD DSN=lib(MEMBER)` of a job step that runs an assembler, calls a
        known assembler proc (`_ASSEMBLER_PROCS`: DFHAUPLE; its SYSIN is a `//PROCSTEP.SYSIN`
        override DD, reported under the EXEC step), or calls an in-stream / repository procedure
        whose inner step runs `_ASSEMBLER_PROGRAMS` (its SYSIN is `//SYSIN` or `//PROCSTEP.SYSIN`
        for that inner assembler step, or the procedure's own `SYSIN DD`). Unnamed DDs after the
        SYSIN (a concatenation) are each their own entry.
        `file` / `job` / `step` / `line` (the DD), `member`, `member_file` and `resources`, the
        macro-table rows (`source` "MACRO") of the one hlasm file whose name is the member, each
        row as `csd_resources` gives it plus `defined_in`. `status`, always present: `joined`
        (one file, with tables), `no_tables` (one file, no macro-table row: found, nothing to
        join; `member_file` is set), `not_found` (no file) or `ambiguous` (several files;
        `member_file` None, `resources` empty). A finding, not a guess. In-stream SYSIN is the
        job's own `csd_resources`; any unresolvable wrapper proc is not read (REFUSED by name).
        """
        members: dict[str, list] = {}
        for f in self.files.values():
            if f.language == "hlasm" or any(r.source == "MACRO" for r in f.csd_resources):
                members.setdefault(nfc(Path(f.file_path).stem.upper()), []).append(f)

        def entry(job_file: str, job_name: str, step_name: str | None, r: EngineJobFlow) -> dict | None:
            m = re.fullmatch(r"\A[^()]+\(([^()]+)\)", (r.dsn or "").strip())
            if not m:
                return None
            member = m.group(1).upper()
            hits = members.get(nfc(member), [])
            mf = hits[0] if len(hits) == 1 else None
            rows = [x for x in (mf.csd_resources if mf else []) if x.source == "MACRO"]
            status = "ambiguous" if len(hits) > 1 else "not_found" if not hits else "joined" if rows else "no_tables"
            return {
                "file": job_file,
                "job": job_name,
                "step": step_name,
                "line": r.line,
                "member": member,
                "member_file": mf.file_path if mf else None,
                "status": status,
                "resources": [{**x.__dict__, "defined_in": mf.file_path if mf else None} for x in rows],
            }

        out: list[dict[str, Any]] = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for _key, job, rows in self._jobs_of(f):  # #10008: no state carries from one job to the next
                assemblers: set[str | None] = set()
                # (exec step name, allowed DD step_names or None for any); a job-level override wins over proc DDs
                wrapper: tuple[str | None, set[str | None] | None] | None = None
                proc_dds: list[EngineJobFlow] = []
                overridden = False
                for r in rows:
                    if r.in_proc:
                        continue
                    if r.kind == "STEP":
                        if wrapper and proc_dds and not overridden:
                            out.extend(row for pr in proc_dds if (row := entry(f.file_path, job.name, wrapper[0], pr)))
                        prog, proc = (r.program or "").upper(), (r.proc or "").upper()
                        wrapper, proc_dds, overridden = None, [], False
                        if not prog and proc in self._ASSEMBLER_PROCS:
                            wrapper = (r.step_name, None)
                        elif not prog and proc:
                            where, inner = self._proc_steps(f, proc, rows)
                            asm_inner = {
                                (ps.step_name or "").upper()
                                for ps in inner
                                if (ps.program or "").upper() in self._ASSEMBLER_PROGRAMS
                            }
                            if asm_inner:
                                wrapper = (
                                    r.step_name,
                                    asm_inner | ({(r.step_name or "").upper()} if r.step_name else set()),
                                )
                                pf = self.files.get(where or "")
                                if pf is not None:
                                    proc_name = (inner[0].in_proc if inner else proc).upper()
                                    proc_dds = [
                                        pr
                                        for pr in (rows if pf is f else pf.job_flow)
                                        if pr.kind == "DD"
                                        and (pr.in_proc or "").upper() == proc_name
                                        and (pr.dd_name or "").upper() == "SYSIN"
                                        and (pr.step_name or "").upper() in asm_inner
                                    ]
                        if prog in self._ASSEMBLER_PROGRAMS:
                            assemblers.add(r.step_name)
                    elif (
                        r.kind == "DD"
                        and (r.dd_name or "").upper() == "SYSIN"
                        and (
                            (wrapper and (wrapper[1] is None or (r.step_name or "").upper() in wrapper[1]))
                            or r.step_name in assemblers
                        )
                    ):
                        if wrapper:
                            overridden = True
                        if row := entry(f.file_path, job.name, wrapper[0] if wrapper else r.step_name, r):
                            out.append(row)
                if wrapper and proc_dds and not overridden:
                    out.extend(row for pr in proc_dds if (row := entry(f.file_path, job.name, wrapper[0], pr)))
        return out

    def job_dataset_flow(self) -> list:
        """Dataset producer -> consumer edges across steps and jobs (#3451).

        A DD CREATES its dataset when DISP is NEW / MOD (the default with a DSN);
        it READS it when DISP is SHR / OLD -- whatever its GDG generation: a later
        step's `X(+1),DISP=SHR` reads the generation the job created. Edges
        join a creating DD to every reading DD of the same dataset (the resolved
        DSN from dataset_data where the engine resolved it; generation and member
        dropped), within a job only when the reader's step comes later. Temporary
        `&&` datasets and names with unresolved symbols are not joined, nor are names
        resolved only through a PROC's own defaults (#10065). Each edge:
        `dataset`, `producer` / `consumer` (`file`, `step`, `dd`, `disp`,
        `generation`, `line`, and `job_index` in a file of several jobs, #10008) and `same_job`.
        """
        resolved: dict[tuple[str, int], str] = {}
        for f in self.files.values():
            for ds in f.datasets:
                if ds.dsn_resolved and ds.dsn_resolution != "proc_default":  # #10065: the `&name` stays, unjoined
                    resolved[(f.file_path, ds.line)] = ds.dsn_resolved.upper()
        creates, reads = [], []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for r in f.job_flow:
                if r.kind != "DD" or not r.dsn or r.dsn.startswith("&&"):
                    continue
                name = resolved.get((f.file_path, r.line), r.dsn)
                name = re.sub(r"\([+-]?[0-9]{1,3}\)$", "", name)
                if "&" in name:
                    continue
                end = {
                    "file": f.file_path,
                    "step": r.step_name,
                    "dd": r.dd_name,
                    "disp": r.disp,
                    "generation": r.generation,
                    "line": r.line,
                    **self._job_key(f, r.line),  # #10008
                }
                # DISP decides, not the generation: a later step's `X(+1),DISP=SHR`
                # READS the generation an earlier step of the job created.
                if r.disp in ("NEW", "MOD"):
                    creates.append((name, end))
                elif r.disp in ("SHR", "OLD"):
                    reads.append((name, end))
        out = []
        for name, p in creates:
            for rname, c in reads:
                if rname != name:
                    continue
                same = (p["file"], p.get("job_index")) == (c["file"], c.get("job_index"))
                if same and c["line"] <= p["line"]:
                    continue
                out.append({"dataset": name, "producer": p, "consumer": c, "same_job": same})
        return out

    def _item_bytes(
        self, ef: EngineFile, operand: str, program: str | None = None
    ) -> tuple[int | None, bool, str | None]:
        """(bytes, variable, name) of one USING operand as seen from `ef`: a data
        item (COPY-expanded record_layout), a literal's own length, or (None, False,
        None) for ADDRESS OF / LENGTH OF / OMITTED and names not found. #4245:
        `program` scopes the name to one program of a multi-program source."""
        text = operand.split(":", 1)[1] if operand.split(":", 1)[0] in ("CONTENT", "VALUE") else operand
        if text[:1] in "'\"":
            return len(text) - 2, False, text
        if text.startswith(("ADDRESS OF", "LENGTH OF")) or text == "OMITTED":
            return None, False, text
        name, _, qual = text.partition(" OF ")
        found = self._find_item(ef, name, qual.split(" OF ")[0] or None, program)
        if not found:
            return None, False, name
        owner, item, extension = found[0]
        layout = self.record_layout(owner, item, extension)
        return layout["bytes"], bool(layout["variable"]), name

    def call_contracts(self, language: str = "cobol") -> list:
        """Every batch CALL paired with its callee's USING parameters (#3454).

        One entry per CALL site that passes a USING list or reaches a program in the
        repository: `caller`, `line`, `target`, `callee` (file), `entry` (PROCEDURE,
        or the ENTRY literal the target names), `status` -- paired | arity_mismatch |
        callee_unresolved | callee_no_using | caller_no_using -- and `args`, one per
        position: `argument` / `parameter` as written with their `caller_bytes` /
        `callee_bytes` (None when not computable) and `length_match` (True / False
        when both are fixed-length and known, else None). A length difference is
        data for a modernizer, not a verdict: a callee may declare a larger area
        than the caller passes and only read part of it.
        """
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            if f.language != language:
                continue
            for call in f.calls:
                if call.verb != "CALL" or not (call.using or call.resolves_to):
                    continue
                callee = self.files.get(call.resolves_to or "")
                entry = None
                if callee is not None:
                    named = [
                        e
                        for e in callee.entry_points
                        if e.kind == "ENTRY" and e.entry_name == (call.target or "").upper()
                    ]
                    procs = sorted((e for e in callee.entry_points if e.kind == "PROCEDURE"), key=lambda e: e.line)
                    # #4245: a CALL of one program of a multi-program source enters that program.
                    callee_prog = _program_named(callee, call.target)
                    if callee_prog and not named:
                        named = [procs[[p.upper() for p in callee.program_ids].index(callee_prog)]]
                    entry = named[0] if named else (procs[0] if procs else None)
                params = entry.parameters if entry else []
                call_prog = self._program_at(f, call.line)
                callee_prog = _program_named(callee, call.target) if callee is not None else None
                if callee is None:
                    status = "callee_unresolved"
                elif not params and call.using:
                    status = "callee_no_using"
                elif params and not call.using:
                    status = "caller_no_using"
                elif len(params) != len(call.using):
                    status = "arity_mismatch"
                else:
                    status = "paired"
                args = []
                for i in range(max(len(call.using), len(params))):
                    a = call.using[i] if i < len(call.using) else None
                    p = params[i] if i < len(params) else None
                    a_bytes, a_var, _ = self._item_bytes(f, a, call_prog) if a else (None, False, None)
                    p_bytes, p_var, _ = (
                        self._item_bytes(callee, p, callee_prog) if (p and callee is not None) else (None, False, None)
                    )
                    known = a_bytes is not None and p_bytes is not None and not a_var and not p_var
                    args.append(
                        {
                            "position": i + 1,
                            "argument": a,
                            "parameter": p,
                            "caller_bytes": a_bytes,
                            "callee_bytes": p_bytes,
                            "length_match": (a_bytes == p_bytes) if known else None,
                        }
                    )
                out.append(
                    {
                        "caller": f.file_path,
                        "line": call.line,
                        "target": call.target,
                        "callee": callee.file_path if callee is not None else None,
                        "entry": (entry.entry_name or entry.kind) if entry else None,
                        "status": status,
                        "args": args,
                    }
                )
        return out

    def _value_text(self, ef: EngineFile, name: str | None, program: str | None = None) -> str | None:
        """The text data-name `name` holds at load: its VALUE literal, or for a group
        its elementary children's VALUEs in order, each padded / cut to its width
        (`?` for a child with no VALUE). None when the item or a width is unknown.
        #4245: `program` scopes the name to one program of a multi-program source."""
        if not name:
            return None
        found = self._find_item(ef, name.split(" OF ")[0], None, program)
        if not found:
            return None
        _owner, item, _ext = found[0]

        def lit(v: str | None, width: int) -> str:
            if v is None:
                return "?" * width
            u = v.strip()
            if u.upper() in ("SPACE", "SPACES"):
                return " " * width
            if u.upper() in ("ZERO", "ZEROS", "ZEROES"):
                return "0" * width
            if len(u) >= 2 and u[0] in "'\"" and u[-1] == u[0]:
                u = u[1:-1]
            return u.ljust(width)[:width]

        if not item.children:
            width = _elementary_bytes(item)
            return lit(item.value, width) if width else (item.value or "").strip("'\"") or None
        parts: list[str] = []

        def walk(it: EngineDataItem) -> bool:
            for child in it.children:
                if child.level in (66, 88) or child.redefines:
                    continue
                if child.children:
                    if not walk(child):
                        return False
                    continue
                width = _elementary_bytes(child)
                if width is None:
                    return False
                parts.append(lit(child.value, width))
            return True

        return "".join(parts) if walk(item) else ("".join(parts) or None)

    # ---- #3493: data-driven LINK / XCTL / CALL targets --------------------------
    def _table_values(self, ef: EngineFile, name: str, program: str | None = None) -> list:
        """The per-occurrence VALUEs of `name` when it is an element of an OCCURS
        table that REDEFINES a VALUE-filled group (carddemo COMEN02Y's
        CDEMO-MENU-OPT-PGMNAME over CDEMO-MENU-OPTIONS-DATA), else []. #4245:
        `program` scopes the name to one program of a multi-program source."""
        found = self._find_item(ef, name, None, program)
        if len(found) != 1:
            return []
        owner, item, _ = found[0]
        by_ordinal = {it.ordinal: it for it in owner.data_items}
        chain, cur = [item], by_ordinal.get(item.parent_ordinal)
        while cur is not None and len(chain) < 64:
            chain.append(cur)
            cur = by_ordinal.get(cur.parent_ordinal)
        table = next((it for it in chain if it.occurs_max), None)
        base = next((it for it in chain[chain.index(table) :] if it.redefines), None) if table else None
        if table is None or base is None:
            return []
        text = self._value_text(owner, base.redefines)
        if not text:
            return []

        def width(it: EngineDataItem) -> int | None:
            if not it.children:
                return _elementary_bytes(it)
            total = 0
            for c in it.children:
                if c.level in (66, 88) or c.redefines:
                    continue
                w = width(c)
                if w is None:
                    return None
                total += w * (c.occurs_max or 1)
            return total

        def offset_in(group: EngineDataItem, target: EngineDataItem) -> int | None:
            off = 0
            for c in group.children:
                if c.level in (66, 88) or c.redefines:
                    continue
                if c is target:
                    return off
                if target in _descendants(c):
                    inner = offset_in(c, target)
                    return None if inner is None else off + inner
                w = width(c)
                if w is None:
                    return None
                off += w * (c.occurs_max or 1)
            return None

        per, size = width(table), _elementary_bytes(item)
        start = 0 if table is base else offset_in(base, table)
        inner = offset_in(table, item)
        if not per or not size or start is None or inner is None:
            return []
        out = []
        for i in range(table.occurs_max or 0):
            piece = text[start + i * per + inner : start + i * per + inner + size]
            if len(piece) == size and piece.strip() and "?" not in piece:
                out.append(piece.strip())
        return out

    # ---- #3494: remote programs and function shipping (DPL, SYSID, REMOTESYSTEM) --
    def _remote_definitions(self) -> dict:
        """(resource type, name) -> the CSD definitions that make it remote: each
        `system` (REMOTESYSTEM), `remote_name` (REMOTENAME / REMOTETRANSID, else
        the name), `group`, `defined_in` (the CSD / JCL deck), `line`."""
        out: dict = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for r in f.csd_resources:
                attrs = r.attributes or ""
                system = _csd_operand(attrs, "REMOTESYSTEM")
                if not system:
                    continue
                remote = _csd_operand(attrs, "REMOTENAME") or _csd_operand(attrs, "REMOTETRANSID") or r.name
                out.setdefault(((r.resource_type or "").upper(), (r.name or "").upper()), []).append(
                    {
                        "system": system,
                        "remote_name": remote,
                        "group": r.group,
                        "defined_in": f.file_path,
                        "line": r.line,
                    }
                )
        return out

    def remote_programs(self) -> dict:
        """Program name -> its remote CSD definitions (#3494): a LINK to it from a
        region that installs one of those groups is a Distributed Program Link to
        `system`. The same program is often local in the region that owns it (the
        AOR / DOR) and remote in the region that routes to it (the TOR), so both
        can be true -- which region a caller runs in is the CICS topology's (the
        SIT GRPLIST), not the source's."""
        return {name: defs for (kind, name), defs in sorted(self._remote_definitions().items()) if kind == "PROGRAM"}

    def remote_calls(self) -> list:
        """Every LINK / XCTL / START that can leave the region (#3494): the site names
        a SYSID, or its program (static, or a data-driven candidate, #3493) or its
        transaction has a REMOTESYSTEM definition. Each: `file`, `line`, `verb`,
        `program`, `sysid` (as written, or None), `remote` (the CSD definitions)."""
        defs = self._remote_definitions()
        out = []

        def add(file: str, line: int, verb: str, program: str | None, sysid: str | None, kind: str) -> None:
            remote = defs.get((kind, (program or "").upper()), [])
            if sysid or remote:
                out.append(
                    {"file": file, "line": line, "verb": verb, "program": program, "sysid": sysid, "remote": remote}
                )

        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for c in f.calls:
                if c.verb in ("LINK", "XCTL") and c.form != "identifier":
                    add(f.file_path, c.line, c.verb, c.target, c.sysid, "PROGRAM")
                elif c.verb in ("START TRANSID", "RUN TRANSID"):
                    add(f.file_path, c.line, c.verb, c.target, c.sysid, "TRANSACTION")
        sysids = {(f.file_path, c.line): c.sysid for f in self.files.values() for c in f.calls if c.sysid}
        for d in self.dynamic_call_targets():
            if d["verb"] in ("LINK", "XCTL"):
                for cand in d["candidates"]:
                    add(d["file"], d["line"], d["verb"], cand["program"], sysids.get((d["file"], d["line"])), "PROGRAM")
        return out

    def remote_resources(self) -> list:
        """Function shipping (#3494): every CICS FILE / queue operation whose
        resource has a REMOTESYSTEM definition (FILE, TDQUEUE, TSMODEL). Each:
        `file`, `line`, `verb`, `kind`, `name`, `remote` (the CSD definitions)."""
        defs = self._remote_definitions()
        ts_models = [(name, d) for (kind, name), d in defs.items() if kind == "TSMODEL"]
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for op in f.cics_resources:
                name = (op.name or "").upper()
                if not name:
                    continue
                if op.kind == "FILE":
                    remote = defs.get(("FILE", name), [])
                elif op.kind == "QUEUE" and (op.qualifier or "").upper() == "TD":
                    remote = defs.get(("TDQUEUE", name), [])
                elif op.kind == "QUEUE":
                    # A TS queue is remote through the TSMODEL whose prefix it matches.
                    remote = [x for model, d in ts_models for x in d if name.startswith(model.rstrip("*"))]
                else:
                    continue
                if remote:
                    out.append({"file": f.file_path, "line": op.line, "verb": op.verb, "kind": op.kind, "name": name,
                                "remote": remote})  # fmt: skip
        return out

    def navigation(self) -> list:
        """The CICS program-to-program flow (#3493): one edge per LINK / XCTL site
        and RETURN / START TRANSID routing, static or data-driven. Each: `from`,
        `line`, `verb`, `to` (a file, or None), `program` (the name), `via` --
        static | transaction (TRANSID through the CSD) | value | table | moves --
        and `remote_systems` (#3494: the REMOTESYSTEMs the CSD defines the program
        with; a LINK from a region installing that definition is a DPL)."""
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for c in f.calls:
                if c.verb in TRANSACTION_ROUTING_VERBS and c.target:
                    out.append({"from": f.file_path, "line": c.line, "verb": c.verb, "program": c.target,
                                "to": self._transaction_program(c.target), "via": "transaction"})  # fmt: skip
                elif c.verb in ("LINK", "XCTL", "LOAD") and c.form != "identifier" and (c.resolves_to or c.target):
                    # A data-name site (even one bound through its VALUE) comes from
                    # dynamic_call_targets below, so no edge is listed twice.
                    out.append({"from": f.file_path, "line": c.line, "verb": c.verb, "program": c.target,
                                "to": c.resolves_to, "via": "static"})  # fmt: skip
        out.extend(
            {"from": d["file"], "line": d["line"], "verb": d["verb"], "program": cand["program"],
             "to": cand["resolves_to"], "via": cand["via"]}
            for d in self.dynamic_call_targets()
            if d["verb"] in ("LINK", "XCTL")
            for cand in d["candidates"]
        )  # fmt: skip
        # #3494: the regions a LINK may ship the program to (its REMOTESYSTEMs).
        remote = self.remote_programs()
        for e in out:
            e["remote_systems"] = sorted({d["system"] for d in remote.get((e["program"] or "").upper(), [])})
        return out

    def dynamic_call_targets(self) -> list:
        """Every LINK / XCTL / CALL whose program is a data item, with the programs
        it can name (#3493) -- a site the call resolver already bound through a VALUE
        is listed too, its VALUE one candidate. Per site: `file`, `copybook` (a procedure copybook's
        site, resolved in `file`), `line`, `verb`, `operand`, `candidates` -- each
        `program`, `resolves_to` (its file, or None), `via` (value | table | moves) --
        and `other_sources`: items MOVEd into the operand whose content is not known
        here (a COMMAREA field such as CDEMO-FROM-PROGRAM: "back to the caller")."""
        includers: dict = {}
        for f in self.files.values():
            for dep in f.copy_deps:
                includers.setdefault(dep, []).append(f)
        moves: dict = {}
        for fl in self.data_flows():
            key = (fl["file"], fl["target"].split(" OF ")[0])
            moves.setdefault(key, []).append(fl)
        out = []
        for home in sorted(self.files.values(), key=lambda x: x.file_path):
            for c in home.calls:
                if c.form != "identifier" or not c.operand:
                    continue  # a literal target is static; every data-name site is listed
                if c.verb in TRANSACTION_ROUTING_VERBS:
                    continue
                name = c.operand.split("(")[0].split(" OF ")[0].strip().upper()
                scopes = [home] if home.is_program or not includers.get(home.file_path) else includers[home.file_path]
                for f in sorted(scopes, key=lambda x: x.file_path):
                    cands: dict = {}
                    others: set = set()
                    prog = self._program_at(f, c.line) if f is home else None  # #4245
                    value = self._value_text(f, name, prog)
                    if value and value.strip() and "?" not in value:
                        cands.setdefault(value.strip(), "value")
                    for v in self._table_values(f, name, prog):
                        cands.setdefault(v, "table")
                    for fl in moves.get((f.file_path, name), []):
                        if prog and fl["copybook"] is None and self._program_at(f, fl["line"]) != prog:
                            continue  # a sibling program's MOVE into its own same-named item
                        if fl["source_kind"] == "literal" and (fl["source"] or "")[:1] in "'\"":
                            cands.setdefault(fl["source"].strip("'\"").strip().upper(), "moves")
                        elif fl["source_kind"] == "item":
                            v = self._value_text(f, fl["source"].split(" OF ")[0], prog)
                            if v and v.strip() and "?" not in v:
                                cands.setdefault(v.strip().upper(), "moves")
                            elif tv := self._table_values(f, fl["source"].split(" OF ")[0].split("(")[0].strip(), prog):
                                # #4736: MOVEd from an element of a VALUE table (DBB epscsmrt's
                                # CALLED-PROGRAM-NAME(1)): the table's elements, whichever the subscript picks
                                for t in tv:
                                    cands.setdefault(t.upper(), "table")
                            else:
                                others.add(fl["source"])
                    out.append(
                        {
                            "file": f.file_path,
                            "copybook": None if f is home else home.file_path,
                            "line": c.line,
                            "verb": c.verb,
                            "operand": c.operand,
                            "candidates": [
                                {"program": p, "resolves_to": self._nearest_program(p, f.file_path), "via": via}
                                for p, via in sorted(cands.items())
                            ],
                            "other_sources": sorted(others),
                        }
                    )
        return out

    def ims_calls(self) -> list:
        """Every IMS DL/I call, resolved (#3450). Each: `file`, `line`, `interface`,
        `function` (the EXEC command, or a CBLTDLI function operand's VALUE -- GU,
        ISRT, ... -- None when unresolved), `access` (read / insert / update /
        delete / control), `pcb`, `io_area`, and `segments`: per SEGMENT / SSA the
        `segment` name and its `qualification` (an EXEC WHERE, or an SSA's
        `(FIELD OP` -- the key field and operator), `command_codes` (an SSA's `*..`)
        and `ssa` (the SSA data-name)."""
        access = {
            "GU": "read", "GHU": "read", "GN": "read", "GHN": "read", "GNP": "read", "GHNP": "read",
            "ISRT": "insert", "REPL": "update", "DLET": "delete",
        }  # fmt: skip
        out = []
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for d in f.dli_calls:
                function = d.function
                if d.interface == "CALL" and d.function_operand:
                    value = self._value_text(f, d.function_operand, self._program_at(f, d.line))
                    function = value.strip() or None if value and "?" not in value else None
                segments = []
                if d.interface == "EXEC":
                    wheres = (d.where or "").split(";") if d.where else []
                    for i, seg in enumerate([x for x in (d.segments or "").split(",") if x]):
                        # A WHERE qualifies the SEGMENT before it; a path call's
                        # last WHEREs line up with its last segments.
                        offset = len([x for x in (d.segments or "").split(",") if x]) - len(wheres)
                        qual = wheres[i - offset] if 0 <= i - offset < len(wheres) else None
                        segments.append({"segment": seg, "qualification": qual, "command_codes": None, "ssa": None})
                else:
                    for ssa in [x for x in (d.ssas or "").split(",") if x]:
                        text = self._value_text(f, ssa, self._program_at(f, d.line)) or ""
                        seg = text[:8].strip() or None
                        mark = text[8:9]
                        qual = codes = None
                        if mark == "*":
                            codes = text[9 : text.find("(", 9) if "(" in text[9:] else len(text)].strip() or None
                            rest = text[text.find("(", 9) :] if "(" in text[9:] else ""
                        else:
                            rest = text[8:]
                        if rest.startswith("("):
                            qual = f"{rest[1:9].strip()} {rest[9:11].strip()}".strip() or None
                        segments.append(
                            {"segment": seg if seg and "?" not in seg else None, "qualification": qual,
                             "command_codes": codes, "ssa": ssa}
                        )  # fmt: skip
                out.append(
                    {
                        "file": f.file_path,
                        "line": d.line,
                        "interface": d.interface,
                        "function": function,
                        "access": access.get(function or "", "control" if function else None),
                        "pcb": d.pcb,
                        "io_area": d.io_area,
                        "psb": d.psb,
                        "segments": segments,
                    }
                )
        return out

    def ims_segment_access(self) -> list:
        """The program x IMS segment matrix (#3450): one entry per (file, segment)
        with its sorted `accesses` (read / insert / update / delete) and `pcbs`. A
        path call acts on its last segment and reads the parents it positions
        through; an unqualified GN / GNP with no
        segment reaches the PCB's database, which needs the PSB (not scanned)."""
        by: dict[tuple[str, str], dict] = {}
        for c in self.ims_calls():
            if c["access"] in (None, "control"):
                continue
            named = [s_ for s_ in c["segments"] if s_["segment"]]
            for i, s_ in enumerate(named):
                e = by.setdefault(
                    (c["file"], s_["segment"]),
                    {"file": c["file"], "segment": s_["segment"], "accesses": set(), "pcbs": set()},
                )
                # A path call acts on its LAST segment; the parents before it are
                # only located (read) to position there.
                e["accesses"].add(c["access"] if i == len(named) - 1 else "read")
                if c["pcb"]:
                    e["pcbs"].add(c["pcb"])
        return [dict(e, accesses=sorted(e["accesses"]), pcbs=sorted(e["pcbs"])) for _, e in sorted(by.items())]

    # ---- #3452: field-level data movement --------------------------------------
    def _storage_spans(self, ef: EngineFile) -> dict:
        """id(EngineDataItem) -> (record key, offset, bytes, one occurrence's bytes) for every item program
        `ef` can see, COPY-expanded: its own 01 / 77 records, then the records of
        the copybooks it COPYs that no own record already reached. The record key
        is (defining file, root name, owning program) -- the program (#4245) is None
        except for the own records of a source holding several programs, whose
        same-named records are different storage. A REDEFINES item takes the offset of the
        item it overlays; bytes is None when a width inside is unknown. Cached."""
        cache = self.__dict__.setdefault("_span_cache", {})
        # Keyed by the object too: a synthetic symbolic map (#3490) is rebuilt per call.
        if (ef.file_path, id(ef)) in cache:
            return cache[(ef.file_path, id(ef))][0]
        spans: dict = {}
        paths: dict = {}  # id(item) -> the names of its storage ancestors, innermost first
        # id(item) -> [(item, span, path)]: EVERY placement of the item. A copybook COPYed under
        # two records (IBM DBB EPSCMORT: `COPY EPSMTCOM.` under W-COMMUNICATION-AREA and DFHCOMMAREA) lays the
        # same item objects out twice, and `spans` / `paths` keep only the last placement (#4204).
        placed: dict = {}
        items: dict = {}  # record key -> [(offset, bytes, depth, name)]
        align = [1]  # #4266: the largest SYNC boundary seen under the group being laid out

        def walk(
            owner: EngineFile,
            it: EngineDataItem,
            key: tuple,
            offset: int,
            depth: int,
            ext: list | None,
            path: tuple,
            inherited: str | None = None,
        ):
            if it.level in (66, 88) or depth > 12:
                return 0
            times = it.occurs_max or 1
            usage = _usage_under(it, inherited)  # #4525: a group's USAGE reaches its COPYed members too
            kids = [] if _is_elementary(it, usage) else self._expanded_children(owner, it, ef, depth)
            if ext:
                kids = kids + list(ext)
            if kids:
                size: int | None = 0
                outer_align, align[0] = align[0], 1  # #4266: the largest boundary under `it`
                at: dict = {}
                region: list | None = None  # #4280: [target name, shared width] -- as record_layout
                for kid_file, kid in kids:
                    if kid_file is None:
                        size = None
                        continue
                    if kid.level in (66, 88):
                        continue
                    if kid.redefines:
                        base = at.get(kid.redefines.upper())
                        at_base = base if base is not None else offset + (size or 0)
                        wide = walk(kid_file, kid, key, at_base, depth + 1, None, (it.name, *path), usage)
                        if (
                            region is not None
                            and region[0] == kid.redefines.upper()
                            and wide is not None
                            and region[1] is not None
                            and wide > region[1]
                        ):
                            size = None if size is None else size + wide - region[1]
                            region[1] = wide
                        continue
                    if size is not None:
                        size += _slack(kid, usage, offset + size)  # #4266: SYNCHRONIZED
                    at[kid.name.upper()] = offset + (size or 0)
                    width = walk(kid_file, kid, key, offset + (size or 0), depth + 1, None, (it.name, *path), usage)
                    region = [kid.name.upper(), width]
                    size = None if size is None or width is None else size + width
                if size is not None and it.occurs_max:
                    size += -size % align[0]  # #4266: slack ends each occurrence of a table group
                align[0] = max(outer_align, align[0])
                total = None if size is None else size * times
            else:
                align[0] = max(align[0], _sync_boundary(it, usage))
                width = _elementary_bytes(it, usage)
                total = None if width is None else width * times
            # One occurrence's width rides along: a subscripted reference moves one.
            spans[id(it)] = (key, offset, total, None if total is None else total // times)
            paths[id(it)] = path
            placed.setdefault(id(it), []).append((it, spans[id(it)], path))
            items.setdefault(key, []).append((offset, total, len(path), it.name))
            return total

        if ef.language == "pli":  # #3720: PL/I structure mapping, bit offsets rounded to bytes
            for root in (r for r in ef.records if not r.redefines and r.level not in (66, 88)):
                lay, children = self._pli_mapping(root, ef)
                key = (ef.file_path, root.name, None)

                def fill(it: EngineDataItem, path: tuple, lay=lay, key=key, children=children) -> None:
                    off, bits = lay.get(id(it), (None, None)) if lay else (None, None)
                    width = None if bits is None or off is None else (off % 8 + bits + 7) // 8
                    times = it.occurs_max or 1
                    spans[id(it)] = (key, (off or 0) // 8, width, None if width is None else width // times)
                    paths[id(it)] = path
                    placed.setdefault(id(it), []).append((it, spans[id(it)], path))
                    items.setdefault(key, []).append(((off or 0) // 8, width, len(path), it.name))
                    for kid in children.get(id(it), []):
                        if kid in it.children:  # not the members a LIKE borrows: those are the base's
                            fill(kid, (it.name, *path))

                fill(root, ())
            cache[(ef.file_path, id(ef))] = (spans, ef)
            self.__dict__.setdefault("_span_paths", {})[ef.file_path] = paths
            self.__dict__.setdefault("_span_items", {})[ef.file_path] = items
            self.__dict__.setdefault("_span_placed", {})[ef.file_path] = placed
            return spans
        fd_first: dict = {}
        for root in ef.records:
            if id(root) not in spans:
                # `01 B REDEFINES A` overlays record A: same storage, same record key;
                # so do the 01 records of one FD, whose buffer they share (#3492).
                name = root.redefines or (fd_first.setdefault(root.fd_name, root.name) if root.fd_name else root.name)
                # #4245: the owning program keeps sibling programs' same-named records apart.
                walk(ef, root, (ef.file_path, name, root.program), 0, 0, None, ())
        for cb in self._copy_files(ef):
            if nfc(Path(cb.file_path).stem.upper()) in ef.replaced_members:
                continue  # #4457
            roots = [r for r in cb.records if r.level not in (66, 88)]
            for root in roots:
                if id(root) not in spans:
                    ext = self._copy_extension(ef, cb) if roots[-1:] == [root] else None
                    walk(cb, root, (cb.file_path, root.name, None), 0, 0, ext, ())
        self._renames_spans(ef, spans, paths, placed)
        cache[(ef.file_path, id(ef))] = (spans, ef)  # ef held so its id is never reused
        self.__dict__.setdefault("_span_paths", {})[ef.file_path] = paths
        self.__dict__.setdefault("_span_items", {})[ef.file_path] = items
        self.__dict__.setdefault("_span_placed", {})[ef.file_path] = placed
        return spans

    def _renames_spans(self, ef: EngineFile, spans: dict, paths: dict, placed: dict) -> None:
        """#4266: lay out each 66 RENAMES entry `ef` can see as the byte range it names -- from the first
        byte of `A` to the last of `B` (`RENAMES A THRU B`), or `A`'s own bytes (`RENAMES A`) -- in the
        record the entry ends (the 01 it follows). Each operand must name exactly one placed item of
        that record (its qualifiers matched against the storage ancestors, as `_operand_span` does);
        otherwise the entry stays unplaced. The entry answers to its own name, qualified by its record."""
        owners = [ef] + [
            cb for cb in self._copy_files(ef) if nfc(Path(cb.file_path).stem.upper()) not in ef.replaced_members
        ]
        for owner in owners:
            entries = [*owner.data_items, *owner.copied_items]
            by_ordinal = {it.ordinal: it for it in entries}
            for it in entries:
                if it.level != 66 or not it.renames:
                    continue
                root, hops = by_ordinal.get(it.parent_ordinal), 0
                while root is not None and root.parent_ordinal is not None and hops < 64:
                    root, hops = by_ordinal.get(root.parent_ordinal), hops + 1
                if root is None or id(root) not in spans:
                    continue
                key = spans[id(root)][0]
                ends = []
                for operand in it.renames.split(" THRU "):
                    parts = operand.split(" OF ")
                    hits = {
                        sp
                        for at in placed.values()
                        for x, sp, path in at
                        if x.name == parts[0]
                        and x.level not in (66, 88)
                        and sp[0] == key
                        and _in_order(parts[1:], path)
                    }
                    if len(hits) != 1:
                        break
                    ends.append(next(iter(hits)))
                else:
                    (_, start, first, _), (_, last_at, last, _) = ends[0], ends[-1]
                    width = None if first is None or last is None or last_at < start else last_at + last - start
                    span = (key, start, width, width)
                    spans[id(it)] = span
                    paths[id(it)] = (root.name,)
                    placed.setdefault(id(it), []).append((it, span, (root.name,)))

    def _name_at(self, file_path: str, span: dict) -> str | None:
        """The most specific item of program `file_path` at `span`: the deepest one
        with exactly its offset and width, else the smallest one containing it."""
        self._storage_spans(self.files[file_path])
        entries = self.__dict__["_span_items"][file_path].get(
            (span["record_file"], span["record"], span.get("program")), []
        )
        exact = [e for e in entries if e[0] == span["offset"] and e[1] == span["bytes"]]
        if exact:
            return max(exact, key=lambda e: e[2])[3]
        end = span["offset"] + (span["bytes"] or 1)
        inside = [e for e in entries if e[1] is not None and e[0] <= span["offset"] and end <= e[0] + e[1]]
        return min(inside, key=lambda e: (e[1], -e[2]))[3] if inside else None

    def _operand_span(self, ef: EngineFile, operand: str | None, program: str | None = None) -> tuple[dict | None, str]:
        """(span, status) of one data-name operand as seen from `ef`: span is
        {record, record_file, program, offset, bytes (the whole table for an OCCURS item),
        occurrence_bytes, item, item_class (_item_class, or group)}, status resolved | unresolved | ambiguous (several
        items answer to the name and its qualifiers) | system (an unresolved name
        the runtime supplies: EIB / DIB / SQLCA fields, DFH constants, special
        registers).

        #4245: `program` is the PROGRAM-ID of a multi-program source the operand is
        written in (`_program_at`); only that program's storage answers, so a sibling's
        same-named record is not a second candidate. The span's `program` names the
        program whose record holds it (None in a one-program source, and for a
        copybook record no program record of the source reached)."""
        if not operand:
            return None, "unresolved"
        parts = operand.upper().split(" OF ")
        spans = self._storage_spans(ef)

        def resolve(program: str | None) -> list:
            """(item, span) candidates of the operand in `program`'s own storage (any, without one)."""

            def visible(sp: tuple | None) -> bool:
                return sp is None or not program or sp[0][2] in (None, program)

            if len(parts) > 1:
                # Qualifiers are matched against the STORAGE ancestors, so a copybook
                # item expanded under the program's own group (`01 DFHCOMMAREA.` + `COPY
                # PAYDBCR.`) answers to that group, which its copybook never names. Every
                # placement of a same-named item is a candidate: the program's own, each
                # copybook's, a nested COPY's, and each record a copybook is COPYed under
                # (#4204: IBM DBB EPSCMORT's `EPSPCOM-ERRMSG OF W-COMMUNICATION-AREA` lives
                # in EPSMTOUT, nested in EPSMTCOM, which is COPYed under both
                # W-COMMUNICATION-AREA and DFHCOMMAREA).
                return [
                    (it, sp)
                    for at in self.__dict__["_span_placed"][ef.file_path].values()
                    for it, sp, path in at
                    if it.name == parts[0] and it.level != 88 and _in_order(parts[1:], path) and visible(sp)
                ]
            if program:
                # Every placement in the program's own storage: a copybook COPYed by several
                # programs of the source is laid out under each one's record.
                placed = self.__dict__["_span_placed"][ef.file_path]
                out: list = []
                for _, it, _ in self._find_item(ef, parts[0], None, program, exact=True):
                    at = [sp for _, sp, _ in placed.get(id(it), []) if visible(sp)]
                    out += [(it, sp) for sp in at] if at else ([] if placed.get(id(it)) else [(it, None)])
                cands = out
            else:
                cands = [(it, spans.get(id(it))) for _, it, _ in self._find_item(ef, parts[0], None)]
            # #4266: a 66 RENAMES entry `_storage_spans` placed answers to its name too.
            return cands or [
                (it, sp)
                for at in self.__dict__["_span_placed"][ef.file_path].values()
                for it, sp, _ in at
                if it.level == 66 and it.name == parts[0] and visible(sp)
            ]

        found: list = []
        for scope in self._program_scope(ef, program):  # the program, then its GLOBAL candidates
            found = resolve(scope)
            if found:
                break
        if not found:
            return None, ("system" if _SYSTEM_NAME.match(parts[0]) else "unresolved")
        hits = {sp: it for it, sp in found if sp is not None}
        if len(hits) != 1:
            return None, ("ambiguous" if len(hits) > 1 else "unresolved")
        (key, offset, size, unit), item = next(iter(hits.items()))
        span = {
            "record": key[1], "record_file": key[0], "program": key[2], "offset": offset, "bytes": size,
            "item": parts[0],
        }  # fmt: skip
        cls = _item_class(item) if _is_elementary(item) else "group"
        return dict(span, occurrence_bytes=unit, item_class=cls), "resolved"

    def data_flows(self, language: str = "cobol") -> list:
        """Every data move (#3452) with both operands resolved to storage.

        A copybook of procedure statements (`COPY CSUTLDPY.` in the PROCEDURE
        DIVISION) acts on its includer's data, so its moves are resolved once per
        including program, with `file` the program and `copybook` the member
        (None for a program's own statements; `line` is the member's line).

        One entry per source -> target pair: `file`, `copybook`, `line`, `verb`, `source`,
        `source_kind`, `target`, `corresponding`, `source_span` / `target_span`
        ({record, record_file, offset, bytes, item}, None when not an item or not
        resolved), `status` -- resolved | source_unresolved | target_unresolved |
        ambiguous | system (an operand is a runtime-supplied name) -- and `truncates`: True when a MOVE into an alphanumeric or group
        target is shorter than its item or literal source (no reference
        modification), False when it is not, None when that cannot be told (a
        numeric target, an unknown width)."""
        out = []
        includers: dict = {}
        for f in self.files.values():
            for dep in f.copy_deps:
                includers.setdefault(dep, []).append(f)
        scopes = []  # (the program whose storage resolves the names, the statement's file)
        for g in sorted(self.files.values(), key=lambda x: x.file_path):
            if g.language != language or not g.data_moves:
                continue
            if g.is_program or not includers.get(g.file_path):
                scopes.append((g, g))
            else:  # a copybook of procedure statements acts on each includer's data
                scopes.extend((h, g) for h in sorted(includers[g.file_path], key=lambda x: x.file_path))
        for f, home in sorted(scopes, key=lambda x: (x[0].file_path, x[1] is not x[0], x[1].file_path)):
            for m in home.data_moves:
                # #4245: a statement of a multi-program source reads its own program's storage.
                prog = self._program_at(f, m.line) if home is f else None
                target, t_status = self._operand_span(f, m.target, prog)
                if m.source_kind == "item":
                    source, s_status = self._operand_span(f, m.source, prog)
                elif m.source_kind == "file":  # READ / RETURN INTO: the file's FD record (#3492)
                    fd = next(
                        (r for r in f.records
                         if (r.fd_name or "").upper() == (m.source or "").upper() and r.program in (None, prog)),
                        None,
                    )  # fmt: skip
                    source, s_status = self._operand_span(f, fd.name, prog) if fd is not None else (None, "unresolved")
                else:
                    source, s_status = None, "resolved"
                status = "resolved"
                if "ambiguous" in (t_status, s_status):
                    status = "ambiguous"
                elif s_status == "unresolved":
                    status = "source_unresolved"
                elif t_status == "unresolved":
                    status = "target_unresolved"
                elif "system" in (t_status, s_status):
                    status = "system"
                truncates = None
                if (
                    m.verb == "MOVE"
                    and target
                    and target["occurrence_bytes"]
                    and not (m.source_refmod or m.target_refmod)
                ):
                    t_class = target["item_class"]
                    s_bytes = source["occurrence_bytes"] if source else (
                        len(m.source) - 2 if m.source_kind == "literal" and (m.source or "")[:1] in "'\"" else None
                    )  # fmt: skip
                    if t_class in ("X", "group") and s_bytes and not m.corresponding:
                        truncates = s_bytes > target["occurrence_bytes"]
                out.append(
                    {
                        "file": f.file_path,
                        "copybook": None if home is f else home.file_path,
                        "line": m.line,
                        "verb": m.verb,
                        "source": m.source,
                        "source_kind": m.source_kind,
                        "target": m.target,
                        "corresponding": m.corresponding,
                        "source_span": source,
                        "target_span": target,
                        "status": status,
                        "truncates": truncates,
                    }
                )
        return out

    def _lineage_endpoints(self, ef: EngineFile) -> list:
        """(span, endpoint label) pairs of program `ef`: FD records, SQL host
        variables, DL/I I/O areas, and CICS FILE / MAP / QUEUE / CONTAINER records."""
        out = []
        for root in ef.records:
            if root.fd_name:
                span, _ = self._operand_span(ef, root.name, root.program)
                if span:
                    out.append((span, f"file FD {root.fd_name}"))
        for st in ef.sql_statements:
            for hv in st.host_variables if isinstance(st.host_variables, list) else []:
                parts = hv.lstrip(":").split(":")[0].split(".")  # :GROUP.ITEM:INDICATOR
                span, _ = self._operand_span(ef, " OF ".join(reversed(parts)), self._program_at(ef, st.line))
                if span:
                    out.append((span, f"sql {st.verb} {st.table or '-'}"))
        for d in ef.dli_calls:
            if d.io_area:
                span, _ = self._operand_span(ef, d.io_area, self._program_at(ef, d.line))
                if span:
                    out.append((span, f"ims {d.function or d.function_operand} {d.segments or d.ssas or '-'}"))
        for op in ef.cics_resources:
            if op.record and op.kind in ("FILE", "MAP", "QUEUE", "CONTAINER"):
                span, _ = self._operand_span(ef, op.record, self._program_at(ef, op.line))
                if span:
                    out.append((span, f"cics {op.kind} {op.name or op.operand or '-'} {op.access}"))
        return out

    def field_lineage(
        self, file_path: str, item: str, direction: str = "forward", max_hops: int = 400, program: str | None = None
    ) -> list:
        """Where the data in `item` of program `file_path` goes (`forward`) or comes
        from (`backward`), following storage, not names (#3452).

        A MOVE of a group carries a field inside it to the same offset of the
        target, so a field moved as part of a record keeps its identity; every
        other statement (COMPUTE, STRING, arithmetic, a reference-modified MOVE)
        taints the whole target. Across programs, a CALL USING argument and its
        callee parameter, and a COMMAREA record and the callee's DFHCOMMAREA, are
        the same storage. Each hop: `file`, `record`, `record_file`, `offset`,
        `bytes`, `depth`, `via` ({kind: move|call|commarea, verb, line, file} of
        the edge that reached it; None for the start), `item` (the most specific
        data item at that storage), `endpoints` (labels of the channel endpoints
        whose storage overlaps it) and `resolved`. A move whose other operand is not
        declared in the repository (a generated BMS symbolic map, an EIB field)
        ends the trail in a hop with `resolved` False, `item` that name and no
        storage. Returns [] when `item` does not resolve. #4245: in a source holding several
        programs, `program` names the one whose `item` is meant (each hop's `program` says
        whose storage it is)."""
        ef = self.files.get(file_path)
        if ef is None:
            return []
        start, _ = self._operand_span(ef, item, program.upper() if program else None)
        if start is None:
            return []
        forward = direction == "forward"

        def overlap(a: dict, b: dict) -> bool:
            if (a["record_file"], a["record"], a.get("program")) != (b["record_file"], b["record"], b.get("program")):
                return False
            a_end = a["offset"] + (a["bytes"] or 1)
            b_end = b["offset"] + (b["bytes"] or 1)
            return a["offset"] < b_end and b["offset"] < a_end

        def carried(node: dict, whole_from: dict, to: dict) -> dict:
            """`node`'s slice of `whole_from` at the same offset inside `to`."""
            if whole_from["bytes"] is None or node["bytes"] is None:
                return dict(to)
            lo = max(node["offset"], whole_from["offset"]) - whole_from["offset"]
            hi = min(node["offset"] + node["bytes"], whole_from["offset"] + whole_from["bytes"]) - whole_from["offset"]
            if to["bytes"] is not None and lo >= to["bytes"]:
                return dict(to)
            size = hi - lo if to["bytes"] is None else min(hi, to["bytes"]) - lo
            return dict(to, offset=to["offset"] + lo, bytes=max(size, 1))

        flows: dict = {}
        for fl in self.data_flows():
            if fl["source_span"] or fl["target_span"]:
                flows.setdefault(fl["file"], []).append(fl)
        # file -> [(this side span, other file, other side span, via)]: the shared
        # storage of a CALL USING BY REFERENCE / COMMAREA, walked both ways.
        links: dict = {}
        for c in self.call_contracts():
            if c.get("status") != "paired" or not c.get("callee"):
                continue
            caller, callee = self.files.get(c["caller"]), self.files.get(c["callee"])
            if caller is None or callee is None:
                continue
            for a in c.get("args", []):
                arg, param = a.get("argument") or "", a.get("parameter") or ""
                by_ref = ":" not in arg
                a_span, _ = self._operand_span(caller, arg.split(":")[-1], self._program_at(caller, c["line"]))
                p_span, _ = self._operand_span(callee, param.split(":")[-1], _program_named(callee, c.get("target")))
                if not (a_span and p_span):
                    continue
                via = {"kind": "call", "verb": "CALL", "line": c["line"], "file": c["caller"]}
                links.setdefault(c["caller"], []).append((a_span, c["callee"], p_span, via))
                if by_ref:  # BY CONTENT / VALUE storage does not come back
                    links.setdefault(c["callee"], []).append((p_span, c["caller"], a_span, via))
        for c in self.commarea_contracts():
            if c.get("status") != "paired" or not c.get("commarea"):
                continue
            caller, callee = self.files.get(c["caller"]), self.files.get(c["callee"])
            if caller is None or callee is None:
                continue
            a_span, _ = self._operand_span(caller, c["commarea"], self._program_at(caller, c["line"]))
            p_span, _ = self._operand_span(callee, "DFHCOMMAREA", _program_named(callee, c.get("target")))
            if a_span and p_span:
                via = {"kind": "commarea", "verb": c["verb"], "line": c["line"], "file": c["caller"]}
                links.setdefault(c["caller"], []).append((a_span, c["callee"], p_span, via))
                links.setdefault(c["callee"], []).append((p_span, c["caller"], a_span, via))
        endpoints: dict = {}

        def tag(file: str, span: dict) -> list:
            if file not in endpoints:
                endpoints[file] = self._lineage_endpoints(self.files[file])
            return sorted({label for sp, label in endpoints[file] if overlap(sp, span)})

        def key(file: str, span: dict) -> tuple:
            return (file, span["record_file"], span["record"], span.get("program"), span["offset"], span["bytes"])

        start = {k: start[k] for k in ("record", "record_file", "program", "offset", "bytes", "item")}
        hops: list[dict[str, Any]] = [
            dict(start, file=file_path, depth=0, via=None, endpoints=tag(file_path, start), resolved=True)
        ]
        seen = {key(file_path, start)}
        queue = [hops[0]]
        while queue and len(hops) < max_hops:
            node = queue.pop(0)
            nxt = []
            for fl in flows.get(node["file"], []):
                src, dst = (fl["source_span"], fl["target_span"]) if forward else (fl["target_span"], fl["source_span"])
                if src is None or not overlap(src, node):
                    continue
                via = {"kind": "move", "verb": fl["verb"], "line": fl["line"], "file": node["file"]}
                if dst is None:
                    # The other operand is a name this repository does not declare (a
                    # generated symbolic map, a system field): the trail ends there.
                    name = fl["target"] if forward else fl["source"]
                    if (forward or fl["source_kind"] == "item") and (node["file"], None, name) not in seen:
                        seen.add((node["file"], None, name))
                        hops.append(
                            {"record": None, "record_file": None, "program": None, "offset": None, "bytes": None, "item": name,
                             "file": node["file"], "depth": node["depth"] + 1, "via": via, "endpoints": [],
                             "resolved": False}
                        )  # fmt: skip
                    continue
                # A MOVE of an item and the whole-record file I/O (#3492) keep a field's offset.
                exact = not fl["corresponding"] and (
                    (fl["verb"] == "MOVE" and fl["source_kind"] == "item") or fl["verb"] in _RECORD_IO_VERBS
                )
                span = carried(node, src, dst) if exact else dict(dst)
                nxt.append((node["file"], span, via))
            for this, other, that, via in links.get(node["file"], []):
                if overlap(this, node):
                    nxt.append((other, carried(node, this, that), via))
            for file, span, via in nxt:
                span = {k: span.get(k) for k in ("record", "record_file", "program", "offset", "bytes", "item")}
                k = key(file, span)
                if k in seen:
                    continue
                seen.add(k)
                span["item"] = self._name_at(file, span) or span["item"]
                hop = dict(span, file=file, depth=node["depth"] + 1, via=via, endpoints=tag(file, span), resolved=True)
                hops.append(hop)
                queue.append(hop)
        return hops

    def ims_psbs(self) -> dict:
        """PSB name -> {`file`, `pcbs`: [{`pcb`, `type`, `dbd`, `procopt`, `sensegs`
        (segment names)}]} from the PSBGEN sources (#3477)."""
        out: dict = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            gen = [g for g in f.ims_gen if g.kind in ("PCB", "SENSEG", "PSBGEN")]
            psb = next((g.name for g in gen if g.kind == "PSBGEN" and g.name), None)
            if not psb:
                continue
            pcbs = [
                {
                    "pcb": g.name,
                    "type": g.pcb_type,
                    "dbd": g.dbd_name,
                    "procopt": g.procopt,
                    "sensegs": [x.name for x in gen if x.kind == "SENSEG" and x.owner == g.name and x.name],
                }
                for g in gen
                if g.kind == "PCB"
            ]
            out[psb] = {"file": f.file_path, "pcbs": pcbs}
        return out

    def ims_databases(self) -> dict:
        """DBD name -> {`file`, `access`, `segments`: [{`segment`, `parent`, `bytes`,
        `key` (the SEQ field)}]} from the DBDGEN sources (#3477)."""
        out: dict = {}
        for f in sorted(self.files.values(), key=lambda x: x.file_path):
            for g in f.ims_gen:
                if g.kind == "DBD" and g.name:
                    out[g.name] = {"file": f.file_path, "access": g.access, "segments": []}
            for g in f.ims_gen:
                if g.kind == "SEGM" and g.owner in out and g.name:
                    key = next(
                        (x.name for x in f.ims_gen if x.kind == "FIELD" and x.parent == g.name and x.access == "SEQ"),
                        None,
                    )
                    out[g.owner]["segments"].append(
                        {"segment": g.name, "parent": g.parent, "bytes": g.bytes, "key": key}
                    )
        return out

    def ims_program_psbs(self) -> dict:
        """Program file -> the PSB names it runs under: a JCL DFSRRC00 region step
        naming its PROGRAM-ID, and each EXEC DLI SCHD PSB resolved through VALUE."""
        by_pid = self._program_index()
        out: dict[str, set] = {}
        for f in self.files.values():
            for g in f.ims_gen:
                if g.kind == "REGION" and g.program and g.psb_name and g.program in by_pid:
                    out.setdefault(by_pid[g.program], set()).add(g.psb_name)
            for d in f.dli_calls:
                if d.function == "SCHD" and d.psb:
                    value = d.psb if d.psb[:1] in "'\"" else self._value_text(f, d.psb, self._program_at(f, d.line))
                    name = (value or "").strip(" '\"").upper()
                    if name and "?" not in name:
                        out.setdefault(f.file_path, set()).add(name)
        return {k: sorted(v) for k, v in out.items()}

    def ims_access_check(self) -> list:
        """Each program x segment access (#3450) checked against the IMS definitions
        (#3477). Per entry: `file`, `segment`, `accesses`, `databases` (the DBDs
        defining the segment), `psbs` (the program's PSBs), and `pcbs` -- for each
        PSB PCB sensitive to the segment: `psb`, `pcb`, `dbd`, `procopt` and
        `denied` (accesses its PROCOPT does not allow). `status`: ok | denied (a
        sensitive PCB's PROCOPT refuses an access) | not_sensitive (no PCB of the
        program's PSBs has the segment as a SENSEG) | no_psb (none is known)."""
        letters = {"read": "G", "insert": "I", "update": "R", "delete": "D"}
        psbs, dbds, program_psbs = self.ims_psbs(), self.ims_databases(), self.ims_program_psbs()
        out = []
        for e in self.ims_segment_access():
            names = program_psbs.get(e["file"], [])
            pcbs = []
            for psb in names:
                for pcb in psbs.get(psb, {}).get("pcbs", []):
                    if e["segment"] not in pcb["sensegs"]:
                        continue
                    opt = (pcb["procopt"] or "").upper()
                    denied = [
                        a for a in e["accesses"]
                        if "A" not in opt and letters[a] not in opt and not (a == "insert" and "L" in opt)
                    ]  # fmt: skip
                    pcbs.append(
                        {"psb": psb, "pcb": pcb["pcb"], "dbd": pcb["dbd"], "procopt": pcb["procopt"], "denied": denied}
                    )
            if not names or not any(n in psbs for n in names):
                status = "no_psb"
            elif not pcbs:
                status = "not_sensitive"
            elif all(p["denied"] for p in pcbs):
                status = "denied"
            else:
                status = "ok"
            out.append(
                {
                    "file": e["file"],
                    "segment": e["segment"],
                    "accesses": e["accesses"],
                    "databases": sorted(
                        n for n, d in dbds.items() if any(s["segment"] == e["segment"] for s in d["segments"])
                    ),
                    "psbs": names,
                    "pcbs": pcbs,
                    "status": status,
                }
            )
        return out

    def lookup(self, path: Path, target_root: Path) -> EngineFile | None:
        try:
            rel = path.resolve().relative_to(target_root.resolve()).as_posix()
        except ValueError:
            return None
        return self.files.get(nfc(rel))  # #3815: an on-disk (maybe NFD) name, stored in NFC


# ---- #3355: the COMMAREA contract join -------------------------------------
# Byte widths, computed HERE from the record_data tree (the engine deliberately
# computes none -- mainframe_boundary SCOPE). IBM Enterprise COBOL storage rules:
# DISPLAY is one byte per picture position (S is an embedded sign, V/P take no
# storage); PACKED-DECIMAL/COMP-3 is digits//2 + 1; BINARY/COMP/COMP-4/COMP-5 is
# 2/4/8 bytes for 1-4/5-9/10-18 digits; COMP-1/COMP-2 are 4/8; POINTER/INDEX 4;
# N/G (national/DBCS) positions are 2 bytes. Anything else is None -- unknown,
# never guessed -- and an unknown width makes the enclosing record's width None.
_CONTRACT_VERBS = ("LINK", "XCTL", "RETURN TRANSID")
_COPY_DEPTH = 8  # nested COPY expansion bound (a copybook that COPYs itself ends here)


def _pic_runs(pic: str) -> list | None:
    """The picture string as (symbol, positions) runs (`X(3)9` -> [(X, 3), (9, 1)]), or None when a repeat
    count is malformed. #7169: never expanded to one entry per position -- `PIC X(1073741824)` (a GnuCOBOL
    caller-sized LINKAGE buffer) is one run, not 10^9 list entries. CR / DB are two positions of their first
    letter, and a repeat count after one repeats that letter; `X(0)` stays one position."""
    out: list = []
    i, text = 0, pic.upper()
    while i < len(text):
        ch = text[i]
        if ch == "(" and out:
            close = text.find(")", i)
            if close == -1 or not text[i + 1 : close].isdigit():
                return None
            try:
                count = int(text[i + 1 : close])
            except ValueError:  # a digit int() does not read (a superscript)
                return None
            sym, n = out[-1]
            out[-1] = (sym, n + max(count - 1, 0))
            i = close + 1
            continue
        if text.startswith(("CR", "DB"), i):
            out.append((ch, 2))
            i += 2
            continue
        out.append((ch, 1))
        i += 1
    return out


# #3820: the picture symbols a position can be (IBM Enterprise COBOL, plus `1`
# boolean and `U` UTF-8), CR/DB counted as two positions by _pic_runs. A
# currency position is any Unicode currency sign (`$`, `£` -- the default sign
# byte 0x5B on CP285 --, `€`, `¥`) or a symbol the program's SPECIAL-NAMES
# declares; any other character (a REPLACING tag such as `:TAG:`) makes the width
# unknown rather than guessed.
_PIC_SYMBOLS = frozenset("ABEGNPSVXZ90/,.+-*CRD1U")


def _is_currency_sign(ch: str) -> bool:
    return unicodedata.category(ch) == "Sc"


def _attach_currency(files: list) -> None:
    """#3820: give every COBOL item whose PIC uses a declared currency symbol the
    currency string it stands for. A program's own SPECIAL-NAMES win; an item in a
    copybook (which has no SPECIAL-NAMES) takes the estate's declaration for that
    symbol, or None -- width unknown -- when programs declare it differently."""
    estate: dict = {}
    for ef in files:
        for sn in ef.special_names:
            if sn.clause != "CURRENCY" or not sn.symbol or sn.value is None:
                continue
            sym = sn.symbol.upper()
            estate[sym] = sn.value if estate.get(sym, sn.value) == sn.value else None
    if not estate:
        return
    for ef in files:
        own = {
            sn.symbol.upper(): sn.value
            for sn in ef.special_names
            if sn.clause == "CURRENCY" and sn.symbol and sn.value is not None
        }
        for it in ef.data_items:
            if it.attributes is not None or not it.pic:
                continue
            used = {ch for ch in it.pic.upper() if ch in own or ch in estate}
            it.currency = {ch: own[ch] if ch in own else estate[ch] for ch in used}


# The USAGEs that make an item elementary with no PIC. Any other PIC-less item is
# a group, even with a USAGE of its own (`01 X USAGE DISPLAY.` applies to its
# children) -- and even when the engine read a stray USAGE into it.
_PICLESS_USAGES = (
    "COMP-1", "COMPUTATIONAL-1", "COMP-2", "COMPUTATIONAL-2", "POINTER", "INDEX", "PROCEDURE-POINTER",
    "FUNCTION-POINTER",
)  # fmt: skip


# Files whose class_data names are NOT programs: a CSD deck's DEFINE PROGRAM(...) entries, a
# BMS mapset, a JCL job name, a DDL table. Indexing them as declarers made the CSD deck the
# "file" of every program it defines (dynamic_call_targets) and made _program_file see two
# declarers and answer None.
_NON_PROGRAM_LANGUAGES = frozenset({"csd", "bms", "jcl", "db2_sql"})


def _declares_programs(f: "EngineFile") -> bool:
    return f.is_program and f.language not in _NON_PROGRAM_LANGUAGES


# #3498: languages a CALL / LINK can reach that the call resolver does not link to.
_CALLEE_LANGUAGES = frozenset({"hlasm", "assembly", "pli", "rexx", "c", "cpp", "java", "easytrieve"})

# #3498 / #11992: programs and copybooks IBM or the runtime supply -- never a gap
# (sourced from gitgalaxy.standards.vendor_catalog).
_SYSTEM_PROGRAM = system_program_regex()
# #4468: a symbolic map generated from BMS source (`map.bms#MAPSET`), not a file in the estate
_SYMBOLIC_MAP = re.compile(r"\.bms#[^/]*$", re.I)
_SYSTEM_COPYBOOK = system_copybook_regex()

# #3492: file I/O that moves a whole record between the FD buffer and an area.
_RECORD_IO_VERBS = frozenset({"READ", "RETURN", "WRITE", "REWRITE", "RELEASE"})

# #3452: data names the runtime supplies, never declared in the repository: the
# CICS EIB and IMS DIB fields, the SQLCA, the DFHBMSCA / DFHAID constants, and
# the COBOL special registers.
_SYSTEM_NAME = re.compile(
    r"\A(?:(?:EIB|DIB|DFH)[A-Z0-9-]*$|SQL(?:CODE|STATE|ERRM|ERRMC|ERRML|ERRD|ERRP|WARN[0-9A]?|CA|EXT)$"
    r"|(?:RETURN-CODE|SORT-RETURN|TALLY|WHEN-COMPILED|DEBUG-ITEM|XML-CODE|JSON-CODE)$)"
)


def _csd_operand(attributes: str, key: str) -> str | None:
    """`KEY(value)` out of a CSD definition's kept attribute text (case-insensitive)."""
    m = re.search(rf"(?<![A-Z0-9]){key}\(\s*([^)\s]+)\s*\)", attributes, re.I)
    return m.group(1).upper() if m else None


def _descendants(item: EngineDataItem) -> list:
    out, stack = [], list(item.children)
    while stack:
        it = stack.pop()
        out.append(it)
        stack.extend(it.children)
    return out


def _in_order(wanted: list, path: tuple) -> bool:
    """Every name of `wanted` appears in `path`, in the same (outward) order."""
    at = 0
    for name in path:
        if at < len(wanted) and name == wanted[at]:
            at += 1
    return at == len(wanted)


def _last_entry(item: EngineDataItem) -> EngineDataItem:
    """The last entry in `item`'s subtree in source order (88 / 66 conditions included: a
    COPY after an `88` is recorded on it)."""
    while item.children:
        item = item.children[-1]
    return item


def _is_elementary(item: EngineDataItem, inherited: str | None = None) -> bool:
    """Whether `item` is an elementary item: it has a PIC, or a usage that needs none (COMP-1/2,
    POINTER, INDEX) and no subordinate items. #4525: the usage may be a group's -- `inherited`, or
    stored on a nested group by the extractor -- so a usage alone does not make an item elementary:
    `01 PTRS POINTER.` + `05 P1.` + `05 P2.` is a group of two pointers."""
    if item.pic:
        return True
    if (item.usage or inherited or "").upper() not in _PICLESS_USAGES:
        return False
    return not any(c.level not in (66, 88) for c in item.children)


def _usage_under(item: EngineDataItem, inherited: str | None) -> str | None:
    """#4525: `item`'s effective USAGE -- its own, else the nearest enclosing group's (`inherited`,
    IBM Enterprise COBOL: a group's USAGE applies to every elementary item under it without one).
    The extractor already resolves this within a source; a COPY member's items only learn the
    usage of the group they are COPYed under here. PL/I attributes are not inherited this way."""
    if item.usage or item.attributes is not None or item.level in (66, 88):
        return item.usage
    return inherited


def _item_class(item: EngineDataItem, inherited: str | None = None) -> str:
    """A coarse storage class for shape comparison: X alnum, 9 zoned, P packed,
    B binary, F float, N national, A address, T bit string (PL/I); `?` when unknown.
    `inherited` is the enclosing group's USAGE (#4525), used when the item has none."""
    if item.attributes is not None:  # #3720: a PL/I item
        return pli_mapping.item_class(item.usage, item.pic, item.attributes)
    usage = (item.usage or inherited or "DISPLAY").upper()
    if usage in ("COMP-3", "COMPUTATIONAL-3", "PACKED-DECIMAL"):
        return "P"
    if usage in ("COMP", "COMPUTATIONAL", "COMP-4", "COMPUTATIONAL-4", "COMP-5", "COMPUTATIONAL-5", "BINARY"):
        return "B"
    if usage in ("COMP-1", "COMPUTATIONAL-1", "COMP-2", "COMPUTATIONAL-2"):
        return "F"
    if usage in ("POINTER", "INDEX", "PROCEDURE-POINTER", "FUNCTION-POINTER"):
        return "A"
    pic = (item.pic or "").upper()
    if not pic:
        return "?"
    if "N" in pic or "G" in pic or usage in ("DISPLAY-1", "NATIONAL"):
        return "N"
    if set(pic) & set("XA"):
        return "X"
    return "9"


# #5649: the width of USAGE POINTER under z/OS LP(32) -- the default every layout reads. A caller that lays
# storage out for another target (the det translator's GnuCOBOL x86-64: 8, oracle register C9) passes its own.
ZOS_POINTER_BYTES = 4
# #5694: under z/OS a PROCEDURE-POINTER is 8 bytes and a FUNCTION-POINTER 4 (oracle register C9). A caller that lays
# storage out for another target (`pointer_bytes`) gets both at its POINTER width, as the det translator reads them.
_CODE_POINTER_BYTES = {"PROCEDURE-POINTER": 8, "FUNCTION-POINTER": ZOS_POINTER_BYTES}


def _sync_boundary(item: EngineDataItem, usage: str | None, pointer_bytes: int | None = None) -> int:
    """#4266: the boundary a SYNCHRONIZED elementary item starts on, in bytes from the start of its record
    (which is doubleword-aligned), per IBM Enterprise COBOL's SYNCHRONIZED clause: a binary item of up to 4
    digits a halfword, of more a fullword (an 8-byte S9(10)-S9(18) one too); COMP-1, INDEX and the
    pointers a fullword (LP(32)); COMP-2 a doubleword. 1 -- no slack -- for any other item (DISPLAY,
    packed, national: SYNC is documentation there), a group, PL/I, or no SYNC at all. A POINTER's boundary
    is its width, `pointer_bytes` (#5649)."""
    if not item.sync or item.attributes is not None or not _is_elementary(item, usage):
        return 1
    u = (usage or "DISPLAY").upper()
    if u in ("COMP-2", "COMPUTATIONAL-2"):
        return 8
    if u == "POINTER":
        return pointer_bytes or ZOS_POINTER_BYTES
    if u in _CODE_POINTER_BYTES:
        return pointer_bytes or _CODE_POINTER_BYTES[u]
    if u in ("COMP-1", "COMPUTATIONAL-1", "INDEX"):
        return 4
    if item.pic and _item_class(item, usage) == "B":
        width = _elementary_bytes(item, usage)
        return 1 if width is None else 2 if width <= 2 else 4
    return 1


def _slack(item: EngineDataItem, inherited: str | None, at: int, pointer_bytes: int | None = None) -> int:
    """#4266: the slack bytes the compiler puts before `item` when it would start at record offset
    `at` (0 unless it is SYNCHRONIZED and `at` is off its boundary). `inherited` is the enclosing
    group's USAGE (#4525). Slack between the occurrences of a table is added by the callers, as IBM's
    "Slack bytes within records" rule: a table group is padded to the largest boundary under it."""
    return -at % _sync_boundary(item, _usage_under(item, inherited), pointer_bytes)


def _elementary_bytes(
    item: EngineDataItem, inherited: str | None = None, pointer_bytes: int | None = None
) -> int | None:
    """One occurrence's storage width of an elementary item, or None when unknown.
    `inherited` is the enclosing group's USAGE (#4525), used when the item has none. A POINTER is
    `pointer_bytes` wide, z/OS's 4 (ZOS_POINTER_BYTES) unless the caller lays out for another target (#5649)."""
    if item.attributes is not None:  # #3720: a PL/I item (attributes is None for COBOL)
        el = pli_mapping.element(item.usage, item.pic, item.attributes, False)
        return None if el is None else (el[0] + 7) // 8
    usage = (item.usage or inherited or "DISPLAY").upper()
    if usage == "POINTER":
        return pointer_bytes or ZOS_POINTER_BYTES
    if usage in _CODE_POINTER_BYTES:
        return pointer_bytes or _CODE_POINTER_BYTES[usage]
    if usage in ("COMP-1", "COMPUTATIONAL-1", "INDEX"):
        return 4
    if usage in ("COMP-2", "COMPUTATIONAL-2"):
        return 8
    if not item.pic:
        return None
    runs = _pic_runs(item.pic)
    if runs is None:
        return None
    symbols = {sym for sym, _ in runs}
    # #3820: a declared currency symbol stands for its whole currency string. In a
    # run of them (floating insertion) or alone (fixed insertion) the string takes
    # its length once and each further symbol one position: `UUU9.99` with 'EUR '
    # is 3 + (4 - 1) + 4 = 10 bytes.
    extra = 0
    for sym, string in item.currency.items():
        if string is None:
            return None  # the estate declares this symbol with different strings
        if sym in symbols:
            extra += len(string) - 1
    if any(p not in _PIC_SYMBOLS and p not in item.currency and not _is_currency_sign(p) for p in symbols):
        return None
    digits = sum(n for p, n in runs if p == "9")
    cls = _item_class(item, usage)
    if cls == "P":
        return digits // 2 + 1
    if cls == "B":
        if not digits or digits > 18:
            return None
        return 2 if digits <= 4 else 4 if digits <= 9 else 8
    # #3816: NATIONAL (UTF-16) and DISPLAY-1 (DBCS) take 2 bytes a position, N / G whatever the usage says
    wide = usage in ("NATIONAL", "DISPLAY-1")
    width = sum((2 if wide or p in ("N", "G") else 1) * n for p, n in runs if p not in ("S", "V", "P"))
    if width and item.sign_separate and "S" in symbols:
        width += 1  # #3694: SIGN ... SEPARATE -- the sign is a character of its own
    return (width + extra) or None


# `LIKE s` / `LIKE a.s`: the structure whose members an item copies (#3720).
_PLI_LIKE = re.compile(r"\bLIKE\s+([A-Z@#$][\w@#$]*(?:\s*\.\s*[A-Z@#$][\w@#$]*)*)", re.I)


def _own_basis(ef: "EngineFile") -> str:
    """program_interfaces' `basis` for a program's own declared COMMAREA: COBOL's LINKAGE
    DFHCOMMAREA, or (#3720) a PL/I main procedure's parameter area."""
    return "parameter" if ef.language == "pli" else "dfhcommarea"


def _layout_mismatches(caller: dict, callee: dict) -> list:
    """Length and field-shape differences between two `record_layout`s, as data.

    Nothing is claimed against a variable-length side (an OCCURS DEPENDING ON:
    the carddemo `PIC X OCCURS 1 TO 32767 DEPENDING ON EIBCALEN` idiom accepts
    any length by design). `shape` compares each elementary field's (offset,
    width, storage class) in order -- names differ legitimately between caller
    and callee -- and points at the first diverging field on each side.
    """
    if caller["variable"] or callee["variable"]:
        return []
    out = []
    if None not in (caller["bytes"], callee["bytes"]) and caller["bytes"] != callee["bytes"]:
        out.append({"kind": "length", "caller": caller["bytes"], "callee": callee["bytes"]})
    shape_a = [(x["offset"], x["bytes"], x["class"]) for x in caller["fields"]]
    shape_b = [(x["offset"], x["bytes"], x["class"]) for x in callee["fields"]]  # reason: comparing struct shapes
    if shape_a and shape_b and shape_a != shape_b:
        at = next(
            (i for i, (a, b) in enumerate(zip(shape_a, shape_b, strict=False)) if a != b),
            min(len(shape_a), len(shape_b)),
        )  # reason: length may differ
        out.append(
            {
                "kind": "shape",
                "caller": caller["fields"][at]["name"] if at < len(shape_a) else None,
                "callee": callee["fields"][at]["name"] if at < len(shape_b) else None,
            }
        )
    return out


def _coarser_view(coarse: dict, fine: dict) -> bool:
    """#3688: whether `coarse` lays the same bytes out as `fine` does, only with some runs of
    `fine`'s fields kept as one alphanumeric block (CardDemo COPAUS1C passes the 200-byte
    authorization record COPAUS2C declares field by field as one PIC X(200)). Every field of
    `coarse` is then a field of `fine`, or an X block starting and ending on `fine` boundaries."""
    if coarse["variable"] or fine["variable"] or not coarse["bytes"] or coarse["bytes"] != fine["bytes"]:
        return False
    fine_shape = {(f["offset"], f["bytes"], f["class"]) for f in fine["fields"]}
    starts = {f["offset"] for f in fine["fields"]}
    edges = starts | {f["offset"] + f["bytes"] for f in fine["fields"]} | {fine["bytes"]}
    coarse_shape = [(f["offset"], f["bytes"], f["class"]) for f in coarse["fields"]]
    if not coarse_shape or set(coarse_shape) == fine_shape:
        return False  # no fields to compare, or the same layout (not a coarser one)
    return all(c in fine_shape or (c[2] == "X" and c[0] in starts and c[0] + c[1] in edges) for c in coarse_shape)


def _operand_name(operand: str | None) -> tuple[str | None, str | None]:
    """`COMMAREA(x)`'s data-name and its qualifier: `A OF B(1)` -> ('A', 'B')."""
    if not operand:
        return None, None
    tokens = operand.replace("(", " ( ").split()
    if len(tokens) >= 3 and tokens[0] == "ADDRESS" and tokens[1] == "OF":
        tokens = tokens[2:]  # SET(ADDRESS OF LS-REC): the record is the based item
    name = tokens[0] if tokens and tokens[0][:1].isalpha() else None
    qual = None
    if len(tokens) >= 3 and tokens[1] in ("OF", "IN") and tokens[2][:1].isalpha():
        qual = tokens[2]
    return name, qual


def _declared_length(expr: str | None, record: str | None) -> tuple[int | None, str | None]:
    """The byte count a LENGTH/DATALENGTH operand states, and how it states it.

    `+100` / `100` -> (100, 'literal'); `LENGTH OF <the passed record>` ->
    (None, 'length_of_record') -- equal to the record by construction; anything
    else (a data-name, `LENGTH OF` another item) -> (None, 'expression').
    """
    if not expr:
        return None, None
    text = expr.strip().lstrip("+")
    if text.isdigit():
        return int(text), "literal"
    parts = text.split()
    if len(parts) >= 3 and parts[0] == "LENGTH" and parts[1] == "OF" and record and parts[2] == record:
        return None, "length_of_record"
    return None, "expression"


def _has_column(cur: sqlite3.Cursor, table: str, column: str) -> bool:
    """Whether `table` carries `column` (#3250: record_data.attributes), so a DB
    written before the column existed still loads, with the value as None."""
    return any(row[1] == column for row in cur.execute(f"PRAGMA table_info({table})"))


def _has_table(cur: sqlite3.Cursor, name: str) -> bool:
    """Whether this database carries `name`, so an older scan still loads.

    A master DB written before #3200 has no call_site_data / dataset_data. The
    refraction tools read whatever scan they are pointed at, so a missing table
    means "this snapshot predates the channel", not a failure.
    """
    return cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def write_graph_metrics(db_path: Path, commit_hash: str, out: Path) -> dict[str, dict]:
    """#3237: each file's place in the dependency graph -- callers (in-degree), calls
    (out-degree) and blast radius (PageRank x 1000) -- from file_data, written to `out`
    (the clean room's 04_ir_state_dumps/graph_metrics.json) so the Java generator can put
    its porting tickets in order without the DB. Since #3237 a program's callers include
    the programs that CALL / LINK / XCTL it and the JCL steps that EXEC it."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT file_path, popularity, internal_dependency_links, normalized_blast_radius "
            "FROM file_data WHERE commit_hash = ? ORDER BY file_path",
            (commit_hash,),
        ).fetchall()
    finally:
        conn.close()
    metrics = {
        str(f).replace("\\", "/"): {
            "callers": int(c or 0),
            "calls": int(o or 0),
            "blast_radius": round(float(b or 0), 3),
        }
        for f, c, o, b in rows
    }
    out.write_text(json.dumps(metrics, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return metrics


def load_galaxy_ir(db_path: Path, repo_name: str | None = None) -> GalaxyIR:
    """Loads the latest snapshot of one repo from a master DB, opened read-only."""
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"No galaxy master DB at {db_path}")

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        # Same baseline rule as state_rehydrator: newest by commit_date. A master
        # DB normally holds one forward lineage; a multi-repo DB needs repo_name.
        if repo_name is None:
            names = [r[0] for r in cur.execute("SELECT DISTINCT repo_name FROM repo_data")]
            if len(names) != 1:
                raise ValueError(f"{db_path} holds {len(names)} repos; pass repo_name explicitly: {names}")
            repo_name = names[0]
        row = cur.execute(
            "SELECT commit_hash FROM repo_data WHERE repo_name = ? ORDER BY commit_date DESC LIMIT 1",
            (repo_name,),
        ).fetchone()
        if row is None:
            raise ValueError(f"No snapshot for repo '{repo_name}' in {db_path}")
        commit_hash = row[0]

        signal_sql = ", ".join(f"COALESCE({c}, 0)" for c in SIGNAL_COLUMNS)
        files: dict[str, EngineFile] = {}
        by_id: dict[int, EngineFile] = {}
        for rec in cur.execute(
            f"SELECT id, file_path, language, COALESCE(total_loc, 0), {signal_sql} "  # noqa: S608 -- columns are the SIGNAL_COLUMNS constant; values are bound
            "FROM file_data WHERE repo_name = ? AND commit_hash = ?",
            (repo_name, commit_hash),
        ):
            ef = EngineFile(
                # The engine records OS-native separators (backslashes on
                # Windows); key everything by POSIX form so lookup() and
                # `target / file_path` agree on every platform.
                file_path=(rec[1] or "").replace("\\", "/"),
                language=rec[2] or "",
                total_loc=int(rec[3]),
                signals={c: int(v) for c, v in zip(SIGNAL_COLUMNS, rec[4:], strict=False)},  # reason: length may differ
            )
            files[ef.file_path] = ef
            by_id[rec[0]] = ef

        if not by_id:
            return GalaxyIR(db_path, repo_name, commit_hash, files)

        # class_data/function_data carry no snapshot key of their own; they hang
        # off file_data ids, which were filtered to this snapshot above.
        for file_id, class_name in cur.execute("SELECT file_id, class_name FROM class_data ORDER BY id"):
            if file_id in by_id and class_name:
                by_id[file_id].program_ids.append(class_name)

        # #7170: a COBOL main line is a function_data row (def_shape 'main_line'), not a
        # paragraph or section, so it stays out of the unit inventory; NULL on a pre-#3757 DB.
        not_main = (
            "WHERE COALESCE(def_shape, '') != 'main_line' " if _has_column(cur, "function_data", "def_shape") else ""
        )
        for file_id, name, start, loc, status in cur.execute(
            "SELECT file_id, func_name, start_line, loc, usage_status FROM function_data "  # noqa: S608 -- literals only
            f"{not_main}ORDER BY file_id, start_line"
        ):
            if file_id in by_id:
                by_id[file_id].units.append(EngineUnit(name or "", int(start or 0), int(loc or 0), int(status or 0)))

        # #3200: edge_kind is load-bearing now. edge_data carries 'call' and
        # 'exec' rows alongside the 'import' ones, and copy_deps means COPY /
        # EXEC SQL INCLUDE only -- without this filter a CICS LINK would read as
        # a copybook dependency.
        # #4265: `copy_libraries` is NULL on a DB written before the column existed.
        libs_col = "copy_libraries" if _has_column(cur, "edge_data", "copy_libraries") else "NULL"
        for src, dst, libs in cur.execute(
            f"SELECT src_file_id, dst_file_id, {libs_col} FROM edge_data "  # noqa: S608 -- one of two literals
            "WHERE repo_name = ? AND commit_hash = ? AND COALESCE(edge_kind, 'import') = 'import'",
            (repo_name, commit_hash),
        ):
            if src in by_id and dst in by_id:
                by_id[src].copy_deps.append(by_id[dst].file_path)
                if libs:
                    by_id[src].copy_dep_libraries[by_id[dst].file_path] = json.loads(libs)
        for ef in files.values():
            ef.copy_deps.sort()
        source_pages: dict[str, str] = {}
        if _has_column(cur, "file_data", "source_decode"):  # #3909: NULL / absent on a pre-#3813 DB
            for path, codec in cur.execute(
                "SELECT file_path, source_encoding FROM file_data "
                "WHERE repo_name = ? AND commit_hash = ? AND source_decode = 'declared'",
                (repo_name, commit_hash),
            ):
                if path and codec:
                    source_pages[path.replace("\\", "/")] = codec
        if _has_column(cur, "file_data", "raw_imports"):
            for file_id, raw in cur.execute(
                "SELECT id, raw_imports FROM file_data WHERE repo_name = ? AND commit_hash = ? AND language = 'pli'",
                (repo_name, commit_hash),
            ):
                try:
                    names = json.loads(raw) if raw else []
                except ValueError:
                    names = []
                if file_id in by_id and isinstance(names, list):
                    by_id[file_id].includes = sorted({str(n).upper() for n in names if n})

        # #3200: the call sites, resolved and unresolved alike. A pre-#3200
        # database has no such table, so a missing table is "no data", never an
        # error -- the refraction tools must keep reading an older scan.
        if _has_table(cur, "call_site_data"):
            # #3355: the COMMAREA contract operands are NULL on a DB written before them.
            commarea_cols = (
                "commarea, commarea_length, commarea_datalength"
                if _has_column(cur, "call_site_data", "commarea")
                else "NULL, NULL, NULL"
            )
            # #3454: the USING list is NULL on a DB written before it.
            using_col = "using_args" if _has_column(cur, "call_site_data", "using_args") else "NULL"
            # #3494: SYSID likewise.
            sysid_col = "sysid" if _has_column(cur, "call_site_data", "sysid") else "NULL"
            for (
                file_id,
                verb,
                form,
                operand,
                target,
                dst_id,
                line,
                commarea,
                c_len,
                c_dlen,
                using,
                sysid,
            ) in cur.execute(
                "SELECT src_file_id, verb, form, operand, target, dst_file_id, line_number, "  # noqa: S608 -- commarea_cols / using_col / sysid_col are fixed literals; values are bound
                f"{commarea_cols}, {using_col}, {sysid_col} FROM call_site_data WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY src_file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if file_id not in by_id:
                    continue
                resolved = by_id[dst_id].file_path if dst_id in by_id else None
                by_id[file_id].calls.append(
                    EngineCall(
                        verb or "",
                        form or "",
                        operand,
                        target,
                        resolved,
                        int(line or 0),
                        commarea,
                        c_len,
                        c_dlen,
                        using,
                        sysid,
                    )
                )

        # #3201: the dataset boundary, both the COBOL and the JCL half.
        if _has_table(cur, "dataset_data"):
            # #3345: the resolved-DSN pair is NULL on a DB written before it existed.
            resolved_cols = (
                "dsn_resolved, dsn_resolution" if _has_column(cur, "dataset_data", "dsn_resolution") else "NULL, NULL"
            )
            # #3348: open_sites likewise.
            opens_col = "open_sites" if _has_column(cur, "dataset_data", "open_sites") else "NULL"
            for (
                file_id,
                step,
                internal,
                assign,
                dd,
                modes,
                dsn,
                line,
                dsn_resolved,
                dsn_resolution,
                opens,
            ) in cur.execute(
                "SELECT file_id, step_name, internal_name, assign_name, dd_name, access_modes, dsn, line_number, "  # noqa: S608 -- resolved_cols / opens_col are literals; values are bound
                f"{resolved_cols}, {opens_col} FROM dataset_data WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if file_id not in by_id:
                    continue
                by_id[file_id].datasets.append(
                    EngineDataset(
                        step,
                        internal,
                        assign,
                        dd or "",
                        (modes or "").split(",") if modes else [],
                        dsn,
                        int(line or 0),
                        dsn_resolved,
                        dsn_resolution,
                        [(m, int(n)) for m, n in json.loads(opens)] if opens is not None else None,
                    )
                )

        # #3246: the DATA DIVISION item tree + FD record layouts. A pre-#3246
        # database has no such table, so a missing table is "no records", never
        # an error -- the same back-compat rule as call_site_data/dataset_data.
        # Rows arrive in source order (ORDER BY ordinal); the tree is rethreaded
        # from parent_ordinal, which the extractor computed with a level stack.
        if _has_table(cur, "record_data"):
            for ef in by_id.values():
                ef.records_read = True
            # #3250: `attributes` is NULL on a DB written before the column existed.
            attributes_col = "attributes" if _has_column(cur, "record_data", "attributes") else "NULL"
            # #3355: `copy_members` likewise.
            copy_col = "copy_members" if _has_column(cur, "record_data", "copy_members") else "NULL"
            # #3694: `sign_separate` likewise (an older DB sizes every sign as embedded).
            sign_col = "sign_separate" if _has_column(cur, "record_data", "sign_separate") else "NULL"
            # #4265: `copy_libraries` likewise.
            lib_col = "copy_libraries" if _has_column(cur, "record_data", "copy_libraries") else "NULL"
            repl_col = "copy_replacing" if _has_column(cur, "record_data", "copy_replacing") else "NULL"
            # #4266: SYNC / JUSTIFIED / BLANK WHEN ZERO / RENAMES likewise (an older DB lays out no slack bytes).
            layout_cols = ", ".join(
                c if _has_column(cur, "record_data", c) else "NULL"
                for c in ("sync", "justified", "blank_when_zero", "renames")
            )
            for (
                file_id,
                ordinal,
                parent,
                level,
                name,
                section,
                fd,
                pic,
                usage,
                omin,
                omax,
                dep,
                redef,
                val,
                line,
                attrs,
                copies,
                sign_sep,
                copy_libs,
                copy_repl,
                sync,
                justified,
                blank_zero,
                renames,
            ) in cur.execute(
                "SELECT file_id, ordinal, parent_ordinal, level_number, item_name, section, fd_name, pic, "  # noqa: S608 -- attributes_col is one of two literals; values are bound
                "usage, occurs_min, occurs_max, occurs_depending_on, redefines, value_literal, line_number, "
                f"{attributes_col}, {copy_col}, {sign_col}, {lib_col}, {repl_col}, {layout_cols} FROM record_data "
                "WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY file_id, ordinal",
                (repo_name, commit_hash),
            ):
                if file_id not in by_id:
                    continue
                by_id[file_id].data_items.append(
                    EngineDataItem(
                        ordinal=int(ordinal or 0),
                        parent_ordinal=parent,
                        level=int(level or 0),
                        name=name or "",
                        section=section,
                        fd_name=fd,
                        pic=pic,
                        usage=usage,
                        occurs_min=omin,
                        occurs_max=omax,
                        occurs_depending_on=dep,
                        redefines=redef,
                        value=val,
                        line=int(line or 0),
                        attributes=attrs,
                        copy_members=copies,
                        sign_separate=bool(sign_sep),
                        sign_leading=sign_sep == 2,
                        copy_libraries=copy_libs,
                        copy_replacing=copy_repl,
                        sync=sync or None,
                        justified=bool(justified),
                        blank_when_zero=bool(blank_zero),
                        renames=renames or None,
                    )
                )
            # Thread children onto parents and collect the roots. `data_items` is
            # ordered by ordinal, so a parent is always seen before its children.
            for ef in files.values():
                if not ef.data_items:
                    continue
                by_ordinal = {item.ordinal: item for item in ef.data_items}
                for item in ef.data_items:
                    if item.parent_ordinal is not None and item.parent_ordinal in by_ordinal:
                        by_ordinal[item.parent_ordinal].children.append(item)
                    else:
                        ef.records.append(item)
                # #4265: a copybook written for COPY ... REPLACING (`05 :TAG:-ID`) is a template: its
                # tagged entries are not data-names until a COPY replaces the tag, so they are kept
                # apart (`template_records`) and only expanded through a REPLACING. A program is never
                # a template: its tagged entries await its own REPLACE statement (cobol-check REPLAC.CBL),
                # and its other entries stay the data-names its procedure code moves.
                if (
                    ef.language == "cobol"
                    and not ef.is_program
                    and any(_PSEUDO_TAG.search(it.name) for it in ef.data_items)
                ):
                    ef.template_records, ef.records, ef.data_items = ef.records, [], []

        # #3211-followup: the CICS transaction map. Hangs off the DEFINING deck's
        # file (the .csd/JCL), with dst_file_id resolved to the program's file.
        # A pre-#3211-followup database has no such table, so a missing table is
        # "no data", never an error.
        if _has_table(cur, "transaction_data"):
            for file_id, transid, program, group_name, profile, dst_id, line in cur.execute(
                "SELECT file_id, transid, program, group_name, profile, dst_file_id, line_number "
                "FROM transaction_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if file_id not in by_id:
                    continue
                resolved = by_id[dst_id].file_path if dst_id in by_id else None
                by_id[file_id].transactions.append(
                    EngineTransaction(transid or "", program, group_name, profile, resolved, int(line or 0))
                )

        # #3344: DB2 DECLARE TABLE / DCLGEN schemas. A pre-#3344 database has no
        # such table, so a missing table is "no data", never an error. Rows are
        # grouped back into tables by (table_line, table_name) -- the same name
        # declared twice in one file stays two declarations.
        if _has_table(cur, "sql_table_data"):
            for file_id, tname, tline, colno, cname, stype, length, scale, nullable, attrs, line in cur.execute(
                "SELECT file_id, table_name, table_line, colno, column_name, sql_type, length, scale, nullable, "
                "attributes, line_number FROM sql_table_data WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY file_id, table_line, colno, id",
                (repo_name, commit_hash),
            ):
                if file_id not in by_id:
                    continue
                tables = by_id[file_id].sql_tables
                if not tables or tables[-1].name != (tname or "") or tables[-1].line != int(tline or 0):
                    tables.append(EngineSqlTable(tname or "", int(tline or 0)))
                tables[-1].columns.append(
                    EngineSqlColumn(
                        int(colno or 0),
                        cname or "",
                        stype or "",
                        length,
                        scale,
                        bool(nullable),
                        attrs,
                        int(line or 0),
                    )
                )
        # #3446: embedded SQL statements. A pre-#3446 database has no such table,
        # so a missing table is "no data", never an error.
        if _has_table(cur, "sql_statement_data"):
            text_col = "statement_text" if _has_column(cur, "sql_statement_data", "statement_text") else "NULL"
            for file_id, ordinal, verb, tname, access, cursor_name, host, line, statement in cur.execute(
                "SELECT file_id, stmt_ordinal, verb, table_name, access, cursor_name, host_variables, line_number, "  # noqa: S608 -- text_col is one of two literals
                f"{text_col} FROM sql_statement_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if file_id in by_id:
                    by_id[file_id].sql_statements.append(
                        EngineSqlStatement(
                            int(ordinal or 0),
                            verb or "",
                            tname,
                            access,
                            cursor_name,
                            [h for h in (host or "").split(",") if h],
                            int(line or 0),
                            statement,
                        )
                    )
        # #3347: BMS screen-field layouts. A pre-#3347 database has no such table,
        # so a missing table is "no screen fields", never an error.
        if _has_table(cur, "screen_field_data"):
            for row in cur.execute(
                "SELECT file_id, kind, ordinal, parent_ordinal, field_name, pos_line, pos_column, length, attrb, "
                "picin, picout, initial_value, occurs, attributes, line_number "
                "FROM screen_field_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, ordinal",
                (repo_name, commit_hash),
            ):
                if row[0] not in by_id:
                    continue
                by_id[row[0]].screen_fields.append(
                    EngineScreenField(
                        kind=row[1] or "",
                        ordinal=int(row[2] or 0),
                        parent_ordinal=row[3],
                        name=row[4],
                        pos_line=row[5],
                        pos_column=row[6],
                        length=row[7],
                        attrb=row[8],
                        picin=row[9],
                        picout=row[10],
                        initial=row[11],
                        occurs=row[12],
                        attributes=row[13],
                        line=int(row[14] or 0),
                    )
                )
        # #3356: CSD resource definitions. A pre-#3356 database has no such table,
        # so a missing table is "no data", never an error.
        if _has_table(cur, "csd_resource_data"):
            for row in cur.execute(
                "SELECT file_id, resource_type, resource_name, group_name, dsname, ddname, record_format, "
                "key_length, record_size, queue_type, plan, db2_entry, transid, program, attributes, line_number, "
                + ("source, macro_table " if _has_column(cur, "csd_resource_data", "source") else "NULL, NULL ")
                + "FROM csd_resource_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] not in by_id:
                    continue
                by_id[row[0]].csd_resources.append(
                    EngineCsdResource(
                        resource_type=row[1] or "",
                        name=row[2] or "",
                        group=row[3],
                        dsname=row[4],
                        ddname=row[5],
                        record_format=row[6],
                        key_length=row[7],
                        record_size=row[8],
                        queue_type=row[9],
                        plan=row[10],
                        db2_entry=row[11],
                        transid=row[12],
                        program=row[13],
                        attributes=row[14],
                        line=int(row[15] or 0),
                        source=row[16] or "CSD",
                        macro_table=row[17],
                    )
                )
        # #3351-#3354: CICS resource operations. A pre-channel database has no such
        # table, so a missing table is "no CICS resources", never an error.
        if _has_table(cur, "cics_resource_data"):
            cell_col = "record_cell" if _has_column(cur, "cics_resource_data", "record_cell") else "NULL"
            for row in cur.execute(
                "SELECT file_id, verb, resource_kind, access, name_operand, resource_name, name_resolution, "  # noqa: S608 -- cell_col is one of two literals
                f"name_candidates, qualifier_operand, qualifier, record_clause, record_name, attributes, line_number, {cell_col} "
                "FROM cics_resource_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] not in by_id:
                    continue
                by_id[row[0]].cics_resources.append(
                    EngineCicsResource(
                        verb=row[1] or "",
                        kind=row[2] or "",
                        access=row[3] or "",
                        operand=row[4],
                        name=row[5],
                        resolution=row[6],
                        candidates=row[7],
                        qualifier_operand=row[8],
                        qualifier=row[9],
                        record_clause=row[10],
                        record=row[11],
                        attributes=row[12],
                        line=int(row[13] or 0),
                        record_cell=row[14],
                    )
                )
        # #3496: web-services assistant steps. A pre-#3496 database has none.
        if _has_table(cur, "web_service_data"):
            for row in cur.execute(
                "SELECT file_id, assistant, direction, program, uri, request, response, interface, container, binding, document, transaction_id, line_number FROM web_service_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    fields = dict(zip(_WEB_FIELDS, row[1:-1], strict=False))  # reason: length may differ
                    by_id[row[0]].web_services.append(EngineWebService(**fields, line=int(row[-1] or 0)))
        # #4457: section-level COPY ... REPLACING statements. A pre-#4457 database has none.
        if _has_table(cur, "copy_statement_data"):
            for row in cur.execute(
                "SELECT file_id, member, library, replacing, section, fd_name, after_ordinal, line_number "
                "FROM copy_statement_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id and row[1]:
                    try:
                        pairs = json.loads(row[3]) if row[3] else []
                    except ValueError:
                        pairs = []
                    by_id[row[0]].copy_statements.append(
                        EngineCopyStatement(row[1], row[2] or None, pairs, row[4], row[5], row[6], int(row[7] or 0))
                    )
        # #3820: SPECIAL-NAMES currency strings / decimal point. A pre-#3820 database has none.
        if _has_table(cur, "special_names_data"):
            for row in cur.execute(
                "SELECT file_id, clause, value, symbol, line_number FROM special_names_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].special_names.append(
                        EngineSpecialName(clause=row[1] or "", value=row[2], symbol=row[3], line=int(row[4] or 0))
                    )
            _attach_currency(list(by_id.values()))
        # #3828: CBL / PROCESS compiler options. A pre-#3828 database has none.
        if _has_table(cur, "compiler_options_data"):
            for row in cur.execute(
                "SELECT file_id, option, value, written, line_number FROM compiler_options_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].compiler_options.append(
                        EngineCompilerOption(option=row[1] or "", value=row[2], written=row[3] or "",
                                             line=int(row[4] or 0))
                    )  # fmt: skip
        # #11519: scarcity bounds (pools, queues, timeouts, retries, iterations, intervals).
        if _has_table(cur, "scarcity_bound_data"):
            for row in cur.execute(
                "SELECT file_id, bound_kind, construct, literal, unit, symbolic, line_number "
                "FROM scarcity_bound_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].scarcity_bounds.append(
                        EngineScarcityBound(
                            bound_kind=row[1] or "",
                            construct=row[2] or "",
                            literal=row[3] or "",
                            unit=row[4],
                            symbolic=bool(row[5]),
                            line=int(row[6] or 0),
                        )
                    )
        # #11521: language-neutral temporal verbs (CICS/JCL mapped + Go extracted).
        if _has_table(cur, "temporal_verb_data"):
            for row in cur.execute(
                "SELECT file_id, verb, source_verb, target, token, timing, detail, line_number "
                "FROM temporal_verb_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].temporal_verbs.append(
                        EngineTemporalVerb(
                            verb=row[1] or "",
                            source_verb=row[2] or "",
                            target=row[3],
                            token=row[4],
                            timing=row[5],
                            detail=row[6],
                            line=int(row[7] or 0),
                        )
                    )
        # #11520: guest-or-host dispatch role evidence sites. A pre-#11520 database has none.
        if _has_table(cur, "wait_site_data"):
            for row in cur.execute(
                "SELECT file_id, wait_kind, construct, limit_source, line_number "
                "FROM wait_site_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].wait_sites.append(
                        EngineWaitSite(row[1] or "", row[2] or "", row[3] or "", int(row[4] or 0))
                    )

        if _has_table(cur, "dispatch_role_data"):
            for row in cur.execute(
                "SELECT file_id, role, kind, construct, runtime, line_number FROM dispatch_role_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].dispatch_role_sites.append(
                        EngineDispatchRoleSite(
                            role=row[1] or "",
                            kind=row[2] or "",
                            construct=row[3] or "",
                            runtime=row[4],
                            line=int(row[5] or 0),
                        )
                    )
        # #3452: field-level data movement. A pre-#3452 database has none.
        if _has_table(cur, "data_move_data"):
            texts = (
                "source_refmod_text, target_refmod_text"
                if _has_column(cur, "data_move_data", "source_refmod_text")
                else "NULL, NULL"
            )
            for row in cur.execute(
                "SELECT file_id, verb, source, source_kind, target, corresponding, source_refmod, target_refmod, "  # noqa: S608 -- texts is one of two literals
                f"line_number, {texts} FROM data_move_data WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY file_id, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].data_moves.append(
                        EngineDataMove(
                            verb=row[1] or "",
                            source=row[2],
                            source_kind=row[3],
                            target=row[4] or "",
                            corresponding=bool(row[5]),
                            source_refmod=bool(row[6]),
                            target_refmod=bool(row[7]),
                            line=int(row[8] or 0),
                            source_refmod_text=row[9],
                            target_refmod_text=row[10],
                        )
                    )
        # #3477: IMS PSB / DBD macros and region steps. A pre-#3477 database has none.
        if _has_table(cur, "ims_gen_data"):
            for row in cur.execute(
                "SELECT file_id, kind, name, parent, owner, dbd_name, procopt, pcb_type, access, bytes, start_pos, "
                "psb_name, program, attributes, line_number FROM ims_gen_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].ims_gen.append(
                        EngineImsGen(
                            kind=row[1] or "",
                            name=row[2],
                            parent=row[3],
                            owner=row[4],
                            dbd_name=row[5],
                            procopt=row[6],
                            pcb_type=row[7],
                            access=row[8],
                            bytes=int(row[9]) if row[9] is not None else None,
                            start=int(row[10]) if row[10] is not None else None,
                            psb_name=row[11],
                            program=row[12],
                            attributes=row[13],
                            line=int(row[14] or 0),
                        )
                    )
        # #3450: IMS DL/I calls. A pre-#3450 database has none.
        if _has_table(cur, "dli_call_data"):
            for row in cur.execute(
                "SELECT file_id, interface, function, function_operand, pcb, io_area, segments, ssas, where_text, psb, "
                "line_number FROM dli_call_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].dli_calls.append(
                        EngineDliCall(
                            interface=row[1] or "",
                            function=row[2],
                            function_operand=row[3],
                            pcb=row[4],
                            io_area=row[5],
                            segments=row[6],
                            ssas=row[7],
                            where=row[8],
                            psb=row[9],
                            line=int(row[10] or 0),
                        )
                    )
        # #3454: program entry points. A pre-#3454 database has none.
        if _has_table(cur, "entry_point_data"):
            for file_id, kind, name, params, line in cur.execute(
                "SELECT file_id, kind, entry_name, params, line_number FROM entry_point_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if file_id in by_id:
                    by_id[file_id].entry_points.append(EngineEntryPoint(kind or "", name, params, int(line or 0)))
        # #3451: JCL job flow. A pre-#3451 database has none.
        if _has_table(cur, "job_flow_data"):
            normal_col = "disp_normal" if _has_column(cur, "job_flow_data", "disp_normal") else "NULL"  # #3622
            end_cols = (
                (  # #4891
                    "disp_abnormal, gdgbias" if _has_column(cur, "job_flow_data", "disp_abnormal") else "NULL, NULL"
                )
                + (
                    ", restart, rd, restart_checkid"
                    if _has_column(cur, "job_flow_data", "restart")
                    else ", NULL, NULL, NULL"
                )
                + (", typrun" if _has_column(cur, "job_flow_data", "typrun") else ", NULL")
                + (", chkpt" if _has_column(cur, "job_flow_data", "chkpt") else ", NULL")
            )
            runner_cols = (  # #3710
                "runs, runs_via, systsin_member" if _has_column(cur, "job_flow_data", "runs") else "NULL, NULL, NULL"
            )
            parm_col = "parm" if _has_column(cur, "job_flow_data", "parm") else "NULL"  # #3624
            instream_col = "instream" if _has_column(cur, "job_flow_data", "instream") else "NULL"  # #4268
            dcb_cols = "lrecl, recfm" if _has_column(cur, "job_flow_data", "lrecl") else "NULL, NULL"  # #4268
            chain_col = "if_chain" if _has_column(cur, "job_flow_data", "if_chain") else "NULL"  # #8886
            symbols_col = "symbols" if _has_column(cur, "job_flow_data", "symbols") else "NULL"  # #4891
            out_cols = (  # #4891
                ("sysout" if _has_column(cur, "job_flow_data", "sysout") else "NULL")
                + ", "
                + ("output_refs" if _has_column(cur, "job_flow_data", "output_refs") else "NULL")
            )
            over_cols = (  # #7065
                "parm_overrides, cond_overrides"
                if _has_column(cur, "job_flow_data", "parm_overrides")
                else "NULL, NULL"
            )
            for row in cur.execute(
                "SELECT file_id, kind, job_name, step_ordinal, step_name, program, proc_name, cond, if_cond, in_proc, "  # noqa: S608 -- normal_col / runner_cols are literals
                f"dd_name, dsn, disp, generation, line_number, {normal_col}, {runner_cols}, {parm_col}, {instream_col}, {dcb_cols}, {chain_col}, {over_cols}, {out_cols}, {symbols_col}, {end_cols} FROM job_flow_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].job_flow.append(
                        EngineJobFlow(
                            kind=row[1] or "",
                            name=row[2],
                            step_ordinal=int(row[3]) if row[3] is not None else None,
                            step_name=row[4],
                            program=row[5],
                            proc=row[6],
                            cond=row[7],
                            if_cond=row[8],
                            in_proc=row[9],
                            dd_name=row[10],
                            dsn=row[11],
                            disp=row[12],
                            generation=row[13],
                            line=int(row[14] or 0),
                            disp_normal=row[15],
                            runs=row[16],
                            runs_via=row[17],
                            systsin_member=row[18],
                            parm=row[19],
                            instream=row[20],
                            lrecl=int(row[21]) if row[21] else None,
                            recfm=row[22],
                            if_chain=json.loads(row[23]) if row[23] else None,
                            parm_overrides=json.loads(row[24]) if row[24] else None,
                            cond_overrides=json.loads(row[25]) if row[25] else None,
                            sysout=row[26],
                            output_refs=json.loads(row[27]) if row[27] else None,
                            symbols=json.loads(row[28]) if row[28] else None,
                            disp_abnormal=row[29],
                            gdgbias=row[30],
                            restart=row[31],
                            rd=row[32],
                            restart_checkid=row[33],
                            typrun=row[34],
                            chkpt=row[35],
                        )
                    )
        # #3455: file definitions. A pre-#3455 database has neither table.
        if _has_table(cur, "file_control_data"):
            rerun_col = "rerun" if _has_column(cur, "file_control_data", "rerun") else "NULL"
            fdc_col = "fd_clauses" if _has_column(cur, "file_control_data", "fd_clauses") else "NULL"
            for row in cur.execute(
                "SELECT file_id, select_name, assign_name, organization, access_mode, record_key, alternate_keys, "  # noqa: S608 -- rerun_col / fdc_col are one of two literals; values are bound
                f"relative_key, file_status, fd_copies, line_number, {rerun_col}, {fdc_col} FROM file_control_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    alternates = [
                        (a[:-4], True) if a.endswith("+DUP") else (a, False) for a in (row[6] or "").split(",") if a
                    ]
                    by_id[row[0]].file_control.append(
                        EngineFileControl(
                            select_name=row[1] or "",
                            assign=row[2],
                            organization=row[3],
                            access_mode=row[4],
                            record_key=row[5],
                            alternate_keys=alternates,
                            relative_key=row[7],
                            file_status=row[8],
                            fd_copies=[c for c in (row[9] or "").split(",") if c],
                            line=int(row[10] or 0),
                            rerun=json.loads(row[11]) if row[11] else None,
                            fd_clauses=json.loads(row[12]) if row[12] else None,
                        )
                    )
        if _has_table(cur, "vsam_define_data"):
            for row in cur.execute(
                "SELECT file_id, kind, cluster_name, organization, key_length, key_offset, record_avg, record_max, "
                "related, unique_key, upgrade, step_name, line_number FROM vsam_define_data "
                "WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:

                    def _int(v):
                        return int(v) if v is not None else None

                    by_id[row[0]].vsam_defines.append(
                        EngineVsamDefine(
                            kind=row[1] or "",
                            name=row[2],
                            organization=row[3],
                            key_length=_int(row[4]),
                            key_offset=_int(row[5]),
                            record_avg=_int(row[6]),
                            record_max=_int(row[7]),
                            related=row[8],
                            unique_key=row[9],
                            upgrade=row[10],
                            step=row[11],
                            line=int(row[12] or 0),
                        )
                    )
        # #3453: units of work and error handling. A pre-#3453 database has none.
        if _has_table(cur, "uow_handler_data"):
            for row in cur.execute(
                "SELECT file_id, kind, source, verb, condition_name, target, target_kind, resp_var, attributes, "
                "line_number FROM uow_handler_data WHERE repo_name = ? AND commit_hash = ? "
                "ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].uow_handlers.append(
                        EngineUowHandler(
                            kind=row[1] or "",
                            source=row[2] or "",
                            verb=row[3] or "",
                            condition=row[4],
                            target=row[5],
                            target_kind=row[6],
                            resp_var=row[7],
                            attributes=row[8],
                            line=int(row[9] or 0),
                        )
                    )
        # #3447: IBM MQ calls. A pre-#3447 database has none.
        if _has_table(cur, "mq_call_data"):
            for row in cur.execute(
                "SELECT file_id, verb, direction, queue_operand, queue_name, queue_resolution, queue_candidates, "
                "handle, open_line, options, line_number "
                "FROM mq_call_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] in by_id:
                    by_id[row[0]].mq_calls.append(
                        EngineMqCall(
                            verb=row[1] or "",
                            direction=row[2],
                            operand=row[3],
                            queue=row[4],
                            resolution=row[5],
                            candidates=row[6],
                            handle=row[7],
                            open_line=int(row[8]) if row[8] is not None else None,
                            options=row[9],
                            line=int(row[10] or 0),
                        )
                    )
        # #3448: job-submission evidence. A pre-#3448 database has none.
        if _has_table(cur, "job_submit_data"):
            for file_id, kind, step, name, tkind, target, line in cur.execute(
                "SELECT file_id, kind, step_name, submit_name, target_kind, target, line_number "
                "FROM job_submit_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if file_id in by_id:
                    by_id[file_id].job_submits.append(
                        EngineJobSubmit(kind or "", step, name, tkind, target, int(line or 0))
                    )
        # #3449: CICS task control. A pre-#3449 database has no such table, so a
        # missing table is "no task commands", never an error.
        if _has_table(cur, "cics_task_data"):
            cell_col = "record_cell" if _has_column(cur, "cics_task_data", "record_cell") else "NULL"
            for row in cur.execute(
                "SELECT file_id, verb, target_kind, target_operand, target_name, target_resolution, "  # noqa: S608 -- cell_col is one of two literals
                "target_candidates, channel_operand, channel_name, token, record_clause, record_name, timing, "
                f"attributes, line_number, {cell_col} "
                "FROM cics_task_data WHERE repo_name = ? AND commit_hash = ? ORDER BY file_id, line_number, id",
                (repo_name, commit_hash),
            ):
                if row[0] not in by_id:
                    continue
                by_id[row[0]].cics_tasks.append(
                    EngineCicsTask(
                        verb=row[1] or "",
                        target_kind=row[2],
                        operand=row[3],
                        name=row[4],
                        resolution=row[5],
                        candidates=row[6],
                        channel_operand=row[7],
                        channel=row[8],
                        token=row[9],
                        record_clause=row[10],
                        record=row[11],
                        timing=row[12],
                        attributes=row[13],
                        line=int(row[14] or 0),
                        record_cell=row[15],
                    )
                )
        copy_reports: dict[str, list[dict[str, Any]] | None] = {}
        for key in ("copy_member_collisions", "copy_member_gaps"):  # #4421
            raw = None
            if _has_column(cur, "repo_data", key):
                raw = cur.execute(
                    f"SELECT {key} FROM repo_data WHERE repo_name = ? AND commit_hash = ?",  # noqa: S608 -- literal key
                    (repo_name, commit_hash),
                ).fetchone()[0]
            copy_reports[key] = json.loads(raw) if raw else None
    finally:
        conn.close()

    _attach_symbolic_maps(files)
    _attach_stand_ins(files)
    _name_pli_programs(files)
    _attribute_programs(files)
    ir = GalaxyIR(db_path, repo_name, commit_hash, files, source_pages=source_pages)
    ir.copy_member_collisions = copy_reports["copy_member_collisions"]  # #4421
    ir.copy_member_gaps = copy_reports["copy_member_gaps"]
    ir._settle_copy_members()  # #4330: needs the resolved COPY edges and symbolic maps above
    return ir


# #4265: a pseudo-text tag in a copybook entry's name (`:TAG:-ID`), replaced by COPY ... REPLACING.
_PSEUDO_TAG = re.compile(r":[^\s:]+:")


def _copy_replacings(item: EngineDataItem) -> list:
    """#4265: per `copy_members` COPY on `item`, its REPLACING pairs (or None)."""
    try:
        found = json.loads(item.copy_replacing) if item.copy_replacing else []
    except ValueError:
        found = []
    members = (item.copy_members or "").split(",")
    return [found[i] if i < len(found) else None for i in range(len(members))]


def _replaced(item: EngineDataItem, pairs: list) -> EngineDataItem:
    """#4265: a copy of copied entry `item` (its subtree too) with a COPY's REPLACING applied to the
    words that name storage: the name, REDEFINES and OCCURS DEPENDING ON objects, PICTURE and VALUE."""
    return dataclasses.replace(
        item,
        name=_replace_text(item.name, pairs) or item.name,
        redefines=_replace_text(item.redefines, pairs),
        occurs_depending_on=_replace_text(item.occurs_depending_on, pairs),
        pic=_replace_text(item.pic, pairs),
        value=_replace_text(item.value, pairs),
        children=[_replaced(c, pairs) for c in item.children],
    )


def _copy_forms(item: EngineDataItem) -> list[tuple[str, str | None]]:
    """#4265: (member, library-name) per COPY recorded on `item` -- "" for an unqualified COPY. A library
    only narrows anything where the scan declared copy libraries (EngineFile.copy_dep_libraries)."""
    members = (item.copy_members or "").split(",")
    libs = (item.copy_libraries or "").split(",")
    return [(m, libs[i] if i < len(libs) else "") for i, m in enumerate(members)]


def _program_bounds(ef: EngineFile) -> list[int]:
    """#4245: the PROCEDURE DIVISION lines of a COBOL source that holds several programs, one per
    PROGRAM-ID in source order, or [] for a one-program source (or when the two do not pair up,
    a program with no PROCEDURE DIVISION: then nothing is scoped, the pre-#4245 reading).

    Each program's DATA DIVISION ends at its own PROCEDURE DIVISION, so an item belongs to the
    first program whose PROCEDURE DIVISION follows it, and a statement to the last program whose
    PROCEDURE DIVISION precedes it -- nested programs (which follow their container's procedure
    statements, up to END PROGRAM) and batch-compiled siblings alike."""
    if ef.language != "cobol" or len(ef.program_ids) < 2:
        return []
    procs = sorted(e.line for e in ef.entry_points if e.kind == "PROCEDURE")
    return procs if len(procs) == len(ef.program_ids) else []


def _program_named(ef: EngineFile, name: str | None) -> str | None:
    """#4245: `name` as one of the programs of multi-program source `ef`, else None."""
    up = (name or "").strip("'\"").upper()
    return up if _program_bounds(ef) and up in {p.upper() for p in ef.program_ids} else None


def _attribute_programs(files: dict[str, EngineFile]) -> None:
    """#4245: name the owning program of every data item, and (#4404) of every unit, of a
    multi-program source. A unit belongs to the last program whose PROCEDURE DIVISION precedes it."""
    for ef in files.values():
        bounds = _program_bounds(ef)
        if bounds:
            for it in ef.data_items:
                it.program = ef.program_ids[min(bisect.bisect_left(bounds, it.line), len(bounds) - 1)]
            for unit in ef.units:
                unit.program = ef.program_ids[max(bisect.bisect_right(bounds, unit.start_line) - 1, 0)]


def _name_pli_programs(files: dict[str, EngineFile]) -> None:
    """#3623: a PL/I program has no PROGRAM-ID. It is a program when its external procedure is
    OPTIONS(MAIN | FETCHABLE) (the `raw_arch_api` signal, #3576), and its load module -- the name a
    LINK, XCTL, CALL, CSD PROGRAM() or JCL PGM= uses -- is its member (#3491's resolver rule). An
    %INCLUDE member or a library of internal procedures stays a non-program, as a copybook does."""
    for ef in files.values():
        if ef.language == "pli" and not ef.program_ids and ef.signals.get("raw_arch_api"):
            ef.program_ids.append(Path(ef.file_path).stem.upper())


def _attach_symbolic_maps(files: dict[str, EngineFile]) -> None:
    """#3490: a COBOL program's `COPY <mapset>` with no real copybook in the
    repository gets the symbolic map its BMS source generates (core/bms_symbolic),
    parsed by the engine's record parser as any copybook is. A mapset defined by
    several BMS sources resolves only to the one whose file stem is the mapset."""
    stems = {Path(p).stem.upper() for p, f in files.items() if f.language == "cobol"}  # real copybooks
    maps = _symbolic_map_files(files)
    for f in files.values():
        if f.language != "cobol" or not f.data_items:
            continue
        members = {m for it in f.data_items for m in (it.copy_members or "").split(",") if m}
        for member in sorted(members):
            if member not in stems and member in maps:  # no real copybook answers the COPY
                f.symbolic_copies.append(maps[member])


# #5649: the file_path prefix of a stand-in copybook's synthetic EngineFile.
STAND_IN_PREFIX = "stand-in#"


def _attach_stand_ins(files: dict[str, EngineFile]) -> None:
    """#5649: a COBOL program's `COPY <member>` that no copybook in the repository answers, where the
    member is one GitGalaxy writes a stand-in for (CMQ*: register W1, CEEIGZCT: L4), gets that stand-in
    parsed by the engine's record parser -- the same text the translator falls back on, so engine and
    translator lay the record out from the same bytes. The layout flags it (`stand_ins`)."""
    from gitgalaxy.core.copy_libraries import stand_in_text, system_member_text

    stems = {Path(p).stem.upper() for p, f in files.items() if f.language == "cobol"}  # real copybooks
    made: dict[str, EngineFile | None] = {}
    for f in files.values():
        if f.language != "cobol" or not (f.data_items or f.copy_statements):
            continue
        members = {m for it in f.data_items for m in (it.copy_members or "").split(",") if m}
        # a bare `COPY` that opens a section (no entry above it) is no entry's `copy_members`: its statement row has it
        members |= {st.member.upper() for st in f.copy_statements if st.section != "PROCEDURE"}
        for member in sorted(members - stems):
            if member not in made:
                text = stand_in_text(member) or system_member_text(member)
                made[member] = None if text is None else _record_file(f"{STAND_IN_PREFIX}{member}", text)
            if made[member] is not None:
                f.stand_in_copies.append(made[member])


def _record_file(file_path: str, text: str) -> EngineFile:
    """A synthetic copybook EngineFile holding the records the engine's record parser reads from `text`."""
    from gitgalaxy.core.mainframe_boundary import _cobol_records

    made = EngineFile(file_path=file_path, language="cobol", total_loc=0)
    for r in _cobol_records(text):
        made.data_items.append(
            EngineDataItem(
                ordinal=r["ordinal"], parent_ordinal=r["parent_ordinal"], level=r["level"],
                name=r["name"], section=None, fd_name=None, pic=r["pic"], usage=r["usage"],
                occurs_min=r["occurs_min"], occurs_max=r["occurs_max"], occurs_depending_on=None,
                redefines=r["redefines"], value=None, line=r["line"],
                sync=r.get("sync"), sign_separate=bool(r.get("sign_separate")),
                sign_leading=r.get("sign_separate") == 2,
            )
        )  # fmt: skip
    by_ordinal = {it.ordinal: it for it in made.data_items}
    for it in made.data_items:
        parent = by_ordinal.get(it.parent_ordinal) if it.parent_ordinal is not None else None
        (parent.children if parent is not None else made.records).append(it)
    return made


def _symbolic_map_files(files: dict[str, EngineFile]) -> dict[str, EngineFile]:
    """Mapset -> its generated symbolic map as a synthetic EngineFile (#3490),
    for every mapset exactly one BMS source defines (or whose file stem is it)."""
    from gitgalaxy.core.bms_symbolic import symbolic_maps
    from gitgalaxy.core.mainframe_boundary import _cobol_records

    by_mapset: dict[str, list] = {}
    for f in sorted(files.values(), key=lambda x: x.file_path):
        if f.screen_fields:
            for mapset, text in symbolic_maps(f.screen_fields).items():
                by_mapset.setdefault(mapset, []).append((f.file_path, text))
    made: dict[str, EngineFile] = {}
    for mapset, cands in by_mapset.items():
        if len(cands) > 1:
            cands = [c for c in cands if Path(c[0]).stem.upper() == mapset]
        if len(cands) != 1:
            continue
        sym = EngineFile(file_path=f"{cands[0][0]}#{mapset}", language="cobol", total_loc=0)
        for r in _cobol_records(cands[0][1]):
            sym.data_items.append(
                EngineDataItem(
                    ordinal=r["ordinal"], parent_ordinal=r["parent_ordinal"], level=r["level"],
                    name=r["name"], section=None, fd_name=None, pic=r["pic"], usage=r["usage"],
                    occurs_min=r["occurs_min"], occurs_max=r["occurs_max"], occurs_depending_on=None,
                    redefines=r["redefines"], value=None, line=r["line"],
                )
            )  # fmt: skip
        by_ordinal = {it.ordinal: it for it in sym.data_items}
        for it in sym.data_items:
            parent = by_ordinal.get(it.parent_ordinal) if it.parent_ordinal is not None else None
            (parent.children if parent is not None else sym.records).append(it)
        made[mapset] = sym
    return made


def redacted_literals(db_path: Path) -> str | None:
    """The first `table.column` of a scan database in which a secret was replaced, or None. The port needs the literals."""
    columns = {
        "record_data": ("value_literal",),
        "data_move_data": ("source",),
        "job_flow_data": ("instream", "parm"),
        "sql_statement_data": ("statement_text",),
    }
    conn = sqlite3.connect(db_path)  # not read-only: that would leave `-wal` and `-shm` files beside the database
    try:
        for table, names in columns.items():
            present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name in present.intersection(names):
                query = f"SELECT 1 FROM {table} WHERE instr({name}, ?) LIMIT 1"  # noqa: S608 -- fixed names above
                if conn.execute(query, (REDACTED,)).fetchone():
                    return f"{table}.{name}"
    finally:
        conn.close()
    return None


def scan_to_db(target: Path, out_dir: Path, timeout: int = 3600, extra_args: Sequence[str] = ()) -> Path:
    """Runs a `gitgalaxy scan --db-only` scan of `target` and returns the master DB path. `extra_args`
    go to galaxyscope as given (e.g. `--source-encoding shift_jis`, #3878)."""
    target = Path(target).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    # Plain directory walk: the refraction target is often not a git checkout.
    env.setdefault("GITGALAXY_DISABLE_GIT_HISTORY", "1")
    env[KEEP_SOURCE_LITERALS] = "1"  # the port needs each literal as written; a user's own scan redacts them
    subprocess.run(  # noqa: S603 -- this interpreter + fixed module; target/out_dir are argv entries, no shell
        [
            sys.executable,
            "-m",
            "gitgalaxy.galaxyscope",
            str(target),
            "--db-only",
            "--output",
            str(out_dir),
            *extra_args,
        ],
        check=True,
        env=env,
        timeout=timeout,
    )
    db_path = out_dir / f"{target.name}_galaxy_master.db"
    if not db_path.is_file():
        raise FileNotFoundError(f"Scan finished but {db_path} was not written")
    return db_path
