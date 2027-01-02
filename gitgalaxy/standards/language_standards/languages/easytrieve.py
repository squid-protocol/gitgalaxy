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

from gitgalaxy.standards.language_standards import _lazy_re as re

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# #4975: Common HLASM opcodes that could follow an HLASM label named FILE, JOB,
# PRINT, REPORT, PROC, or SORT in column 1. Guarding these ensures an HLASM
# statement like `FILE DC CL80' '` or `JOB CSECT` is never mistaken for Easytrieve.
_HLASM_OPS = (
    r"DC|DS|EQU|USING|DROP|CSECT|DSECT|ORG|LTORG|AMODE|RMODE|MVC|CLC|MVI|CLI|"
    r"ST|LA|LR|AR|SR|BR|BAL|BALR|BC|BCR|J|NOP"
)
_HLASM_PRINT_OPS = r"NOGEN|GEN|ON|OFF|DATA|NODATA|MCALL|NOMCALL|MSUMMARY|NOMSUMMARY|UHEAD|NOUHEAD|" + _HLASM_OPS

# #7064: NASM / C-preprocessor `%` directives share the Easytrieve `%name` macro-call shape; a `.mac` holding them is NASM.
_NASM_COND = r"n?(?:def|ctx|idni?|macro|num|str|id|token|env|using)"
_NASM_DIRECTIVES = (
    rf"macro|imacro|unmacro|endmacro|exitmacro|define|xdefine|idefine|undef|assign|iassign|defstr|deftok|include|"
    rf"if(?:{_NASM_COND})?|elif(?:{_NASM_COND})?|else|endif|rep|endrep|exitrep|push|pop|rotate|line|error|"
    r"warning|pragma|strlen|substr|local|arg|stacksize|use|depend|pathsearch|clear"
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Easytrieve Plus / FOCUS",
        "last_updated": "2026-12-31",
        "blueprint_version": "v6.3",
        "status": "production",
    },
    "extensions": [".ezt", ".mac", ".ezp"],
    "exact_matches": [],
    "discriminators": [".ezt", ".mac", ".ezp"],
    "shebangs": [],
    # #4975: Collision resolution for `.mac` (claimed by both hlasm and easytrieve).
    # Easytrieve claims `.mac` on Easytrieve evidence -- FILE, JOB, PRINT, REPORT,
    # PROC, SORT, macro definitions/calls, and hyphenated control boundaries.
    # #7064: `.mac` is Easytrieve only on proof; otherwise it wins the Tier-3 lexical fallback for troff / MASM macro files.
    "extensions_needing_discriminator": [".mac"],
    "internal_discriminator": re.compile(
        r"^[ \t]*(?:"
        rf"FILE[ \t]+(?!(?:{_HLASM_OPS})\b)[A-Za-z0-9&_-]+|"
        rf"JOB[ \t]+(?:INPUT\b|(?!(?:{_HLASM_OPS})\b)[A-Za-z0-9_-]+)|"
        rf"PRINT(?:[ \t]*$|[ \t]+(?!(?:{_HLASM_PRINT_OPS})\b)[A-Za-z0-9_-]+)|"
        rf"(?:REPORT|PROC|SORT)[ \t]+(?!(?:{_HLASM_OPS})\b)[A-Za-z0-9_-]+|"
        r"MACRO[ \t]+(?:&|[0-9]+\b|[A-Za-z0-9_-]+)|"
        r"(?:END-PROC|END-MACRO|END-JOB|END-REPORT|END-IF|END-DO|END-CASE)\b|"
        rf"%(?![0-9]|(?:{_NASM_DIRECTIVES})\b)[A-Za-z0-9_-]+"
        r")",
        re.M | re.I,
    ),
    "lexical_family": "positional_anchored",  # #9304: column-1 `*` comments, like hlasm
    "identifier_case": "insensitive",
    "identifier_extra_chars": "-",
    "rules": {
        "calls_out": re.compile(r"\b(?:PERFORM|CALL|EXEC|EXECUTE)\b[ \t]+([A-Za-z0-9_-]+)", re.I),
        "branch": re.compile(r"\b(?:IF|ELSE|END-IF|DO|WHILE|UNTIL|CASE|WHEN|END-CASE)\b", re.I),
        "args": None,
        "structural_boundaries": re.compile(r"\b(?:END-PROC|END-MACRO|END-JOB|RETURN|GOTO|GO[ \t]+TO)\b", re.I),
        # #12184: `'GET PUT READ WRITE'` is data, not a file operation.
        "_scope_filters": {"io": "outside_literals"},
        "func_start": re.compile(r"^[ \t]*(?:JOB|PROC|MACRO)[ \t]+([A-Za-z0-9_-]+)", re.I | re.M),
        "class_start": None,
        "safety": None,
        "safety_bypasses": None,
        # #12170: a hyphen is a name character (`WS-EXIT-NAME`, `WS-READ-BUF`), so the keywords are guarded against it.
        # Dynamic SQL and whole-store destruction are cobol's EXEC SQL family; SQL OPEN / FETCH / SELECT ... move data.
        # #12189: the LE abend, TSO/E and z/OS UNIX process services and the Db2 command procedures, as cobol and pli count.
        "high_risk_execution": re.compile(
            r"(?<![-\w])(?:STOP|EXIT)(?![-\w])"
            r"|(?<![-\w])CALL[ \t]+['\"]?(?:CEE3ABD|CEE3AB2|ILBOABN0|CEESGL|IKJEFTSR|IRXJCL|IRXEXEC"
            r"|BPX[14](?:SPN|EXC|EXI))(?![-\w])"
            r"|^[ \t]*SQL[ \t]+(?:PREPARE|EXECUTE|TRUNCATE|DROP[ \t]+DATABASE"
            r"|CALL[ \t]+SYSPROC[ \t]*\.[ \t]*(?:ADMIN_CMD|DSNUTIL[SUV]|ADMIN_TASK_ADD|ADMIN_JOB_SUBMIT"
            r"|ADMIN_COMMAND_(?:UNIX|DB2|DSN|MVS)))(?![-\w])",
            re.I | re.M,
        ),
        "io": re.compile(
            r"(?<![-\w])(?:GET|PUT|READ|WRITE|PRINT)(?![-\w])"
            r"|^[ \t]*SQL[ \t]+(?:OPEN|FETCH|SELECT|INSERT|UPDATE|DELETE|MERGE|CALL)(?![-\w])"
            # An activity's automatic input file (not NULL; SQL input is counted by its SELECT), SORT's
            # input, a keyed position and an IMS DL/I call.
            r"|^[ \t]*JOB\b[^\n]{0,80}?(?<![-\w])INPUT[ \t]+(?!(?:NULL|SQL)(?![-\w]))\(?[ \t]*[A-Za-z0-9#@$_]"
            r"|^[ \t]*SORT[ \t]+[A-Za-z0-9#@$_-]{1,64}[ \t]+TO(?![-\w])"
            r"|^[ \t]*(?:POINT|DLI)[ \t]+[A-Za-z0-9#@$_]",
            re.I | re.M,
        ),
        "api": None,
        # #12170: a file-qualified (`CUSTFILE:BAL`) or subscripted target, and MOVE LIKE.
        "state_mutation": re.compile(
            r"^[ \t]*([A-Za-z0-9_-]{1,64}(?::[A-Za-z0-9_-]{1,64})?)(?:[ \t]*\([^()\n]{1,80}\))?[ \t]*="
            r"|\bMOVE\b[ \t]+(?:LIKE[ \t]+)?[A-Za-z0-9_'-]+[ \t]+\bTO\b",
            re.I | re.M,
        ),
        # #7207: a statement's shape (an assignment, `(...)`, an uppercase relation word, a bare `PERFORM PARA` /
        # `GET|PUT FILE` / `JOB INPUT`, `MACRO [NAME]`), not just the keyword. `* if the user cancels` is prose.
        "dead_code": re.compile(
            commented_keyword_statement(
                "IF|PERFORM|GET|PUT|JOB|MACRO",
                marker=r"^[ \t]*\*",
                extra=r"(?<=if)[ \t]+[^\n]{0,300}?(?:[ \t](?-i:EQ|NE|GT|LT|GE|LE|NUMERIC|SPACES|ZERO|ZEROS|EOF)\b|[<>])"
                r"|(?<=perform)[ \t]+(?-i:[A-Z][A-Z0-9-]*)[ \t]*(?m:$)"
                r"|(?:(?<=get)|(?<=put))[ \t]+(?-i:[A-Z][A-Z0-9-]*)(?:[ \t]+(?-i:[A-Z]+))?[ \t]*(?m:$)"
                r"|(?<=job)[ \t]+(?-i:INPUT|NULL)\b"
                r"|(?<=macro)(?:[ \t]+(?-i:[A-Z][A-Z0-9-]*))?[ \t]*(?m:$)",
            ),
            re.I | re.M,
        ),
        "doc": None,
        "test": None,
        "concurrency": None,
        # 3270 SCREEN activity: the declaration, its screen-only declaration and
        # procedure statements (Broadcom 11.6 language reference). TITLE is shared
        # with REPORT and not counted. A field declared under one of these words
        # (MESSAGE W 40 A) or assigned to (ROW = 1) is not the statement.
        "ui_framework": re.compile(
            r"^[ \t]*(?:(?:BEFORE|AFTER)-SCREEN[ \t]*\."
            r"|CURSOR[ \t]+AT(?![-\w])"
            r"|KEY[ \t]+(?:ENTER|CLEAR|PA[1-3]|P?F[0-9]{1,2})(?![-\w])"
            r"|(?:SCREEN|ROW|MESSAGE|DEFAULT|RESHOW|REFRESH)(?![-\w])"
            r"(?![ \t]*=|[ \t]+(?:[WS][ \t]+[0-9]|\*[ \t]|[0-9]+[ \t]+[0-9])))",
            re.I | re.M,
        ),
        "events": None,
        "sync_locks": None,
        "explicit_casts": None,
        "memory_management": None,
        # #12170: the LE abend and condition-signal services (cobol's).
        "panics_and_aborts": re.compile(
            r"(?<![-\w])(?:STOP|EXIT)(?![-\w])|\bCALL[ \t]+(?:CEE3ABD|ILBOABN0|CEESGL)(?![-\w])", re.I
        ),
        # CLOSE releases a file or SQL cursor, RELEASE a held record; DELETE (SQL file,
        # native SQL, or WRITE file DELETE) and SQL DROP destroy external state.
        # DROP DATABASE and TRUNCATE stay high_risk_execution's.
        "cleanup": re.compile(
            r"(?:^|\.[ \t])[ \t]*(?:(?:SQL[ \t]+)?(?:CLOSE|DELETE|RELEASE)(?![-\w])(?![ \t]*=)"
            r"|WRITE[ \t]+[A-Z0-9#@$_-]{1,128}[ \t]+DELETE(?![-\w])"
            r"|SQL[ \t]+(?:DROP[ \t]+(?:TABLE|VIEW|INDEX|SYNONYM|ALIAS)|DISCONNECT|CONNECT[ \t]+RESET)(?![-\w]))",
            re.I | re.M,
        ),
        # DISPLAY is the console / SYSPRINT write; per the contract it is not also io.
        "debug_prints": re.compile(r"(?<![-\w])DISPLAY(?![-\w])", re.I),
        # #12596: the system-defined clock fields and the date macros (Broadcom 11.6 reference). A hyphen is a name
        # character, so `WS-SYSDATE` / `SYSDATE-SAVE` are user fields.
        "time_date_logic": re.compile(r"(?<![-\w])(?:SYSDATE(?:-LONG)?|SYSTIME|%DATE(?:CALC|CONV|VAL))(?![-\w])", re.I),
        # A column-1 "*" header tag naming who owns the program (comment surface).
        "ownership": re.compile(
            r"^[ \t]*\*+[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)"
            r"[ \t]*:(?![:=])[ \t]*([^ \t\n*](?:[^\n]*[^ \t\n*])?)[ \t*]*$",
            re.I | re.M,
        ),
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]", re.I),
        "immutability_locks": None,
        # Working storage (W) and static working storage (S) fields live as long as
        # the program. File layout fields (start position, no W/S) are not counted.
        "globals": re.compile(
            r"^[ \t]*(?:DEFINE[ \t]+)?[A-Z0-9#@$_-]{1,128}[ \t]+[WS][ \t]+[0-9]+(?![-\w])",
            re.I | re.M,
        ),
        "pointers": None,
        "closures": None,
        "comprehensions": None,
        "generics": None,
        "ssr_boundaries": None,
        "hardcoded_secrets": re.compile(
            r"\b(?:PASSWORD|PASSWD|PWD|SECRET|KEY|TOKEN)\b[ \t]*=[ \t]*['\"][^'\"]{3,64}['\"]", re.I
        ),
        "dependency_injection": None,
        "test_skip": None,
        "macros": re.compile(r"^[ \t]*MACRO\b", re.I | re.M),
        "encapsulation": None,
        "bitwise_ops": None,
        "regex_execution": None,
        "crypto_algorithms": None,
        "crypto_entropy": None,
        "crypto_obfuscation": None,
        "planned_debt": GLOBAL_PLANNED_DEBT,
    },
}
