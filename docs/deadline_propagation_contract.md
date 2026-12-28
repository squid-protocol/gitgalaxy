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
call graph for a supported language) receives one of four statuses:

| Status | Meaning | `frontier_depth` | `dies_at` |
| --- | --- | --- | --- |
| `carried` | A deadline parameter is accepted at the entry point and forwarded to callees that do IO/wait (or to an external/framework call). | Max hop depth reached while carrying the deadline. | `None` |
| `dropped` | Accepted at the entry point (or at depth *d*), then not passed to an IO/wait-reaching callee (or an internal callee expecting a deadline). | Shallowest hop depth where the deadline dies (e.g. `1` when dropped on the first hop). | Caller function + callee name where the deadline dies. |
| `absent` | No deadline parameter is accepted at the entry point. | `0` | `None` |
| `re-created` | A fresh timeout/deadline is minted mid-chain, discarding the caller's budget. | Shallowest hop depth where the fresh timeout is minted. | Function + callee (or `<fresh_timeout>`) where re-creation occurs. |

When an entry point has multiple outgoing call branches, precedence is:
`re-created` > `dropped` > `carried`.

### Boundary Status (`unknown` vs `complete`)

- `unknown_beyond_external`: The deadline was passed into an external/framework call
  (`resolution` in `("none", "external")`) that cannot be traced inside the repository.
  It is reported as `carried` to the boundary and `unknown` beyond it.
- `unknown_ambiguous`: The path encountered an `ambiguous` call site (in
  `call_resolver.py`'s vocabulary). Reach beyond an ambiguous site is not guessed.
- `complete`: All internal paths terminated without dropping, re-creating, or crossing an
  untraceable boundary.

## Per-Language Matching Rules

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

### Planned Languages (Not Yet Implemented)

Recorded here per `#11523` for future expansion:

- **Java**: `Duration` / `Instant` deadline parameters and gRPC/Netty `Context` / `Deadline` types.
- **C# / .NET**: `CancellationToken` parameters and `TimeSpan` timeout parameters.
- **JavaScript / TypeScript**: `AbortSignal` parameters and `timeout` / `signal` options.

## Honest Limits

1. **"Dropped at depth 1" is a normal finding, not an error.** Many real codebases accept a
   context or timeout at the public API boundary and either store it on a struct (e.g.
   `c.ctx = ctx; return c.Execute()`) or delegate to framework-managed defaults.
2. **Framework and infrastructure defaults are unread.** Server read/write timeouts, HTTP
   client library defaults, and sidecar/proxy timeouts live outside the scanned call graph.
3. **Dynamic forwarding (`**kwargs`, reflection, struct-field smuggling) is not guessed.**
   Static analysis reports only explicit parameter-chain propagation.
