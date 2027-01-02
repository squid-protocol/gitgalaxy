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
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

from .._shared_patterns import (
    BLOCK_SYNTAX_TYPE_NAME,
    C_FAMILY_FRAGILE_DEBT,
    C_MACRO_FUNC_START_SOURCE,
    CALLS_OUT_C_STYLE,
    COMMENTED_STATEMENT_C_FAMILY,
    GLOBAL_PLANNED_DEBT,
    bare_math_call,
    commented_keyword_statement,
)
from .._tree_and_bytes import SETID_CALL

# scientific (#12195, owner rulings 2026-12-28): the libm functions that are power, root, exponential, logarithm,
# trigonometric, hyperbolic or special functions, with their float / long double and complex spellings, the floating-point
# classification macros and the C library's random generator. Not the utilities (fabs, floor, ceil, round, trunc, fmin,
# fmax) and not the representation helpers (frexp, ldexp, modf, copysign). Shared with cpp and swift.
_C_MATH_FUNCS = (
    r"c?(?:sqrt|cbrt|pow|exp|exp2|expm1|log|log2|log10|log1p|sin|cos|tan|asin|acos|atan|atan2|sinh|cosh|tanh|asinh|acosh"
    r"|atanh|hypot|erf|erfc|tgamma|lgamma|fmod|remainder|fma)[fl]?|c(?:abs|arg|real|imag|proj)[fl]?|conj[fl]?"
    r"|isnan|isinf|isfinite|isnormal|signbit|s?rand|drand48"
)

# up to three GNU attributes between a `struct` / `union` / `enum` keyword and its tag (`struct __attribute__((packed)) hdr {`)
# #12193: the console descriptors, and the writers that are io unless addressed to stdout / stderr.
_C_CONSOLE_FD = r"[ \t]*\([ \t]*(?:[12]|STD(?:OUT|ERR)_FILENO)[ \t]*,"
_C_TO_STD = r"[ \t]*\([^;\n]{0,160}?,[ \t]*std(?:out|err)[ \t]*\)"
_C_NOT_CONSOLE = r"(?!(?:fwrite|fputs|fputc)" + _C_TO_STD + r"|write" + _C_CONSOLE_FD + r")"
# #12184: calls that move data through a file, descriptor, socket or database client, shared with C++. Call form only:
# member calls and longer names stay out. The printf family and `putc` count only when the target is not the console
# (that write is debug_prints'). `remove(` is deferred to cleanup; `connect` / `accept` are ordinary identifiers (C1).
_C_IO_CALLS = (
    r"(?<![.>\w])(?!putc"
    + _C_TO_STD
    + r")(?:(?:fprintf|fprintf_s|vfprintf|fwprintf|vfwprintf)(?![ \t]{0,4}\([ \t]{0,4}(?:std(?:out|err)|err(?:stream|file|fp|out)?)\b)"
    + r"|(?:dprintf|vdprintf)(?!"
    + _C_CONSOLE_FD
    + r")"
    + r"|freopen|fdopen|getc|putc|getchar|fgetws|scanf|vscanf|vfscanf|fread_unlocked|fwrite_unlocked|getc_unlocked"
    + r"|openat|creat|unlink|unlinkat|mkdir|mkdirat|rmdir|opendir|readdir|truncate|ftruncate|lstat|fstat|fsync"
    + r"|fdatasync|readv|writev|preadv|pwritev|sendfile|splice|shm_open|msgsnd|msgrcv|mq_send|mq_receive|getaddrinfo"
    + r"|curl_easy_perform|curl_easy_send|curl_easy_recv|curl_multi_perform|SSL_read|SSL_write|SSL_connect|SSL_accept"
    + r"|BIO_read|BIO_write|sqlite3_exec|sqlite3_step|PQconnectdb|PQexec|PQexecParams|PQexecPrepared"
    + r"|mysql_real_connect|mysql_query|mysql_real_query|redisCommand)[ \t]{0,4}\("
)
# #9334 / #12193: text for a developer on the console. The first group always writes to stdout / stderr / the debug
# log; a stream- or descriptor-addressed writer counts only when it names the console. A call, not a bare name.
_C_DEBUG_PRINTS = (
    r"\b(?:printf|printf_s|vprintf|wprintf|vwprintf|puts|puts_unlocked|putchar|putchar_unlocked|putwchar"
    r"|perror|psignal|herror|printk|OutputDebugString[AW]?)(?=[ \t]*\()"
    r"|\b(?:fprintf|fprintf_s|vfprintf|fwprintf|vfwprintf)[ \t]*\([ \t]*std(?:out|err)\b"
    r"|\b(?:fputs|fputs_unlocked|fputc|fputc_unlocked|putc|putc_unlocked|fputws|fputwc|fwrite|fwrite_unlocked)"
    + _C_TO_STD
    + r"|\bdprintf"
    + _C_CONSOLE_FD
    + r"|(?<!\w::)(?<![.>\w])write"
    + _C_CONSOLE_FD
)
# #12170 ui_framework: the Win32 calls that build, find or change a window (cpp.py reads the same list).
_WIN32_UI_CALLS = (
    r"\b(?:CreateWindow(?:Ex)?[AW]?|MessageBox(?:Ex)?[AW]?|SetWindowText[AW]?|SetDlgItemText[AW]?|DialogBox(?:Param)?[AW]?"
    r"|CreateDialog(?:Param)?[AW]?|InvalidateRect|RedrawWindow|ShowWindow|UpdateWindow|SetWindowPos|MoveWindow"
    r"|DestroyWindow|GetDlgItem|BeginPaint|EndPaint|FindWindow(?:Ex)?[AW]?|TrackPopupMenu(?:Ex)?|AppendMenu[AW]?)"
)
# #12170 regex_execution: GNU regex, PCRE / PCRE2 and GLib, at the compile, match, substitute and split calls. Shared with cpp.
_C_REGEX_CALLS = (
    r"(?<![\w\n])(?:re_(?:compile_pattern|search(?:_2)?|match(?:_2)?)"
    r"|pcre2?_(?:compile2?|exec|match|dfa_exec|dfa_match|jit_exec|jit_match|substitute)(?:_(?:8|16|32))?"
    r"|g_regex_(?:new|match(?:_simple|_full|_all)?|replace(?:_literal|_eval)?|split(?:_simple|_full)?))[ \t]*\((?![ \t]*\))"
)
_C_ID = "[" + ID_START + "][" + ID_CONTINUE + "]*+"

