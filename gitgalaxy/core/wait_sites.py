# ==============================================================================
# GitGalaxy Core: Wait Sites Fact Channel (#12650, Part of #11518)
#
# PURPOSE:
# Names each Python and Go call that waits on a network, a process or a queue, and says what limits the wait:
#   wait_kind : network | process | queue (a queue, channel, thread, future, event or wait group)
#   limit     : own         the call carries its own limit (`timeout=5`)
#               passed_in   it gets a context the caller made
#               configured  the object, or a block around the call, sets one (`settimeout`, `http.Client{Timeout: ...}`)
#               library     the library sets one by default (`_LIBRARY` names the source)
#               unknown     it cannot be told from this file
#               unlimited   the limit is written as "none" (`timeout=None`)
#               none        nothing limits it
# Only the last two are findings (`OPEN_LIMITS`), and they mean "no limit seen here", never "this will hang".
#
# HOW: a call counts only when its import or its object says what it is. Imports give full names, and an object is
# followed to where the file creates or declares it. A name alone proves nothing: `luaCmd.Run(ctx, rdb)` is Redis.
#
# STATED LIMITS: one file at a time, so a limit set in another file is missed. Libraries not listed here are missed.
# Left out on purpose: opening a TCP connection (the OS gives up on it), `accept()` (idle, not stuck), locks, `select`
# and `for ... range` over a channel, and local file IO.
#
# DISCIPLINE: bounded regexes over shielded text; one linear argument scan per call.
# ==============================================================================
from __future__ import annotations

import bisect
import re
from typing import Any, NamedTuple

from gitgalaxy.core.scarcity_bounds import _extract_call_args, _shield_strings_and_comments, _split_kwarg

OPEN_LIMITS: frozenset[str] = frozenset({"none", "unlimited"})
WAIT_DIALECTS: dict[str, str] = {"python": "python", "embedded_python": "python", "go": "go"}

_SITE_CAP = 200
_SPAN_SCAN = 20_000
_BACK_SCAN = 20_000  # how far back a call looks for what its function said
_LINE_SCAN = 200

_NET, _PROC, _QUEUE = "network", "process", "queue"


class _Wait(NamedTuple):
    """How one waiting call takes its limit."""

    kind: str
    arg: int | None = None  # the limit's position, when it can be passed by position
    keyword: bool = True  # whether `timeout=` exists; `Queue.join()` has none


class _Type(NamedTuple):
    """An object that has waiting methods."""

    methods: dict[str, _Wait]
    default: str = "none"  # what limits a call when nothing in the file does


# Where each default comes from:
#   requests  sessions.py `timeout=None`            httpx    _config.py DEFAULT_TIMEOUT_CONFIG = 5 s
#   aiohttp   client reference: total=5*60          redis-py None up to 7.0, 5 s after: `unknown`
#   go-redis  options.go ReadTimeout: 3 s or 5 s    net/http client.go "A Timeout of zero means no timeout"
#   libpq     connect_timeout "not specified means wait indefinitely"
_HTTP = ("get", "post", "put", "patch", "delete", "head", "options", "request")
_NET_CALL = _Wait(_NET)
_HTTP_METHODS = dict.fromkeys((*_HTTP, "send", "stream"), _NET_CALL)
_REDIS_COMMANDS = [
    "get",
    "set",
    "mget",
    "mset",
    "setex",
    "setnx",
    "delete",
    "exists",
    "expire",
    "incr",
    "decr",
    "hget",
    "hset",
    "hgetall",
    "hmget",
    "hdel",
    "hincrby",
    "lpush",
    "rpush",
    "lpop",
    "rpop",
    "lrange",
    "llen",
    "sadd",
    "srem",
    "smembers",
    "zadd",
    "zrem",
    "zrange",
    "zrangebyscore",
    "zcard",
    "publish",
    "eval",
    "evalsha",
    "execute",
    "ping",
]

