"""Which Python and Go calls wait on a network, a process or a queue, and what limits them (#12650)."""

import re
import sqlite3

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.fact_channels import AUDIT_SECTIONS, CHANNELS_BY_NAME, FACT_LINES
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.core.wait_sites import OPEN_LIMITS, extract_wait_sites
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir
from tests.core_engine.test_time_verdicts_hidden_11526 import _scan_reports


def _py(code):
    return [(r["wait_kind"], r["construct"], r["limit"]) for r in extract_wait_sites("python", code)]


def _go(code, *imports):
    header = "package p\n" + "".join(f'import "{path}"\n' for path in imports)
    return [(r["wait_kind"], r["construct"], r["limit"]) for r in extract_wait_sites("go", header + code)]


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("import requests\nrequests.get(u)\n", ("network", "requests.get", "none")),
        ("import requests\nrequests.get(u, timeout=5)\n", ("network", "requests.get", "own")),
        ("import requests\nrequests.get(u, timeout=None)\n", ("network", "requests.get", "unlimited")),
        ("import requests\nrequests.get(u, **kw)\n", ("network", "requests.get", "unknown")),
        ("import requests as rq\nrq.post(u)\n", ("network", "rq.post", "none")),
        ("from urllib.request import urlopen\nurlopen(u)\n", ("network", "urlopen", "none")),
        ("from urllib.request import urlopen\nurlopen(u, None, 3)\n", ("network", "urlopen", "own")),
        ("import subprocess\nsubprocess.run(c)\n", ("process", "subprocess.run", "none")),
        (
            "from subprocess import (\n    PIPE,\n    check_output,\n)\ncheck_output(c)\n",
            ("process", "check_output", "none"),
        ),
        (
            "import subprocess\nsubprocess.Popen(c).communicate()\n",
            ("process", "subprocess.Popen().communicate", "none"),
        ),
        ("import subprocess\nwith subprocess.Popen(c) as p:\n    p.wait(3)\n", ("process", "p.wait", "own")),
        ("import os\nos.waitpid(pid, 0)\n", ("process", "os.waitpid", "none")),
        ("import os\nos.waitpid(pid, options)\n", ("process", "os.waitpid", "unknown")),
        ("import queue\nq = queue.Queue()\nq.get()\n", ("queue", "q.get", "none")),
        ("import queue\nq = queue.Queue()\nq.get(True, 5)\n", ("queue", "q.get", "own")),
        ("import queue\ndef f(q: queue.Queue):\n    q.get()\n", ("queue", "q.get", "none")),
        ("import psycopg2\npsycopg2.connect(d)\n", ("network", "psycopg2.connect", "none")),
        ('import psycopg2\npsycopg2.connect("connect_timeout=3")\n', ("network", "psycopg2.connect", "own")),
    ],
)
def test_a_python_call_and_its_own_limit(code, expected):
    assert _py(code) == [expected]


@pytest.mark.parametrize(
    ("code", "limit"),
    [
        ("import httpx\nhttpx.get(u)\n", "library"),  # 5 s
        ("import httpx\nc = httpx.Client(timeout=None)\nc.get(u)\n", "unlimited"),
        (
            "import aiohttp\nasync def f():\n    async with aiohttp.ClientSession() as s:\n        await s.get(u)\n",
            "library",
        ),
        ("import redis\nr = redis.Redis()\nr.hgetall(k)\n", "unknown"),  # none up to 7.0, 5 s after
        ("import redis\nr = redis.Redis(socket_timeout=2)\nr.hgetall(k)\n", "configured"),
        ("import requests\ns = requests.Session()\ns.get(u)\n", "none"),
    ],
)
def test_a_library_default_counts_as_a_limit(code, limit):
    assert [row[2] for row in _py(code)] == [limit]


@pytest.mark.parametrize(
    "code",
    [
        "async def fetch():\n    pass\n",  # a definition
        "import os\nos.environ.get('A')\n",
        "import queue\nd = {}\nd.get(k)\n','.join(x)\nqueue.get()\n",
        "import queue\nq = queue.Queue()\nq.get(block=False)\nq.get(False)\n",
        "import os\nos.waitpid(pid, os.WNOHANG)\n",
        "import queue\nq = queue.Queue()\nwhile not q.empty():\n    x.append(q.get())\n",
        "import subprocess\ndef f():\n    p = subprocess.Popen(c)\n    p.kill()\n    p.wait()\n",  # already over
        "import subprocess\ndef run(cmd): pass\nrun(c)\n",  # someone else's `run`
        "import requests\n# requests.get(u)\nx = 'requests.get(u)'\n",
    ],
)
def test_python_code_that_does_not_wait_has_no_row(code):
    assert _py(code) == []


