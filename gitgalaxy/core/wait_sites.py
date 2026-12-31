# ==============================================================================
# GitGalaxy Core: Wait Sites Fact Channel (#12435, Part of #11518)
#
# PURPOSE:
# Names each call that hands control to something outside the program and waits
# for it, says what it waits on, and says whether the wait has a limit:
#   wait_kind : network | process | queue (a queue, thread, future, lock or event)
#   limit     : own         the call carries its own limit (`timeout=5`, `poll(fds, n, 100)`)
#               passed_in   it gets the caller's context or cancellation token
#               configured  the file sets a limit for that kind of wait elsewhere (`settimeout`, `CURLOPT_TIMEOUT`)
#               unknown     its arguments cannot be read (`**kwargs`)
#               unlimited   the limit is written as "none" (`timeout=None`, `-1`, `INFINITE`)
#               none        nothing limits it
#
# Local file IO is not here: a disk read has no limit to set. `time_blindness.py` reads this channel.
#
# STATED LIMITS: calls are known by name, so a wait behind a library that is not listed is missed. `configured` is read
# per file, not per object. A limit set in another file is not seen, and that call reads `none`.
#
# DISCIPLINE: bounded regexes over shielded text; one linear argument scan per hit.
# ==============================================================================
from __future__ import annotations

import re
from typing import Any

from gitgalaxy.core.scarcity_bounds import (
    _extract_call_args,
    _line_of,
    _line_starts,
    _shield_strings_and_comments,
    _split_kwarg,
)

WAIT_KINDS: tuple[str, ...] = ("network", "process", "queue")
OPEN_LIMITS: frozenset[str] = frozenset({"none", "unlimited"})

WAIT_DIALECTS: dict[str, str] = {
    "python": "python",
    "embedded_python": "python",
    "go": "go",
    "java": "java",
    "kotlin": "kotlin",
    "javascript": "javascript",
    "typescript": "javascript",
    "c": "c_cpp",
    "cpp": "c_cpp",
    "csharp": "csharp",
    "rust": "rust",
}

_SITE_CAP = 200