_PY_TYPES: dict[str, _Type] = {
    "requests": _Type(_HTTP_METHODS),
    "httpx": _Type(_HTTP_METHODS, "library"),
    "aiohttp": _Type(dict.fromkeys(_HTTP, _NET_CALL), "library"),
    "socket": _Type(dict.fromkeys(("recv", "recvfrom", "recv_into", "sendall"), _Wait(_NET, keyword=False))),
    "http.client": _Type({"getresponse": _Wait(_NET, keyword=False)}),
    "redis": _Type(dict.fromkeys(_REDIS_COMMANDS, _Wait(_NET, keyword=False)), "unknown"),
    "popen": _Type({"wait": _Wait(_PROC, 0), "communicate": _Wait(_PROC, 1)}),
    "aio_process": _Type({"wait": _Wait(_PROC, keyword=False), "communicate": _Wait(_PROC, keyword=False)}),
    "mp_process": _Type({"join": _Wait(_PROC, 0)}),
    "queue": _Type({"get": _Wait(_QUEUE, 1), "join": _Wait(_QUEUE, keyword=False)}),
    "aio_queue": _Type({"get": _Wait(_QUEUE, keyword=False), "join": _Wait(_QUEUE, keyword=False)}),
    "event": _Type({"wait": _Wait(_QUEUE, 0)}),
    "aio_event": _Type({"wait": _Wait(_QUEUE, keyword=False)}),
    "thread": _Type({"join": _Wait(_QUEUE, 0)}),
    "future": _Type({"result": _Wait(_QUEUE, 0), "exception": _Wait(_QUEUE, 0)}),
    "executor": _Type({}),
}
_PY_CTORS: dict[str, str] = {
    "requests.Session": "requests", "requests.session": "requests", "requests.sessions.Session": "requests",
    "httpx.Client": "httpx", "httpx.AsyncClient": "httpx", "aiohttp.ClientSession": "aiohttp",
    "socket.socket": "socket", "socket.create_connection": "socket",
    "http.client.HTTPConnection": "http.client", "http.client.HTTPSConnection": "http.client",
    "redis.Redis": "redis", "redis.StrictRedis": "redis", "redis.from_url": "redis", "redis.Redis.from_url": "redis",
    "redis.asyncio.Redis": "redis", "redis.asyncio.from_url": "redis",
    "subprocess.Popen": "popen",
    "asyncio.create_subprocess_exec": "aio_process", "asyncio.create_subprocess_shell": "aio_process",
    "asyncio.subprocess.Process": "aio_process",
    "multiprocessing.Process": "mp_process",
    "queue.Queue": "queue", "queue.LifoQueue": "queue", "queue.PriorityQueue": "queue", "queue.SimpleQueue": "queue",
    "multiprocessing.Queue": "queue", "multiprocessing.JoinableQueue": "queue",
    "asyncio.Queue": "aio_queue", "asyncio.PriorityQueue": "aio_queue", "asyncio.LifoQueue": "aio_queue",
    "threading.Event": "event", "threading.Condition": "event", "threading.Barrier": "event",
    "multiprocessing.Event": "event", "asyncio.Event": "aio_event", "asyncio.Condition": "aio_event",
    "threading.Thread": "thread", "threading.Timer": "thread",
    "concurrent.futures.Future": "future",
    "concurrent.futures.ThreadPoolExecutor": "executor", "concurrent.futures.ProcessPoolExecutor": "executor",
}  # fmt: skip
_PY_CALLS: dict[str, tuple[_Wait, str]] = {
    **{f"requests.{m}": (_NET_CALL, "none") for m in _HTTP},
    **{f"httpx.{m}": (_NET_CALL, "library") for m in (*_HTTP, "stream")},
    "urllib.request.urlopen": (_Wait(_NET, 2), "none"),
    "urllib.request.urlretrieve": (_Wait(_NET, keyword=False), "none"),
    "smtplib.SMTP": (_Wait(_NET, 3), "none"),
    "smtplib.SMTP_SSL": (_Wait(_NET, 5), "none"),
    "ftplib.FTP": (_Wait(_NET, 4), "none"),
    "ftplib.FTP_TLS": (_NET_CALL, "none"),
    "psycopg2.connect": (_NET_CALL, "none"),
    "psycopg.connect": (_NET_CALL, "none"),
    **{f"subprocess.{m}": (_Wait(_PROC), "none") for m in ("run", "call", "check_call", "check_output")},
    "subprocess.getoutput": (_Wait(_PROC, keyword=False), "none"),
    "subprocess.getstatusoutput": (_Wait(_PROC, keyword=False), "none"),
    "os.system": (_Wait(_PROC, keyword=False), "none"),
    "os.waitpid": (_Wait(_PROC, keyword=False), "none"),
    "concurrent.futures.wait": (_Wait(_QUEUE, 1), "none"),
    "concurrent.futures.as_completed": (_Wait(_QUEUE, 1), "none"),
    "asyncio.wait": (_Wait(_QUEUE), "none"),
}

_SQL = dict.fromkeys(("Query", "QueryRow", "Exec", "Ping", "QueryContext", "QueryRowContext", "ExecContext", "PingContext"),
                     _Wait(_NET, 0, keyword=False))  # fmt: skip
