"""#9630 (oracle_assumptions.md X15): EXEC CICS RECEIVE MAP raises EOC on an LUTYPE2 terminal.

IBM (CICS TS 6.x, RECEIVE MAP): EOC "occurs if the request/response unit (RU) is received with the end-of-chain (EOC)
indicator set. It applies only to logical units", "Default action: ignore the condition". The class: RECEIVE MAP that
receives data on an LUTYPE2 terminal, on every side -- the compiled stub, the compiled CicsTask and the det port's
emitted Java; a 3270 logical unit, MAPFAIL (nothing received) and a planned INVMPSZ raise no EOC.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tests" / "cics_crucible"))
import test_cics_runtimes as R  # noqa: E402  (bare imports: tests/ has no __init__.py, see CLAUDE.md)

_RECEIVE_MAIN = r"""
#include <stdio.h>
#include <string.h>
typedef struct { int resp; int resp2; char name1[8]; char name2[8]; char flags[40]; int len; char qname[16];
                 int item; int num; int go_to; char chan[16]; int hours, mins, secs; char rtran[4], rterm[4],
                 rqueue[8]; char as[16], tochan[16]; } gg_cics;
int GGCRECV(gg_cics *c, char *into, int intolen);
int main(void) {
    gg_cics c;
    char into[8] = "........";
    memset(&c, 0, sizeof c);
    memcpy(c.name1, "HCM1    ", 8);
    memcpy(c.name2, "HCMS    ", 8);
    GGCRECV(&c, into, 8);
    printf("resp=%d into=%.8s\n", c.resp, into);
    return 0;
}
"""


@R.needs_cc
@pytest.mark.parametrize(
    ("lutype2", "data", "fault", "expect"),
    [
        (True, b"ALICE", None, "resp=6 into=ALICE..."),  # EOC, and INTO is filled as for NORMAL
        (False, b"ALICE", None, "resp=0 into=ALICE..."),  # a 3270 logical unit has no EOC
        (True, None, None, "resp=36 into=........"),  # nothing received: MAPFAIL, not EOC
        (True, b"", None, "resp=36 into=........"),
        (True, b"ALICE", "RECEIVE-MAP HCM1 1 38 0", "resp=38 into=........"),  # a planned INVMPSZ receives nothing
    ],
)
def test_the_stub_raises_eoc_only_for_received_data_on_lutype2(tmp_path, lutype2, data, fault, expect):
    exe = R._stub(tmp_path, _RECEIVE_MAIN)
    if data is not None:
        (tmp_path / "receive_HCM1.bin").write_bytes(data)
    if fault:
        (tmp_path / "faults.cfg").write_text(fault + "\n", encoding="ascii")
    (tmp_path / "out").mkdir()
    env = {**R._stub_base_env(), "GGCICS_DIR": str(tmp_path), "GGCICS_OUT": str(tmp_path / "out")}
    if lutype2:
        env["GGCICS_LU2"] = "1"
    proc = subprocess.run([str(exe)], env=env, capture_output=True, text=True, check=True)  # noqa: S603
    assert proc.stdout.strip() == expect


@R.needs_javac
def test_the_task_runtime_answers_as_the_stub(tmp_path):
    body = """
        for (boolean lutype2 : new boolean[] {true, false}) {
            for (boolean typed : new boolean[] {true, false}) {
                java.util.Map<String, Object> screens = typed ? java.util.Map.of("HCM1", "ALICE") : java.util.Map.of();
                CicsTask task = new CicsTask("HC52", "ENTER", null, screens).withEndOfChain(lutype2);
                System.out.println(task.receive("HCM1", "HCMS", String.class).orElse("-") + " " + task.events());
            }
        }
    """
    lines = R._cics_task(tmp_path, body).splitlines()
    expected = [("ALICE ", "EOC"), ("- ", "MAPFAIL"), ("ALICE ", "NORMAL"), ("- ", "MAPFAIL")]
    assert len(lines) == len(expected)
    for line, (received, resp) in zip(lines, expected, strict=True):
        assert line.startswith(received) and resp in line, line


class _G:
    n = 0
    variant: dict = {}  # no variant views (proto `variants` off)

    def tmpname(self, prefix):
        self.n += 1
        return f"{prefix}{self.n}"

    def jump(self, target):
        return f"JUMP {target};"

    def field_expr(self, _ref):
        return "MAPI"


@pytest.mark.parametrize(
    ("opts", "handle_aid"),
    [
        ({"RESP": "WS-RESP"}, False),
        ({"NOHANDLE": None}, False),
        ({}, False),  # HANDLE CONDITION EOC, or the default (ignored): decided at run time
        ({}, True),  # HANDLE AID: the key's label after the command
    ],
)
def test_the_det_port_takes_the_runtimes_resp_for_every_form(tmp_path, monkeypatch, opts, handle_aid):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import cics as C

    screen = tmp_path / "src/main/java/x/dto/screen"
    screen.mkdir(parents=True)
    (screen / "Hcm1Screen.java").write_text(
        'class Hcm1Screen { public static final String MAP = "HCM1";\n'
        '  public static final String MAPSET = "HCMS"; }\n',
        encoding="utf-8",
    )
    cics = C.Cics.__new__(C.Cics)
    cics.gp = C.Generated(tmp_path, "")
    cics.g = _G()
    cics.handle_aid = handle_aid
    seen = []
    monkeypatch.setattr(C.Cics, "ref", lambda _self, name: name)
    monkeypatch.setattr(C.Cics, "screen_slots", lambda _self, _cls: [])
    monkeypatch.setattr(C.Cics, "outcome", lambda _self, _opts, resp, _resp2, _ind: seen.append(resp) or [])

    class Into:
        name = "HCM1I"

    opts = {"MAP": "'HCM1'", "MAPSET": "'HCMS'", **opts}
    monkeypatch.setattr(C.E, "Ref", lambda _name: Into())
    lines = cics.receive_map(opts, "")
    assign = [line.strip() for line in lines if "task.mapInputResp()" in line]
    assert len(assign) == 1, lines
    resp = assign[0].split(" = ")[0]
    start = lines.index("if (received1.isPresent()) {")
    assert any("task.mapInputResp()" in line for line in lines[start : lines.index("}", start)]), lines
    assert seen == [resp]  # the outcome (RESP, HANDLE CONDITION, default) is taken on that value
    assert (f"aid({resp});" in "\n".join(lines)) == handle_aid
