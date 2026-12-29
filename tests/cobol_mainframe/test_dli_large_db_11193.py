"""#11193: the IMS harness on a very large database. The seed is written as it is made, identical databases are not held
as lists, and both runtimes (tests/equivalence/ims/ggdli.c, cobolrt/dli/DetDli.java) load, walk and write a database in
linear time, with the answers and refusals they gave before.

The two runtimes are driven by native probes (gcc; a JDK 17), so no Docker is needed."""

from __future__ import annotations

import io
import operator
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence as eq  # noqa: E402
import equivalence_common as common  # noqa: E402
import equivalence_ims as ei  # noqa: E402
from _timing import assert_scales_linearly  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"

# ---- the two runtimes, each driven by the same call script (one call a line: function;io;ssa...) ----------------------
C_PROBE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned char *P;
int GGDLINIT(void);
int GGDLIEND(void);
int CBLTDLI(P, P, P, P, P, P, P, P, P, P, P, P, P, P, P, P, P, P);
static int np;
static P par[18];
int cob_get_num_params(void) { return np; }
void *cob_get_param_data(int n) { return par[n - 1]; }
int cob_get_param_size(int n) { (void)n; return 0; } /* only a BMP entry asks */
static unsigned char mask[64], io[64], fn[8], ssa[4][64];
static void call(const char *f, int n) {
    memcpy(fn, f, 4);
    np = 3 + n;
    CBLTDLI(fn, mask, io, ssa[0], ssa[1], ssa[2], ssa[3], 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
}
int main(void) {
    char line[256];
    np = 1;
    par[0] = mask;
    GGDLINIT();
    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\n")] = 0;
        if (!strcmp(line, "WALK")) {
            long count = 0;
            for (;;) {
                call("GN  ", 0);
                if (!memcmp(mask + 10, "GB", 2)) break;
                count++;
            }
            printf("walked %ld\n", count);
            continue;
        }
        char *f = strtok(line, ";"), *data = strtok(NULL, ";"), *s;
        int n = 0;
        if (strcmp(data, "-")) {
            memset(io, ' ', sizeof io);
            memcpy(io, data, strlen(data));
        }
        while ((s = strtok(NULL, ";"))) strcpy((char *)ssa[n++], s);
        call(f, n);
        printf("%.4s [%.2s] %.8s %.8s\n", f, mask + 10, mask + 20, io);
    }
    GGDLIEND();
    return 0;
}
"""

JAVA_PROBE = r"""
import p.cobolrt.Field;
import p.cobolrt.Storage;
import p.cobolrt.dli.DetDli;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public class Probe {
    static Field area(int n) {
        return Field.group(new Storage(n), 0, n);
    }
    static Field str(String s) {
        Field f = area(s.length());
        System.arraycopy(s.getBytes(StandardCharsets.ISO_8859_1), 0, f.storage().bytes, 0, s.length());
        return f;
    }
    static String txt(Field f, int off, int len) {
        return new String(f.storage().bytes, off, len, StandardCharsets.ISO_8859_1);
    }
    public static void main(String[] a) throws Exception {
        DetDli.reset();
        Field pcb = area(64);
        Field io = area(64);
        DetDli.enter(pcb);
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.ISO_8859_1));
        for (String line = in.readLine(); line != null; line = in.readLine()) {
            if (line.equals("WALK")) {
                long count = 0;
                for (;;) {
                    DetDli.call(str("GN  "), pcb, io);
                    if (txt(pcb, 10, 2).equals("GB")) {
                        break;
                    }
                    count++;
                }
                System.out.println("walked " + count);
                continue;
            }
            String[] w = line.split(";");
            if (!w[1].equals("-")) {
                Arrays.fill(io.storage().bytes, (byte) ' ');
                System.arraycopy(w[1].getBytes(StandardCharsets.ISO_8859_1), 0, io.storage().bytes, 0, w[1].length());
            }
            Field[] ssas = Arrays.stream(w, 2, w.length).map(Probe::str).toArray(Field[]::new);
            DetDli.call(str(w[0]), pcb, io, ssas);
            System.out.println(w[0] + " [" + txt(pcb, 10, 2) + "] " + txt(pcb, 20, 8) + " " + txt(io, 0, 8));
        }
        DetDli.leave();
    }
}
"""

DBD_CFG = """DBD LVL
SEGM LVL ROOT 0 8
SEGM LVL KIDA ROOT 8
SEGM LVL KIDB ROOT 8
FIELD LVL ROOT RKEY 1 4 C S
FIELD LVL KIDA AKEY 1 4 C S
FIELD LVL KIDB BKEY 1 4 C S
"""


def _seg(name: str, data: str) -> bytes:
    return name.ljust(8).encode("ascii") + data.ljust(8).encode("ascii")


TREE = b"".join([
    _seg("ROOT", "R001"), _seg("KIDA", "A001"), _seg("KIDA", "A003"), _seg("KIDB", "B001"),
    _seg("ROOT", "R003"), _seg("KIDA", "A001"), _seg("KIDB", "B001"), _seg("ROOT", "R005"),
])  # fmt: skip


def _jdk() -> Path | None:
    for var in ("JDK_17", "JAVA_HOME"):
        home = os.environ.get(var)
        if home and (Path(home) / "bin" / "javac").is_file():
            return Path(home) / "bin"
    return None


@pytest.fixture(scope="module", params=["c", "java"])
def runtime(request, tmp_path_factory) -> list[str]:
    """The command that runs one runtime's probe."""
    work = tmp_path_factory.mktemp(request.param)
    if request.param == "c":
        if sys.platform != "linux" or not shutil.which("gcc"):
            pytest.skip("needs gcc on Linux")
        (work / "probe.c").write_text(C_PROBE, encoding="ascii")
        stub = ROOT / "tests" / "equivalence" / "ims" / "ggdli.c"
        # GCC 14 (CI) makes an undeclared libcob function an error; an older gcc only warns
        gcc = ["gcc", "-O2", "-Werror=implicit-function-declaration", "-o", str(work / "probe")]
        subprocess.run([*gcc, str(work / "probe.c"), str(stub)], check=True)  # noqa: S603
        return [str(work / "probe")]
    jdk = _jdk()
    if jdk is None:
        pytest.skip("needs a JDK 17 (JAVA_HOME / JDK_17)")
    src = work / "src"
    (src / "p/cobolrt/dli").mkdir(parents=True)
    for rel in ("Field.java", "Storage.java", "Editing.java", "EditingSpec.java", "dli/DetDli.java"):
        (src / "p/cobolrt" / rel).write_text((RT / rel).read_text(encoding="utf-8").replace("__PACKAGE__", "p"),
                                             encoding="utf-8")  # fmt: skip
    (src / "Probe.java").write_text(JAVA_PROBE, encoding="utf-8")
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
               *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    return [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(work / "classes")]


