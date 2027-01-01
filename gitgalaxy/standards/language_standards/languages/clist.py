# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT

# #8625: CLIST -- the z/OS TSO/E Command List language (z/OS TSO/E CLISTs). A CLIST member is a
# PDS member read by `EXEC` / `%name`; its statements are TSO commands plus the CLIST control
# language (`PROC`, `SET &x = ...`, `IF ... THEN`, `DO`/`END`, `SELECT`/`WHEN`, `GOTO`, `READ`,
# `WRITE`, `OPENFILE`/`GETFILE`/`PUTFILE`, `SYSCALL`). Variables are `&NAME`, a built-in function
# is `&SYSxxx(...)` or `&STR(...)`. It is a separate language from REXX (which `ADDRESS`es the
# same host commands): the control language, comments (`/* */`, never nested) and variable
# syntax all differ. A CLIST member carries no extension on z/OS; a repository checkout that
# keeps one names it `.clist`.
#
# A CLIST symbol is letters, digits and `@ # $ _`; `\w` covers letters/digits/`_` and the
# national characters are regex non-word characters, so bare keywords carry explicit guards.
_NAME = r"[\w@#$]"
_L = r"(?<![\w@#$&])"
_R = r"(?![\w@#$])"
# A statement starts at a line start, after a label (`LOOP: `), or after THEN / ELSE / DO.
_STMT_START = r"(?:^[ \t]*(?:" + _NAME + r"{1,64}:[ \t]*)?|" + _L + r"(?:THEN|ELSE|DO)" + _R + r"[ \t]+)"

# #12170: EXIT as a statement, also after a `WHEN (...)` guard and OTHERWISE; never the label `EXIT:`.
_EXIT = (
    r"(?:"
    + _STMT_START
    + r"|"
    + _L
    + r"OTHERWISE[ \t]+|"
    + _L
    + r"WHEN[ \t]*\([^\n]{0,200}?\)[ \t]*)EXIT"
    + _R
    + r"(?![ \t]*:)"
)