def test_a_python_limit_set_around_the_call_or_on_the_object():
    wait_for = "import asyncio\nq = asyncio.Queue()\nasync def f():\n    await asyncio.wait_for(q.get(), {})\n    await q.get()\n"
    assert [r[2] for r in _py(wait_for.format("5"))] == ["configured", "none"]
    assert [r[2] for r in _py(wait_for.format("None"))] == ["none", "none"]
    block = "import asyncio\nq = asyncio.Queue()\nasync def f():\n    async with asyncio.timeout(5):\n        await q.get()\n    await q.get()\n"
    assert [r[2] for r in _py(block)] == ["configured", "none"]
    sock = "import socket\ns = socket.socket()\n{}s.recv(9)\n"
    assert _py(sock.format(""))[0][2] == "none"
    assert _py(sock.format("s.settimeout(3)\n"))[0][2] == "configured"
    assert _py(sock.format("s.settimeout(None)\n"))[0][2] == "unlimited"
    assert _py(sock.format("s.settimeout(3)\ns.settimeout(None)\n"))[0][2] == "unknown"
    assert _py(sock.format("s.settimeout(3)\ns.settimeout(None)\ns.settimeout(3)\n"))[0][2] == "unknown"


def test_python_threads_and_futures_are_followed_through_lists():
    code = (
        "import threading\nfrom concurrent.futures import ThreadPoolExecutor\n"
        "class W(threading.Thread):\n    pass\n"
        "def f():\n    ts = [W() for _ in x]\n    for t in ts:\n        t.join()\n"
        "def g():\n    fs = []\n    with ThreadPoolExecutor() as ex:\n        fs.append(ex.submit(h))\n    return [a.result() for a in fs]\n"
    )
    assert _py(code) == [("queue", "t.join", "none"), ("queue", "a.result", "none")]


def test_a_name_means_what_its_own_function_says():
    code = (
        "import subprocess\nimport threading\n"
        "def f():\n    x = subprocess.Popen(c)\n    x.wait()\n"
        "def g(x):\n    x.wait()\n"
        "def h():\n    x = threading.Event()\n    x.wait()\n"
    )
    assert [r[0] for r in _py(code)] == ["process", "queue"]


@pytest.mark.parametrize(
    ("code", "limits"),
    [
        ("func f() { http.Get(u) }\n", ["none"]),
        ("func f() { c := &http.Client{}\n c.Get(u) }\n", ["none"]),
        ("func f() { c := &http.Client{Timeout: 5 * time.Second}\n c.Get(u) }\n", ["configured"]),
        ("func f() { c := &http.Client{Transport: t}\n c.Get(u) }\n", ["unknown"]),
        ("func f(c *http.Client) { c.Get(u) }\n", ["unknown"]),  # built somewhere else
        ("func f() { req, _ := http.NewRequest(m, u, nil)\n http.DefaultClient.Do(req) }\n", ["none"]),
        ("func f(ctx context.Context) { req, _ := http.NewRequestWithContext(ctx, m, u, nil)\n http.DefaultClient.Do(req) }\n", ["passed_in"]),
        ("func f() { ctx := context.Background()\n req, _ := http.NewRequestWithContext(ctx, m, u, nil)\n http.DefaultClient.Do(req) }\n", ["none"]),
        ("func f() { ctx, cancel := context.WithTimeout(p, d)\n req, _ := http.NewRequestWithContext(ctx, m, u, nil)\n http.DefaultClient.Do(req) }\n", ["configured"]),
    ],
)  # fmt: skip
def test_a_go_http_call(code, limits):
    assert [r[2] for r in _go(code, "net/http", "context", "time")] == limits


def test_a_go_process_is_one_only_when_os_exec_made_it():
    code = "func f(ctx context.Context) {\n cmd := exec.Command(a)\n cmd.Run()\n c2 := exec.CommandContext(ctx, a)\n c2.Run()\n exec.Command(a).Output()\n}\n"
    assert _go(code, "os/exec", "context") == [
        ("process", "cmd.Run", "none"),
        ("process", "c2.Run", "passed_in"),
        ("process", "exec.Command().Output", "none"),
    ]
    redis = "var luaCmd = redis.NewScript(s)\nfunc f(ctx context.Context) { luaCmd.Run(ctx, rdb, keys) }\n"
    assert _go(redis, "github.com/redis/go-redis/v9", "context", "os/exec") == []


