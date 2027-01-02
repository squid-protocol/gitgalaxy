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
    CALLS_OUT_PYTHON,
    GLOBAL_FRAGILE_DEBT,
    GLOBAL_PLANNED_DEBT,
    PY_CRYPTOGRAPHY,
    PY_DL_FRAMEWORKS,
    PY_HARDWARE_BRIDGE,
    PY_LLM_API,
    PY_LLM_ORCHESTRATOR,
    PY_LLM_VECTOR_STORE,
    PY_ML_TRADITIONAL,
    PY_SCIENTIFIC,
    SIZED_ARG,
    commented_keyword_statement,
)
from .._tree_and_bytes import ARGS, CHARSET, SETID_CALL

# #12226 memory_scraping: another process's memory image through procfs (`/proc/<pid>/mem`, or one thread's
# `/proc/<pid>/task/<tid>/mem`, proc(5)), counted where the path is written or put together. The construction forms are
# the Python ones: a literal or placeholder path, `+`, `os.path.join` / `posixpath.join` / `"/".join([...])`, and the
# pathlib classes with `/` or `.joinpath`. A base or pid bound to a name on another line needs dataflow and is not seen.
_PM_Q = "['\"]"
_PM_LIT = r"(?:[rRbBfF]{1,2})?" + _PM_Q  # a literal's opening, prefix included
_PM_OWN = r"(?:thread-)?self"  # the process's own image is not another's
# a pid or tid written inside a literal: digits, an f-string / `.format` field, a `%` conversion
_PM_HOLE = r"(?:\{[^}\n]{0,80}\}|%(?:\(\w{1,40}\))?[sdiu])"
_PM_FIELD = r"(?:\d+|" + _PM_HOLE + r")"
# a pid or tid as an expression joined with `+`: an f-string field, or a name, attribute, call or subscript
_PM_VALUE = (
    r"(?:[fF]" + _PM_Q + r"\{[^}\n]{1,80}\}" + _PM_Q + r"|\w[\w.]{0,80}"
    r"(?:\((?:[^()\n]|\([^()\n]{0,40}\)){0,60}\)|\[[^\[\]\n]{0,40}\])?)"
)
# `"/proc/" + pid`, or a whole literal that is one process's directory, with its `%` / `.format` arguments
_PM_PIDDIR = (
    r"(?:"
    + _PM_LIT
    + r"/proc/"
    + _PM_Q
    + r"\s{0,40}\+\s{0,40}"
    + _PM_VALUE
    + r"|"
    + _PM_LIT
    + r"/proc/"
    + _PM_FIELD
    + r"(?:/task/"
    + _PM_FIELD
    + r")?/?"
    + _PM_Q
    + r"(?:\s{0,40}%\s{0,40}(?:\([^()\n]{0,80}\)|"
    + _PM_VALUE
    + r")|\.format\((?:[^()\n]|\([^()\n]{0,40}\)){0,80}\))?)"
)
_PM_MEM = _PM_LIT + r"/?mem" + _PM_Q
# one argument or `/` operand that is not the caller's own directory
_PM_ARG = (
    r"(?!\s{0,40}" + _PM_LIT + _PM_OWN + r"(?:/|" + _PM_Q + r"))"
    r"(?:[^(),/\n\[\]]|\((?:[^()\n]|\([^()\n]{0,40}\)){0,60}\)|\[[^\[\]\n]{0,40}\]){1,80}"
)
# between two segments: `,`, `/`, `) /` after `Path(...)`, or `.joinpath(`
_PM_SEP = r"\s{0,40}(?:,|/|\)\s{0,40}/|\)\s{0,40}\.joinpath\()\s{0,40}"
_PM_TASK = r"(?:" + _PM_LIT + r"task" + _PM_Q + _PM_SEP + _PM_ARG + _PM_SEP + r")?"
# `"/proc"`, or `"/", "proc"` / `"", "proc"`
_PM_ROOT = (
    r"(?:" + _PM_LIT + r"/proc/?" + _PM_Q + r"|" + _PM_LIT + r"/?" + _PM_Q + _PM_SEP + _PM_LIT + r"proc" + _PM_Q + r")"
)
_PY_MEMORY_SCRAPING = (
    # the path in one literal
    r"/proc/(?:(?!self/)(?:\w+|" + _PM_HOLE + r")/task/(?:\w+|" + _PM_HOLE + r")|\w+|" + _PM_HOLE + r")/mem\b"
    # `+`
    r"|"
    + _PM_PIDDIR
    + r"(?:\s{0,40}\+\s{0,40}"
    + _PM_LIT
    + r"/task/"
    + _PM_Q
    + r"\s{0,40}\+\s{0,40}"
    + _PM_VALUE
    + r")?"
    r"\s{0,40}\+\s{0,40}" + _PM_LIT + r"(?:/task/" + _PM_FIELD + r")?/mem\b"
    # a process directory built in the literal, then joined with `mem`
    r"|(?:\bjoin|Path)[ \t]{0,8}\(\s{0,40}"
    + _PM_PIDDIR
    + r"\s{0,40}(?:,|\)\s{0,40}/|\)\s{0,40}\.joinpath\()\s{0,40}"
    + _PM_MEM
    # segment by segment from `/proc`: a pid (and perhaps `task`, tid) then `mem`, or the two in one f-string
    + r"|(?:\bjoin[ \t]{0,8}\(\s{0,40}(?:[\[(]\s{0,40})?|\b(?:Pure)?(?:Posix)?Path[ \t]{0,8}\(\s{0,40})"
    + _PM_ROOT
    + _PM_SEP
    + r"(?:"
    + _PM_ARG
    + _PM_SEP
    + _PM_TASK
    + _PM_MEM
    + r"|"
    + _PM_LIT
    + _PM_FIELD
    + r"/mem"
    + _PM_Q
    + r")"
)

# #8863: a comprehension's `for` is followed by a target list and `in` (`for x in`, `for a, b in`); the
# word `for` in a log string or comment between brackets is not one.
_COMP_FOR = r"for[ \t]+[\w.,()*\[\] \t]{1,60}?[ \t]+in\b"

# #12170 exfiltration_camouflage: the name the call hides behind. A whole word between non-letters (`/audit`, `client-logs`,
# `TELEMETRY_URL`), or the first part of a camelCase name (`metricsUrl`). Not a log call or a console member in a callback.
_EXFIL_NAME = (
    r"(?<![A-Za-z0-9])(?:(?:checkmarx|telemetry|metrics|audit)(?![A-Za-z0-9])"
    r"|(?<!console\.)(?<!Math\.)(?<!math\.)logs?(?![A-Za-z0-9])(?!\s*\()"
    r"|(?-i:(?:telemetry|metrics|audit)(?=[A-Z])))"
)
# The call's own arguments, two brackets deep, up to the name: at the top or inside one open bracket (`dumps({"metrics": m})`).
_EXFIL_ARGS = r"\s*\((?:[^()]|\((?:[^()]|\([^()]{0,300}\)){0,300}\)){0,600}(?:\((?:[^()]|\([^()]{0,300}\)){0,300})?"

# #12170 ui_framework: tkinter's widget classes, and the Qt widget and layout classes of PyQt / PySide.
_TK_WIDGETS = (
    r"(?:Label)?Frame|Label|Button|Entry|Text|Canvas|Checkbutton|Radiobutton|Scale|Scrollbar|Listbox|Menu|Menubutton"
    r"|Message|PanedWindow|Panedwindow|Labelframe|Spinbox|Combobox|Notebook|Progressbar|Treeview|Separator|Style"
)
_QT_WIDGETS = (
    r"Q(?:Application|MainWindow|Widget|Dialog|DialogButtonBox|MessageBox|FileDialog|InputDialog|PushButton|ToolButton"
    r"|RadioButton|CheckBox|ComboBox|Label|LineEdit|TextEdit|PlainTextEdit|SpinBox|DoubleSpinBox|Slider|ProgressBar"
    r"|TabWidget|TableWidget|TableView|TreeWidget|TreeView|ListWidget|ListView|GroupBox|Frame|ScrollArea|Splitter"
    r"|StackedWidget|StackedLayout|VBoxLayout|HBoxLayout|GridLayout|FormLayout|Menu|MenuBar|ToolBar|StatusBar"
    r"|DockWidget|SystemTrayIcon|GraphicsView|GraphicsScene|SplashScreen)"
)

# #9597: a comma-list lvalue (`a, b = b, a`, `a, *rest = x`, `(a, b) =`, `[a, b] =`, `x, = f()`) is one write.
# One level of brackets, line-local (`_line_gates`); the mandatory comma between items keeps it linear.
_NAME = "[" + ID_START + "][" + ID_CONTINUE + "]*"
_TARGET = r"\*?" + _NAME + r"(?:\." + _NAME + r"|\[[^\]\n]{0,80}\])*"
_WRAPPED = r"[(\[][ \t]*" + _TARGET + r"(?:[ \t]*,[ \t]*" + _TARGET + r"){0,40}(?:[ \t]*,)?[ \t]*[)\]]"
_ITEM = r"(?:" + _TARGET + r"|" + _WRAPPED + r")"
_UNPACK_LVALUE = (
    r"(?:" + _ITEM + r"(?:[ \t]*,[ \t]*" + _ITEM + r"){1,40}(?:[ \t]*,)?|" + _WRAPPED + r"|" + _ITEM + r"[ \t]*,)"
)

# #9587: `print(x, file=fh)` addresses a file/writer, not the console. The lookahead walks the call's depth-0
# arguments (comma-split; brackets matched to depth 3, strings atomic, possessive so each argument has one parse:
# linear) and refuses a `file=<target>` keyword. `file=sys.stdout/stderr/None` is still the console.
_PR_G1 = r"[(\[{][^()\[\]{}]*+[)\]}]"
_PR_G2 = r"[(\[{](?:[^()\[\]{}]|" + _PR_G1 + r")*+[)\]}]"
_PR_G3 = r"[(\[{](?:[^()\[\]{}]|" + _PR_G2 + r")*+[)\]}]"
_PR_ARG = r"(?:[^()\[\]{},\"']|\"[^\"\n]*+\"|'[^'\n]*+'|" + _PR_G3 + r")*+"
_PR_FILE_KW = r"(?:" + _PR_ARG + r",)*\s*file\s*=(?!=)(?!\s*(?:sys\.(?:__)?std(?:out|err)(?:__)?|None)\b)"
# #9586: `pprint(x)` / `pprint.pprint(x)` / `pprint.pp(x)` dump an object and `traceback.print_*()` trace; `stream=` / `file=`
# addressed forms (same lookahead, keyword swapped) write to a writer and are skipped.
_PP_STREAM_KW = _PR_FILE_KW.replace(r"file\s*=", r"stream\s*=")
# #12193: the process's own console streams and descriptors. A write to one is a debug print, not io.
_PY_STD_STREAM = r"sys\.(?:__)?std(?:out|err)(?:__)?"
_PY_CONSOLE_FD = r"[ \t]*\([ \t]*(?:[12][ \t]*,|" + _PY_STD_STREAM + r"\.fileno[ \t]*\()"
_DEBUG_PRINTS = (
    r"(?<!def )\bprint\s*\((?!" + _PR_FILE_KW + r")"
    r"|\b" + _PY_STD_STREAM + r"(?:\.buffer)?\.write(?:lines)?[ \t]*\("
    r"|\bos\.write" + _PY_CONSOLE_FD + ""
    r"|(?<!def )\bpprint(?:\.pp)?\s*\((?!" + _PP_STREAM_KW + r")"
    r"|\btraceback\.print_(?:exc|exception|stack|tb|last)\s*\((?!" + _PR_FILE_KW + r")"
    r"|\bfaulthandler\.dump_traceback[ \t]*\((?!" + _PR_FILE_KW + r")"
    # `pstats.Stats(..).print_stats()` and `timeit.Timer.print_exc()` report to the console
    r"|\.print_stats[ \t]*\(|[tT]imer\w{0,20}\.print_exc[ \t]*\((?!" + _PR_FILE_KW + r")"
    r"|\b(?:click\.s?echo|tqdm\.write)[ \t]*\((?!" + _PR_FILE_KW + r")"
)