_CMD = dict.fromkeys(("Run", "Output", "CombinedOutput", "Wait"), _Wait(_PROC, keyword=False))
_WAIT_ONLY = {"Wait": _Wait(_QUEUE, keyword=False)}
_GO_TYPES: dict[str, _Type] = {
    "http.Client": _Type(dict.fromkeys(("Do", "Get", "Post", "Head", "PostForm"), _Wait(_NET, 0, keyword=False))),
    "exec.Cmd": _Type(_CMD),
    "sql": _Type(_SQL),
    "net.Conn": _Type({"Read": _Wait(_NET, keyword=False)}),
    "group": _Type(_WAIT_ONLY),
    "go-redis": _Type(
        dict.fromkeys(["Get", "Set", "Del", "Exists", "Expire", "Incr", "HGet", "HSet", "HGetAll", "LPush", "RPush", "LRange", "SAdd", "SMembers", "ZAdd", "ZRange", "Publish", "Eval", "EvalSha", "Ping"], _Wait(_NET, keyword=False)),
        "library",
    ),
}  # fmt: skip
_GO_CTORS: dict[str, str] = {
    "net/http.Client": "http.Client", "os/exec.Command": "exec.Cmd", "os/exec.CommandContext": "exec.Cmd",
    "os/exec.Cmd": "exec.Cmd", "database/sql.Open": "sql", "database/sql.OpenDB": "sql", "database/sql.DB": "sql",
    "database/sql.Tx": "sql", "database/sql.Stmt": "sql", "database/sql.Conn": "sql",
    "net.Dial": "net.Conn", "net.DialTimeout": "net.Conn", "net.Conn": "net.Conn", "net.TCPConn": "net.Conn",
    "sync.WaitGroup": "group", "sync.Cond": "group", "sync.NewCond": "group",
    "golang.org/x/sync/errgroup.Group": "group", "golang.org/x/sync/errgroup.WithContext": "group",
    **{f"github.com/{path}.{name}": "go-redis"
       for path in ("redis/go-redis/v9", "go-redis/redis/v8", "go-redis/redis/v7", "go-redis/redis")
       for name in ("NewClient", "Client")},
}  # fmt: skip
_GO_CALLS: dict[str, tuple[_Wait, str]] = {
    **{f"net/http.{m}": (_Wait(_NET, keyword=False), "none") for m in ("Get", "Post", "Head", "PostForm")},
}
# Declared without being built here: something else may have set its limit.
_LIMIT_SET_WHERE_BUILT = frozenset(
    {"http.Client", "exec.Cmd", "net.Conn", "socket", "http.client", "httpx", "aiohttp", "redis", "future"}
)

_LIMIT_WORD_RE = re.compile(r"time_?out", re.IGNORECASE)
_NO_LIMIT_RE = re.compile(r"(?:None|-[ \t]{0,2}\d{1,9}|(?:httpx\.|aiohttp\.Client)?Timeout\((?:None|total=None)?\))\Z")
_CALL_RE = re.compile(r"(?<![\w.])([A-Za-z_]\w{0,60}(?:\.[A-Za-z_]\w{0,60}){0,5})[ \t]{0,4}(?=\()")
_CHAIN_RE = re.compile(r"\s{0,200}\.\s{0,80}([A-Za-z_]\w{0,60})(?=\()")
_ASSIGNED_RE = re.compile(
    r"(?<![\w.])([A-Za-z_][\w.]{0,120})(?:[ \t]{0,4},[ \t]{0,4}\w{1,60})?[ \t]{0,4}(?::[^=\n(]{1,80})?:?=[ \t]{0,4}(?:await[ \t]{1,4})?[&*]?(\[?)\s{0,40}\Z"
)
_FIELD_RE = re.compile(r"(?:^|[{,])[ \t]{0,40}([A-Za-z_]\w{0,60}):[ \t]{0,40}[&*]?\Z", re.MULTILINE)
_AS_RE = re.compile(r"[ \t]{0,4}as[ \t]{1,4}([A-Za-z_][\w.]{0,120})")


def _close_of(text: str, opening: int) -> int:
    """The position of the bracket that closes the one at `opening`, or the end of the scan."""
    depth = 0
    end = min(len(text), opening + _SPAN_SCAN)
    for m in re.compile(r"[()\[\]{}]").finditer(text, opening, end):
        depth += 1 if m.group() in "([{" else -1
        if depth == 0:
            return m.start()
    return end


class _Object(NamedTuple):
    pos: int
    scope: int  # start of the function that holds it, -1 outside any
    type: str
    limit: str


