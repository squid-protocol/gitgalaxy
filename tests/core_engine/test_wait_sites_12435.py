"""Wait sites (#12435): which calls wait, on what, and whether each has a limit; and the grade built on them."""

import pytest

from gitgalaxy.core.time_blindness import (
    GRADE_BLIND,
    GRADE_BLIND_RUNTIME_DEFAULTS,
    GRADE_BOUNDED,
    GRADE_PARTIAL,
    GRADE_UNEXPOSED,
    compute_time_blindness,
    grade_file_time_blindness,
)
from gitgalaxy.core.wait_sites import _CALL_WORDS, WAIT_DIALECTS, extract_wait_sites

_CASES = [
    ("python", "requests.get(url)", "network", "none"),
    ("python", "requests.get(url, timeout=5)", "network", "own"),
    ("python", "requests.get(url, timeout=None)", "network", "unlimited"),
    ("python", "requests.get(url, **kw)", "network", "unknown"),
    ("python", "subprocess.check_output(cmd)", "process", "none"),
    ("python", "subprocess.run(cmd, timeout=9)", "process", "own"),
    ("python", "for f in as_completed(fs): pass", "queue", "none"),
    ("python", "self.queue.get()", "queue", "none"),
    ("python", "self.queue.get(True, 5)", "queue", "own"),
    ("python", "future.result(5)", "queue", "own"),
    ("python", "s = socket.socket()\ns.settimeout(3)\nsock.recv(10)", "network", "configured"),
    ("python", "await asyncio.wait_for(queue.get(), 3)", "queue", "configured"),
    ("go", "http.Get(url)", "network", "none"),
    ("go", "db.QueryContext(ctx, q)", "network", "passed_in"),
    ("go", "c := http.Client{Timeout: d}\nclient.Do(req)", "network", "configured"),
    ("go", "cmd.Run()", "process", "none"),
    ("go", "wg.Wait()", "queue", "none"),
    ("java", "queue.take();", "queue", "none"),
    ("java", "future.get(5, TimeUnit.SECONDS);", "queue", "own"),
    ("java", "process.waitFor();", "process", "none"),
    ("kotlin", "client.newCall(request).execute()", "network", "none"),
    ("javascript", "fetch(url)", "network", "none"),
    ("javascript", "fetch(url, { signal })", "network", "own"),
    ("typescript", "axios.get(url, { timeout: 5 })", "network", "own"),
    ("c", "poll(fds, n, -1);", "network", "unlimited"),
    ("c", "poll(fds, n, 100);", "network", "own"),
    ("c", "select(m, &r, NULL, NULL, NULL);", "network", "unlimited"),
    ("c", "waitpid(pid, &st, 0);", "process", "none"),
    ("c", "send(fd, buf, n, 0);", "network", "none"),
    ("c", "fcntl(fd, F_SETFL, O_NONBLOCK);\ngetaddrinfo(h, p, &a, &r);", "network", "none"),
    ("cpp", "WaitForSingleObject(h, INFINITE);", "queue", "unlimited"),
    ("cpp", "cv_.wait_for(lk, 5s);", "queue", "own"),
    ("csharp", "await http.GetAsync(url, cancellationToken);", "network", "passed_in"),
    ("csharp", "proc.WaitForExit();", "process", "none"),
    ("rust", "TcpStream::connect(addr)?;", "network", "none"),
    ("rust", "rx.recv_timeout(d)?;", "queue", "own"),
]


@pytest.mark.parametrize(("lang", "code", "kind", "limit"), _CASES)
def test_a_wait_is_named_with_its_limit(lang, code, kind, limit):
    assert [(w["wait_kind"], w["limit"]) for w in extract_wait_sites(lang, code + "\n")] == [(kind, limit)]


def test_the_word_filter_covers_every_call():
    for lang, code, _kind, _limit in _CASES:
        assert any(word in code for word in _CALL_WORDS[WAIT_DIALECTS[lang]]), code


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("python", "open(path).read()"),
        ("python", "data.get('k')"),
        ("python", "', '.join(names)"),
        ("python", "# requests.get(url)\nx = 'requests.get(url)'"),
        ("python", "queue.get(block=False)"),
        ("c", "int connect(int fd, const struct sockaddr *a, socklen_t n);"),
        ("c", "waitpid(-1, &st, WNOHANG);"),
        ("c", "fread(buf, 1, n, f);"),
        ("cobol", "CALL 'X'."),
    ],
)
def test_what_does_not_wait_gives_no_row(lang, code):
    assert extract_wait_sites(lang, code + "\n") == []


def _file(path, code="", lang="python", **extra):
    return {"path": path, "lang_id": lang, "equations": {}, "wait_sites": extract_wait_sites(lang, code), **extra}


