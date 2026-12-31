# ==============================================================================
# GitGalaxy Core: Time-Blindness Grade (#11524, Part of #11518)
#
# PURPOSE:
# Measures the rung-0 end of the time-management axis (#11518): exposure to
# waiting (blocking IO, network calls, IPC/RPC bridges, spawned concurrency,
# queue consumption, external job/service invocation) with no temporal control
# (no timeout/interval/delay bound, no deadline parameter carried in, no
# cancellation or step-guard path, no retry cap).
#
# Grades both per-file and per-repo (never flattened to a boolean):
#   - unexposed                       : no temporal exposure detected
#   - blind                           : exposure present, zero control constructs
#                                       anywhere, no recognized default-deadline
#                                       runtime detected
#   - blind (runtime defaults unread) : exposure present, zero explicit control
#                                       constructs, AND a recognized runtime /
#                                       framework with known default deadlines is
#                                       detected
#   - edge-aware                      : control exists only at the boundary (e.g.
#                                       deadline parameter dies at depth 1 with
#                                       no internal bounds or cancellation)
#   - partial                         : some exposed paths are bounded and some
#                                       are not (names the unbounded ones)
#   - bounded                         : every exposed path has a bound,
#                                       cancellation/guard, or inherited deadline
#
# HOW A FILE IS GRADED (#12435). Where the language's calls are read (`wait_sites.py`) and the file has some, each call
# needs its own limit: all limited is `bounded`, none limited and no control at all is `blind`, anything between is
# `partial`. One bound elsewhere in the file, or a handler for a timeout nobody sets, does not bound a call. A file whose
# only sign of waiting is local file IO is `unexposed` and counted in `local_io_only_files`; one that only opens channels
# (`socket`, `mmap`, `dlopen`) is `unexposed` and counted in `bridge_only_files`. Without named calls the
# older rule applies: any control construct counts for the whole file.
#
# HOW A REPO IS GRADED (#12435). It takes the grade that `REPO_GRADE_SHARE` of its exposed files share, else `partial`. Files in a language
# whose calls are not read, exposed only by a raw signal, are left out of that share when other exposed files exist, and
# counted in `unread_call_files`.
#
# EXPLICITLY NOT A SECURITY OR QUALITY SCORE:
# This is an architectural description only. It never modifies risk_vector or
# any vulnerability/quality score. A batch job that legitimately waits all night
# for a tape is `blind` and architecturally correct.
#
# DISCIPLINE:
#   - Pure O(files + functions + facts) aggregation over already-extracted
#     channels (equations/hit_vector, scarcity_bounds #11519, dispatch_role
#     #11520, temporal_verbs #11521, deadline_propagation #11523, raw_imports,
#     and mainframe fact channels). No regexes, no AST, no extra file reads.
#   - Production code files govern the repo-level grade (falling back to all
#     code files only when a repository has no production code files), matching
#     dispatch_role.py (#11520).
# ==============================================================================
from __future__ import annotations

from collections import Counter
from typing import Any

from gitgalaxy.core.deadline_propagation import IO_WAIT_SIGNALS, SUPPORTED_LANG_MAP
from gitgalaxy.core.dispatch_role import VIA_CALL_KIND
from gitgalaxy.core.path_roles import is_non_production_path
from gitgalaxy.core.wait_sites import OPEN_LIMITS, WAIT_DIALECTS

# ------------------------------------------------------------------------------
# Grade constants
# ------------------------------------------------------------------------------
GRADE_UNEXPOSED = "unexposed"
GRADE_BLIND = "blind"
GRADE_BLIND_RUNTIME_DEFAULTS = "blind (runtime defaults unread)"
GRADE_EDGE_AWARE = "edge-aware"
GRADE_PARTIAL = "partial"
GRADE_BOUNDED = "bounded"

ALL_GRADES: tuple[str, ...] = (
    GRADE_UNEXPOSED,
    GRADE_BLIND,
    GRADE_BLIND_RUNTIME_DEFAULTS,
    GRADE_EDGE_AWARE,
    GRADE_PARTIAL,
    GRADE_BOUNDED,
)

# The repo takes a grade when at least this share of its exposed files has it, otherwise it is `partial` (#12435). Set
# before any repo was measured with it: "every file" left all six repos `partial`.
REPO_GRADE_SHARE = 2 / 3

# Local file IO: seen, and reported in its own column, but not a wait that could have a limit.
LOCAL_IO = "local_io"

# `ipc_rpc_bridges` with no call that waits: `socket`, `bind`, `mmap`, `dlopen` open a channel and return. Also its own column.
BRIDGE_ONLY = "bridge_only"

# Exposed only by a raw signal, in a language whose calls are not read: it may wait or may only read a disk.
UNREAD_CALLS = "unread_calls"

# Cap on named unbounded files / entry points in repo summary JSON.
TOP_K = 50