def _run(runtime: list[str], work: Path, seed: bytes, calls: list[str]) -> subprocess.CompletedProcess[str]:
    work.mkdir(parents=True, exist_ok=True)
    (work / "dbd.cfg").write_text(DBD_CFG, encoding="ascii")
    (work / "psb.cfg").write_text("PCB LVL A 8\n", encoding="ascii")
    (work / "seed.LVL").write_bytes(seed)
    cmd = list(runtime)
    if "-cp" in cmd:
        cmd += [f"-Dgitgalaxy.dli.dir={work}", f"-Dgitgalaxy.dli.out={work}", "Probe"]
    env = {**os.environ, "GGDLI_DIR": str(work), "GGDLI_OUT": str(work)}
    return subprocess.run(cmd, input="".join(c + "\n" for c in calls), capture_output=True, text=True,  # noqa: S603
                          encoding="latin-1", env=env, check=False)  # fmt: skip


def test_a_walk_is_the_hierarchic_sequence_before_and_after_isrt_and_dlet(runtime, tmp_path):
    under = "ROOT    (RKEY    EQR001)"
    calls = [
        "GN  ;-", "GN  ;-", "GN  ;-",  # R001, A001, A003
        "ISRT;A000;" + under + ";KIDA     ",  # moves A001 and A003 one place along
        "GN  ;-", "GN  ;-", "GN  ;-",  # from A000: A001, A003, B001
        "ISRT;R000;ROOT     ",  # moves every root one place along
        "GN  ;-",
        "GHU ;-;" + under + ";KIDA    (AKEY    EQA001)", "DLET;-", "GN  ;-", "GN  ;-", "GN  ;-", "GN  ;-",
    ]  # fmt: skip
    r = _run(runtime, tmp_path, TREE, calls)
    assert r.returncode == 0, r.stderr
    seen = [ln.split()[-1] for ln in r.stdout.splitlines() if ln.startswith("GN")]
    assert seen == ["R001", "A001", "A003", "A001", "A003", "B001", "R001", "A003", "B001", "R003", "A001"]
    assert (tmp_path / "LVL.out").read_bytes() == b"".join([
        _seg("ROOT", "R000"), _seg("ROOT", "R001"), _seg("KIDA", "A000"), _seg("KIDA", "A003"), _seg("KIDB", "B001"),
        _seg("ROOT", "R003"), _seg("KIDA", "A001"), _seg("KIDB", "B001"), _seg("ROOT", "R005"),
    ])  # fmt: skip


