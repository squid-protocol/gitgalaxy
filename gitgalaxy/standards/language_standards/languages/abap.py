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

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# #12170: the text of one ABAP statement up to its closing period; a period inside a literal does not end it.
_STMT = r"(?:[^.'`|]|'[^'\n]{0,200}'|`[^`\n]{0,200}`|\|[^|\n]{0,300}\|)"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "ABAP 2025 (ABAP Cloud / RAP / Modern 7.5x+ Syntax)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard Advanced Business Application Programming sources and modern Core Data Services.
    "extensions": [".abap", ".asddls"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: ABAP is executed within the SAP environment; no extensionless exact configurations exist.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: SAP deployment artifacts acting as disambiguation anchors.
    "discriminators": [".abap", "package.devc.xml", ".apc"],
    # EXECUTION SIGNATURES: Executed exclusively within the SAP NetWeaver/ABAP platform; no shebangs exist.
    "shebangs": [],
    # UPGRADED: Maps to Family 7 (The Positional Ancients)
    # Rationale: Strictly fixed-format legacy constraints. The engine must monitor Column 1
    # for an asterisk '*' to identify line-level Commented / Non-Executable Text, while allowing '"' for inline.
    # ABAP code uses " as inline comment, requiring a specialized positional family
    "lexical_family": "positional_abap",
    # #3225: the identifier lexicon of the `unreferenced_by_name` census
    # (docs/unreferenced_by_name_contract.md corollary 7, #3198). ABAP names are case-insensitive
    # (`PERFORM probe_branch` reaches `FORM PROBE_BRANCH`). Measured: no crucible or
    # keyword-rosetta unit moves. TOP LEVEL, never inside `rules` (#2806).
    "identifier_case": "insensitive",
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        # #12170: the callee of `CALL METHOD lo->run` is `run`, not the receiver. The functional forms: a name whose `(` touches
        # it and is followed by a blank (`lo->run( )`, `cl=>make( )`, `strlen( x )`; a blank is mandatory there, so the offset
        # `lv_code(4)` and the inline `DATA(x)` are no calls), `NEW cls( )` and `CREATE OBJECT lo TYPE cls`. The type of a
        # constructor operator (`CONV i( )`, `VALUE ty( )`, `CAST cls( )`) is no callee, as a C++ named cast's is not.
        "calls_out": re.compile(
            r"(?i)(?:\b(?:PERFORM|CALL\s+(?:FUNCTION|TRANSACTION))\s+'?"
            r"|\bCALL\s+METHOD\s+(?:[\w/<>~-]{1,80}(?:->|=>)){0,4}"
            r"|(?<![\w-])CREATE\s+OBJECT\s+[\w<>~=/-]{1,120}\s+TYPE\s+"
            r"|(?<=[-=]>)(?=[\w/~]{1,80}\(\s)"
            r"|(?<![\w/~<>@#-])(?<!\bCONV\s)(?<!\bCAST\s)(?<!\bVALUE\s)(?<!\bCOND\s)(?<!\bSWITCH\s)(?<!\bREDUCE\s)"
            r"(?<!\bEXACT\s)(?<!\bFILTER\s)(?<!\bCORRESPONDING\s)(?<!\bREF\s)(?=[\w/~]{1,80}\(\s))"
            r"([A-Za-z_/][\w/~]*)"
        ),
        # #12170: `CALL FUNCTION 'Z_POST'` names its callee as a literal (the COBOL `CALL 'SUBPROG'` shape, #3393).
        "_calls_out_literal_callee": re.compile(r"(?i)(?<![\w-])CALL\s+(?:FUNCTION|TRANSACTION)\s+$"),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch: decisions that split flow. Includes modern COND/SWITCH expressions.
        "branch": re.compile(
            r"^[ \t]*(IF|ELSE|ELSEIF|CASE|WHEN|WHILE|DO|LOOP\s+AT|CHECK|COND|SWITCH)\b"
            # #12170: the expression sits on the right of an assignment or in an argument, not at the line start
            r"|(?<![\w-])(?:COND|SWITCH)\s+(?:#|[\w/~=>-]{1,80})\(\s",
            re.I | re.M,
        ),
        # 2. args (Calls & Signatures With Arguments). Captures explicit parameter binding keywords.
        # BUG FIX (#1917, args regex correctness): two independent issues found while
        # investigating the tri-comparison chart's per-function args count.
        #   1. The trailing identifier had no `!?` -- ABAP's classic parameter-name
        #      escape prefix (`!iv_url TYPE string`, used to avoid a keyword collision,
        #      extremely common in real code) isn't in `[a-zA-Z_]`, so a clause whose
        #      FIRST declared parameter uses it failed to match AT ALL, silently making
        #      the whole clause invisible to this signal (confirmed: `IMPORTING
        #      !ii_custom_mapping TYPE ...` in abapGit's zcl_abapgit_ajson.clas.abap).
        #   2. `(?:VALUE\s*\([^)]*\)\s+)?[a-zA-Z_][a-zA-Z0-9_-]*` treated VALUE(...) as
        #      an OPTIONAL PREFIX before a still-mandatory trailing identifier, instead
        #      of as its own complete alternative -- so `RETURNING VALUE(ro_instance)
        #      TYPE ...` matched through to the literal word "TYPE", mis-capturing it as
        #      if it were a second parameter name. Restructured as a real alternation
        #      (VALUE(...) OR a bare identifier, never both in sequence) so the match
        #      ends where the real parameter reference ends.
        "args": re.compile(
            r"\b(IMPORTING|EXPORTING|CHANGING|RETURNING|RECEIVING|EXCEPTIONS)\s+(?!TYPE\b)"
            r"(?:VALUE\s*\([^)]*\)|!?[a-zA-Z_][a-zA-Z0-9_-]*)",
            re.I,
        ),
        # #2824 contract corollary 1 (docs/args_rule_contract.md): a call is not a
        # declaration. ABAP passes actuals with the SAME six keywords the
        # declarations use (`CALL FUNCTION ... EXPORTING/EXCEPTIONS`,
        # `PERFORM ... CHANGING`, `RAISE EXCEPTION ... EXPORTING`), so the raw
        # rule cannot tell a parameter surface from a consumer of one. The filter
        # keeps only clauses whose owning statement (ABAP statements end at an
        # unquoted `.`) opens with a declaration keyword --
        # METHODS/CLASS-METHODS/FORM/FUNCTION/MODULE. See detector.py's
        # `_abap_declaration_statement_spans`.
        "_scope_filters": {"args": "abap_declaration_statement"},
        # 3. structural_boundaries (Structural Keywords): structural boundaries. EXCLUDES access modifiers and constants.
        "structural_boundaries": re.compile(
            r"^[ \t]*(DATA|TYPES|FIELD-SYMBOLS|CLASS|INTERFACE|METHOD|FORM|FUNCTION|MODULE|REPORT|PROGRAM|IMPORT|EXPORT|RETURN|EXIT|CONTINUE)(?![(-])\b",
            re.I | re.M,
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic. EXCLUDES structural headers.
        "func_start": re.compile(
            r"^[ \t]*(?!(?:CLASS|INTERFACE|DATA|TYPES|CONSTANTS)\b)(?:METHOD|FORM|FUNCTION|MODULE)\s+([a-zA-Z0-9_~-]+)(?=[ \t\n\.]|$)",
            re.I | re.M,
        ),
        # 5. class_start: Object / Entity Declarations. Defines OO boundaries and RAP CDS Entities.
        # BUG FIX: `VIEW` and `ENTITY` were mutually-exclusive alternatives,
        # but the standard modern RAP syntax is `DEFINE VIEW ENTITY <name>`
        # (both words together, exactly what this dict's target_version
        # claims to cover) -- so the regex matched `VIEW` as the keyword
        # and then captured the literal word `ENTITY` as if it were the
        # entity name. `ENTITY` is now optional after `VIEW`/`PROJECTION
        # VIEW` instead of a same-tier alternative.
        "class_start": re.compile(
            # A type's DECLARATION: `CLASS x DEFINITION` / `INTERFACE x`. Not `CLASS x IMPLEMENTATION` (the body of
            # a type counted at its DEFINITION) and not a forward declaration (`DEFINITION DEFERRED|LOAD`,
            # `INTERFACE x DEFERRED|LOAD`) (#11125, class_start contract C1).
            r"^[ \t]*(?:CLASS\s+(?=[a-zA-Z0-9_-]+\s+DEFINITION\b)|INTERFACE\s+)([a-zA-Z0-9_-]+)(?![a-zA-Z0-9_-])"
            r"(?![^.\n]*\b(?:DEFERRED|LOAD)\b)"
            r"|^[ \t]*DEFINE\s+(?:ROOT\s+)?(?:(?:VIEW|PROJECTION\s+VIEW)(?:\s+ENTITY)?|(?:ABSTRACT\s+|CUSTOM\s+)?ENTITY|BEHAVIOR\s+FOR)\s+([a-zA-Z0-9_-]+)",
            re.I | re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards). Binding checks and authorization boundaries.
        "safety": re.compile(
            r"\b(TRY|CATCH|CLEANUP|ASSERT|AUTHORITY-CHECK|IS\s+BOUND|IS\s+ASSIGNED|IS\s+NOT\s+INITIAL|FINAL|READ-ONLY)\b"
            # #12170: the return-code check (ABAP's `if err != nil`, as COBOL's `IF SQLCODE`), the type guard, and a table
            # read's fallback for a missing row
            r"|(?<![\w-])(?:IF|ELSEIF|CHECK|CASE)\s+sy-subrc\b|\bIS\s+(?:NOT\s+)?INSTANCE\s+OF\b"
            r"|(?<![\w-])VALUE\s+(?:#|[\w/~=>-]{1,80})\(\s+[\w<>~=/-]{1,120}\[[^\[\]]{0,200}\][\w-]{0,60}\s+(?:OPTIONAL|DEFAULT)\b",
            re.I,
        ),
        # 7. safety_bypasses (Unsafe Constructs: safety (casting/unchecked generics))
        "safety_bypasses": re.compile(
            r"\b(UNASSIGNED|TYPE\s+ANY|TYPE\s+REF\s+TO\s+DATA|IGNORE\s+ERRORS)\b|ASSIGN\s+[^\n;]+\s+TO\s+<[^>]+>\s+CASTING"
            # #12170: a swallowed error (an empty handler, `OTHERS = 0`), a check suppression (a pragma, SET EXTENDED CHECK
            # OFF) and an Open SQL opt-out of the client or access-control filter
            r"|(?<![\w-])CATCH\s[^.]{1,300}\.\s*(?=(?:ENDTRY|CATCH|CLEANUP)\b)|(?<![\w-])OTHERS\s*=\s*0(?!\d)"
            r"|##[A-Z]\w*|\bSET\s+EXTENDED\s+CHECK\s+OFF\b|\bCLIENT\s+SPECIFIED\b|\bWITH\s+PRIVILEGED\s+ACCESS\b",
            re.I,
        ),
        # 8. danger: High-Risk Execution. Raw SQL/Kernel bypasses and mass deletion.
        # #2878 contract C4: DELETE FROM is a row/table deletion (cleanup's family, #2843);
        # TRUNCATE empties the whole store and stays.
        "high_risk_execution": re.compile(
            r"\b(SYSTEM-CALL|EXEC\s+SQL|TRUNCATE|GENERATE\s+SUBROUTINE\s+POOL)\b"
            # #12170: ends the program; writes or generates program source; a kernel call (`CALL 'SYSTEM'`), an operating-system
            # command; a report named at run time; SQL text run through ADBC
            r"|\bLEAVE\s+PROGRAM\b|(?<![\w-])(?:INSERT|GENERATE)\s+REPORT\s+[\w'(<]|(?<![\w-])CALL\s+'\w{1,40}'"
            r"|\bCALL\s+FUNCTION\s+'SXPG_(?:COMMAND_EXECUTE|CALL_SYSTEM)\w{0,20}'|\bcl_gui_frontend_services=>execute\b"
            r"|(?<![\w-])SUBMIT\s+\(|->execute_(?:ddl|query|update|procedure)\(\s",
            re.I,
        ),
        # 9. io: I/O & Network Boundaries. Database interaction and File datasets.
        "io": re.compile(
            r"^[ \t]*(SELECT|INSERT\s+(?:INTO\b)?|UPDATE\b|MODIFY\b|OPEN\s+DATASET|TRANSFER|READ\s+DATASET|CL_HTTP_CLIENT|CL_WEB_HTTP_CLIENT)\b"
            # #12170: a file or directory listing moved to or from the user's machine; an HTTP client's request and response
            r"|\bcl_gui_frontend_services=>(?:gui_upload|gui_download|directory_list_files|clipboard_(?:im|ex)port)\b"
            r"|\bCALL\s+FUNCTION\s+'(?:GUI|WS)_(?:UPLOAD|DOWNLOAD)'|\b\w{0,40}(?:http|client)\w{0,40}->(?:send|receive)\(?(?=\s)",
            re.I | re.M,
        ),
        # ipc_rpc_bridges (#12597): an RFC (another session or system), a database procedure or connection, a socket client, a
        # pipe to an OS command. A local CALL FUNCTION is not one; an HTTP client is io's.
        "ipc_rpc_bridges": re.compile(
            r"(?<![\w-])CALL\s+FUNCTION\s+(?:'[^'\n]{1,61}'|`[^`\n]{1,61}`|[\w/<>~-]{1,61})\s+"
            r"(?:(?:STARTING\s+NEW\s+TASK\s+(?:'[^'\n]{1,60}'|[^\s.']{1,60})\s+)?DESTINATION(?![\w-])"
            r"|IN\s+BACKGROUND\s+(?:TASK|UNIT)(?![\w-]))"
            r"|(?<![\w-])CALL\s+DATABASE\s+PROCEDURE(?![\w-])"
            r"|\bcl_apc_(?:tcp|wsp)_client_manager=>create\w{0,20}\(|\bcl_sql_connection=>get_connection\("
            # A statement, not message text. `(?<![^\n])` is a line start: CodeQL reads a `^` here as unmatchable.
            r"|(?<![^\n])[ \t]*(?:EXEC\s+SQL\s*\.\s*)?CONNECT\s+TO\s"
            r"|(?<![\w-])OPEN\s+DATASET\s(?:'[^'\n]{0,100}'|[^.']){0,200}?(?<=\s)FILTER(?=\s)",
            re.I,
        ),
        # 10. api (Public / Exported Surface). Exposed RFCs, OData publishing, and Public sections.
        # BUG FIX: `@OData\.publish` is `@`-prefixed -- the shared
        # leading \b could only fire when a word char immediately
        # preceded the `@`, never true for how this annotation is
        # actually written. Never matched at all.
        # BUG FIX #2730 (api contract): every alternative above needs a
        # CLASS, RFC metadata or a CDS definition, so a classic ABAP report
        # -- whose public surface is its `FORM` subroutines (callable from
        # any program via `PERFORM ... IN PROGRAM`) and its function-module
        # `FUNCTION` blocks -- measured 0. Both are public by default, which
        # puts ABAP in the same family as python/lua/scala: the declaration
        # itself IS the visibility marker. Anchored to the start of a line so
        # `CALL FUNCTION 'RFC_PING'` (a call site, not a declaration) cannot
        # match. Needs re.M for that anchor (Rule 13).
        "api": re.compile(
            r"\b(?:REMOTE\s+FUNCTION|DEFINE\s+VIEW|DEFINE\s+SERVICE|EXPOSED|PUBLIC\s+SECTION)\b|@OData\.publish|"
            r"^[ \t]*(?:FORM|FUNCTION)[ \t]+[A-Za-z_]",
            re.M | re.I,
        ),
        # 11. flux: State Mutation. State mutation (The core of ABAP data manipulation).
        "state_mutation": re.compile(
            # #2765 contract: the statement that writes -- the MOVE/APPEND/MODIFY verbs and
            # the `=` assignment statement (modern ABAP's primary write form). `DATA(x) =`
            # and `FIELD-SYMBOL(<f>) =` are inline declarations (corollary 1) and the `(`
            # breaks the match; `IF a = b` is a comparison whose first token is the
            # keyword, so its `=` is never at statement start. A named parameter inside a
            # multi-line call (`iv_path = lv_path` on its own line, or `ii_log = ii_log ).`
            # closing one) is not a statement: the assignment must end its line with the
            # statement period, and a line that closes a `)` it never opened is a call.
            r"^[ \t]*(MOVE|MOVE-CORRESPONDING|APPEND|MODIFY\s+TABLE|DELETE\s+TABLE)\b|^[ \t]*INSERT(?:\s+[^\s;](?:[^\n;]*[^\s;])?\s+INTO\s+TABLE|\s\n*[^\S\n]\s+INTO\s+TABLE)"
            r"|^[ \t]*[a-z_<][\w>\-]*(?:=>[a-z_]\w*(?:(?:->|=>)[a-z_]\w*)*)?(?:\[[^\]\n]{0,80}\])?[ \t]*(?:\+|-|\*|/|&&|\*\*)?=[ \t]"
            r"(?=[^\n]{0,300}\.[ \t]*$)(?![^\n(]{0,300}\)[ \t]*\.?[ \t]*$)"
            # #12170: the arithmetic and in-place verbs, a row deleted from an internal table (`DELETE FROM` / `DELETE t FROM`
            # address the database), a write to a table row (`t[ 1 ]-f = `), to a substring (`x+2(4) = `) and a down-cast `?=`
            r"|^[ \t]*(?:ADD|SUBTRACT|MULTIPLY|DIVIDE|COMPUTE|SORT|COLLECT|CONCATENATE|CONDENSE|TRANSLATE|OVERLAY)[ \t]+[\w<'(|`@]"
            r"|^[ \t]*(?:REPLACE|SHIFT|SPLIT)[ \t]+[\w<'(|`]"
            r"|^[ \t]*DELETE[ \t]+(?:ADJACENT\s+DUPLICATES\b|(?!(?:FROM|DATASET|REPORT|TEXTPOOL|DYNPRO|TABLE|ADJACENT)\b)"
            r"[\w<>~=/-]{1,120}(?:\s*\.|\s+(?:WHERE|INDEX|USING)\b))"
            r"|^[ \t]*[a-z_<][\w>~=/-]{0,120}(?:\[[^\]\n]{0,80}\][\w-]{1,80}|(?:\+\d{1,5})?\(\d{1,5}\))[ \t]*=[ \t]"
            r"|^[ \t]*[a-z_<][\w>~=/-]{0,120}[ \t]*\?=[ \t]",
            re.I | re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails) Commented out structural logic (supports * and ").
        # #7207: a statement's shape, not just the keyword. An ABAP statement ends in `.`: it counts when it holds an
        # operator, an uppercase clause word (`TYPE`, `FROM`, `INTO`...) or a quote, or is a bare `METHOD name.` /
        # `DATA lv_name.`. `* if the user cancels.` and `* write the total to the log.` are prose.
        "dead_code": re.compile(
            commented_keyword_statement(
                "DATA|METHOD|IF|SELECT|WRITE",
                marker=r'(?:^[ \t]*\*|")',
                extra=r"[^\n.]{0,300}?(?:[=<>]|[ \t](?-i:TYPE|LIKE|FROM|INTO|EQ|NE|GT|LT|GE|LE)[ \t]|['`|])[^\n]{0,300}\.[ \t]*(?m:$)"
                r"|(?:(?<=method)|(?<=data))[ \t]+[\w~-]*[_~-][\w~-]*\.[ \t]*(?m:$)"
                r"|(?<=method)[ \t]+\w+\.[ \t]*(?m:$)",
            ),
            re.I | re.M,
        ),
        # 13. doc: Structured Documentation. ABAP Doc annotations and metadata headers.
        # BUG FIX (#2650): The doc rule matched AUTHOR: which is owned by the ownership
        # rule, causing double counting. AUTHOR removed from doc's bare alternative;
        # DESCRIPTION/PURPOSE/REMARKS remain as they do not collide.
        # BUG FIX: the trailing `\b` sat right after a literal `:` (Rule 9,
        # mirror case). Real headers are written as "AUTHOR: Jane Doe" --
        # the space after `:` means both sides of that position are
        # non-word, so `\b` never fired and the realistic form never
        # matched. `:` is already self-delimiting; `\b` dropped.
        "doc": re.compile(
            r'^"!\s*@(?:parameter|raising|return)|\b(?:DESCRIPTION|PURPOSE|REMARKS):',
            re.I | re.M,
        ),
        # 14. test: Testing & Assertions. ABAP Unit markers and test-injection.
        "test": re.compile(
            r"\b(FOR\s+TESTING|RISK\s+LEVEL|DURATION\s+SHORT|CL_ABAP_UNIT_ASSERT|ZCL_ABAP_UNIT)\b"
            # #12170: a fixture's declaration (the names are fixed by ABAP Unit), a test double (ruling 2026-12-28), and the
            # SQL / CDS test environments
            r"|^[ \t]*(?:CLASS-)?METHODS:?\s+(?:class_)?(?:setup|teardown)\b|\bcl_abap_testdouble=>\w"
            r"|\b(?:cl|if)_(?:osql|cds|osql_replace)_test_environment\b",
            re.I | re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency: Temporal Static. Async RFCs and background tasks.
        # BUG FIX (Rule 9, mirror case): ENQUEUE_/DEQUEUE_ end in `_`, a
        # word character, and real function-module names always continue
        # with more word characters right after (ENQUEUE_FOO) -- so the
        # shared trailing `\b` could never fire for them (both sides of
        # that position are word chars). Pulled out of the group with the
        # trailing `\b` dropped, since the prefix is already unambiguous.
        "concurrency": re.compile(
            # #12170: ENQUEUE_ / DEQUEUE_ are sync_locks' alone (rulings 2026-12-26 and 2026-12-29: a lock starts no work) and
            # `WAIT UP TO n SECONDS` is thread_sleeps'. Added: awaiting the tasks, a background job, the update task, the
            # parallel and application-job classes, and a GUI timer's start (a deliberate dual with thread_sleeps, 2026-12-11).
            r"\bSTARTING\s+NEW\s+TASK\b|(?<![\w-])WAIT\s+(?:FOR\s+(?:ASYNCHRONOUS\s+TASKS|MESSAGING\s+CHANNELS)|UNTIL)\b"
            r"|\bIN\s+UPDATE\s+TASK\b|\bVIA\s+JOB\b|\bCALL\s+FUNCTION\s+'JOB_(?:CLOSE|SUBMIT)'"
            r"|\bNEW\s+cl_abap_parallel\(|\bcl_apj_rt_api=>schedule_job\b|\b\w{0,40}timer\w{0,40}->run\b"
            r"|CALL\s+FUNCTION(?:\s+[^\s;](?:[^\n;]*[^\s;])?\s+IN\s+BACKGROUND\s+TASK|\s\n*[^\S\n]\s+IN\s+BACKGROUND\s+TASK)",
            re.I,
        ),
        # 16. ui_framework: UI / View Components. Screen programming and HTML viewers.
        "ui_framework": re.compile(
            r"\b(CALL\s+SCREEN|SELECTION-SCREEN|PARAMETERS|WDDOMODIFYVIEW|CL_GUI_HTML_VIEWER|CL_SALV_TABLE)\b",
            re.I,
        ),
        # 17. closures: Closures / Anonymous Functions. (ABAP lacks anonymous closures).
        "closures": None,
        # 18. globals: Global / Shared State. Global program data and the system registry.
        "globals": re.compile(r"\b(TABLES|STATICS|CLASS-DATA|SY-[A-Z0-9_]+)\b", re.I),
        # 19. decorators: Decorators / Annotations. CDS and class annotations.
        # auth_middleware (#12593): the AUTHORITY-CHECK statement, CALL TRANSACTION's WITH AUTHORITY-CHECK
        # (WITHOUT AUTHORITY-CHECK skips the check and is not a site), the standard AUTHORITY_CHECK function
        # modules, RAP's GET PERMISSIONS query and a CDS access-control GRANT SELECT ON at a line start (a lookbehind, not
        # `^`: CodeQL reads a caret in a later alternative as unmatchable).
        "auth_middleware": re.compile(
            r"(?<![\w-])AUTHORITY-CHECK[ \t\n]{1,80}OBJECT\b"
            r"|(?<![\w-])WITH[ \t\n]{1,80}AUTHORITY-CHECK\b"
            r"|(?<![\w-])CALL[ \t]{1,20}FUNCTION[ \t]{1,20}'(?:(?:SUSR_|VIEW_)?AUTHORITY_CHECK\w{0,30}|AUTHORIZATION_CHECK)'"
            r"|(?<![\w-])GET[ \t]{1,20}PERMISSIONS\b"
            r"|(?<![^\n])[ \t]{0,40}GRANT[ \t]{1,20}SELECT[ \t]{1,20}ON\b",
            re.I,
        ),
        "decorators": re.compile(r"@[A-Za-z0-9_.]+(?:\([^)]*\))?", re.I),
        # 20. generics: Generics / Type Parameters. Generic data references and field symbols.
        "generics": re.compile(
            r"\b(TYPE\s+ANY(?:\s+TABLE)?|TYPE\s+INDEX\s+TABLE|TYPE\s+STANDARD\s+TABLE|TYPE\s+REF\s+TO\s+DATA)\b",
            re.I,
        ),
        # 21. comprehensions: Iterators / Comprehensions. Modern constructor expressions.
        "comprehensions": re.compile(
            r"\b(?:VALUE|REDUCE|FILTER|CORRESPONDING|NEW)\s+(?:#\s*)?\(|\bFOR\s+[a-zA-Z_]\w*\s+IN\b",
            re.I,
        ),
        # 22. scientific: Numerical / Compute Libraries. Standard numerical built-ins.
        # #12170: the call form only; abs, round, ceil, floor and the primitive decfloat types are sites in no language
        # (rulings 2026-12-28). The random-number classes and SAP's chart engine are the platform's own libraries.
        "scientific": re.compile(
            r"(?<![\w>~-])(?:sqrt|log|log10|exp|ipow|a?sin|a?cos|a?tan|sinh|cosh|tanh)\(\s"
            r"|\bcl_abap_random(?:_\w{1,20})?=>\w|\bCALL\s+FUNCTION\s+'QF05_RANDOM\w{0,20}'"
            r"|\bNEW\s+cl_gui_chart_engine\(",
            re.I,
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto). RTTS and Dynamic assignment logic.
        "reflection_metaprogramming": re.compile(
            r"\b(CL_ABAP_TYPEDESCR|CL_ABAP_CLASSDESCR|ASSIGN\s+\([a-zA-Z0-9_-]+\)\s+TO|GENERATE\s+SUBROUTINE\s+POOL)\b"
            # #12170: the other descriptor classes, a member or type named at run time, DESCRIBE FIELD
            r"|\bcl_abap_(?:struct|table|data|elem|object|ref|intf|enum)descr=>\w|\bASSIGN\s+COMPONENT\b"
            r"|\bASSIGN\s+[\w<>~-]{1,80}(?:->|=>)\(|\bCALL\s+METHOD\s+(?:[\w<>~-]{1,80}(?:->|=>))?\("
            r"|\bCREATE\s+(?:OBJECT|DATA)\s+[\w<>~=/-]{1,120}\s+TYPE\s+(?:(?:STANDARD|SORTED|HASHED)\s+TABLE\s+OF\s+|TABLE\s+OF\s+)?"
            r"(?:\(|HANDLE\b)|(?<![\w-])DESCRIBE\s+FIELD\b",
            re.I,
        ),
        # 24. import: Dependency Inclusions. Includes and type pools.
        # #2875 contract C5: statement position (the word inside a template string is
        # prose); C3: `INCLUDE TYPE|STRUCTURE` binds a type's components, not a unit.
        "import": re.compile(
            r"^[ \t]*(?:INCLUDE(?![ \t]+(?:TYPE|STRUCTURE)\b)|TYPE-POOLS)[ \t]+[A-Za-z0-9_/<]", re.I | re.M
        ),
        "_dependency_capture": re.compile(r"^[ \t]*(?:INCLUDE|TYPE-POOLS)[ \t\n]+([A-Za-z0-9_/]+)", re.I | re.M),
        # 25. ownership: Authorship indicators.
        # #2882 contract: C1 the tag anchored to the `*`/`"` comment line; a person's name (`Tim Berners-Lee`) is not a rule
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:\*+|\x22+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt: The Promise. Future work markers.
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt: The Fracture. Admitted fragility or hacks.
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure: Map vs. Territory. Audit tags and architecture docs.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d+|spec|audit)\]|\b(?:WorldWideWeb|RFC|W3C|CERN|TBL|ENQUIRE)\b",
            re.I,
        ),
        # 31. ssr_boundaries: View Horizon. ICF and BSP request handlers.
        "ssr_boundaries": re.compile(
            r"\b(IF_HTTP_EXTENSION~HANDLE_REQUEST|CL_BSP_CONTEXT|CL_BSP_RUNTIME|IF_HTTP_REQUEST|IF_HTTP_RESPONSE|HTML_STRING)\b",
            re.I,
        ),
        # 32. events: Pub/Sub Network. Native OO event architecture.
        "events": re.compile(
            # #12170: a RAP business event, a workflow or background event, a messaging-channel producer, the GUI event dispatch
            r"\bRAISE\s+ENTITY\s+EVENT\b|\bcl_(?:batch_event|swf_evt_event)=>raise\b|\bcl_gui_cfw=>dispatch\b"
            r"|\bcl_a[mp]c_channel_manager=>create_message_producer\w{0,30}|\bCALL\s+FUNCTION\s+'(?:BP_EVENT_RAISE|SWE_EVENT_CREATE\w{0,30})'"
            r"|\b(RAISE\s+EVENT|SET\s+HANDLER)\b|FOR\s+EVENT(?:\s+[^\s;](?:[^\n;]*[^\s;])?\s+OF|\s\n*[^\S\n]\s+OF)",
            re.I,
        ),
        # 33. dependency_injection: Inversion of Control. BAdIs and Test Doubles.
        "dependency_injection": re.compile(r"\b(GET\s+BADI|CALL\s+BADI|CL_BADI_BASE|CL_ABAP_TESTDOUBLE)\b", re.I),
        # 34. macros: Preprocessor Hooks. ABAP macro definitions.
        "macros": re.compile(
            r"^[ \t]*DEFINE\s+[a-zA-Z0-9_-]+\.|^[ \t]*END-OF-DEFINITION\s*\.",
            re.I | re.M,
        ),
        # 35. pointers: Memory Map. Field-Symbols and data references.
        "pointers": re.compile(r"<[A-Za-z0-9_-]+>|->\*|\b(?:GET\s+REFERENCE\s+OF|REF\s+TO)\b", re.I),
        # 36. memory_alloc: Manual Memory Management. Heap allocations.
        # #12170: FREE / CLEAR release and are cleanup's alone (ruling 2026-12-29); CREATE OBJECT constructs an ordinary object
        # in a garbage-collected language (ruling 2026-12-27).
        "memory_alloc": re.compile(r"\bCREATE\s+DATA\b", re.I),
        # 37. inline_asm: Bare Metal.
        "inline_asm": None,
        # serialization_parsing (#12594): CALL TRANSFORMATION (XSLT or Simple Transformation between ABAP data and XML / JSON),
        # SAP's /UI2/CL_JSON and the XCO JSON library, at the call.
        "serialization_parsing": re.compile(
            r"(?<![\w-])CALL\s+TRANSFORMATION\b"
            r"|/ui2/cl_json=>(?:serialize|deserialize|generate)\b"
            r"|\bxco_(?:cp_)?json=>data->from_(?:abap|string)\b",
            re.I,
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry: Professional diagnostics.
        # #12170 (ruling 2026-12-27, #12194): the call that records. Creating the log (BAL_LOG_CREATE, cl_bali_log=>create) or
        # an item for it (cl_bali_*_setter=>create) is setup.
        "telemetry": re.compile(
            r"\bCALL\s+FUNCTION\s+'BAL_(?:LOG_(?:MSG_(?:ADD|ADD_FREE_TEXT|CUMULATE|REPLACE)|EXCEPTION_ADD)|DB_SAVE)'"
            r"|\b\w{0,40}log\w{0,40}->add_item\b|\bcl_bali_log_db=>",
            re.I,
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs): Standard output.
        # #12170: `WRITE a TO b` formats into a variable and prints nothing (state_mutation's). The ADT console and
        # cl_demo_output are the modern printers.
        "debug_prints": re.compile(
            rf"^[ \t]*(WRITE)\b(?!{_STMT}{{0,300}}?\sTO\s)"
            r"|\bcl_demo_output=>(?:display|write)\w{0,20}|(?<![\w-])(?:out|\w{0,40}console\w{0,40})->write(?:_data|_text)?\(",
            re.I | re.M,
        ),
        # 40. explicit_casts (Explicit Type Casting): "Trust Me" Tax. Explicit casting and conversions.
        "explicit_casts": re.compile(
            r"\b(?:CAST|CONV|EXACT)\s*[a-zA-Z0-9_~-]*\s*#?\s*\(|ASSIGNING\s+<[^>]+>\s+CASTING"
            r"|^[ \t]*[a-z_<][\w>~=/-]{0,120}[ \t]*\?=[ \t]"  # #12170: the down-cast operator, CAST's older spelling
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\bcl_abap_codepage=>convert_(?:to|from)\b|\bcl_bcs_convert=>(?:string_to_(?:xstring|solix)|xstring_to_string|solix_to_string)\b|\bcl_abap_conv_codepage=>create_(?:in|out)\b"
            r"|\bCALL\s+FUNCTION\s+'SCMS_(?:STRING_TO_XSTRING|XSTRING_TO_STRING|BINARY_TO_STRING|STRING_TO_BINARY)'"
            # #12203: the statement and function forms. `CONVERT TEXT .. INTO SORTABLE CODE` builds a sort key: not counted.
            r"|\bASSIGN\b[^.\n]{1,160}?\bCASTING\b"
            r"|(?<![^\n])[ \t]*(?:UN)?PACK\b(?!-)[^.\n]{1,160}?[ \t]TO\b"
            r"|(?<![^\n])[ \t]*CONVERT[ \t]+(?:DATE|TIME[ \t]+STAMP|UTCLONG)\b"
            r"|(?<![^\n])[ \t]*MOVE[ \t]+EXACT\b"
            r"|(?<![^\n])[ \t]*MOVE\b(?!-)[^.\n]{1,160}?[ \t]\?TO\b"
            r"|\bCALL\s+FUNCTION\s+'CONVERSION_EXIT_[A-Z0-9_]{1,30}_(?:INPUT|OUTPUT)'"
            r"|\bcl_abap_conv_(?:in|out)_ce=>(?:create|uccp|uccpi)\b",
            re.I | re.M,
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort) Aborting execution or error messages.
        "panics_and_aborts": re.compile(
            r"\b(?:RAISE\s+(?:RESUMABLE\s+)?EXCEPTION|LEAVE\s+PROGRAM)\b"
            # #12170: the MESSAGE arm ended in `\b` after a quote and never fired; type A aborts as X does; INTO only formats.
            # Also a classic exception, a short dump, THROW in an expression, and ABAP Unit's fail / abort (2026-12-11).
            rf"|(?<![\w-])MESSAGE\s(?:(?=[eax]\d{{3}}\()(?!{_STMT}{{0,300}}?\sINTO\s)"
            rf"|(?!{_STMT}{{0,300}}?\sINTO\s)(?={_STMT}{{0,300}}?\s(?:TYPE\s+'[AEX]'|RAISING\s)))"
            r"|(?<![\w-])RAISE\s+(?:SHORTDUMP\b|(?!(?:EVENT|ENTITY|EXCEPTION|RESUMABLE|SHORTDUMP)\b)\w{1,60}\s*\.)"
            r"|(?<![\w-])THROW\s+(?:RESUMABLE\s+|SHORTDUMP\s+)?[\w/]{1,60}\(\s|\bcl_abap_unit_assert=>(?:fail|abort)\b",
            re.I,
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay) Thread sleep.
        # #12170: every timed WAIT (`WAIT UNTIL c UP TO n SECONDS`), the sleep function modules, and a GUI timer's start
        "thread_sleeps": re.compile(
            r"(?<![\w-])WAIT\s(?:[^.']|'[^'\n]{0,200}'){0,300}?\bUP\s+TO\b|\bCALL\s+FUNCTION\s+'(?:ENQUE_SLEEP|RZL_SLEEP)'"
            r"|\b\w{0,40}timer\w{0,40}->run\b",
            re.I,
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(r"\b(BIT-AND|BIT-OR|BIT-XOR|BIT-NOT)\b", re.I),
        # 44. sync_locks (Resource Management & Stability)
        # BUG FIX (Rule 9, mirror case): see the matching fix in
        # `concurrency` above -- the trailing `\b` right after `_` could
        # never fire since real function-module names always continue
        # with more word characters (ENQUEUE_FOO).
        "sync_locks": re.compile(r"\bCALL\s+FUNCTION\s+['`](?:ENQUEUE_|DEQUEUE_)|\b(?:ENQUEUE_|DEQUEUE_)", re.I),
        # 45. immutability_locks (Immutability (const/readonly/final)) Immutability (constants).
        "immutability_locks": re.compile(
            r"\b(CONSTANTS|READ-ONLY)\b", re.I
        ),  # #2772 C2: FINAL locks a class against subclassing, not data against mutation
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"^[ \t]*(FREE|CLEAR|CLOSE\s+DATASET)\b(?![ \t]+FOR\b)|^[ \t]*REFRESH:?[ \t]+[\w<>-]{1,80}\s*[.,]"
            # #12170: closing a cursor or connection, removing a file or database rows (#2843)
            r"|^[ \t]*(?:CLOSE\s+CURSOR|DELETE\s+DATASET|DELETE\s+FROM)\b|->close\(\s|\bCALL\s+FUNCTION\s+'RFC_CONNECTION_CLOSE'"
            r"|\bcl_gui_frontend_services=>(?:file|directory)_delete\b",
            re.I | re.M,
        ),  # #2888 C1: `clear FOR zif~clear` on an ALIASES continuation line declares an alias
        # #12595: a site that runs or builds a regular expression: FIND / REPLACE with REGEX or PCRE, a built-in string function
        # given `regex =` / `pcre =`, the ABAP SQL *_REGEXPR functions, and CL_ABAP_REGEX / CL_ABAP_MATCHER (built and run: two
        # sites, as java). Known gap: `->match( )`, `->find_all( )` and `->replace_all( )` share their names with other APIs.
        "regex_execution": re.compile(
            r"(?<![\w-])(?:FIND|REPLACE)[ \t\n]{1,80}(?:(?:(?:FIRST|ALL)[ \t\n]{1,80})?(?:OCCURRENCES?|OCCURENCES?)[ \t\n]{1,80}OF[ \t\n]{1,80})?"
            r"(?:REGEX|PCRE)(?![\w-])"
            r"|(?<![\w>~-])(?:matches|match|contains|count|find|find_end|replace|substring|substring_after|substring_before|substring_from|substring_to)"
            r"\((?:[^()]|\([^()]{0,80}\)){0,200}?(?<![\w-])(?:regex|pcre)[ \t\n]{0,20}=(?!>)"
            r"|\b(?:like_regexpr|locate_regexpr|occurrences_regexpr|replace_regexpr|substring_regexpr)[ \t]{0,20}\("
            r"|\bcl_abap_regex=>create_(?:pcre|posix|xpath2|xsd)\b|\bcl_abap_matcher=>(?:create|create_pcre|matches|contains)\b"
            r"|\bNEW[ \t\n]{1,80}cl_abap_regex[ \t]{0,20}\(|\bTYPE[ \t\n]{1,80}cl_abap_regex[ \t\n]{1,80}EXPORTING\b"
            r"|->(?:create_matcher|find_next|replace_next|replace_found)[ \t]{0,20}\(",
            re.I,
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"\b(PRIVATE\s+SECTION|PROTECTED\s+SECTION)\b", re.I),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(r"\bFOR\s+EVENT(?:\s+[^\s;](?:[^\n;]*[^\s;])?\s+OF\b|\s\n*[^\S\n]\s+OF\b)", re.I),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(IGNORE)\b", re.I),
    },
}
