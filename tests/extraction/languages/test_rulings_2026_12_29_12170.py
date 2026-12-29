"""The owner's rulings of 2026-12-29 (#12170) that move a form between families, one block per ruling.

Each entry is (family, counts, [(language, snippet), ...]): the real detector reads the snippet inside a small function.
"""

import pytest

from tests.extraction.test_keyword_depth import WRAP
from tests.tools.family_planted_runner import run_snippet

HANDLER_HOOKUP = [
    (
        "listeners",
        True,
        [
            ("csharp", "button.Click += OnClick;"),
            ("c", 'g_signal_connect(btn, "clicked", G_CALLBACK(on_click), NULL);'),
            ("cpp", "connect(btn, &QPushButton::clicked, this, &W::onClick);"),
            ("javascript", 'emitter.on("data", onData);'),
            ("typescript", 'emitter.on("data", onData);'),
            ("python", 'emitter.on("data", on_data)'),
            ("ruby", "emitter.on(:data) { |d| handle(d) }"),
            ("php", "$emitter->on('data', $handler);"),
            ("java", "button.addActionListener(e -> save());"),
            ("kotlin", "button.setOnClickListener { save() }"),
            ("swift", "NotificationCenter.default.addObserver(self, selector: #selector(f), name: n, object: nil)"),
            (
                "objective-c",
                "[[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(f) name:n object:nil];",
            ),
            ("dart", "stream.listen((e) => handle(e));"),
            ("lua", 'emitter:on("data", handler)'),
            ("perl", "$emitter->on(data => sub { 1 });"),
            ("cpp", 'node->create_subscription<Msg>("t", 10, cb);'),
            ("cpp", 'bus.subscribe("t", cb);'),
            ("crystal", 'bus.subscribe("t", cb)'),
            ("go", "bus.Subscribe(cb)"),
            ("kotlin", "flow.collect { use(it) }"),
            ("ruby", 'bus.subscribe("t", cb)'),
            ("powershell", "Register-ObjectEvent $x Changed -Action {}"),
            ("tcl", "trace add variable x write cb"),
            ("swift", "p.assign(to: \\.name, on: self)"),
        ],
    ),
    (
        "events",
        False,
        [
            ("csharp", "button.Click += OnClick;"),
            ("c", 'g_signal_connect(btn, "clicked", G_CALLBACK(on_click), NULL);'),
            ("cpp", "connect(btn, &QPushButton::clicked, this, &W::onClick);"),
            ("javascript", 'emitter.on("data", onData);'),
            ("typescript", 'emitter.on("data", onData);'),
            ("python", 'emitter.on("data", on_data)'),
            ("ruby", "emitter.on(:data) { |d| handle(d) }"),
            ("php", "$emitter->on('data', $handler);"),
            ("java", "button.addActionListener(e -> save());"),
            ("kotlin", "button.setOnClickListener { save() }"),
            ("swift", "NotificationCenter.default.addObserver(self, selector: #selector(f), name: n, object: nil)"),
            (
                "objective-c",
                "[[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(f) name:n object:nil];",
            ),
            ("dart", "stream.listen((e) => handle(e));"),
            ("lua", 'emitter:on("data", handler)'),
            ("perl", "$emitter->on(data => sub { 1 });"),
            ("cpp", 'node->create_subscription<Msg>("t", 10, cb);'),
            ("cpp", 'bus.subscribe("t", cb);'),
            ("crystal", 'bus.subscribe("t", cb)'),
            ("go", "bus.Subscribe(cb)"),
            ("kotlin", "flow.collect { use(it) }"),
            ("ruby", 'bus.subscribe("t", cb)'),
            ("powershell", "Register-ObjectEvent $x Changed -Action {}"),
            ("tcl", "trace add variable x write cb"),
            ("swift", "p.assign(to: \\.name, on: self)"),
        ],
    ),
    ("events", True, [("csharp", "Changed?.Invoke(this, args);")]),
]

PLAIN_EXIT = [
    (
        "high_risk_execution",
        True,
        [
            ("dockerfile", "RUN test -f x || exit 1"),
            ("makefile", "all:\n\tif [ -z x ]; then exit 1; fi"),
            ("yaml", "run: |\n  exit 1"),
        ],
    ),
    ("panics_and_aborts", False, [("dockerfile", "RUN test -f x || exit 1"), ("yaml", "run: |\n  exit 1")]),
    (
        "high_risk_execution",
        True,
        [
            ("shell", "exit 1"),
            ("rexx", "EXIT 8"),
            ("clist", "EXIT CODE(8)"),
            ("powershell", "exit 1"),
            ("pli", " STOP;"),
        ],
    ),
    (
        "panics_and_aborts",
        False,
        [
            ("shell", "exit 1"),
            ("rexx", "EXIT 8"),
            ("clist", "EXIT CODE(8)"),
            ("powershell", "exit 1"),
            ("pli", " STOP;"),
        ],
    ),
    (
        "panics_and_aborts",
        True,
        [("powershell", "[Environment]::Exit(2)"), ("python", "sys.exit(1)"), ("java", "System.exit(1);")],
    ),
]

