"""#9630 (register X71): a condition planned on a named-counter command, on the stub (ggcics_counters.c) and on CicsTask.

The planned command answers its RESP / RESP2 and is not performed: the counter is as it was (ASSUMED: IBM does not say what a
failed counter command leaves). One plan key per verb, for COUNTER and DCOUNTER. The RESP2 values are those each command's
page lists for INVREQ (CICS TS 6.x, EXEC CICS GET / QUERY / DEFINE / DELETE / REWIND / UPDATE COUNTER and DCOUNTER)."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_cics as ec
from test_cics_runtimes import _cics_task, _stub, _stub_base_env, needs_cc, needs_javac

_SERVER = (301, 303, 304, 305, 306, 308, 309, 310, 311)  # counter server / options table: every command
_ALLOWED = {
    "GET": _SERVER,
    "QUERY": _SERVER,
    "DELETE": _SERVER,
    "REWIND": _SERVER,
    "UPDATE": _SERVER,
    "DEFINE": (*_SERVER[:1], 302, *_SERVER[1:]),  # 302: the pool lacks space, DEFINE only
}

# per verb: (steps, answers with `{r2}` for the planned RESP2, the occurrence of the verb that is planned). The step after the
# planned one reads the counter: it is as it was before the failed command.
_CASES = {
    "GET": (["def A 5", "get A", "qry A", "get A"], ["0/0", "16/{r2}", "0/0 5", "0/0 5"], 1),
    "QUERY": (["def A 5", "qry A", "qry A"], ["0/0", "16/{r2}", "0/0 5"], 1),
    "DEFINE": (["def A 5", "qry A", "def A 5", "qry A"], ["16/{r2}", "16/201", "0/0", "0/0 5"], 1),
    "DELETE": (["def A 5", "del A", "qry A", "del A", "qry A"], ["0/0", "16/{r2}", "0/0 5", "0/0", "16/201"], 1),
    # value MAXIMUM + 1 (11): a counter at its limit, which REWIND resets to MINIMUM
    "REWIND": (["def A 11", "rew A", "qry A", "rew A", "qry A"], ["0/0", "16/{r2}", "0/0 11", "0/0", "0/0 0"], 1),
    "UPDATE": (["def A 5", "upd A", "qry A", "upd A", "qry A"], ["0/0", "16/{r2}", "0/0 5", "0/0", "0/0 7"], 1),
}

_MAIN = r"""
#include <stdio.h>
#include <string.h>
typedef struct { int resp; int resp2; char name1[8]; char name2[8]; char flags[40]; int len;
                 char qname[16]; int item; int num; int go_to; char chan[16]; int hours, mins, secs;
                 char rtran[4], rterm[4], rqueue[8]; } gg_cics;
int GGCGCNT(gg_cics *c, unsigned char *value, int valuelen, unsigned char *inc, int inclen, int wrap);
int GGCGDCN(gg_cics *c, unsigned char *value, int valuelen, unsigned char *inc, int inclen, int wrap);
int GGCGCNX(gg_cics *c, unsigned char *value, int valuelen, unsigned char *inc, int inclen, int wrap, int reduce,
            unsigned char *cmin, int cminlen, unsigned char *cmax, int cmaxlen);
int GGCGDCX(gg_cics *c, unsigned char *value, int valuelen, unsigned char *inc, int inclen, int wrap, int reduce,
            unsigned char *cmin, int cminlen, unsigned char *cmax, int cmaxlen);
