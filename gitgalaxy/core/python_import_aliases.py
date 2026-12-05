"""Python calls through a name an import bound (#9590).

The python rules for `regex_execution`, `thread_sleeps`, `io`, `events`, `time_date_logic` and `listeners` are vocabularies of module-qualified spellings
(`re.sub`, `time.sleep`, `urllib.request.urlopen`). A file's own import line picks other names:
`from time import sleep as nap`, `import urllib.request as ur`, `from re import sub`. No static regex can know those
names, so this module reads the segment's import lines, resolves each local name to its dotted target, and reports
the call sites that reach a target of one of the families in `SIGNAL_TARGETS`. It also reads `name = re.compile(...)`
assignments and reports the pattern-method calls on those names (#9591, `compiled_pattern_hits`).

Bounded and linear: line-anchored import patterns over disjoint character classes, one call pattern per bound name.
The detector adds the hits that the family's own rule did not already count (`alias_hits`).
"""

from __future__ import annotations

import re

# family -> exact dotted callables (the call is a site of the family)
SIGNAL_TARGETS: dict[str, frozenset[str]] = {
    "regex_execution": frozenset(
        f"re.{n}" for n in ("compile", "search", "match", "fullmatch", "sub", "subn", "findall", "finditer", "split")
    ),
    "thread_sleeps": frozenset({"time.sleep", "asyncio.sleep", "anyio.sleep"}),
    "listeners": frozenset({"signal.signal"}),  # #9605: `from signal import signal`, `import signal as sg`
    # #9595: clock reads, calendar value constructors and calendar / format / parse calls
    "time_date_logic": frozenset(
        {f"datetime.{n}" for n in ("datetime", "date", "time", "timedelta", "timezone")}
        | {
            f"datetime.datetime.{n}"
            for n in (
                "now",
                "utcnow",
                "today",
                "fromtimestamp",
                "utcfromtimestamp",
                "fromisoformat",
                "fromordinal",
                "fromisocalendar",
                "strptime",
                "combine",
            )
        }
        | {f"datetime.date.{n}" for n in ("today", "fromtimestamp", "fromisoformat", "fromordinal", "fromisocalendar")}
        | {"datetime.time.fromisoformat"}
        | {
            f"time.{n}{ns}"
            for n in ("time", "perf_counter", "monotonic", "process_time", "thread_time")
            for ns in ("", "_ns")
        }
        | {f"time.{n}" for n in ("gmtime", "localtime", "mktime", "strftime", "strptime", "ctime", "asctime")}
        | {
            f"calendar.{n}"
            for n in (
                "Calendar",
                "TextCalendar",
                "HTMLCalendar",
                "LocaleTextCalendar",
                "LocaleHTMLCalendar",
                "calendar",
                "month",
                "monthcalendar",
                "monthrange",
                "weekday",
                "weekheader",
                "firstweekday",
                "setfirstweekday",
                "isleap",
                "leapdays",
                "prcal",
                "prmonth",
                "timegm",
            )
        }
    ),
    # #9602: broker and bus client constructors (`from confluent_kafka import Producer`)
    "events": frozenset(
        {f"kafka.{n}" for n in ("KafkaProducer", "KafkaConsumer", "KafkaAdminClient", "admin.KafkaAdminClient")}
        | {f"aiokafka.{n}" for n in ("AIOKafkaProducer", "AIOKafkaConsumer", "admin.AIOKafkaAdminClient")}
        | {
            f"confluent_kafka.{n}"
            for n in ("Producer", "Consumer", "SerializingProducer", "DeserializingConsumer", "admin.AdminClient")
        }
        | {
            f"pika.{n}"
            for n in (
                "BlockingConnection",
                "SelectConnection",
                "adapters.BlockingConnection",
                "adapters.asyncio_connection.AsyncioConnection",
                "adapters.tornado_connection.TornadoConnection",
                "adapters.twisted_connection.TwistedProtocolConnection",
                "adapters.gevent_connection.GeventConnection",
            )
        }
        | {f"kombu.{n}" for n in ("Connection", "Producer", "Consumer")}
        | {"aio_pika.connect", "aio_pika.connect_robust", "nats.connect", "pulsar.Client"}
    ),
    "io": frozenset(
        {
            "urllib.request.urlopen",
            "urllib.request.urlretrieve",
            "urllib.request.Request",
            "http.client.HTTPConnection",
            "http.client.HTTPSConnection",
            "ftplib.FTP",
            "ftplib.FTP_TLS",
            "smtplib.SMTP",
            "smtplib.SMTP_SSL",
            "smtplib.LMTP",
            "poplib.POP3",
            "poplib.POP3_SSL",
            "imaplib.IMAP4",
            "imaplib.IMAP4_SSL",
            "telnetlib.Telnet",
            "xmlrpc.client.ServerProxy",
            "websockets.connect",
            "websockets.serve",
            "getpass.getpass",
            "socket.socket",
            "socket.create_connection",
        }
        | {
            f"{m}.{v}"
            for m in ("requests", "httpx")
            for v in ("get", "post", "put", "delete", "head", "patch", "request")
        }
        | {
            f"os.{n}"
            for n in (
                "walk",
                "listdir",
                "scandir",
                "remove",
                "unlink",
                "rename",
                "replace",
                "makedirs",
                "mkdir",
                "rmdir",
                "removedirs",
            )
        }
    ),
}