SQL_COALESCE = [
    (
        "safety",
        True,
        [
            ("postgresql", "SELECT COALESCE(a, 0) FROM t;"),
            ("sqlite", "SELECT COALESCE(a, 0) FROM t;"),
            ("db2_sql", "SELECT COALESCE(A, 0) FROM T;"),
        ],
    ),
    (
        "branch",
        True,
        [
            ("postgresql", "SELECT COALESCE(a, 0) FROM t;"),
            ("sqlite", "SELECT COALESCE(a, 0) FROM t;"),
            ("db2_sql", "SELECT COALESCE(A, 0) FROM T;"),
        ],
    ),
]

SQL_WRITES = [
    (
        "state_mutation",
        True,
        [
            ("db2_sql", "SELECT A INTO :B FROM T;"),
            ("db2_sql", "DELETE FROM T WHERE A = 1;"),
            ("db2_sql", "TRUNCATE TABLE T;"),
            ("postgresql", "SELECT a INTO b FROM t;"),
            ("postgresql", "DELETE FROM T WHERE A = 1;"),
            ("postgresql", "TRUNCATE TABLE T;"),
            ("sqlite", "DELETE FROM T WHERE A = 1;"),
        ],
    )
]

LOCKS_AND_ERRORS_SKIPPED = [
    (
        "safety_bypasses",
        True,
        [
            ("db2_sql", "SELECT A FROM T WITH UR;"),
            ("db2_sql", "SELECT A FROM T SKIP LOCKED DATA;"),
            ("postgresql", "SELECT a FROM t FOR UPDATE SKIP LOCKED;"),
            ("rexx", 'X = MSG("OFF")'),
            ("clist", "CONTROL NOMSG"),
            ("livecode", "lock errorDialogs"),
            ("makefile", "-include deps.mk"),
            ("cobol", "           EXEC SQL SELECT A INTO :B FROM T WITH UR END-EXEC."),
            ("pli", " EXEC SQL SELECT A INTO :B FROM T WITH UR;"),
        ],
    )
]

LOOP_JUMP = [
    (
        "branch",
        False,
        [
            ("python", "break"),
            ("python", "continue"),
            ("javascript", "break;"),
            ("javascript", "continue;"),
            ("typescript", "continue;"),
            ("java", "break;"),
            ("java", "continue;"),
            ("c", "break;"),
            ("c", "continue;"),
            ("cpp", "break;"),
            ("csharp", "break;"),
            ("go", "continue"),
            ("rust", "break;"),
            ("rust", "continue;"),
            ("ruby", "next"),
            ("ruby", "break"),
            ("php", "continue;"),
            ("kotlin", "continue"),
            ("swift", "break"),
            ("perl", "next;"),
            ("perl", "last;"),
            ("lua", "break"),
            ("shell", "break"),
            ("shell", "continue"),
            ("powershell", "continue"),
            ("tcl", "continue"),
            ("r", "next"),
            ("r", "break"),
            ("julia", "continue"),
            ("dart", "break;"),
            ("scala", "break()"),
            ("groovy", "continue"),
            ("objective-c", "break;"),
            ("zig", "break;"),
            ("nim", "continue"),
            ("crystal", "next"),
            ("matlab", "break"),
            ("fortran", "cycle"),
            ("fortran", "exit"),
            ("ada", "exit;"),
            ("pli", " LEAVE;"),
            ("rexx", "LEAVE"),
            ("rexx", "ITERATE"),
            ("solidity", "continue;"),
            ("apex", "continue;"),
            ("abap", "CONTINUE."),
            ("abap", "EXIT."),
            ("livecode", "next repeat"),
            ("cobol", "           EXIT PERFORM."),
        ],
    ),
    ("branch", True, [("livecode", "repeat 3 times")]),
]

TYPE_NAME_ALONE = [
    (
        "ssr_boundaries",
        False,
        [
            ("go", "var w http.ResponseWriter"),
            ("ruby", "obj.respond_to?(:x)"),
            ("python", "x: HttpResponse = r"),
            ("rust", "use axum::Router;"),
            ("java", "HttpServletResponse resp = r;"),
            ("csharp", "IViewComponentResult r = x;"),
            ("php", "function f(Response $r) {}"),
        ],
    )
]