# Honest caveats carried in every repo-level report (#11518 / #11524).
NOT_A_RISK_SCORE_CAVEAT = (
    "Architectural description only, not a security or quality score. A batch job "
    "that legitimately waits all night for a tape is 'blind' and correct."
)
RUNTIME_DEFAULTS_CAVEAT = (
    "Framework-supplied, HTTP-client, sidecar, and infrastructure timeouts live "
    "outside the repository boundary and cannot be read statically. Recognised "
    "runtimes with known default deadlines are reported as "
    "'blind (runtime defaults unread)' rather than 'blind'."
)
STATIC_BOUNDS_CAVEAT = (
    "Static analysis observes syntactic bounds, deadline parameters, and "
    "cancellation/guard verbs; it does not read runtime timeout magnitudes or "
    "dynamic forwarding (**kwargs, reflection, struct-field smuggling)."
)

CHANNELS_NOT_RUN_CAVEAT = (
    "The languages in 'channels_not_run' have exposed files here, but the channels named for them cannot read those "
    "languages. A file graded 'blind' there may have a bound, a cancellation or a deadline that nothing looked for."
)

# The CICS and JCL facts already carry these languages' temporal verbs, so they need no dialect of their own.
_VERBS_FROM_MAINFRAME_FACTS: frozenset[str] = frozenset({"cobol", "csd", "hlasm", "jcl", "pli"})

# Non-code / declarative / documentation languages skipped from exposure grading
# (note: JCL is intentionally NOT skipped because batch job flows are valid
# temporal artifacts).
_NON_CODE_LANGS: frozenset[str] = frozenset(
    {
        "bms",
        "cmake",
        "csd",
        "css",
        "csv",
        "db2_sql",
        "dockerfile",
        "hcl",
        "html",
        "ini",
        "json",
        "less",
        "makefile",
        "markdown",
        "md",
        "plaintext",
        "plsql",
        "postgres",
        "rst",
        "scss",
        "sql",
        "sqlite",
        "terraform",
        "text",
        "toml",
        "tsql",
        "xml",
        "yaml",
        "yml",
    }
)

# Signals that indicate temporal waiting exposure at the file/function level.
EXPOSURE_SIGNALS: tuple[str, ...] = (
    "io",
    "ipc_rpc_bridges",
    "concurrency",
)

# Temporal verbs (#11521) that represent waiting or spawned concurrent work.
_EXPOSURE_VERBS: frozenset[str] = frozenset({"spawn_detached", "await_event", "collect"})

# Scarcity bound kinds (#11519) that act as temporal control constructs.
_TIME_BOUND_KINDS: frozenset[str] = frozenset({"timeout", "interval", "delay"})
_RETRY_BOUND_KIND = "retry"

# Temporal verbs (#11521) that act as cancellation or deadline/step guard paths.
_CONTROL_VERBS: frozenset[str] = frozenset({"cancel", "step_guard"})

# ------------------------------------------------------------------------------
# Named list of recognised runtimes/frameworks with known default deadlines
#
# IMPORTANT: Runtimes/libraries whose defaults wait forever (e.g. Python
# `requests`/`urllib`, Go `net/http` `DefaultClient`/`ListenAndServe`, raw
# `asyncio`, `tokio` without timeouts, JDK `HttpServer`) are intentionally
# OMITTED so genuinely unbounded code still grades `blind`.
# ------------------------------------------------------------------------------
RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES: dict[str, str] = {
    "spring": "Spring Boot / embedded Tomcat-Jetty-Undertow default connection and request timeouts",
    "aspnetcore/dotnet": "Kestrel KeepAliveTimeout/RequestHeadersTimeout and .NET HttpClient 100s default timeout",
    "node-http/express": "Node.js http.Server requestTimeout (300s), headersTimeout (60s), and keepAliveTimeout (5s)",
    "node-http": "Node.js http.Server requestTimeout (300s) and headersTimeout (60s)",
    "fastify": "Fastify / Node.js server connectionTimeout and requestTimeout defaults",
    "koa": "Koa / Node.js http.Server requestTimeout and headersTimeout defaults",
    "nestjs": "NestJS (Express/Fastify) server requestTimeout and headersTimeout defaults",
    "deno/bun": "Deno/Bun HTTP server idle and request timeout defaults",
    "undici": "Node.js undici HTTP client default headersTimeout/bodyTimeout (300s)",
    "uvicorn/asgi": "Uvicorn/ASGI server timeout_keep_alive and request lifecycle defaults",
    "fastapi": "FastAPI/Starlette hosted on ASGI server with default keep-alive/request timeouts",
    "django": "Django WSGI/ASGI deployment server worker and request timeout defaults",
    "flask/wsgi": "Flask/WSGI deployment server (Gunicorn/uWSGI) worker and request timeout defaults",
    "werkzeug/wsgi": "Werkzeug/WSGI server request timeout defaults",
    "tornado": "Tornado HTTPServer idle_connection_timeout and body_timeout defaults",
    "twisted": "Twisted web/reactor channel idle timeout defaults",
    "httpx": "Python httpx client 5.0s default timeout",
    "aiohttp": "Python aiohttp ClientSession 300s default total timeout",
    "celery": "Celery worker/broker heartbeat and task time-limit runtime defaults",
    "grpc": "gRPC channel idle, keepalive, and server graceful-shutdown defaults",
    "netty": "Netty channel connect/idle timeout defaults",
    "vertx": "Vert.x HTTP server/client idle timeout defaults",
    "quarkus": "Quarkus Vert.x/REST server read and idle timeout defaults",
    "micronaut": "Micronaut Netty server/client read and idle timeout defaults",
    "ktor": "Ktor engine call/idle timeout defaults",
    "okhttp": "OkHttp client 10s default connect, read, and write timeouts",
    "apache-http": "Apache HttpClient connection/socket pool timeout defaults",
    "servlet": "Jakarta/Javax Servlet container (Tomcat/Jetty/WildFly) session and connector timeouts",
    "rust-http": "Rust HTTP server (Actix-Web/Axum/Hyper) keep-alive and client-request timeout defaults",
    "reqwest": "Rust reqwest/hyper connection pool idle timeout defaults",
    "go-web-framework": "Go web framework (Gin/Echo/Fiber/FastHTTP) middleware and server lifecycle defaults",
    "cowboy": "Erlang Cowboy idle_timeout (60s) and request_timeout (5s) defaults",
    "plug/cowboy": "Elixir Plug/Cowboy idle_timeout and request_timeout defaults",
    "erlang/elixir-otp": "OTP gen_server:call 5000ms default timeout",
    "rack": "Ruby Rack/Puma/Unicorn worker and request timeout defaults",
    "rails": "Rails/Puma worker and request timeout defaults",
    "php-http-framework": "PHP HTTP runtime (Symfony/Laravel/Guzzle) FPM max_execution_time and client defaults",
    "cics": "CICS region RDO DTIMOUT/RTIMOUT/MAXTASK transaction timeout defaults",
}

