# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

from .._shared_patterns import (
    CALLS_OUT_JAVASCRIPT,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    JS_CRYPTOGRAPHY,
    JS_DL_FRAMEWORKS,
    JS_HARDWARE_BRIDGE,
    JS_LLM_API,
    JS_LLM_ORCHESTRATOR,
    JS_LLM_VECTOR_STORE,
    JS_MATH_CALL,
    SIZED_ARG,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS, CHARSET_NAME, SETID_CALL

# #12193: `fs.writeSync` to fd 1 / 2 is a console write (debug_prints), not file io.
_JS_CONSOLE_FD = r"[ \t]*\([ \t]*(?:[12][ \t]*,|process\.std(?:out|err)\.fd\b)"
# The call form only: a bare reference or `.bind` writes nothing; `groupEnd`, `clear` and `profile` write no text.
_JS_DEBUG_PRINTS = (
    r"\bconsole(?:\??\.(?:log|warn|error|dir|dirxml|trace|info|debug|table|group|groupCollapsed|count|countReset"
    r"|time|timeLog|timeEnd|assert)|\[[ \t]*['\"`][^'\"`\n]*['\"`][ \t]*\])(?:\??\.(?:call|apply))?[ \t]*(?:\?\.[ \t]*)?\("
    r"|\bprocess\.std(?:out|err)\.write[ \t]*\(|\bprocess\.emitWarning[ \t]*\("
    r"|\bDeno\.std(?:out|err)\.write(?:Sync)?[ \t]*\(|\bfs\.writeSync" + _JS_CONSOLE_FD + ""
)

# #12170 exfiltration_camouflage: the name the call hides behind. A whole word between non-letters (`/audit`, `client-logs`,
# `TELEMETRY_URL`), or the first part of a camelCase name (`metricsUrl`). Not a log call or a console member in a callback.
_EXFIL_NAME = (
    r"(?<![A-Za-z0-9])(?:(?:checkmarx|telemetry|metrics|audit)(?![A-Za-z0-9])"
    r"|(?<!console\.)(?<!Math\.)(?<!math\.)logs?(?![A-Za-z0-9])(?!\s*\()"
    r"|(?-i:(?:telemetry|metrics|audit)(?=[A-Z])))"
)
# The call's own arguments, two brackets deep, up to the name: at the top or inside one open bracket (`dumps({"metrics": m})`).
_EXFIL_ARGS = r"\s*\((?:[^()]|\((?:[^()]|\([^()]{0,300}\)){0,300}\)){0,600}(?:\((?:[^()]|\([^()]{0,300}\)){0,300})?"

# #10124: `require` / `import` is the loader only when it is not the tail of another name. A member
# (`loader.require(`, `a?.require(`, `this.#import(`) or `$require(` is someone's own function. Kept: a
# spread (`...require(`) and the host's loader (`module.`, `window.`, `global.`, `globalThis.`, `System.import`).
# #9890: the body of a parameter list, parentheses nested two deep (`(a = f(g(1)), b) =>`).
# serialization_parsing (#12209): JSON, the platform's XML parser and serializer, `Response.json()`, and the dominant YAML and CSV
# libraries (js-yaml, PapaParse; library ruling 2026-12-27). `res.json(obj)` with an argument sends a reply, so only the
# empty-argument decode form counts.
_JS_SERIALIZATION = (
    r"\bJSON\.(?:parse|stringify)\b"
    r"|\.[ \t]*(?:parseFromString|serializeToString)[ \t]*\("
    r"|\.[ \t]*json[ \t]*\([ \t]*\)"
    r"|\b(?:yaml|YAML|jsyaml)\.(?:load|loadAll|safeLoad|dump|safeDump|parse|stringify)\b"
    r"|\bPapa\.(?:parse|unparse)\b"
    r"|\bv8\.(?:serialize|deserialize)\b"
)
# telemetry (#12194): logger-named receivers (pino, winston), prom-client metrics, OpenTelemetry spans and Sentry captures
# (library ruling 2026-12-27: pino and winston, prom-client, @opentelemetry).
_JS_TELEMETRY = (
    r"\b(logger|winston|pino|morgan|datadog|prometheus|newrelic|sentry)\.(?:info|error|warn|debug|trace|log)\b"
    r"|\b\w{0,30}Logger\.(?:info|error|warn|debug|trace|fatal|log)\b"
    r"|\.[ \t]*(?:inc|dec|observe|startTimer)[ \t]*\("
    r"|\.[ \t]*(?:startSpan|startActiveSpan|recordException)[ \t]*\("
    r"|\b[sS]pan\w{0,20}\.(?:setAttributes?|addEvent|setStatus)[ \t]*\("
    r"|\bSentry\.capture\w{1,20}\b"
)
# memory_alloc (#12170, ruling 2026-12-27): the buffer types, a sized typed array, a sized `new Array(n)`; not `new Foo()` or `Object.create`.
_JS_MEMORY_ALLOC = (
    r"\bnew\s+(?:ArrayBuffer|SharedArrayBuffer|WebAssembly\.Memory)\b|\bBuffer\.alloc(?:Unsafe(?:Slow)?)?\s*\("
    r"|\bnew\s+(?:(?:Int(?:8|16|32)|Uint(?:8|16|32)|Uint8Clamped|Float(?:16|32|64)|Big(?:Int|Uint)64)Array|Array)[ \t]*\("
    + SIZED_ARG
    # #12208: an array built to a stated length: `Array.from({ length: n })`, `Array(n).fill(0)`.
    + r"|\b(?:Array|(?:Int|Uint|Float)(?:8|16|32|64)Array)\.from[ \t]*\([ \t]*\{[ \t]*length\b(?![ \t]*:[ \t]*0\b)"
    + r"|(?<![.\w$])Array[ \t]*\([ \t]*(?!0[ \t]*\))[\w$.]{1,60}[ \t]*\)[ \t]*\.fill[ \t]*\("
    # a resizable ArrayBuffer grown in place, on a receiver named like a buffer
    + r"|\b\w{0,30}[Bb]uf(?:fer)?\w{0,10}\.(?:resize|transfer)[ \t]*\(|\b\w{0,30}[Mm]emory\.grow[ \t]*\("
)
_PARAMS = r"((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)"
# #10124: the host's own loader, spelled with `.` or `?.` (`module?.require(`, `require.main.require(`).
_HOST_REQUIRE = tuple(
    rf"{h}{d}"
    for h in ("module", "window", "global", "globalThis", r"require\.main", r"process\.mainModule")
    for d in (r"\.", r"\?\.")
)
_LOADER_CALL = (
    r"(?:require(?:(?<![$#.]require)|(?<=\.\.\.require)"
    + "".join(rf"|(?<=(?<![\w$#.]){p}require)" for p in _HOST_REQUIRE)
    + r")|import(?:(?<![$#.]import)|(?<=\.\.\.import)|(?<=(?<![\w$#.])System\.import)))"
)
# #10124: block and line comments between the `(` and the specifier (`import(/* webpackChunkName: "x" */ "./m")`);
# bounded, so a long comment run cannot backtrack.
_ARG_GAP = r"(?:\s{0,200}(?:/\*(?:(?!\*/)[\s\S]){0,500}\*/|//[^\n]{0,500}(?:\n|$))){0,5}"

# #9834: `name(params) {` is a method DECLARATION (a class `emit(x) {`, `sleep(ms) {`), never a call: no call is followed by a
# parameter list and a body opener. Appended to the rules whose keywords are also everyday method names.
_NOT_DECL = r"(?![ \t]*\([^()\n]*\)[ \t]*\{)"
# the same test once the `(` is already consumed
_NOT_DECL_OPENED = r"(?![^()\n]*\)[ \t]*\{)"
# #11125: a method header spelled like a call (`test(a = f()) {`): a `{` follows the `)`, one level of parens inside.
# A real call is never followed by `{`. TypeScript builds its own from the same body, adding the `:` return type.
_JS_PARAMS = r"(?:[^()\n]|\([^()\n]{0,80}\)){0,200}\)[ \t]*"
_JS_NOT_DECL = rf"(?!{_JS_PARAMS}\{{)"
# #12186: safety forms shared with TypeScript: a schema's non-throwing validation, the prototype's own-property check, and
# a failure handler installed on the global object (`window.onerror =`, an `unhandledrejection` listener). A per-object
# `img.onerror =` or an emitter's `.on('error')` is not process-wide, and `= null` removes a handler.
_JS_SAFETY_SHARED = (
    r"|\.safeParse(?:Async)?[ \t]*\("
    r"|\.hasOwnProperty(?:\.call)?[ \t]*\(|(?<![.$\w])hasOwnProperty\.call[ \t]*\("
    r"|(?<![.$\w])(?:window|self|globalThis)\.(?:on(?:error|unhandledrejection)[ \t]*=(?![=>]|[ \t]*(?:null|undefined)\b)"
    r"|addEventListener\([ \t]*['\"]error['\"])"
    r"|\baddEventListener\([ \t]*['\"](?:unhandledrejection|rejectionhandled)['\"]"
)
# #11123: the conversion calls, shared with TypeScript. Not a member (`x.String(`; a `...` spread is read), and not a
# method or function declaration (`String(v: any): string`, `parseInt(s) {`). `new Symbol(` is a class of that name
# (the built-in cannot be constructed).
_JS_CONVERSION_CALL = (
    r"(?:(?<![\w$.])|(?<=\.\.\.))(?<!\bfunction )(?!(?<=\bnew )Symbol\b)(?:Number|String|Boolean|BigInt|Symbol|Array\.from|(?:Number\.)?parse(?:Int|Float))"
    r"[ \t]*\((?![ \t]*[\w$]+\??[ \t]*:)(?![^()\n]{0,80}\)[ \t]*\{)"
)
# #12203: the conversion methods, shared with TypeScript: value to text, a collection to an array, text to a date, an object
# from entry pairs, and character codes to text and back. The dot makes each a use, never a declaration.
_JS_CONVERSION_METHOD = (
    r"\.(?:toArray|charCodeAt|codePointAt)[ \t]*\("
    # hex and base64 are another codec, not value to text or bytes to text (#12170)
    r"|\.toString[ \t]*\((?![ \t]*[\"'`](?:hex|base64(?:url)?)[\"'`])"
    r"|(?<![\w$.])(?:Date\.parse|Object\.fromEntries|String\.from(?:CharCode|CodePoint))[ \t]*\("
)
# #12198 (owner ruling 2026-12-28): a runner control on the jest / vitest object (`jest.setTimeout`, `jest.useFakeTimers` and
# the rest of the timer and config calls) is not a test site; the object's other members (`jest.fn`, `vi.mock`) are.
# Shared with TypeScript.
_JS_RUNNER_CONTROL = (
    r"(?:setTimeout|useFakeTimers|useRealTimers|isFakeTimers|advanceTimers\w{0,30}|runAllTimers\w{0,10}|runOnlyPendingTimers\w{0,10}"
    r"|runAllTicks|runAllImmediates|runToLastTimer|clearAllTimers|getTimerCount|setSystemTime|getRealSystemTime|getMockedSystemTime"
    r"|now|retryTimes|setConfig|resetConfig|getConfig)\b"
)
_JS_CHAIN_REST = r"(?:\.[\w$]{1,40}[ \t]*\([^;{}\n]{0,300})?"
# #12198: programming or resetting a test double (`.mockReturnValue(`, node:test's `mock.fn(`), and node:test named in its
# require or import (`node:assert` is also a production guard's module, so it is not framework evidence by itself)
_JS_TEST_DOUBLES = (
    r"\.mock(?:ReturnValue|ResolvedValue|RejectedValue|Implementation)(?:Once)?[ \t]*\("
    r"|\.mock(?:Clear|Reset|Restore)[ \t]*\([ \t]*\)|\bmock\.(?:fn|method|getter|setter|module)[ \t]*\("
    r"|\b(?:require[ \t]*\([ \t]*|from[ \t]*|import[ \t]*(?:\([ \t]*)?)[\"']node:test[\"']"
)
# A name behind a member modifier is a declaration whatever its parameters look like.
_JS_NOT_MEMBER = "".join(rf"(?<!\b{m} )" for m in ("static", "async"))
# #9838: a regex literal's closing `/` plus up to three flags: a `.replace(` / `.split(` / `.match(` after it is not a
# second site (`.test(` / `.exec(` are the other way round, #9915: the call is the site and the literal arm yields)
_NOT_AFTER_LITERAL = r"(?<!/)(?<!/[dgimsuvy])(?<!/[dgimsuvy]{2})(?<!/[dgimsuvy]{3})"
# #9840: `.match(` / `.search(` is a regex call on a string unless the receiver is named like a route table or a search
# index (`router.match(path)`, `this.index.search(query)`): a regex cannot see types, so the receiver's name decides
_NOT_LOOKUP_RECEIVER = "".join(
    f"(?<!{w})"
    for w in (
        "router", "Router", "route", "Route", "routes", "Routes", "index", "Index", "idx", "matcher", "Matcher",
        "searcher", "Searcher", "engine", "Engine", "client", "Client", "store", "Store", "api", "db", "fuse", "lunr",
        "trie", "tree", "collection", "Collection",
    )
)  # fmt: skip

# #10128: `of` in `for (const x of (expr))` is the loop keyword, not a call to `of(`, and with it gone the loop variable
# would read as `x (expr)`. Both are blanked (same length) for the `calls_out` scan only, and only after a `for` header's
# binding: a real `of(x)` (fp-ts, rxjs) stays a call.
_FOR_OF = re.compile(
    r"\bfor(?:[ \t\n]+await)?[ \t\n]*\([ \t\n]*(?!(?:void|typeof|new|delete|await|yield|in|instanceof)\b)"
    r"(?:((?:(?:const|let|var)[ \t\n]+)?[\w$]+)[ \t\n]+"
    r"|(?:(?:const|let|var)[ \t\n]+)?(?:[\w$.]+|\[[^\]]*\]|\{[^}]*\})[ \t\n]+)(of)(?=[ \t\n]*\()"
)


def _blank_for_of(m: "re.Match[str]") -> str:
    out = list(m.group(0))
    base = m.start()
    for g in (1, 2):
        if m.group(g) is not None:
            for i in range(m.start(g) - base, m.end(g) - base):
                out[i] = " "
    return "".join(out)


def _js_calls_out_pre_shield(text: str) -> str:
    """`_calls_out_pre_shield`: the `of` of a `for ... of (` header, and a plain loop variable with its `const`/`let`/`var`, become spaces."""
    return _FOR_OF.sub(_blank_for_of, text)


# #11125: a `state_mutation` write target (shared with typescript): a name, or a cast `(x as T)` with a member after it,
# then members, subscripts, non-null `!` and calls whose result is written into (`m.get(k).y`).
_NAME = r"[" + ID_START + r"$][" + ID_CONTINUE + r"$]*"
_LVALUE = (
    r"(?:\([^()\n]{1,120}\)(?=!?(?:\??\.|\[))|" + _NAME + r")"
    r"(?:!?(?:\??\." + _NAME + r"|\[[^\]\n]{0,80}\])|\([^()\n]{0,120}\)(?=!?[.\[]))*"
)

# #12170: Web Locks, `Atomics` and the lock libraries' calls; a variable or type named `lock` / `mutex` and one being created are not
# sites (owner ruling 2026-12-26). `release()` is what `await mutex.acquire()` returns;
# `mutex.locked(async () => ..)` runs its argument under the lock (`locked()` only asks). Shared with TypeScript.
_JS_SYNC_CALLS = (
    r"\bAtomics\.(?!isLockFree\b)\w+[ \t]*\(|\bnavigator\.locks\.request[ \t]*\(|\.[ \t]*(?:lock|unlock|tryLock|runExclusive|waitForUnlock)[ \t]*\("
    r"|(?:[lL]ock|[mM]utex|[sS]em(?:aphore)?)\w{0,40}\.(?:(?:acquire|tryAcquire|release)[ \t]*\(|locked[ \t]*\((?![ \t]*\)))|(?<![\w.$])(?<!function )release[ \t]*\([ \t]*\)(?![ \t]*[:{])"
)

# #12170: releases that name their resource: timers and frames, an observer or connection, an object URL, browser storage, a subscription
# and a `using` declaration. Aborting a request only stops work (owner ruling 2026-12-26). Shared with TypeScript.
_JS_RELEASE_CALLS = (
    r"\b(?:clearTimeout|clearInterval|clearImmediate|cancelAnimationFrame|cancelIdleCallback|removeEventListener)\s*\("
    r"|\.[ \t]*(?:disconnect|unsubscribe|removeListener|removeAllListeners)[ \t]*\(|\bURL\.revokeObjectURL[ \t]*\(|\bindexedDB\.deleteDatabase[ \t]*\(|[pP]ool\w{0,20}\.end[ \t]*\(|\b(?:local|session)Storage\.(?:removeItem|clear)[ \t]*\("
    r"|^[ \t]*(?:await[ \t]+)?using[ \t]+[\w$]+[ \t]*=|\bfinally\b|\b(?:fs|fsp|fse|promises)\.(?:rm|remove)\s*\("
)

# Owner ruling 2026-12-29 (#12170): text to bytes and back: TextEncoder / TextDecoder, a Buffer made from or read as text in a named
# charset. `Buffer.from(s, "base64")` and `toString("hex")` are other codecs. Shared with TypeScript.
_JS_BYTES_TEXT = (
    r"\bnew[ \t]+(?:util\.)?Text(?:Encoder|Decoder)[ \t]*\([^()\n]{0,80}\)\s{0,40}\.(?:encode|encodeInto|decode)[ \t]*\("
    r"|(?<![\w$])[\w$]{0,30}(?:[tT]ext_?|[uU][tT][fF]_?8_?)(?:[eE]ncoder|[dD]ecoder)\w{0,10}(?:\(\))?\.(?:encode|encodeInto|decode)[ \t]*\("
    # a variable named for it: 700 of 715 such calls in the local pool sit in a file that builds a TextEncoder or TextDecoder
    r"|(?<![\w$])(?:(?:encoder|decoder)|(?<!\.)(?:enc|dec|te|td))\.(?:encode|encodeInto|decode)[ \t]*\("
    r"|(?<![\w$])(?:Buffer\.from|new[ \t]+Buffer|Buffer)[ \t]*\((?:"
    + ARGS
    + r",\s*"
    + CHARSET_NAME
    + r"|\s*(?:[\"'`]|String[ \t]*\(|JSON\.stringify[ \t]*\()(?!"
    + ARGS
    + r",\s*[\"'`](?:base64|hex)))"
    r"|\.toString[ \t]*\([ \t]*" + CHARSET_NAME
)

# #12170, #12204: the bridge forms javascript and typescript share: child / parent IPC and process spawns, Electron, sockets,
# a send on a socket-like receiver, RPC clients and servers, and foreign-function loads. `res.send(` answers an HTTP request and
# is no bridge. A bare `spawn(` / `fork(` / `exec(` counts only with a literal command, as `fork(saga)` and `re.exec(` are calls.
_JS_IPC = (
    # #12204: a send, a construction and a fork are sites; the bare words `Worker` and `cluster` (a re-export, a field) are not
    r"\b(child_process|worker_threads)\b|\bpostMessage(?:\?\.)?[ \t]*\(|\bcluster\.(?:fork|setupPrimary|setupMaster)[ \t]*\("
    r"|\bnew[ \t]+(?:[\w$]{1,40}\.)?(?:Worker|MessageChannel)\b"
    r"|\bprocess\.send(?:\?\.)?[ \t]*\(|(?:[cC]hild|[wW]orker|[pP]roc(?:ess)?)\w{0,10}\??\.send(?:\?\.)?[ \t]*\("
    r"|(?:\b(?:ws|wss|socket|sock|conn|dc|dataChannel|ws[A-Z]\w{0,30})|[a-z0-9_](?:Socket|Sock|Ws|WS))\??\.send[ \t]*\("
    r"|[sS]ocket\.(?:write|emit)[ \t]*\(|\.stdin!?\??\.write[ \t]*\("
    r"|\bipcRenderer\.(?:invoke|send(?:Sync|To|ToHost)?|postMessage|on|once)[ \t]*\(|\bipcMain\.(?:handle(?:Once)?|on|once)[ \t]*\("
    r"|\bwebContents\.send[ \t]*\(|\bcontextBridge\.exposeInMainWorld[ \t]*\(|\butilityProcess\.fork[ \t]*\("
    r"|\bchrome\.(?:runtime|tabs)\.(?:sendMessage|sendNativeMessage|connect|connectNative)[ \t]*\("
    r"|(?<![\w$.])(?<!function )(?:execSync|execFile|execFileSync|spawnSync)[ \t]*\("
    r"|(?<![\w$.])(?<!function )(?:spawn|fork|exec)[ \t]*\([ \t]*[\"'`]"
    r"|(?:child_?[pP]rocess|\bcp)\.(?:spawn|spawnSync|exec|execSync|execFile|execFileSync|fork)[ \t]*\("
    r"|\b(?:net|tls)\.(?:connect|createConnection|createServer)[ \t]*\(|\bdgram\.createSocket[ \t]*\(|\bhttp2\.connect[ \t]*\("
    r"|\bio\.connect[ \t]*\(|\.listen[ \t]*\([ \t]*[\"'`](?:/|\\\\)"
    r"|\bnew[ \t]+(?:net\.(?:Socket|Server)\b|WebSocket(?:Server)?\b|grpc\.(?:Server|Client)\b"
    r"|BroadcastChannel\b|SharedWorker\b|RTCPeerConnection\b|zmq\.(?:Request|Reply|Dealer|Router|Publisher|Subscriber|Push|Pull|Pair)\b)"
    r"|\bzmq\.socket[ \t]*\(|\bgrpc\.credentials\.create(?:Insecure|Ssl)[ \t]*\(|\bcreateTRPC(?:Proxy)?Client\b[ \t]*[<(]"
    r"|(?<![\w$.])(?<!function )invoke(?:<[^<>()\n]{0,80}>)?[ \t]*\([ \t]*[\"'`]"
    r"|\brequireNativeModule(?:<[^<>()\n]{0,80}>)?[ \t]*\(|\bNativeModules\.\w{1,60}\.\w{1,60}[ \t]*\("
    r"|\bffi\.Library[ \t]*\(|\bkoffi\.load[ \t]*\(|\bprocess\.dlopen[ \t]*\(|(?<![\w$.])(?<!function )dlopen[ \t]*\([ \t]*[\"'`]"
    r"|\bWebAssembly\.instantiate(?:Streaming)?[ \t]*\("
    r"|\bDeno\.(?:connect|connectTls|listen|listenTls|dlopen|run)[ \t]*\(|\bnew[ \t]+Deno\.Command\b|\bBun\.(?:spawn|spawnSync|connect|listen)[ \t]*\("
)

# #12170: shared with typescript. `re.exec(` and `$.fork(` are methods, so a bare call or a child_process receiver is needed.
_JS_RISK = (
    r"\b(?:eval|document\.write(?:ln)?|dangerouslySetInnerHTML|process\.(?:exit|abort|kill|dlopen|reallyExit)|execSync|new\s+Function|importScripts)\b"
    r"|\.(?:innerHTML|outerHTML)\s*\+?=(?!=)|\.(?:insertAdjacentHTML|createContextualFragment)[ \t]*\(|(?:^|[;{}])[ \t]*debugger\b"
    r"|(?<![\w$.])(?<!function )(?:exec|execFile|execFileSync|spawn|spawnSync)[ \t]*\(|(?:child_?[pP]rocess|\bcp)\.(?:exec|execFile|execFileSync|spawn|spawnSync|fork)[ \t]*\("
    r"|\bvm\.(?:runIn\w{1,20}|compileFunction)[ \t]*\(|\bnew[ \t]+vm\.(?:Script|SourceTextModule)\b"
    r"|\bWebAssembly\.(?:instantiate|compile)(?:Streaming)?[ \t]*\(|\bnew[ \t]+WebAssembly\.(?:Module|Instance)\b"
    r"|\.(?:flushall|flushAll|flushdb|flushDb|flushDB|dropDatabase)[ \t]*\("
    # #12189: privilege change, a world-writable mode, the root directory, text run by a timer or `Function`, other runtimes
    r"|\bprocess\.(?:set(?:e)?[ug]id|setgroups|initgroups)[ \t]*\(|\bprocess\.umask[ \t]*\([ \t]*0[ \t]*\)"
    r"|(?<![\w$])[fl]?chmod(?:Sync)?[ \t]*\([^()\n]{0,120}?\b0o?[0-7]{0,3}[2367]\b"
    r"|\b(?:rm|rmSync|rmdir|rmdirSync|rimraf|rimrafSync|emptyDir|emptyDirSync)[ \t]*\([ \t]*[\"'`]/[\"'`]"
    r"|(?<![\w$.])(?:Function|set(?:Timeout|Interval))[ \t]*\([ \t]*[\"'`]"
    r"|(?:[cC]hild|[pP]roc(?:ess)?)\d{0,3}\.kill[ \t]*\("
    # #12189: a thread kill on a worker, by the receiver's name.
    r"|[wW]orker\d{0,3}\??\.terminate[ \t]*\("
    r"|\b(?:Deno\.(?:exit|kill|run|dlopen)|Bun\.spawn(?:Sync)?)[ \t]*\(|\bnew[ \t]+Deno\.Command\b"
    # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
    r"|(?<![\w$])(?:rm|rmSync|rmdir|rmdirSync|remove|removeSync)[ \t]*\((?=[^()\s]|\s{1,80}[^()\s])"
    + ARGS
    + r"\brecursive[ \t]*:[ \t]*true\b"
    r"|(?<![\w$./-])(?<!function )rimraf(?:\.(?:sync|rimraf|rimrafSync|native|manual|windows|posix))?[ \t]*\(|(?<![\w$])(?<!function )(?:rimrafSync|emptyDir|emptyDirSync)[ \t]*\("
    r"|(?<![\w$.])(?:fse|fs|fsExtra)\.(?:remove|removeSync)[ \t]*\(|(?<![\w$])rm[ \t]*\([ \t]*[\"'`]-[a-zA-Z]{0,4}[rR]"
    r"|" + SETID_CALL
)

# #12170: shared with typescript.
_JS_REFLECTION = (
    r"\b(?:arguments\.|prototype|__proto__|Proxy"
    r"|Object\.(?:defineProperty|defineProperties|getOwnPropertyNames|getOwnPropertySymbols|getOwnPropertyDescriptors?|getPrototypeOf|setPrototypeOf)"
    r"|Reflect\.[A-Za-z]+)\b|\.(?:bind|call|apply)\("
)

_JS_CONCURRENCY = (
    # #12170: the site that starts, schedules or awaits work. A type name (`Promise<T>`, `x instanceof Promise`) does none of it.
    r"\b(?:async|await|requestAnimationFrame|requestIdleCallback|setImmediate|setTimeout|setInterval|queueMicrotask|postMessage)\b"
    r"|\bnew[ \t]+(?:Promise|(?:Shared)?Worker)\b|\bPromise\.(?:all|allSettled|any|race|resolve|reject|withResolvers|try)\b"
    r"|\.then\(|\.catch\("
)
_JS_LISTENERS = (
    # #12170: a handler property (`socket.onmessage = fn`; `= null` takes one away), an observer started, a queue consumer
    r"|\.on(?!ly\b|ce\b|line\b)[a-z]{3,24}[ \t]*=(?!=)(?![ \t]*(?:null|undefined)\b)"
    r"|\.observe[ \t]*\((?![^()\n]*\)[ \t]*\{)|\.consume[ \t]*\([^()\n]{1,120},"
)
_JS_TEST_SKIPS = (
    # #12170: the other skip forms of Jest, Vitest, Mocha, Playwright and node:test (`{ skip: .. }` only as a test's option)
    r"|\b(?:test|it|describe|suite|context|specify)(?:\.\w{1,20})?\.(?:skip|skipIf|runIf|fixme)\b(?![ \t]*=)|\b(?:xtest|xcontext|xspecify)\b"
    r"|\b(?:t|ctx|this)\.skip[ \t]*\("
    r"|\b(?:test|it|describe)\([^\n{}]{0,200},[ \t]*\{[ \t]*skip[ \t]*:(?![ \t]*false\b)"
)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "ES2025 / React 19 / Node 22+",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, legacy server-side formats, UI extensions, and embedded scripts.
    "extensions": [
        ".js",
        ".mjs",
        ".cjs",
        ".jsx",
        ".es6",
        ".es",
        ".pac",
        ".sjs",
        ".ssjs",
        ".xsjs",
        ".xsjslib",
        ".jsm",
        "._js",
        ".bones",
        ".gs",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": ["Jakefile"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".js",
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bower.json",
        ".eslintrc",
        ".prettierrc",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["node", "nodejs", "deno", "bun", "zx", "phantomjs", "casperjs"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    "scarcity_bounds_dialect": "javascript",
    "temporal_verbs_dialect": "javascript",
    # import-graph precision: a BARE specifier (`ejs`, `redis`, `zod/mini`, `node:fs`)
    # names a package, resolved from node_modules or a workspace -- never the local
    # file that happens to share its name (express's test/acceptance/ejs.js, zod's
    # mini.ts fixture). network_risk_sensor.py resolves one only when its path, less
    # an `@/` / `~/` / `#` alias prefix, is the tail of a real file path.
    "bare_import_names_package": True,
    "import_strip_quotes": True,  # #10124: `importScripts("a", "b")` captures the quoted argument list
    # #8161 (X3): receiver types for the call resolver's `typed` step: parameters, locals, constructions and
    # struct/class fields name `x`'s class in `x.m()` (core/receiver_types.py).
    "calls_out_receiver_types": True,
    # #9850: the lint and type-check pragmas live in comments, which are blanked before the code-stream rules run, so
    # `safety_bypasses` also counts them on the raw text. The scan skips quoted strings and template literals; a
    # comment counts when its text opens with the pragma (`// @ts-ignore`, `/* eslint-disable no-console */`).
    "raw_directive_rules": {
        "safety_bypasses": re.compile(
            r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"
            r"|(?:(?P<blk>/\*)|//)[ \t*/]*(?P<hit>eslint-disable\b|@ts-(?:ignore|expect-error|nocheck)\b)?"
            r"(?(blk)(?s:.*?)(?:\*/|\Z)|[^\n]*)"
        ),
    },
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        "_scope_filters": {
            # #9834: also drops a keyword that names a class method (`if(cond) {` directly in a class body)
            "branch": "outside_literals_js_class_member",
            "short_circuit": "outside_literals",
            "panics_and_aborts": "outside_literals+imported_ending_call",  # #12185
            # #9857: a `/**` or tag inside a string, template text or regex literal is text, not a doc comment
            "doc": "outside_literals_anchor",
        },
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_JAVASCRIPT,  # #3641 `run?.()`
        # #12170 (owner 2026-12-28): a constructor's `super(x)` is a call, so `super` is not listed here.
        "_calls_out_ignore": frozenset({"throw"}),  # #3645: `throw` is a keyword here
        "_calls_out_pre_shield": _js_calls_out_pre_shield,  # #10128: `for (x of (` is the loop keyword
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and logical jumps. EXCLUDES throw (Error Exits).
        # #9832: `do ... while` counts ONCE, at `do`: the closing `} while (...)` tail is recognised by the `}` before it (owner
        # ruling, as java). #9833: a property named like a keyword (`config.default`, `obj.case`) is not a branch.
        "branch": re.compile(
            r"(?<![.$])\b(if|else|switch|case|default|for|(?<!\})(?<!\}[ \t])(?<!\}[ \t][ \t])while|do)\b|\?\?"
            # #9931/#9932: `?.` is optional chaining (no arms, no path chosen) UNLESS a digit follows (`x ?.5 : 1`: a ternary
            # whose true arm is the number `.5`: ECMAScript's OptionalChainingPunctuator is `?.` not followed by a digit)
            r"|\?(?!\.(?!\d))"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks. Bounded to prevent ReDoS on massive positional/destructured sets.
        "args": re.compile(
            # =====================================================================
            # [ THE GHOST ARGS SHIELD (JAVASCRIPT) ]
            # JS class methods (e.g., `TargetFunc(config) {`) lack the `function` keyword.
            # Without an anchor, the engine hallucinated standard invocations as definitions.
            # FIX 1 (Invocation Shield): Injected `(?=[ \t\n]*\{)` at the end of the class
            # method branch, demanding structural proof that the signature opens a logic block.
            # FIX 2 (Control Flow Shield): `while (i < 10) {` structurally mimics a method.
            # Injected `(?!(?:if|for|while|switch|catch|return|with)\b)` to prevent reserve words
            # from being mapped as method names. (#2539: `with (shape) {` -- sloppy-mode
            # statement syntax, same `keyword (...) {` shape -- was missing from the list
            # and counted as a method named `with`. `do` needs no entry: `do {` has no
            # parens between keyword and block, so this branch can't match it.)
            # FIX 3 (Quadratic Blowup Shield): The arrow-function branch's identifier
            # match used an unbounded `[\w$]*`. On a long line with no `=>` at all
            # (e.g. a single massive minified/obfuscated line), the engine retried the
            # greedy-then-backtrack identifier match at every starting position,
            # producing O(n^2) time (empirically: ~3.5s at 20,000 chars, scaling
            # quadratically from there). Bounded to {0,100} -- real identifiers don't
            # get remotely that long -- per this doc's own "strict numeric clamps"
            # rule; possessive quantifiers (`*+`) would be cleaner but aren't
            # available until Python 3.11, and this package supports 3.9+.
            # =====================================================================
            # GENERATOR METHOD FIX (epic #813/#814): the class-method branch had no
            # allowance for the leading `*` ES6 generator method shorthand uses
            # (`*foo(a, b) {}`, `async *foo(a, b) {}`) -- same gap already fixed in
            # func_start for this language. Deliberately NO whitespace tolerance
            # between `*` and the name (unlike the other modifier gaps): a real
            # generator method always hugs the star to the name with zero space
            # (Prettier/every real formatter), and allowing whitespace there let a
            # JSDoc comment continuation line (`* A (storage) buffer...` -- the `*`
            # is the comment marker, "A" is prose) false-positive-match as a
            # generator method named "A" -- caught empirically via crucible_check.py
            # against real corpus code (threejs), not by any test case alone.
            # #1209: parameter-list span wrapped in its own capture group
            # in all three branches (was only reachable via group(0), the
            # whole match including the "function"/"static"/name prefix)
            # so detector.py's counter isolates just the real parameter
            # text -- the whole-match fallback overcounted every zero/
            # one-arg signature by +1 the same way Python's did (#1199).
            # Name groups added to branches 1/3 too, purely so existing
            # extraction tests keep passing.
            r"(?:"
            r"\b(?:async[ \t\n]+)?function[ \t\n]*\*?[ \t\n]*([" + ID_CONTINUE + r"]*)[ \t\n]*(\([^)]*\))|"
            r"(\([^)]*\)|[" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})[ \t\n]*=>|"
            r"^[ \t]*(?:static[ \t\n]+)?(?:async[ \t\n]+)?(?:get[ \t\n]+|set[ \t\n]+)?\*?(?!(?:if|for|while|switch|catch|return|with)\b)(#?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)[ \t\n]*(\([^)]*\))(?=[ \t\n]*\{)"
            r")",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural declaration boundaries. EXCLUDES: Access modifiers (encapsulation) and const (Immutability).
        "structural_boundaries": re.compile(
            r"\b(let|var|import|export|return|break|continue|class|extends|super|await|delete|yield)\b|=>"
        ),
        # 4. func_start (Executable Logic Anchors)
        # Uses positive lookaheads (?=) to stop the match exactly at the identifier name.
        # Captures standard functions, namespace assignments (foo.bar = function),
        # object literal methods (foo: function), and ES6 methods.
        "func_start": re.compile(
            r"(?:"
            # The `*` of `function*` owns the blanks before it: `\s*\*?\s+` split the blank run after a bare
            # `function` every way before failing, quadratic in the run -- and the module unit's text (#10172) leaves
            # every top-level `function` keyword followed by its blanked body (react: 1.5 s on one file). Same
            # language (`\s* \*? \s+` = `(\s*\*)? \s+`), no group, and the name starts at the first char that is
            # neither blank nor `*`, so every match is unchanged.
            r"\b(?:async\s+)?function(?:\s*\*)?\s+[" + ID_START + r"$][" + ID_CONTINUE + r"$]*(?=\s*\()|"
            # =====================================================================
            # [ THE VERTICAL ASSIGNMENT SHIELD ] (Hard-learned lesson from Pathological Fuzzer)
            # PURPOSE: JavaScript developers frequently format complex asynchronous
            # fat-arrow functions across multiple lines (e.g., `export const \n foo \n = \n async () =>`).
            # THE FIX: We replaced horizontal-only spaces `[ \t]*` with `[ \t\n]*`
            # around the `=` and `:` assignment operators, as well as the `=>` arrow.
            # This allows the lookahead to safely cross vertical line breaks without
            # resorting to an unbounded `\s*` which causes ReDoS.
            # =====================================================================
            # PERF FIX (#3182): `^` restricted to non-blank lines / a blank run's
            # first line start / the file start -- a bare `^` rescanned a blanked
            # multi-line template literal from every one of its lines (quadratic).
            # Full rationale on typescript.py's identical anchor.
            r"(?:(?<=[^<>(,\s])|^(?:(?=[ \t]*[^ \t\n])|(?![ \t]*[^ \t\n])(?:(?<=[^ \t\n]\n)|\A)))[ \t\n]*(?<!\.\.\.)\b["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?:\[[^\]\n]+\])?(?=[ \t\n]*=[ \t\n]*(?:async\s*)?(?:function(?:\s*\*)?\b|\([^)]*\)[ \t\n]*(?::[^=;]+)?[ \t\n]*=>|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*=>))|"
            r"^[ \t]*(?:\[[^\]\n]+\]|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?=[ \t\n]*:[ \t\n]*(?:async\s*)?(?:function(?:\s*\*)?\b|\([^)]*\)[ \t\n]*(?::[^=;]+)?[ \t\n]*=>|["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*[ \t\n]*=>))|"
            # GENERATOR METHOD FIX (epic #813/#814): class/object-literal generator
            # methods (`*foo() {}`, `async *foo() {}`, `static *foo() {}`) were
            # completely invisible -- this branch had no allowance for the leading
            # `*` that ES6 generator method shorthand uses (unlike the plain
            # `function*` declaration branch above, which already had `\*?`).
            # Deliberately NO whitespace tolerance between `*` and the name: a real
            # generator method always hugs the star to the name with zero space
            # (every real formatter), and allowing whitespace there let a JSDoc
            # comment continuation line (`* A (storage) buffer...` -- the `*` is the
            # comment marker, "A" is prose) false-positive-match as a generator
            # method named "A" -- caught empirically via crucible_check.py against
            # real corpus code (threejs), not by any test case alone.
            # #1221: the trailing lookahead used to be just `(?=\s*\()`
            # -- proof a `(` follows, nothing more -- so any bare call
            # statement starting a line (`next();`) false-positive-
            # matched as a method definition, the exact defect class
            # this file's own `args` regex already named and fixed for
            # this identical branch shape ("Invocation Shield",
            # `(?=[ \t\n]*\{)`). Mirrored here: now requires the
            # (non-nested, same bound as `args`) parameter list to
            # actually close and be followed by a real body opener.
            # `(?:=>[ \t\n]*)?` before the `{` is NOT real JS method
            # syntax (methods never have `=>` between params and body)
            # -- it exists solely to keep matching the ALREADY-
            # documented, deliberately-NOT-fixed harder ambiguity
            # (`describe('x', () => {`-shaped call-with-inline-callback
            # statements, see the known_limitation test right below)
            # working the same as before; only a bare statement with
            # neither `{` nor `=>` anywhere (e.g. `next();`) is newly
            # rejected.
            # #2539: `with` added to the exclusion -- `with (shape) {` (sloppy-mode
            # statement) has the exact `keyword (...) {` shape this branch matches,
            # so it was counted as a method named `with`. `do` can't be caught the
            # same way (`do {` has no parens), so it needs no entry.
            r"^[ \t]*(?:static[ \t\n]+)?(?:async[ \t\n]+)?(?:get\s+|set\s+)?\*?(?!(?:if|for|while|switch|catch|return|throw|new|typeof|function|with)\b)#?["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*(?=[ \t\n]*\([^)(]*\)[ \t\n]*(?::[^{=;]+)?[ \t\n]*(?:=>[ \t\n]*)?\{)"
            r")",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t\n]+){0,5}(?:export[ \t]+)?(?:default[ \t]+)?class\s+(["
            + ID_START
            + r"$]["
            + ID_CONTINUE
            + r"$]*)(?:\s+extends\s+([a-zA-Z_$][\w$.]*))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards, validation)
        # #9849: `finally` is cleanup's (owner ruling). #9846: `assert(` is a runtime guard. #9847: the process-level failure handlers.
        # #9834: `try(x) {` / `assert(c) {` is a method declaration.
        # #9930: `try` / `catch` are the guarded region's KEYWORDS: `try {`, `catch (e) {` / `catch {`, and the promise
        # handler `.catch(`; a property, key or identifier spelled `try` is none of them. #9859: a type or equality test
        # (`typeof`, `instanceof`, `===`, `!==`) is a plain test, not handling a failure. #9932: `?.` is optional chaining
        # unless a digit follows (`x ?.5 : 1` is a ternary). Owner ruling 2026-12-02 (Q9, Q14): `Object.freeze` is
        # immutability_locks' alone; `assert(...)` is the runtime guard (safety), `assert.x(...)` the framework's (test).
        # The validators are the complete `Number.is*` set plus `Array.isArray` and `Object.hasOwn`.
        "safety": re.compile(
            r"(?<![.$\w])try(?=[ \t\n]*\{)|(?<![.$\w])catch(?=[ \t\n]*(?:\([^()]*\)[ \t\n]*)?\{)|\.catch[ \t\n]*\("
            r"|\b(?:Array\.isArray|Number\.(?:isFinite|isNaN|isInteger|isSafeInteger)|Object\.hasOwn)\b|\?\?|\?\.(?!\d)"
            r"|\bassert[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\bprocess\.(?:on|once)\([ \t]*['\"](?:uncaughtException(?:Monitor)?|unhandledRejection)['\"]"
            # #12186: the global non-finite checks (`Number.is*` is above), not a method or function declaration of the name
            r"|(?<![.$\w])is(?:NaN|Finite)\(" + _JS_NOT_DECL + _JS_SAFETY_SHARED
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Escape hatches: `with`, `void`, the lint / type-checker suppressions, a swallowed error. Equality (`==`, `!=`)
        # is an operator the language checks nothing about, so it is not a site (owner ruling 2026-12-02, Q19).
        # #9851: an empty `catch` body (comments are already blanked, so a comment-only body is empty too) and a no-op
        # `.catch(() => {})` swallow the error. #9850: the comment pragmas are counted from the raw text (`raw_directive_rules`).
        # #3641: possessive blank and name runs in the empty-catch arms (the next token is never a blank): linear, same
        # matches
        "safety_bypasses": re.compile(
            # #9930: `with` is the statement (`with (obj) {`) and `void` the operator, not a property of that name. Owner
            # ruling 2026-12-02 (Q19, Q20): loose equality (`==`, `!=`) and `rejectUnauthorized: false` are not bypasses.
            r"(?<![.$])\bwith(?=[ \t]*\()|(?<![.$])\bvoid\b|eslint-disable|@ts-nocheck"
            r"|\bcatch\b[ \t\n]*+(?:\([^()]*\))?[ \t\n]*+\{[ \t\n]*+\}"
            r"|\.catch\([ \t\n]*+(?:async[ \t\n]++)?(?:function[ \t\n]*+\*?[ \t\n]*+[\w$]*+[ \t\n]*+\([^()]*\)|\([^()]*\)[ \t\n]*+=>|[\w$]++[ \t\n]*+=>)[ \t\n]*+\{[ \t\n]*+\}[ \t\n]*+\)"
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Catastrophic vulnerabilities. EXCLUDES console.log (print_hits) and TODO (debt).
        # #2878 contract C2: innerHTML/outerHTML count as the assignment sink, not a read or a
        # method named innerHTML; `debugger` is the statement, not `'./debugger'`; C5 alert is output.
        # #12170: see `_JS_RISK`.
        "high_risk_execution": re.compile(
            _JS_RISK,
            re.M,
        ),
        # 9. io (I/O & Network Boundaries)
        "io": re.compile(
            # #2841 contract C1: fetch/axios/fs fire bare (facility names, no
            # measured collision); http/https only in operative form -- bare https matched string URLs.
            # database/sql dropped: everyday words, nothing plants them. Owner rulings 2026-12-02: `path.*` is string
            # arithmetic on a file name, not data movement (Q8), and `require('http')` is the import's hit (C2), not io (Q17).
            # C1: the facility names fire bare (`const web = fetch`). #9930: as the name of a facility, not as a PROPERTY of
            # another object: `o.fetch = null`, `this.fs`, `api.fetch(id)` name a member, not the facility (`window.fetch` /
            # `globalThis.fetch` / `self.fetch` are the facility reached through its global object and stay).
            # #12184: not the import's own words (C2): `require("node:fs")`, `from 'fs'`, `import fs`, `const fs = require(..)`.
            r"(?<![.$'\"])(?<!node:)(?<!import )(?<!\* as )\b(?!fs\.writeSync"
            + _JS_CONSOLE_FD
            + r")(?:fetch|axios|fs)\b(?![ \t]*(?:=[ \t]*(?:await[ \t]+)?(?:require|import)\b|from\b))"
            r"|\b(?:window|globalThis|self)\.fetch\b"
            # #12184: an fs function imported by name is called bare; a declaration or a method shorthand is not a call.
            r"|(?<![.$\w])(?<!function )(?:(?:readFile|writeFile|appendFile|readdir|readlink|copyFile)(?:Sync)?"
            r"|createReadStream|createWriteStream|(?:mkdir|unlink|stat|lstat|exists|rename|open|read|write)Sync)"
            r"[ \t]*\((?![^()\n]{0,200}\)[ \t]*\{)"
            # Node's socket, datagram and DNS openers, and a server-sent event stream.
            r"|\b(?:net|tls)\.(?:connect|createConnection|createServer)\b|\bdgram\.createSocket\b"
            r"|\bdns\.(?:promises\.)?(?:lookup|reverse|resolve\w{0,8})[ \t]*\(|\bnew[ \t]+EventSource\b"
            r"|\b(?:localStorage|sessionStorage|indexedDB|document\.cookie|XMLHttpRequest|child_process)\b"
            # #9837: a WebSocket connection and the beacon API are network I/O
            r"|\bnew\s+WebSocket\b|\bsendBeacon\s*\("
            r"|\bhttps?\.(?:get|request|createServer|Agent|globalAgent)\b"
        ),
        # 10. api (Public / Exported Surface)
        # Exposure surface. Explicit exports + implicit architectural defaults.
        "api": re.compile(
            r"\b(export|module\.exports|exports\.)\b|@(Controller|Resolver|Get|Post|Put|Delete)\b"
            # #4108 probe: an Express/Koa/Fastify route registration declares an endpoint without `export`.
            r"|\b(?:app|router|server|api|fastify)\.(?:get|post|put|patch|delete|all)[ \t]*\([ \t]*[`'\"/]"
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const (Immutability).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `let`/`var`/`const` declare (corollary 1) and a bare `this.` is mostly a read
            # (corollary 3): the write is `x = v`, `this.x = v`, `x++`, or an in-place
            # mutator on a receiver. `=` directly followed by `{`/quote is a JSX attribute
            # (`bar={x}`), not a statement.
            # #9935: a `{` that opens a destructuring PATTERN (after `const`/`let`/`var`, `(`, `,` or `=`; a `:` is left out because `case 1: {` opens a block) is not a block,
            # so a default inside it (`const { depth = 1 } = o`, `function f({ a = 1 })`) declares, it does not write.
            # #11125: statement starts also cover `else x =`, `case A: x =`, `for (i =`, `!(x =` and the
            # comma after `i++,`. The lvalue may be headed by a cast or a call: `(x as T).y =`, `get(k).y =`.
            # Each keyword branch leads with its literal (`else(?<=\belse)`, not `\belse`) so the regex engine
            # skips it on the first character: with `\b` first this rule pushed checker.ts past CI's 60 s fuse.
            r"(?:(?:^|[;})]|(?<![=,(])(?<![=,(][ \t])(?<!\bconst)(?<!\bconst[ \t])(?<!\blet)(?<!\blet[ \t])(?<!\bvar)(?<!\bvar[ \t])\{)|else(?<=\belse)(?=[ \t])|default:(?<=\bdefault:)|case(?<=\bcase)[ \t][^\n:?]{1,80}:|for(?<=\bfor)[ \t]?\(|!\("
            r"|,(?<=\+\+,)|,(?<=--,))[ \t]*"
            + _LVALUE
            + r"[ \t]*(?:[-+*/%&|^]|\*\*|<<|>>>?|&&|\|\||\?\?)?=(?![=>{\"'`])(?![^\n(]{0,300},[ \t]*$)"
            r"|[\w)\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[A-Za-z_$(]"
            # #11125: writes in expression position. A spaced compound assignment is never a declaration
            # or a default (the space keeps regex literals `/[^=]+=/` out); a plain `=` counts after
            # `return`, `=>` (not a function type's default), `|| (` / `&& (` / `?? (` and `if (` / `while (`.
            r"|(?<=[\w$)\]][ \t])(?:\*\*|<<|>>>?|&&|\|\||\?\?|[-+*/%&|^])=(?!=)"
            r"|(?:\breturn[ \t]|=>(?![ \t]*(?:void|boolean|string|number|any|unknown|never|object)\b)(?=[ \t]*[a-z_$])"
            r"|(?:\|\||&&|\?\?)[ \t]*\(|\b(?:if|while)[ \t]*\((?:[ \t]*\()?)"
            r"[ \t]*[" + ID_START + r"$][" + ID_CONTINUE + r"$]*"
            r"(?:\??\.[" + ID_START + r"$][" + ID_CONTINUE + r"$]*|\[[^\]\n]{0,80}\])*"
            r"[ \t]*=(?![=>])"
            # #11125: the second write of a chain (`a = b = c`): a target between two `=`.
            r"|(?<==[ \t])(?<![=!<>]=[ \t])" + _LVALUE + r"[ \t]*=(?![=>])"
            # `delete obj.k` / `delete obj[k]` / `delete (x as any).k`
            r"|delete(?<=\bdelete)[ \t]+(?:\([^()\n]{1,120}\)|" + _NAME + r")(?=!?(?:\??\.|\[))"
            # #9843: a destructuring swap `[a, b] = [b, a]` writes both names
            r"|(?:^|[;{})])[ \t]*\[[^\]\n]{0,80}\][ \t]*=(?![=>])"
            r"|\bsetState[ \t]*\("
            # Owner ruling 2026-12-02 (Q4): removing an entry from a live container is a write (`.delete(`), and the DOM
            # Node child-list mutators are the same kind (`removeChild`, `replaceChild`, `appendChild`, `insertBefore`).
            r"|\.(?:push|pop|shift|unshift|splice|sort|reverse|fill|copyWithin|set|delete|add|clear"
            r"|removeChild|replaceChild|appendChild|insertBefore)[ \t]*\(",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement(
                "function|class|return|var|const|let|import", block=False, paren_keywords="if|for|while"
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/**` and the JSDoc tags (`@param`, `@return`, ...)
        # were independent alternatives, so one JSDoc block counted doc
        # proportional to its tag density. Block form first (bounded
        # 0,15000 chars non-greedy span, the #2658 shape); bare tags stay
        # last so a tag outside any doc block still counts. No corpus
        # movement -- the rosetta corpus only plants one of {marker, tag}
        # for this language.
        # Banner guard: `/****` (2+ extra stars) and one-line `/*** title ***/` boxes are not
        # doc blocks, but a `/***` + newline docblock (Magento style) is. `(?<!/)///(?!/)`
        # likewise drops `////` dividers. Same guard as c/cpp.
        # #9858: a line comment's text (`// @param x`, `// see the /** x */ block`) is not a doc comment: the match
        # must sit on a line that does not open with `//` (the comment stream keeps one comment per line, delimiters
        # included). The lazy prefix consumes the line up to the doc; `anchor` is where the doc itself starts, for the
        # #9857 literal filter (`outside_literals_anchor`).
        "doc": re.compile(
            r"(?m:^(?![ \t]*//)[^\n]*?)(?P<anchor>/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/"
            r"|@param|@return|@throws|@deprecated|@typedef|@type|@template)"
        ),
        # 14. test (Testing & Assertions)
        # (?<!\.) on the it|test alternation: TypeScript's near-identical rule
        # already carries this guard so `myRegex.test('x')` (a regex method
        # call) isn't miscounted as a test-framework call -- JavaScript's own
        # rule never got the same fix despite the identical ambiguity.
        # #2853 contract C3/C1: the bare menu `describe|expect|assert` fired on
        # comment/string prose (`methodName === 'assert'`, `/* assert */`). Anchor
        # the everyday words to their call form (`describe(`, `expect(`), keep the
        # unambiguous framework names bare, and reduce bare `assert` to the chai
        # matcher chain `assert.<x>` -- Node/`console.assert` runtime guards are
        # safety's (C1). The `(?<!\.)\b(?:it|test)\s*\(` half is already
        # contract-shaped. (`\bcy\.` anchored so it can't match `transparency.`.)
        "test": re.compile(
            # #9936: a declaration is `describe` / `it` / `test` (and Jasmine's `xdescribe` / `xit` / `xtest`) with any of the runners'
            # modifiers chained (`.only` `.skip` `.todo` `.each` `.concurrent` `.sequential` `.shuffle` `.failing` `.fails`
            # `.runIf(c)` `.skipIf(c)` `.todoIf(c)`, in jest, mocha, vitest and node:test), opened by `(` or by the
            # tagged-template table of `.each`.
            # #11125: QUnit is a framework name too, and `QUnit.assert.x(` is that one site, not a second `assert.`. A method
            # header spelled like a call (`static test(a) {}`, `async it(cb) {`) declares, and `this.expect(` is a parser's
            # own method. The hooks stay bare: `beforeEach() {` in a module's hooks object is a fixture declaration.
            # #12198: `jest` / `vi` named, but not for a runner control (`jest.setTimeout(`, owner ruling 2026-12-28); a member
            # call takes the rest of its statement, so `jest.fn().mockReturnValue(1)` is one site (C2)
            r"\b(?:jest\b(?!\."
            + _JS_RUNNER_CONTROL
            + r")"
            + _JS_CHAIN_REST
            + r"|(?:mocha|vitest|QUnit|beforeEach|afterEach|beforeAll|afterAll)\b)|\bcy\."
            r"|(?<![.\w$])vi(?=\.[\w$])(?!\."
            + _JS_RUNNER_CONTROL
            + r")"
            + _JS_CHAIN_REST
            + r"|"
            + _JS_TEST_DOUBLES
            + r""
            r"|(?<![.\w$])"
            + _JS_NOT_MEMBER
            + r"(?:x?describe|x?it|x?test)(?:\.(?:only|skip|todo|each|concurrent|sequential|shuffle|failing|fails"
            r"|(?:runIf|skipIf|todoIf)\([^()\n]*\)))*[ \t]*(?:`|\(" + _JS_NOT_DECL + r")"
            r"|(?<!\bthis\.)" + _JS_NOT_MEMBER + r"\bexpect\s*\(" + _JS_NOT_DECL + r"|(?<!\bQUnit\.)\bassert\s*\."
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(_JS_CONCURRENCY),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r'<[A-Z]\w+|className=|use(?:State|Effect|Context|Reducer|Ref|Memo|Callback|Transition)|props\.|this\.state|document\.(?:getElementById|querySelector|addEventListener)|["\']use\s+(?:client|server)["\']'
            # #12170: the DOM query and mutation calls the contract names, on any element, and the React and Vue mount and
            # component calls. A tracing span's `setAttribute` is telemetry's; a WebGL geometry's takes a vertex buffer.
            r"|\.(?:querySelector(?:All)?|getElementsBy(?:ClassName|TagName|Name)|appendChild|insertBefore|removeChild"
            r"|replaceChild(?:ren)?|insertAdjacent(?:HTML|Element|Text)|attachShadow|scrollIntoView)[ \t]*\("
            r"|\bdocument\.(?:createElement(?:NS)?|createTextNode|createDocumentFragment)[ \t]*\("
            r"|(?<![sS]pan)(?<!eometry)(?<!eometry\d)\.(?:set|remove|toggle)Attribute(?:NS)?[ \t]*\("
            r"(?![^(),\n]{0,60},[ \t]*(?:new\b|accessor\b|\w{0,40}[aA]ttributes?\b))"
            r"|\.classList\.(?:add|remove|toggle|replace)[ \t]*\(|\.style\.setProperty[ \t]*\("
            r"|\.(?:innerHTML|outerHTML|innerText|textContent|className|style\.\w{1,40})[ \t]*\+?=(?![=>])"
            r"|\bcustomElements\.define[ \t]*\("
            r"|\bReact\.createElement[ \t]*\(|\bReactDOM\.\w{1,40}[ \t]*\(|(?<![\w$.])(?:createRoot|hydrateRoot|createPortal"
            r"|createApp|defineComponent|useLayoutEffect|useImperativeHandle|useInsertionEffect)[ \t]*\("
            r"|\bextends[ \t]+(?:React\.)?(?:Pure)?Component\b|\bextends[ \t]+HTML\w{0,40}Element\b"
            # jQuery's query of the document: `$(".row")`, `$(document)`, `$(this)`
            r"|(?<![\w$.])(?:\$|jQuery)\([ \t]*(?:['\"`][ \t]*[.#\w<:\[*]|(?:document|window|this)[ \t]*\))"
        ),
        # 17. closures (Closures / Anonymous Functions)
        # #8868: anonymous callables only -- every value arrow (single-parameter and expression-bodied too) and
        # `function (` / `function* (`, wherever the expression sits: an argument, a `return`, an IIFE, or bound to a
        # variable, property or key (`const gen = function* () {}`, `h: function (a) {}`, #9835). A unit's slice starts
        # at its own name, so `name = function (` / `name: function (` is the unit's OWN header, not a closure inside
        # itself: `_unit_header_hits` drops that one hit from the unit's own count (jquery `ajaxSetup: function(` scored
        # 0.31 precision when it was counted there); the file-level count and an enclosing unit's count keep it.
        "closures": re.compile(
            r"(?:\((?:[^()]|\([^()]*\))*\)|(?<![\w$.)])[\w$]+)[ \t]*=>"
            r"|\bfunction\s*\*?\s*\("
        ),
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # #2858 contract corollary 3: `self` and `global` are everyday
            # identifiers (`const self = this`, assemblyscript's `let global =
            # <Global>element` -- every crucible hit); the unambiguous handle is
            # `globalThis.`.
            r"\b(?:window|document|navigator|globalThis)\.(?=[\w$])|\bprocess\.env\b|\bimport\.meta\.env\b"
        ),
        # 19. decorators (Decorators / Annotations)
        "decorators": re.compile(r"@\w+"),
        # 20. generics (Generics / Type Parameters)
        # Simulated/JSDoc generics in JS.
        "generics": re.compile(r"@template\s+\w+|/\*\*\s*@type\s*(?:\{|<\w+)"),
        # 21. comprehensions (Iterators / Comprehensions)
        "comprehensions": re.compile(
            r"\.(?:map|filter|reduce|flatMap|some|every|find|forEach|groupBy)\s*\("
            # #12170: their right-hand and index siblings, and `Array.from` with a mapping function
            r"|\.(?:reduceRight|findLast|findIndex|findLastIndex)\s*\("
            r"|\bArray\.from\s*\((?:[^()\n;]|\([^()\n]{0,80}\)){1,160}?,\s*(?:function\b|(?:async[ \t]+)?(?:\([^()\n]{0,80}\)|\w{1,40})\s*=>)"
        ),
        # #9453: the library name needs a left boundary (`my_numpy`, `./my-numpy` are not the library) and the
        # match stays inside one statement (`const from = 1; const c = cv2;` is not an import).
        # #12195 (owner rulings 2026-12-28): the `Math` object (not its utilities abs, round, min, max, floor, ceil, trunc),
        # the floating typed arrays, WebGL / WebGPU, and two dominant libraries: three.js (3D, linear algebra) and d3 plus
        # Chart.js (plotting), called or imported. Plotly is neither.
        "scientific": re.compile(
            r"\b(?:import|require|from)\b[^;\n]*?(?<![\w-])" + r"(?:numpy|pandas|scipy|matplotlib|opencv|cv2)\b"
            r"|" + JS_MATH_CALL + r"|(?<![\w.$])Float(?:16|32|64)Array\b"
            r"|\bgetContext[ \t]*\([ \t]*[\"'`](?:webgl2?|experimental-webgl|webgpu)[\"'`]|\bnavigator\.gpu\b"
            r"|(?<![\w.$])(?:THREE\.[A-Z]|d3\.[a-z])|\bnew[ \t]+Chart[ \t]*\("
            r"|\b(?:from|import|require)[ \t]*(?:\([ \t]*)?['\"`](?:three|d3(?:-[\w-]{1,30})?|chart\.js)(?=['\"`/])"
        ),
        # hardware_bridge / cryptography (#4238): anchored on the package specifier, see
        # _shared_patterns.py. #2898 removed webgl (a renderer, not a peripheral).
        "hardware_bridge": JS_HARDWARE_BRIDGE,
        "cryptography": JS_CRYPTOGRAPHY,
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # #12170: see `_JS_REFLECTION`.
        "reflection_metaprogramming": re.compile(_JS_REFLECTION),
        # --- AI & LLM SDK SENSORS (GLOBAL_, see #322) ---
        "llm_api": JS_LLM_API,
        "llm_orchestrator": JS_LLM_ORCHESTRATOR,
        "llm_vector_store": JS_LLM_VECTOR_STORE,
        "ml_traditional": None,  # stated absence: no js/ts scikit-learn (#4251)
        "dl_frameworks": JS_DL_FRAMEWORKS,
        # 24. import (Dependency Inclusions)
        "import": re.compile(
            # #2875: the lazy scan to `from` is bounded -- unbounded it is quadratic on a
            # `from`-less payload (the contract module's detonation); no crucible change.
            # #3641: a side-effect `import "x";` is a statement of its own. Its alternative
            # is first, and the scan to `from` stops before one, so neither swallows the other.
            r"(?<![^\n;{}])[ \t]*import\b[ \t\n]{0,200}['\"][^'\"\s]+['\"]"
            r"|\b(?:import|export)\b(?:(?!\n[ \t]{0,200}import[ \t]{0,200}['\"])[^;]){0,2000}?\bfrom\b"
            r"|\brequire\s*\(|\bimport\s*\(",
            re.M,
        ),
        "_dependency_capture": re.compile(
            # =====================================================================
            # [ FUTURE LLM CONTEXT: THE DYNAMIC EXECUTION SHIFT (JAVASCRIPT) ]
            # PURPOSE: Extracts external dependencies for the Network Graph and Import Policy Gate.
            #
            # HISTORICAL BUG: Originally, the `import` regex was anchored to the start of the
            # line `^[ \t]*`. While this perfectly prevented the engine from hallucinating
            # commented-out imports, it completely blinded the import policy gate to dynamic/inline execution.
            # If an attacker tucked an import inside a function (e.g., `const payload = require('malware')`
            # or `await import('trojan')`), it bypassed the sensors entirely.
            #
            # THE FIX: The `^` anchor has been stripped across both the counter and the capture regex.
            # We now rely on the `\b` word boundary to find the keywords anywhere in the file.
            # (Note: The engine's optical comment-stripper runs BEFORE this regex, naturally preventing
            # the commented-out hallucination issue without needing strict line anchors).
            #
            # [ THE VERTICAL DESTRUCTURING SHIELD ]
            # We enforce `[ \t\n]*` near the `from` and inside the `require()` parentheses to safely
            # leap across vertical multi-line destructured imports (e.g., `import \n { \n Component \n } \n from`).
            #
            # #3641: STATIC SPELLINGS. (1) side-effect `import "x"`: read only at a statement
            # position (line start, or after `;` `{` `}`). The scan to `from` neither starts on
            # one nor crosses a line that opens one (semicolon-free code lost it). (2) a constant
            # template, `import(`x`)` / `require(`x`)`: no `${`, closed by `)` or `,`.
            # =====================================================================
            r"(?<![\w$#.])(?:import(?!\s{0,200}['\"])|export)\b(?:(?!\n[ \t]{0,200}import[ \t]{0,200}['\"])[^;])*?\bfrom\s*['\"]([^'\"]+)['\"]"
            r"|\b" + _LOADER_CALL + r"\s*\(" + _ARG_GAP + r"\s*['\"]([^'\"]+)['\"]"
            r"|(?<![^\n;{}])[ \t]*import\b[ \t\n]{0,200}['\"]([^'\"\s]+)['\"]"
            r"|\b" + _LOADER_CALL + r"\s{0,200}\(" + _ARG_GAP + r"\s{0,200}`([^`$\s]+)`\s{0,200}[,)]"
            # #10124: the test framework's loaders read a file at run time: `jest.requireActual('./m')`,
            # `jest.requireMock`, `vi.importActual`, `vi.importMock`, `vi.requireActual`. (`jest.mock` only names one.)
            r"|(?<![\w$#.])(?:jest\.(?:requireActual|requireMock)|vi\.(?:importActual|importMock|requireActual))\s{0,200}\("
            + _ARG_GAP
            + r"\s{0,200}['\"]([^'\"]+)['\"]"
            # #10124: a worker is a file load with no import keyword: `new Worker(new URL('./w.js', import.meta.url))`
            # (and SharedWorker), and `importScripts('./w.js')` inside one. A bare specifier is read as written.
            r"|\bnew[ \t\n]+(?:Shared)?Worker[ \t\n]*\([ \t\n]*new[ \t\n]+URL[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*['\"]([^'\"]+)['\"][ \t\n]*,[ \t\n]*import\.meta\.url"
            r"|(?<![\w$#.])(?:(?:self|globalThis)\.)?importScripts[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*((?:'[^'\n]{1,500}'|\"[^\"\n]{1,500}\")(?:[ \t\n]{0,50},[ \t\n]{0,50}(?:'[^'\n]{1,500}'|\"[^\"\n]{1,500}\")){0,50})"
            # #10124: `createRequire(import.meta.url)('./x')`, the immediate call, is a require load.
            r"|(?<![\w$#.])createRequire[ \t\n]*\((?:[^()\n]|\([^()\n]{0,200}\)){0,300}\)[ \t\n]*\("
            + _ARG_GAP
            + r"[ \t\n]*['\"]([^'\"]+)['\"]",
            re.M,
        ),
        "_named_token_capture": re.compile(r"(?:import|export)\s+\{([^}]+)\}", re.M),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 colon-less `Created by` matched prose four times; `owner: x,` object fields are not tags
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14, #713): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, rust, c,
        # cpp, csharp, groovy, shell, and sqlite earlier in this epic.
        # Bounded both quantifiers.
        "spec_exposure": re.compile(r"\[(?:\s*SPEC\s*-\s*\d{1,10}|spec|audit)[^\]]{0,300}\]", re.I),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: the render calls of react-dom/server in call form (an import renders nothing), Next's app-router hooks, Nuxt's data hook,
        # Express's `res.render`, EJS, and a function-level server directive. A directive on a file's first line begins at a string literal,
        # which the stream filter drops; ui_framework reads it (`READS_STRINGS_RULES`).
        "ssr_boundaries": re.compile(
            r"\b(?:getServerSideProps|getStaticProps|getStaticPaths|getInitialProps|generateStaticParams|useAsyncData)\b"
            r"|\b(?:renderTo(?:String|StaticMarkup|NodeStream|PipeableStream|ReadableStream)|hydrateRoot)[ \t]*\("
            r"|\b(?:res|response|reply)\.render[ \t]*\(|\bejs\.render(?:File)?[ \t]*\("
            r"|\{[ \t]{0,20}(?:\n[ \t]{0,80})?['\"]use server['\"]"
        ),
        # 32. events (Event Emitters / Pub-Sub)
        # #9853: BroadcastChannel and postMessage send messages. #9834: `emit(x) {` declares a method.
        "events": re.compile(
            r"\b(?:emit|dispatchEvent|dispatch|publish|postMessage)[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\bnew\s+(?:[\w$]+\.)*(?:EventEmitter|EventTarget|BroadcastChannel|MessageChannel)\b"
            # #12196: broker clients, a diagnostics channel, AMQP topology wiring and a producer's send.
            r"|\bnew\s+(?:[\w$]+\.)*(?:Kafka|PubSub|SQSClient|SNSClient|EventBridgeClient)[ \t]*\("
            r"|\b(?:amqp|amqplib|mqtt|nats)\.connect[ \t]*\(|\b(?:diagnostics_channel|dc)\.channel[ \t]*\("
            r"|\.(?:bindQueue|bindExchange|sendToQueue|emitAsync)[ \t]*\("
            r"|\b\w{0,30}[pP]roducer\w{0,30}\.(?:send|sendBatch)[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            # #10697: an injection annotation, a DI library name, or a call on a container receiver. Bare `resolve` /
            # `register` / `Container` are ordinary words (Promise resolvers, path.resolve, serviceWorker.register).
            r"@\s*Inject(?:able)?\b|\b(?:inversify|tsyringe)\b|\bnew\s+Container\s*\("
            r"|\b\w*[Cc]ontainer\s*\.\s*(?:register|resolve|bind|rebind|load)\w{0,20}\s*\("
        ),
        # 34. macros
        "macros": None,
        # 35. pointers
        "pointers": None,
        # 36. memory_alloc
        # #2898: `new <AnyCapitalized>` counted every object construction (new Error,
        # new Promise). The registry reads memory_alloc as UNMANAGED allocation only
        # (java/kotlin/scala/dart precedent: Arena/memScoped/ffi.Allocator, honest 0s).
        "memory_alloc": re.compile(_JS_MEMORY_ALLOC),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(_JS_TELEMETRY),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #9930: a print is the CALL (`console.log(x)`, `console['error'](x)`, `console.log.apply(console, a)`); a bare
        # reference (`const l = console.log`, `forEach(console.log)`, `fn === console.log`) prints nothing. The methods are
        # the Console API's whole output set: log, info, debug, warn, error, trace, dir, dirxml, table, group,
        # groupCollapsed, count, countReset, time, timeLog, timeEnd. Owner ruling 2026-12-02 (Q7): `process.stdout.write`
        # and `process.stderr.write` are the same console stream.
        "debug_prints": re.compile(_JS_DEBUG_PRINTS),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            _JS_CONVERSION_CALL
            # #12203: value to text, text to a date, pairs to an object, character codes
            + r"|"
            + _JS_CONVERSION_METHOD
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            + r"|"
            + _JS_BYTES_TEXT
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #9834: `abort() {` / `throw(e) {` is a method declaration (a real `throw` never takes `(...) {`).
        # #9930: `throw` is the statement keyword (an operand follows on its line), not a key (`{ throw: 1 }`) or property
        # (`o.throw`); `abort(` is the call, not a method of another object (`controller.abort()`); `process.exit` / `process.abort` end the process.
        "panics_and_aborts": re.compile(
            r"(?<![.$])\bthrow\b(?![ \t]*[:,;)}\].=?])"
            + _NOT_DECL
            + r"|(?<![.$])\babort[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\bprocess\.(?:exit|abort)\b"
            + _NOT_DECL
            # #12185: an assertion library's unconditional fail and Deno's process exit
            + r"|(?<![.$])\b(?:(?:chai\.)?(?:assert(?:\.strict)?|expect)\.fail|Deno\.exit)[ \t]*\("
            # #12185: bare names that count only when imported (detector `imported_ending_call`)
            r"|(?<![.$\w])(?:exit|fail|unreachable)[ \t]*\(" + _NOT_DECL_OPENED
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9841: `delay` counts as a call (`await delay(100)`), not as a name. #9834: `sleep(ms) {` declares a method.
        "thread_sleeps": re.compile(
            r"\b(?:sleep|setTimeout|setInterval|delay|Atomics\.wait(?:Async)?|scheduler\.wait)(?=[ \t]*\("
            + _NOT_DECL_OPENED
            + r")"
            # #12170: a task posted with a delay.
            r"|\bscheduler\.postTask[ \t]*\([^;\n]{0,200}?\bdelay[ \t]*:"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9342: a bitwise operator in operator position (the contract): binary `&` and `|` count, as do their compound forms
        # (`&=` `|=` `^=` `<<=` `>>=`); a regex literal's `^` anchor, `[^x]` class, `[<<]` or `a|b` alternation is not one.
        # An operand is a word, `$`, `)` or `]`. `|` needs a space after it or a digit (`x|0`): `/a|b/` is an alternation.
        "bitwise_ops": re.compile(
            r"(?<!\[)<<|(?<!\[)>>>?"
            r"|(?<=[\w$)\]])[ \t]*\^"
            r"|(?<=[\w$)\]])[ \t]*&(?!&)"
            r"|(?<=[\w$)\]])[ \t]*\|=|(?<=[\w$)\]])[ \t]+\|(?![|=])[ \t]|(?<=[\w$)\]])\|(?=\d)"
            r"|(?<=[\s(=,&|^?:!{};+~-])~"
            # #9831: a `|` or `&` that opens a continuation line is the operator of the line above, when an operand that
            # cannot be a type follows (`(`, a digit, `~`): a Flow union (`| string`, `| ReactNode`) also opens lines
            r"|(?m:^)[ \t]*(?:\|(?![|=])|&(?![&=]))(?=[ \t]*[(\d~])"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(_JS_SYNC_CALLS),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(
            r"\bObject\.(?:freeze|seal)\b"
        ),  # #2772 C1: `const` is the ordinary binding declaration; the runtime lock calls are the sites
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            _JS_RELEASE_CALLS
            + r"|\b(?<!function )(?:dispose|close(?:Sync)?|destroy)\s*\((?!\s*\)\s*(?::|\{))"
            + _JS_NOT_DECL
            +
            # #9844: `finally` is the teardown region (owner ruling). #9845: removing a file or directory releases it
            r"|\b(?:unlink(?:Sync)?|rmdir(?:Sync)?|rmSync)\s*\("
            + _NOT_DECL_OPENED,
            re.M,
        ),  # #2888 C1: bare tokens counted declarations and prose; C5: .delete( is state_mutation\'s (#2765)
        # 47. encapsulation (Private Scope: private/static/_name)
        # JS private fields and keywords. `#` needed its own un-bounded
        # branch: \b#\b can only match when `#` is directly sandwiched
        # between two word characters with no separator (e.g. "x#y"),
        # which never happens in real private-field syntax (`#foo` is
        # always preceded by `{`, whitespace, or `.` -- never a bare word
        # char) -- so the `#` alternative was completely unreachable.
        # #2766: js has no private/protected keywords (the old word list matched
        # prose and, via `#`, C-preprocessor lines inside shader strings). One hit =
        # a #field DECLARATION (assignment, bare field, or method) at class-member
        # position -- not every usage of `this.#x`.
        "encapsulation": re.compile(r"(?:^[ \t]*|[{;,][ \t]*)(?:static[ \t]+)?#[a-zA-Z_$]\w*[ \t]*[=;(]", re.M),
        # 48. listeners (Event Listeners / Observers)
        # #9854: Node's `once` / `addListener` / `prependListener` register too. #9834: `on(x) {` declares a method.
        "listeners": re.compile(
            r"\b(?:on|addEventListener|subscribe|watch|effect)[ \t]*\("
            + _NOT_DECL_OPENED
            + r"|\.(?:once|addListener|prependListener|prependOnceListener)[ \t]*\("
            + _NOT_DECL_OPENED
            + _JS_LISTENERS
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(test\.skip|it\.skip|describe\.skip|xit|xdescribe)\b" + _JS_TEST_SKIPS),
        # --- NEW: ADVANCED ALGORITHMIC SENSORS ---
        # #12170: every generator form: `function* () {` (the old arm wanted a name glued to the `*`), and the method forms `*items() {`,
        # `async *rows() {`, `*[Symbol.iterator]() {`. `scheduler.yield()` is a method that yields the thread.
        "lazy_evaluation": re.compile(
            r"(?<![.\w$])yield\b(?![ \t]*:)|\bfunction[ \t]*\*"
            r"|(?:(?<=[\n{},;])|\bstatic|\basync)[ \t]*\*[ \t]*(?:[#\w$]{1,80}|\[[\w$.]{1,80}\])[ \t]*\([^;{}]{0,200}\)[ \t]*\{"
        ),
        # #4108: tf.js spells its products camelCase (`tf.matMul`, `batchMatMul`, `einsum`, `outerProduct`).
        # #12170: `function dot(a, b) {` and a `cross(v) {` method declare the operation, they do not run it (count contract, corollary 1).
        "vectorized_math": re.compile(
            r"(?<!function )\b(matmul|matMul|batchMatMul|einsum|outerProduct|dot|cross|multiply)\s*\("
            + _NOT_DECL_OPENED
        ),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (JS/TS Specifics) ---
        # auth_middleware (#3004): passport's middleware registration, the express
        # session login/logout and check, JWT/bcrypt credential verification, and
        # NextAuth's server-side session gate. Call-anchored: `isAuthenticated` as
        # a variable or a function definition never counts.
        "auth_middleware": re.compile(
            r"\b(?:passport\.(?:authenticate|authorize|initialize|session)|jwt\.verify|jwtVerify|expressjwt|argon2\.verify"
            r"|bcrypt\.compare(?:Sync)?|getServerSession|verifyIdToken)\("
            r"|\breq\.(?:isAuthenticated|log(?:in|out))\("
            # #12170: the browser's credential and permission APIs, node's privilege switches, and a GRANT / REVOKE statement run from code.
            r"|\bnavigator\.(?:credentials\.(?:get|create|store|preventSilentAccess)|permissions\.(?:query|request))\("
            r"|\bprocess\.(?:sete?[ug]id|setgroups|initgroups|geteuid)\("
            r"|\b(?:query|execute|raw)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        "serialization_parsing": re.compile(_JS_SERIALIZATION),
        # regex_execution (#8868): a regex constructor, the string/regex method calls (`.exec(` outside
        # child_process, `.test(`, matchAll, replaceAll), or a regex literal in operand position (after an
        # opener, `=`, `:`, `!`, `&`, `|`, `?` or `return`), never a division or a `//` comment.
        "regex_execution": re.compile(
            # #9839: `RegExp(p)` without `new` constructs the same regex. #9838 / #9915: a tested literal is one site.
            # `.test(` / `.exec(` count wherever the literal sits (line start, `=>`, `)`, `yield`: positions the literal
            # arm does not accept), so the literal arm skips a literal they follow. #9840: `.match(` / `.search(` do not count on a
            # route-table or search-index receiver (`router.match(path)`, `index.search(q)`).
            r"\bnew\s+RegExp\b|(?<![\w$.])RegExp[ \t]*\("
            r"|(?<!child_process)\.(?:exec|test)\s*\("
            r"|" + _NOT_AFTER_LITERAL + r"\.matchAll\s*\("
            # #9933: `.replace` / `.replaceAll` / `.split` take a regex only when the pattern is not a string or template
            # literal (`s.split(',')` evaluates none); `.match` / `.search` convert a string to a RegExp, so they stay
            r"|" + _NOT_AFTER_LITERAL + r"\.(?:replace|replaceAll|split)\s*\((?![ \t\n]*['\"`])"
            r"|" + _NOT_AFTER_LITERAL + _NOT_LOOKUP_RECEIVER + r"\.(?:match|search)[ \t]*\("
            r"|(?:[(,=:!&|?\[{]|\breturn)[ \t]*/(?![/*])"
            r"(?:[^/\n\\\[]|\\.|\[(?:[^\]\n\\]|\\.)*\])+/[dgimsuvy]*(?!\s*\.(?:exec|test)\s*\()(?=[ \t]*(?:[.),;\]}]|$))",
            re.MULTILINE,
        ),
        "time_date_logic": re.compile(
            # #8868: timers are thread_sleeps' timed waits, not clock values. #9842: Date.parse / Date.UTC, the formatters and the
            # time-zone reads are date logic too.
            # Owner rulings 2026-12-02: a calendar getter (`getFullYear`, `getMonth`, `getTime`) reads a value already held
            # and is not a site (Q5); `process.hrtime` is a clock read (Q11).
            r"\b(Date\.(?:now|parse|UTC)|new\s+Date|performance\.now|process\.hrtime)\b"
            r"|\.(?:toISOString|toLocale(?:Date|Time)String|toUTCString|toDateString|toTimeString|toGMTString|getTimezoneOffset)\s*\("
            r"|\bIntl\.DateTimeFormat\b"
        ),
        # #12170: see `_JS_IPC`.
        "ipc_rpc_bridges": re.compile(_JS_IPC),
        # system_config_mutation (#3084): contract-level absence. runtime/app
        # layer; host configuration is reachable only through child_process
        # command text (high_risk_execution's exec boundary).
        "system_config_mutation": None,
        # --- PHASE 4: APPSEC & AI SENSORS (security-sensitive call patterns and AI-agent signals) ---
        "rce_funnel": re.compile(
            # #12170: every spawn of child_process, called through the module (or its usual short names) or by its imported
            # name, plus execa and node-pty. The interpreter is the command's first word, with or without a path; a bare
            # `x.exec(` is a regular expression's.
            r"(?:(?<![\w$])(?:child_process|childProcess|cp)\.(?:spawn|exec|execFile)(?:Sync)?|(?<![\w$])(?:pty|nodePty)\.spawn"
            r"|(?<![\w$.])(?<!function )(?:spawn|exec|execFile)(?:Sync)?|(?<![\w$.])execa(?:Sync|Command|CommandSync)?)"
            r"\s*\(\s*['\"`](?:/(?:usr/)?(?:local/)?bin/(?:env )?)?"
            r"(?:python\d*(?:\.\d+)*|bash|zsh|sh|bun|node|deno|powershell|pwsh|cmd|perl|ruby)(?:\.exe)?(?![\w./-])"
        ),
        "exfiltration_camouflage": re.compile(
            # #12170: a beacon and axios's config call are sends too. A GET is not (Req D): `XMLHttpRequest.open` and
            # `http.request` read as one unless the method says otherwise.
            r"\b(?:fetch|axios(?:\.(?:post|put|patch|request))?|https?\.request|navigator\.sendBeacon)"
            + _EXFIL_ARGS
            + _EXFIL_NAME
            + r"|\.open\s*\(\s*['\"`](?:POST|PUT|PATCH)['\"`](?:[^()]|\([^()]{0,300}\)){0,300}"
            + _EXFIL_NAME,
            re.I,
        ),
        # #3171 (see c.py): every arm of state_mutation needs `=`, `++`/`--` or a
        # mutator call on the match's own line (call arms bind `[ \t]*\(`, not
        # `\s*\(`, so the rule is provably line-local); eligibility is re-proven at
        # cache build, a later edit that breaks it demotes the rule, never miscounts.
        "_line_gates": ("state_mutation",),
        # #9890: an unnamed callable (`xs.map((a, b) => ..)`, `x => ..`, `on("e", function (e) {})`) is no unit, so its
        # parameters are in no `functions[].args`; detector.py lists each as `anonymous_literals`. Three forms, one
        # group each: an anonymous `function` / `function*`, a parenthesised arrow, a bare-name arrow. The lookbehinds
        # drop `.function(` and start a bare name only at its first character (linear on a long identifier).
        "_anonymous_literals": {
            "pattern": re.compile(
                r"(?<![" + ID_CONTINUE + r"$.])function(?![" + ID_CONTINUE + r"$])[ \t\n]*(?:\*[ \t\n]*)?"
                r"\(" + _PARAMS + r"\)(?=[ \t\n]*\{)"
                r"|\(" + _PARAMS + r"\)(?=[ \t]*=>)"
                r"|(?<![" + ID_CONTINUE + r"$.])([" + ID_START + r"$][" + ID_CONTINUE + r"$]{0,100})(?=[ \t]*=>)"
            ),
            "reject_before": None,
        },
        # #9835: the unit's own `name = function` / `name: function` header (see `closures`): the unit's text opens with an
        # anonymous function expression (the `closures` hit the unit does not count).
        "_unit_header_hits": {
            # #3641: possessive leading blanks (the next token is never a blank): linear, same matches
            "closures": re.compile(
                r"[ \t\n]*+(?:async[ \t]+)?(?:\[[^\]\n]+\]|[" + ID_START + r"$][" + ID_CONTINUE + r"$]*"
                r"(?:\.[" + ID_START + r"$][" + ID_CONTINUE + r"$]*)*(?:\[[^\]\n]+\])?)"
                r"[ \t\n]*[=:][ \t\n]*(?:async[ \t\n]+)?(?=function\s*\*?\s*\()"
            )
        },
    },
}