class _File:
    """What one file says about its own names."""

    def __init__(self, dialect: str, raw: str) -> None:
        self.python = dialect == "python"
        self.raw = raw
        self.text = _shield_strings_and_comments(raw, dialect)
        self.types = _PY_TYPES if self.python else _GO_TYPES
        self.ctors = dict(_PY_CTORS if self.python else _GO_CTORS)
        self.calls = _PY_CALLS if self.python else _GO_CALLS
        self.imports = _python_imports(self.text) if self.python else _go_imports(raw)
        self.objects: dict[str, list[_Object]] = {}
        self.by_scope: dict[tuple[str, int], list[_Object]] = {}  # the same, in file order
        self.set_later: dict[tuple[int, int, str], str] = {}  # limits given after an object is built
        self.fields: dict[str, _Object | None] = {}
        self.starts, self.parents = self._functions()
        self.lines = [m.start() for m in re.finditer(r"\n", raw)]

    # --- functions ----------------------------------------------------------------------------------------------------

    def _functions(self) -> tuple[list[int], list[tuple[int, int]]]:
        """Each function's start, with its parent's start and its end."""
        if not self.python:
            tops = [m.start() for m in re.finditer(r"^func\b", self.text, re.MULTILINE)]
            return tops, [(-1, end) for end in (*tops[1:], len(self.text))][: len(tops)]
        starts: list[int] = []
        spans: list[tuple[int, int]] = []
        stack: list[tuple[int, int]] = []
        for m in re.finditer(
            r"^([ \t]*)(?:(?:async[ \t]{1,4})?(def)\b|(class)\b|(?=[^\s)\]}#]))", self.text, re.MULTILINE
        ):
            indent = len(m.group(1).expandtabs(8))
            while stack and stack[-1][0] >= indent:
                spans[stack[-1][1]] = (spans[stack[-1][1]][0], m.start())
                stack.pop()
            if m.group(2):
                spans.append((starts[stack[-1][1]] if stack else -1, len(self.text)))
                stack.append((indent, len(starts)))
                starts.append(m.start())
        return starts, spans

    def scopes(self, pos: int) -> list[int]:
        """The functions around `pos`, innermost first, then -1 for the module."""
        i = bisect.bisect_right(self.starts, pos) - 1
        while i >= 0 and self.parents[i][1] <= pos:
            i -= 1
            if not self.python:
                return [-1]
        found = []
        start = self.starts[i] if i >= 0 else -1
        while start != -1:
            found.append(start)
            start = self.parents[bisect.bisect_left(self.starts, start)][0]
        return [*found, -1]

    def begin(self, pos: int) -> int:
        """Where to start reading what the function around `pos` said before it."""
        return max(self.scopes(pos)[0], pos - _BACK_SCAN, 0)

    def line(self, pos: int) -> int:
        return bisect.bisect_left(self.lines, pos) + 1

    # --- names --------------------------------------------------------------------------------------------------------

    def full_name(self, name: str) -> str:
        head, _, rest = name.partition(".")
        path = self.imports.get(head)
        if path is None:
            return name if self.python and not rest and name in self.ctors else ""
        return f"{path}.{rest}" if rest else path

    def bind(self, name: str, pos: int, type_: str, limit: str) -> None:
        self.add(name, _Object(pos, self.scopes(pos)[0], type_, limit))

    def add(self, name: str, obj: _Object) -> None:
        self.objects.setdefault(name, []).append(obj)
        bisect.insort_left(self.by_scope.setdefault((name, obj.scope), []), obj, key=lambda o: o.pos)
        self.fields.clear()

    def object_at(self, name: str, pos: int) -> _Object | None:
        """What `name` is at `pos`: the nearest earlier binding in reach, or for a field, any binding in the file."""
        if name in self.objects:
            for scope in self.scopes(pos):
                found = self.by_scope.get((name, scope), [])
                before = len(found) if scope == -1 else bisect.bisect_left(found, pos, key=lambda o: o.pos)
                if before:
                    return self._current(found[before - 1])
        if "." not in name:
            return None
        key = name if self.python else "." + name.rpartition(".")[2]
        if key not in self.fields:
            self.fields[key] = self._field(key)
        return self.fields[key]

    def _current(self, obj: _Object) -> _Object:
        return obj._replace(limit=self.set_later.get(obj[:3], obj.limit))

    def _field(self, key: str) -> _Object | None:
        if self.python:
            found = self.objects.get(key, [])
        else:  # `s.client` is the field `client`, set as `client: ...` or `s.client = ...`
            found = [o for name, objs in self.objects.items() if name.endswith(key) for o in objs]
        if not found or any(o.type != found[0].type for o in found):
            return None
        first = self._current(found[0])
        same = all(self._current(o).limit == first.limit for o in found)
        return first if same else first._replace(limit="unknown")

    # --- limits -------------------------------------------------------------------------------------------------------

    def context(self, name: str, pos: int) -> str:
        """What a Go context argument limits: nothing when this function made it from `Background()`."""
        if re.match(r"context\.(?:Background|TODO)\(", name):
            return "none"
        if not re.fullmatch(r"\w{1,60}", name):
            return "passed_in"
        begin = self.begin(pos)
        made = None
        for m in re.compile(rf"\b{name}\b[^\n=]{{0,40}}:?=[ \t]*([^\n]{{0,160}})").finditer(self.text, begin, pos):
            made = m.group(1)
        if made is None:
            return "passed_in"
        if re.search(r"\.With(?:Timeout|Deadline)\(", made):
            return "configured"
        return "none" if re.match(r"context\.(?:Background|TODO)\(", made) else "passed_in"

    def limit_of(self, wait: _Wait, args: list[tuple[str, str]], default: str) -> str:
        """How a Python call is limited by its own arguments, else `default`."""
        star = False
        for raw, shielded in args:
            key, _raw, value = _split_kwarg(raw, shielded)
            if key is not None and _LIMIT_WORD_RE.search(key):
                return "unlimited" if _NO_LIMIT_RE.match(value.strip()) else "own"
            star = star or shielded.strip().startswith("**")
        plain = [s.strip() for r, s in args if _split_kwarg(r, s)[0] is None and not s.strip().startswith("*")]
        if wait.arg is not None and len(plain) > wait.arg and plain[wait.arg]:
            return "unlimited" if _NO_LIMIT_RE.match(plain[wait.arg]) else "own"
        if star and wait.keyword and default != "library":
            return "unknown"
        return default

    def object_limit(self, type_: str, name: str, args: list[tuple[str, str]], braces: str, pos: int) -> str:
        """The limit an object gets where the file builds it."""
        default = self.types[type_].default
        if self.python:
            if name == "socket.create_connection" and len(args) > 1:
                return "configured"
            if type_ in ("requests", "popen", "queue", "thread", "future", "event", "executor"):
                return default  # their constructors set no limit on later waits
            limit = self.limit_of(_Wait(_NET), args, default)
            return "configured" if limit == "own" else limit
        if type_ == "exec.Cmd" and name.endswith("CommandContext") and args:
            return self.context(args[0][1].strip(), pos)
        if type_ in ("http.Client", "go-redis"):
            timeout = re.search(r"\b(?:Read)?Timeout:[ \t]{0,20}([^,\n}]{1,80})", braces)
            if timeout:
                forever = r"-1|0" if type_ == "http.Client" else r"-[12]"
                return "unlimited" if re.fullmatch(forever, timeout.group(1).strip()) else "configured"
            if re.search(r"\bTransport:", braces):
                return "unknown"  # a transport can carry its own limits
            if type_ == "go-redis" and not braces:
                return "unknown"
        return default