# Delegated runtime names from dispatch_role.py (#11520) that map directly to
# RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES.
_DELEGATED_RUNTIME_ALLOWLIST: frozenset[str] = frozenset(RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES.keys())

# Exact or prefix import matchers -> canonical runtime name in RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES.
# Each entry is (lowercase_prefix, canonical_runtime).
# Matching checks exact token or prefix followed by '.', '/', ':', '\\', or '-'.
_IMPORT_RUNTIME_PREFIXES: tuple[tuple[str, str], ...] = (
    # Python
    ("fastapi", "fastapi"),
    ("starlette", "uvicorn/asgi"),
    ("uvicorn", "uvicorn/asgi"),
    ("gunicorn", "flask/wsgi"),
    ("django", "django"),
    ("flask", "flask/wsgi"),
    ("werkzeug", "werkzeug/wsgi"),
    ("tornado", "tornado"),
    ("twisted", "twisted"),
    ("httpx", "httpx"),
    ("aiohttp", "aiohttp"),
    ("celery", "celery"),
    ("grpc", "grpc"),
    # JavaScript / TypeScript
    ("express", "node-http/express"),
    ("fastify", "fastify"),
    ("koa", "koa"),
    ("@nestjs/core", "nestjs"),
    ("@nestjs/common", "nestjs"),
    ("@nestjs/platform-express", "nestjs"),
    ("@nestjs/platform-fastify", "nestjs"),
    ("undici", "undici"),
    ("@grpc/grpc-js", "grpc"),
    # Java / Kotlin
    ("org.springframework", "spring"),
    ("io.quarkus", "quarkus"),
    ("io.micronaut", "micronaut"),
    ("io.ktor", "ktor"),
    ("io.netty", "netty"),
    ("io.vertx", "vertx"),
    ("okhttp3", "okhttp"),
    ("com.squareup.okhttp", "okhttp"),
    ("retrofit2", "okhttp"),
    ("org.apache.http", "apache-http"),
    ("org.apache.hc.client5", "apache-http"),
    ("jakarta.servlet", "servlet"),
    ("javax.servlet", "servlet"),
    ("io.grpc", "grpc"),
    # Go
    ("google.golang.org/grpc", "grpc"),
    ("github.com/gin-gonic/gin", "go-web-framework"),
    ("github.com/labstack/echo", "go-web-framework"),
    ("github.com/gofiber/fiber", "go-web-framework"),
    ("github.com/valyala/fasthttp", "go-web-framework"),
    # Rust
    ("actix_web", "rust-http"),
    ("axum", "rust-http"),
    ("warp", "rust-http"),
    ("rocket", "rust-http"),
    ("tonic", "grpc"),
    ("reqwest", "reqwest"),
    # C# / .NET
    ("microsoft.aspnetcore", "aspnetcore/dotnet"),
    ("system.net.http", "aspnetcore/dotnet"),
    ("grpc.net", "grpc"),
    # Ruby
    ("rails", "rails"),
    ("actionpack", "rails"),
    ("actioncontroller", "rails"),
    ("sinatra", "rack"),
    ("puma", "rack"),
    ("rack", "rack"),
    # Elixir / Erlang
    ("phoenix", "plug/cowboy"),
    ("plug", "plug/cowboy"),
    ("cowboy", "cowboy"),
    ("genserver", "erlang/elixir-otp"),
    ("gen_server", "erlang/elixir-otp"),
    # PHP
    ("symfony\\component\\httpkernel", "php-http-framework"),
    ("illuminate\\http", "php-http-framework"),
    ("guzzlehttp", "php-http-framework"),
)

