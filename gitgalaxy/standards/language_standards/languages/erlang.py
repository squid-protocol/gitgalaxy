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
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT
from .._tree_and_bytes import ARGS

# An Erlang atom: lowercase start, then word characters or `@`; or a quoted atom.
_ATOM = r"(?:[a-z][" + ID_CONTINUE + r"@]*|'[^'\n]+')"
# A parameter list: one level of nested parentheses (`f({A, B}, g(X))`), no newline.
_PARAMS = r"(?:[^()\n]|\([^()\n]*\))*"
# The same across lines, for a clause head whose parameters wrap (#11125): bounded, so a column-0 `name(` that never
# closes cannot scan to the end of the file.
_PARAMS_WRAPPED = r"(?:[^()]|\([^()]{0,300}\)){0,800}"

# Words that can sit before `(` and are not calls: reserved words and operators (`fun(X) -> ..`, `case (X) of`).
_ERLANG_NOT_CALLS = frozenset(
    {
        "after",
        "and",
        "andalso",
        "band",
        "begin",
        "bnot",
        "bor",
        "bsl",
        "bsr",
        "bxor",
        "case",
        "catch",
        "cond",
        "div",
        "end",
        "fun",
        "if",
        "let",
        "not",
        "of",
        "or",
        "orelse",
        "receive",
        "rem",
        "try",
        "when",
        "xor",
    }
)
# A call: an atom right before `(`, not a variable, macro (`?F(`), record (`#r(`) or char literal.
CALLS_OUT_ERLANG = re.compile(r"(?<![" + ID_CONTINUE + r"@?#$])([a-z][" + ID_CONTINUE + r"@]*)[ \t]*\(")

# Attributes whose text holds no call the module makes: types, specs, exports, a macro's body (expanded where it is
# used, not defined) and the directives. `-record` stays: a field default runs when the record is built.
# One attribute is its line plus indented continuation lines.
_ERLANG_DECLARATIONS = re.compile(
    r"^-(?:spec|callback|type|opaque|export|export_type|module|behaviou?r|import|include|include_lib|define|compile"
    r"|dialyzer|on_load|vsn|author|doc|moduledoc|file|ifn?def|if|elif|undef|nifs|feature)\b[^\n]*(?:\n[ \t]+[^\n]*){0,200}",
    re.M,
)
# A callee whose module is not a literal atom (`M:f(`, `?M:f(`, `Mod:f(`): the target is unknown. The callee is blanked
# so that `f` is not read as a call of the module that happens to define one. `?MODULE:f(` is this module.
_ERLANG_DYNAMIC_MODULE = re.compile(
    r"(?:\b[A-Z_]["
    + ID_CONTINUE
    + r"]*|\?(?!MODULE\b)["
    + ID_CONTINUE
    + r"]+)[ \t]*:[ \t]*([a-z]["
    + ID_CONTINUE
    + r"@]*)(?=[ \t]*\()"
)


# `?MODULE:f(` is a call of this module's own `f`: written bare.
_ERLANG_OWN_MODULE = re.compile(r"\?MODULE[ \t]*:[ \t]*(?=[a-z])")


# A clause head at column 0 names the function being defined, not a call.
_ERLANG_CLAUSE_HEAD = re.compile(r"^[a-z][" + ID_CONTINUE + r"@]*(?=[ \t]*\()", re.M)


def _erlang_calls_out_rewrite(text: str) -> str:
    """`_calls_out_rewrite`: blank the function name of a call on a variable or macro module, the `?MODULE:` of a call on this one, and a clause head's name."""
    text = _ERLANG_CLAUSE_HEAD.sub(lambda m: " " * len(m.group(0)), text)
    text = _ERLANG_OWN_MODULE.sub(lambda m: " " * len(m.group(0)), text)
    return _ERLANG_DYNAMIC_MODULE.sub(lambda m: m.group(0)[: m.start(1) - m.start()] + " " * len(m.group(1)), text)