def test_a_loaded_database_is_written_back_byte_for_byte(runtime, tmp_path):
    r = _run(runtime, tmp_path, TREE, ["WALK"])
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["walked", "8"]
    assert (tmp_path / "LVL.out").read_bytes() == TREE


@pytest.mark.parametrize(
    "seed, why",
    [
        (TREE[:-3], "a truncated seed"),
        (TREE + _seg("NOPE", "X"), "a seed segment the DBD does not define"),
        (_seg("KIDA", "A001"), "a seed segment before its parent"),
        (TREE + _seg("ROOT", "R004"), "not in hierarchic sequence"),
        (TREE + _seg("ROOT", "R005"), "not in hierarchic sequence"),
        (_seg("ROOT", "R001") + _seg("KIDB", "B001") + _seg("KIDA", "A001"), "not in hierarchic sequence"),
        # R003's children are checked against R003's last child, not against R001's
        (TREE[:-16] + _seg("KIDB", "B000"), "not in hierarchic sequence"),
    ],
)
def test_a_bad_seed_is_still_refused_by_name(runtime, tmp_path, seed, why):
    r = _run(runtime, tmp_path, seed, ["WALK"])
    assert r.returncode != 0 and why in r.stderr, r.stderr


@pytest.mark.slow(reason="times a probe process on a 40,000 and a 160,000 root database")
def test_loading_walking_and_writing_scale_linearly(runtime, tmp_path):
    resource = pytest.importorskip("resource")

    def child_cpu() -> float:
        u = resource.getrusage(resource.RUSAGE_CHILDREN)
        return u.ru_utime + u.ru_stime

    def work(n: int) -> None:
        seed = b"".join(_seg("ROOT", f"{i:04X}") for i in range(n)) if n <= 0x10000 else None
        if seed is None:  # a 4-byte key past 65,536: printable base-64-like digits, in byte order
            digits = [chr(c) for c in range(0x30, 0x70)]
            seed = b"".join(_seg("ROOT", "".join(digits[(i >> s) & 63] for s in (18, 12, 6, 0))) for i in range(n))
        r = _run(runtime, tmp_path / str(n), seed, ["WALK"])
        assert r.stdout.split() == ["walked", str(n)], r.stderr

    assert_scales_linearly(work, 40_000, 160_000, max_ratio=6, repeats=1, clock=child_cpu)


# ---- the seed writer and the database compare --------------------------------------------------------------------
DB = {"name": "LVL", "segments": [{"name": "ROOT", "bytes": 8, "fields": [{"name": "RKEY", "start": 1, "bytes": 6,
                                                                          "type": "C", "seq": True}]}]}  # fmt: skip
LAYOUT = [{"name": "NO", "offset": 0, "bytes": 6, "pic": "9(6)", "usage": "DISPLAY"},
          {"name": "REST", "offset": 6, "bytes": 2, "pic": "X(2)", "usage": "DISPLAY"}]  # fmt: skip
CASE = {"ims": {"seed": {"LVL": {"unload": "u"}}}}


@pytest.fixture
def unloaded(monkeypatch):
    """An unload of two ROOT records, already in the harness's code page."""
    monkeypatch.setattr(ei, "unload", lambda path: [("ROOT", b"000001AA"), ("ROOT", b"000002BB")])
    monkeypatch.setattr(ei, "_layout", lambda case, corpus, seg: LAYOUT)
    monkeypatch.setattr(ei, "from_ebcdic", lambda data, layout, enc: data)


def _scenario(*inserts: dict) -> dict:
    return {"ims_seed": {"LVL": {"insert": list(inserts)}}}


def _run_of(times, start=3, **more) -> dict:
    return {"after": 1, "segment": "ROOT", "fields": {"NO": start, "REST": "CC"}, "times": times, "count_up": "NO",
            **more}  # fmt: skip


def test_a_counted_run_after_the_last_record_is_the_same_bytes_as_the_copies_held(unloaded):
    stated = _run_of(500)
    streamed = ei.seed(CASE, Path("."), "LVL", DB, _scenario(stated))
    entries = [(0, "ROOT", b"000001AA"), (1, "ROOT", b"000002BB")]
    for ins in ei._copies(entries, stated):
        ei._insert(entries, ins, CASE, Path("."), DB, {"ROOT": 8}, "ascii")
    assert streamed == b"".join(_seg("ROOT", d.decode("ascii")) for _, _, d in entries)
    assert streamed.count(b"ROOT    ") == 502 and streamed.endswith(b"000502CC")


