---
description: "Hand-check of the #11520 guest-or-host dispatch-role classifier on 20 pinned import-graph-corpus repositories, including source-verified disagreements."
---

# Dispatch Role (Guest or Host) Hand-Check Ledger (#11520)

Part of #11518 (the time-management axis). Per `CLAUDE.md`, no classification earns a claim until real source behind it has been read and disagreements recorded.

## Corpus & Method

- **Corpus:** 20 repositories from the local pinned `import-graph-corpus` checkout spanning C, C++, Go, Rust, Python, JavaScript, TypeScript, Java, Erlang, Elixir, Nim, and Zig.
- **Method:** Every file was identified via `LanguageDetector.focus`, refracted through `Prism.split_streams`, scanned by `extract_dispatch_role_sites`, and rolled up by `classify_repo_dispatch_role`. For every host, mixed, and surprising guest call, the cited source lines were opened and verified by hand.

## Results (20 Repositories)

| Repository | Language | Engine Call | Stance | Host Components / Delegated Runtimes | Hand Verdict | Notes (from reading source) |
|---|---|---|---|---|---|---|
| `libuv__libuv` | C | `host` | `self_hosted` | `src/unix`, `src/win`, `src` | **Agree** | `src/unix/core.c` (`uv_run`, `uv__io_poll`, `uv__run_pending`, `uv__run_timers`), `src/unix/kqueue.c` (`kevent`), `src/unix/aix.c` (`select`). Canonical event-loop host. |
| `hathach__tinyusb` | C | `host` | `self_hosted` | `hw/bsp`, `lib/rt-thread` | **Agree** | Embedded USB stack driven by `tud_task()` / `tuh_task()` event-queue polling loops. |
| `status-im__nim-chronos` | Nim | `mixed` | `mixed_reactive` | `chronos/internal`, `chronos/ioselects` | **Disagreement (borderline)** | `chronos/internal/asyncengine.nim:1596` (`proc runForever*() = while true: poll()`) and `chronos/ioselects/ioselectors_kqueue.nim:590` (`kevent`) make this a pure async runtime **host**. Engine labels `mixed` because the same repo ships 15 `async`/`await` helper modules built on top of its own loop; host components are accurately named. |
| `prometheus__client_golang` | Go | `mixed` | `mixed_delegated` | `prometheus`, `prometheus/graphite`, `exp/api` / `go-net-http` | **Agree** | Go client library with HTTP handler surface (`ServeHTTP`, `ListenAndServe`) plus real `for+select` dispatch loops (`prometheus/registry.go:497` multi-channel `collectWorker`; `prometheus/graphite/bridge.go:158` ticker event loop). |
| `peterhinch__micropython-async` | Python | `guest` | `delegated` | `asyncio` | **Agree** | Library of synchronization primitives and tutorials built on top of MicroPython `uasyncio`. |
| `ninenines__cowboy` | Erlang | `guest` | `delegated` | `erlang/elixir-otp` | **Agree** | Delegates scheduling and supervision to BEAM/OTP (`gen_server:start_link`, ranch). |
| `redis__hiredis` | C | `guest` | `passive` | — | **Agree** | C Redis client. `net.c:338` calls `poll(&wfd, 1, msec)` on a single fd in an `EINTR` connect-wait loop (not multi-source multiplexing); async adapters hook into the caller's loop (`libevent`/`libuv`). |
| `expressjs__express` | JS | `guest` | `delegated` | `node-http` | **Agree** | `lib/application.js:599` delegates to `http.createServer` / Node.js event loop. |
| `fastapi__fastapi` | Python | `guest` | `delegated` | `stdlib-server`, `uvicorn/asgi` | **Agree** | ASGI web framework registering async route handlers; delegates execution to ASGI server. |
| `pallets__flask` | Python | `guest` | `delegated` | `werkzeug/wsgi` | **Agree** | `src/flask/app.py:751` delegates to `werkzeug.serving.run_simple`. |
| `gin-gonic__gin` | Go | `guest` | `delegated` | `go-net-http` | **Agree** | `gin.go:581` delegates to `server.ListenAndServe()` / `net/http`. |
| `encode__httpx` | Python | `guest` | `reactive` | — | **Agree** | Sync/async HTTP client using `async`/`await` on the caller's runtime. |
| `axios__axios` | JS | `guest` | `reactive` | — | **Agree** | Promise/async HTTP client; `sandbox/server.js` properly excluded as non-production. |
| `elixir-plug__plug` | Elixir | `guest` | `delegated` | `erlang/elixir-otp`, `plug/cowboy` | **Agree** | Composable web middleware delegating to OTP/Cowboy. |
| `BurntSushi__ripgrep` | Rust | `guest` | `reactive` | — | **Agree** | CLI search tool delegating parallel directory walking to `ignore` / thread pool. |
| `spf13__cobra` | Go | `guest` | `passive` | — | **Agree** | CLI argument-parsing library with no dispatch loop. |
| `google__gson` | Java | `guest` | `passive` | — | **Agree** | Pure JSON serialization library. |
| `colinhacks__zod` | TS | `guest` | `reactive` | — | **Agree** | Schema validation library with `async`/`await` support (`parseAsync`). |
| `fmtlib__fmt` | C++ | `guest` | `passive` | — | **Agree** | Pure C++ formatting library. |
| `zigtools__zls` | Zig | `guest` | `passive` | — | **Disagreement** | `src/Server.zig:1428-1454` implements `pub fn loop(server: *Server)` with `while (server.keepRunning())` reading JSON-RPC messages and arbitrating blocking vs `wait_group.async` execution. Because it reads from a single transport stream rather than an OS demultiplexer (`epoll`/`kqueue`/`poll`) or named priority queue, static rules miss it. |

## Disagreements & Known Limits

1. **Async runtime self-hosting (`status-im__nim-chronos`):** A repository that *both* implements an event loop *and* ships a larger surface of `async`/`await` helper modules built on top of that loop is classified as `mixed` rather than `host`. The host components (`chronos/internal`, `chronos/ioselects`) are still surfaced accurately.
2. **Single-transport request loops (`zigtools__zls`):** An LSP/RPC server that reads messages sequentially from one stream and arbitrates sync-barrier vs async worker dispatch (`src/Server.zig:1428-1454`) without an OS demultiplexer or priority queue is currently classified as `guest (passive)`. Expanding to generic `while (...) { readMessage(); dispatch(); }` loops without AST/type context risks high false-positive rates on parsers and CLI REPLs, so this boundary is documented rather than over-claimed.
3. **Delegation caveat:** For every `delegated` repo (`express`, `fastapi`, `flask`, `gin`, `cowboy`, `plug`, `micropython-async`), the scan records which runtime the repository chose, not the internals of that runtime's scheduler.