# #11125 state_mutation: the places a statement can start, `else x = 1`, `do x = 1`, `if (a) x = 1`,
# `case 1: x = 2` and `label: x = 1` included (a `::` is never one).
_C_STMT_STARTS = r"^|[;{}]|(?<!:):(?!:)|\b(?:else|do)\b"
_C_CHAIN = r"(?:(?:\.|->)" + _C_ID + r"|\[[^\]\n]{0,80}\])"
_C_ASSIGN = r"[ \t]*(?:[-+*/%&|^]|<<|>>)?=(?![=])(?![^\n(]{0,300},[ \t]*$)"
_C_PAREN = r"\((?:[^()\n]|\((?:[^()\n]|\([^()\n]{0,40}\)){0,40}\)){0,120}\)"
# Two heads share one `=` tail, so the line gate (#3072) keeps `=` as this arm's literal, not `(`.
# A bare lvalue: `x`, `*p`, `a.b->c[i]`, `Foo::bar`, `::g`. A trailing function qualifier
# (`) const = 0;`) is not one.
_C_NAMED_HEAD = (
    r"(?:" + _C_STMT_STARTS + r"|[(),])[ \t]*\**(?:::)?(?:" + _C_ID + r"::){0,8}"
    r"(?!(?:const|noexcept|override|final)\b[ \t]*=[ \t]*(?:0|default|delete)\b)" + _C_ID + _C_CHAIN + r"*"
)
# A parenthesized, cast or call-result lvalue: `(*p).x`, `((T *)t)->f`, `*(p + 1)`, `REF(o) += n`.
# Never after `,`/`(`/`)`, where `int (*fp)(int) = NULL` would read as one; a macro that declares
# (`DEFINE_X(a) = {`) and `Foo() = default;` are excluded.
_C_TARGET_HEAD = (
    r"(?:"
    + _C_STMT_STARTS
    + r")[ \t]*\**(?:(?:::)?(?:"
    + _C_ID
    + r"::){0,8}"
    + _C_ID
    + _C_CHAIN
    + r"{0,8})?"
    + _C_PAREN
    + _C_CHAIN
    + r"{0,8}"
    + r"(?![ \t]*(?:[-+*/%&|^]|<<|>>)?=[ \t]*(?:\{|default\b|delete\b))"
)
_C_STEP_WRITE = r"[" + ID_CONTINUE + r")\]][ \t]*(?:\+\+|--)|(?:\+\+|--)[ \t]*[" + ID_START + r"(*]"
_C_STATE_MUTATION = r"(?:" + _C_NAMED_HEAD + r"|" + _C_TARGET_HEAD + r")" + _C_ASSIGN + r"|" + _C_STEP_WRITE
# #11123: the type of a cast to a function or array pointer (`void *(*)(void)`, `int (WINAPI *)(int)`, `char (*)[10]`): a
# parenthesised `*` with no name is an abstract declarator, never an expression or a declaration
_C_FNPTR_TYPE = (
    r"(?:" + _C_ID + r"[ \t\n]*+(?:\*[ \t\n]*+)*+){1,6}"
    r"\([ \t\n]*+(?:" + _C_ID + r"[ \t\n]*+)?+(?:\*[ \t\n]*+)++(?:const[ \t\n]*+)?+\)[ \t\n]*+"
    r"(?:\((?:[^()]|\([^()]{0,60}\)){0,200}\)|\[[^\[\]\n]{0,40}\])[ \t\n]*+"
)
# #11123: the standard library's conversion calls (string to number, multibyte to wide and back)
# telemetry (#12194): the POSIX syslog calls and systemd's journal (`sd_journal_send`); GLib's `g_log_structured` is one library among
# several, so a ruled non-site (2026-12-27).
# `openlog` sets the logger up and records nothing (ruling 2026-12-27).
_C_TELEMETRY = (
    r"\b(?:syslog|vsyslog|sd_journal_(?:send|print|sendv|printv))[ \t]*\(|\b(?:log_info|log_error|log_warn|log_debug)\b"
)
# serialization_parsing (#12209): cJSON, jansson, json-c, libxml2, libyaml and protobuf-c by call (library ruling 2026-12-27).
_C_SERIALIZATION = (
    r"\b(?:cJSON_(?:Parse\w{0,20}|Print\w{0,20})|json_(?:loads?|loadf|load_file|dumps?|dumpf|dump_file|tokener_parse|object_to_json_string\w{0,10})"
    r"|xml(?:ReadMemory|ReadFile|ReadDoc|ParseFile|ParseMemory|ParseDoc|SaveFile|SaveFormatFile|DocDump\w{0,20})"
    r"|yaml_(?:parser|emitter)_\w{1,20}|jansson)\b"
    r"|\b\w{1,40}__(?:pack|unpack|get_packed_size)[ \t]*\("
)
_C_CONVERSIONS = (
    r"ato(?:i|ll|l|f)|(?:str|wcs)to(?:imax|umax|ull|ul|ll|ld|l|f|d)|mbstowcs|wcstombs|mbsrtowcs|wcsrtombs"
    r"|mbrtowc|wcrtomb|mbtowc|wctomb|btowc|wctob|mbrtoc(?:16|32)|c(?:16|32)rtomb"
)
# a call, not a prototype (`int atoi(const char *)`: the name follows a type) and not a member (`p->atoi(x)`)
_C_CONVERSION_GUARD = (
    r"(?:(?<![\w.])(?<!->)(?<!\w[ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t])|(?<=\bcase[ \t]))"
)
# Owner ruling 2026-12-29 (#12170): text to bytes and back, beside `wcstombs` above. Shared with cpp and objective-c.
_C_ENCODING_CALLS = _C_CONVERSION_GUARD + (
    r"(?:MultiByteToWideChar|WideCharToMultiByte|iconv|g_convert|g_(?:locale|filename)_(?:to|from)_utf8"
    r"|g_utf8_to_utf16|g_utf16_to_utf8)[ \t]*\("
)
# #12190 safety_bypasses, shared with cpp. A pointer cast: qualifiers, one type name, stars, then an operand (so a
# prototype `f(char *);` is not one, and `sizeof(T *)` is left out).
_C_POINTER_CAST = (
    r"(?<!sizeof)(?<!sizeof )\((?:(?:const|volatile|struct|union|enum|unsigned|signed|long|short)[ \t]++){0,4}"
    + _C_ID
    + r"(?:[ \t]++(?:const|volatile))?+[ \t]*+\*{1,3}+(?:[ \t]*+(?:const|volatile|restrict))?+[ \t]*+\)"
    + r"(?=\s{0,80}+["
    + ID_CONTINUE
    + r"&*(\"])"
)
# A warning switched off, or a sanitizer switched off.
_C_CHECK_OFF = (
    r"(?m:^)[ \t]*+#[ \t]*+pragma[ \t]++(?:(?:GCC|clang)[ \t]++diagnostic[ \t]++ignored\b"
    r"|warning[ \t]*+(?:\([ \t]*+)?(?:disable|suppress)\b)"
    r"|__attribute__[ \t]*+\(\([ \t]*+(?:__)?no_sanitize\w*|\[\[(?:clang|gnu)::no_sanitize\w*"
)
# The suppressions that live in a comment or a `_Pragma` string, read from the raw text; strings are stepped over.
_C_RAW_SUPPRESSIONS = (
    r"(?P<hit>(?://|/\*)[ \t]*+(?:NOLINT(?:NEXTLINE|BEGIN)?\b|cppcheck-suppress\b)"
    r"|\b_Pragma[ \t]*+\([ \t]*+\"(?:GCC|clang)[ \t]++diagnostic[ \t]++ignored)[^\n]*"
    r"|\"(?:\\(?s:.)|[^\"\\\n])*+\"?|'(?:\\(?s:.)|[^'\\\n])*+'?|/\*(?s:.*?)(?:\*/|\Z)|//[^\n]*"
)

_C_ATTR = r"(?:[ \t\n]+__attribute__[ \t]*\((?:[^)(]|\([^)(]*\))*\)){0,3}"


def _mark_variable_calls(code: str, sats: list[Any]) -> None:
    # imported on first use: c_pointer_calls imports this package
    from gitgalaxy.core.c_pointer_calls import mark_variable_calls

    mark_variable_calls(code, sats)


# memory_alloc (#12208): the calls that REQUEST memory, shared with C++. ISO C, POSIX / GNU / BSD, MSVC, Win32 / COM
# and the Linux kernel (#8016). Deallocators (free, kfree, vfree, devm_kfree, kmem_cache_free, HeapFree, VirtualFree)
# release memory and are counted by `cleanup` (#10763). `brk` / `sbrk` count only as free calls, not as a member.
_C_ALLOC_CALLS = (
    r"\b(?:malloc|calloc|realloc|reallocarray|reallocf|posix_memalign|memalign|valloc|pvalloc|aligned_alloc|mmap|mremap|shmget"
    r"|alloca|_alloca|_malloca|_aligned_(?:offset_)?(?:malloc|realloc|recalloc)"
    r"|strdup|strndup|strdupa|strndupa|wcsdup|_strdup|_wcsdup|_mbsdup|_tcsdup|asprintf|vasprintf"
    r"|HeapAlloc|HeapReAlloc|LocalAlloc|LocalReAlloc|GlobalAlloc|GlobalReAlloc|VirtualAlloc(?:Ex|2|ExNuma)?"
    r"|CoTaskMemAlloc|CoTaskMemRealloc|Sys(?:Re)?AllocString(?:Len|ByteLen)?"
    r"|kmalloc|kzalloc|kcalloc|kmalloc_array|krealloc|vmalloc|vzalloc|kvmalloc|kvzalloc|kvcalloc"
    r"|kmalloc_node|kzalloc_node|vmalloc_node|vzalloc_node|kvmalloc_array|kmemdup(?:_nul)?|kstrdup(?:_const)?|kstrndup"
    r"|kasprintf|devm_kasprintf|alloc_pages?|alloc_pages_node|__get_free_pages?|get_zeroed_page|alloc_percpu"
    r"|dma_alloc_coherent|dmam_alloc_coherent"
    r"|devm_k[a-z]{0,20}alloc|kmem_cache_(?:alloc|zalloc)"
    # #10807: jemalloc, plain or `je_`-prefixed (`nallocx` / `sallocx` only report a size)
    r"|(?:je_)?(?:mallocx|rallocx|xallocx)|je_(?:malloc|calloc|realloc|aligned_alloc|posix_memalign))\s*\("
    r"|(?<!\.)(?<!->)\b(?:sbrk|brk)\s*\("
)

# #12170: the POSIX / libc / Win32 release calls, and C's own naming for a release routine (`curl_easy_cleanup(h)`, `foo_free(p)`).
# A definition or prototype (`void foo_free(` / `foo_free(` at column 0) declares it, contract C1. Shared with C++.
_C_RELEASE_CALLS = (
    r"(?:(?<![\w*][ \t])(?<![\w*][ \t]{2})|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t]))(?<!\*)\b(?:free|fclose|close|munmap|destroy|shutdown|remove|unlink|unlinkat|rmdir|closedir|pclose|dlclose"
    r"|freeaddrinfo|freeifaddrs|globfree|regfree|va_end|(?:je_)?s?dallocx|closesocket|CloseHandle|(?:sem|mq|shm)_unlink"
    r"|kfree|vfree|iounmap|devm_kfree|kmem_cache_free|mutex_destroy|(?<=[^\n])(?<!\w::)\w{1,60}(?<!_is)(?<!_find)(?<!\bis)_(?:free|destroy|cleanup|close|unref|finalize|fini|deinit|teardown))\b\s*\("
)

# #12170: lock / unlock / wait / signal / atomic calls, in call form. Creating or destroying a lock (`pthread_mutex_init`) and a lock
# type are not sites (owner ruling 2026-12-26). Shared with C++ and Swift.
# #12185: C's other ending calls, shared with C++ (which adds its own). Call form only; a member call is not the libc one.
# `err(3)` needs an exit-status first argument, so a logging helper `err(dev, "...")` and a declaration `err(int code, ..)`
# are not sites. `panic` needs a literal format (Lua's `static int panic(lua_State *L)` declares). `raise` counts only for
# a signal whose default action ends the process. Open: `assert(0)`, `error(status, ..)`, `kill(getpid(), ..)`,
# `err(rc, ..)`, `panic(msg)`.
_C_FATAL_CALLS = (
    r"(?<![.>\w])(?<!define )(?<!void )(?:"
    r"err[ \t]*\([ \t]*(?:\d{1,4}|EXIT_(?:FAILURE|SUCCESS)|EX_[A-Z]{1,16}|eval|exit_?(?:code|status))[ \t]*,"
    r"|(?:errx|verr|verrx)[ \t]*\((?![ \t]*(?:int|const)\b)"
    r"|raise[ \t]*\([ \t]*SIG(?:ABRT|KILL|TERM|SEGV|ILL|FPE|BUS|QUIT)\b"
    r"|(?:unreachable|g_assert_not_reached|__builtin_(?:trap|abort|unreachable)|BUG)[ \t]*\([ \t]*\)"
    r"|g_error[ \t]*\((?![ \t]*(?:const|void|gchar)\b)"
    r"|panic[ \t]*\([ \t]*\""
    r"|(?:sig)?longjmp[ \t]*\("  # #12185: the non-local exit, as cpp.py already counts it
    r")"
)