def _python_imports(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for m in re.finditer(r"^[ \t]*import[ \t]{1,4}([\w., \t]{1,400})", text, re.MULTILINE):
        for part in m.group(1).split(","):
            words = part.split()
            if len(words) == 3 and words[1] == "as":
                found[words[2]] = words[0]
            elif words:
                found[words[0].split(".")[0]] = words[0].split(".")[0]
    pattern = r"^[ \t]*from[ \t]{1,4}([\w.]{1,120})[ \t]{1,4}import[ \t]{0,4}(?:\(([^()]{1,2000})\)|([^\n(]{1,400}))"
    for m in re.finditer(pattern, text, re.MULTILINE):
        for part in (m.group(2) or m.group(3)).split(","):
            words = part.split()
            if words:
                found[words[-1]] = f"{m.group(1)}.{words[0]}"
    return found


def _go_imports(raw: str) -> dict[str, str]:
    found: dict[str, str] = {}
    blocks = [m.group(1) for m in re.finditer(r"^import[ \t]{0,4}\(([^()]{1,20000})\)", raw, re.MULTILINE)]
    blocks += [m.group(1) for m in re.finditer(r"^import[ \t]{1,4}([^\n(]{1,300})", raw, re.MULTILINE)]
    for block in blocks:
        for m in re.finditer(r'^[ \t]*(?:([\w.]{1,60})[ \t]{1,8})?"([^"\n]{1,200})"', block, re.MULTILINE):
            path = m.group(2)
            parts = path.split("/")
            last = parts[-2] if re.fullmatch(r"v\d{1,3}", parts[-1]) and len(parts) > 1 else parts[-1]
            found[m.group(1) or last.removeprefix("go-")] = path
    return found


# --- reading a file ---------------------------------------------------------------------------------------------------


def _subclasses(f: _File) -> None:
    """`class Worker(threading.Thread)`: building a Worker builds a thread."""
    for m in re.finditer(r"^[ \t]*class[ \t]{1,4}(\w{1,80})\(([\w., \t]{1,200})\)", f.text, re.MULTILINE):
        for base in m.group(2).split(","):
            full = f.full_name(base.strip())
            if full in ("socketserver.BaseRequestHandler", "socketserver.StreamRequestHandler"):
                f.bind("self.request", m.start(), "socket", "none")
            type_ = f.ctors.get(full)
            if type_ in ("thread", "mp_process"):
                f.ctors[m.group(1)] = type_


def _declared(f: _File) -> None:
    """Names given a type without being built: parameters, struct fields and `var` lines."""
    if f.python:
        pattern = r"(?<![\w.])((?:self\.)?[A-Za-z_]\w{0,60})[ \t]{0,2}:[ \t]{0,4}([A-Za-z_][\w.]{0,80})(?:\[[^\]\n]{0,80}\])?(?=[ \t]{0,4}(?:[,)=|\n]|\Z))"
    else:
        pattern = r"\b([A-Za-z_]\w{0,60})[ \t]{1,40}\*?([a-z]\w{0,40}\.[A-Z]\w{0,40})(?=[ \t]{0,400}(?:[,)`\n]|\Z))"
    for m in re.finditer(pattern, f.text):
        type_ = f.ctors.get(f.full_name(m.group(2)))
        if type_ is None:
            continue
        limit = "unknown" if type_ in _LIMIT_SET_WHERE_BUILT else f.types[type_].default
        if f.python and re.match(r"[ \t]{0,4}=", f.text[m.end() : m.end() + 5]):
            continue  # `x: T = T(...)` is read where it is built
        if f.python or f.scopes(m.start())[0] != -1:
            f.bind(m.group(1), m.start(), type_, limit)
        elif not re.match(r"var\b", f.text[f.text.rfind("\n", 0, m.start()) + 1 :]):
            if type_ == "group" or limit != "unknown":
                f.bind("." + m.group(1), m.start(), type_, limit)  # a struct field
            else:
                f.add("?" + m.group(1), _Object(m.start(), -1, type_, limit))
        else:
            built = "none" if type_ == "http.Client" else limit  # `var c http.Client` is a client with no timeout
            f.bind(m.group(1), m.start(), type_, built)


def _bind_target(f: _File, start: int, end: int, type_: str, limit: str) -> None:
    """Bind the name that the expression `text[start:end]` is stored in."""
    before = f.text[max(0, start - 260) : start]
    m = _ASSIGNED_RE.search(before)
    if m:
        f.bind(m.group(1) + ("[]" if m.group(2) else ""), start, type_, limit)
        return
    if f.python:
        m = _AS_RE.match(f.text, end + 1)
        if m:
            f.bind(m.group(1), start, type_, limit)
            return
        m = re.search(r"(?<![\w.])([A-Za-z_][\w.]{0,120})\.append\(\s{0,40}\Z", before)
        if m:
            f.bind(m.group(1) + "[]", start, type_, limit)
        return
    m = _FIELD_RE.search(before)
    if m:
        f.bind("." + m.group(1), start, type_, limit)


def _later_limits(f: _File) -> None:
    """`sock.settimeout(5)`, `conn.SetDeadline(...)`, `client.Timeout = ...`: a limit set after the object is built."""
    pattern = (
        r"(?<![\w.])([A-Za-z_][\w.]{0,120})\.(?:settimeout|setblocking)\(([^()\n]{0,80})"
        if f.python
        else r"(?<![\w.])([A-Za-z_][\w.]{0,120})\.(?:Set(?:Read)?Deadline\(|Timeout[ \t]{0,4}=(?!=))([^\n]{0,80})"
    )
    limits: dict[tuple[int, int, str], str] = {}
    for m in re.finditer(pattern, f.text):
        found = f.object_at(m.group(1), m.start()) or f.object_at(m.group(1), len(f.text))
        value = m.group(2).strip()
        if found is None:
            continue
        limit = "unlimited" if value in ("None", "True") else "configured"
        key = found[:3]
        # set both ways: which one holds depends on the path taken
        limits[key] = limit if limits.get(key, limit) == limit else "unknown"
    f.set_later = limits
    f.fields.clear()


def _loops(f: _File) -> None:
    """`for t in threads:` where the list was filled with threads, and `threads.append(t)`."""
    for m in re.finditer(
        r"(?<![\w.])([A-Za-z_][\w.]{0,120})\.append\([ \t]{0,4}([A-Za-z_][\w.]{0,120})[ \t]{0,4}\)", f.text
    ):
        item = f.object_at(m.group(2), m.start())
        if item:
            f.bind(m.group(1) + "[]", m.start(), item.type, item.limit)
    for m in re.finditer(
        r"\bfor[ \t]{1,4}(\w{1,60})[ \t]{1,4}in[ \t]{1,4}([A-Za-z_][\w.]{0,120})(?=[ \t]{0,4}[:\])])", f.text
    ):
        item = f.object_at(m.group(2) + "[]", m.start())
        if item:  # a comprehension uses the name before its `for`
            f.bind(m.group(1), f.text.rfind("\n", 0, m.start()) + 1, item.type, item.limit)


def _limited_blocks(f: _File) -> list[tuple[int, int]]:
    """Spans where Python code runs under a time limit: `wait_for(..., 5)` and `async with asyncio.timeout(5):`."""
    spans = []
    for m in re.finditer(
        r"\b(?:wait_for|asyncio\.timeout|async_timeout\.timeout|fail_after|move_on_after)[ \t]{0,2}(?=\()", f.text
    ):
        close = _close_of(f.text, m.end())
        args = _extract_call_args(f.text, f.raw, m.end())
        value = _split_kwarg(*args[-1])[2].strip() if args else "None"
        if value == "None":
            continue
        if m.group().strip() == "wait_for":
            spans.append((m.end(), close))
            continue
        line = f.text.rfind("\n", 0, m.start()) + 1
        head = f.text[line : m.start()]
        indent = len(head) - len(head.lstrip(" \t"))
        end = re.compile(rf"^[ \t]{{0,{indent}}}[^\s]", re.MULTILINE).search(f.text, close + 1)
        spans.append((close, end.start() if end else len(f.text)))
    return spans


def _go_limit(f: _File, obj: _Object, method: str, args: list[tuple[str, str]], pos: int) -> str:
    if obj.type == "sql":
        if method.endswith("Context") and args:
            return f.context(args[0][1].strip(), pos)
        return obj.limit
    if obj.type == "http.Client" and method == "Do" and obj.limit != "configured" and args:
        return _request_limit(f, args[0][1].strip(), pos, obj.limit)
    return obj.limit


def _request_limit(f: _File, request: str, pos: int, client: str) -> str:
    """`client.Do(req)`: the request's own context may limit it."""
    if not re.fullmatch(r"\w{1,60}", request):
        return "unknown"
    begin = f.begin(pos)
    made = None
    for m in re.compile(rf"\b{request}\b[^\n=]{{0,40}}:?=[ \t]*([\w.]{{1,80}})\(").finditer(f.text, begin, pos):
        made = m
    if made is None:
        return "unknown"
    if made.group(1).endswith("NewRequest"):
        return client
    args = _extract_call_args(f.text, f.raw, made.end() - 1)
    if made.group(1).endswith(("NewRequestWithContext", ".WithContext")) and args:
        limit = f.context(args[0][1].strip(), made.start())
        return client if limit == "none" else limit
    return "unknown"


def _receives(f: _File) -> list[tuple[int, str, str]]:
    """`<-ch` outside a `select`: Go's wait on a channel."""
    rows = []
    signals = {m.group(1) for m in re.finditer(r"\bsignal\.Notify\([ \t]{0,4}([\w.]{1,120})", f.text)}
    sent = {m.group(1) for m in re.finditer(r"(?<![\w.])([\w.]{1,120})[ \t]{0,4}<-[ \t]{0,4}struct\{\}\{\}", f.text)}
    buffered = r"(?<![\w.])([\w.]{1,120})[ \t]{0,4}:?[:=][ \t]{0,4}make\(chan struct\{\},[ \t]{0,4}(?!1\))"
    tokens = {n for n in sent for m in re.finditer(buffered, f.text) if m.group(1).split(".")[-1] == n.split(".")[-1]}
    locks = {  # `ch <- true; defer func() { <-ch }()` holds a channel as a lock
        m.group(1) for m in re.finditer(r"\bdefer func\(\)[ \t]{0,4}\{\s{0,80}<-[ \t]{0,4}([\w.]{1,120})", f.text)
    }
    locks = {n for n in locks if re.search(rf"(?<![\w.]){re.escape(n)}[ \t]{{0,4}}<-", f.text)}
    timers = {
        m.group(1)
        for m in re.finditer(r"(?<![\w.])([\w.]{1,120})[ \t]{0,4}:?=[ \t]{0,4}time\.(?:After|Tick)\(", f.text)
    }
    for m in re.finditer(r"<-[ \t]{0,4}(?!chan\b)([A-Za-z_][\w.]{0,120})(\(?)", f.text):
        before = f.text[max(0, m.start() - _LINE_SCAN) : m.start()].rpartition("\n")[2].rstrip()
        if before.endswith("chan") or re.search(r"\bcase\b", before):
            continue
        if before and before[-1] not in "=(,{:;!&|+-" and not re.search(r"\b(?:return|defer|go|if|range)\Z", before):
            continue  # `ch <- value` sends
        name = m.group(1)
        if m.group(2) or name.endswith(".C") or name in signals | tokens | timers | locks:
            continue  # `ctx.Done()`, `time.After(...)`, a timer, a signal to stop, or a semaphore
        rows.append((m.start(), "<-" + name, "none"))
    return rows


def _row(f: _File, kind: str, construct: str, limit: str, pos: int) -> dict[str, Any]:
    return {"wait_kind": kind, "construct": construct[-60:], "limit": limit, "line": f.line(pos)}


def extract_wait_sites(lang_id: str, code_stream: str) -> list[dict[str, Any]]:
    """The calls in one Python or Go file that wait on a network, a process or a queue.

    Returns a flat list of dicts in source order: `{wait_kind, construct, limit, line}`.
    """
    dialect = WAIT_DIALECTS.get((lang_id or "").lower())
    if dialect is None or not code_stream:
        return []
    f = _File(dialect, code_stream)
    if not any(path in _MODULES for path in _module_names(f)) and "<-" not in f.text:
        return []
    if f.python:
        _subclasses(f)
    _declared(f)

    calls = [(m.start(), m.group(1), m.end()) for m in _CALL_RE.finditer(f.text)]
    if not f.python:
        calls = [c for c in calls if not re.search(r"\bfunc[ \t]{1,4}\Z", f.text[max(0, c[0] - 8) : c[0]])]
    chained: list[tuple[int, str, str, str, int]] = []  # a method called straight on what a constructor returned
    for start, name, open_paren in calls:
        full = f.full_name(name)
        type_ = f.ctors.get(full) or (f.ctors.get(name) if f.python else None)
        if type_ is None and name.endswith(".submit"):
            pool = f.object_at(name[: -len(".submit")], start)
            type_ = "future" if pool and pool.type == "executor" else None
        if type_ is None:
            continue
        args = _extract_call_args(f.text, f.raw, open_paren)
        close = _close_of(f.text, open_paren)
        limit = f.object_limit(type_, full, args, f.text[open_paren:close], start)
        _bind_target(f, start, close, type_, limit)
        chain = _CHAIN_RE.match(f.text, close + 1)
        if chain and chain.group(1) in f.types[type_].methods:
            chained.append((start, f"{name}().{chain.group(1)}", type_, limit, chain.end()))
    if not f.python:
        for m in re.finditer(r"\b(\w{1,60}\.(?:Client|WaitGroup|Group|Cmd))(?=\{)", f.text):
            type_ = f.ctors.get(f.full_name(m.group(1)))
            if type_:
                close = _close_of(f.text, m.end())
                limit = f.object_limit(type_, m.group(1), [], f.text[m.end() : close], m.start())
                _bind_target(f, m.start(), close, type_, limit)
        for key in [k for k in f.objects if k.startswith("?")]:  # a field no code here fills
            if "." + key[1:] not in f.objects:
                for obj in f.objects.pop(key):
                    f.add("." + key[1:], obj)
    _later_limits(f)
    if f.python:
        _loops(f)

    rows: list[tuple[int, dict[str, Any]]] = []
    for start, construct, type_, limit, open_paren in chained:
        method = construct.rpartition(".")[2]
        wait = f.types[type_].methods[method]
        args = _extract_call_args(f.text, f.raw, open_paren)
        obj = _Object(start, -1, type_, limit)
        limit = f.limit_of(wait, args, limit) if f.python else _go_limit(f, obj, method, args, start)
        rows.append((start, _row(f, wait.kind, construct, limit, start)))
    for start, name, open_paren in calls:
        full = f.full_name(name)
        listed = f.calls.get(full)
        if listed:
            args = _extract_call_args(f.text, f.raw, open_paren)
            text = " ".join(raw for raw, _s in args)
            if "WNOHANG" in text:
                continue
            limit = f.limit_of(listed[0], args, listed[1]) if f.python else listed[1]
            if full == "os.waitpid" and len(args) > 1 and args[1][1].strip() != "0":
                limit = "unknown"  # the options may say "do not wait"
            if limit == "none" and full.startswith("psycopg") and "timeout" in text:
                limit = "own"
            if limit == "none" and full.startswith(("urllib", "smtplib", "ftplib")) and "setdefaulttimeout(" in f.text:
                limit = "configured"
            rows.append((start, _row(f, listed[0].kind, name, limit, start)))
            continue
        receiver, _, method = name.rpartition(".")
        if not receiver:
            continue
        if not f.python and full == f"{f.imports.get('http', '')}.DefaultClient.{method}":
            target: _Object | None = _Object(start, -1, "http.Client", "none")
        else:
            target = f.object_at(receiver, start)
        waits = f.types[target.type].methods.get(method) if target else None
        if target is None or waits is None:
            continue
        args = _extract_call_args(f.text, f.raw, open_paren)
        if f.python:
            if method == "get" and target.type == "queue" and args:
                first = _split_kwarg(*args[0])
                if first[2].strip() == "False" or re.search(
                    r"\bblock[ \t]{0,2}=[ \t]{0,2}False", " ".join(s for _r, s in args)
                ):
                    continue
            limit = f.limit_of(waits, args, target.limit)
            if method == "get" and re.search(
                rf"\bwhile not {re.escape(receiver)}\.empty\(\)[ \t]{{0,4}}:[^:]{{0,300}}\Z",
                f.text[max(0, start - 500) : start],
            ):
                continue  # read only while it holds something
            if limit in OPEN_LIMITS and target.type in ("popen", "socket"):
                begin = f.begin(start)
                if target.type == "popen" and _ended(f.text[begin:start], receiver):
                    continue
                if target.type == "socket" and re.search(r"\bselect\.select\(|\.poll\(", f.text[begin:start]):
                    limit = "unknown"  # it may wait there, with a limit, and only then read
        else:
            limit = _go_limit(f, target, method, args, start)
        rows.append((start, _row(f, waits.kind, name, limit, start)))
    if f.python:
        spans = _limited_blocks(f)
        for pos, row in rows:
            if row["limit"] in OPEN_LIMITS and any(a < pos < b for a, b in spans):
                row["limit"] = "configured"
    else:
        rows += [(pos, _row(f, _QUEUE, name, limit, pos)) for pos, name, limit in _receives(f)]
    rows.sort(key=lambda pair: pair[0])
    return [row for _pos, row in rows[:_SITE_CAP]]


def _ended(before: str, process: str) -> bool:
    """Whether the function has already killed this process or waited for it, so `wait()` only collects it."""
    return re.search(rf"(?<![\w.]){re.escape(process)}\.(?:kill|communicate)\(", before) is not None


def _module_names(f: _File) -> set[str]:
    return {path if not f.python else path.split(".")[0] for path in f.imports.values()}


# A file that imports none of these has nothing to find.
_MODULES = frozenset(
    {name.split(".")[0] for name in (*_PY_CTORS, *_PY_CALLS)} | {name.rpartition(".")[0] for name in (*_GO_CTORS, *_GO_CALLS)}
)  # fmt: skip
