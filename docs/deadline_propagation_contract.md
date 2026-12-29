---
description: "Contract for GitGalaxy's call-graph deadline propagation analysis: carried, dropped, absent, and re-created semantics, frontier depth, and language rules."
---

# Deadline Propagation Contract (`#11523`, Part of `#11518`)

`gitgalaxy/core/deadline_propagation.py` measures whether a deadline-bearing parameter
(`context.Context`, `timeout`, `deadline`, etc.) travels down the resolved function call
graph from each entry point, and reports **at what depth it dies** (the *propagation frontier*).

This analysis is an architectural description, not a security or quality score. It feeds
the time-blindness grade (`#11524`) directly via its `absent` (especially `absent_io_exposed`)
and `dropped` classifications.

## Classifications

Every entry point (a real, non-synthetic function with `in_degree == 0` in the confident
call graph for a supported language) receives one of five statuses:

| Status | Meaning | `frontier_depth` | `dies_at` |
| --- | --- | --- | --- |
| `carried` | A deadline parameter is accepted at the entry point and forwarded to callees that do IO/wait (or to an external/framework call). | Max hop depth reached while carrying the deadline. | `None` |
| `partial` | A function on the path uses the deadline or passes it on, and also calls something that does IO/wait without it (#12431). | Shallowest hop depth of such a call. | Caller function + callee that is not covered. |
| `dropped` | Accepted at the entry point (or at depth *d*), then neither used nor passed on by a function that does IO/wait or calls an IO/wait-reaching callee (or an internal callee expecting a deadline). | Shallowest hop depth where the deadline dies (e.g. `1` when dropped on the first hop). | Caller function + callee name where the deadline dies. |
| `absent` | No deadline parameter is accepted at the entry point. | `0` | `None` |
| `re-created` | A fresh timeout/deadline is minted mid-chain, discarding the caller's budget. | Shallowest hop depth where the fresh timeout is minted. | Function + callee (or `<fresh_timeout>`) where re-creation occurs. |

When an entry point has multiple outgoing call branches, precedence is:
`re-created` > `dropped` > `partial` > `carried`.

### Using a deadline without passing it down (#12431)

A function also uses its deadline, and does not drop it, when it:

- **sets it on something**: `pw.SetWriteDeadline(...)`, `sock.settimeout(t)`, `builder.connectTimeout(t)`;
- **builds it into an object**: `new Session(host, port, t)`, `Session(timeout=t)`, `http.NewRequest...(ctx)`,
  `Client::new(t)`;
- **watches it**: `<-ctx.Done()`, `ct.ThrowIfCancellationRequested()`, `signal.aborted`;
- **wraps work in it**: `wait_for(fetch(), t)`, `raceTimeout(read(), ms)`, `withTimeout(t) { ... }`;
- **enforces it with its own clock**: `while time.monotonic() < end` (`gitgalaxy/core/clock_limits.py`);
- **passes it to any other call**, resolved or not. Logging calls and pure built-ins do not count.

Calls that go through the object it was set on or built into (`session.one()`, `client.Do(req)`), and calls inside such a wrapper, are covered. Any
other call that reaches IO/wait is a gap, and the entry point is `partial`. Passing an explicit "no deadline"
(`context.Background()`, `CancellationToken.None`) is still `dropped`.

### Boundary Status (`unknown` vs `complete`)

- `unknown_beyond_external`: The deadline was passed into an external/framework call
  (`resolution` in `("none", "external")`) that cannot be traced inside the repository.
  It is reported as `carried` to the boundary and `unknown` beyond it.
- `unknown_ambiguous`: The path encountered an `ambiguous` call site (in
  `call_resolver.py`'s vocabulary). Reach beyond an ambiguous site is not guessed.
- `unknown_in_callee`: The deadline was handed to an internal callee under a name this analysis does not read as a
  deadline, or inside an object. What the callee does with it is not known.
- `complete`: All internal paths terminated without dropping, re-creating, or crossing an
  untraceable boundary.

## Unsupported Languages

`unsupported_languages` counts the functions, per language, that this analysis cannot read (C and C++ among them).
Zero entry points in such a language is not a result.

## Per-Language Matching Rules

Two rules hold in every language below (#12431):

- `Duration` and `Instant` say only that a value is a time. Such a parameter is a deadline when its own name says so
  (`timeout`, `readTimeout`, `deadline`, `until`, `budget`, ...) or the function's name does
  (`connectTimeout(duration: Duration)`). A cache age or a header date is not one.
- `ctx` with a written type is a deadline only if the type names a context or cancellation handle. `ctx: dict` is not.

Parameter extraction reuses each language's existing `rules["args"]` regex from
`gitgalaxy/standards/language_standards/languages/<lang>.py`. No separate per-site
signature parser is introduced.

### Go (`go`) — Implemented

- **`go_context_type`**: Parameter whose type matches `context.Context` (including
  `*context.Context` and unnamed `context.Context` parameters).
- **`go_deadline_param`**: Parameter named `ctx`, `context`, `timeout`, `deadline`,
  `*_timeout`, or `*_deadline` with a `time.Duration`, `time.Time`, or `Context` type.
- **Narrowing vs Re-creation**:
  - `childCtx, cancel := context.WithTimeout(ctx, ...)` (parent derived from caller's `ctx`)
    **narrows** the deadline and stays `carried` when `childCtx` is forwarded.
  - `context.WithTimeout(context.Background(), ...)`, `context.WithTimeout(context.TODO(), ...)`,
    and `WithDeadline` / `*Cause` equivalents discard the caller's budget and classify as
    **`re-created`**.
  - Passing `context.Background()` or `context.TODO()` directly to a callee that accepts a
    deadline classifies as **`dropped`**.

### Python (`python`, `embedded_python`) — Implemented

- **`py_timeout_param`**: Parameter named `timeout`, `timeouts`, `deadline`, `ctx`,
  `cancel_token`, `cancellation_token`, `cancel_scope`, `*_timeout`, or `*_deadline`
  (including keyword-only parameters after `*`). `**kwargs` is intentionally **not** matched.
- **`py_timeout_type`**: Parameter type annotation referencing `Timeout`, `TimeoutTypes`,
  `CancelScope`, or `CancellationToken`.
- **Forwarding vs Re-creation**:
  - Forwarding requires passing the parameter (or a local alias of it) either via keyword
    (`timeout=timeout`, `deadline=deadline`) or positionally to the callee. Omitting an
    optional `timeout=None` parameter when calling an IO/wait callee classifies as **`dropped`**.
  - Passing a fresh literal/constant (`timeout=30`, `timeout=DEFAULT_TIMEOUT`,
    `timeout=httpx.Timeout(10)`) or calling `asyncio.timeout(30)` / `anyio.fail_after(30)`
    without referencing the caller's parameter classifies as **`re-created`**.

### Java (`java`) — Implemented

- **`java_deadline_type`**: Parameter typed `Deadline`, `Context` (gRPC/Netty), `CancellationToken`, or
  `Timeout`, or `Duration` / `Instant` under the naming rule above.
- **`java_deadline_param`**: Parameter named `timeout`, `deadline`, `ctx`, `cancelToken`,
  `cancellationToken`, `*Timeout`, or `*Deadline`.
- **Re-creation & Drops**: Fresh `Duration.of*`, `Deadline.after`, or `withDeadlineAfter`
  not referencing the caller's parameter classifies as **`re-created`**; passing
  `Context.ROOT` classifies as **`dropped`**.

### C# / .NET (`csharp`, `cs`) — Implemented

- **`csharp_cancellation_token`**: Parameter typed `CancellationToken`.
- **`csharp_deadline_param`**: Parameter typed `TimeSpan` / `DateTimeOffset` with a
  deadline/timeout name, or named `timeout`, `deadline`, `cancellationToken`, `*Timeout`,
  `*Deadline`.
- **Narrowing vs Re-creation & Drops**: `CancellationTokenSource.CreateLinkedTokenSource(ct, ...)`
  preserves propagation (`carried`); unlinked `new CancellationTokenSource(<literal_or_TimeSpan>)`
  classifies as **`re-created`**; passing `CancellationToken.None` classifies as **`dropped`**.

### JavaScript / TypeScript (`javascript`, `typescript`) — Implemented

- **`js_abort_signal` / `ts_abort_signal`**: Parameter typed `AbortSignal` (TS) or named
  `signal` / `abortSignal` / `abort_signal` (including destructured option objects such as
  `{ signal, timeout }`).
- **`js_deadline_param` / `ts_deadline_param`**: Parameter (or destructured option) named
  `timeout`, `timeoutMs`, `deadline`, `ctx`, `cancelToken`, `cancellationToken`, `*Timeout`,
  `*Deadline`.
- **Re-creation**: Fresh `AbortSignal.timeout(<literal>)`, unlinked `new AbortController()`,
  or `{ timeout: <literal> }` not referencing the caller's parameter classifies as
  **`re-created`**.

### Rust (`rust`) — Implemented

- **`rust_deadline_type`**: Parameter typed `CancellationToken`, or `Duration` / `Instant` under the
  naming rule above.
- **`rust_deadline_param`**: Parameter named `timeout`, `deadline`, `ctx`, `cancel_token`,
  `cancellation_token`, `*_timeout`, or `*_deadline`.
- **Re-creation**: Fresh `Duration::from_*` not referencing the caller's parameter classifies
  as **`re-created`**.

### Kotlin (`kotlin`) — Implemented

- **`kotlin_deadline_type`**: Parameter typed `Deadline`, `Context`, or `CancellationToken`, or `Duration` /
  `Instant` under the naming rule above.
- **`kotlin_deadline_param`**: Parameter named `timeout`, `timeoutMillis`, `deadline`, `ctx`,
  `*Timeout`, or `*Deadline`.
- **Re-creation**: Fresh `withTimeout(<literal>)`, `withTimeoutOrNull(<literal>)`, or
  `Duration.of*` not referencing the caller's parameter classifies as **`re-created`**.

### CICS Languages (`cobol`, `pli`, `hlasm`) — Implemented

- **COBOL (`cobol_using_deadline`)**: `PROCEDURE DIVISION USING` / `ENTRY USING` parameter
  named `*TIMEOUT*`, `*DEADLINE*`, `*INTERVAL*`, `*WAIT*`, or `*DTIMOUT*`. Forwarding is
  tracked across `CALL ... USING` and `EXEC CICS LINK`/`XCTL`/`START`/`RUN`. Hardcoded
  literal `EXEC CICS DELAY`/`START`/`POST` `INTERVAL`/`SECONDS`/`TIME` classifies as
  **`re-created`**.
- **PL/I (`pli_deadline_param`)**: `PROCEDURE`/`PROC` parameter named `*TIMEOUT*`,
  `*DEADLINE*`, `*INTERVAL*`, `*WAIT_TIME*`, or `CTX`. Hardcoded literal `EXEC CICS` timing
  or `DELAY(<literal>)` classifies as **`re-created`**.
- **HLASM (`hlasm_deadline_param`)**: Macro/CSECT parameter referencing a timeout, deadline,
  or interval (`TIMEOUT`, `DEADLINE`, `INTERVAL`, `BINTVL`, `DINTVL`). Hardcoded literal
  `STIMER`/`STIMERM`/`DFHIC` `BINTVL=`/`DINTVL=`/`INTERVAL=` classifies as **`re-created`**.

### Apollo Guidance Computer Assembly (`agc_assembly`) — Implemented

Reuses `gitgalaxy/core/agc_executive.py` (`executive_requests`) directly:
- **`agc_waitlist_delay`**: Routine loading a symbolic delay into accumulator `A` for
  `WAITLIST`, `TWIDDLE`, `LONGCALL`, `DELAYJOB`, or `VARDELAY`, forwarding it to the
  scheduled task target.
- **`agc_task_cancel`**: Explicit cancellation via `KILLTASK` or `WAITKIL`.
- **Re-creation**: `FIXDELAY` or `WAITLIST`/`TWIDDLE`/`LONGCALL`/`DELAYJOB` loading a
  hardcoded delay constant (e.g. `5SEC`, `.5SEC`, `10CS`) classifies as **`re-created`**.

## Honest Limits

1. **"Dropped at depth 1" is a normal finding, not an error.** Many real codebases accept a
   context or timeout at the public API boundary and either store it on their own struct (e.g.
   `c.ctx = ctx; return c.Execute()`, which is not traced) or delegate to framework-managed defaults.
2. **Framework and infrastructure defaults are unread.** Server read/write timeouts, HTTP
   client library defaults, and sidecar/proxy timeouts live outside the scanned call graph.
3. **Dynamic forwarding (`**kwargs`, reflection, struct-field smuggling) is not guessed.**
   Static analysis reports only explicit parameter-chain propagation.