_HTTP = r"(?:get|post|put|patch|delete|head|options|request)"
# dialect -> (kind, pattern ending just before the call's `(`)
_CALLS: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "python": (
        (
            "network",
            re.compile(
                rf"(?<![\w.])(?:requests|httpx)\.(?:{_HTTP}|stream)(?=\()"
                rf"|\b\w{{0,30}}(?:session|http_client)\.{_HTTP}(?=\()"
                r"|(?<!def )\burlopen(?=\()|\bsocket\.create_connection(?=\()|\basyncio\.open_connection(?=\()"
                r"|\b\w{0,20}(?:sock|socket)\.(?:recv|recvfrom|recv_into|accept|connect)(?=\()"
                r"|\b(?:smtplib\.SMTP(?:_SSL)?|ftplib\.FTP(?:_TLS)?|http\.client\.HTTPS?Connection|websockets\.connect"
                r"|psycopg2?\.connect)(?=\()"
            ),
        ),
        (
            "process",
            re.compile(
                r"\bsubprocess\.(?:run|call|check_call|check_output)(?=\()|\.communicate(?=\()|\bos\.(?:system|waitpid)(?=\()"
                r"|\b\w{0,20}(?:proc|process|popen)\.wait(?=\()"
            ),
        ),
        (
            "queue",
            re.compile(
                r"(?<![\w.])(?:self\.)?\w{0,30}(?:queue|_q)\.(?:get|join)(?=\()|\bas_completed(?=\()|\bfutures\.wait(?=\()"
                r"|\b\w{0,20}(?:future|fut)\.result(?=\()|\b\w{0,20}(?:event|cond|condition|barrier)\.wait(?=\()"
                r"|\b\w{0,20}thread\.join(?=\()"
            ),
        ),
    ),
    "go": (
        (
            "network",
            re.compile(
                r"\bhttp\.(?:Get|Post|Head|PostForm)(?=\()|\b\w{0,20}[cC]lient\.(?:Do|Get|Post|Head)(?=\()"
                r"|\bnet\.(?:Dial|DialTimeout|DialTCP)(?=\()|\.DialContext(?=\()"
                r"|\b\w{0,20}(?:db|DB|tx|stmt)\.(?:Query|QueryRow|Exec|Ping)(?:Context)?(?=\()"
            ),
        ),
        ("process", re.compile(r"\b\w{0,20}[cC]md\.(?:Run|Output|CombinedOutput|Wait)(?=\()")),
        ("queue", re.compile(r"\b\w{0,20}(?:wg|WG|[wW]aitGroup|[gG]roup)\.Wait(?=\()|\b\w{0,20}[cC]ond\.Wait(?=\()")),
    ),
    "java": (
        (
            "network",
            re.compile(
                r"\bnew\s{1,4}Socket(?=\()|\.openConnection(?=\()|\.newCall\([^()\n]{0,120}\)\.execute(?=\()"
                r"|\b\w{0,20}[hH]ttpClient\.(?:send|execute)(?=\()|\b\w{0,20}[rR]estTemplate\.\w{1,30}(?=\()"
                r"|\bDriverManager\.getConnection(?=\()"
            ),
        ),
        ("process", re.compile(r"\b\w{0,20}(?:[pP]rocess|[pP]roc)\.waitFor(?=\()")),
        (
            "queue",
            re.compile(
                r"\b\w{0,30}[qQ]ueue\.take(?=\()|\b\w{0,30}[fF]uture\.get(?=\()|\b\w{0,30}(?:[lL]atch|[cC]ondition)\.await(?=\()"
                r"|\b\w{0,30}[tT]hread\.join(?=\()|\.awaitTermination(?=\()"
            ),
        ),
    ),
    "javascript": (
        (
            "network",
            re.compile(
                r"(?<![\w.$])(?:window\.|globalThis\.)?fetch(?=\()|(?<![\w$])axios(?:\.(?:get|post|put|patch|delete|head|request))?(?=\()"
                r"|\bhttps?\.(?:get|request)(?=\()"
            ),
        ),
        ("process", re.compile(r"(?<!function )\b(?:execSync|spawnSync|execFileSync)(?=\()")),
        ("queue", re.compile(r"\bAtomics\.wait(?=\()")),
    ),
    "c_cpp": (
        (
            "network",
            re.compile(
                r"(?<![\w.>:])(?:::)?(?:connect|accept4?|recv|recvfrom|recvmsg|send|sendto|sendmsg|getaddrinfo|curl_easy_perform|select|pselect|poll|ppoll"
                r"|epoll_p?wait)[ \t]{0,4}(?=\()"
            ),
        ),
        ("process", re.compile(r"(?<![\w.>:])(?:::)?(?:waitpid|wait4|wait|system|pclose)[ \t]{0,4}(?=\()")),
        (
            "queue",
            re.compile(
                r"(?<![\w.>:])(?:pthread_cond_(?:timed)?wait|pthread_join|sem_(?:timed)?wait|mq_(?:timed)?receive"
                r"|WaitForSingleObject|WaitForMultipleObjects)[ \t]{0,4}(?=\()"
                r"|\b\w{0,30}(?:cv|cond|condition)_{0,2}\.wait(?:_for|_until)?(?=\()"
            ),
        ),
    ),
    "csharp": (
        ("network", re.compile(r"\.(?:GetAsync|PostAsync|PutAsync|DeleteAsync|SendAsync|GetStringAsync|ConnectAsync)(?=\()")),
        ("process", re.compile(r"\.WaitForExit(?:Async)?(?=\()")),
        (
            "queue",
            re.compile(
                r"\bTask\.Wait(?:All|Any)(?=\()|\.WaitOne(?=\()|\b\w{0,30}(?:[sS]emaphore|[eE]vent|[tT]ask|[gG]ate)\.Wait(?:Async)?(?=\()"
                r"|\b\w{0,30}[tT]hread\.Join(?=\()"
            ),
        ),
    ),
    "rust": (
        ("network", re.compile(r"\bTcpStream::connect(?:_timeout)?(?=\()|\breqwest::(?:blocking::)?get(?=\()|\.send(?=\(\)\s{0,40}\.await)")),
        ("process", re.compile(r"\b\w{0,20}child\.wait(?:_with_output)?(?=\()|\.(?:output|status)(?=\(\)\s{0,4}(?:\?|\.))")),
        (
            "queue",
            re.compile(
                r"\b\w{0,20}(?:rx|receiver)\.recv(?:_timeout|_deadline)?(?=\()|\b\w{0,20}(?:handle|thread)\.join(?=\()"
                r"|\b\w{0,20}(?:cvar|condvar|cond)\.wait(?:_timeout)?(?=\()"
            ),
        ),
    ),
}  # fmt: skip
_CALLS["kotlin"] = _CALLS["java"]