_IMPORT_SEPARATORS = frozenset({".", "/", ":", "\\"})


def _normalize_import_token(raw: Any) -> list[str]:
    """Extract normalized lowercase import token strings from a raw_imports entry."""
    tokens: list[str] = []
    if isinstance(raw, str):
        cleaned = raw.strip().strip("\"'`").lower()
        if cleaned:
            tokens.append(cleaned)
    elif isinstance(raw, (tuple, list)):
        for item in raw:
            if isinstance(item, str):
                cleaned = item.strip().strip("\"'`").lower()
                if cleaned:
                    tokens.append(cleaned)
    return tokens


def _match_import_runtime(token: str) -> str | None:
    """Return canonical runtime name if an import token matches a recognized default-deadline runtime."""
    for prefix, runtime in _IMPORT_RUNTIME_PREFIXES:
        if token == prefix:
            return runtime
        if token.startswith(prefix) and len(token) > len(prefix) and token[len(prefix)] in _IMPORT_SEPARATORS:
            return runtime
    return None


_JVM_LANGS = frozenset({"java", "kotlin", "scala", "groovy"})


def find_own_runtimes(parsed_files: list[dict[str, Any]]) -> frozenset[str]:
    """Recognised runtimes this repo is the source of (#12435): it defines the package others import.

    JVM: a directory path that spells the package. Python: a package directory at the root or under `src/`.
    """
    own: set[str] = set()
    for f in parsed_files or ():
        lang = str(f.get("lang_id") or "").lower()
        path = str(f.get("path") or "").replace("\\", "/")
        if is_non_production_path(path):
            continue
        if lang in _JVM_LANGS:
            folder = "/" + path.rpartition("/")[0].lower() + "/"
            own.update(rt for prefix, rt in _IMPORT_RUNTIME_PREFIXES if f"/{prefix.replace('.', '/')}/" in folder)
        elif lang == "python" and path.endswith("/__init__.py"):
            package = path[: -len("/__init__.py")].removeprefix("src/").lower()
            own.update(rt for prefix, rt in _IMPORT_RUNTIME_PREFIXES if package == prefix)
    return frozenset(own)


def detect_file_recognized_runtimes(file_data: dict[str, Any]) -> list[str]:
    """Return sorted list of recognized default-deadline runtimes detected on a single file."""
    found: set[str] = set()

    # 1. Delegated runtimes already extracted by dispatch_role.py (#11520).
    for site in file_data.get("dispatch_role_sites") or ():
        if not isinstance(site, dict):
            continue
        if site.get("role") == "delegated":
            rt = str(site.get("runtime") or "")
            if rt in _DELEGATED_RUNTIME_ALLOWLIST:
                found.add(rt)

    # 2. Imports matching recognized default-deadline runtimes / clients.
    for raw_imp in file_data.get("raw_imports") or ():
        for tok in _normalize_import_token(raw_imp):
            matched = _match_import_runtime(tok)
            if matched is not None:
                found.add(matched)

    # 3. Mainframe CICS region runtime (RDO DTIMOUT/RTIMOUT defaults).
    if file_data.get("cics_tasks") or file_data.get("cics_resources"):
        found.add("cics")

    return sorted(found)


def _file_signal_count(file_data: dict[str, Any], sig: str, schema_index: dict[str, int]) -> int:
    """Read a signal count from a parsed file dict (equations, hit_vector, or function sum)."""
    count = 0
    eq = file_data.get("equations")
    if isinstance(eq, dict) and sig in eq:
        count = max(count, int(eq.get(sig, 0) or 0))
    hv = file_data.get("hit_vector")
    if isinstance(hv, dict) and sig in hv:
        count = max(count, int(hv.get(sig, 0) or 0))
    elif isinstance(hv, list):
        idx = schema_index.get(sig)
        if idx is not None and idx < len(hv):
            count = max(count, int(hv[idx] or 0))
    func_sum = 0
    for func in file_data.get("functions") or ():
        if not isinstance(func, dict) or func.get("is_synthetic_slice"):
            continue
        fhv = func.get("hit_vector")
        if isinstance(fhv, dict):
            func_sum += int(fhv.get(sig, 0) or 0)
    return max(count, func_sum)