_C_SYNC_CALLS = (
    r"(?:(?<![\w*][ \t])(?<![\w*][ \t]{2})|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t]))(?:(?<=std::)|(?<!\w::))\b(?:pthread_(?:mutex|rwlock|spin)_\w{0,8}lock|pthread_cond_(?:wait|timedwait|signal|broadcast)|pthread_barrier_wait|pthread_once|call_once"
    r"|mtx_(?:un|try|timed)?lock|cnd_(?:wait|timedwait|signal|broadcast)|sem_(?:wait|trywait|timedwait|post)|flock|lockf"
    r"|atomic(?:64|_long)?_(?!init\b|is_lock_free\b)\w+|__sync_\w+|__atomic_\w+"
    r"|(?:raw_)?spin_(?:un)?lock(?!_init)\w*|(?:\w{1,40}_)?mutex_(?:un|try)?lock\w*|rcu_read_(?:un)?lock\w*"
    r"|down_(?:read|write|interruptible|killable|trylock)\w*|up_(?:read|write)|sx_[xs]?(?:un)?lock|rw_(?:r|w)?(?:un)?lock"
    r"|EnterCriticalSection|LeaveCriticalSection|(?:Acquire|Release)SRWLock\w+|Interlocked\w+|ReleaseMutex|ReleaseSemaphore|SetEvent|WaitFor(?:Single|Multiple)Objects?)\s*\("
)

# #12170: ends the process, runs another program, loads native code, or makes memory executable. A call, not a declaration or a method.
_C_RISK_CALLS = (
    r"(?<![\w.>:*])(?:(?<![\w*][ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t]))(?:(?<!\w)::|std::)?(?:system|abort|exit|_exit|_Exit|quick_exit|longjmp|siglongjmp|raise|kill|killpg"
    r"|popen|_popen|fork|vfork|exec[lv][pe]{0,2}|execvpe|fexecve|posix_spawnp?|syscall|ptrace|dlopen|dlmopen"
    r"|LoadLibrary(?:Ex)?[AW]?|CreateProcess[AW]?|ShellExecute(?:Ex)?[AW]?|WinExec|TerminateProcess|ExitProcess"
    # #12189: a trap, a privilege change, a forced thread stop, and program text handed to an embedded interpreter.
    r"|__builtin_(?:trap|abort)|__debugbreak|DebugBreak|set(?:e|re|res)?[ug]id|setgroups|chroot|pthread_cancel|TerminateThread"
    r"|PyRun_(?:Simple|Any|Interactive)?(?:String|File)(?:Ex|Flags|ExFlags)?|luaL_do(?:string|file)|Tcl_Eval(?:Ex|File|ObjEx)?"
    r"|JS_Eval|duk_p?eval(?:_string|_file)?)[ \t]*\("
    # #12189: the BSD `err` family with an exit status, a kernel panic, and a mode that lets anyone write.
    r"|(?<![\w.>:*])(?<![\w*][ \t])v?errx?[ \t]*\([ \t]*(?:EXIT_FAILURE|EX_[A-Z]{1,20}|[1-9]\d{0,2})[ \t]*,"
    r"|(?<![\w.>:*])(?<![\w*][ \t])(?:panic[ \t]*\([ \t]*\"|BUG[ \t]*\([ \t]*\))"
    r"|(?<![\w.>:*])(?<![\w*][ \t])(?:f|l)?chmod(?:at)?[ \t]*\([^;{}]{0,200}?(?:\b0[0-7]{2}[2367]\b|(?<!~)(?<!~ )\bS_IWOTH\b)"
    r"|\bmemcached_flush[ \t]*\(|\b(?:mprotect|mmap|VirtualProtect|VirtualAlloc)[ \t]*\([^;{}]{0,200}?(?:PROT_EXEC|PAGE_EXECUTE)"
    # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
    r"|" + SETID_CALL
)

# #12170: looks a symbol, a type name or a property up at run time.
_C_REFLECTION_CALLS = (
    r"(?<![\w.>])(?:dlsym|dlvsym|dladdr1?|GetProcAddress|backtrace_symbols(?:_fd)?"
    r"|g_object_(?:get|set)(?:_property|_valist)?|g_type_(?:name|from_name|query)|g_object_class_(?:find_property|list_properties)|G_OBJECT_TYPE_NAME)[ \t]*\("
)

_C_CALL_SITE = r"(?<![\w.>:*])(?:(?<![\w*][ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t]))(?:(?<!\w)::|std::)?"
# #12186 (keyword depth V4): guarded-region opener, overflow checks, secure zeroing, bounded and Annex K calls, assertion
# macros, error tests and non-finite checks. `mprotect` counts only when it takes access away.
_C_SAFETY_CALLS = (
    _C_CALL_SITE + r"(?:_?setjmp|sigsetjmp|__builtin_(?:[su](?:add|sub|mul)l{0,2}|add|sub|mul)_overflow(?:_p)?"
    r"|explicit_bzero|memset_s|SecureZeroMemory|OPENSSL_cleanse|sodium_memzero|strlcpy|strlcat|set_constraint_handler_s"
    r"|(?:memcpy|memmove|strcpy|strncpy|strcat|strncat|sprintf|snprintf|vsnprintf|strtok)_s"
    r"|g_return(?:_val)?_if_fail|g_assert(?!_not_reached)\w{0,20}|(?:BUILD_)?BUG_ON|WARN_ON(?:_ONCE)?|IS_ERR(?:_OR_NULL)?"
    r"|isnan|isinf|isfinite)(?=[ \t]*\()"
    r"|\bmprotect[ \t]*\([^;()\n]{0,120}\bPROT_NONE\b"
)

# #12186: a project's own assertion, by the naming C projects share: `DEBUGASSERT(`, `WINPR_ASSERT(`, `GIT_ASSERT_ARG(`, `Assert(`,
# `serverAssert(`, `ossl_assert(`, `av_assert0(`. The word must end the name or be followed by a `_suffix`, so `X_ASSERTING_CAST(` and
# `SetAssertionHandler(` are not sites. A prefix-less `assert_x(` / `ASSERT_X(` and the framework prefixes are `test`'s. Driving a
# hardware line (`reset_control_assert(`) checks nothing; `x_assert_not_reached(` and `x_assert_fail(` are the ending, not the check.
_C_PROJECT_ASSERTS = (
    # the two cheap tests come first: a name right before `(`, holding the word
    r"\b(?=\w{5,100}+[ \t]*+\()(?=\w{0,60}?(?:ASSERT|[Aa]ssert))"
    + _C_CALL_SITE
    + r"(?!\w{0,60}(?:TEST_ASSERT|_assert_(?:cs|ss|line|pin|gpio|intx?|nmi)[ \t]*\())"
    r"(?!(?:CU|TEST|UNITY|CPPUNIT|XCT|FUZZ|KUNIT|BOOST_TEST)_?\w{0,60}[ \t]*\(|(?:cr|ck|cl|clar|mu|munit|kunit|ztest|lok|ut|test)_|XCT|zassert)"
    r"(?!\w{0,60}(?:reset|RESET|rst_|RST_|irq_|IRQ_|[Dd]e_?assert|DE_?ASSERT|[Uu]n_?assert|UN_?ASSERT))"
    r"(?!\w{0,60}(?:ASSERT|[Aa]ssert)(?:ion)?_?(?:[Nn]ot_?[Rr]each|NOT_?REACH|[Ff]ail|FAIL|[Hh]andler|HANDLER|[Hh]ook|[Ee]nable|ENABLE|[Dd]isable|[Cc]ount|[Ll]evel|ONLY))"
    r"(?:ASSERT|assert_(?:param|nc)|_?[A-Z]{2,8}[0-9]?_?Assert[A-Z]\w{0,40}|Assert(?:Macro|Arg|State)?|StaticAssert[A-Z]\w{0,40}"
    r"|[A-Z_][A-Z0-9_]{0,50}?ASSERT(?:E|[0-9][A-Z]?)?(?:_\w{1,40})?"
    r"|[a-z][A-Za-z0-9_]{0,50}?ASSERT"
    r"|[A-Za-z][A-Za-z0-9_]{0,50}?_assert(?:f|[0-9])?(?:_\w{1,40})?|_?[A-Z][A-Za-z0-9_]{0,50}?_ASSERT(?:_\w{1,40})?"
    r"|[A-Za-z]\w{0,50}?Assert(?:f|_\w{1,20}|With[A-Z]\w{0,20})?)(?=[ \t]*\()"
)