def test_local_file_io_is_its_own_column():
    f = _file("src/a.py", "open(p).read()\n", equations={"io": 3})
    res = grade_file_time_blindness(f)
    assert (res["grade"], res["local_io"]) == (GRADE_UNEXPOSED, True)
    assert compute_time_blindness([f])[1]["local_io_only_files"] == 1
    # A language whose calls are not read keeps `io` as a wait: nothing looked for the difference.
    assert (
        grade_file_time_blindness({"path": "a.rb", "lang_id": "ruby", "equations": {"io": 3}})["grade"] == GRADE_BLIND
    )


def test_opening_a_channel_is_not_waiting_on_it():
    f = _file("lib/a.c", "s = socket(AF_INET, SOCK_STREAM, 0);\n", "c", equations={"ipc_rpc_bridges": 1, "io": 1})
    assert grade_file_time_blindness(f)["grade"] == GRADE_UNEXPOSED
    assert compute_time_blindness([f])[1]["bridge_only_files"] == 1
    f = _file("lib/a.c", "recv(s, b, n, 0);\n", "c", equations={"ipc_rpc_bridges": 1})
    assert grade_file_time_blindness(f)["grade"] == GRADE_BLIND


def test_one_limit_anywhere_does_not_bound_the_file():
    """`galaxyscope.py`: seven `check_output` calls with no timeout beside an unrelated bound."""
    bound = [{"bound_kind": "timeout", "literal": "5", "line": 9}]
    f = _file("src/a.py", "subprocess.check_output(a)\n", scarcity_bounds=bound)
    assert grade_file_time_blindness(f)["grade"] == GRADE_PARTIAL
    f = _file("src/a.py", "subprocess.check_output(a, timeout=5)\n", scarcity_bounds=bound)
    assert grade_file_time_blindness(f)["grade"] == GRADE_BOUNDED


def test_a_handler_for_a_timeout_nobody_set_is_not_control():
    guard = [{"verb": "step_guard", "source_verb": "TimeoutError", "line": 3}]
    f = _file("src/a.py", "for f in as_completed(fs):\n    pass\n", temporal_verbs=guard)
    assert grade_file_time_blindness(f)["grade"] != GRADE_BOUNDED


def test_a_wait_with_no_signal_is_still_exposure():
    """requests `adapters.py` makes the HTTP call and graded `unexposed`."""
    assert grade_file_time_blindness(_file("src/a.py", "conn.urlopen(url)\n"))["grade"] == GRADE_BLIND


def test_a_runtime_is_not_unread_in_the_repo_that_defines_it():
    call = "client.newCall(request).execute()\n"
    user = _file("app/src/main/java/com/x/A.java", call, "java", raw_imports=["okhttp3.OkHttpClient"])
    assert compute_time_blindness([user])[1]["grade"] == GRADE_BLIND_RUNTIME_DEFAULTS
    own = _file("okhttp/src/main/java/okhttp3/Call.java", call, "java", raw_imports=["okhttp3.OkHttpClient"])
    summary = compute_time_blindness([own])[1]
    assert (summary["grade"], summary["recognized_runtimes"]) == (GRADE_BLIND, [])


@pytest.mark.parametrize(
    ("limited", "open_", "grade"),
    [(2, 1, GRADE_BOUNDED), (1, 1, GRADE_PARTIAL), (1, 2, GRADE_BLIND), (3, 2, GRADE_PARTIAL)],
)
def test_the_repo_takes_the_grade_two_thirds_of_its_files_share(limited, open_, grade):
    files = [_file(f"src/l{i}.py", "requests.get(u, timeout=5)\n") for i in range(limited)]
    files += [_file(f"src/o{i}.py", "requests.get(u)\n") for i in range(open_)]
    assert compute_time_blindness(files)[1]["grade"] == grade


def test_scripts_whose_calls_are_not_read_do_not_set_the_repo_grade():
    """curl: 59 Perl and shell scripts outvoted its own C."""
    scripts = [_file(f"scripts/s{i}.pl", lang="perl", equations={"io": 2}) for i in range(5)]
    limited = [_file("src/a.py", "requests.get(u, timeout=5)\n")]
    summary = compute_time_blindness(scripts + limited)[1]
    assert (summary["grade"], summary["unread_call_files"]) == (GRADE_BOUNDED, 5)
    assert compute_time_blindness(scripts)[1]["grade"] == GRADE_BLIND


def test_a_loop_that_waits_through_a_call_is_exposed():
    site = {"role": "host", "kind": "event_demux_via_call", "construct": "f -> poll", "line": 3}
    assert grade_file_time_blindness(_file("lib/a.c", lang="c", dispatch_role_sites=[site]))["grade"] == GRADE_BLIND