# Every pattern above needs one of these words, so most files stop here (`test_the_word_filter_covers_every_call`).
_CALL_WORDS: dict[str, tuple[str, ...]] = {
    "python": ("requests.", "httpx.", "session.", "http_client.", "urlopen", "create_connection", "open_connection", "sock",
               "smtplib.", "ftplib.", "http.client", "websockets.", "psycopg", "subprocess.", ".communicate", "os.system",
               "os.waitpid", ".wait", ".get(", ".join(", "as_completed", ".result("),
    "go": ("http.", "lient.", "net.Dial", ".Dial", ".Query", ".Exec", ".Ping", ".Run(", ".Output(", ".CombinedOutput(", ".Wait("),
    "java": ("Socket", ".openConnection", ".execute", ".send(", "estTemplate", "DriverManager", ".waitFor", ".take(", ".get(",
             ".await", ".join("),
    "javascript": ("fetch(", "axios", "http.", "https.", "execSync", "spawnSync", "execFileSync", "Atomics"),
    "c_cpp": ("connect", "accept", "recv", "send", "getaddrinfo", "curl_easy_perform", "select", "poll", "epoll", "wait", "system",
              "pclose", "pthread_join", "mq_", "WaitFor"),
    "csharp": ("Async(", "WaitForExit", ".Wait", ".Join("),
    "rust": ("TcpStream", "reqwest", ".send(", ".wait", ".output(", ".status(", ".recv", ".join("),
}  # fmt: skip
_CALL_WORDS["kotlin"] = _CALL_WORDS["java"]

# A limit the file sets for one kind of wait, away from the call.
_NET, _PROC, _QUEUE = "network", "process", "queue"
_CONFIGURED: dict[str, tuple[tuple[str, re.Pattern[str]], ...]] = {
    "python": (
        (_NET, re.compile(r"\.settimeout\(|\bsetdefaulttimeout\(|\bClientTimeout\(|\bClient\([^()\n]{0,300}\btimeout[ \t]{0,4}=")),
    ),
    "go": (
        (_NET, re.compile(r"\b\w{0,30}Timeout[ \t]{0,20}:(?!=)|\.Set(?:Read|Write)?Deadline\(|\bNewRequestWithContext\(")),
        (_PROC, re.compile(r"\bexec\.CommandContext\(")),
    ),
    "java": (
        (_NET, re.compile(r"\.(?:setConnectTimeout|setReadTimeout|setSoTimeout|connectTimeout|readTimeout|callTimeout)\(")),
    ),
    "javascript": ((_NET, re.compile(r"\bAbortSignal\.timeout\(|\.setTimeout\(|\baxios\.create\([^()]{0,300}\btimeout\b")),),
    "c_cpp": ((_NET, re.compile(r"\bSO_RCVTIMEO\b|\bCURLOPT_TIMEOUT(?:_MS)?\b|\bO_NONBLOCK\b|\bSOCK_NONBLOCK\b|\bFIONBIO\b")),),
    "csharp": ((_NET, re.compile(r"\bTimeout[ \t]{0,4}=(?!=)")),),
    "rust": ((_NET, re.compile(r"\.(?:timeout|connect_timeout|set_read_timeout)\(")),),
}  # fmt: skip
_CONFIGURED["kotlin"] = _CONFIGURED["java"]

_ENCLOSING_LIMIT: dict[str, re.Pattern[str]] = {
    "python": re.compile(r"\b(?:asyncio\.wait_for|asyncio\.timeout|async_timeout\.timeout|fail_after|move_on_after)\("),
    "rust": re.compile(r"\btime::timeout\("),
    "kotlin": re.compile(r"\bwithTimeout(?:OrNull)?\("),
}
_ENCLOSING_SCAN = 300
# A socket's limit or non-blocking mode does not reach a name lookup.
_NEVER_CONFIGURED = frozenset({"getaddrinfo"})

