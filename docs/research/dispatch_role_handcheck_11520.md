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
| `prometheus__client_golang` | Go | `mixed` | `mixed_delegated` | `prometheus` / `go-net-http` | **Agree** | Go client library with HTTP handler surface (`ServeHTTP`, `ListenAndServe`) plus real fan-in `for+select` loops over two work inputs (`prometheus/registry.go:497` `collectWorker` over checked and unchecked collectors; `:541` and `:570` over the metric channels `cmc` and `umc`). Re-checked after #12328: the earlier verdict also leaned on `prometheus/graphite/bridge.go:158` (a `ticker.C` + `ctx.Done()` loop, which chooses nothing) and `exp/api/remote/remote_api.go:317` (`ctx.Done()` + `time.After` backoff); both are no longer host evidence. The `mixed` call now rests on the three `registry.go` loops alone. |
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

## Re-check after #12328 (loops that choose nothing)

#11520 counted a Go `for` + `select` with two or more `case` lines as host evidence, whatever the cases were. #12328 counts only arms that bring in work: cancellation (`ctx.Done()`, `done` / `quit` / `stop` channels, `cancelled()`), timeouts (`time.After`) and tickers are left out, and two or more arms must remain. The same rule applies to Rust `select!`. A loop with one input plus a stop signal is recorded as `guest` `worker_loop`; a ticker loop as `guest` `ticker_loop`. A `heapq.heappop` / `heap.Pop` in a loop is a scheduler only if the popped item is then run within a few lines (top-k and Dijkstra pop and only read).

The old and the new extractor were run on the same refracted streams of all 61 repositories of the pinned `import-graph-corpus` (3 of them contain Go: `gin-gonic__gin`, `spf13__cobra`, `prometheus__client_golang`).

| Go repositories | `guest` | `mixed` | `host` |
|---|---|---|---|
| Before #12328 | 2 | 1 | 0 |
| After #12328 | 2 | 1 | 0 |

No repository changed label in the corpus (all 61: 56 guest, 2 mixed, 3 host, before and after). The one change in evidence is `prometheus__client_golang`, whose host sites fall from 5 to 3 (the ticker loop and the backoff loop). `libuv__libuv` and `hathach__tinyusb` are still `host`; the AGC executive path is unchanged. This corpus has only 3 Go repositories and none whose only evidence is a worker loop, so it cannot show the label shift the issue predicts for typical Go services; the unit tests in `tests/core_engine/test_dispatch_role_11520.py` cover each row of the issue's table.

### Sweep of the other languages (#12328)

The new extractor was also run on every non-Go, non-Rust file of the 61 corpus repositories and of `language-crucible` (263 host sites; 168 are AGC assembly and unaffected), and the source around each non-libuv, non-tinyusb site was read. Eleven were waits that cannot choose between sources and are no longer host evidence:

- a one-slot event buffer: `epoll_wait(.., &ev, 1, ..)` (`hiredis/test.c:1101`, `:1229`) and `port_getn(.., &pe, 1, ..)` (`libuv/src/unix/sunos.c:456`);
- `select(fd + 1, ..)` on a single fd (`libuv/test/runner-unix.c:317`, `libuv/src/unix/aix.c:812`); a `max_fd + 1` select stays host;
- `kevent` with no output list, which only submits changes (`libuv/src/unix/kqueue.c:223`, `:233`, `:252`);
- Nim `poll()` under a conditional loop (`while not fut.finished`, a counter, `for i in 0..<10`), which pumps another loop until a condition holds (`nim-chronos` `asyncfutures.nim:636`, `testsoon.nim:104`, `testsync.nim:35`); `while true: poll()` stays host (`asyncengine.nim:1596`).

No repo label changed and no site was added; the real libuv, tinyusb and chronos loops are unchanged. Left as known limits, because they need enclosing-function context: Godot's modal `process_events()` pumps (`editor_node.cpp:6563`, `:7921`, `main.cpp:4840`), `sched_yield()` as spinlock backoff (`Texture/ASLocking.h:140`), and Nim `asynchttpserver.nim:595` `poll()` as a guest of the runtime.

Open decision (left as is): one host site in one file still sets the repo label (`classify_repo_dispatch_role`). With worker loops removed this is less sensitive, but the owner may still want a minimum.