SOCKET_OR_FOREIGN_CALL = [
    (
        "ipc_rpc_bridges",
        False,
        [
            ("ruby", "Net::HTTP.get(uri)"),
            ("swift", "URLSession.shared.dataTask(with: url)"),
            ("python", "requests.get(url)"),
            ("java", "HttpClient.newHttpClient();"),
            ("csharp", "var c = new HttpClient();"),
            ("go", "http.Get(url)"),
            ("javascript", "fetch(url);"),
            ("typescript", "fetch(url);"),
            ("kotlin", "val c = OkHttpClient()"),
            ("rust", "reqwest::get(url).await?;"),
            ("php", "curl_exec($ch);"),
        ],
    ),
    (
        "ipc_rpc_bridges",
        True,
        [
            ("python", "s = socket.create_connection((h, p))"),
            ("python", 'lib = ctypes.CDLL("libc.so.6")'),
            ("java", "Socket s = new Socket(h, p);"),
            ("java", "native int add(int a, int b);"),
            ("csharp", "var c = new TcpClient(h, p);"),
            ("csharp", '[DllImport("k.dll")] static extern int F();'),
            ("go", 'conn, err := net.Dial("tcp", addr)'),
            ("rust", "let s = TcpStream::connect(a)?;"),
            ("rust", 'extern "C" { fn f(); }'),
            ("javascript", "const s = net.connect(80, h);"),
            ("ruby", "s = TCPSocket.new(h, p)"),
            ("kotlin", "val s = Socket(h, p)"),
            ("php", "$s = fsockopen($h, $p);"),
            ("swift", '@_silgen_name("f") func f()'),
            ("typescript", "const s = net.connect(80, h);"),
            ("haskell", 'foreign import ccall "sin" c_sin :: Double -> Double'),
            ("livecode", 'public foreign handler MCMapEvalEmpty(out rMap as Map) returns nothing binds to "<builtin>"'),
        ],
    ),
]

SORT_AND_NULL = [
    (
        "comprehensions",
        False,
        [
            ("csharp", "xs.OrderBy(x => x.Id);"),
            ("go", "sort.Slice(xs, func(i, j int) bool { return xs[i] < xs[j] })"),
            ("python", "sorted(xs)"),
            ("javascript", "xs.sort();"),
            ("typescript", "xs.sort();"),
            ("java", "Collections.sort(xs);"),
            ("kotlin", "xs.sortedBy { it.id }"),
            ("ruby", "xs.sort_by { |x| x.id }"),
            ("rust", "xs.sort();"),
            ("swift", "xs.sorted()"),
            ("php", "usort($xs, $f);"),
            ("scala", "xs.sortBy(_.id)"),
            ("dart", "xs.sort();"),
            ("groovy", "xs.sort()"),
            ("perl", "sort @xs;"),
            ("elixir", "Enum.sort(xs)"),
            ("haskell", "sort xs"),
            ("julia", "sort(xs)"),
            ("r", "sort(x)"),
        ],
    ),
    (
        "pointers",
        False,
        [
            ("c", "p = NULL;"),
            ("cpp", "auto p = nullptr;"),
            ("csharp", "var p = IntPtr.Zero;"),
            ("rust", "let p = std::ptr::null();"),
            ("ruby", "p = Fiddle::NULL"),
            ("swift", "p = nil"),
            ("objective-c", "p = NULL;"),
            ("go", "p = nil"),
        ],
    ),
    ("pointers", True, [("csharp", "IntPtr p = q;"), ("rust", "let p = ptr::read(q);")]),
]

RULINGS = {
    "handler_hookup": HANDLER_HOOKUP,
    "plain_exit": PLAIN_EXIT,
    "sql_coalesce": SQL_COALESCE,
    "sql_writes": SQL_WRITES,
    "locks_and_errors_skipped": LOCKS_AND_ERRORS_SKIPPED,
    "loop_jump": LOOP_JUMP,
    "type_name_alone": TYPE_NAME_ALONE,
    "socket_or_foreign_call": SOCKET_OR_FOREIGN_CALL,
    "sort_and_null": SORT_AND_NULL,
}


@pytest.mark.parametrize(
    ("family", "counts", "lang", "code"),
    [
        (family, counts, lang, code)
        for rows in RULINGS.values()
        for family, counts, cases in rows
        for lang, code in cases
    ],
)
def test_ruling(family: str, counts: bool, lang: str, code: str) -> None:
    head, tail, indent = WRAP.get(lang, ("", "", ""))
    body = "\n".join(indent + line for line in code.split("\n"))
    found = run_snippet(lang, family, head + body + tail) - run_snippet(lang, family, head + tail)
    assert (found > 0) is counts