DEFINITION: dict[str, Any] = {
    # #11125: a function not on the export list is private to its module, so it counts as hidden in API exposure.
    "hidden_by_default": True,
    "_meta": {
        "target_version": "Erlang/OTP 2x (modules, behaviours, gen_server / gen_statem / supervisor, EUnit, Common Test)",
        "last_updated": "2026-11-11",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    "extensions": [".erl", ".hrl", ".escript"],
    "exact_matches": [],
    # `rebar.config` / `rebar.lock` anchor a rebar3 project.
    "discriminators": ["rebar.config", "rebar.lock"],
    "shebangs": ["escript"],
    # `%` line comments only.
    "lexical_family": "line_exclusive",
    # #6572: a `%` comment and a "..." string (which may span lines) hold no imports. A comment is consumed first
    # so a stray `"` in it cannot open a string; escapes are honoured; capped, so linear. Only a string spanning
    # lines is blanked: a one-line `-include("x.hrl").` keeps its quoted path.
    # #10715: `open` is an escaped quote outside a literal: it never opens one, so an unclosed quote is read once.
    "import_capture_blank": r"%[^\n]*" + r'|"(?:[^"\\]|\\[\s\S]){0,20000}"' + r'|(?P<open>\\")',
    "import_capture_multiline_only": True,
    # Erlang `-behaviour(mod)` / `-import(mod, ...)` / `-include("x.hrl")` name Erlang source/header files only
    # (never docs like `doc/src/manual/cowboy_stream.asciidoc`).
    "import_target_langs": frozenset({"erlang"}),
    # Mode E units are clause/statement buckets, not named routines (#2866 corollary 4).
    "invocation_model": "positional",
    "rules": {
        # #10701: `name(` and `mod:name(`; the module is the qualifier (`:` joins it, detector `_qualifier_separators`).
        "calls_out": CALLS_OUT_ERLANG,
        "_calls_out_ignore": _ERLANG_NOT_CALLS,
        "_calls_out_masked_blocks": _ERLANG_DECLARATIONS,
        "_calls_out_rewrite": _erlang_calls_out_rewrite,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # #8923: one hit per arm-opener. The keyword opens the construct, each indented `->` line (outside a `fun`)
        # is an arm, and a clause head after a `;` line is a later clause. A function's own head-to-body arrow and
        # `of` (the case's own word) are not decisions.
        "branch": re.compile(
            # #12170: `maybe` opens a choice; `try` / `catch` and a handler's `Class:Reason ->` arm are safety's (branch contract C1),
            # and a receive's `after 1000 ->` counts once, as the arm line it is.
            r"\b(?:if|case|receive)\b|\bmaybe\b(?=[ \t]*(?:%|$))"
            r"|^[ \t]++(?![a-zA-Z_]\w{0,60}[ \t]*:[^:\n]{1,200}->)(?:(?!\bfun\b)[^\n%]){0,200}->"
            r"|(?:(?<=;\n)|(?<=;\r\n))" + _ATOM + r"(?=[ \t]*\()",
            re.M,
        ),
        "short_circuit": re.compile(r"\b(?:andalso|orelse)\b"),
        # args: group 1 is the parameter list of a function clause head at the start of a line.
        "args": re.compile(r"^" + _ATOM + r"[ \t]*\((" + _PARAMS + r")\)[ \t]*(?:when\b|->|$)", re.M),
        "structural_boundaries": re.compile(
            r"^-(?:module|behaviou?r|record|include|include_lib|import|export|define|spec|callback)\b|^"
            + _ATOM
            + r"[ \t]*\(",
            re.M,
        ),
        # func_start: a clause head at column 0 (`name(Args) ->`, `name(Args) when Guard ->`, parameters may wrap lines). Attributes start with
        # `-`, so they never match. Clauses of one function each match.
        "func_start": re.compile(r"^(" + _ATOM + r")[ \t]*\(" + _PARAMS_WRAPPED + r"\)[ \t]*(?:when\b|->|$)", re.M),
        # class_start: `-module(x).`, `-behaviour(x).` and `-record(x,`. Group 1 is the name.
        "class_start": re.compile(r"^-(?:module|behaviou?r|record)[ \t]*\([ \t]*(" + _ATOM + r")", re.M),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        "safety": re.compile(
            # #12170: `{ok, X}` / `{error, R}` count where a clause handles them (`->`), not where one is built (C1); also a read with a
            # default, an exit trap, a monitor and `binary_to_term(B, [safe])`.
            r"\b(?:try|catch|after)\b|\bis_(?:atom|binary|integer|list|map|tuple|pid)\("
            r"|\{(?:ok|error),[^{}\n]{0,80}+(?:\{[^{}\n]{0,80}+\}[^{}\n]{0,80}+)?\}[ \t]{0,8}+(?:when\b[^\n]{0,80}?)?->"
            r"|\b(?:maps:get|proplists:get_value)\([^(),\n]{1,80},[^(),\n]{1,80},|\bprocess_flag\([ \t]*trap_exit,[ \t]*true"
            r"|(?<![\w:])(?:erlang:)?monitor\(|\bbinary_to_term\([^()\n]{1,120},[ \t]*\[[^\]\n]{0,60}\bsafe\b"
        ),
        "safety_bypasses": re.compile(
            # #12170: also a swallowed error: a catch-all `_:_ ->` or `{error, _} ->` whose whole answer is a constant, and the old
            # `catch Expr` with its result thrown away. `erlang:halt(` skips no check: high_risk_execution counts it.
            r"\bbinary_to_term\((?![^)\n]*safe)|\bbinary_to_atom\(|\blist_to_atom\(|^-dialyzer\([ \t]*\{?no_"
            r"|(?:\bcatch\s{1,80}(?:_\w*[ \t]*:[ \t]*)?_\w*(?:[ \t]*:[ \t]*_\w*)?|\{error,[ \t]*_\w*\})[ \t]*->\s{0,80}"
            r"(?:ok|error|undefined|false|true|\[\]|#\{\}|<<>>)(?=[ \t]*(?:[;.\n]|end\b|\Z))"
            r"|\b_[ \t]*=[ \t]*\(?[ \t]*catch\b|^[ \t]+\(?catch[ \t]+[a-z]\w{0,60}(?::[a-z]\w{0,60})?\(",
            re.M,
        ),
        "high_risk_execution": re.compile(
            # #12170: halts, `exit(Reason)`, script files run, and native code loaded.
            r"\b(?:os:cmd|erl_eval:\w+|erlang:apply|apply|open_port|code:load_\w+|compile:(?:file|forms)|erl_scan:string"
            r"|erlang:(?:halt|load_nif)|init:stop|file:(?:script|path_script|eval|path_eval)|erl_ddll:(?:load|load_driver|try_load))\("
            r"|(?<![\w:])halt\(|(?<![\w:])(?:erlang:)?exit\((?![^(),{\[\n]{1,60},)"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w:])(?:file:del_dir_r|rebar_file_utils:rm_rf)\(|\bfile:change_mode\(" + ARGS + r"8#[2-7][0-7]{3}\b"
        ),
        "io": re.compile(
            # #12170: console writes are debug_prints' (ruling 2026-12-27) and a close is cleanup's (2026-12-11): `io:format(Fd, ..)` stays.
            # Also directory reads, HTTP and SQL client calls.
            r"\b(?:file:(?!close\b|script\b|path_script\b|eval\b|path_eval\b|get_cwd\b|format_error\b|(?:file)?name(?:_all)?\b|posix\b|io_device\b)\w+"
            r"|gen_tcp:(?!close\b|controlling_process\b)\w+|gen_udp:(?!close\b|controlling_process\b)\w+|ssl:(?!close\b|controlling_process\b)\w+"
            r"|io:(?:get_line|get_chars|read|fread)|filelib:\w+|disk_log:(?!close\b)\w+|httpc:request|(?:hackney|gun|ibrowse):(?:get|post|put|request|send_req)"
            r"|(?:epgsql|mysql|emysql|odbc|pgsql):\w{0,12}(?:query|execute)|eredis:qp?)\("
            r"|\bio:(?:format|fwrite|put_chars|write|nl)\((?=[A-Z_]\w{0,60}[ \t]*,[ \t]*(?:[\"<?]|[A-Z_]\w{0,60}[ \t]*,))"
        ),
        "api": re.compile(
            r"\b(?:cowboy_req:\w+|cowboy:start_\w+|httpc:request|inets:start|mochiweb\w*:\w+|elli:\w+)\("
        ),
        "state_mutation": re.compile(
            # #12170: the whole ETS / DETS write surface, atomics and counters. `maps:put(` returns a new map, and `ets:delete(Tab)` destroys a
            # table (cleanup's).
            r"\b(?:ets:(?:insert|insert_new|update_\w+|delete_object|delete_all_objects|match_delete|select_delete|select_replace|take)"
            r"|dets:(?:insert|insert_new|update_counter|delete_object|delete_all_objects)|persistent_term:(?:put|erase)|erlang:(?:put|erase)"
            r"|mnesia:(?:dirty_)?(?:write|delete)|atomics:(?:put|add|sub|add_get|sub_get|exchange|compare_exchange)|counters:(?:add|sub|put))\("
            r"|(?<![\w:])(?:put|erase)\(|\bd?ets:delete\([^(),\n]{1,80}(?:\([^()\n]{0,80}\))?,"
        ),
        "dead_code": re.compile(r"^[ \t]*%+[ \t]*(?:-?(?:export|module|include)|io:format)[ \t(]", re.M),
        "doc": re.compile(r"^[ \t]*(?:%%[ \t]*@(?:doc|spec|end)|-(?:doc|moduledoc)[ \t(])", re.M),
        "test": re.compile(
            # #12170: also the framework headers and Common Test's suite, group and case fixtures.
            r"\?(?:assert\w*|_assert\w*)\(|\b(?:eunit|ct|meck|proper|triq):\w+|_test_?\(|^all\(\)"
            r"|^-include(?:_lib)?\([ \t]*\"(?:eunit|common_test|proper|triq)/|^(?:init|end)_per_(?:suite|group|testcase)(?=\()",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        "concurrency": re.compile(
            # #12170: `Pid ! Msg` is a plain message send, not a site (ruling 2026-12-26); a timer is a deliberate dual with thread_sleeps
            # (2026-12-11).
            r"\b(?:spawn|spawn_link|spawn_monitor|spawn_opt|monitor|link|process_flag|pg:\w+|global:\w+|pool:\w+|proc_lib:(?:spawn|start)\w*)\("
            r"|\breceive\b|\bgen_(?:server|statem|event|fsm):\w+|\bsupervisor:\w+"
            r"|\b(?:erlang:(?:send_after|start_timer)|timer:(?:send_after|send_interval|apply_after|apply_interval|apply_repeatedly|exit_after|kill_after))\("
        ),
        "ui_framework": re.compile(r"\b(?:wx\w*:\w+|wxFrame|nitrogen:\w+|wf:\w+)\("),
        "closures": re.compile(r"\bfun[ \t]*\(|\bfun[ \t]+[a-z]\w*(?::[a-z]\w*)?/\d+"),
        "globals": re.compile(r"\b(?:application:get_env|application:set_env|persistent_term:\w+|get_env)\("),
        "decorators": re.compile(r"^-(?:spec|callback|opaque|type|dialyzer|compile|on_load)\b", re.M),
        # #12132: a type declared with parameters (`-type tree(K, V) ::`); a `-spec` or a plain `-type` has no list.
        "generics": re.compile(r"^-(?:type|opaque|nominal)\b[ \t]*+(?:\([ \t]*+)?[a-z]\w*\([ \t]*[A-Z_]", re.M),
        "comprehensions": re.compile(r"\blists:(?:map|filter|foldl|foldr|flatmap|filtermap|foreach)\(|\|\|"),
        "scientific": re.compile(
            # #12170: also `-import(math, ..)`; `math:floor` / `math:ceil` are utilities, never sites (ruling 2026-12-28).
            r"\b(?:math:(?!floor\b|ceil\b)|rand:|crypto:)\w+\(|^-import\([ \t]*math\b",
            re.M,
        ),
        "reflection_metaprogramming": re.compile(
            # #12170: also fun introspection and construction, code compiled from forms, and Merl quotes.
            r"\b(?:erlang:(?:function_exported|module_info|get_module_info|make_fun|fun_info|is_builtin)|module_info|apply|code:\w+|erl_parse:\w+"
            r"|parse_transform|compile:forms|merl:\w+)\b"
        ),
        "import": re.compile(r"^-(?:include|include_lib|import|behaviou?r)[ \t]*\(", re.M),
        # Group 1 is the header file or module: `-include("x.hrl").`, `-include_lib("app/include/x.hrl").`,
        # `-import(lists, [map/2]).`, `-behaviour(gen_server).`.
        "_dependency_capture": re.compile(
            r"^-(?:include|include_lib)[ \t]*\([ \t]*\"([^\"\n]+)\"|^-(?:import|behaviou?r)[ \t]*\([ \t]*("
            + _ATOM
            + r")",
            re.M,
        ),
        "ownership": re.compile(
            r"^[ \t]*%+[ \t]*(?:@author|Authors?|Created[ \t]+by|Maintainers?|Owners?)[ \t]*(?::[ \t]*)?(\S(?:[^\n]*?[^ \t\n])??)[ \t]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        "events": re.compile(
            # #12170: also the AMQP and Kafka client calls.
            r"\b(?:gen_event:(?!(?:add|add_sup|swap|swap_sup)_handler\b)\w+|gen_statem:\w+|handle_event|handle_info|handle_cast|handle_call"
            r"|amqp_channel:(?:cast|call)|amqp_connection:(?:start|open_channel)|brod:produce\w*)\b"
        ),
        "dependency_injection": re.compile(r"\b(?:meck:(?:new|expect)|application:get_env)\("),
        "macros": re.compile(r"\?[A-Z_][A-Z0-9_]*|^-define[ \t]*\(", re.M),
        "pointers": None,  # #12095: `make_ref()` returns a unique token and `enif_*` are C API names; erlang has no addresses. Stated absence.
        "memory_alloc": re.compile(r"\b(?:ets:new|binary:copy|array:new|erlang:garbage_collect)\("),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27): `logger:set_primary_config`, `logger:allow`, `telemetry:attach` are not. Also
            # OpenTelemetry's span calls and macros.
            r"\b(?:logger:(?:debug|info|notice|warning|error|critical|alert|emergency|log|report)|error_logger:\w+_(?:msg|report)|telemetry:(?:execute|span)"
            r"|lager:(?:debug|info|notice|warning|error|critical|alert|emergency|log)"
            r"|otel_tracer:(?:start_span|with_span)|otel_span:(?:set_attributes?|add_events?|record_exception|set_status|end_span))\b"
            r"|\?(?:LOG(?:_\w+)?|with_span|start_span|set_attributes?|add_events?)\b"
        ),
        "debug_prints": re.compile(
            # #12170: `io:put_chars`, `io:write`, `io:nl`; a first argument that is a device variable (`io:format(Fd, "..", Args)`) makes it io's.
            r"\bio:(?:format|fwrite)\((?![ \t]*[A-Z_]\w{0,60}[ \t]*,[ \t]*(?:[\"<?]|[A-Z_]\w{0,60}[ \t]*,))"
            r"|\bio:(?:put_chars|write)\((?![ \t]*[A-Z_]\w{0,60}[ \t]*,)|\bio:nl\([ \t]{0,8}+(?:(?:standard_(?:io|error)|user)[ \t]{0,8}+)?\)|\b(?:erlang:display|dbg:\w+)\("
        ),
        "explicit_casts": re.compile(
            r"\b(?:list_to_\w+|\w+_to_list|\w+_to_binary|binary_to_\w+|integer_to_\w+|float_to_\w+)\("
            # #12203: the number BIFs (`float()` with no argument is a type; a name at the start of a line is a clause head), the
            # `from_list` / `to_map` family of any module, and `string:to_integer`. `math:floor` returns a float
            r"|(?<=[^\n\w:?#.'])(?<!-spec )(?<!-callback )(?:erlang:)?(?:float|trunc|round|floor|ceil)\((?![ \t]*\))"
            r"|\b[a-z]\w*:(?:from_list|to_list|from_map|to_map)\(|\bstring:to_(?:integer|float)\("
        ),
        "panics_and_aborts": re.compile(
            # #12170: also throw, raise and Common Test's fail; `logger:error(` raises nothing and `exit(Pid, R)` ends another process.
            r"\b(?:erlang:(?:error|throw|raise|halt|nif_error)|init:stop|ct:fail)\(|(?<![\w:?])(?:error|throw|halt)\("
            r"|(?<![\w:?])(?:erlang:)?exit\((?![^(),{\[\n]{1,60},)"
        ),
        "thread_sleeps": re.compile(
            # #12170: any argument, not only a digit; also the timers (ruling 2026-12-11).
            r"\b(?:timer:(?:sleep|send_after|send_interval|apply_after|apply_interval|apply_repeatedly|exit_after|kill_after)|erlang:(?:send_after|start_timer))\("
        ),
        "bitwise_ops": re.compile(r"\b(?:band|bor|bxor|bnot|bsl|bsr)\b"),
        # #12170: lock calls and the atomic operations of `atomics`, `counters` and ETS. `atomics:new` / `counters:new` only
        # create (rulings 2026-12-26).
        "sync_locks": re.compile(
            r"\b(?:global:(?:set_lock|del_lock|trans)|sys:(?:suspend|resume)"
            r"|mnesia:(?:lock|wlock|read_lock_table|write_lock_table|(?:sync_)?transaction|dirty_update_counter)"
            r"|atomics:(?:add|add_get|sub|sub_get|get|put|exchange|compare_exchange)"
            r"|counters:(?:add|sub|get|put)|ets:update_counter)\("
        ),
        "immutability_locks": None,  # #11125 C4: erlang variables are single-assignment; `protected` is ETS's default access and `ets:setopts/2` changes `heir` only. Stated absence.
        "cleanup": re.compile(
            # #12170: port, socket and table releases, file removal, timer cancels (C6). A `terminate(` clause declares a teardown (C1), the
            # `after 1000 ->` of a `receive` is a timeout, and `ets:delete(Tab, Key)` writes a live table (C5b).
            r"\bafter\b(?![ \t]*(?:\n\s{0,80})?[\w?:()]{1,60}[ \t]*->)|\bets:delete\([^(),\n]{1,80}\)"
            r"|\b(?:(?:file|gen_tcp|gen_udp|gen_sctp|ssl|dets|disk_log|inet|socket|zlib):close|file:(?:delete|del_dir|del_dir_r)|timer:cancel"
            r"|erlang:cancel_timer|(?:erlang:)?(?:port_close|demonitor|unlink))\("
        ),
        # #11125 C3 / C5: `-export` marks the PUBLIC side and a function left off it is private to its module, so there
        # is no hiding marker to count. Stated absence, read through `hidden_by_default`.
        "encapsulation": None,
        # The functions `-export([f/1, g/2])` names (`-export_type` names types). `export_all` makes every one public.
        # The list never runs into the next `-` line, which keeps a file of unclosed lists linear.
        "_visibility_export_list": re.compile(r"^-export[ \t]*\(\s{0,80}\[((?:[^\]\n]|\n(?!-)){0,20000})\]", re.M),
        "_visibility_export_all": re.compile(r"^-compile[ \t]*\([^)\n]{0,300}\bexport_all\b", re.M),
        # #12201: beside the server starts, the OTP registrations: handler adds, subscriptions, monitors, signals.
        "listeners": re.compile(
            r"\b(?:gen_tcp:(?:listen|accept)|ranch:start_\w+|cowboy:start_\w+|gen_udp:open)\("
            r"|\bgen_event:(?:add|add_sup|swap|swap_sup)_handler\(|\blogger:add_handler\(|\berror_logger:add_report_handler\("
            r"|\b[a-z]\w{0,40}:subscribe(?:_\w{1,30})?\(|\btelemetry:attach(?:_many)?\(|\bnet_kernel:monitor_nodes\("
            r"|\b(?:erlang:)?monitor_node\([^()\n]{1,60},[ \t]*true\b|\berlang:system_monitor\([ \t]*[\w{\[]"
            r"|\berlang:monitor\(|(?<![\w:])monitor\([ \t]*(?:process|port|node|time_offset)\b|\bpg:monitor(?:_scope)?\("
            r"|\bos:set_signal\([ \t]*\w{1,20},[ \t]*handle\b|\bwx\w{1,30}:connect\(|\bgproc:reg\([ \t]*\{[ \t]*p\b"
        ),
        "test_skip": re.compile(r"\{skip,|\bct:(?:skip|comment)\(|_skip_|^-ifdef\(TEST", re.M),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Erlang specifics) ---
        "auth_middleware": re.compile(
            r"\b(?:cowboy_basic_auth|oauth2?\w*:\w+|jwt:\w+|jose_\w+:\w+|bcrypt:\w+|pbkdf2:\w+)\b"
        ),
        "serialization_parsing": re.compile(
            r"\b(?:jsx|jiffy|json|thoas|term_to_binary|binary_to_term|xmerl_scan|yamerl|erlang:(?:term|binary)_to_\w+)\b"
        ),
        "regex_execution": re.compile(r"\bre:(?:run|replace|split|compile)\("),
        "time_date_logic": re.compile(
            # #12170: a timer is thread_sleeps' (ruling 2026-12-28); `timer:tc` reads the clock.
            r"\b(?:calendar:\w+|erlang:(?:system_time|monotonic_time|timestamp|localtime|universaltime)|os:(?:timestamp|system_time)"
            r"|timer:(?:tc|now_diff|seconds|minutes|hours|hms))\b"
        ),
        "ipc_rpc_bridges": re.compile(r"\b(?:rpc:\w+|erpc:\w+|net_kernel:\w+|net_adm:\w+|gen_rpc:\w+|erl_ddll:\w+)\("),
        "system_config_mutation": re.compile(
            r"\b(?:application:set_env|os:putenv|os:unsetenv|code:(?:add_path|add_patha|add_pathz|del_path)|erlang:system_flag"
            r"|init:restart)\("
        ),
    },
}