def _build_schema_index() -> dict[str, int]:
    """Lazily map SIGNAL_SCHEMA names to list indices."""
    try:
        from gitgalaxy.metrics.signal_processor import SignalProcessor

        return {name: idx for idx, name in enumerate(SignalProcessor.SIGNAL_SCHEMA)}
    except Exception:
        return {}


def grade_file_time_blindness(
    file_data: dict[str, Any],
    schema_index: dict[str, int] | None = None,
    ep_exposed_by_key: dict[tuple[str, str, int], bool] | None = None,
    own_runtimes: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Compute the time-blindness grade and auditable evidence for one parsed file.

    Returns a dict with:
        grade: one of ALL_GRADES
        exposure_kinds: sorted list of exposure indicators present
        control_counts: dict of control construct counts
        recognized_runtimes: sorted list of recognized default-deadline runtimes
        unbounded_functions: list of unbounded exposed function names (for partial/edge-aware)
    """
    lang = str(file_data.get("lang_id") or "").lower()
    path = str(file_data.get("path") or "")
    s_idx = schema_index if schema_index is not None else _build_schema_index()

    if lang in _NON_CODE_LANGS:
        return {
            "grade": GRADE_UNEXPOSED,
            "exposure_kinds": [],
            LOCAL_IO: False,
            BRIDGE_ONLY: False,
            UNREAD_CALLS: False,
            "waits": 0,
            "waits_without_limit": 0,
            "control_counts": {
                "timeout_or_interval_bounds": 0,
                "retry_caps": 0,
                "cancel_verbs": 0,
                "step_guard_verbs": 0,
                "deadline_carried": 0,
                "deadline_dropped": 0,
                "deadline_dropped_depth_1": 0,
                "deadline_partial": 0,
                "deadline_recreated": 0,
                "deadline_accepting_helpers": 0,
            },
            "recognized_runtimes": [],
            "unbounded_functions": [],
        }

    # --- 1. Exposure indicators ---
    exposure_kinds: list[str] = [sig for sig in EXPOSURE_SIGNALS if _file_signal_count(file_data, sig, s_idx) > 0]
    if file_data.get("mq_calls"):
        exposure_kinds.append("mq_calls")
    if file_data.get("cics_tasks"):
        exposure_kinds.append("cics_tasks")
    if file_data.get("cics_resources"):
        exposure_kinds.append("cics_resources")
    if file_data.get("dli_calls"):
        exposure_kinds.append("dli_calls")
    if file_data.get("web_services"):
        exposure_kinds.append("web_services")
    if file_data.get("job_submits"):
        exposure_kinds.append("job_submits")

    temporal_verbs = file_data.get("temporal_verbs") or ()
    seen_exp_verbs: set[str] = set()
    cancel_verbs = 0
    step_guard_verbs = 0
    for tv in temporal_verbs:
        if not isinstance(tv, dict):
            continue
        verb = str(tv.get("verb") or "")
        if verb in _EXPOSURE_VERBS:
            seen_exp_verbs.add(verb)
        if verb == "cancel":
            cancel_verbs += 1
        elif verb == "step_guard":
            step_guard_verbs += 1
    exposure_kinds.extend(f"temporal_verb:{v}" for v in sorted(seen_exp_verbs))

    # #12435: the calls that wait, where this language's calls are read. `io` alone is then a local file.
    waits_read = lang in WAIT_DIALECTS and file_data.get("wait_sites") is not None
    wait_sites = [w for w in file_data.get("wait_sites") or () if isinstance(w, dict)]
    open_waits = [w for w in wait_sites if w.get("limit") in OPEN_LIMITS]
    exposure_kinds.extend(sorted({f"wait:{w.get('wait_kind')}" for w in wait_sites}))
    if any(isinstance(d, dict) and d.get("kind") == VIA_CALL_KIND for d in file_data.get("dispatch_role_sites") or ()):
        exposure_kinds.append("wait:via_call")  # a loop that waits in a function it calls
    unread_calls = (
        bool(exposure_kinds) and not waits_read and set(exposure_kinds) <= {*EXPOSURE_SIGNALS, "deadline_io_exposed"}
    )
    local_io_only = waits_read and exposure_kinds == ["io"]
    bridge_only = (
        waits_read and "ipc_rpc_bridges" in exposure_kinds and set(exposure_kinds) <= {"io", "ipc_rpc_bridges"}
    )
    if local_io_only or bridge_only:
        exposure_kinds = []

    # --- 2. Control indicators ---
    scarcity_bounds = file_data.get("scarcity_bounds") or ()
    timeout_or_interval_bounds = 0
    retry_caps = 0
    for sb in scarcity_bounds:
        if not isinstance(sb, dict):
            continue
        kind = str(sb.get("bound_kind") or sb.get("kind") or "")
        if kind in _TIME_BOUND_KINDS:
            timeout_or_interval_bounds += 1
        elif kind == _RETRY_BOUND_KIND:
            retry_caps += 1

    # Per-function deadline propagation stats (#11523).
    ep_carried = 0
    ep_dropped = 0
    ep_dropped_d1 = 0
    ep_partial = 0
    ep_recreated = 0
    ep_absent_exposed = 0
    deadline_accepting_helpers = 0
    exposed_funcs_total = 0
    exposed_funcs_with_deadline = 0
    unbounded_functions: list[str] = []

    for func in file_data.get("functions") or ():
        if not isinstance(func, dict) or func.get("is_synthetic_slice"):
            continue
        fname = str(func.get("name") or "")
        start_line = int(func.get("start_line", 0) or 0)
        d_status = func.get("deadline_status")
        d_depth = func.get("deadline_frontier_depth")
        d_info = func.get("deadline_info") or {}
        accepts = bool(d_info.get("accepts_deadline", False))

        fhv = func.get("hit_vector")
        func_has_io = isinstance(fhv, dict) and any(int(fhv.get(sig, 0) or 0) > 0 for sig in IO_WAIT_SIGNALS)
        ep_key = (path, fname, start_line)
        ep_io_exposed = bool(ep_exposed_by_key.get(ep_key, False)) if ep_exposed_by_key else func_has_io

        if ep_io_exposed and not waits_read and "deadline_io_exposed" not in exposure_kinds and not exposure_kinds:
            exposure_kinds.append("deadline_io_exposed")

        if d_status == "carried":
            ep_carried += 1
        elif d_status == "dropped":
            ep_dropped += 1
            if d_depth == 1:
                ep_dropped_d1 += 1
            unbounded_functions.append(fname)
        elif d_status == "partial":
            ep_partial += 1
            unbounded_functions.append(fname)
        elif d_status == "re-created":
            ep_recreated += 1
        elif d_status == "absent":
            if ep_io_exposed:
                ep_absent_exposed += 1
                unbounded_functions.append(fname)
        elif accepts:
            deadline_accepting_helpers += 1

        if func_has_io or ep_io_exposed:
            exposed_funcs_total += 1
            if d_status in ("carried", "partial", "re-created") or accepts:
                exposed_funcs_with_deadline += 1

    recognized_runtimes = [rt for rt in detect_file_recognized_runtimes(file_data) if rt not in own_runtimes]

    control_counts: dict[str, int] = {
        "timeout_or_interval_bounds": timeout_or_interval_bounds,
        "retry_caps": retry_caps,
        "cancel_verbs": cancel_verbs,
        "step_guard_verbs": step_guard_verbs,
        "deadline_carried": ep_carried,
        "deadline_dropped": ep_dropped,
        "deadline_dropped_depth_1": ep_dropped_d1,
        "deadline_partial": ep_partial,
        "deadline_recreated": ep_recreated,
        "deadline_accepting_helpers": deadline_accepting_helpers,
    }

    has_local_bounds_or_cancel = (
        timeout_or_interval_bounds > 0 or retry_caps > 0 or cancel_verbs > 0 or step_guard_verbs > 0
    )
    has_any_control = (
        has_local_bounds_or_cancel
        or ep_carried > 0
        or ep_dropped > 0
        or ep_partial > 0
        or ep_recreated > 0
        or deadline_accepting_helpers > 0
    )

    # --- 3. Assign per-file grade ---
    if not exposure_kinds:
        grade = GRADE_UNEXPOSED
    elif not has_any_control and len(open_waits) == len(wait_sites):
        grade = GRADE_BLIND_RUNTIME_DEFAULTS if recognized_runtimes else GRADE_BLIND
    elif wait_sites:  # the waits are known by name, so each one needs its limit (#12435)
        grade = GRADE_PARTIAL if open_waits else GRADE_BOUNDED
    elif (
        ep_dropped_d1 > 0
        and ep_carried == 0
        and ep_partial == 0
        and ep_recreated == 0
        and not has_local_bounds_or_cancel
        and deadline_accepting_helpers == 0
    ):
        grade = GRADE_EDGE_AWARE
    elif (
        ep_absent_exposed > 0
        or ep_dropped > 0
        or ep_partial > 0
        or (not has_local_bounds_or_cancel and exposed_funcs_total > exposed_funcs_with_deadline > 0)
    ):
        grade = GRADE_PARTIAL
    else:
        grade = GRADE_BOUNDED

    return {
        "grade": grade,
        "exposure_kinds": sorted(set(exposure_kinds)),
        LOCAL_IO: local_io_only,
        BRIDGE_ONLY: bridge_only,
        UNREAD_CALLS: unread_calls,
        "waits": len(wait_sites),
        "waits_without_limit": len(open_waits),
        "control_counts": control_counts,
        "recognized_runtimes": recognized_runtimes,
        "unbounded_functions": sorted(set(unbounded_functions))[:20],
    }


def channels_not_run(lang: str) -> list[str]:
    """The control channels this grade joins that cannot read *lang* (#12436)."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    definition = LANGUAGE_DEFINITIONS.get(lang) or {}
    missing: list[str] = []
    if lang not in SUPPORTED_LANG_MAP:
        missing.append("deadline_propagation")
    if not definition.get("scarcity_bounds_dialect"):
        missing.append("scarcity_bounds")
    if not definition.get("temporal_verbs_dialect") and lang not in _VERBS_FROM_MAINFRAME_FACTS:
        missing.append("temporal_verbs")
    return missing


def compute_time_blindness(
    parsed_files: list[dict[str, Any]],
    deadline_propagation_summary: dict[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Compute per-file and repo-level time-blindness grades.

    Returns ``(per_file_results_by_path, repo_summary)``.
    """
    schema_index = _build_schema_index()

    # Build lookup of io_exposed entry points from deadline_propagation_summary (#11523).
    ep_exposed_by_key: dict[tuple[str, str, int], bool] = {}
    unbounded_entry_points: list[dict[str, Any]] = []
    if isinstance(deadline_propagation_summary, dict):
        for ep in deadline_propagation_summary.get("entry_points") or ():
            if not isinstance(ep, dict):
                continue
            ep_path = str(ep.get("path") or "")
            ep_name = str(ep.get("name") or "")
            ep_line = int(ep.get("start_line", 0) or 0)
            ep_io = bool(ep.get("io_exposed", False))
            ep_exposed_by_key[(ep_path, ep_name, ep_line)] = ep_io
            ep_status = str(ep.get("status") or "")
            if ep_io and ep_status in ("absent", "dropped", "partial"):
                unbounded_entry_points.append(
                    {
                        "path": ep_path,
                        "name": ep_name,
                        "start_line": ep_line,
                        "status": ep_status,
                        "frontier_depth": int(ep.get("frontier_depth", 0) or 0),
                    }
                )

    own_runtimes = find_own_runtimes(parsed_files)
    per_file: dict[str, dict[str, Any]] = {}
    code_files: list[dict[str, Any]] = []
    for f in parsed_files or ():
        path = str(f.get("path") or "")
        res = grade_file_time_blindness(
            f, schema_index=schema_index, ep_exposed_by_key=ep_exposed_by_key, own_runtimes=own_runtimes
        )
        per_file[path] = res
        lang = str(f.get("lang_id") or "").lower()
        if lang not in _NON_CODE_LANGS:
            code_files.append(f)

    prod_files = [f for f in code_files if not is_non_production_path(str(f.get("path") or ""))]
    scope_files = prod_files if prod_files else code_files
    used_test_fallback = not prod_files and bool(code_files)

    grade_counts: Counter[str] = Counter()
    all_grade_counts: Counter[str] = Counter()
    for f in code_files:
        all_grade_counts[per_file[str(f.get("path") or "")]["grade"]] += 1

    repo_recognized_runtimes: set[str] = set()
    exposure_totals: Counter[str] = Counter()
    control_totals: Counter[str] = Counter()
    unbounded_files: list[dict[str, Any]] = []

    exposed_by_lang: Counter[str] = Counter()
    exposed_count = 0
    has_any_repo_control = False
    has_non_edge_control = False
    has_edge_aware_file = False

    for f in scope_files:
        path = str(f.get("path") or "")
        info = per_file[path]
        g = info["grade"]
        grade_counts[g] += 1
        repo_recognized_runtimes.update(info["recognized_runtimes"])
        for ek in info["exposure_kinds"]:
            exposure_totals[ek] += 1
        cc = info["control_counts"]
        for ck, cv in cc.items():
            control_totals[ck] += int(cv or 0)

        if g != GRADE_UNEXPOSED:
            exposed_count += 1
            exposed_by_lang[str(f.get("lang_id") or "unknown").lower()] += 1

        limited_waits = info["waits"] > info["waits_without_limit"]  # a limit written in the call is control too
        file_has_control = limited_waits or any(int(v or 0) > 0 for v in cc.values())
        if file_has_control:
            has_any_repo_control = True
            if g == GRADE_EDGE_AWARE:
                has_edge_aware_file = True
            else:
                has_non_edge_control = True

        if g in (GRADE_BLIND, GRADE_BLIND_RUNTIME_DEFAULTS, GRADE_EDGE_AWARE, GRADE_PARTIAL):
            item: dict[str, Any] = {
                "path": path,
                "grade": g,
                "exposure_kinds": info["exposure_kinds"],
            }
            if info["recognized_runtimes"]:
                item["recognized_runtimes"] = info["recognized_runtimes"]
            if info["unbounded_functions"]:
                item["unbounded_functions"] = info["unbounded_functions"]
            unbounded_files.append(item)

    sorted_runtimes = sorted(repo_recognized_runtimes)

    # Check deadline propagation repo-level counts if provided.
    dp_counts = deadline_propagation_summary.get("counts", {}) if isinstance(deadline_propagation_summary, dict) else {}
    dp_dropped_d1 = int(dp_counts.get("dropped_at_depth_1", 0) or 0)
    dp_partial = int(dp_counts.get("partial", 0) or 0)
    dp_carried = int(dp_counts.get("carried", 0) or 0)

    # --- Repo-level grade ---
    exposed = [i for i in (per_file[str(f.get("path") or "")] for f in scope_files) if i["grade"] != GRADE_UNEXPOSED]
    # Files whose calls are read decide the share; the others only when there is nothing better.
    voters = Counter(i["grade"] for i in ([i for i in exposed if not i[UNREAD_CALLS]] or exposed))
    voter_count = sum(voters.values())
    blind_files = voters[GRADE_BLIND] + voters[GRADE_BLIND_RUNTIME_DEFAULTS]
    if exposed_count == 0:
        repo_grade = GRADE_UNEXPOSED
    elif not has_any_repo_control:
        repo_grade = GRADE_BLIND_RUNTIME_DEFAULTS if sorted_runtimes else GRADE_BLIND
    elif not has_non_edge_control and (
        has_edge_aware_file or (dp_dropped_d1 > 0 and dp_carried == 0 and dp_partial == 0)
    ):
        repo_grade = GRADE_EDGE_AWARE
    elif voters[GRADE_BOUNDED] / voter_count >= REPO_GRADE_SHARE:
        repo_grade = GRADE_BOUNDED
    elif blind_files / voter_count >= REPO_GRADE_SHARE:
        runtime_led = voters[GRADE_BLIND_RUNTIME_DEFAULTS] > voters[GRADE_BLIND]
        repo_grade = GRADE_BLIND_RUNTIME_DEFAULTS if runtime_led else GRADE_BLIND
    else:
        repo_grade = GRADE_PARTIAL

    # Deterministic sort for unbounded files: blind first, then runtime-defaults, edge-aware, partial.
    _grade_rank = {
        GRADE_BLIND: 0,
        GRADE_BLIND_RUNTIME_DEFAULTS: 1,
        GRADE_EDGE_AWARE: 2,
        GRADE_PARTIAL: 3,
    }
    unbounded_files.sort(key=lambda r: (_grade_rank.get(r["grade"], 9), r["path"]))
    unbounded_entry_points.sort(key=lambda r: (r["status"], r["path"], r["start_line"], r["name"]))

    bounded_ratio = round(grade_counts[GRADE_BOUNDED] / exposed_count, 4) if exposed_count > 0 else 1.0

    not_run = {
        lang: {"exposed_files": n, "channels": missing}
        for lang, n in sorted(exposed_by_lang.items())
        if (missing := channels_not_run(lang))
    }
    caveats = [NOT_A_RISK_SCORE_CAVEAT, RUNTIME_DEFAULTS_CAVEAT, STATIC_BOUNDS_CAVEAT]
    if not_run:
        caveats.append(CHANNELS_NOT_RUN_CAVEAT)

    repo_summary: dict[str, Any] = {
        "grade": repo_grade,
        "exposed_files_count": exposed_count,
        "production_files_evaluated": len(scope_files),
        "used_test_fallback": used_test_fallback,
        "bounded_file_ratio": bounded_ratio,
        "local_io_only_files": sum(1 for f in scope_files if per_file[str(f.get("path") or "")][LOCAL_IO]),
        "bridge_only_files": sum(1 for f in scope_files if per_file[str(f.get("path") or "")][BRIDGE_ONLY]),
        "unread_call_files": sum(1 for f in scope_files if per_file[str(f.get("path") or "")][UNREAD_CALLS]),
        "waits": sum(per_file[str(f.get("path") or "")]["waits"] for f in scope_files),
        "waits_without_limit": sum(per_file[str(f.get("path") or "")]["waits_without_limit"] for f in scope_files),
        "file_grade_counts": {g: int(grade_counts.get(g, 0)) for g in ALL_GRADES},
        "all_code_file_grade_counts": {g: int(all_grade_counts.get(g, 0)) for g in ALL_GRADES},
        "recognized_runtimes": sorted_runtimes,
        "exposure_file_counts": dict(sorted(exposure_totals.items())),
        "control_totals": {k: int(v) for k, v in sorted(control_totals.items())},
        "unbounded_files": unbounded_files[:TOP_K],
        "unbounded_entry_points": unbounded_entry_points[:TOP_K],
        "channels_not_run": not_run,
        "caveats": caveats,
    }
    return per_file, repo_summary


def attach_time_blindness(
    parsed_files: list[dict[str, Any]],
    deadline_propagation_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute time-blindness grades, attach per-file grade/info on parsed_files, and return repo summary."""
    per_file, repo_summary = compute_time_blindness(
        parsed_files,
        deadline_propagation_summary=deadline_propagation_summary,
    )
    for f in parsed_files or ():
        path = str(f.get("path") or "")
        info = per_file.get(path)
        if info is not None:
            f["time_blindness_grade"] = info["grade"]
            f["time_blindness_info"] = info
        else:
            f["time_blindness_grade"] = GRADE_UNEXPOSED
            f["time_blindness_info"] = None
    return repo_summary