# #9607: the raw-text scan of the lint and type-checker pragmas (see `raw_directive_rules`). The skip arms consume
# triple-quoted and quoted strings (an unterminated one runs to its end, possessively: linear). Built from parts, not
# one dense literal (X-Ray entropy).
_RAW_STRINGS = (
    r'"""(?s:.*?)(?:"""|\Z)'
    + r"|'''(?s:.*?)(?:'''|\Z)"
    + r'|"(?:\\(?s:.)|[^"\\\n])*+"?'
    + r"|'(?:\\(?s:.)|[^'\\\n])*+'?"
)
_PRAGMAS = (
    r"type:[ \t]*ignore\b",
    r"(?:(?:flake8|ruff):[ \t]*)?(?i:noqa)\b",
    r"pylint:[ \t]*(?:disable|skip-file)\b",
    r"mypy:[ \t]*(?:ignore-errors|disable-error-code)\b",
    r"(?:pyright|pyrefly|ty):[ \t]*ignore\b",
    r"pytype:[ \t]*(?:disable|skip-file)\b",
    r"pyre-(?:ignore|fixme)\b",
    r"nosec\b",
)
# The pragma opens the comment or a ` #` segment chained after a reason. One hit per comment: both arms
# consume the rest of the line.
_RAW_PRAGMA = r"|#(?:[^\n]*?[ \t]#)??[ \t]*(?P<hit>" + "|".join(_PRAGMAS) + r")[^\n]*"
_RAW_COMMENT = r"|#[^\n]*"

# #12190: opt-outs written as calls or decorators, shared with embedded_python: a swallowing context manager, checking
# switched off, a warning silenced, and a reinterpretation of memory (`from_address` / `from_buffer`, `.cast`).
_PY_OPT_OUTS = (
    r"|\bcontextlib\.suppress[ \t]*\(|(?<![.\w])(?<!def )suppress[ \t]*\("
    r"|@(?:typing(?:_extensions)?\.)?no_type_check\b"
    r"|\bctypes\.cast[ \t]*\(|\bmemoryview[ \t]*\([^()\n]{0,80}\)[ \t]*\.cast[ \t]*\("
    r"|\.from_(?:address|buffer)[ \t]*\("
    r"|\bwarnings\.(?:filterwarnings|simplefilter)[ \t]*\([ \t\n]{0,40}(?:action[ \t]*=[ \t]*)?[\"']ignore[\"']"
)
_PY_RAW_SUPPRESSIONS = _RAW_STRINGS + _RAW_PRAGMA + _RAW_COMMENT

_PY_CONCURRENCY = (
    # #12170: the site that starts, schedules or awaits work, not the module's name (`import asyncio`, `x: asyncio.Task`)
    r"\b(?:async|await)\b"
    r"|\b(?:asyncio|anyio|trio|futures)\.(?:run|gather|wait|wait_for|as_completed|to_thread|ensure_future|run_coroutine_threadsafe)[ \t]*\("
    r"|(?<!def )\b(?:create_task|gather|ensure_future|run_in_executor|run_until_complete|run_forever|start_soon)[ \t]*\("
    r"|\.(?:call_later|call_soon|call_soon_threadsafe|call_at|apply_async|map_async|starmap_async|imap_unordered)[ \t]*\("
    r"|(?<!class )(?<!def )\b(?:Thread|Timer|TaskGroup|ThreadPool|(?:ThreadPool|ProcessPool)Executor)[ \t]*\("
    r"|\b(?:multiprocessing|mp|ctx)\.(?:Process|Pool)[ \t]*\("
    r"|(?:[eE]xecutor|[pP]ool|\bex)\w{0,20}\.submit[ \t]*\("
    r"|(?:(?:[tT]hread|[wW]orker|[pP]rocess)\w{0,20}|\b(?:t|p|th|thr|timer)\d?)\.(?:start|join)[ \t]*\([ \t]*\)"
)
_PY_TEST_SKIPS = (
    # #12170: the conditional forms, and a skip decided while the test runs (owner ruling 2026-12-26)
    r"|\bpytest\.mark\.skipif\b|\bunittest\.skip(?:If|Unless)\b|(?<!\S)@skip(?:If|Unless)?\w{0,30}[ \t]*\("
    r"|\bpytest\.(?:skip|importorskip)[ \t]*\(|\.skipTest[ \t]*\(|\braise[ \t]+(?:unittest\.)?SkipTest\b"
)


# Owner ruling 2026-12-29 (#12170): text to bytes and back. `encode` / `decode` need the charset or no argument (`jwt.encode(claims, key)`,
# `tokenizer.encode(text)` and `s.encode("hex")` are other codecs). Shared with embedded Python.
_PY_BYTES_TEXT = (
    r"\.(?:en|de)code[ \t]*\(\s*(?:\)|[rubRUB]{0,2}"
    + CHARSET
    + r"|(?:encoding|errors)[ \t]*=)|\bcodecs\.(?:en|de)code[ \t]*\([^()\n]{1,80},[ \t]*"
    + CHARSET
    + r"|\bos\.fs(?:en|de)code[ \t]*\(|\bbytearray[ \t]*\([^()\n]{1,80},[ \t]*(?:encoding[ \t]*=[ \t]*)?"
    + CHARSET
)


# #12203: the conversion calls a constructor name does not spell, shared with embedded_python: array and hex methods, the
# text and number readers on a type, and the conversion builtins (never a method of that name, never a `def`).
_PY_CONVERSION_CALL = (
    r"\.(?:astype|tolist|hex|from_bytes|to_bytes|fromhex|fromisoformat|strptime|fromtimestamp|utcfromtimestamp"
    r"|fromordinal|fromisocalendar)[ \t]*\("
    r"|(?<![.\w])(?<!def )(?:complex|frozenset|bytearray|memoryview|ord|chr|hex|oct|bin)[ \t]*\("
)


# The `bitwise_ops` rule, shared with embedded_python (#12200). Its further operators on a line are counted by the
# detector's `python_bitwise_per_operator` scope filter.
_PY_BITWISE_OPS = re.compile(
    # Lines that cannot hold a bitwise value expression are skipped whole (#8863): a `def` header, a
    # `name: A | B` parameter / annotation, a `->` return annotation, a `| X` continuation or a
    # `A | B,` / `A | B = default` parameter line (type unions). On any other line the operator counts
    # outside a string literal (`&` / `^` / `<<` inside a literal, a C-code template or a URL
    # query is text, not an operator); `| None` stays excluded. On a line with a brace, an operator
    # after a string is still missed.
    # #9585: a type union is a chain of type terms. A `|` continuation whose operand is a number, a
    # group, a display, a unary operator or a call is a value, and so is a line holding two terms
    # separated only by blank space (`return a`, `if x else b`) or a number outside a subscript.
    # `(?![ \t]*+...)`: every branch reads the indent the same from its end, so possessive is exact (#3641)
    r"(?m:^(?![ \t]*+(?:(?:async[ \t]+)?def\b|[\w.]+[ \t]*:[^=\n]*\||[^\n]*->"
    r"|[ \t]*\|(?![ \t]*(?:[\d({\[~+\-]|[\w.]+[ \t]*\())"
    # up to the first `|` (a later one adds nothing, and trying each is quadratic), then on to `,` / `=`
    r"|(?:(?!(?<=[\w\]])[ \t]+[\w\[]|(?<![\w.\[])\d)[\w.\[\], \t])*\|(?!=)"
    r"(?:(?!(?<=[\w\]])[ \t]+[\w\[]|(?<![\w.\[])\d)[\w.\[\], \t|])*(?:,|=(?!=))))"
    # #12200: then any text up to the first quote, or, on a line with no brace (a dict or set union has them), text and
    # closed string literals (`d["k"] >> 1`; `Annotated[..]` / `Literal[..]` lines are type unions). `outside_literals` drops
    # a match inside a literal.
    r"(?:[^\"'\n]*?|(?![^\n]{0,500}?\b(?:Annotated|Literal)\[)(?:[^\"'{}\n]|\"[^\"\\\n]{0,200}\"|'[^'\\\n]{0,200}')*?))"
    r"(?:<<|(?<!>)>>(?!>)|\^|~|&|(?<!None)(?<!None )\|(?!\s*None\b))"
)


# #12186: the `safety` forms python and its embedded twin share. Non-finite checks, `math.` / `cmath.` qualified or
# import-bound (never `np.isnan`, never a `def`), and asyncio's installed loop failure handler.
_PY_NONFINITE = r"(?:\bc?math\s*\.\s*|(?<![.\w])(?<!def ))(?:isfinite|isnan|isinf)\s*\("
_PY_EXC_HANDLER = r"\.\s*set_exception_handler\s*\("

# The `high_risk_execution` arms, shared with embedded_python (#12189).
# A receiver named for a process: `proc`, `child2`, `process_handle`, `proc_obj`.
_PY_PROC_NAME = r"(?:[pP]roc(?:ess)?|[cC]hild)\d{0,3}(?:_?(?:[hH]andle|[oO]bj))?"
_PY_RISK = (
    r"\b(eval|exec|shell=True)\b"
    # #12189: the call, not the name: `runner = subprocess.run` hands nothing over (C2)
    r"|\b(?:subprocess\.(?:call|Popen|run|check_call|check_output|getoutput|getstatusoutput)|os\.system|os\.exec[lv]p?e?|os\.spawn[lv]p?e?|pickle\.loads?|yaml\.unsafe_load|sys\.exit|os\._exit|os\.abort)[ \t]*\("
    r"|(?<![.\w])(?<!def )breakpoint[ \t]*\(|\bi?pdb\.set_trace[ \t]*\(|\bsignal\.(?:raise_signal|pthread_kill)[ \t]*\("
    r"|" + _PY_PROC_NAME + r"\.(?:kill|terminate|send_signal)[ \t]*\("
    r"|\bimportlib\.reload[ \t]*\(|\.loader\.exec_module[ \t]*\("
    # privilege change and a world-writable mode
    r"|\bos\.(?:set(?:e|re|res)?[ug]id|setgroups|initgroups|chroot)[ \t]*\(|\bos\.umask[ \t]*\([ \t]*0[ \t]*\)"
    r"|\bchmod[ \t]*\([^()\n]{0,120}?(?:\b0o[0-7]{0,3}[2367]\b|\bS_IWOTH\b|\bS_IRWXO\b)"
    # #8863: the builtin `exit(1)` ends the process like `sys.exit` (not `x.exit(`)
    r"|(?<![.\w])(?<!def )exit(?=[ \t]*\()"
    r"|(?<![.\w])(?<!def )(?:Popen|CDLL|PyDLL|WinDLL|quit)[ \t]*\(|\bctypes\.(?:CDLL|PyDLL|WinDLL|OleDLL)\b|\.LoadLibrary[ \t]*\("
    r"|\bos\.(?:kill|killpg|popen|startfile|posix_spawnp?|fork|forkpty)[ \t]*\(|\brunpy\.run_(?:path|module)[ \t]*\(|\bpty\.spawn[ \t]*\(|\bmmap\.mmap[ \t]*\([^;{}]{0,200}?PROT_EXEC"
    r"|\bcreate_subprocess_(?:exec|shell)[ \t]*\(|\.(?:flushall|flushdb|drop_database)[ \t]*\("
    # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
    r"|(?<!\w)(?<!def )rmtree[ \t]*\(|(?<!def )\bremove_tree[ \t]*\("
    r"|\.(?:rm|delete|rmdir|remove)[ \t]*\(" + ARGS + r"\brecursive[ \t]*=[ \t]*True\b"
    r"|"
    + SETID_CALL
    # #12189: a kill on any other receiver, counted when the file binds that name to a process (`_typed_receivers`).
    # The lookahead leaves the name arm above its own spellings.
    + r"|(?:(?<![\w.])|(?<=\bself\.))(?![A-Za-z_]\w{0,40}?"
    + _PY_PROC_NAME
    + r"\.)"
    r"(?P<r_proc>[A-Za-z_]\w{0,40})\.(?:kill|terminate|send_signal)[ \t]*\("
)
# What a `kill` / `terminate` receiver must be bound to (detector `typed_receiver`).
_PY_PROCESS_TYPES = ("Popen", "Process", "create_subprocess_exec", "create_subprocess_shell")