# io: any member call through a module binding is an I/O call (`rq.get(...)` after `import requests as rq`). pathlib is left out:
# `Path(p)` builds a value, the read/write method after it is the I/O site.
_IO_MODULES = frozenset({"requests", "httpx", "aiohttp", "boto3", "socket", "psycopg2", "psycopg", "asyncpg"})

_DOTTED = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*"
_IMPORT_LINE = re.compile(r"(?m)^[ \t]*import[ \t]+([^\n#;]{1,1000})")
_FROM_LINE = re.compile(r"(?m)^[ \t]*from[ \t]+(" + _DOTTED + r")[ \t]+import[ \t]+(\([^)]{0,3000}\)|[^\n#;]{1,1000})")
_AS_PAIR = re.compile(r"^(" + _DOTTED + r")(?:[ \t\r\n]+as[ \t\r\n]+([A-Za-z_]\w*))?$")

_PREFILTER = re.compile(r"\bimport\b")


def import_bindings(code: str) -> dict[str, str]:
    """Local name -> dotted target for the renaming imports and from-imports of `code` (the last binding wins).
    A plain `import a.b` binds `a` to itself, which the qualified rules already read, so it is not listed."""
    out: dict[str, str] = {}
    for m in _IMPORT_LINE.finditer(code):
        for part in m.group(1).split(","):
            pm = _AS_PAIR.match(part.strip())
            if pm and pm.group(2):
                out[pm.group(2)] = pm.group(1)
    for m in _FROM_LINE.finditer(code):
        module = m.group(1)
        names = m.group(2).strip()
        if names.startswith("("):
            names = names[1:-1]
        for part in names.split(","):
            pm = _AS_PAIR.match(part.strip().replace("\n", " "))
            if pm and "." not in pm.group(1):
                out[pm.group(2) or pm.group(1)] = f"{module}.{pm.group(1)}"
    return out


def _family(full: str, attrs: str) -> str | None:
    for fam, targets in SIGNAL_TARGETS.items():
        if full in targets:
            return fam
    # any member call through a MODULE binding (`rq.anything(`), never a from-imported name (`select(` from sqlalchemy)
    if attrs and "." in full and full.split(".", 1)[0] in _IO_MODULES:
        return "io"
    return None


# #9591: a name bound to a compiled pattern (`header = re.compile(...)`, `self._kv = re.compile(...)`). The python
# `regex_execution` rule counts the method form (`.match(` ...) only on a receiver whose NAME reads as a pattern, so a
# compiled pattern under any other name (`header`, `kvPair`, `cont1`) is recovered here from its assignment.
_COMPILED_BINDING = re.compile(
    r"(?m)^[ \t]*(?:(?:self|cls)\.)?([A-Za-z_]\w{0,80})[ \t]*(?::[^=\n]{0,80})?=[ \t]*re\.compile[ \t]*\("
)
_PATTERN_METHODS = r"(?:finditer|fullmatch|findall|subn|match|search)"


def compiled_pattern_hits(code: str) -> list[tuple[int, int]]:
    """Spans of `.match(`-family calls on a name the file binds to `re.compile(...)` (bare, `self.`/`cls.`
    attribute, or indexed). A name the file also `def`s or `class`es is the file's own and is skipped."""
    if "compile" not in code:
        return []
    names = {m.group(1) for m in _COMPILED_BINDING.finditer(code)}
    spans: list[tuple[int, int]] = []
    for name in sorted(names):
        if re.search(r"\b(?:def|class)[ \t]+" + re.escape(name) + r"\b", code):
            continue
        call = re.compile(
            r"(?<![\w'\"])" + re.escape(name) + r"(?:\[[^\[\]\n]{0,40}\])?\." + _PATTERN_METHODS + r"[ \t]*\("
        )
        spans.extend((m.start(), m.end()) for m in call.finditer(code))
    return spans


def alias_hits(code: str) -> dict[str, list[tuple[int, int]]]:
    """`{family: [(start, end), ...]}`: calls of a bound name that resolve to a target of the family. A name the file
    also `def`s or `class`es is the file's own and is skipped. Includes `compiled_pattern_hits` as `regex_execution`."""
    hits: dict[str, list[tuple[int, int]]] = {}
    compiled = compiled_pattern_hits(code)
    if compiled:
        hits["regex_execution"] = compiled
    if "import" not in code or not _PREFILTER.search(code):
        return hits
    bindings = import_bindings(code)
    for local, dotted in bindings.items():
        if re.search(r"\b(?:def|class)[ \t]+" + re.escape(local) + r"\b", code):
            continue
        call = re.compile(r"(?<![\w.'\"])" + re.escape(local) + r"((?:\.[A-Za-z_]\w*)*)[ \t]*\(")
        for m in call.finditer(code):
            fam = _family(dotted + m.group(1), m.group(1))
            if fam:
                hits.setdefault(fam, []).append((m.start(), m.end()))
    return hits