def test_the_counted_run_is_written_without_being_held(unloaded, monkeypatch):
    held: list[int] = []
    insert = ei._insert

    def spy(entries, *a):
        insert(entries, *a)
        held.append(len(entries))

    monkeypatch.setattr(ei, "_insert", spy)
    ei.seed(CASE, Path("."), "LVL", DB, _scenario(_run_of(1000)))
    assert held == [3]


@pytest.mark.parametrize(
    "stated, why",
    [
        (_run_of(0), "`times` wants a positive number"),
        (_run_of("3"), "`times` wants a positive number"),
        (_run_of(3, start="7"), "`count_up` a field stated as a number"),
        (_run_of(3, start=2), "would not stay unique and ascending"),
    ],
)
def test_a_bad_counted_run_is_still_refused(unloaded, stated, why):
    with pytest.raises(ei.Unsupported, match=why):
        ei.seed(CASE, Path("."), "LVL", DB, _scenario(stated))


def test_a_key_that_wraps_in_a_counted_run_is_refused(unloaded):
    # 999,999 + 1 does not fit PIC 9(6): refused, never written as 000000
    with pytest.raises(Exception, match="ascending|fit|digit"):
        ei.seed(CASE, Path("."), "LVL", DB, _scenario(_run_of(3, start=999_998)))


def test_writing_a_counted_run_scales_linearly(unloaded):
    assert_scales_linearly(
        lambda n: ei.write_seed(io.BytesIO(), CASE, Path("."), "LVL", DB, _scenario(_run_of(n))), 20_000, 80_000
    )


def test_identical_databases_answer_as_the_full_compare_and_differing_ones_are_compared(monkeypatch):
    monkeypatch.setattr(ei, "dbd_definitions", lambda case, corpus: {"LVL": DB})
    monkeypatch.setattr(ei, "_layout", lambda case, corpus, seg: LAYOUT)
    a = _seg("ROOT", "000001AA") + _seg("ROOT", "000002BB")
    same = ei.diff_db({}, Path("."), "LVL", a, bytes(a))
    assert same == {"records": 2, "equal": 2, "filler_differs": 0, "diffs": []}
    changed = ei.diff_db({}, Path("."), "LVL", a, a[:-1] + b"C")
    assert changed.keys() == same.keys() and changed["equal"] == 1 and changed["diffs"]
    assert ei.diff_db({}, Path("."), "LVL", a, a[:16])["diffs"]  # a missing segment
    assert ei.diff_db({}, Path("."), "LVL", a[:16], a)["diffs"]  # an extra one
    with pytest.raises(ValueError, match="not in the DBD"):
        ei.diff_db({}, Path("."), "LVL", _seg("NOPE", "X"), _seg("NOPE", "X"))


def test_an_untraced_run_leaves_no_trace_to_count(tmp_path):
    stale = tmp_path / eq.cov.TRACE_NAME
    stale.write_text("an earlier run's trace")
    assert "COB_SET_TRACE=Y" in eq._cobol_trace_env(tmp_path, None)
    assert "COB_SET_TRACE=Y" in eq._cobol_trace_env(tmp_path, {"name": "f"})
    assert stale.is_file()
    assert eq._cobol_trace_env(tmp_path, {"name": "f", "cobol_trace": False}) == ""
    assert not stale.exists()


def test_a_large_output_is_mapped_and_compares_by_its_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(ei, "MAPPED_FROM", 8)
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    a.write_bytes(b"0123456789abcdef")
    b.write_bytes(b"0123456789abcdef")
    c.write_bytes(b"0123456789abcdeX")
    left, right, other = ei.read_output(a), ei.read_output(b), ei.read_output(c)
    assert not isinstance(left, bytes) and len(left) == 16 and left[0:4] == b"0123"
    assert left == right
    assert operator.ne(left, right) is False  # __ne__ is the class's own
    assert left == a.read_bytes() and a.read_bytes() == left
    assert left != other and c.read_bytes() != left and left != b""
    assert ei.read_output(tmp_path / "none") == b""


def test_the_step_file_limit_follows_a_large_seed_and_never_drops_under_the_cap(tmp_path, monkeypatch):
    assert common.step_file_limit_kb(tmp_path) == common.STEP_FILE_LIMIT_KB
    monkeypatch.setattr(common, "STEP_FILE_LIMIT_KB", 4)
    (tmp_path / "dli").mkdir()
    (tmp_path / "dli" / "seed.A").write_bytes(b"x" * 8192)
    (tmp_path / "dli" / "other").write_bytes(b"x" * 99999)
    assert common.step_file_limit_kb(tmp_path) == 16
    assert common.guarded("c", 1, 16).startswith("ulimit -f 16; ")