def test_go_queries_groups_and_connections():
    sql = "func f(ctx context.Context, db *sql.DB) {\n db.Query(q)\n db.QueryContext(ctx, q)\n db.ExecContext(context.Background(), q)\n}\n"
    assert [r[2] for r in _go(sql, "database/sql", "context")] == ["none", "passed_in", "none"]
    group = "type s struct {\n wg sync.WaitGroup // all workers\n}\nfunc (x *s) f() { x.wg.Wait() }\n"
    assert _go(group, "sync") == [("queue", "x.wg.Wait", "none")]
    conn = "func f() { conn, _ := net.Dial(a, b)\n %s conn.Read(b) }\n"
    assert [r[2] for r in _go(conn % "", "net")] == ["none"]
    assert [r[2] for r in _go(conn % "conn.SetReadDeadline(t)\n", "net")] == ["configured"]


def test_a_go_channel_receive():
    code = (
        "func f(ctx context.Context, in <-chan int) {\n"
        " <-done\n v := <-in\n use(<-in)\n out <- v\n"
        " <-ctx.Done()\n <-time.After(d)\n <-timer.C\n"
        " sem := make(chan struct{}, 4)\n sem <- struct{}{}\n <-sem\n"
        " lock <- true\n defer func() { <-lock }()\n"
        " sig := make(chan os.Signal, 1)\n signal.Notify(sig)\n <-sig\n"
        " select {\n case <-done:\n case v := <-in:\n }\n}\n"
    )
    assert [r[1] for r in _go(code, "context")] == ["<-done", "<-in", "<-in"]


def test_other_languages_have_no_rows():
    assert extract_wait_sites("javascript", "fetch(url)") == []
    assert extract_wait_sites("java", "future.get();") == []


_PY_HEAD = "import asyncio, queue, requests, socket, subprocess\ndef f():\n"
_GO_HEAD = 'import (\n"context"\n"net/http"\n"os/exec"\n)\nfunc f() {\n'


@pytest.mark.parametrize(
    ("lang", "unit"),
    [
        ("python", " x = requests.get("),
        ("python", " q = queue.Queue()\n q.get()\n"),
        ("python", " p = subprocess.Popen(c)\n p.wait()\n"),
        ("python", " self.s = socket.socket()\n self.s.recv(1)\n"),
        ("python", " s = socket.socket()\n s.settimeout(3)\n s.recv(1)\n"),
        ("python", "a.b.c("),
        ("python", "def g():\n "),
        ("go", " <-c "),
        ("go", " ctx := context.Background()\n exec.CommandContext(ctx, a).Run()\n"),
        ("go", " req, _ := http.NewRequest(a)\n http.DefaultClient.Do(req)\n"),
        ("go", " s.c = &http.Client{}\n s.c.Get(u)\n"),
    ],
)
def test_hostile_input_takes_time_in_line_with_its_size(lang, unit):
    head = _PY_HEAD if lang == "python" else _GO_HEAD
    # Both sizes are larger than `_BACK_SCAN`, so both pay for a full look back.
    assert_scales_linearly(
        lambda n: extract_wait_sites(lang, head + unit * (n // len(unit))), 40_000, 160_000, repeats=3, what=unit
    )


def _has_waits(path):
    if path.suffix not in (".db", ".sqlite"):
        return False
    with sqlite3.connect(path) as con:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE name = 'wait_site_data'").fetchall())


def test_a_scan_stores_the_rows_and_keeps_them_out_of_the_reports(tmp_path, monkeypatch):
    reports = _scan_reports(tmp_path, monkeypatch)
    db = next(p for p in tmp_path.rglob("*") if _has_waits(p))
    with sqlite3.connect(db) as con:
        rows = con.execute("SELECT wait_kind, construct, limit_source, line_number FROM wait_site_data").fetchall()
        repo = con.execute("SELECT repo_name FROM repo_data").fetchone()[0]
    assert rows == [("network", "requests.get", "none", 5)]
    assert all(reports.values()), "a report was not written"
    assert not [
        kind for kind, text in reports.items() if re.search(r"wait[ _]site|calls that wait", text, re.IGNORECASE)
    ]
    site = load_galaxy_ir(str(db), repo).files["client.py"].wait_sites[0]
    assert (site.wait_kind, site.construct, site.limit, site.line) == rows[0]
    restored = StateRehydrator(str(db)).load_state(repo)["ram_cache"]["client.py"]["wait_sites"]
    assert restored == [{"wait_kind": "network", "construct": "requests.get", "limit": "none", "line": 5}]


def test_the_channel_is_hidden_until_the_blind_test_passes():
    channel = CHANNELS_BY_NAME["wait_site"]
    assert not channel.validated
    assert "wait_sites" not in {s.key for s in AUDIT_SECTIONS} | {s.key for s in FACT_LINES}
    row = {"wait_kind": "network", "construct": "requests.get", "limit": "none", "line": 4}
    assert "requests.get" in channel.llm_line.render({"wait_sites": [row]})[0]
    assert "1 with no limit seen" in channel.llm_summary.render([{"wait_sites": [row]}])
    assert OPEN_LIMITS == {"none", "unlimited"}