# #12170: an ISPF dialog service, `ISPEXEC <service>`.
_ISPF = _L + r"ISPEXEC[ \t]+"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "z/OS TSO/E CLIST",
        "last_updated": "2026-11-18",
        "blueprint_version": "v6.3",
        "status": "production",
    },
    # `.clist` is the repository spelling of a CLIST member (the z/OS member has no extension).
    # #8625: an extensionless member is routed by its dataset-qualifier directory (`USER.CLIST/MEMBER`) plus
    # `language_lens._CLIST_MEMBER_SHAPES`, or by that body evidence alone in an ordinary directory.
    "extensions": [".clist"],
    "library_directory_suffixes": ["clist", "clistlib", "sysproc"],
    "exact_matches": [],
    # ECOSYSTEM ANCHORS: the JCL that runs a CLIST (IKJEFT01 SYSTSIN) and sibling members.
    "discriminators": [".clist", ".jcl", ".rexx", ".exec"],
    "disqualifiers": [],
    "shebangs": [],
    # `/* ... */` comments, not nested; the PL/I family's morphology.
    "lexical_family": "standard_block",
    # #8625: the identifier lexicon of the `unreferenced_by_name` census (corollary 7, #3198). CLIST labels
    # and member names fold to upper case, so `GOTO loop` names `LOOP:`. Pinned in
    # test_unreferenced_by_name_contract_2806.py. TOP LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    "case_insensitive_imports": True,
    # invocation_model: DEFAULT (by_name): a CLIST label is reached by `GOTO label` and a
    # sub-procedure by `SYSCALL name`; both name the unit func_start extracts.
    "rules": {
        # `%name` runs another CLIST / REXX member and `SYSCALL name` runs an internal
        # sub-procedure: each names its callee in the first group.
        "calls_out": re.compile(
            r"(?:(?<![\w@#$&%])%|" + _L + r"SYSCALL[ \t]+)(" + _NAME + r"{1,64})",
            re.I,
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: IF / ELSE and the SELECT group's WHEN / OTHERWISE arms; the loop openers
        # `DO WHILE` / `DO UNTIL` / the iterative `DO &I = ...`. A plain `DO` is a group.
        "branch": re.compile(
            _L
            + r"(?:IF|ELSE|WHEN|OTHERWISE)"
            + _R
            + r"|"
            + _L
            + r"DO[ \t]+(?:(?:WHILE|UNTIL)"
            + _R
            + r"|&"
            + _NAME
            + r"{1,64}[ \t]*=)",
            re.I | re.M,
        ),
        # args (Calls & Signatures With Arguments): the `PROC n positional keyword(default)` statement declares the parameters;
        # the group is the parameter list so the per-function count is the real one.
        "args": re.compile(_STMT_START + r"PROC[ \t]+\d{1,3}[ \t]*([^\n]{0,200})", re.I | re.M),
        "structural_boundaries": re.compile(_L + r"(?:PROC|END|RETURN|SYSCALL)" + _R, re.I),
        # func_start: a label -- `name:` at a line start -- is the unit GOTO and SYSCALL reach.
        "func_start": re.compile(r"^[ \t]*(" + _NAME + r"{1,250})[ \t]*:", re.I | re.M),
        # class_start: no named-type declaration.
        "class_start": None,
        # --- PHASE 2: SAFETY & EXECUTION RISK ---
        # safety (Defensive Checks: ERROR/ATTN handlers, &LASTCC): `ERROR DO` / `ATTN DO` / `ERROR ACTION` install the error and attention
        # handlers (CLIST's try/catch) and `&LASTCC` / `&SYSOUTTRAP` read the response.
        "safety": re.compile(
            _L
            + r"(?:ERROR|ATTN)[ \t]+(?:DO|ACTION|[A-Z]+[ \t]*\()"
            + r"|&(?:LASTCC|MAXCC)"
            + _R
            + r"|&DATATYPE\(",  # #12170: validates a value before use, as REXX's DATATYPE(
            re.I,
        ),
        # safety_bypasses (Unsafe Constructs: disabled handlers, GOTO): `CONTROL NOFLUSH` / `ERROR OFF` / `ATTN OFF` disable the handler;
        # `GOTO` is the unstructured jump (the GO TO ruling). #12170: `ERROR RETURN` resumes after the failing command.
        "safety_bypasses": re.compile(
            _L
            + r"(?:(?:ERROR|ATTN)[ \t]+OFF|ERROR[ \t]+RETURN)"
            + _R
            + r"|"
            + _L
            + r"CONTROL[ \t]+[^\n]{0,60}?(?:NOFLUSH|NOMSG)"
            + _R
            + r"|"
            + _L
            + r"GOTO"
            + _R,
            re.I,
        ),
        # high_risk_execution: `EXIT` ends the whole member, even from a sub-procedure;
        # `SYSCALL` / `%name` run other code. #12170: EXIT counts at a statement start (`WRITE EXIT CODE WAS` prints the
        # word); a batch job, an operator or shell command and an ISPF command or program are text run as code.
        "high_risk_execution": re.compile(
            _EXIT
            + r"|"
            + _STMT_START
            + r"(?:SUBMIT|SUB|OSHELL|CONSOLE[ \t]+(?:SYSCMD|SSCMD)\()"
            # #12189: CALL runs a load module, EXEC another CLIST or exec, TSOEXEC an authorized command.
            + r"|"
            + _STMT_START
            + r"(?:CALL|EXEC|EX|TSOEXEC)[ \t]+(?!=)[^ \t\n]"
            # #12189: CANCEL ... PURGE cancels a batch job and deletes its output.
            + r"|"
            + _STMT_START
            + r"CANCEL[ \t]+(?![ \t])[^\n/]{0,120}?(?<=[ \t)])PURGE(?![\w$#@])"
            + r"|"
            + _ISPF
            + r"SELECT[ \t]+(?:PGM|CMD)\(",
            re.I | re.M,
        ),
        # io: READ from the terminal, READDVAL, and the dataset I/O OPENFILE / GETFILE / PUTFILE. WRITE / WRITENR
        # print to the terminal: debug_prints' alone (ruling 2026-12-27). CLOSFILE is cleanup's (ruling 2026-12-11).
        # #12170: the dataset rename, the catalog queries and the ISPF library-member and table-file services.
        "io": re.compile(
            _STMT_START + r"(?:READDVAL|READ|OPENFILE|GETFILE|PUTFILE|RENAME|LISTDSI"
            # The TSO commands that move or list data sets (IDCAMS, z/OS UNIX copy and TRANSMIT / RECEIVE).
            r"|LISTCAT|LISTC|LISTDS|PRINTDS|OPUTX?|OGETX?|OCOPY|TRANSMIT|XMIT|RECEIVE|REPRO|EXPORT|IMPORT)"
            + _R
            + r"|&SYSDSN\("
            + r"|"
            + _ISPF
            + r"(?:LM(?:OPEN|GET|PUT|COPY|MOVE|MADD|MREP|MREN|MLIST|MFIND|MDISP|MSTATS|DLIST|DDISP|PRINT|RENAME|COMP)|DSINFO|TBOPEN|TBSAVE)"
            + _R,
            re.I | re.M,
        ),
        "api": None,
        # state_mutation (State Mutation): `SET &x = ...` is the write (CLIST's only assignment). #12170: `SET &&X&I`
        # writes an indexed variable; the ISPF services write a table row or the shared variable pool.
        "state_mutation": re.compile(
            _STMT_START + r"SET[ \t]+&{1,2}" + _NAME + r"{1,64}"
            r"|" + _ISPF + r"(?:TB(?:ADD|MOD|PUT|DELETE|SORT)|VPUT)" + _R,
            re.I | re.M,
        ),
        "dead_code": re.compile(
            r"/\*[ \t]*(?:SET[ \t]+&"
            + _NAME
            + r"{1,64}[ \t]*=|IF[ \t]+[^\n]{0,120}?THEN|GOTO[ \t]+"
            + _NAME
            + r"|SYSCALL[ \t]+"
            + _NAME
            + r")",
            re.I,
        ),
        "doc": re.compile(r"^[ \t]*/\*+[ \t]*(?:PURPOSE|DESCRIPTION|ABSTRACT|REMARKS|FUNCTION)[ \t]*:", re.I | re.M),
        "test": None,
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": None,
        # ui_framework: the ISPF dialog services a CLIST drives.
        "ui_framework": re.compile(
            _L
            + r"ISPEXEC[^\n]{0,120}?"
            + _L
            + r"(?:DISPLAY|ADDPOP|REMPOP|SETMSG|PQUERY|LMDDISP|TBDISPL|SELECT[ \t]+PANEL)"
            + _R
            # #12170: EDIT / VIEW / BROWSE open the editor screens.
            + r"|"
            + _ISPF
            + r"(?:EDIT|VIEW|BROWSE)"
            + _R,
            re.I,
        ),
        "closures": None,
        # globals: `GLOBAL` names the variables shared across nested CLISTs, and
        # `&SYSDSN` / `&SYSUID` style system variables read ambient state.
        "globals": re.compile(_L + r"GLOBAL" + _R + r"|&SYS[A-Z]{2,12}" + _R, re.I),
        "decorators": None,
        "generics": None,
        "comprehensions": None,
        "scientific": None,
        "reflection_metaprogramming": None,
        "import": None,
        "_dependency_capture": None,
        "ownership": re.compile(
            r"^[ \t]*/\*+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)"
            r"[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # the security lens's own detector covers CLIST credentials (mainframe_secrets).
        "hardcoded_secrets": None,
        "spec_exposure": re.compile(r"\[(?:[ \t]*SPEC[ \t]*-[ \t]*[0-9]{1,10}|spec|audit)\]", re.I),
        "ssr_boundaries": None,
        "events": None,
        "dependency_injection": None,
        "macros": None,
        "pointers": None,
        "memory_alloc": None,
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            _L
            + r"CONTROL[ \t]+[^\n]{0,60}?(?:LIST|CONLIST|SYMLIST|MSG)"
            + _R
            + r"|"
            + _ISPF
            + r"LOG[ \t]+MSG"
            + _R,  # #12170: the ISPF log
            re.I,
        ),
        # debug_prints: WRITE / WRITENR print to the terminal.
        "debug_prints": re.compile(_STMT_START + r"WRITE(?:NR)?" + _R, re.I | re.M),
        "explicit_casts": None,
        "panics_and_aborts": None,  # ruling 2026-12-29: EXIT ends the CLIST as STOP RUN does, high_risk_execution's alone
        "thread_sleeps": None,
        "bitwise_ops": None,
        "sync_locks": None,
        "immutability_locks": None,
        # cleanup: `FREE` releases allocated datasets, `CLOSFILE` closes a file, `DELETE`
        # removes a dataset. #12170: DELETE joins the pattern, with the data-stack and ISPF handle releases.
        "cleanup": re.compile(
            _STMT_START
            + r"(?:FREE|CLOSFILE|DELETE|DEL|DELSTACK|DROPBUF)"
            + _R
            + r"|"
            + _ISPF
            + r"(?:LMCLOSE|LMFREE|LMERASE|LMMDEL|TBEND|TBCLOSE|TBERASE)"
            + _R,
            re.I | re.M,
        ),
        "encapsulation": None,
        "listeners": None,
        "test_skip": None,
        # --- HYBRID DOMAIN SENSORS ---
        "auth_middleware": None,
        "serialization_parsing": None,
        "regex_execution": None,
        # #12170: the four-digit-year dates, the seconds-only time and the CPU clock.
        "time_date_logic": re.compile(r"&SYS(?:4?[JS]?DATE|S?TIME|CPU)" + _R, re.I),
        # ipc_rpc_bridges: `%name` / `EXEC` hand control to another member.
        "ipc_rpc_bridges": re.compile(
            r"(?<![\w@#$&%])%" + _NAME + r"{1,64}|" + _STMT_START + r"EXEC" + _R, re.I | re.M
        ),
        "system_config_mutation": None,
    },
}