_LIMIT_WORD_RE = re.compile(r"time_?out|deadline|\bsignal\b", re.IGNORECASE)
_TOKEN_ARG_RE = re.compile(r"\b(?:ctx|\w{0,20}Ctx|context|cancellation_?token|ct|token|stoppingToken)\b", re.IGNORECASE)
_NO_LIMIT_RE = re.compile(
    r"^(?:None|null|nullptr|NULL|undefined|INFINITE|-[ \t]{0,2}\d{1,9}|Timeout\.Infinite\w{0,8})$"
)
_NON_BLOCKING_RE = re.compile(r"\bWNOHANG\b|\bMSG_DONTWAIT\b|\bblock[ \t]{0,4}=[ \t]{0,4}False\b")
# The position of the limit in calls that take one by position.
_LIMIT_ARG: dict[str, int] = {
    "poll": 2, "ppoll": 2, "epoll_wait": 3, "epoll_pwait": 3, "select": 4, "pselect": 4,
    "WaitForSingleObject": 1, "WaitForMultipleObjects": 3, "Atomics.wait": 3,
}  # fmt: skip
_ALWAYS_LIMITED_RE = re.compile(r"timed|_timeout$|_deadline$|_for$|_until$|DialTimeout$")
# With any argument these take a time; with none they wait for good.
_TIME_IS_ONLY_ARG_RE = re.compile(
    r"\.(?:join|result|wait|waitFor|get|await|awaitTermination|Join|WaitOne|WaitForExit|Wait|WaitAsync)$"
)
_DECLARED_RE = re.compile(
    r"(?:\b(?!return\b|else\b|do\b|case\b|and\b|or\b|not\b|await\b|in\b)[A-Za-z_]\w{0,40}[ \t*&]{1,4})$"
)


def _limit_of(dialect: str, kind: str, name: str, args: list[tuple[str, str]], text: str) -> str:
    """How the call `name(args)` is limited by what is written in it."""
    if _ALWAYS_LIMITED_RE.search(name):
        return "own"
    base = name.split("::")[-1]
    if base in _LIMIT_ARG:
        idx = _LIMIT_ARG[base]
        value = args[idx][1].strip() if len(args) > idx else ""
        return ("unlimited" if _NO_LIMIT_RE.match(value) else "own") if value else "none"
    for raw, shielded in args:
        key, _raw_value, value = _split_kwarg(raw, shielded)
        if key is not None and _LIMIT_WORD_RE.search(key):
            return "unlimited" if _NO_LIMIT_RE.match(value.strip()) else "own"
    if dialect == "javascript" and _LIMIT_WORD_RE.search(text):
        return "own"
    if dialect in ("go", "csharp") and any(_TOKEN_ARG_RE.fullmatch(s.strip()) for _r, s in args):
        return "passed_in"
    if kind != "network" and _TIME_IS_ONLY_ARG_RE.search(name) and dialect not in ("go", "c_cpp"):
        if name.endswith(("queue.get", "_q.get")):  # get(block, timeout)
            return "own" if len(args) > 1 else "none"
        if args and args[0][1].strip():
            return "unlimited" if _NO_LIMIT_RE.match(args[0][1].strip()) else "own"
    if dialect == "python" and "**" in text:
        return "unknown"
    return "none"


def extract_wait_sites(lang_id: str, code_stream: str) -> list[dict[str, Any]]:
    """The calls in one file that wait on a network, a process or a queue.

    Returns a flat list of dicts in source order: `{wait_kind, construct, limit, line}`.
    """
    dialect = WAIT_DIALECTS.get((lang_id or "").lower())
    if dialect is None or not code_stream or not any(word in code_stream for word in _CALL_WORDS[dialect]):
        return []
    shielded = _shield_strings_and_comments(code_stream, dialect)
    if not any(pattern.search(shielded) for _kind, pattern in _CALLS[dialect]):
        return []
    starts = _line_starts(code_stream)
    configured = {kind for kind, pat in _CONFIGURED[dialect] if pat.search(shielded)}
    enclosing = _ENCLOSING_LIMIT.get(dialect)
    hits: list[tuple[int, dict[str, Any]]] = []
    for kind, pattern in _CALLS[dialect]:
        for m in pattern.finditer(shielded):
            if dialect == "c_cpp" and _DECLARED_RE.search(shielded[max(0, m.start() - 48) : m.start()]):
                continue  # `int connect(...)` declares it
            name = m.group(0).strip()
            open_paren = shielded.find("(", m.end())
            args = _extract_call_args(shielded, code_stream, open_paren)
            text = ",".join(s for _r, s in args)
            if _NON_BLOCKING_RE.search(text):
                continue
            limit = _limit_of(dialect, kind, name, args, text)
            if limit == "none":
                before = shielded[max(0, m.start() - _ENCLOSING_SCAN) : m.start()]
                if (kind in configured and name not in _NEVER_CONFIGURED) or (
                    enclosing is not None and enclosing.search(before)
                ):
                    limit = "configured"
            construct = " ".join(name.split())[-60:]
            hits.append(
                (
                    m.start(),
                    {"wait_kind": kind, "construct": construct, "limit": limit, "line": _line_of(starts, m.start())},
                )
            )
    hits.sort(key=lambda pair: pair[0])
    return [row for _pos, row in hits[:_SITE_CAP]]
