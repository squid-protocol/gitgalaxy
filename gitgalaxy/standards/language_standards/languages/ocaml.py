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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START, SMALL

from .._shared_patterns import CALLS_OUT_OCAML, GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT
from .._tree_and_bytes import SETID_OCTAL

# A value name starts with a lowercase letter or `_` (a capital is a constructor or module); `'` may continue it.
_VALUE = r"[" + SMALL + r"][" + ID_CONTINUE + r"']*"
# Any name, for a module / type / class / exception.
_NAME = r"[" + ID_START + r"][" + ID_CONTINUE + r"']*"
# `let` / `let rec` / `and`, never `rec` itself as the bound name.
_BINDER = r"^(?:let|and)[ \t]+(?:rec[ \t]+)?(?!rec\b)"
# The same, at any indentation (func_start only: args and the rest keep the column-0 reading).
# #11125: `let[@inline] f`, `let[@inline always] rec f` carry an attribute between the keyword and the name; an `and type`
# / `and module` is a constraint of a signature (`with type t := u and type v := w`), never a binding.
_BINDER_ANY_DEPTH = r"^[ \t]*(?:let|and)(?:\[@[^\]\n]{0,60}\])?[ \t]+(?:rec[ \t]+)?(?!rec\b|type\b|module\b)"
# A binding's name: a value, or a parenthesised operator (`let ( >>| ) t f =`, `let ( && ) a b =`).
_FUNC_NAME = _VALUE + r"|\([ \t]*[!$%&*+\-./:<=>?@^|~]{1,6}[ \t]*\)"
# One parameter: `x`, `(x : int)`, `~lbl`, `~lbl:x`, `?(opt = 1)`, `~(x : t)`.
_PARAM = r"[~?]?(?:\([^()\n]+\)|[^\s=:|()~?]+)(?::(?:\([^()\n]+\)|[^\s=:|()~?]+))?"

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "OCaml 5 (modules and functors, GADTs, effects, Dune/opam, ppx, Lwt / Eio)",
        "last_updated": "2026-11-11",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # Implementation, interface, lexer and Menhir grammar. `.ml` is not claimed by another profile.
    "extensions": [".ml", ".mli", ".mll", ".mly"],
    "exact_matches": [],
    # `dune-project` / `dune` / `*.opam` anchor an OCaml project.
    "discriminators": [".mli", ".opam", "dune-project", "dune"],
    "shebangs": ["ocaml", "ocamlrun", "ocamlscript"],
    # #9303: `(* ... *)` nested block comments (`(** ... *)` doc comments included) go to the comment stream via
    # the `recursive_block_ml` family. `import_capture_blank` keeps an `open` in a comment from being an import.
    "lexical_family": "recursive_block_ml",
    # #6572: an `open` / `include` inside `(* ... *)` (one level, capped, so linear) holds no import.
    "import_capture_blank": r"\(\*(?:[^*]|\*(?!\)))" + r"{0,20000}\*\)",
    # OCaml module names are capitalized (`Cmdliner_cmd`) while files on disk are lowercase (`cmdliner_cmd.ml` + `.mli`).
    # A `.ml`/`.mli` pair is one module; prefer `.ml` when both exist. Dotted `open Mod.Sub` resolves `Mod`.
    "case_insensitive_imports": True,
    "module_level_unit": True,
    "import_target_langs": frozenset({"ocaml"}),
    "import_preferred_ext": ".ml",
    "import_module_first_segment": True,
    "rules": {
        # #10702: application by juxtaposition, `|>` and `@@`.
        "calls_out": CALLS_OUT_OCAML,
        # A keyword, `->` or `|` inside a string literal is not a decision.
        "_scope_filters": {"branch": "outside_literals"},
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: if, match, guards, loops, `try`, `function`, and match ARMS (a leading `|` whose line carries the
        # arrow; a variant constructor `| A of int` has none).
        "branch": re.compile(
            # #12170: `try` guards a region and decides nothing (branch contract C1); it is safety's.
            r"\b(?:if|match|when|while|for|function)\b|^[ \t]*\|(?![|\]}])[^\n]*->",
            re.M,
        ),
        # #12592: `&&` / `||` as whole operator tokens (not `|||`, `||>` or `[||]`), and `or`, deprecated in OCaml 4
        # but still in older code. An operator named as a value, `( && )` / `(or)`, evaluates nothing.
        "short_circuit": re.compile(
            r"(?<![!$%&*+\-./:<=>?@^|~])(?:&&|(?<!\[)\|\||(?<=\[)\|\|(?!\])|(?<![\w'`?])or(?![\w']))"
            r"(?![!$%&*+\-./:<=>?@^|~}])(?![ \t]{0,4}\))"
        ),
        # args: group 1 is the curried parameter list of a binding that takes at least one parameter.
        "args": re.compile(
            _BINDER + _VALUE + r"[ \t]+(" + _PARAM + r"(?:[ \t]+" + _PARAM + r")*)[ \t]*(?::[^=\n]{0,200})?=(?!=)",
            re.M,
        ),
        "_args_pattern_list_groups": {1},
        "structural_boundaries": re.compile(
            r"\b(?:module|type|let|in|and|val|external|exception|open|include|struct|sig|end|begin|match|with"
            r"|function|class|object|functor)\b"
        ),
        # func_start: a `let` / `let rec` / `and` binding, at any indentation, that takes a parameter (`let f x =`,
        # `let f ~lbl (x : t) =`) or is bound straight to `fun` / `function` (`let f = fun x ->`). A bare
        # `let x = 1`, `let x : int = 3`, `let () =` and `let _ =` are values. #11125: a binding in a `struct` body or a
        # local `let f x = ... in` is a named function like a column-0 one (the contract counts a nested function);
        # it was column-0 only (recall 0.512). The `val` of an interface is not a unit yet.
        # Also a unit: an attribute after the keyword (`let[@inline] f x`), a parenthesised operator name
        # (`let ( >>| ) a b =`), a name with its parameters on the next line, and `let f : type a. ... =`. `and type` /
        # `and module` are signature constraints, not bindings.
        "func_start": re.compile(
            _BINDER_ANY_DEPTH
            + r"("
            + _FUNC_NAME
            + r")(?=[ \t]+[~?(\[{"
            + SMALL
            + r"]|[ \t]*\n[ \t]*[~?(\[{"
            + SMALL
            + r"]|(?:[ \t]*\n)?[ \t]*:[ \t]*type\b|[ \t]*(?::[^=\n]{0,200})?=[ \t]*(?:fun|function)\b)",
            re.M,
        ),
        # class_start: `module X`, `module type S`, `module rec`, `type t` (with parameters `'a t`, `('a, 'b) t`),
        # `class c`, `class type c`, `exception E`.
        "class_start": re.compile(
            r"^[ \t]*(?:module[ \t]+(?:rec[ \t]+|type[ \t]+)?|exception[ \t]+"
            r"|class[ \t]+(?:(?:virtual|type)[ \t]+)*(?:\[[^\]\n]{0,100}\][ \t]+)?"
            r"|type[ \t]+(?:nonrec[ \t]+)?(?:'[a-z_]\w{0,60}[ \t]+|\([^()\n]{0,200}\)[ \t]+)?)"
            r"(" + _NAME + r")",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(
            # #12170: also `assert` (C1 in every language, ruling 2026-12-28), the handled-failure arms `Error e ->` and `exception E ->`, and an installed
            # signal or uncaught-exception handler.
            r"\btry\b|\b(?:List\.find_opt|Hashtbl\.find_opt|Option\.(?:value|bind|map|fold|join|is_some)"
            r"|Result\.(?:bind|map|map_error|value))\b|\bNone[ \t]*->|\b[a-z_]\w*_opt\b"
            r"|\bassert\b(?![ \t]+false\b)(?=[ \t]*[(!\w])|\bError[ \t]+(?:[a-z_][\w']{0,60}|\([^()\n]{0,120}\)|`\w{1,60})[ \t]*->"
            r"|\|[ \t]*exception[ \t]+[\w(]|\bSys\.(?:set_signal|signal)\b|\bset_uncaught_exception_handler\b"
        ),
        "safety_bypasses": re.compile(
            # #12170: also `Result.get_ok`, a handler that drops every exception (`with _ -> ()`) and an `Error _ -> ()` arm.
            r"\b(?:Obj\.(?:magic|repr|obj)|Option\.get|Result\.get_(?:ok|error)|List\.(?:hd|tl|nth)|Array\.unsafe_(?:get|set)"
            r"|(?:String|Bytes)\.unsafe_\w+|Marshal\.from_\w+)\b|\bassert[ \t]+false\b|^[ \t]*\[@@@(?:ocaml\.)?warning\b"
            r"|\[@(?:ocaml\.)?warning[ \t]+\"-"
            r"|\bwith\s{1,80}(?:\|[ \t]*)?_\w*[ \t]*->\s{0,80}(?:\(\)|None\b|false\b|\"\")|\bError[ \t]+_\w*[ \t]*->\s{0,80}\(\)",
            re.M,
        ),
        "high_risk_execution": re.compile(
            # #12170: a command run on an argument, not `Sys.command` passed as a value (C2); also `exit n`, `Unix._exit`, a signal sent and a C library loaded.
            r"\b(?:Sys\.command|Unix\.(?:exec\w*|system|open_process\w*|create_process\w*|_exit|kill)|Dynlink\.loadfile\w*"
            r"|Dl\.dlopen)\b(?![ \t]*(?:in\b|;|\)|$))|\bToploop\.\w+\b"
            r"|(?<![\w.'#~?])(?:Stdlib\.)?exit(?=[ \t]+(?!(?:in|with|then|and|of|do|else)\b)[\w(!])"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<!let )(?<!rec )(?<!and )(?<!val )\brm_rf(?=[ \t]+[\w(\"~])|\b(?:FileUtil\.rm|OS\.(?:Dir|Path)\.delete)\b[^\n;]{0,120}?~recurse:true\b"
            r"|\bUnix\.f?chmod\b[^\n;]{0,120}?" + SETID_OCTAL
        ),
        "io": re.compile(
            # #12170: a write to `stdout` / `stderr` is debug_prints' alone (ruling 2026-12-27). Also directory and file-status calls and Sqlite3
            # statements.
            r"\b(?:open_in(?:_bin)?|open_out(?:_bin)?|input_line|input_char|input_value|really_input(?:_string)?|read_line|In_channel\.\w+|Out_channel\.\w+"
            r"|(?:output_string|output_char|output_bytes|output_value)\b(?![ \t]+(?:stdout|stderr)\b)"
            r"|Unix\.(?:openfile|read|write|single_write|socket|connect|bind|listen|accept|send|recv|sendto|recvfrom|opendir|readdir|mkdir|stat|lstat|rename|truncate|ftruncate)"
            r"|Sys\.(?:readdir|file_exists|is_directory|rename|mkdir)|Sqlite3\.(?:exec\w*|step|db_open|iter|fold)"
            r"|Lwt_io\.\w+|Lwt_unix\.\w+|Eio\.(?:Path|Flow|Net)\.\w+)\b"
        ),
        "api": re.compile(
            r"\b(?:Cohttp\w*\.\w+|Dream\.(?:get|post|put|delete|patch|router|run|scope)|Opium\.\w+|Piaf\.\w+"
            r"|Resto\w*\.\w+|Httpaf\.\w+|H2\.\w+)\b"
        ),
        "state_mutation": re.compile(
            # #12170: also queue, stack and atomic-cell writes. #11125: the in-place functions of those stdlib
            # modules in full, with the `Labels` twins of Array and Bytes.
            r"<-(?![-<])|:=(?!=)|\b(?:incr|decr)\b"
            r"|\b(?:Hashtbl\.(?:add|add_seq|replace|replace_seq|remove|reset|clear|filter_map_inplace)"
            r"|Array(?:Labels)?\.(?:set|unsafe_set|fill|blit|sort|stable_sort|fast_sort|map_inplace|mapi_inplace|shuffle)"
            r"|Bytes(?:Labels)?\.(?:set|unsafe_set|fill|unsafe_fill|blit|unsafe_blit|blit_string|unsafe_blit_string"
            r"|set_(?:u?int(?:8|16_[lbn]e)|int(?:32|64)_[lbn]e|utf_(?:8|16[bl]e)_uchar))"
            r"|Buffer\.(?:add_\w+|blit|clear|reset|truncate)"
            r"|Queue\.(?:push|add|add_seq|pop|take|take_opt|drop|clear|transfer)"
            r"|Stack\.(?:push|add_seq|pop|pop_opt|drop|clear)"
            r"|Atomic\.(?:set|exchange|compare_and_set|fetch_and_add|incr|decr))\b"
        ),
        "dead_code": re.compile(r"^[ \t]*\(\*[ \t]*(?:let|open|module|include|type|print_\w+|Printf\.printf)\b", re.M),
        # doc: `(** ... *)` doc comments (not the empty `(**)`) and `[@@ocaml.doc` attributes.
        "doc": re.compile(r"\(\*\*(?![*)])|\[@@?ocaml\.doc\b"),
        "test": re.compile(
            # #12170: also OUnit's `>::` / `>:::` case and suite operators and its `bracket` fixtures.
            r"\b(?:Alcotest|OUnit2?|QCheck2?|Crowbar)\b|\blet%(?:test|expect_test|test_unit)\b|%expect_test\b|\[%expect\b"
            r"|\bassert_equal\b|>:::?|(?<![\w.'])bracket(?:_tmpfile|_tmpdir)?(?=[ \t]+[a-z(][\w' .]{0,80}[ \t][a-z(])"
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170: a lock, a condition or an atomic cell is sync_locks' (reading of 2026-12-26), and `Thread.delay` only blocks (thread_sleeps').
            r"\b(?:Thread\.(?!delay\b|self\b|id\b)\w+|Domain\.\w+|Event\.\w+"
            r"|Lwt\.(?:async|join|pick|choose|bind|both)|Lwt_main\.run|Eio\.(?:Fiber|Domain|Switch)\.\w+"
            r"|Effect\.\w+|Async\.\w+)\b|\blet%lwt\b|\blet\*"
        ),
        "ui_framework": re.compile(
            r"\b(?:GMain|GtkMisc|Lablgtk\w*|Dom_html|Brr\.\w+|Incr_dom\.\w+|Bonsai\.\w+|Vdom\.\w+|Notty\.\w+|Minttea\.\w+)\b"
        ),
        "closures": re.compile(r"\bfun\b|\bfunction\b"),
        "globals": re.compile(
            r"^let[ \t]+" + _VALUE + r"[ \t]*(?::[^=\n]*)?=[ \t]*ref\b|\bSys\.getenv(?:_opt)?\b", re.M
        ),
        "decorators": re.compile(r"\[@{1,3}[a-z_][a-z_.]*"),
        "generics": re.compile(r"(?<![\w'])'[a-z_]\w{0,40}(?!['\w])"),
        "comprehensions": re.compile(
            r"\b(?:List|Array|Seq|Hashtbl|Option|Result)\."
            r"(?:map|mapi|map2|filter|filter_map|fold_left|fold_right|fold|iter|iteri|concat_map|flat_map|exists|for_all)\b"
        ),
        "scientific": re.compile(
            # #12170: the elementary functions of Stdlib applied in an expression, `Float`'s logs and constants, `Random` and `Complex`;
            # `Float.abs` is a utility, never a site (ruling 2026-12-28).
            r"\b(?:Owl\w*|Lacaml\w*|Bigarray|Gsl\w*)\b|\bFloat\.(?:sqrt|cbrt|exp2?|expm1|log|log2|log10|log1p|pow|a?sinh?|a?cosh?|a?tanh?|atan2|hypot|pi|erfc?)\b"
            r"|\b(?:Random|Complex)\.(?:State\.)?(?!t\b)[a-z]\w*|^[ \t]*open[ \t]+Complex\b"
            r"|(?<![\w.'#~?])(?<!let )(?<!and )(?<!val )(?:sqrt|log10|log1p|expm1|a?sinh?|a?cosh?|a?tanh?|atan2|hypot)(?=[ \t]+[\w(!~])|(?<=[*+/-]\. )(?:exp|log)(?=[ \t]+[\w(!~])",
            re.M,
        ),
        "reflection_metaprogramming": re.compile(
            # #12170: also a ppx rewriter's own definitions.
            r"\b(?:Obj\.\w+|Marshal\.\w+|Dynlink\.\w+|Toploop\.\w+|Printexc\.\w+|(?:Ppxlib\.)?(?:Extension\.(?:V\d\.)?declare\w*|Driver\.(?:V\d\.)?register_transformation\w*|Deriving\.add))\b|\[%+[a-z_]"
        ),
        "import": re.compile(r"^[ \t]*(?:open!?|include)[ \t]+[A-Z]|^#(?:require|use|load)\b", re.M),
        # Group 1 is a module path (`open Core.Std`, `include Foo_bar`), group 2 a toplevel directive's string
        # (`#require "lwt"`).
        "_dependency_capture": re.compile(
            r"^[ \t]*(?:let[ \t]+)?(?:open!?|include)[ \t]+("
            + r"[A-Z]["
            + ID_CONTINUE
            + r"']*(?:\.[A-Z]["
            + ID_CONTINUE
            + r"']*)*)|^#(?:require|use|load)[ \t]+\"([^\"\n]+)\"",
            re.M,
        ),
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)\(\*+[ \t]*(?:@author|Authors?|Created[ \t]+by|Maintainers?|Owners?)[ \t]*+:?[ \t]*+(\S(?:[ \t]*+(?!(?:\*\))?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*\))?[ \t]*+$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "events": re.compile(
            # #12170: also the Core Bus, AMQP, Kafka and Redis client calls.
            r"\b(?:Lwt_condition\.\w+|Event\.\w+|React\.\w+|Lwt_react\.\w+"
            r"|Bus\.(?:write|create)|Amqp_client\w*\.\w+\.(?:connect|open_channel|publish)|Kafka\w*\.(?:new_producer|new_consumer|produce\w*)|Redis\w*\.(?:\w+\.)?publish)\b"
        ),
        "dependency_injection": re.compile(r"\bfunctor\b|^[ \t]*module[ \t]+[A-Z]\w*[ \t]*\([A-Z]\w*[ \t]*:", re.M),
        "macros": re.compile(r"\[%+[a-z_][\w.]*|\{%[a-z_]\w*|\blet%\w+"),
        # #11125: Ctypes' pointer API. A `ref` cell is a safe reference, `Obj.magic` a safety bypass, `Ctypes.int` a type.
        "pointers": re.compile(
            r"\bCtypes\.(?:CArray\.start|ptr|ptr_opt|addr|allocate|allocate_n|from_voidp|to_voidp|null|is_null"
            r"|ptr_of_raw_address|raw_address_of_ptr|ptr_compare|ptr_diff|string_from_ptr)\b"
            r"|\bCArray\.start\b|(?<![.\w'])(?:from_voidp|to_voidp|ptr_of_raw_address|raw_address_of_ptr)\b"
            r"|!@|<-@|\+@|-@(?!>)|\|->"
        ),
        "memory_alloc": re.compile(
            r"\b(?:Bytes\.(?:create|make|extend)|Array\.(?:make|create_float|init)|Buffer\.create"
            r"|Bigarray\.\w+\.create|Gc\.\w+|Hashtbl\.create|Weak\.create|Ephemeron\.\w+)\b"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27): `Logs.set_level` and `Prometheus.Counter.v` do not. Also Async's `Log.Global`.
            r"\b(?:Logs(?:_lwt)?\.(?:app|err|warn|info|debug|msg|kmsg|on_error\w*)|Log\.(?:Global\.)?(?:info|debug|warn|err|error|app|printf|string|sexp)"
            r"|Lwt_log\w*\.(?:(?:debug|info|notice|warning|error|fatal|log)\w*)"
            r"|Prometheus\.(?:Counter|Gauge|Summary|Histogram|DefaultHistogram)\.(?:inc|inc_one|dec|dec_one|set|observe|time|track_inprogress)|Opentelemetry\w*\.\w+)\b"
        ),
        "debug_prints": re.compile(
            # #12170: every Stdlib console printer, and a write addressed to `stdout` / `stderr`.
            r"\b(?:Printf\.(?:printf|eprintf)|Format\.(?:printf|eprintf|print_\w+)|Fmt\.(?:pr|epr)|Printexc\.print_backtrace)\b"
            r"|\b(?:print|prerr)_(?:endline|string|newline|int|float|char|bytes)\b"
            r"|\b(?:output_string|output_char|output_bytes|(?:Printf\.)?fprintf)[ \t]+(?:stdout|stderr)\b|(?<![\w.'])e?printf(?=[ \t]+\")"
        ),
        "explicit_casts": re.compile(
            r"\b(?:int_of_\w+|float_of_\w+|string_of_\w+|bool_of_string(?:_opt)?|char_of_int|Int\.(?:of_string(?:_opt)?|to_string)"
            r"|Float\.(?:of_int|to_int|of_string(?:_opt)?)|Int64\.of_\w+|Int32\.of_\w+|Obj\.magic|truncate)\b"
            # #12203: the standard modules' other `of_`/`to_` conversions, character codes, and a `:>` coercion.
            r"|\b(?:Bool|Char|Int|Int32|Int64|Nativeint|Float)\.(?:of|to)_(?:bool|char|int|int32|int64|nativeint|float|string)(?:_opt)?\b"
            r"|\bChar\.(?:code|chr)\b|\b(?:Array|List|Seq|String|Bytes|Hashtbl)\.(?:of|to)_(?:list|array|seq)\b|:>"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|\b(?:Bytes\.(?:unsafe_)?(?:of|to)_string|String\.(?:of|to)_bytes)\b"
        ),
        "panics_and_aborts": re.compile(
            # #12170: also a re-raise with its backtrace and a test's failure call.
            r"\b(?:failwith|invalid_arg|raise|raise_notrace|raise_with_backtrace|exit|Stdlib\.exit|Unix\._exit|Alcotest\.(?:fail|failf)|assert_failure)\b|\bassert[ \t]+false\b"
        ),
        # #3641: possessive blanks around the optional `(`: linear, same matches
        "thread_sleeps": re.compile(
            # #12170: any argument, not only a digit; also `Unix.select` on no descriptor (the portable sub-second sleep) and the timers
            # (ruling 2026-12-11).
            r"\b(?:Unix\.(?:sleepf?|alarm|setitimer)|Thread\.delay|Lwt_unix\.(?:sleep|timeout|with_timeout)|Eio\.Time\.(?:sleep|sleep_until|with_timeout\w*)"
            r"|Async\.after|Clock(?:_ns)?\.(?:after|at|every|run_after|run_at|with_timeout))\b(?=[ \t]++[^\s;)])|\bUnix\.select[ \t]++\[\][ \t]++\[\][ \t]++\[\]"
        ),
        "bitwise_ops": re.compile(r"\b(?:land|lor|lxor|lnot|lsl|lsr|asr)\b"),
        "sync_locks": re.compile(
            # #12202: mutex, condition, semaphore and atomic operations of the stdlib, Lwt and Eio. `.create` / `.make` build one, no site.
            r"\b(?:Mutex\.(?:lock|unlock|protect|try_lock|use_rw|use_ro)|Condition\.(?:wait|signal|broadcast|await(?:_no_mutex)?|loop_no_mutex)"
            r"|Semaphore\.(?:(?:Counting|Binary)\.)?(?:acquire|release|try_acquire)"
            r"|Atomic\.(?:get|set|exchange|compare_and_set|fetch_and_add|incr|decr)"
            r"|Lwt_mutex\.(?:lock|unlock|with_lock)|Lwt_condition\.(?:wait|signal|broadcast(?:_exn)?))\b"
        ),
        "immutability_locks": None,  # #11125 C4: ocaml bindings, records and strings are immutable by default (`mutable` / `ref` / `Bytes` opt in); `private` restricts construction and `Bytes.to_string` is a copy. Stated absence.
        "cleanup": re.compile(
            # #12170: also directory handles and file removal. `Gc.finalise` registers a finalizer and releases nothing.
            r"\b(?:close_in(?:_noerr)?|close_out(?:_noerr)?|Fun\.protect|Unix\.(?:close|closedir|unlink|rmdir)|Lwt_unix\.(?:close|unlink|rmdir)|Lwt_io\.close|at_exit"
            r"|Sys\.(?:remove|rmdir)|In_channel\.close|Out_channel\.close|with_open_\w+)\b|~finally\b"
        ),
        "encapsulation": re.compile(r"\bsig\b|^[ \t]*module[ \t]+type\b|=[ \t]*private\b", re.M),
        "listeners": re.compile(
            r"\b(?:Unix\.(?:listen|accept)|Lwt_unix\.(?:listen|accept)|Eio\.Net\.(?:listen|accept\w*|run_server)"
            r"|Dream\.run|Lwt_io\.establish_server\w*|Cohttp_lwt_unix\.Server\.create)\b"
            # #12201: signal, exit and exception hooks, subscriptions and toolkit / DOM connects.
            r"|\bSys\.(?:set_signal|signal)\b(?![ \t]{1,8}[\w.]{1,40}[ \t]{1,8}(?:Sys\.)?Signal_(?:ignore|default)\b)"
            r"|\b(?:Lwt_unix\.on_signal(?:_full)?|Printexc\.set_uncaught_exception_handler"
            r"|Signal\.(?:Safe\.)?handle|Shutdown\.at_shutdown|[A-Z]\w{0,40}\.subscribe(?:_exn)?|addEventListener)\b"
            r"|(?<!let )(?<!val )(?<!and )(?<![\w'])at_exit(?![\w'])(?=[ \t\n]{1,8}[\w(])"
            r"|#connect#[a-z_]{1,40}|##\.on[a-z]{3,30}[ \t]{0,4}:=(?![ \t]{0,4}Dom(?:_html)?\.no_handler)"
        ),
        "test_skip": re.compile(r"\bAlcotest\.skip\b|\btest_case_skip\b|\bskip_if\b|\[@tags[ \t]+\"disabled\"\]"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (OCaml specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:Jwto?|Jose|Bcrypt|Argon2|Oauth2?\w*|Mirage_crypto\w*|X509|Dream\.(?:session|csrf)\w*)\b"
        ),
        "serialization_parsing": re.compile(
            r"\b(?:Yojson|Ezjsonm|Jsonm|Sexplib\d*|Sexp|Marshal|Atdgen|Bin_prot|Xmlm|Csv|Angstrom|Cbor)\b"
            r"|\[@@deriving[ \t]+[^\]\n]{0,100}(?:yojson|sexp|bin_io|protobuf)"
        ),
        "regex_execution": re.compile(
            r"\b(?:Str\.\w+|Re\.(?:Perl|Posix|Pcre|Str|compile|exec\w*|execp|replace\w*|split|matches|all)|Re2\.\w+"
            r"|Pcre\.\w+)\b"
        ),
        "time_date_logic": re.compile(
            r"\b(?:Unix\.(?:time|gettimeofday|gmtime|localtime|mktime)|Ptime\w*\.\w+|Sys\.time|Mtime\w*\.\w+"
            r"|Timedesc\.\w+|Time_ns\.\w+|Eio\.Time\.\w+|Calendar\w*\.\w+)\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(?:Grpc\w*\.\w+|Capnp\w*\.\w+|Async_rpc\w*\.\w+|Rpc\.\w+|Unix\.(?:pipe|socketpair)"
            r"|Lwt_unix\.(?:pipe|socketpair)|Zmq\w*\.\w+)\b"
        ),
        "system_config_mutation": re.compile(
            r"\b(?:Unix\.(?:putenv|chdir|chmod|chown|umask|setuid|setgid|chroot|setsid|unlink|rmdir|mkdir|rename)"
            r"|Sys\.(?:chdir|remove|rename|mkdir|rmdir|putenv)|Gc\.set"
            r"|Lwt_unix\.(?:chdir|unlink|mkdir|rename|rmdir|chmod))\b"
        ),
    },
}
