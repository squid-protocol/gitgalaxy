"""`ipc_rpc_bridges` for abap, apex, scheme and tcl (#12597, under #12204).

One hit per site that crosses a process or host boundary through a bridge. The look-alikes stay silent: a local call,
a plain HTTP client call (`io`'s), an in-process pipe, thread or place.
"""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SITES = {
    "abap": [
        "CALL FUNCTION 'RFC_PING' DESTINATION lv_dest.",
        "CALL FUNCTION 'Z_CALC' STARTING NEW TASK 't1' DESTINATION IN GROUP DEFAULT.",
        "CALL FUNCTION 'Z_CALC' STARTING NEW TASK lv_task\n  DESTINATION 'NONE'.",
        "CALL FUNCTION 'Z_POST' IN BACKGROUND TASK.",
        "CALL FUNCTION 'Z_POST' IN BACKGROUND UNIT lo_unit.",
        "CALL DATABASE PROCEDURE z_proc EXPORTING p = x.",
        "cl_apc_tcp_client_manager=>create( i_host = h ).",
        "cl_apc_wsp_client_manager=>create_by_destination( i_destination = d ).",
        "con = cl_sql_connection=>get_connection( 'R/3*x' ).",
        "EXEC SQL.\n  CONNECT TO 'DBCON1'\nENDEXEC.",
        "OPEN DATASET f FOR INPUT IN TEXT MODE ENCODING DEFAULT FILTER 'gzip -d'.",
    ],
    "apex": [
        "WebServiceCallout.invoke(this, request_x, response_map_x, info);",
        "AsyncResult r = System.WebServiceCallout.beginInvoke(this, request_x, T.class, c, info);",
    ],
    "scheme": [
        '(define lib (ffi-lib "libm"))',
        '(get-ffi-obj "cos" lib (_fun _double -> _double))',
        '(load-shared-object "libc.so.6")',
        '(define c-abs (foreign-procedure "abs" (int) int))',
        '(define-values (in out) (tcp-connect "example.com" 80))',
        "(define l (tcp-listen 8080))",
        "(define s (udp-open-socket))",
        '(define-values (p o i e) (subprocess #f #f #f "/bin/ls"))',
        '(process "ls -l")',
        '(open-input-pipe "ls")',
        "(define s (socket PF_INET SOCK_STREAM 0))",
    ],
    "tcl": [
        'set f [open "|ls -l" r]',
        "set f [open [list | grep $pat] r]",
        "set s [socket $host 80]",
        "socket -server accept 9000",
        "lassign [chan pipe] r w",
        "load ./libfoo.so",
        "load [file join $dir foo[info sharedlibextension]]",
        "critcl::cproc add {int a int b} int { return a+b; }",
        "::comm::comm send -async 12345 {puts hi}",
        "dde execute TclEval server {puts hi}",
    ],
}

NOT_SITES = {
    "abap": [
        "CALL FUNCTION 'Z_LOCAL' EXPORTING iv_x = 1.",
        "CALL FUNCTION 'Z_LOCAL' EXPORTING destination = 'X'.",
        "MESSAGE 'Cannot connect to server' TYPE 'E'.",
        "cl_http_client=>create_by_destination( EXPORTING destination = d ).",
        "OPEN DATASET f FOR INPUT IN TEXT MODE ENCODING DEFAULT. filter = 'x'.",
    ],
    "apex": [
        "HttpResponse res = new Http().send(req);",
        "WebServiceCallout.endInvoke(x);",
        "EventBus.publish(evt);",
        "webservice static String ping() { return 'ok'; }",
    ],
    "scheme": [
        "(define-values (in out) (make-pipe))",
        "(define (tcp-connect host) host)",
        "(thread (lambda () (place-channel-put ch 1)))",
        "(process item)",
        "(socket-option s)",
    ],
    "tcl": [
        "set f [open $file r]",
        "thread::send $tid {puts hi}",
        "set tok [http::geturl $url]",
        "source lib.tcl",
        "set socket 1",
        "# socket localhost 80",
    ],
}


def _hits(lang: str, code: str) -> int:
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["ipc_rpc_bridges"]
    return len(rule.findall(code))


@pytest.mark.parametrize("lang, code", [(lang, c) for lang, cases in SITES.items() for c in cases])
def test_a_bridge_site_is_one_hit(lang, code):
    assert _hits(lang, code) == 1


@pytest.mark.parametrize("lang, code", [(lang, c) for lang, cases in NOT_SITES.items() for c in cases])
def test_a_look_alike_is_silent(lang, code):
    assert _hits(lang, code) == 0


@pytest.mark.parametrize(
    "piece",
    ["CALL FUNCTION 'F' STARTING NEW TASK ", "OPEN DATASET f ", "OPEN DATASET 'a ", "CALL FUNCTION "],
)
def test_the_abap_rule_is_linear(piece):
    rule = LANGUAGE_DEFINITIONS["abap"]["rules"]["ipc_rpc_bridges"]
    assert_scales_linearly(lambda n: rule.findall(piece * n), 500, 4000, what=piece)