_C_CONCURRENCY_CALLS = (
    # #12170: starting, joining or scheduling work. A lock or an atomic is `sync_locks`'; `thread_local` starts nothing.
    _C_CALL_SITE + r"(?:thrd_(?:create|join)|pthread_(?:create|join)|kthread_(?:run|create|create_on_node|stop)"
    r"|queue_(?:delayed_)?work(?:_on)?|schedule_(?:delayed_)?work(?:_on)?|flush_work(?:queue)?|mod_timer|add_timer|hrtimer_start"
    r"|timer_settime|setitimer|aio_(?:read|write)|lio_listio|io_submit|io_uring_submit"
    r"|uv_(?:queue_work|timer_start|thread_create|thread_join|async_send)"
    r"|g_thread_(?:new|try_new|join|pool_push)|g_(?:timeout|idle)_add\w{0,20}"
    r"|CreateThread|_beginthread(?:ex)?|QueueUserWorkItem|SubmitThreadpoolWork|SetTimer|dispatch_(?:async|after)(?:_f)?)[ \t]*\("
    r"|\#[ \t]*pragma[ \t]+omp[ \t]+(?:parallel|task|target|sections|teams)\b"
)
_C_LISTENER_CALLS = (
    # #12170: installing a handler. SIG_IGN / SIG_DFL receive nothing, `sigaction(sig, NULL, &old)` only reads, and waiting for a
    # descriptor to be ready (epoll, kqueue, uv_poll) is `events`' (owner ruling 2026-12-26).
    _C_CALL_SITE + r"(?:signal[ \t]*\((?![ \t]*int\b)(?![^()\n]{0,120}\bSIG_(?:IGN|DFL)\b)"
    r"|sigaction[ \t]*\([^(),\n]{1,60},[ \t]*(?!NULL\b|nullptr\b|0\b|const\b)"
    r"|(?:atexit|at_quick_exit|set_terminate|inotify_add_watch|uv_(?:signal|fs_event|fs_poll)_start|g_signal_connect\w{0,20}"
    r"|rd_kafka_subscribe|mosquitto_(?:subscribe\w{0,12}|\w{1,20}_callback_set)|register_\w{0,40}notifier|SetConsoleCtrlHandler"
    r"|SetUnhandledExceptionFilter|SetWindowsHookEx[AW]?|glfwSet\w{1,30}Callback)[ \t]*\()"
)
_C_TEST_SKIPS = (
    # #12170: Unity, GLib, Criterion, KUnit, kselftest, munit. CMocka's bare `skip();` reads like any scanner's own `skip()`.
    r"|\bTEST_IGNORE(?:_MESSAGE)?[ \t]*\(|\b(?:g_test_skip(?:_printf)?|cr_skip(?:_test)?)[ \t]*\(|\bTest\([^()\n]{0,200}\.disabled[ \t]*=[ \t]*(?:true|1)\b"
    r"|\bkunit_(?:skip|mark_skipped)[ \t]*\(|\bksft_(?:test_result|exit)_skip[ \t]*\(|\breturn[ \t]+MUNIT_SKIP\b"
)


DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "C23 (ISO/IEC 9899:2024 - constexpr, #embed, [[attributes]], nullptr, typeof)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard sources, headers, OpenCL kernels, Yacc grammars, and C-like scripting/ATS language files.
    # THE FIX: Added .dts and .dtsi (Device Tree Source) to parse hardware maps.
    "raw_directive_rules": {"safety_bypasses": re.compile(_C_RAW_SUPPRESSIONS)},
    "extensions": [
        ".c",
        ".h",
        ".cl",
        ".inc",
        ".y",
        ".idc",
        ".cats",
        ".dts",
        ".dtsi",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": [],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files (like .h or .inc).
    "discriminators": [
        ".c",
        "Makefile",
        "configure.ac",
        "configure.in",
        "configure",
        "CMakeLists.txt",
        "Kconfig",
    ],
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["tcc", "picoc", "cscript"],
    # UPGRADED: Maps to Family 1 (Standard C)
    # Rationale: Uses '//' for line-level literature; multi-line literature
    # (/* */) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "standard_block",
    "scarcity_bounds_dialect": "c_cpp",
    "temporal_verbs_dialect": "c_cpp",
    # #3553: `#include "x.h"` is searched in the including file's own directory first, so
    # the network resolver tries dirname(importer)/x.h before a name search (network_risk_sensor.py).
    # The token does not keep the quote/angle distinction; an angle include only resolves this way
    # when a same-named file sits beside the includer, which a compiler with -I. would also pick.
    "imports_resolve_from_importer_dir": True,
    "imports_follow_macro_includes": True,  # #10716: `#include HDR` through the file\'s `#define HDR "x.h"`
    # import-graph precision: an include names a file LITERALLY. An extensionless one
    # (`<chrono>`, `<ostream>`, `<QString>`) is a file with no extension, never a
    # same-stem `chrono.h` (fmt's own header), so the resolver matches it exactly.
    "include_names_file_literally": True,
    # #5629: an ALL-CAPS `NAME(` before the body's `{` is a macro in the header (the defining macro of a
    # macro-defined unit, a parameter-list macro), not a call. A top-level helper flag, not a `rules` pattern.
    "calls_out_header_macros_are_not_calls": True,
    # #10128: `(*fp)(x)` calls through a pointer (detector `_open_deref_calls`). A top-level helper flag.
    "calls_out_deref_callees": True,
    "rules": {
        # A `branch` hit is code: a keyword, `?` or `:` inside a string or char
        # literal (a JDBC `"values (?, ?)"`, `"if"` in a message) is not a
        # decision. See branch_rule_contract.md, "Literals".
        # #12198: `test` also drops a `#define`d assertion macro's uses (the file's own helper); detector.py adds that filter
        # to the default `outside_literals`, so a test macro in a `#define` body keeps counting
        "_scope_filters": {"branch": "outside_literals", "short_circuit": "outside_literals"},
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": CALLS_OUT_C_STYLE,
        # #10128: an inline assembly block and its qualifiers call nothing
        "_calls_out_ignore": frozenset({"asm", "__asm__", "__asm", "_asm", "volatile", "__volatile__"}),
        "_calls_out_masked_blocks": BLOCK_SYNTAX_TYPE_NAME,  # #10128: `void (^done)(int)` calls nothing
        # #9042: a bare call through a parameter / local / file-scope pointer variable names no function
        "_calls_out_file_pass": _mark_variable_calls,
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Decisions and jumps. EXCLUDES exit/abort (Error Exits).
        # #12183: a `#if` / `#else` directive, a `_Generic` `default:` association (it follows a comma) and a
        # `for` with no condition are not sites. A `_Generic` `default:` alone on its line still counts.
        "branch": re.compile(
            r"(?<!#)(?<!#[ \t])(?<!#[ \t]{2})(?<!#[ \t]{3})(?<!#[ \t]{4})"
            r"\b(if|else|switch|case|default(?<!,default)(?<!, default)(?<!,\ndefault)|for(?![ \t]*\([^;()\n]{0,80};[ \t]*;)|while|do)\b|\?"
        ),
        "short_circuit": re.compile(r"&&|\|\|"),
        # 2. args (Calls & Signatures With Arguments)
        # Parameter blocks. Bounded negation [^)]* to prevent ReDoS on massive param lists.
        "args": re.compile(
            # =====================================================================
            # [ THE NESTED POINTER SHIELD (C) ]
            # Standard parameter capture `[^)]*` fails instantly on function pointers
            # like `void (*cb)(int)`.
            # FIX: Replaced `[^)]*` with the 1-Level Nesting Trick `(?:[^)(]+|\([^)]*\))*`
            # to safely swallow function pointer parameters without triggering ReDoS.
            # Upgraded horizontal `[ \t*]*` to `[ \t\n*]*` to support vertical signatures.
            # =====================================================================
            # #1209: parameter-list span wrapped in its own capture group
            # (was the whole match, "name(...)") so detector.py's counter
            # isolates just "(...)" instead of falling back to whitespace-
            # splitting the name-plus-parens text, which overcounted every
            # zero/one-arg signature by +1 the same way Python's did (#1199).
            # BUG FIX (#1282): the typed-parameter-list requirement only ever
            # recognized C's builtin primitive keywords -- a parameter typed
            # as a custom typedef/struct name (`PyThreadState *tstate`,
            # `FILE *fp`, `size_t n`; the overwhelming majority of real-world C
            # signatures, confirmed against cpython/ceval.c) never matched at
            # all, so `_calculate_block_metrics` fell through to args_count's
            # 0 default for functions with real, nonzero arity. cpp's own args
            # rule already carries this exact fallback (`[A-Z]\w*` for
            # PascalCase/typedef'd types, `[a-z_]\w*_t` for the `_t` typedef
            # convention); mirrored here, plus `_*` ahead of the PascalCase
            # branch for C's leading-underscore "reserved identifier"
            # convention (`_PyStackRef`, `_Bool`, ...), extremely common in
            # cpython internals and not covered by cpp's own version of this
            # fallback.
            r"(?!(?:if|for|while|switch|return|sizeof|typeof|_Alignof|__typeof__|__builtin_["
            + ID_CONTINUE
            + r"]+)(?!["
            + ID_CONTINUE
            + r"]))\b(?<!["
            + ID_CONTINUE
            + r"])(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)[ \t\n*]*(\(\s*(?:const\s+|volatile\s+)?(?:int|char|void|float|double|long|short|unsigned|signed|struct|enum|_*["
            + CAPITAL
            + r"]["
            + ID_CONTINUE
            + r"]*|[a-z_]["
            + ID_CONTINUE
            + r"]*_t|[a-z_]["
            + ID_CONTINUE
            + r"]*\s+[*&]*\s*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?!["
            + ID_CONTINUE
            + r"])(?:[^)(]|\([^)]*\))*\))",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: Access modifiers (encapsulation) and const (Immutability).
        "structural_boundaries": re.compile(
            r"\b(struct|union|enum|typedef|return|break|continue|void|restrict|auto|bool|true|false|_BitInt|alignas|alignof)\b"
        ),
        "func_start": re.compile(
            # =====================================================================
            # [ CRITICAL ROADMAP FOR FUTURE LLMs & MAINTAINERS: THE REDOS IRON WALL ]
            # PURPOSE: Anchors executable logic blocks (functions) in C.
            #
            # 1. THE K&R AMBIGUITY TRAP (The Original Fix):
            #    The engine was consuming `BEGIN` as a parameter type (e.g. `BEGIN i;`).
            #    When it failed to find a semicolon, it backtracked through 15 loops of
            #    whitespace combinations causing 34-second ReDoS hangs.
            #    RULE: The K&R gap MUST use `(?!(?:BEGIN...)\b)[a-zA-Z_]` to instantly reject.
            #    RULE: NO OVERLAPPING WHITESPACE: `\s+` exclusively owns all spaces.
            #
            # 2. [ THE COMPILER ATTRIBUTE SHIELD ] (Hard-learned from Pathological Fuzzer):
            #    Kernel and embedded C code frequently stack `__attribute__((...))`
            #    definitions across multiple vertical lines before the function signature.
            #    FIX: Injected a dedicated, bounded `__attribute__` scanner `(?:__attribute__\s*\([^)]*\)\s*){0,5}`
            #    at the start of the pipeline. This explicitly permits multi-line `\s*` traversal
            #    without triggering Catastrophic Backtracking against the modifiers.
            # =====================================================================
            # 1. The Horizontal Anchor
            r"^[ \t]*"
            # [ THE COMPILER ATTRIBUTE SHIELD ]: Safely consumes GCC/Clang attributes across newlines.
            # #2460: also a SAL / entry-point annotation macro before the return type
            # (`__control_entrypoint(DllExport) STDAPI Foo()`, `_Ret_maybenull_`) --
            # a `__`- or `_Uppercase`-prefixed identifier, optionally with a bracketed
            # argument. Naming-shape bounded so it can't eat an ordinary function call.
            r"(?:(?:__attribute__\s*\((?:[^)(]|\((?:[^)(]|\([^)]*\))*\))*\)|(?:__[a-z]["
            + ID_CONTINUE
            + r"]*|_[A-Z][A-Za-z0-9]*_)(?:\s*\((?:[^)(]|\([^)]*\))*\))?)\s*){0,5}"
            # 2. Modifiers (Strictly bounded)
            r"(?:(?:static|inline|extern|_Noreturn|__inline__|__forceinline|constexpr)\s+){0,3}"
            # 3. Complex types
            r"(?:(?:struct|union|enum)\s+)?"
            # 4. Return type (Strictly linear)
            # #11127: a function-like macro can BE the whole return type (`API(int)` above `main(void)`). Column 0 and
            # ALL-CAPS only: an indented `LOCK(x)` in a body is a statement, not the head of a definition.
            r"(?:(?<![^\n])(?!(?:IF|FOR|WHILE|SWITCH)\b)[A-Z][A-Z0-9_]{1,40}[ \t]*\([A-Za-z0-9_ \t*,]{0,80}\)"
            r"[ \t]*\n?[ \t]*"
            # The name it types must follow at once and open a body: else a run of macro calls (`CMP(time)` ...) swallows
            # the next definition's head.
            r"(?=["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*\((?:[^)(]|\([^)(]{0,80}\)){0,600}\)\s*(?:\{|BEGIN\b))|(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]+\s+){0,3}["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\s*[*&]+\s*|\s+))"
            # [ MACRO SHIELD ]: Support macros between return type and function name (e.g. PyAPI_FUNC(int) or _Py_HOT_FUNCTION)
            r"(?:[" + ID_START + r"][" + ID_CONTINUE + r"]+(?:\s*\([^)]{0,500}\))?\s+){0,5}"
            # 5. The "Not a Function" Shield
            # #6266: an MSVC SEH `__except (filter) {` / `__finally {` handler is a clause of the enclosing function, never a definition.
            r"(?!(?:if|for|while|switch|return|sizeof|__except|__finally)\b)"
            # 6. The Identifier Capture (Satellite Name - Group 1)
            r"([" + ID_START + r"][" + ID_CONTINUE + r"]*)"
            # [NESTED PARENTHESIS FIX]: Uses 1-Level Nesting Trick to swallow function pointers and macros without ReDoS.
            r"\s*\((?:[^)(]|\([^)]{0,500}\))*\)"
            # 8. The K&R C Parameter Gap (Legacy support for DOOM/MS-DOS)
            # [IRON WALL FIX]: Forces instant failure if it encounters BEGIN or control flow.
            r"(?:\s+(?!(?:BEGIN|if|for|while|switch|return)\b)[" + ID_START + r"][^;{]{0,150};){0,15}"
            # 9. The Ignition (Includes the MS-DOS 'BEGIN' macro)
            r"\s*(?:\{|BEGIN\b)" + "|" + C_MACRO_FUNC_START_SOURCE,
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # C uses structs/unions/enums as the primary entity entities.
        # BUG FIX (epic #813/#822): the tag name was mandatory, so anonymous typedef'd structs
        # (`typedef struct { ... } MyStruct;`, an extremely common real C idiom) never matched
        # at all -- undercounting this structural signature. Made the tag name optional.
        # #11122 / class_start contract C1: a named-type DECLARATION opens a body. `struct foo x;`, a parameter, a
        # return type and a bodiless `typedef struct foo Foo;` are uses, not declarations (oracle precision 0.18
        # before). The lookahead steps over a bounded gap (an attribute or export macro, a newline before the brace)
        # and fails at `;` `(` `)` `=` `,` `*`, so a variable, function or pointer declaration never reaches a `{`.
        # (The earlier `struct foo_ops ops;` co-fire with dependency_injection is gone: #10697 already made an ops
        # table not IoC, and the contract says a type use is not a declaration.)
        # A tag-less body is a named type only when a typedef names it (`typedef struct { ... } Point;`); a bare
        # `union { ... } v;` or `enum { A, B };` inside a function or struct is an unnamed type, not a declaration.
        "class_start": re.compile(
            r"^[ \t]*(?:typedef\s+|(?=(?:struct|union|enum)\b" + _C_ATTR + r"\s+[" + ID_START + r"]))"
            r"(?:struct|union|enum)\b" + _C_ATTR + r"(?:\s+([" + ID_START + r"][" + ID_CONTINUE + r"]*))?"
            r"(?=[^;(){}=,*]{0,120}\{)",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        "safety": re.compile(
            # #8010: size_t dropped -- a type name, invisible under contract C1 (docs/safety_rule_contract.md);
            # it also double-counted with `pointers`.
            r"\b(assert|static_assert|_Static_assert|snprintf|strncat|strncpy|calloc|nullptr|unreachable|ckd_add|ckd_sub|ckd_mul)\b"
            r"|" + _C_SAFETY_CALLS + r"|" + _C_PROJECT_ASSERTS
        ),
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Dangerous legacy functions and raw void manipulation.
        "safety_bypasses": re.compile(
            r"\b(strcpy|strcat|sprintf|gets|alloca)\b|" + _C_POINTER_CAST + r"|" + _C_CHECK_OFF
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and context switches. EXCLUDES prints (Phase 5).
        # #2878 contract C2: call form (the crucible's only hit was `"Load system defaults"`);
        # C1a exit/abort join (cpp/objective-c parity); setjmp is the landing point.
        # #12170: see `_C_RISK_CALLS`.
        "high_risk_execution": re.compile(_C_RISK_CALLS),
        # 9. io (I/O & Network Boundaries)
        "io": re.compile(
            r"\b"
            + _C_NOT_CONSOLE
            + r"(?:fopen|fread|fwrite|fscanf|socket|recv|send|open|read|write|stat|fseek|rename)\b\s*\("
            # #8868 libc/POSIX transfer calls the contract names (close stays cleanup's, C2); member calls
            # (`x.fgets(`, `p->mmap(`) and longer names (`myfgets(`) stay out.
            r"|(?<![.>\w])" + _C_NOT_CONSOLE + r"(?:fgets|fputs|fgetc|fputc|getline|getdelim|mmap|pread|pwrite"
            r"|recvfrom|sendto|recvmsg|sendmsg)[ \t]{0,4}\("
            r"|" + _C_IO_CALLS +
            # #8016 kernel / BSD vocabulary: MMIO, port I/O, user copies, bus_space.
            r"|\b(?:(?:read|write)[bwlq](?:_relaxed)?|io(?:read|write)(?:8|16|32|64)(?:be)?"
            r"|(?:in|out)[bwl]|copy_(?:to|from)_user|__copy_(?:to|from)_user"
            r"|bus_space_(?:read|write)_\w+)\s*\("
        ),
        # 10. api (Public / Exported Surface)
        # Linker-visible global exports.
        "api": re.compile(
            # =====================================================================
            # [ROADMAP: AMBIGUITY OVERLAP AVOIDANCE]
            # Previously used `[ \t*]+` between words. If a string failed to match,
            # the engine backtracked to see if it should assign spaces to the left
            # word, right word, or the wildcard.
            # FIX: We now use strict O(1) alternation `(?:\s*[*&]+\s*|\s+)` which
            # forces the engine to choose exactly one path and never backtrack.
            # =====================================================================
            # BUG FIX (Rule 9): `__declspec(dllexport)` and
            # `__attribute__((visibility("default")))` both end in `)`
            # (non-word) but shared a trailing `\b` with word-ending
            # `extern` -- `\b` right after can only fire if the next char
            # is a word character, never true for the realistic form
            # (whitespace/newline before the return type follows). Pulled
            # both out of the shared boundary group.
            # BUG FIX #2730 (api contract): the two declaration-shaped
            # alternatives allowed leading indentation, so every BODY-LOCAL
            # declaration and every two-word statement counted as public
            # surface -- `return NULL;` alone was 513 of the crucible
            # corpus's 8675 matches, with `goto error;`, `int i;` and
            # `PyObject *value;` behind it; 7534 of the 8675 were not
            # file-scope declarations at all. (#2734 documented this shape
            # from the other side, where the span form suppressed all 73
            # orphans in `ceval.c`.) Anchored to column 0 -- C puts
            # file-scope declarations there and indents everything inside a
            # function -- and excluded the statement keywords that can
            # legitimately start a line. `[ \t\n]` rather than `\s` keeps
            # the K&R two-line form (`PyObject *\nfoo(void)`) matching, which
            # is the reason the separator was allowed to span lines at all.
            # #2907 (api contract, one owner per token): the column-0
            # declaration shape also matched every file-scope VARIABLE
            # (`int shared_region = 1;`, `PyTypeObject PyDict_Type = {`,
            # `FILE *out;` -- 101 of the crucible's 1141 hits, both of the
            # rosetta `globals` plants), which the contract gives to
            # `globals` (#2858) and which is neither a function nor a type.
            # The shape is now a FUNCTION DECLARATOR -- one to four
            # type words, the name, then `(` -- with the paren allowed on
            # the next line for Doom's `void\nI_Tactile\n( int on,` layout,
            # plus the type declarations the old shape happened to cover
            # (`typedef ...`, `struct name {`). The bare-prototype
            # alternative this subsumes (`^type name(...);`) never excluded
            # `static`, so `static MP_DEFINE_CONST_FUN_OBJ_0(...)` counted.
            r"\bextern\b|__declspec\(dllexport\)|"
            r'__attribute__\(\(visibility\("default"\)\)\)|'
            r"^typedef\b|^(?:struct|union|enum)[ \t]+[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*\{|"
            r"^(?!static\b)(?!(?:return|goto|else|case|break|continue|do|while|if|for|switch|sizeof|typedef)\b)"
            r"(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t]*[*&]+[ \t\n]*|[ \t\n]+)){1,4}["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t\n]*\(",
            re.M,
        ),
        # 11. flux (State Mutation)
        # Mutation of state. EXCLUDES const/constexpr (Immutability).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            _C_STATE_MUTATION,
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        "dead_code": re.compile(
            commented_keyword_statement(
                "struct|union|enum|void|int", paren_keywords="if|for|while", semicolon_keywords="return"
            )
            + r"|"
            + COMMENTED_STATEMENT_C_FAMILY
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2672: `/**`, `///` and the Doxygen tags (`@param`,
        # `\param`, ...) were independent alternatives, so one Doxygen
        # comment counted doc proportional to its tag density. Block form
        # first (bounded 0,15000 chars non-greedy span, the #2658 shape),
        # then the line-marker form so `/// @param x` is one hit per line,
        # not two; bare tags stay last so a tag outside any doc comment
        # still counts. Banner guard: `/****` box borders (2+ extra stars) and
        # one-line `/*** section ***/` boxes are not Doxygen blocks, but a
        # `/***` + newline docblock is; `(?<!/)///(?!/)` drops `////` dividers.
        "doc": re.compile(
            r"/\*\*(?!\*\*|\*[^\n]{0,200}\*\*/)[\s\S]{0,15000}?\*/|(?<!/)///(?!/)[^\n]*|@param|@return|@brief|@details|\\param|\\return|\\brief|\\details"
        ),
        # 14. test (Testing & Assertions)
        # #2852 contract C1: bare assert( is the C runtime guard -- safety's hit (python precedent #2626)
        # #11121: the calls of cmocka, Unity, Check, CUnit and Criterion, and the declarations only a framework writes.
        "test": re.compile(
            r"\b(?:(?:TEST|TEST_F|TEST_CASE|CU_ASSERT|RUN_TEST|EXPECT_[A-Z_]+|ASSERT_[A-Z_]+"
            r"|cmocka_\w+|assert_(?:true|false|return_code|function_not_called|(?:non_)?null(?:_msg)?"
            r"|ptr_(?:not_)?equal(?:_msg)?|(?:int|uint|float|double|string|memory)_(?:not_)?equal"
            r"|(?:(?:int|uint|float)_)?(?:not_)?(?:in_range|in_set))"
            r"|will_(?:return|set_parameter|set_errno)\w*"
            r"|expect_(?:(?:(?:int|uint|float)_)?(?:not_)?(?:in_set|in_range)|(?:(?:int|uint)_)?(?:not_)?value"
            r"|(?:not_)?(?:string|memory|float|double)|check(?:_data)?|any|function_calls?|assert_failure)"
            r"(?:_count|_always|_any)?"
            r"|check_expected(?:_any|_ptr|_int|_uint|_float|_double)?"
            r"|mock_(?:type|int|uint|float|double|errno|ptr_type(?:_checked)?|parameter(?:_\w+)?)"
            r"|has_mock|function_called|ignore_function_calls|fail_msg"
            r"|ck_(?:assert|abort)\w*|suite_(?:create|add_tcase|tcase)|fail_unless|fail_if|mark_point"
            r"|tcase_(?:create|name|set_tags|set_timeout|add_(?:un)?checked_fixture"
            r"|add_(?:loop_)?(?:exit_)?test(?:_raise_signal)?)"
            r"|srunner_(?:create|add_suite|free|run|run_all|run_tagged|ntests_failed|ntests_run|failures|results|print"
            r"|set_(?:log|xml|tap|fork_status)|has_(?:log|xml|tap)|(?:log|xml|tap)_fname|fork_status)"
            r"|TEST_(?:ASSERT|EXPECT|FAIL|IGNORE|PASS)\w*"
            r"|TEST_(?:MESSAGE|PRINTF|PROTECT|ABORT|SETUP|TEAR_DOWN|GROUP(?:_RUNNER)?)"
            r"|UNITY_(?:BEGIN|END)|RUN_TEST_(?:CASE|GROUP)|IGNORE_TEST"
            r"|CU_(?:ASSERT|PASS|FAIL|TEST|add|basic|automated|console|curses|get|set|initialize|cleanup|register)\w*"
            r"|cr_(?:assert|expect|fail|fatal|skip)\w*|START_TEST|ParameterizedTest)(?=\s*\()"
            r"|(?:mock|fail)(?=\s*\(\s*\))"  # everyday words: only as the empty call
            r"|Test(?=\s*\(\s*\w+\s*,\s*\w+\s*[,)])"  # Criterion: Test(suite, name)
            r"|Theory(?=\s*\(\s*\())"
            r"|\bvoid\s+\w+\s*\(\s*void\s*\*\s*\*\s*state\s*\)"  # cmocka's test signature
            r"|\bvoid\s+(?:setUp|tearDown|suiteSetUp)\s*\(\s*(?:void\s*)?\)"  # Unity's hooks
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(_C_CONCURRENCY_CALLS),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r"\b(GtkWidget|CreateWindow|MessageBox|XOpenDisplay|gtk_window_new|Fl_Window|initscr|wprintw)\b"
            # #12170: a call into GTK (a name at the start of a line is GTK's own definition; `gtk_x_get_type` is the
            # type system's), the Win32 window calls in their A / W spellings, and the curses window calls.
            r"|(?<![\w\n])gtk_(?!\w{0,60}_get_type\b)\w{1,80}[ \t]*\(|" + _WIN32_UI_CALLS + r"[ \t]*\("
            r"|\b(?:mvw?printw|mvw?addstr|waddstr|wrefresh|newwin|subwin|wborder|wattron)[ \t]*\("
        ),
        # 17. closures
        "closures": None,  # Strict C23 lacks native closures (blocks are non-standard).
        # 18. globals (Global / Shared State)
        "globals": re.compile(
            # =====================================================================
            # [ROADMAP: AMBIGUITY OVERLAP AVOIDANCE]
            # Same strict O(1) alternation fix applied here as in the `api` rule
            # to prevent exponential space/asterisk evaluation.
            # =====================================================================
            # #2858 contract: a global is a binding with program lifetime -- a
            # file-scope declaration (column 0: C's file scope is unindented, the
            # #2651 dart/zig anchor) or a `static` inside a body (a local whose
            # storage outlives the call). A function-local declaration with an
            # initializer (`PyThreadState *tstate = _PyThreadState_GET();`, 2,771
            # crucible hits under the old any-indentation form) is not a global
            # (corollary 1); a prototype (`static void f(void);`) is linkage, not
            # state (corollary 4).
            r"^(?![ \t])(?:(?:static|extern|const|volatile|_Thread_local|register|_Atomic)[ \t]+)*"
            r"(?:(?:struct|union|enum)[ \t]+)?["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:[ \t]*[*&]+[ \t]*|[ \t]+)(?:const[ \t]+)?"
            r"[" + ID_START + r"][" + ID_CONTINUE + r"]*(?:\[[^\]\n]{0,100}\])*[ \t]*(?:=(?![=])|[;,])"
            r"|^[ \t]+(?:static|_Thread_local)[ \t]+(?!assert\b)(?![^;=\n(]{0,200}\()[^;\n]{0,200}[;=]",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        "decorators": re.compile(r"\[\[\s*[" + ID_START + r":][^\]]*\s*\]\]"),
        # 20. generics (Generics / Type Parameters)
        "generics": None,  # #12095: `_Generic` selects an expression by type; c has no type parameters. Stated absence.
        # 21. comprehensions
        "comprehensions": None,
        # 22. scientific (Numerical / Compute Libraries)
        # BUG FIX (Rule 9): `cblas_` ends in `_` (a word char) and was
        # clearly intended as a prefix match for any BLAS routine
        # (`cblas_dgemm`, `cblas_sgemm`, ...), but shared a trailing `\b`
        # with word-ending siblings -- real usage always continues with
        # more word characters right after (`cblas_dgemm`), so the
        # boundary could never fire (both sides word chars). Pulled out
        # of the shared group with only a leading `\b`.
        # #12195 (owner rulings 2026-12-28): `complex`, a bare `I` and `_Float16` are machine primitives, not sites; a libm
        # function counts in its call form (`_C_MATH_FUNCS`, not `logger->log(`, not a prototype), never the utilities
        # (fabs, floor, ceil, round, trunc, fmin, fmax); also the math constants, the BLAS / LAPACKE / GSL prefixes, the
        # SIMD vector types and OpenGL calls (`glDrawArrays(`).
        "scientific": re.compile(
            r"\b(?:(?:math|tgmath|complex|cblas|lapacke)\.h|dgemm|__m(?:64|128|256|512)"
            r"|M_(?:PI(?:_2|_4)?|1_PI|2_PI|2_SQRTPI|E|LOG2E|LOG10E|LN2|LN10|SQRT2|SQRT1_2))\b|\b(?:cblas|LAPACKE|gsl)_"
            r"|\bgl[A-Z][A-Za-z0-9]{1,40}[ \t]*\(|" + bare_math_call(_C_MATH_FUNCS)
        ),
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Macros with args and unstructured jumps.
        # #12170: `#define` is `macros`' (owner ruling 2026-12-26) and `goto` is nobody's (high_risk_execution contract C3).
        "reflection_metaprogramming": re.compile(_C_REFLECTION_CALLS),
        # 24. import (Dependency Inclusions)
        "import": re.compile(r'^[ \t]*#[ \t]*(?:include_next|include|embed)\s*[<"][^>"]+[>"]', re.M),
        "_dependency_capture": re.compile(
            r'^[ \t]*#[ \t\n]*(?:include_next|include|embed)[ \t\n]*[<"]([^>"]+)[>"]', re.M
        ),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C2 the copyright notice and the license's own prose out (51 -> 0 on the crucible); \author, keyed lines, Xcode's dated `Created by` in
        "ownership": re.compile(
            r"(?m)@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|\\author[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:/\*+|\*+|//+!?)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*//+[ \t]*Created[ \t]+by[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]+on[ \t]+\d[^\n]*$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        # 26. planned_debt (Annotated Debt / TODOs)
        "planned_debt": GLOBAL_PLANNED_DEBT,
        # 27. fragile_debt (Acknowledged Hacks / FIXMEs)
        "fragile_debt": C_FAMILY_FRAGILE_DEBT,
        # 29. spec_exposure (Spec / Audit Traceability)
        # BUG FIX (Rule 14): adjacent unbounded quantifiers with
        # overlapping character sets (`\d+` next to `[^\]]*`) -- the
        # same ReDoS shape already found and fixed independently in
        # embedded_python, css, tcl, matlab, scheme, typescript, and
        # rust earlier in this epic. Bounded both quantifiers.
        # #8862: a tag is `[spec` / `[audit` as a whole word; `[SPECIAL_X]`, `[spec, ret]` and `[Spec=%v]` are code or
        # log text the second (code-stream) pass also reads, not a traceability tag.
        "spec_exposure": re.compile(
            r"\[(?:\s*SPEC\s*-\s*\d{1,10}|(?:spec|audit)(?!\w)(?![ \t]*[,=]))[^\]]{0,300}\]", re.I
        ),
        # 31. ssr_boundaries (Server-Side Rendering)
        # #12170: the template render of the two libraries the rule already names, kcgi and facil.io.
        "ssr_boundaries": re.compile(
            r"\b(FCGI_Accept|khttp_parse|MHD_start_daemon|facil\.io)\b|\b(?:khttp_template(?:_\w{1,10})?|fiobj_mustache_build2?)[ \t]*\("
        ),
        # 32. events (Event Emitters / Pub-Sub)
        "events": re.compile(
            # #10698: `select`/`poll` only as a call, never a struct field (`events.poll`) or a property name (`select-gpios`).
            r"\b(?:epoll_wait|epoll_ctl|kqueue|kevent|libev|libuv)\b|(?<![.>\w-])(?:select|poll|pselect|ppoll)\s*\("
            # #12170: a signal emitted, and a broker client built or published to
            r"|(?<![\w\n])(?:g_signal_emit(?:v|_by_name|_valist)?|rd_kafka_(?:new|producev?)|mosquitto_(?:new|publish(?:_v5)?)"
            r"|amqp_(?:new_connection|basic_publish))[ \t]*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            # #10697: C has no IoC marker: a vtable or `struct *_ops` table is ordinary function-pointer polymorphism.
            r"\bplugin_register\b"
        ),
        # 34. macros (Preprocessor Directives / Macros)
        "macros": re.compile(
            r"^[ \t]*#[ \t]*(?:define|undef|ifdef|ifndef|if|elifdef|elifndef|elif|else|endif|pragma|warning|error)\b",
            re.M,
        ),
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": re.compile(
            r"->|\b(?:uintptr_t|intptr_t)\b|(?<=[=\s,(])&[" + ID_CONTINUE + r"]+"
            # Address of a parenthesised lvalue: `&(a->b)`.
            r"|(?:(?<=[=(,])|(?<=[=(,] )|(?<=return ))&(?=\()"
            # Address-of behind a pointer cast: `(void **)&x`.
            r"|(?:(?<=\*\))|(?<=\*\) ))&(?=[(" + ID_CONTINUE + r"])"
            # A pointer star, one hit per level (#11125), in the positions text can decide. Before `)` `>` `,` it is
            # a type (`(char *)`, `<T*>`, `T *&ref`): multiplication has a right operand.
            r"|(?<=[" + ID_CONTINUE + r"> *\]])(?<!operator)\*(?=\*{0,8}(?:&|(?:[ \t]{0,8}const)?[ \t]{0,8}[)>,]))"
            # Tight on the type and spaced from the name: `int* p`, `T** out`.
            r"|(?<=[" + ID_CONTINUE + r">*])(?<!operator)\*(?=\*{0,8}[ \t]{1,8}[A-Za-z_])"
            # Prefix on a name, stacked too: `*p`, `**argv`, `T *const p`.
            r"|(?<=[=\s,(\[!{;*])\*(?=\*{0,8}(?:\+\+|--|[ \t]{0,8}const\b[ \t]{0,8})?[" + ID_CONTINUE + r"])"
            # Dereference of a parenthesised expression: `*(p + 1)`, `return *(T *)x`.
            r"|(?:(?<=[=(,!\[{;])|(?<=[=(,!\[{;] )|(?<=return )|(?m:^)[ \t]{0,64})\*(?=\*{0,8}\()"
            # The return type on its own line: `PyObject *` / `static char **`.
            r"|(?m:^[ \t]{0,32}(?:(?:static|extern|inline|const|struct|unsigned)[ \t]{1,8}){0,3}["
            + ID_CONTINUE
            + r"]{1,128}[ \t]{0,8}\*{1,8}$)"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #2899: anchored to the call form -- bare names matched `"malloc failed"`
        # inside strings and `free` as an ordinary identifier (freefunc free).
        "memory_alloc": re.compile(_C_ALLOC_CALLS),
        # 37. inline_asm (The Bare Metal)
        # GCC stacks its qualifiers (`asm volatile goto (`, `asm inline (`, `__asm__ __volatile__ (`).
        "inline_asm": re.compile(
            r"\b(?:__asm__|asm|__asm)\b(?:\s+(?:volatile|__volatile__|__volatile|inline|__inline__|__inline|goto)){0,4}"
            r"\s*\(|\b(?:__asm__|asm|__asm)\b[ \t]*\{"
            # #12170: MSVC's one-line statement, `__asm int 3`.
            r"|\b__asm[ \t]+(?!(?:_{0,2}(?:volatile|inline)_{0,2}|goto)\b)[a-zA-Z]\w{1,10}\b(?![ \t]*\()"
        ),
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(_C_TELEMETRY),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        # #9334: the contract is text for a developer on the console. `printf`/`puts`/`putchar`/`perror` always write to
        # stdout/stderr; the stream-addressed writers (`fprintf(out, ...)`, `fputs(s, fp)`) count only when the stream is
        # `stdout` or `stderr`. Output to a file or writer is not a debug print.
        "debug_prints": re.compile(_C_DEBUG_PRINTS),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            # #9433: a parameter list `f(void) __THROW` / `f (int) __attribute__((x))` is a declarator, not a cast: the `(`
            # may not follow an identifier (none or one space), except after the keywords that take an expression.
            r"(?:(?<!\w)(?<!\w[ \t])|(?<=\breturn[ \t])|(?<=\belse[ \t])|(?<=\bdo[ \t])|(?<=\bcase[ \t]))"
            # Every `(?:\*[ \t\n]*)*` stays linear (no overlapping whitespace), so `(int * * *)` cannot backtrack.
            r"\(\s*(?:" + _C_FNPTR_TYPE + r"|"
            # #11123: an elaborated type (`(enum color)x`)
            r"(?:struct|union|enum)[ \t\n]+" + _C_ID + r"[ \t\n]*|"
            # #9469: a multi-word type (`unsigned char`, `long long`) or a standard typedef (`size_t`, `uint8_t`)
            r"(?:(?:const|volatile)[ \t\n]+)?"
            r"(?:(?:int|float|double|char|bool|long|short|unsigned|signed|void)(?:[ \t\n]+(?:int|double|char|long|short))*"
            r"|(?:size|ssize|ptrdiff|intptr|uintptr|intmax|uintmax|wchar|u?int(?:8|16|32|64))_t)"
            r"[ \t\n]*(?:\*[ \t\n]*)*"
            # #11123: a pointer to any named type (`(PyObject *)v`, `(struct s **)&p`): `*)` then an operand
            r"|(?:(?:const|volatile|struct|union|enum)[ \t\n]+)*[" + ID_START + r"][" + ID_CONTINUE + r"]*"
            r"[ \t\n]*(?:\*[ \t\n]*)+(?:(?:const|volatile|restrict)[ \t\n]*(?:\*[ \t\n]*)*)?"
            # #11123: a `_t` typedef (`(Py_ssize_t)n`); a built-in keyword plus `_t` (`(int_t)x`) stays uncounted, as the decoys pin
            r"|(?:const[ \t\n]+)?(?!(?:int|float|double|char|bool|long|short|unsigned|signed|void)_t\b)"
            r"[" + ID_START + r"][" + ID_CONTINUE + r"]*_t[ \t\n]*"
            r")\)\s*"
            # the operand: not a declarator qualifier; a unary `&` / `*` only right before what it applies to
            r"(?!(?:const|volatile|noexcept|override|final|throw|restrict)\b)"
            # a conversion call as the operand is left for its own match (`(int)atoi(s)` is two)
            r"(?:(?=(?:"
            + _C_CONVERSIONS
            + r")[ \t]*\()|[(0-9\"'~"
            + ID_START
            + r"]|!(?!=)|-(?![-=>])|[&*](?=[ \t]*[(*"
            + ID_START
            + r"]))|"
            # #11123: a conversion call is a cast too (`atoi(s)`, `strtoul(s, &end, 10)`)
            r"(?=[abcmsw])" + _C_CONVERSION_GUARD + r"(?:" + _C_CONVERSIONS + r")[ \t]*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|" + _C_ENCODING_CALLS
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        # #8868: `return -1` is an error return, not an abort (contract: abort, fatal error, unreachable, process exit);
        # `_exit` is the async-signal-safe exit, which `\bexit\b` cannot see (`_` is a word character).
        # #9334: call form only (the contract's "in statement or call form"): a parameter or field named `exit`, or the word
        # `abort` inside a string ("abort-current-continuation"), is not an abort; a member call (`x.abort()`) is not
        # the libc one.
        "panics_and_aborts": re.compile(r"(?<![.>\w])(?:abort|exit|_exit|_Exit|quick_exit)[ \t]*\(|" + _C_FATAL_CALLS),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #12170: call form (a `sleep` variable or string is no sleep), the timed waits and locks, the timers that defer a callback,
        # and the kernel's `msleep` / `mdelay` / `schedule_timeout`. An untimed `pthread_cond_wait` is concurrency's (2026-12-11).
        "thread_sleeps": re.compile(
            r"(?<![.>\w])(?<!int )(?<!void )(?<!long )(?:u|nano|clock_nano|thrd_|ms|ss)?sleep[ \t]*\("
            r"|(?<![.>\w])(?<!int )(?<!void )(?<!long )(?:pthread_(?:cond_timedwait|mutex_timedlock|rwlock_timed(?:rd|wr)lock|timedjoin_np)|cnd_timedwait|mtx_timedlock"
            r"|sem_timedwait|sigtimedwait|mq_timed(?:send|receive)|timer_settime|timerfd_settime|setitimer|u?alarm|uv_timer_start"
            r"|Sleep(?:Ex)?|usleep_range|[mun]delay|schedule_timeout(?:_\w{1,20})?)[ \t]*\("
            r"|(?<![.>\w])(?<!int )(?<!void )(?<!long )WaitFor(?:Single|Multiple)Objects?(?:Ex)?[ \t]*\((?![^;\n]{0,120}\bINFINITE\b)"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #9334: binary `&` and `|` count in operator position (after an operand: a non-keyword word or number, `]`, or `)`),
        # never `&&`/`||`, a compound `&=`/`|=` (the arms below), or an address-of (`return &x`, `f(a, &b)`, `= &c`,
        # a cast then `&x`: `)` needs a space after the `&`).
        "bitwise_ops": re.compile(
            r"<<|>>|\^|(?<![=!])~|<<=|>>=|&=|\|=|\^="
            r"|\b(?!(?:return|sizeof|case|goto|else|do)\b)\w+[ \t]*(?:&(?![&=])|\|(?![|=]))"
            r"|\][ \t]*(?:&(?![&=])|\|(?![|=]))"
            r"|\)[ \t]*(?:&(?![&=])[ \t]|\|(?![|=]))"
        ),
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(_C_SYNC_CALLS),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": re.compile(r"\b(const|constexpr|alignas|restrict)\b"),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(_C_RELEASE_CALLS, re.M),
        # 47. encapsulation (Private Scope: private/static/_name)
        # Physical Reality: Static functions/variables are internal/private to the translation unit.
        "encapsulation": re.compile(r"^[ \t]*static\b", re.M),
        # 48. listeners (Event Listeners / Observers)
        # #9604: bare `callback` / `handler` are identifiers, not registrations.
        "listeners": re.compile(r"\bon_event\b|" + _C_LISTENER_CALLS),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        # BUG FIX (Rule 10): `mock\(`/`fake\(` end in a literal `(` but
        # shared a trailing `\b` with word-ending siblings -- broke on
        # the truly-empty-argument call form (`mock()`), where the next
        # char after `(` is `)`, not a word char.
        "test_skip": re.compile(r"\b(?:IGNORE_TEST|test\.skip)\b" + _C_TEST_SKIPS),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (C Specifics) ---
        # auth_middleware (#3004): PAM's verification conversation, the POSIX
        # identity switches, and the Win32 logon/token queries. Call-anchored so
        # a comment-stripped mention or an identifier never counts.
        # #12170: the other POSIX privilege calls, a permission query with `access` (its `F_OK` form only asks whether the file exists), the
        # password-hash verification of libsodium, Kerberos and GSS-API credential checks, and a GRANT / REVOKE statement run through libpq.
        "auth_middleware": re.compile(
            r"\b(?:pam_authenticate|pam_acct_mgmt|pam_open_session|set(?:e|res)?uid|set(?:e|res)?gid|setgroups|initgroups|geteuid"
            r"|LogonUser[AW]?|CheckTokenMembership|crypto_pwhash(?:_\w{1,40})?_str_verify|krb5_verify_init_creds|gss_accept_sec_context)[ \t]*\("
            r"|\b(?:access|faccessat2?|eaccess|euidaccess)[ \t]*\([^;\n]{0,120}?\b[RWX]_OK\b"
            r"|\bPQexec(?:Params)?[ \t]*\([^,;\n]{1,60},[ \t]*\"[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        "serialization_parsing": re.compile(_C_SERIALIZATION),
        "regex_execution": re.compile(r"\b(regcomp|regexec|regfree)\b|" + _C_REGEX_CALLS),
        "time_date_logic": re.compile(
            # #9334: call-anchored (contract: "at its invocation"). A bare `time_t` declaration or cast is a type, not
            # a clock computation (28 of redis's 30 over-counted functions); the call that fills it (`time(`) counts
            r"(?<![.>\w])(?:clock_gettime|gettimeofday|(?:local|gm)time(?:_r)?|strftime|strptime|difftime|mktime"
            r"|timegm|ctime(?:_r)?|asctime(?:_r)?|time|clock)\s*\("
        ),
        # #12170: call form (the contract counts the invocation, so `struct socket *s`, an `.accept` field or a `pipe` variable is no site), the
        # socket and queue sends, named pipes, shared memory, and the D-Bus and XPC messages.
        "ipc_rpc_bridges": re.compile(
            r"(?<![.>\w])(?<!int )(?<!void )(?<!long )(?<!ssize_t )(?:fork|vfork|pipe2?|popen|mkfifo|socketpair|socket|bind|listen|accept4?|send|sendto|sendmsg|sendmmsg"
            r"|shmget|shmat|shm_open|mmap|msgget|msgsnd|mq_open|mq_(?:timed)?send|CreateNamedPipe[AW]?|CreatePipe)[ \t]*\("
            r"|\b(?:dbus_connection_send(?:_with_reply(?:_and_block)?)?|dbus_bus_get(?:_private)?)[ \t]*\("
            r"|\bxpc_connection_(?:create\w{0,20}|send_message\w{0,30})[ \t]*\("
            # RPC clients, a foreign call or library load, a spawned process, message-library sockets. A `*` or return type before the name is a prototype.
            r"|(?<![.>\w*])(?<!int )(?<!void )(?:clnt_create(?:_timed)?|clnt_call|svc_create|svc_register|ffi_call|dlm?open|dlsym|LoadLibrary(?:Ex)?[AW]?"
            r"|GetProcAddress|posix_spawnp?|zmq_socket|zmq_(?:msg_)?send|nn_socket|nn_send|ConnectNamedPipe)[ \t]*\("
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation form -- a sysfs/registry/conf-file write is ordinary
        # file I/O (io's), indistinguishable from a data write at the language
        # layer.
        "system_config_mutation": None,
        # #3072: state_mutation is the file-level most expensive C rule and
        # every arm requires `=`, `++`, or `--` on the match's own line --
        # sweep only the lines that contain one (the #3063 var-decl gate,
        # generalized). Eligibility is re-proven from the pattern at cache
        # build (rule_prefilter.build_line_gate); an edit that breaks
        # line-locality demotes the rule to whole-segment, never miscounts.
        "_line_gates": ("state_mutation",),
    },
}