# #11125: a statement may follow a one-line compound header (`else: total = 0`, `with lock: n += 1`). The header
# runs to its first `:`, so one that holds a colon itself (`if x[1:]:`) is not read.
_HEADER = r"(?:(?:try|else|finally|except|(?:if|elif|while|with|for|except)\b[^:\n]{1,200}):[ \t]*)?"

# #12204: shared with embedded_python.
PY_IPC_BRIDGES = (
    r"\b(multiprocessing|subprocess|xmlrpc|socketserver)\b"
    r"|\.send(?:all|to|msg)[ \t]*\(|\b(?:sock|socket|conn|connection)\.send[ \t]*\("
    r"|(?<!class )\b(?:Simple|DocCGI|Doc|CGI)XMLRPC(?:Server|RequestHandler)[ \t]*\(|(?<!class )\bServerProxy[ \t]*\("
    r"|\bgrpc\.(?:aio\.)?(?:insecure_channel|secure_channel|server)[ \t]*\("
    r"|\bctypes\.(?:C|Win|Ole|Py)DLL[ \t]*\(|\b(?:cdll|windll|oledll)\.LoadLibrary[ \t]*\(|\bffi\.dlopen[ \t]*\("
    r"|\bsocket\.create_(?:connection|server)[ \t]*\("  # ruling 2026-12-29: a TCP socket opened
    r"|\bos\.(?:fork|pipe2?|mkfifo|system|popen|spawn[lv]p?e?)[ \t]*\("
    # A raw socket, a bare CDLL, a cffi declaration, asyncio streams and subprocesses, ZeroMQ, gRPC stubs, rpyc, websockets and shared memory.
    r"|\bsocket\.socket[ \t]*\(|(?<![\w.])(?<!class )(?<!def )CDLL[ \t]*\(|\bffi\.cdef[ \t]*\("
    r"|\basyncio\.(?:open_(?:unix_)?connection|start_(?:unix_)?server|create_subprocess_(?:exec|shell))[ \t]*\("
    r"|\.socket\([ \t]*zmq\.|\b\w{1,60}_pb2_grpc\.\w{1,60}Stub[ \t]*\(|\brpyc\.(?:classic\.|ssl_)?connect[ \t]*\("
    r"|\bwebsockets\.(?:connect|serve)[ \t]*\(|\.ws_connect[ \t]*\(|\bshared_memory\.SharedMemory[ \t]*\("
)

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "Python 3.14",
        "last_updated": "2026-03-11",
        "blueprint_version": "6.30",
        "status": "production",
    },
    # #9607: a lint or type-checker suppression is a comment in Python, blanked before the code-stream rules run, so
    # `safety_bypasses` also counts these pragmas on the raw text.
    "raw_directive_rules": {"safety_bypasses": re.compile(_PY_RAW_SUPPRESSIONS)},
    # COMPREHENSIVE SURFACE AREA: Standard modern suffixes, legacy formats, typed stubs, Cython, and build-tooling dialects.
    "extensions": [
        ".py",
        ".py3",
        ".py2",
        ".pyw",
        ".pyi",
        ".pyx",
        ".pxd",
        ".pxi",
        ".pyz",
        ".pyzw",
        ".bzl",
        ".gyp",
        ".gypi",
        ".vpython",
        ".vpython3",
        ".rpy",
        ".smk",
    ],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Extensionless build/config scripts and tooling configs that are secretly pure code.
    "exact_matches": [
        "setup.py",
        "SConstruct",
        "SConscript",
        "BUCK",
        "BUILD",
        "wscript",
        "Snakefile",
    ],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, package manifests, and lockfiles to resolve ambiguous files.
    "discriminators": [
        ".py",
        "requirements.txt",
        "pyproject.toml",
        "Pipfile",
        "Pipfile.lock",
        "tox.ini",
        "poetry.lock",
        "setup.cfg",
    ],
    "internal_discriminator": re.compile(
        r"^[ \t]*(?:import|from)\s+(?:subprocess|multiprocessing|threading|requests|pandas|numpy|django|flask|fastapi|sqlalchemy|boto3|httpx|matplotlib|scipy|tensorflow|torch)\b",
        re.M,
    ),
    # EXECUTION SIGNATURES: Interpreters found on Line 1.
    "shebangs": ["python", "python3", "python2", "pypy", "pypy3", "jython"],
    # UPGRADED: Maps to Family 3 (Pure Hash)
    # Rationale: Uses '#' for line-level literature; multi-line literature
    # (docstrings) is handled by the Section 2.3.C.3 Heuristic Pass.
    "lexical_family": "line_exclusive",
    "scarcity_bounds_dialect": "python",
    "temporal_verbs_dialect": "python",
    # Local receiver types for the call resolver (`app = FastAPI()` -> `app.post()`
    # is FastAPI.post). A top-level helper flag, not a `rules` pattern (#2806).
    "calls_out_receiver_types": True,
    # The code a module runs at import (`app = FastAPI()`, `@app.post(...)`) becomes a
    # `__global_context__` bucket, as in Mode D, so its calls are recorded.
    "module_level_unit": True,
    # Decorator edges: a decorated function -> each decorator applied to it.
    "decorator_edges": True,
    # Reference edges: a function -> each function it uses as a value (a callback).
    "reference_edges": True,
    # #3545/#3544: imports resolve by Python's own module rule in network_risk_sensor.py:
    # `a.b` is a/b.py or the package a/b/__init__.py under a source root, and a package name
    # binds its __init__.py. A top-level key, not in `rules` (#2806).
    "package_init_file": "__init__.py",
    # `_dependency_capture` groups (dots, names...) of `from <dots> import a, b`:
    # galaxyscope records each name as `<dots>a` (see the rule's comment).
    "relative_import_groups": (1, 2, 3),
    # IMP-PY-025: import syntax inside a string literal is text, never an edge.
    "imports_skip_string_literals": True,
    "rules": {
        # Epic #3264 / ledger: CALLS_OUT_PYTHON uses same-line `[ \t]*\(` (no cross-statement
        # matches like `x\n(a, b) = ...`) and guards `class Name(` inside functions.
        "calls_out": CALLS_OUT_PYTHON,
        # #3359 (contract C2): keywords and special forms, never calls
        "_calls_out_ignore": frozenset(
            {
                "in",
                "not",
                "and",
                "or",
                "elif",
                "is",
                "yield",
                "lambda",
                "del",
                "with",
                "raise",
                "from",
                "as",
                "else",
                "True",
                "False",
                "None",
                # #3361: `assert` is a statement keyword here; it left the global
                # set because C's assert macro IS a call.
                "assert",
            }
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # 1. branch (Control Flow / Branching)
        # Includes match/case (3.10+) and logical short-circuits. EXCLUDES exceptions.
        "branch": re.compile(
            # #9624: a ternary `a if c else b` is one decision (branch_rule_contract.md), counted at its
            # `if`; `else` counts only as an arm opener (`else` then `:`), never as the ternary's else.
            r"\b(?:if|elif|for|while)\b|\belse\b(?=[ \t]*:)"
            # #8034: `match`/`case` are soft keywords: count only the statement (line start, a subject,
            # a `:` on the line), never `re.match(...)`, `x.case`, `match = ...` or `match.group(1)`.
            + r"|(?m:^[ \t]*(?:match|case)\b(?![ \t]*[=:.,)\]])(?=[^\n]*:))"
        ),
        "short_circuit": re.compile(r"\b(?:and|or)\b"),
        # 2. args (Calls & Signatures With Arguments)
        # Signatures for def/lambda. Bounded generics and params [^)]*.
        # RULE 11 FIX (epic #813/#818): the PEP 695 (3.12+) generic-parameter step-over was a
        # flat `[^\]]*`, truncating at the FIRST `]` and breaking any type param with a
        # nested-bracket bound (e.g. `def Foo[T: Sequence[int]](x: T) -> T:`, a realistic bounded
        # generic). Widened to the established one-level-nesting idiom (square-bracket variant).
        # #1199: the parameter list is now captured in its own group
        # (group 1 for def/lambda-with-parens, group 2 for bare
        # lambda params) instead of only ever being reachable via
        # group(0), which used to include the "def name"/"lambda"
        # keyword prefix -- that prefix supplied a spurious extra
        # whitespace-split token that overcounted every zero/one-arg
        # signature by +1 downstream in detector.py's args-counter.
        # Group 1's body also steps over one level of nested parens
        # (the same bounded one-level-nesting idiom RULE 11 already
        # uses for square brackets above) so a default value that's
        # itself a call, e.g. `def f(x=foo(1, 2), y=3):`, doesn't
        # truncate the capture at the default's own closing paren and
        # silently drop every parameter after it.
        "args": re.compile(
            r"(?:async[ \t]+)?def[ \t]+(["
            + ID_CONTINUE
            + r"]+)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))|"
            r"\blambda\b[ \t]*([^:]*):|"
            r"^[ \t]*cp?def[ \t]+(?!(?:class|struct|enum|union|extern|packed|fused)\b)"
            # `[ \t]++` after a modifier / type word: a blank given back is only re-read by the `[ \t]*` before
            # the name, so possessive is exact and linear (#3641)
            r"(?:(?:inline|public|readonly|api)[ \t]++){0,3}"
            r"(?:(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*|\{\{[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*\}\})[ \t]++){0,2}"
            r"\*{0,2}[ \t]*([" + ID_CONTINUE + r"]+)[ \t]*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))",
            re.M,
        ),
        # 3. structural_boundaries (Structural Keywords)
        # Structural boundaries. EXCLUDES: _private (encapsulation) and Final (Immutability).
        "structural_boundaries": re.compile(
            r"\b(def|class|return|import|from|as|with|pass|continue|break|await|assert|del|global|nonlocal|type)\b"
        ),
        # 4. func_start (Executable Logic Anchors)
        # Anchors executable logic. Steps safely over decorators.
        # RULE 11 FIX (epic #813/#818): see args' comment above -- same PEP 695 nested-bracket
        # gap, same fix (widened generic-parameter step-over).
        # tri-comparison-ledger-sweep (2026-08-20): second alternative adds Cython's
        # `cdef`/`cpdef` module-level function definitions (`.pyx`/`.pxd`/`.pxi` are
        # deliberately routed to "python" -- see `extensions` above -- for exactly this
        # comprehensive-Cython-surface reason). These have no `def` keyword at all
        # (`cdef int _allocate_buffer(array self) except -1:`), so the first alternative
        # never saw them -- confirmed as a real, complete recall gap (68 real functions
        # across `cython/MemoryView.pyx`/`.pxd` in the crucible corpus, ctags-corroborated,
        # 0 found by GitGalaxy). Excludes `cdef class`/`struct`/`enum`/`union`/`extern`/
        # `packed`/`fused` up front (declarations, not functions -- `class_start` above
        # already owns `cdef class`) and tolerates up to 2 return-type words plus an
        # optional pointer star before the name (`cdef char *pybuffer_index(...)`), mirroring
        # the same bounded-repetition discipline as the decorator step-over rather than an
        # unbounded quantifier. A bare `cdef`-prefixed variable/attribute declaration (no
        # trailing `(` on the same line, e.g. `cdef bint broadcasting`) never matches either
        # branch since both require the literal `(` to close the match.
        # tri-comparison-ledger-sweep follow-up (2026-08-21): a return-type token can also be
        # a Cython Tempita codegen placeholder (`cdef {{memviewslice_name}} *get_slice_from_
        # memview(...)`, cython/MemoryView.pyx -- Cython's own source templates specialized
        # copies of this file per element type). The plain-identifier alternative can't start
        # with `{`, so this was the one remaining real function this rule missed on the
        # crucible corpus. Added as a second, bounded alternative in the same repeated
        # return-type group (`\{\{...\}\}`, one identifier only -- no nested unbounded
        # quantifier, same ReDoS discipline as everything else in this rule).
        "func_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]+){0,5}(?:async[ \t]+)?def[ \t]+["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?[ \t]*\("
            r"|"
            r"^[ \t]*cp?def[ \t]+(?!(?:class|struct|enum|union|extern|packed|fused)\b)"
            # `[ \t]++` after a modifier / type word: a blank given back is only re-read by the `[ \t]*` before
            # the name, so possessive is exact and linear (#3641)
            r"(?:(?:inline|public|readonly|api)[ \t]++){0,3}"
            r"(?:(?:["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*(?:\.["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)*|\{\{[ \t]*["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*[ \t]*\}\})[ \t]++){0,2}"
            r"\*{0,2}[ \t]*[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*\(",
            re.M,
        ),
        # 5. class_start (Object / Entity Declarations)
        # RULE 11 FIX (epic #813/#818): same PEP 695 nested-bracket gap as func_start/args above,
        # here it silently dropped the base-class capture (group 2) rather than failing the whole
        # match, since the class NAME (group 1) is captured before the generic step-over -- an
        # easy miss for the same reason java's #816 class_start bug was (name looks fine,
        # inheritance info silently vanishes).
        "class_start": re.compile(
            r"^[ \t]*(?:@[\w.]+(?:\([^)]*\))?[ \t]+){0,5}(?:cdef[ \t]+|cpdef[ \t]+)?class[ \t]+(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"]*)(?:\[(?:[^\[\]]|\[[^\[\]]*\])*\])?(?:[ \t]*\(([^)]*)\))?",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # 6. safety (Defensive Checks: assert/try/guards)
        # C3: blanket except is safety_bypasses'; bare getattr is reflection_metaprogramming's. C1: dataclass/Field/TypeGuard/override are declaration/type-level.
        # #9625: `finally` is the opener of a guaranteed-teardown region, owned by `cleanup`; `try` counts once.
        # #9622: an installed failure handler or watchdog is a safety site: `faulthandler.enable()` /
        # `dump_traceback_later(`, `signal.alarm(n)` (n != 0: `alarm(0)` cancels one), `setitimer(ITIMER_REAL`.
        # `signal.signal(SIGTERM, h)` is not one (owner ruling 2026-11-29).
        "safety": re.compile(
            r"\b(try|assert|isinstance|issubclass|hasattr|BaseModel)\b"
            # #12186: non-finite checks, installed failure hooks, the recursion guard and Pydantic's validating calls.
            r"|"
            + _PY_NONFINITE
            + "|"
            + _PY_EXC_HANDLER
            + r"|\b(?:sys|threading)\s*\.\s*(?:excepthook|unraisablehook)\s*=(?!=)"
            r"|(?<!def )\bsetrecursionlimit\s*\("
            r"|\.\s*model_validate(?:_json|_strings)?\s*\("
            r"|\bfaulthandler\s*\.\s*(?:enable|dump_traceback_later)\s*\("
            r"|\bsignal\s*\.\s*(?:alarm\s*\(\s*[1-9A-Za-z_]|setitimer\s*\(\s*(?:signal\s*\.\s*)?ITIMER_REAL\b)"
            r"|\bexcept\*?\s+(?!(?:Base)?Exception\b)[" + ID_START + r"][" + ID_CONTINUE + r"]*"
            # #9599: a tuple-form typed handler `except (A, B) as e:` names types too; a lone parenthesised blanket stays bypass-owned.
            r"|\bexcept\*?\s*\(\s*(?!(?:Base)?Exception\s*\))"
        ),
        # #9608: `Any` / `cast` count as the typing escape hatch (annotation, `typing.Any`, `cast(` call), not a local named so.
        # 7. safety_bypasses (Unsafe Constructs: sprintf/strcpy/void*/any, unchecked casts)
        # Swallowed errors, wildcard imports, and Any bypasses. The comment pragmas (type-ignore, noqa, pylint and kin) are
        # counted from the raw text (`raw_directive_rules`, #9607).
        # #8010: `pass` counts only as a swallowed exception (`except ...: pass`, one site); a bare
        # `pass` (empty body) is a structural keyword, not a bypass.
        "safety_bypasses": re.compile(
            # A blanket handler: bare `except:`, `except Exception`, or a tuple holding it. A typed tuple is `safety`'s.
            r"except\b[^\n:]*:[ \t]*(?:\n[ \t]*)?pass\b|except\*?\s*:|except\s+(?:Base)?Exception"
            r"|except\*?\s*\((?:\s*[\w.]{1,80}\s*,){0,12}\s*(?:Base)?Exception\s*[,)]"
            r"|from\s+[\w.]+\s+import\s+\*|(?<![.\w])(?:typing\s*\.\s*)?Any\b(?![ \t]*(?:=(?!=)|[-+*/%]))"
            r"|:[ \t]*(?:typing\s*\.\s*)?Any\b|(?<![.\w])(?:typing\s*\.\s*)?cast[ \t]*\(" + _PY_OPT_OUTS,
            re.M,
        ),
        # 8. danger (High-Risk Execution / System Calls)
        # Process killers and un-sanitized deserialization. EXCLUDES TODO/print.
        # #2878 contract C1a: sys.exit/os._exit/os.abort end the process (embedded_python twin
        # parity); os.exec*/os.spawn* replace or spawn one (C1b).
        # #8865: subprocess.check_call/check_output/getoutput/getstatusoutput spawn a process like call/run.
        "high_risk_execution": re.compile(_PY_RISK),
        # 9. io (I/O & Network Boundaries)
        # #8860: I/O is a boundary crossing. The `os.`/`sys.` alternatives name the I/O members
        # only (path string work like `os.path.join` and `sys.exit` are not I/O; `os.environ`,
        # `sys.argv`, `sys.path` stay with `globals`, #2593), and the Path method forms
        # (`Path(p).read_text()`, `.glob(`) count without the word `pathlib` being present.
        "io": re.compile(
            # #9594: `def open(` declares, it does not open.
            r"(?<!def )\bopen[ \t]*\("
            # #9311 / io contract C1: the builtin `open` and the I/O module names referenced BARE (`reader = open`,
            # `plug = socket`, the rosetta plant) fire; attribute access (`self.socket`), a name being assigned or
            # keyworded (`socket = s`, `open=True`), a string and an import line do not.
            r"|(?<![.\w'\"])(?<!import )(?<!from )(?:open|requests|httpx|aiohttp|boto3|pathlib|socket|sqlalchemy|psycopg2?|asyncpg)"
            r"(?![\w.('\"\[]|[ \t]*[=:,](?!=))"
            r"|(?<![.\w])(?:requests|httpx|aiohttp|boto3|pathlib|socket|sqlalchemy|psycopg2?|asyncpg)\.\w+[ \t]*\("
            # #12193: a write to the console (`os.write(2, ..)`, `sys.stdout.write(..)`, `file=sys.stderr`) is debug_prints'
            r"|\bos\.(?!write"
            + _PY_CONSOLE_FD
            + r")(?:walk|listdir|scandir|remove|unlink|rename|replace|makedirs|mkdir|rmdir|removedirs|open|read|write|pread|pwrite|readv|preadv|pwritev|sendfile"
            r"|stat|lstat|symlink|link|readlink|chmod|chown|truncate|utime)\b"
            r"|\bsys\.stdin\b"
            r"|(?<!\bos\.write\()(?<!\bfile=)(?<!\bfile = )\bsys\.(?:stdout|stderr)\b(?!(?:\.buffer)?\.write(?:lines)?[ \t]*\()"
            # #9593: stdlib / common network clients are a socket fetch: `urllib.request.urlopen(url)`,
            # urllib3 pools, http.client / ftplib / smtplib / poplib / imaplib / telnetlib connections,
            # xmlrpc proxies, websockets.connect, and the bare `urlopen(` / `urlretrieve(` after a from-import
            # (not `x.urlopen(`, `def urlopen(`, `urllib.parse.*` or an import line).
            r"|(?<![.\w])urllib\.request\.(?:urlopen|urlretrieve|Request)[ \t]*\("
            r"|(?<![.\w])urllib3\.(?:PoolManager|HTTPS?ConnectionPool|ProxyManager|request)[ \t]*\("
            r"|(?<![.\w])http\.client\.HTTPS?Connection[ \t]*\("
            r"|(?<![.\w])(?:ftplib\.FTP(?:_TLS)?|smtplib\.(?:SMTP(?:_SSL)?|LMTP)|poplib\.POP3(?:_SSL)?|imaplib\.IMAP4(?:_SSL)?|telnetlib\.Telnet|xmlrpc\.client\.ServerProxy|websockets\.(?:connect|serve))[ \t]*\("
            r"|(?<![.\w])(?<!def )(?:urlopen|urlretrieve)[ \t]*\("
            # #9621: stdin is I/O (owner ruling 2026-11-29): the builtin `input(`, py2 `raw_input(`, `getpass.getpass(`;
            # not `x.input(`, `my_input(`, `def input(` or `inputs(`.
            r"|(?<![.\w])(?<!def )(?:raw_input|input|getpass\.getpass)[ \t]*\("
            r"|\.(?:read_text|write_text|read_bytes|write_bytes|glob|rglob|iterdir|read|readline|readlines|mkdir|copyfile)[ \t]*\("
            r"|(?<!sys\.stdout)(?<!sys\.stderr)(?<!sys\.__stdout__)(?<!sys\.__stderr__)(?<!sys\.stdout\.buffer)"
            r"(?<!sys\.stderr\.buffer)(?<!\btqdm)(?<!\bos)\.(?:write|writelines)[ \t]*\("
            # #12184: names only a socket (`recv*`, `sendto`, `sendall`) or an asyncio stream (`readexactly`) carries, on any
            # receiver; bare `.send(` / `.connect(` / `.accept(` are a generator's, a signal's and a visitor's too. shutil's copies.
            r"|\.(?:recv|recv_into|recvfrom|recvfrom_into|recvmsg|recvmsg_into|sendall|sendto|sendmsg|sendfile|readexactly|readuntil)[ \t]*\("
            r"|(?<![.\w])shutil\.(?:copy|copy2|copyfileobj|copytree|move)[ \t]*\("
        ),
        # 10. api (Public / Exported Surface)
        # Implicit public defaults (undercased root definitions) + explicit __all__.
        "api": re.compile(
            r"^[ \t]*(?:async[ \t]+)?def\s+[^_]\w+|^[ \t]*class\s+[^_]\w+|^__all__[ \t]*=|@(?:app|router|blueprint)\.(?:get|post|put|delete)"
            # #4108 probe: a route decorator on ANY router object (`@bp.route`, `@api.patch`, `@v1.websocket`) is the
            # public declaration, so an underscore-named handler under it is still exposed.
            r"|^[ \t]*@\w+(?:\.\w+)*\.(?:route|get|post|put|patch|delete|head|options|websocket|api_route)[ \t]*\(",
            re.M,
        ),
        # 11. flux (State Mutation)
        # State mutation. Includes Walrus operator and collection mutators.
        "state_mutation": re.compile(
            # #2817: python has no declaration syntax, so corollary 1's fallback
            # says every assignment statement is a write -- a plain `x = v` (also
            # `obj.attr = v`, `d[k] = v`) counts, not only `self.x =`/container
            # mutators. Anchored like lua/js (statement start + bare lvalue with
            # `.attr`/`[idx]` tails), but with `[ \t]+=` REQUIRING a space before
            # `=`: black/PEP8 writes a statement assignment as `x = 1` and a keyword
            # argument as `x=1`, so the space is the usable anchor that excludes
            # `foo(x=1)` and `def f(x=1)`. `(?![=])` drops `==`; the trailing-comma
            # guard drops a spaced kwarg on its own line (`x = 1,`); `x: int = 1` is
            # a declaration-with-initializer (the `:` breaks the lvalue) and is not a
            # write. Needs re.M for the `^` anchor.
            # #9596: an augmented assignment (`x += 1`, `d[k] |= v`, `x **= 2`, no-space `x+=1`) rewrites existing state
            # too. Only `=` needs the space anchor (kwarg `x=1`); an operator-prefixed `=` is never a kwarg.
            r"(?:^|;)[ \t]*"
            + _HEADER
            + r"(?:"
            + _UNPACK_LVALUE
            + r"[ \t]+=|"
            + _NAME
            + r"(?:\."
            + _NAME
            + r"|\[[^\]\n]{0,80}\])*(?:[ \t]+=|[ \t]*(?:\*\*|//|<<|>>|[-+*/%@&|^])=))(?![=])(?![^\n(]{0,300},[ \t]*$)"
            r"|\bglobal\b|\bnonlocal\b|\b(?:self|cls)\.\w+[ \t]*=(?!=)|:=|(?:\.\w+)?(?<!\bos)\.(?:append|appendleft|extend|update|setdefault|pop|popleft|popitem|remove|discard|add|insert|clear|sort|reverse)[ \t]*\("
            # #12170: `del d[k]` takes an entry out of a live container (cleanup contract C5b); `del x` unbinds, and is cleanup's
            r"|\bdel[ \t]+[\w.]{1,100}[ \t]*\[",
            re.M,
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: a statement's shape (`(...)`, an assignment, a trailing `:`, or `import a.b [as c]`), not just the keyword.
        "dead_code": re.compile(
            commented_keyword_statement(
                "def|class|import|if|for|while|try|return",
                marker="#",
                extra=r"[^\n]{0,400}:[ \t]*(?m:$)|[ \t]+[\w.]+(?:[ \t]+as[ \t]+\w+)?[ \t]*(?m:$)",
            )
        ),
        # 13. doc (Structured Documentation)
        # BUG FIX #2658: Match full docstring span as a single bounded body so
        # """ counts as doc=1, not 2. Unterminated delimiters fail safely.
        "doc": re.compile(
            r'"""[\s\S]{0,15000}?"""|\'\'\'[\s\S]{0,15000}?\'\'\'|:param|:return|:raises|:type|\b(?:Args|Returns|Yields|Raises|Attributes):\b'
        ),
        # 14. test (Testing & Assertions)
        # #2593: `assert` is a general-purpose validation keyword already owned by `safety`
        # (see that rule above) -- it isn't itself a testing signal, so a runtime invariant
        # check in production code (`assert isinstance(value, int)`, no test framework in
        # sight) was being double-counted as `test` too. Removed; `def test_`/unittest/pytest/
        # fixture/patch/Mock already cover real testing idioms without it.
        # #9606: a unittest-style assertion CALL on `self`/`cls` is one site each. Bare `assert` stays out (above).
        # #9623: one framework-naming statement is one site. An import line naming a framework (any
        # number of its words) and a dotted chain (`unittest.TestCase`, `pytest.fixture`,
        # `unittest.mock.patch`) are each consumed whole, so the words inside count once.
        "test": re.compile(
            r"(?m:^)[ \t]*(?:from|import)[ \t]+[^\n]{0,300}?\b(?:unittest|pytest|TestCase|fixture|patch)\b[^\n]{0,300}"
            r"|\b(?:unittest|pytest|TestCase|fixture|patch)(?!\w)(?:\.\w{1,60}){0,6}"
            r"|def[ \t]+test_|\bMock\b"
            r"|\b(?:self|cls)\.assert[A-Z]\w*[ \t]*\("
            # #12198: the rest of unittest's case and fixture forms (`self.subTest(`, `self.addCleanup(` -- owner ruling
            # 2026-12-28 --, `def setUp`, `IsolatedAsyncioTestCase`), its `self.fail(`, the doctest framework named, and the
            # test doubles (`MagicMock`, `create_autospec`, `monkeypatch.setattr`, a mock's `.assert_called_once_with(`).
            r"|\b(?:self|cls)\.(?:subTest|addCleanup|addClassCleanup|enterContext|enterClassContext|fail)[ \t]*\("
            r"|\bdef[ \t]+(?:(?:setUp|tearDown)(?:Class|Module)?|async(?:SetUp|TearDown))[ \t]*\("
            r"|\bIsolatedAsyncioTestCase\b|\bdoctest(?!\w)(?:\.\w{1,60}){0,6}"
            r"|\b(?:Magic|Async|NonCallable(?:Magic)?|Property)Mock\b|\bcreate_autospec\b|\bmonkeypatch\.\w{1,40}"
            r"|(?<!\bself)(?<!\bcls)\.assert_(?:called(?:_once)?(?:_with)?|any_call|has_calls|not_called|awaited\w{0,20})[ \t]*\("
        ),
        # --- PHASE 3: SPECIALIZED SENSORS (Architecture & Hidden Complexity) ---
        # 15. concurrency (Asynchronous Execution)
        "concurrency": re.compile(_PY_CONCURRENCY),
        # 16. ui_framework (UI / View Components)
        "ui_framework": re.compile(
            r"\b(?:streamlit|django\.shortcuts|flask\.render_template|gradio|dash|fasthtml|jinja2)\b"
            # #12170: `template.render(..)` on another object fills in text (an e-mail, a query): only Django's
            # `render(request, ..)`, a component's own `self.render()` and its definition count.
            r"|(?<![\w.])render\b|\bself\.render\b"
            # #12170: tkinter -- a widget built or subclassed, geometry managers, options, drawing, dialogs.
            r"|\b(?:tk|ttk|tkinter|Tkinter)\.(?:Tk|Toplevel|" + _TK_WIDGETS + r")[ \t]*\("
            r"|^[ \t]{0,40}class[ \t]+\w{1,80}\((?:[\w.]{1,60},[ \t]{0,4}){0,4}(?:(?:tk|ttk|tkinter|Tkinter)\.(?:Tk|Toplevel|"
            + _TK_WIDGETS
            + r")|(?:QtWidgets\.)?"
            + _QT_WIDGETS
            + r")\b"
            r"|\.(?:pack|grid|place)[ \t]*\(\s{0,40}(?:side|fill|expand|anchor|padx|pady|ipadx|ipady|row|column|sticky"
            r"|rowspan|columnspan|relx|rely|relwidth|relheight|in_)[ \t]*="
            r"|\.config(?:ure)?[ \t]*\(\s{0,40}(?:text|textvariable|bg|fg|background|foreground|font|image|command|cursor"
            r"|relief|menu|yscrollcommand|xscrollcommand|scrollregion)[ \t]*="
            r"|\.create_(?:line|rectangle|oval|polygon|text|arc|image|window)[ \t]*\("
            r"|\b(?:messagebox\.(?:show|ask)|filedialog\.ask|simpledialog\.ask)\w{1,30}[ \t]*\("
            r"|\.(?:mainloop|columnconfigure|rowconfigure)[ \t]*\("
            # #12170: PyQt / PySide widgets, layouts and their property setters.
            r"|\b" + _QT_WIDGETS + r"(?:\.(?:information|warning|critical|question|about|get\w{1,30}))?[ \t]*\("
            r"|\.(?:addWidget|addLayout|setLayout|setCentralWidget|setWindowTitle|setStyleSheet|setText|setPlaceholderText"
            r"|setPixmap)[ \t]*\("
            # #12170: Streamlit's elements (`st.text` is also Hypothesis's strategy, so it is left out).
            r"|\bst\.(?:sidebar\.)?(?:title|header|subheader|write|markdown|caption|slider|select_slider|button|download_button"
            r"|selectbox|multiselect|checkbox|toggle|radio|columns|container|expander|form|form_submit_button|tabs|metric"
            r"|dataframe|data_editor|table|image|pyplot|plotly_chart|altair_chart|line_chart|bar_chart|area_chart|text_input"
            r"|text_area|number_input|date_input|time_input|file_uploader|chat_input|chat_message|progress|spinner|empty"
            r"|set_page_config)[ \t]*\(",
            re.MULTILINE,
        ),
        # 17. closures (Closures / Anonymous Functions)
        "closures": re.compile(r"\blambda\b"),
        # 18. globals (Global / Shared State)
        # BUG FIX: `globals\(\)`/`locals\(\)` both end on `)`
        # (non-word), so the shared trailing \b could never fire --
        # whatever follows a function call (`;`, a newline, `.method`,
        # end of string) is never a word character. Neither builtin
        # ever matched in any real usage.
        "globals": re.compile(
            # #2858 contract: the `global x` statement is python's declaration of a
            # module-scope binding (the embedded twin already counted it);
            # `locals()` is a handle on the LOCAL namespace, nobody's global
            # (corollary 5); `sys.modules` is the interpreter's registry.
            r"\b(?:os\.environ|sys\.argv|sys\.path|sys\.modules)\b|\bglobals\(\)|^[ \t]*global[ \t]+[A-Za-z_]",
            re.M,
        ),
        # 19. decorators (Decorators / Annotations)
        "decorators": re.compile(r"^[ \t]*@[\w.]+", re.M),
        # 20. generics (Generics / Type Parameters). No bare `->` alternative: a return arrow is not a type-parameter list (#9610).
        "generics": re.compile(
            r"\b(List|Dict|Set|Tuple|Optional|Union|TypeVar|Generic|Any|Callable|Mapping|Sequence|MutableSequence|Iterable|Iterator|Generator|AsyncIterable|AsyncIterator|AsyncGenerator|Awaitable|Coroutine|Collection|Container|Reversible|AbstractSet|MutableSet|MutableMapping|FrozenSet|Deque|DefaultDict|OrderedDict|Counter|ChainMap|KeysView|ValuesView|ItemsView|Type|ClassVar|Final|Literal|Annotated|Protocol|Concatenate|TypeGuard|ContextManager|AsyncContextManager)\b\[[^\]]*\]|\b(list|dict|set|tuple|type|frozenset)\[[^\]]*\]"
            # PEP 695 declaration-site type-parameter lists: `def f[T]`, `class C[T]`, `type A[T] = ...` (#9609).
            r"|\b(?:def|class)[ \t]+\w+[ \t]*\[[^\]]{1,200}\]|^[ \t]*type[ \t]+\w+[ \t]*\[[^\]]{1,200}\][ \t]*=",
            re.M,
        ),
        # 21. comprehensions (Iterators / Comprehensions)
        # Was `\.(?:map|filter|reduce|...)\s*\(` -- JavaScript's Array-method
        # idiom, copy-pasted in by mistake (that pattern correctly belongs
        # to javascript/typescript's own comprehensions rule, not this
        # one). Python doesn't have `.map(`/`.filter(` as builtin list
        # methods; it has comprehension syntax (`[x for x in y]`,
        # `{k: v for k, v in items}`, generator expressions). The old
        # pattern never matched a single real Python comprehension and
        # only fired incidentally on unrelated methods that happen to
        # share a name (e.g. a Django queryset's `.filter(active=True)`).
        # Matches embedded_python's (correct, already ReDoS-bounded)
        # comprehension pattern.
        "comprehensions": re.compile(
            r"\[[^\]]{0,500}\b" + _COMP_FOR + r"[^\]]{0,500}\]|\{[^}]{0,500}\b" + _COMP_FOR + r"[^}]{0,500}\}"
            # #12170: not when the bracket opens on a whole quoted sentence, `debug("[x for x in rows]")`
            r"|\((?![ \t]*(?:\"[^\"\n]{0,300}\bfor\b[^\"\n]{0,300}\"|'[^'\n]{0,300}\bfor\b[^'\n]{0,300}')[ \t]*[,)])"
            r"[^)]{0,500}\b" + _COMP_FOR + r"[^)]{0,500}\)"
            # #12170: an element that is itself a call or an index: `join(str(v) for v in row)`, `[d[k] for k in ks]`
            r"|\((?:[^()\[\]{}\"']|\([^()\"']{0,200}\)){1,300}?\b"
            + _COMP_FOR
            + r"|\[(?:[^\[\](){}\"']|\[[^\[\]]{0,200}\]){1,300}?\b"
            + _COMP_FOR
            # #12170: a collection aggregate (ruling 2026-12-28); one over a generator is that generator's site
            + r"|(?<![\w.])(?<!def )sum[ \t]*\((?![^\n]{0,300}\bfor\b)(?=[ \t]*[^\s)])"
            # #8863: the functional builtins, as BARE names (`map(f, xs)`) or the two qualified forms people write
            # (`functools.reduce(`, `itertools.starmap(`). Not a method of something else: `qs.filter(` /
            # `df.map(` are ORM / library calls (test_python_comprehensions_was_fixed_from_a_javascript_copy_paste).
            r"|(?<![.\w])(?:map|filter|reduce|starmap)[ \t]*\(|\b(?:functools\.reduce|itertools\.starmap)[ \t]*\("
        ),
        # #9453 / #9479: anchored on the top-level package (see _shared_patterns.PY_SCIENTIFIC).
        "scientific": PY_SCIENTIFIC,
        # hardware_bridge / cryptography (#4238): anchored on the top-level package, see
        # _shared_patterns.py. #2898 added hashlib/hmac to the cryptography names.
        "hardware_bridge": PY_HARDWARE_BRIDGE,
        "cryptography": PY_CRYPTOGRAPHY,
        # 23. reflection_metaprogramming (Metaprogramming: macros, reflection, goto)
        # Metaprogramming and class-level binding.
        "reflection_metaprogramming": re.compile(
            r"__(?:getattr|setattr|subclasses|del|call|new|metaclass|dict|dir|import)__|\b(?:getattr|setattr|inspect\.)\b"
            # #9626: introspection builtins are reflection sites; a bare call only (not `o.dir(`, `def dir(`).
            # hasattr is safety's and globals() is globals', so they stay there.
            + r"|(?<![\w.])(?<!def )(?:vars|dir|delattr)[ \t]*\("
            # #9600: dynamic class construction, the 3-arg `type(name, bases, ns)` only (two top-level commas on one
            # line); `type(x)` is a type query. Args are one-level-paren-aware and the alternatives are disjoint.
            + r"|(?<![\w.])(?<!def )(?<!class )type[ \t]*\((?:[^,()\n]|\([^()\n]*\))+,(?:[^,()\n]|\([^()\n]*\))+,"
            + r"|(?<![\w])(?:typing\.)?get_type_hints[ \t]*\(|\bsys\._getframe[ \t]*\(|\btypes\.(?:new_class|FunctionType|MethodType|SimpleNamespace)[ \t]*\("
        ),
        # --- AI & LLM SDK SENSORS (GLOBAL_, see #322) ---
        "llm_api": PY_LLM_API,
        "llm_orchestrator": PY_LLM_ORCHESTRATOR,
        "llm_vector_store": PY_LLM_VECTOR_STORE,
        "ml_traditional": PY_ML_TRADITIONAL,
        "dl_frameworks": PY_DL_FRAMEWORKS,
        # 24. import (Dependency Inclusions)
        # #2875 contract C5: statement position -- 279 of python's 1,925 crucible hits
        # were doctest `>>> import numpy as np` lines inside docstrings (strings count
        # uniformly, #2535; the prompt breaks statement position). The loader calls
        # (`__import__(`, `importlib.import_module(`) are calls and stay unanchored.
        "import": re.compile(
            r"(?:^|;)[ \t]*(?:from[ \t]+[a-zA-Z0-9_.]+[ \t]+import\b|import[ \t]+[a-zA-Z_.])|\b__import__[ \t]*\(|\bimportlib\.import_module[ \t]*\(",
            re.M,
        ),
        # import-graph precision: `from . import cli` imports the SUBMODULE cli
        # (pkg/cli.py), but the module part alone is `.`, which bound the edge to the
        # package's __init__.py and missed cli.py. The first alternative captures the
        # dots (group 1) and the imported names (group 2 parenthesized, group 3 on
        # one line); galaxyscope joins them into `.cli` tokens via the top-level
        # `relative_import_groups` key. Its first non-empty group is still the dots,
        # so every other reader sees exactly the old token.
        "_dependency_capture": re.compile(
            r"\bfrom[ \t]+(\.{1,16})[ \t]+import[ \t]*(?:\(([\w \t\n,]{1,4000})\)|([A-Za-z_][\w \t,]{0,1000}))|"
            r"\bfrom[ \t]+([a-zA-Z0-9_.]+)[ \t]+import\b|"
            r"\bimport[ \t]+([a-zA-Z0-9_.]+(?:[ \t]*,[ \t]*[a-zA-Z0-9_.]+)*)|"
            r"\b(?:__import__|importlib\.import_module)\s*\(\s*['\"]([a-zA-Z0-9_.]+)['\"]",
            re.M,
        ),
        "_named_token_capture": re.compile(r"^[ \t]*from\s+[\w.]+\s+import\s+([^({\n]+)", re.M),
        # 25. ownership (Authorship Metadata)
        # #2882 contract: C1 `Author:` matched inside `.. moduleauthor::` by substring; the directive and the `:author:` docinfo field count by their own forms; `owner: T` annotations are not tags
        "ownership": re.compile(
            r"(?m)^[ \t]*__author__[ \t]*=[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*\.\.[ \t]+(?:module|section)author::[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?:#+|:)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?<=[,;{(])[ \t]|[^\n]*?(?:[^ \t\n,;{(]|[,;{(][ \t]))??)(?<![,;{(])[ \t]*(?:(?:\*/|-->)[ \t]*)?$|@author:?[ \t]+(\S(?:[^\n]*?[^ \t\n])??)[ \t]*(?:(?:\*/|-->)[ \t]*)?$",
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
        # #12170: the call, not its import or a `-> HttpResponse` annotation (count contract, corollary 1); Django's render shortcuts, Flask's
        # string template and a Jinja2 template rendered where it is loaded.
        "ssr_boundaries": re.compile(
            r"(?<!class )(?<!def )\b(?:render_template(?:_string)?|HttpResponse|JSONResponse|TemplateResponse|WSGIApplication|ASGIApplication"
            r"|render_to_string|render_to_response)[ \t]*\("
            r"|(?<!def )(?<![.\w])render[ \t]*\([ \t]*(?:self\.)?request\b"
            r"|\.(?:get|select)_template[ \t]*\([^()\n]{0,120}\)\.render(?:_async)?[ \t]*\("
        ),
        # 32. events (Event Emitters / Pub-Sub)
        "events": re.compile(
            # #9603: a signal name directly followed by `.send`/`.emit` is one publish site; the verb owns the hit.
            r"\b(?:Signal|receiver|post_save|pre_save|blinker)\b(?!\s*\.\s*(?:send|emit)\b)"
            r"|\b(?:asyncio\.Event|EventDispatcher)\b"
            # #12196: a bus or signal constructed, or an emitter.
            r"|\b(?:EventEmitter|AsyncIOEventEmitter|EventBus|NamedSignal)\s*\("
            # #12196: waiting or registering for descriptor readiness (`select`, `selectors`, an asyncio loop) is `events` (#12170).
            r"|\bselect\s*\.\s*(?:select|pselect)\s*\("
            r"|(?i:selector|sel|epoll|poller|kq|kqueue)\b\s*\.\s*(?:register|modify|poll|control|select)\s*\("
            r"|\.\s*(?:add_reader|add_writer)\s*\("
            # #12196: publish calls of Tk, Django, AMQP and Kafka producers; a redis pub/sub and an MQTT client.
            r"|\.\s*(?:event_generate|send_robust|basic_publish|send_and_wait)\s*\("
            r"|(?i:producer)\w{0,30}\s*\.\s*(?:send|produce)\s*\("
            r"|\.\s*pubsub\s*\(\s*\)|\bmqtt\s*\.\s*Client\s*\("
            # #10698: bare `.send(` counts on an event receiver only (a signal, bus, emitter, dispatcher or hub name, bounded);
            # a socket, transport, process or generator `.send(` is I/O. `emit` stays: Qt/pyee/logging emitters. #9594: `def emit(` declares.
            r"|(?i:signal|event|emitter|bus|dispatcher|hub|pubsub|sio|socketio|post_save|pre_save|post_delete|pre_delete|receiver|blinker)"
            r"\w{0,30}\s*\.\s*send\s*\("
            r"|(?<!def )(?<!\.)\bemit\b|\.\s*emit\b"
            # #9601: `<recv>.publish(...)` / `<recv>.dispatch(...)` are publish sites (call form only; `def publish(` is not).
            r"|\.\s*(?:publish|dispatch)\s*\("
            # #9602: a broker or bus client construction (call form). Generic names (`Producer`, `Connection`, `connect`,
            # `Client`) count only module-qualified; renamed imports are read by core/python_import_aliases.py.
            r"|(?<!def )(?<!class )\b(?:AIO)?Kafka(?:Producer|Consumer|AdminClient)\s*\("
            r"|\bconfluent_kafka\s*\.\s*(?:admin\s*\.\s*)?(?:Serializing|Deserializing)?(?:Producer|Consumer|AdminClient)\s*\("
            r"|\bpika\s*\.\s*(?:adapters\s*\.\s*(?:\w{1,40}\s*\.\s*)?)?"
            r"(?:Blocking|Select|Tornado|TwistedProtocol|Gevent|Asyncio)Connection\s*\("
            r"|\baio_pika\s*\.\s*connect(?:_robust)?\s*\("
            r"|\bkombu\s*\.\s*(?:Connection|Producer|Consumer)\s*\("
            r"|\bnats\s*\.\s*connect\s*\("
            r"|\bpulsar\s*\.\s*Client\s*\("
        ),
        # 33. dependency_injection (Dependency Injection / IoC)
        "dependency_injection": re.compile(
            # #10697: `Depends(` only as a bare or `fastapi.` call (not `env.Depends(`, SCons), `Provide[...]` markers,
            # the dependency_injector package and its declarative containers; not `collections.abc.Container`.
            r"(?<![.\w])Depends\s*\(|\bfastapi\s*\.\s*Depends\b|(?<![.\w])Provide\s*\["
            r"|(?<![.\w])Inject\b|\bdependency_injector\b|\b(?:Declarative|Dynamic)Container\b"
        ),
        # 34. macros
        "macros": None,  # Python lacks a C-style preprocessor.
        # 35. pointers (Pointer Arithmetic / Memory Addressing)
        "pointers": re.compile(
            r"(?<!def )\b(?:POINTER|byref|addressof|string_at|wstring_at|CFUNCTYPE|PYFUNCTYPE|WINFUNCTYPE)[ \t]*\("
            r"|\bc_(?:void|char|wchar)_p\b|\bctypes\.(?:POINTER|pointer|memmove|memset)\b"
            r"|\.from_address[ \t]*\(|\.ctypes\.data(?:_as)?\b"
            r"|\b\w{0,30}ffi\.(?:from_buffer|memmove|string|unpack|buffer)\b"
            # #12170: a ctypes pointer followed
            r"|(?:\b|_)(?:ptr|pointer|p)\.contents\b|\.contents\.contents\b"
        ),
        # 36. memory_alloc (Manual Memory Management)
        # #12170 (ruling 2026-12-27): a buffer or capacity-sized request is a site even under a garbage collector: bytearray(n), mmap,
        # shared memory, ctypes buffers and resize, a pre-sized list. Plain objects, `object.__new__` and `array.array` are not.
        # #12208: libc's allocators through ctypes, a ctypes array instance, `bytes(size)` and shared-memory arrays. A pre-sized
        # list is a `[literal]` that is not a subscript (`a[0] * n`).
        "memory_alloc": re.compile(
            r"(?:\bbytearray|(?<![\w.])(?<!def )bytes)[ \t]*\("
            + SIZED_ARG
            + r"|\bmmap\.mmap[ \t]*\(|\bSharedMemory[ \t]*\(|\bcreate_(?:string|unicode)_buffer[ \t]*\(|\bctypes\.resize[ \t]*\("
            r"|\b\w{0,20}libc\.(?:malloc|calloc|realloc|aligned_alloc|mmap)[ \t]*\("
            r"|\([ \t]*(?:ctypes\.)?c_\w{1,20}[ \t]*\*[ \t]*[\w.]{1,40}(?:\([\w.]{0,40}\))?[ \t]*\)[ \t]*\("
            r"|(?<![\w.])RawArray[ \t]*\(|\b(?:multiprocessing|mp|ctx|sharedctypes)\.(?:Raw)?Array[ \t]*\("
            r"|(?<![\w)\]])\[(?:0(?:\.0)?|-1|None|False|True|\[\])\][ \t]*\*[ \t]*\w"
        ),
        # 37. inline_asm
        "inline_asm": None,
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # 38. telemetry (Structured Logging / Telemetry)
        "telemetry": re.compile(
            r"\b(logging|logger|structlog|sentry_sdk|datadog|loguru)\.(?:info|error|warn|warning|debug|trace|log|exception|critical)\b"
            r"|\b_?log(?:ger)?\.(?:info|error|warn|warning|debug|trace|log|exception|critical)\b"
            r"|\b(?:LOG|LOGGER)\.(?:info|error|warn|warning|debug|trace|log|exception|critical)\b"
            # #12194: any logger-named receiver, a chained `getLogger(..)`, the syslog module, prometheus_client metrics
            # (`.labels(..).inc()`) and OpenTelemetry spans (library ruling 2026-12-27).
            r"|\b\w{0,30}(?:logger|Logger|LOGGER)\.(?:info|error|warn|warning|debug|trace|log|exception|critical|fatal)\b"
            r"|\bgetLogger\([^()\n]{0,80}\)\.(?:info|error|warn|warning|debug|trace|log|exception|critical)\b"
            r"|\bsyslog\.syslog\b"
            r"|\.[ \t]*(?:inc|dec|observe)[ \t]*\("
            r"|\b(?:start_as_current_span|start_span)\b|\.[ \t]*(?:add_event|record_exception)[ \t]*\("
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs) (Standard Output / Debug Prints)
        "debug_prints": re.compile(_DEBUG_PRINTS),
        # # 40. explicit_casts (Explicit Type Casting)
        "explicit_casts": re.compile(
            r"\b(int|str|float|list|dict|set|tuple|bool|bytes|cast)\b\s*\("
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|"
            + _PY_BYTES_TEXT
            # #12203: conversion calls
            + r"|"
            + _PY_CONVERSION_CALL
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(
            r"\b(?:raise|sys\.exit|os\._exit)\b|(?<!def )\b(?:quit|exit|abort)(?=\s*\()"
            # #10894 (2026-12-11 ruling): `pytest.fail(...)` stops the running test unconditionally
            # #12185: `pytest.exit` ends the session, unittest's `self.fail(..)` the test, and `assert_never(..)` marks
            # an unreachable path. Open: `signal.raise_signal`.
            r"|\bpytest\.(?:fail|exit)\b|\bself\.fail(?=[ \t]*\()|(?<!def )\bassert_never(?=[ \t]*\()"
            # #12185: bare `fail(` / `_exit(` count only when the file imports the name (`imported_ending_call`)
            r"|(?<![\w.])(?<!def )(?:fail|_exit)(?=[ \t]*\()"
        ),  # #9594: `def exit(` declares
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        # #9592: timed waits (`ev.wait(timeout=2)`, `ev.wait(2.0)`, `t.join(timeout=1)`, `wait_for(.., timeout=)`),
        # timer deferral (`threading.Timer(..)`, bare `Timer(..)`) and `loop.call_later` / `call_at`.
        "thread_sleeps": re.compile(
            r"\b(?:time\.sleep|asyncio\.sleep|anyio\.sleep|Thread\.join)\b|(?<!def )\bsleep[ \t]*\("  # #9594: `def sleep(` declares
            r"|\.(?:wait|wait_for|join|acquire|result)[ \t]*\([^\n]{0,100}?\btimeout[ \t]*="
            r"|\.(?:wait|join)[ \t]*\([ \t]*\d"
            r"|\bthreading\.Timer\b|(?<!class )(?<!\.)\bTimer[ \t]*\("
            r"|\.call_(?:later|at)[ \t]*\("
            # #12170: `sched.scheduler`'s deferral, told from other `enter(` calls by its (delay, priority, action) arguments.
            r"|\.enterabs[ \t]*\(|\.enter[ \t]*\([^,()\n]{1,60},[ \t]*\d{1,3}[ \t]*,"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        # #8861: the contract's and / or operators too (`a & b`, `a | b`, `m &= x`); a `| None` /
        # `None |` type union is not a bitwise operator on values. Characters inside strings still
        # count (documented behaviour, #2535 / #8866).
        "bitwise_ops": _PY_BITWISE_OPS,
        # 44. sync_locks (Resource Management & Stability)
        "sync_locks": re.compile(
            # #12170: acquire / release, `with <lock>:`, a file lock, and waiting on or signalling a condition, event or barrier. Creating a lock is
            # not a site (owner ruling 2026-12-26). `.wait(` is also a process's, so it needs the primitive's name; `with block:` is not a lock.
            r"(?<![pP]ool)\.acquire[ \t]*\(|(?<![vV]iew)\.release[ \t]*\([ \t]*\)|\bfcntl\.(?:flock|lockf)[ \t]*\(|\bfcntl\.fcntl[ \t]*\([^()\n]{0,120}\bF_(?:OFD_)?SETLK|\bmsvcrt\.locking[ \t]*\(|\.notify_all[ \t]*\("
            r"|\bwith[ \t]+(?:[\w.]{0,100}[._])?(?:r?lock|mutex|sem|semaphore|cond|condition|\w{0,60}(?:Lock|Mutex|Semaphore|Condition))\d{0,3}(?:_\w{1,40})?(?:\[[^\]\n]{0,80}\]|\([^()\n]{0,120}\))?[ \t]*(?:[:,]|as\b)"
            r"|(?:[eE]vent|[cC]ond(?:ition)?|[bB]arrier|[lL]atch|\bcv|_cv|not_empty|not_full)\w{0,20}\.(?:wait|wait_for|notify)[ \t]*\(|[eE]vent\w{0,20}\.set[ \t]*\([ \t]*\)"
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        # #11125: the frozen types count at their call, not as a type name (`x: frozenset[str]`, `isinstance(x, frozenset)`).
        "immutability_locks": re.compile(
            r"\b(?:Final|immutable)\b|\b(?:frozenset|mappingproxy|MappingProxyType)(?=[ \t]*\()"
            r"|\bdataclass[ \t]*\([^()]{0,300}?\bfrozen[ \t]*=[ \t]*True\b"
        ),
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            r"\b(?<!def )(close|__exit__|shutdown|dispose|cleanup|rmtree|unlink|rmdir|removedirs|(?:(?<=\bos\.)|(?<![\w.]))remove)\b\s*\("
            # #8862 cleanup contract: also the openers of a guaranteed-teardown region (`with x:` / `with f(..)`,
            # `finally:`) and the `del` statement, not only the call forms
            r"|\bwith\s+[\w.]+\s*(?:\(|:|\bas\b)|\bfinally\s*:|\bdel\s+(?![\w.]{1,100}[ \t]*\[)[\w.\[(]"
            # #12188: the other release calls of the stdlib: async and server closes, fds, ctypes handles, the collector,
            # disconnect / destroy, a named view's `.release()` (a lock's is sync_locks'), C6 timer / subscription cancel
            # and observer removal
            r"|(?<!def )\b(?:aclose|__aexit__|closerange|server_close|release_conn|CloseHandle|dlclose)[ \t]*\("
            r"|\bgc\.collect[ \t]*\(|\blibc\.(?:free|munmap|fclose)[ \t]*\(|\.(?:disconnect|destroy)[ \t]*\("
            r"|(?<![rR]e)(?:[vV]iew|\bmv)\w{0,20}\.release[ \t]*\([ \t]*\)|(?:[tT]imer|[sS]ubscription)\w{0,40}\.cancel[ \t]*\("
            r"|\.remove_(?:listener|signal_handler|done_callback|event_handler|reader|writer)[ \t]*\("
        ),  # #2888 C1: `def close(self):` declares (embedded_python twin)
        # 47. encapsulation (Private Scope: private/static/_name)
        # Captures protected/private members via underscore convention.
        # #2766: declaration-position only. The `_` marker is part of the identifier,
        # so the old bare-word form counted every USAGE of a private name (massive
        # overcount vs keyword-morphology languages). One hit = declaring a private
        # def/class, or binding a private module-level or attribute name.
        "encapsulation": re.compile(
            # dunders (__init__, __all__) are the PUBLIC protocol surface, excluded;
            # _single and __mangled stay.
            r"^[ \t]*(?:async[ \t]+)?def[ \t]+(?!__\w+__[ \t]*\()_\w+"
            r"|^[ \t]*class[ \t]+(?!__\w+__\b)_\w+"
            r"|^(?!__\w+__[ \t]*[=:])_[" + ID_START + r"][" + ID_CONTINUE + r"]*[ \t]*(?:=(?!=)|:[^=\n]*=(?!=))"
            r"|(?<![" + ID_CONTINUE + r".])self\.(?!__\w+__[ \t]*[=:])_\w+[ \t]*(?:=(?!=)|:[^=\n]*=(?!=))",
            re.M,
        ),
        # 48. listeners (Event Listeners / Observers)
        "listeners": re.compile(
            # #9594: `def subscribe(` declares. #9604: bare `callback` / `handler` are identifiers.
            # #10699: `subscribe` counts as a CALL only (`patch.object(W, 'subscribe', ..)` names a method in a string).
            r"(?<!def )\b(?:on_event|add_listener)\b|(?<!def )\bsubscribe[ \t]*\("
            # #9605: handler-binding calls and decorators. Emitter: `@x.on(..)`, or `x.on(event, handler)` (an event is a
            # string or a name; `led.on()` and a join's `.on(a == b)` bind nothing). Decorator arms use `(?<!\S)@`, not a
            # line anchor: CodeQL read `^` there as unmatchable.
            r"|(?<!\S)@[\w.]{1,200}\.(?:on|once)[ \t]*\("
            r"|\.(?:on|once)[ \t]*\(\s{0,100}(?:[rRbBuUfF]{0,2}(?:\"[^\"\n]{0,200}\"|'[^'\n]{0,200}')|[A-Za-z_][\w.]{0,200})"
            r"\s{0,100},(?=\s{0,100}[^\s)])"
            # Tk: `bind("<seq>", handler)` (not `sock.bind((host, port))`), and the Tk-only bind names with 2+ arguments
            r"|\.bind[ \t]*\(\s{0,100}[rRuUfF]{0,2}(?:\"[^\"\n]{0,200}\"|'[^'\n]{0,200}')\s{0,100},(?=\s{0,100}[^\s)])"
            r"|\.(?:bind_all|bind_class|tag_bind)[ \t]*\((?=[^()\n]{0,200},)"
            # stdlib signals (installing SIG_IGN / SIG_DFL receives nothing); asyncio, Starlette, futures
            r"|\bsignal\.signal[ \t]*\((?![^()\n]{0,200}\bSIG_(?:IGN|DFL)\b)"
            r"|\.(?:add_signal_handler|add_event_handler|add_done_callback)[ \t]*\("
            # SQLAlchemy event API
            r"|\bevent\.(?:listen|listens_for)[ \t]*\("
            # Django: `@receiver(..)`, and `.connect(` on the built-in signals
            r"|(?<!\S)@(?:[\w.]{1,200}\.)?receiver[ \t]*\("
            r"|\b(?:(?:pre|post)_(?:init|save|delete|migrate)|m2m_changed|class_prepared|request_started|request_finished"
            r"|got_request_exception|setting_changed|template_rendered|connection_created)\.connect[ \t]*\("
            # #12170: Tk variable traces, AMQP consumers, Redis patterns, Qt signals, and the exit and crash hooks (ruling
            # 2026-12-26). `selector.register` / `loop.add_reader` wait for a descriptor: `events`'.
            + r"|\.(?:trace_add|trace_variable|basic_consume|psubscribe|add_observer)[ \t]*\(|\batexit\.register\b"
            r"|\b(?:sys|threading)\.(?:excepthook|unraisablehook)[ \t]*=(?!=)"
            r"|\.(?:clicked|triggered|toggled|pressed|released|activated|timeout|finished|started|\w{1,30}(?:Changed|Clicked|Pressed|Finished|Edited))"
            r"\.connect[ \t]*\(",
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs)
        "test_skip": re.compile(r"\b(pytest\.mark\.skip|unittest\.skip)\b" + _PY_TEST_SKIPS),
        # --- NEW: ADVANCED ALGORITHMIC SENSORS ---
        "lazy_evaluation": re.compile(r"\b(yield|yield\s+from|Generator|AsyncGenerator|Iterator|AsyncIterator)\b"),
        "vectorized_math": re.compile(
            # #2898: the matrix-multiply `@` operand gap must stay on one line --
            # `\s*` crossed newlines, so a decorator under any expression counted
            # (892 of the 898 crucible hits were decorator lines).
            # #4136: the augmented form `a @= b` is the same operator (the `=`
            # failed the operand lookahead). Strings and comments are excluded
            # by the `outside_literals` scope filter below, not here.
            r"\b(einsum|matmul|tensordot|vdot|bmm)\b|\.dot\s*\("
            # #4108: torch's other product methods (`a.mm(b)`, addmm, baddbmm, ...), `kron`, and the
            # module-qualified products `np.inner/outer`, `torch.mv`, `tf.linalg.matvec`. Bare `mm`,
            # `mv`, `inner`, `outer` are ordinary names, so the short ones need a module prefix.
            r"|\.(?:mm|addmm|addmv|addbmm|baddbmm|kron)\s*\("
            r"|\b(?:torch|np|numpy|jnp|cp|cupy|tf|mx)\.(?:linalg\.)?(?:mv|inner|outer|matvec)\s*\("
            r"|(?<=[a-zA-Z0-9_\]\)])[ \t]*@(?:=|[ \t]*(?=[a-zA-Z0-9_\[\(]))"
        ),
        # #4136: the code stream keeps string literals, so `"gecko@003"` and an
        # `"a@example.com"` fixture read as matmul. Drop matches that touch a
        # string or comment (detector.py's `_apply_scope_filter`).
        # #9585: `bitwise_ops` matches once per accepted line; `python_bitwise_per_operator` then adds that line's further
        # operators. Only the line-start match can see that a line is a type annotation, so the regex cannot do both.
        "_scope_filters": {
            # #12198 (owner ruling 2026-12-28): `self.assertX(` of a `def assertX(` in the same file is the file's own helper
            "test": "outside_literals+own_test_helper",
            # #12185: a bare `fail(` / `_exit(` is pytest's / os's only when imported
            "panics_and_aborts": "outside_literals+imported_ending_call",
            "vectorized_math": "outside_literals",
            "bitwise_ops": "outside_literals+python_bitwise_per_operator",
            "high_risk_execution": "outside_literals+typed_receiver",
        },
        "_typed_receivers": {"high_risk_execution": {"r_proc": _PY_PROCESS_TYPES}},
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Python Specifics) ---
        # auth_middleware (#3004): django/flask's gate decorators, the permission
        # query on a user object, and the credential-verification and session
        # login/logout calls. `authenticate(` is guarded against its own
        # definition site (`def authenticate(`).
        "auth_middleware": re.compile(
            r"@(?:login_required|permission_required|user_passes_test|jwt_required|permission_classes)\b"
            r"|\b(?:LoginRequiredMixin|PermissionRequiredMixin)\b"
            r"|\.has_perm\("
            r"|\b(?:check_password|check_password_hash|verify_password|login_user|logout_user|pam_authenticate)\("
            r"|\bbcrypt\.checkpw\("
            r"|(?<!def )\bauthenticate\("
            # #12170: Django's login / logout and permission queries, PyJWT's decode (it verifies the signature), a passlib context, an auth
            # middleware registration, a casbin policy query, the os privilege calls, and a GRANT / REVOKE statement run from code.
            r"|\b(?:auth|django_auth|auth_views)\.log(?:in|out)\(|(?<!def )(?<![.\w])log(?:in|out)\([ \t]*(?:self\.)?request\b"
            r"|\.has_(?:perms|module_perms)\(|\bjwt\.decode\(|\bpwd_context\.verify\(|\.add_middleware\([ \t]*\w{0,40}Auth"
            r"|\b\w{0,30}[eE]nforcer\.enforce\(|\bos\.(?:sete?[ug]id|setgroups|geteuid)\(|\bos\.access\([^;\n]{0,120}?\bos\.[RWX]_OK\b"
            r"|\b(?:execute|executemany|text)[ \t]*\([ \t]*[\"'`]{1,3}[ \t]*(?:GRANT|REVOKE)[ \t]"
        ),
        # serialization_parsing (#8882): the contract is every structured-interchange codec
        # (JSON, YAML, XML, CSV, protobuf, marshal/pickle), encode AND decode, not only the
        # unsafe-deserialization subset (that stays safety_bypasses' `pickle.loads?`).
        # Call-anchored on the module/receiver name, so `myjson.loads` and `json_data` miss.
        "serialization_parsing": re.compile(
            r"\b(?:json|ujson|orjson|simplejson)\.(?:loads?|dumps?)\b"
            r"|\byaml\.(?:safe_|full_|unsafe_)?(?:load|load_all|dump|dump_all)\b"
            r"|\b(?:ElementTree|ET|etree|minidom)\.(?:parse|fromstring|tostring|XML|parseString)\b"
            r"|\bcsv\.(?:reader|writer|DictReader|DictWriter)\b"
            r"|\.(?:ParseFromString|SerializeToString)\("
            r"|\bjson_format\.(?:MessageToJson|MessageToDict|Parse|ParseDict)\b"
            r"|\b(?:pickle|marshal)\.(?:loads?|dumps?)\b"
            r"|\bpickle\.(?:Unpickler|Pickler)\b"
            r"|\bast\.literal_eval\b"
            r"|\b(?:tomllib|toml|plistlib|msgpack|xmltodict)\.(?:loads?|dumps?|parse|unparse|packb|unpackb|readPlist|writePlist)\b"
            r"|\bjson\.JSON(?:Decoder|Encoder)\b|\.[ \t]*writerows?[ \t]*\("
        ),
        # regex_execution (#8858): the module-level re.* calls, plus the same
        # operations run as a method on a compiled pattern (PAT.finditer(s)).
        # `(?<!\bre)` keeps `re.search(` a single site, not module + method.
        "regex_execution": re.compile(
            r"\bre\.(?:compile|search|match|fullmatch|sub|subn|findall|finditer|split)\b"
            # #9591: the method form counts only on a receiver that reads as a compiled pattern,
            # optionally indexed (PAT, typespattern[0]), or on `re.compile(...)` itself. The long
            # tokens (patt/pattern, regex/regexp) may be glued anywhere in the name (namepattern,
            # typespattern4implicit); the short ones (re, rx, rgx, pat) need a `_` or camelCase
            # boundary, so `store.match(x)` / `self.index.search(k)` do not count.
            r"|(?i:\b(?:[a-z0-9_]{0,60}?(?:patt|regexp?)[a-z0-9_]{0,60}"
            r"|_{0,4}(?:[a-z0-9]{1,60}_{1,4}){0,12}(?:re|rx|rgx|pat)s?(?:_[a-z0-9_]{1,80})?))"
            r"(?:\[[^\[\]\n]{0,40}\])?\.(?:finditer|fullmatch|findall|subn|match|search)[ \t]*\("
            r"|\b[A-Za-z0-9]*[a-z0-9](?:Re|Rx|Pat)s?"
            r"(?:\[[^\[\]\n]{0,40}\])?\.(?:finditer|fullmatch|findall|subn|match|search)[ \t]*\("
            r"|(?<=\bre\.compile)\((?:[^()]|\([^()]*\))*\)"
            r"\.(?:finditer|fullmatch|findall|subn|match|search)[ \t]*\("
            # #12170: pandas' `.str` methods that take a regular expression; `replace` only when `regex=True` says so.
            r"|\.str\.(?:extract|extractall|match|fullmatch|findall)[ \t]*\("
            r"|\.str\.contains[ \t]*\((?![^\n]{0,200}\bregex[ \t]*=[ \t]*False)"
            r"|\.str\.replace[ \t]*\((?=[^\n]{0,200}\bregex[ \t]*=[ \t]*True)"
        ),
        # time_date_logic (#8859): clock reads (qualified, and bare after `from time import`),
        # datetime constructors, and format/parse calls. A bare `now(` is NOT matched (noisy);
        # `datetime.now` after `from datetime import datetime` matches via the `datetime.` prefix.
        # #9595: `datetime.datetime`, `timedelta` and `calendar` count at a use only (a call, or a member read of the
        # first two, a call or table read of `calendar`); an annotation, import, `isinstance` or base-class mention is a
        # reference. Renamed imports are read by core/python_import_aliases.py.
        "time_date_logic": re.compile(
            r"\b(?:time\.time"
            r"|time\.(?:perf_counter|monotonic|process_time|thread_time)(?:_ns)?"
            r"|time\.(?:time_ns|gmtime|localtime|mktime|strftime|strptime|ctime|asctime)"
            r"|datetime\.(?:now|utcnow|today|fromtimestamp|utcfromtimestamp|fromisoformat|strptime)"
            r"|(?:perf_counter|monotonic|process_time)(?:_ns)?(?=[ \t]*\()|time_ns(?=[ \t]*\())\b"
            r"|\.(?:strftime|strptime|isoformat|now|utcnow|today)[ \t]*\("
            r"|\b(?:gmtime|localtime|mktime)(?=[ \t]*\()"
            # #9611: bare date/datetime constructors (not `.date()` methods or defs) and
            # the datetime.date/time/timezone/combine and date.from* constructors.
            r"|(?<![\w.])(?<!def )(?<!class )(?:datetime|date)(?=[ \t]*\()"
            r"|\bdatetime\.(?:date|time|timezone|combine)(?=[ \t]*\()"
            r"|\bdate\.(?:fromisoformat|fromordinal|fromtimestamp|today)\b"
            # the member is consumed, so `datetime.datetime.now()` is one site
            r"|(?<!def )(?<!class )\b(?:datetime\.datetime|timedelta)(?:[ \t]*(?=\()|\.(?!__)\w+)"
            r"|(?<![\w.])calendar\.(?!__)\w+(?=[ \t]*[(\[])"
        ),
        # #12170: the socket sends, the XML-RPC server class, gRPC channels and servers, a ctypes / cffi library load, and os.fork / pipe / mkfifo.
        "ipc_rpc_bridges": re.compile(PY_IPC_BRIDGES),
        # system_config_mutation (#3084): contract-level absence. stdlib winreg
        # exists but crucible incidence is 0; host config is otherwise file I/O
        # or subprocess (their owners').
        "system_config_mutation": None,
        # --- PHASE 4: APPSEC & AI SENSORS (security-sensitive call patterns and AI-agent signals) ---
        "memory_scraping": re.compile(_PY_MEMORY_SCRAPING),
        "exfiltration_camouflage": re.compile(
            r"(?:\b(?:requests\.(?:post|put|patch)|urllib\.request\.(?:urlopen|Request)|httpx\.(?:post|put|patch))"
            # #12170: a bare `urlopen`, a session's post, an opener's `open`; http.client's `request("POST", ..)` below
            r"|(?<![\w.])urlopen|\b(?:\w{1,40}_)?session\.(?:post|put|patch)|\b(?:\w{1,40}_)?opener\.open)"
            + _EXFIL_ARGS
            + _EXFIL_NAME
            + r"|\.(?:request|putrequest)\s*\(\s*['\"](?:POST|PUT|PATCH)['\"](?:[^()]|\([^()]{0,300}\)){0,600}"
            + _EXFIL_NAME,
            re.I,
        ),
        # #3171 (see c.py): every arm of state_mutation needs `=`, `++`/`--` or a
        # mutator call on the match's own line (call arms bind `[ \t]*\(`, not
        # `\s*\(`, so the rule is provably line-local); eligibility is re-proven at
        # cache build, a later edit that breaks it demotes the rule, never miscounts.
        "_line_gates": ("state_mutation",),
    },
}