int GGCRCNT(gg_cics *c, unsigned char *inc, int inclen);
int GGCRDCN(gg_cics *c, unsigned char *inc, int inclen);
int GGCUCNT(gg_cics *c, unsigned char *val, int vallen);
int GGCUDCN(gg_cics *c, unsigned char *val, int vallen);
int GGCDCNT(gg_cics *c, unsigned char *val, int vallen, unsigned char *lo, int lolen, unsigned char *hi, int hilen);
int GGCDDCN(gg_cics *c, unsigned char *val, int vallen, unsigned char *lo, int lolen, unsigned char *hi, int hilen);
int GGCQCNT(gg_cics *c, unsigned char *val, int vallen, unsigned char *lo, int lolen, unsigned char *hi, int hilen);
int GGCQDCN(gg_cics *c, unsigned char *val, int vallen, unsigned char *lo, int lolen, unsigned char *hi, int hilen);
int GGCXCNT(gg_cics *c);
static gg_cics c;
#define W __W__
static void be(unsigned char *p, int n) { for (int j = W - 1; j >= 0; j--) { p[j] = (unsigned char)(n & 255); n >>= 8; } }
static int un(const unsigned char *p) { int v = 0; for (int j = 0; j < W; j++) v = v * 256 + p[j]; return v; }
int main(int argc, char **argv) {
    int x = __X__; /* GET through GGCGCNX / GGCGDCX (the REDUCE / COMPAREMIN forms) */
    for (int i = 1; i < argc; i++) {
        unsigned char v[8], lo[8], hi[8];
        char op[4], name[2];
        int arg = 0;
        sscanf(argv[i], "%3s %1s %d", op, name, &arg);
        memset(c.qname, ' ', 16); c.qname[0] = name[0];
        memset(c.name1, ' ', 8);
        if (strcmp(op, "def") == 0) {
            be(v, arg); be(lo, 0); be(hi, 10);
            (W == 4 ? GGCDCNT : GGCDDCN)(&c, v, W, lo, W, hi, W);
        } else if (strcmp(op, "get") == 0) {
            memset(v, 0xEE, sizeof v); be(lo, 1);
            if (x) (W == 4 ? GGCGCNX : GGCGDCX)(&c, v, W, lo, W, 0, 0, lo, 0, hi, 0);
            else (W == 4 ? GGCGCNT : GGCGDCN)(&c, v, W, lo, W, 0);
            if (c.resp != 0 && v[W - 1] != 0xEE) printf("value written ");
        } else if (strcmp(op, "rew") == 0) {
            (W == 4 ? GGCRCNT : GGCRDCN)(&c, lo, 0);
        } else if (strcmp(op, "upd") == 0) {
            be(v, 7);
            (W == 4 ? GGCUCNT : GGCUDCN)(&c, v, W);
        } else if (strcmp(op, "del") == 0) {
            GGCXCNT(&c);
        } else {
            (W == 4 ? GGCQCNT : GGCQDCN)(&c, v, W, lo, 0, hi, 0);
        }
        if (c.resp == 0 && (strcmp(op, "get") == 0 || strcmp(op, "qry") == 0)) printf("0/0 %d\n", un(v));
        else printf("%d/%d\n", c.resp, c.resp2);
    }
    return 0;
}
"""

_FORMS = [("C", 4), ("D", 8)]


def _plan(verb: str, resp2: int, nth: int) -> list[str]:
    fault = {"cmd": f"{verb}-COUNTER", "resp": "INVREQ", "resp2": resp2, "nth": nth}
    return ec.fault_lines({"name": "s", "faults": [fault]})


def _answers(verb: str, resp2: int) -> list[str]:
    return [a.format(r2=resp2) for a in _CASES[verb][1]]


@pytest.mark.parametrize("verb", sorted(_ALLOWED))
def test_each_counter_command_plans_the_invreq_resp2_values_ibm_lists(verb):
    assert ec.UI_FAULT_CONDITIONS[f"{verb}-COUNTER"] == {"INVREQ": _ALLOWED[verb]}
    for resp2 in _ALLOWED[verb]:
        assert _plan(verb, resp2, 2) == [f"{verb}-COUNTER - 2 16 {resp2}"]


@pytest.mark.parametrize("verb", sorted(_ALLOWED))
@pytest.mark.parametrize(
    "fault",
    [
        {"resp": "BUSY"},  # RESP2 500, NOSUSPEND and a coupling facility: refused
        {"resp": "NOTFND"},
        {"resp": "INVREQ"},  # several RESP2 values: the plan names one
        {"resp": "INVREQ", "resp2": 307},  # not listed
        {"resp": "INVREQ", "resp2": 201},  # a condition the counter itself raises, not a plan
    ],
)
def test_every_other_counter_condition_is_refused(verb, fault):
    with pytest.raises(ec.Unsupported):
        ec.fault_lines({"name": "s", "faults": [{"cmd": f"{verb}-COUNTER", **fault}]})


@pytest.mark.parametrize("verb", sorted(set(_ALLOWED) - {"DEFINE"}))
def test_pool_space_is_planned_on_define_only(verb):
    with pytest.raises(ec.Unsupported):
        _plan(verb, 302, 1)


@needs_cc
@pytest.mark.parametrize("width", [4, 8])
def test_the_stub_answers_the_planned_condition_and_leaves_the_counter(tmp_path, width):
    for x in (0, 1):
        sub = tmp_path / f"x{x}"
        sub.mkdir()
        exe = _stub(sub, _MAIN.replace("__W__", str(width)).replace("__X__", str(x)))
        for verb, (steps, _a, nth) in _CASES.items():
            if x and verb != "GET":
                continue
            for resp2 in _ALLOWED[verb]:
                work = sub / f"{verb}{resp2}"
                (work / "out").mkdir(parents=True)
                (work / "faults.cfg").write_text("\n".join(_plan(verb, resp2, nth)) + "\n", encoding="ascii")
                env = {**_stub_base_env(), "GGCICS_DIR": str(work), "GGCICS_OUT": str(work / "out")}
                run = subprocess.run([str(exe), *steps], env=env, capture_output=True, text=True, check=False)  # noqa: S603
                assert run.returncode == 0 and run.stdout.splitlines() == _answers(verb, resp2), (
                    verb,
                    resp2,
                    run.stdout,
                )


@needs_javac
def test_cics_task_answers_the_planned_condition_and_leaves_the_counter_as_the_stub_does(tmp_path):
    parts, expected = [], []
    for form, _width in _FORMS:
        full = form == "C"
        for verb, (steps, _a, nth) in _CASES.items():
            for resp2 in _ALLOWED[verb]:
                body = ""
                for st in steps:
                    op, name, *arg = st.split()
                    nm = f'"", "{name}"'
                    if op == "def":
                        call = "defineCounter" if full else "defineDcounter"
                        body += f"show(t.{call}({nm}, {arg[0]}L, 0L, 10L));\n"
                    elif op == "get":
                        body += (
                            f"g = t.getCounter({nm}, 1L, false, false, null, null, {'true' if full else 'false'}); "
                            'System.out.println(g[0] == 0 ? "0/0 " + g[2] : g[0] + "/" + g[1]);\n'
                        )
                    elif op == "qry":
                        call = "queryCounter" if full else "queryDcounter"
                        body += (
                            f'{{ var q = t.{call}({nm}, false); System.out.println(q[0] == 0 ? "0/0 " + q[2] '
                            ': q[0] + "/" + q[1]); }\n'
                        )
                    elif op == "rew":
                        body += f"show(t.rewindCounter({nm}, 1L));\n"
                    elif op == "upd":
                        body += f"show(t.updateCounter({nm}, 7L, {'true' if full else 'false'}));\n"
                    else:
                        body += f"show(t.deleteCounter({nm}));\n"
                plan = ", ".join(f'"{line}"' for line in _plan(verb, resp2, nth))
                log = (tmp_path / "faults.log").as_posix()
                parts.append(
                    '{ CicsTask t = new CicsTask("ZC01", "ENTER", null, null).withCounters(new java.util.HashMap<>())'
                    f'.withFaults(java.util.List.of({plan}), java.nio.file.Path.of("{log}"));\n'
                    f"long[] g;\n{body}}}\n"
                )
                expected += _answers(verb, resp2)
    # one method per scenario: a single main would pass javac's 64 KB method limit
    calls = "".join(f"s{n}();\n" for n in range(len(parts)))
    methods = "".join(f"static void s{n}() {{\n{p}}}\n" for n, p in enumerate(parts))
    show = 'static void show(int[] r) { System.out.println(r[0] + "/" + r[1]); }\n'
    out = _cics_task(tmp_path, f"{calls}}}\n{show}{methods}static void end() {{")
    assert out.splitlines() == expected
