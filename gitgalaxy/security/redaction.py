"""Keep every secret the scan can recognize out of everything it writes.

`secret_text.redact_secrets` cleans one text by its shape. That is not enough on its own: a password of eight characters
has no shape once it is cut from its name, and a key loses its BEGIN line when a comment is shortened. So the scan works
in two steps:

  1. `find_secrets(text)` reads each file whole, where the context is, and returns the secret VALUES in it. They live in
     memory only and are never written.
  2. `Redactor` walks what is about to be written, after every name has been resolved, and replaces those values wherever
     they turn up, then applies the shapes. Equal secrets get the same marker, so equal keys stay equal.

These patterns feed redaction only. They never fail a build and never reach a score: what they catch beyond the checks'
own signatures is hidden, not reported.
"""

import logging
import re
from collections.abc import Iterable, Iterator
from typing import Any, NamedTuple

from gitgalaxy.security.credential_lexicon import CODE_CREDENTIAL_ALTERNATION
from gitgalaxy.security.secret_text import (
    _PLACEHOLDER,
    REDACTED,
    key_spans,
    redact_secrets,
    secret_patterns,
    url_logins,
)

# Set to "1" by the COBOL translator for its own scan: it ports the literals, so its database must hold them.
KEEP_SOURCE_LITERALS = "GITGALAXY_KEEP_SOURCE_LITERALS"

STRONG = 12  # a value this long, or shorter with letters and digits mixed, may be replaced anywhere in the scan

# --- secrets with a shape of their own ---------------------------------------------------------------------------------
# A very specific prefix may be glued to what stands before it; the others need a lookbehind. No closing `\b`: a token may
# end in `-`, `+` or `/`.
_TOKENS = re.compile(
    r"gh[pousr]_[0-9A-Za-z]{30,255}|github_pat_\w{40,255}|LS0tLS1CRUdJTi[0-9A-Za-z+/=]{20,}"
    r"|(?<![A-Za-z0-9])(?:gl(?:pat|oas|dt|rt|rtr|cbt|ptt|ft|imt|agent|wt|soat|ffct)-(?=[A-Za-z_-]*[0-9])[0-9A-Za-z_-]{18,}(?:\.[0-9A-Za-z_-]+){0,3}"
    r"|xox[a-z](?:\.xox[a-z])?-[0-9A-Za-z-]{10,}|xapp-[0-9A-Za-z-]{10,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|GOCSPX-[0-9A-Za-z_-]{20,}|ya29\.[0-9A-Za-z_-]{20,}"
    r"|[rs]k_(?:live|test)_[0-9A-Za-z]{16,}|whsec_[0-9A-Za-z+/=]{20,}|SG\.[0-9A-Za-z_-]{16,}\.[0-9A-Za-z_-]{16,}"
    r"|npm_[0-9A-Za-z]{30,}|pypi-[0-9A-Za-z_-]{40,}|dckr_pat_[0-9A-Za-z_-]{20,}|hf_[0-9A-Za-z]{30,}"
    r"|sk-(?=[a-z-]*[0-9A-Z])[0-9A-Za-z_-]{20,}|gsk_[0-9A-Za-z]{30,}|dapi[0-9a-f]{32}(?:-\d)?"
    r"|shp(?:at|ca|pa|ss)_[0-9a-fA-F]{32}|\d{8,10}:AA[0-9A-Za-z_-]{32,34}|do[opr]_v1_[0-9a-f]{64}"
    r"|hv[sbr]\.[0-9A-Za-z_-]{20,}|glsa_[0-9A-Za-z_]{30,}|AGE-SECRET-KEY-1[0-9A-Z]{50,}"
    r"|eyJ[0-9A-Za-z_-]{8,}\.[0-9A-Za-z_-]{8,}(?:\.[0-9A-Za-z_-]*){1,3})"
)
_HOOKS = re.compile(  # a secret that is part of an address's path
    r"(?:hooks\.slack\.com/(?:services|workflows|triggers)/|discord(?:app)?\.com/api/webhooks/\d+/|api\.telegram\.org/bot)"
    r"([^\s\"'<>`)]{16,})",
    re.I,
)
_QUERY = re.compile(
    r"[?&;](?:[A-Za-z0-9_.-]{0,30}(?:token|secret|password|passwd|pwd|api[_-]?key|signature|credential)|sig|key|auth)"
    r"=([^\s&#\"'<>`;,)]{6,})",
    re.I,
)
_HEADER = re.compile(r"\b(?:bearer|basic)\s{1,3}(?=[A-Za-z._~+/=-]{0,80}[0-9])([A-Za-z0-9._~+/=-]{12,})", re.I)
_CURL_USER = re.compile(r"\bcurl\b[^\n]{0,300}?\s(?:-u|--user)[ =]?[\"']?[^\s:\"']{0,100}:([^\s\"']{3,})", re.I)
_FLAG = re.compile(
    r"\bsshpass\s{1,3}-p\s{0,3}[\"']?([^\s\"']{3,200})|\bmysql\w{0,10}\b[^\n]{0,200}?\s-p([^\s\"']{4,200})"
    r"|\s--(?:password|passwd|pass|token|secret|api-key)[= ][\"']?(?=[^\s\"']{0,200}\d)([^\s\"'$<{-][^\s\"']{5,200})",
    re.I,
)
# A login without a scheme: `bob:x@db.example`, `thin:bob/x@db:1521`.
_BARE_LOGIN = re.compile(
    r"(?<![\w/.:@-])[\w.-]{1,64}:([^\s:@/\"'<>]{6,200})@[\w-]+\.\w|\w/([^\s/@:\"'<>]{4,64})@[\w.-]{1,200}:\d"
)
# A secret written as adjacent pieces: `"ghp_abc" + "def"`.
_PIECES = re.compile(
    r"[\"']((?:gh[pousr]_|glpat-|sk[-_]|xox[a-z]-|npm_|AKIA|eyJ)[^\s\"']{6,200})[\"']"
    r"(?:\s{0,20}(?:\+|\.|&|\|\|)?\s{0,20}[\"']([^\s\"']{6,200})|\s{0,3},\s{0,3}[\"']([^\s\"']{20,200}))[\"']"
)
# Cheap words that must stand in the lowercased text before the pattern is tried.
_GATED = (
    (_HOOKS, ("hooks.slack", "discord", "api.telegram")),
    (_QUERY, ("=",)),
    (_HEADER, ("bearer", "basic")),
    (_CURL_USER, ("curl",)),
    (_FLAG, ("sshpass", "mysql", " --pass", " --token", " --secret", " --api-key")),
)

# --- a value named as a password ---------------------------------------------------------------------------------------
_PASSWORD_NAME = (
    r"(?<!by)(?<!com)(?<!tres)(?<!sur)pass(?!ed|es|ing|eng|ive|age|ion)(?:word|wd|phrase|code)?|pwd|pswd|psw|passwort|kennwort"  # noqa: S105 -- names, not a password
    r"|senha|contrase(?:n|ñ)a|wachtwoord|passord"
)
_NAME = re.compile(
    rf"(?<![A-Za-z0-9_.&-])(?P<name>[A-Za-z0-9_.&-]{{0,60}}?(?:{_PASSWORD_NAME}|{CODE_CREDENTIAL_ALTERNATION}"
    r"|access[_-]?key|account[_-]?key|pw)[A-Za-z0-9_-]{0,40})",
    re.I,
)
_LITERAL = r"[XNGZ]?(?P<q>['\"])(?P<value>(?:(?!(?P=q))[^\n]|(?P=q){2}){1,400})(?P=q)"
# What may follow a name and hold its value. Each is tried where a name ends, so the names are searched for only once.
_AFTER_QUOTED = re.compile(  # name = "x", "name": "x", name: str = "x"
    r"[\"'\])]{0,3}(?:\s{0,3}:\s{0,3}[A-Za-z_&][\w<>\[\]&?.,]{0,30})?\s{0,20}(?::=|=>|==|[:=])\s{0,20}"
    r"[A-Za-z&]{0,2}\(?(?P<q>[\"'`])(?P<value>(?:(?!(?P=q))[^\n\\]|\\.|(?P=q){2}){1,400})(?P=q)",
    re.I,
)
_AFTER_BARE = re.compile(r"[\"']?\s{0,3}[:=]\s{0,3}(?P<value>[^\s\"'`,;(){}\[\]<>]{4,400})(?![(\[])")
_AFTER_MORE = (
    re.compile(r"[\"']\s{0,3},\s{0,3}" + _LITERAL, re.I),  # getenv("DB_PASSWORD", "x")
    re.compile(
        r":?==\s{1,20}BY\s{1,20}==['\"]?(?P<value>[^'\"=\n]{2,100})['\"]?==", re.I
    ),  # REPLACING ==:PWD:== BY ==x==
    re.compile(r"=['\"]\s{0,20}(?:\|\||[,&+])?\s{0,20}" + _LITERAL, re.I),  # 'PWD=' 'x'
    # the name on one line, the value on the next
    re.compile(r"[\"']?\s{0,3}[:=][ \t]{0,3}\\?\r?\n[\s#*/;!>-]{0,40}[\"']?(?P<value>[^\s\"',;]{12,400})"),
)
_AFTER_NEXT_QUOTED = re.compile(r"[\"']?\s{0,3}[:=][ \t]{0,3}\\?\r?\n[\s#*/;!>-]{0,40}" + _LITERAL)
_AFTER_SPACE = re.compile(r"[ \t]{1,3}" + _LITERAL, re.I)  # password 'x'
_AFTER_LIST = re.compile(r"\s{0,3}[:=]\s{0,3}\[(?P<items>[^\]\n]{1,2000})\]")
_SQL_PASSWORD = re.compile(
    r"\b(?:IDENTIFIED\s{1,20}BY(?:\s{1,20}VALUES)?|ENCRYPTION\s{1,20}PASSWORD(?:\s{0,20}=)?)\s{0,40}(?P<quote>[\"'])?(?P<value>[^\s\"';,)]{3,200})",
    re.I,
)

# A name that talks about a password without holding one.
_NOT_THE_VALUE = re.compile(
    r"(?:flag|sw|switch|prompt|msg|message|expired?|expiry|len|length|file|path|name|label|field|column|header|title|text"
    r"|hint|help|error|url|uri|type|status|count|cnt|min|max|attempts?|policy|regex|pattern|id|ind|format|days|date|env|var)"
    r"s?\d{0,3}$",
    re.I,
)
_BROAD_NAME = re.compile(r"token|secret|key|clave|credentials|haslo|hasło", re.I)
_PASSWORD_WORD = re.compile(_PASSWORD_NAME + r"|pw\b", re.I)
_DULL = re.compile(
    r"\A(?:true|false|null|none|name|path|value|user|username|key|nil|yes|no|on|off|undefined|optional|required|string|str|text|spaces?|zeros?|zeroes|low-values?"
    r"|high-values?|change[-_ ]?me|password|passwd|secret|token|example|redacted|x{1,80}|\*{1,80}|\.{1,80}|-{1,80}|<[^>]{0,80}>|your[-_ ].{0,80}|.{0,80}[-_]here)\Z",
    re.I,
)

_ITEM = rf"(?P<name>[A-Z0-9_@#$-]{{0,30}}?(?:{_PASSWORD_NAME}|PW)[A-Z0-9_@#$-]{{0,30}})"

# --- mainframe shapes ----------------------------------------------------------------------------------------------------
_MAINFRAME = (
    # a COBOL item, with its PIC and VALUE on one line or several; also inside a comment
    re.compile(
        r"\b\d\d?[ \t]+" + _ITEM + r"\s(?:(?!\bVALUES?\b)[^'\"]){0,200}?\bVALUES?\s+(?:IS\s+|ARE\s+)?" + _LITERAL,
        re.I,
    ),
    re.compile(
        r"\b\d\d?[ \t]+" + _ITEM + r"\s(?:(?!\bVALUES?\b)[^'\"]){0,200}?\bVALUES?\s+(?:IS\s+)?(?P<value>\d{4,18})\b",
        re.I,
    ),
    re.compile(
        r"(?<![\w@#$-])" + _ITEM + r"\s(?:(?!\bINIT)[^;'\"]){0,200}?\bINIT(?:IAL)?\s{0,3}\(\s*" + _LITERAL, re.I
    ),
    re.compile(r"^" + _ITEM + r"\s+DFHMDF\b(?:(?!DFHMDF)[\s\S]){0,400}?\b(?:INITIAL|GINIT)=" + _LITERAL, re.I | re.M),
    re.compile(
        r"^" + _ITEM + r"\s+DFHMDF\b(?:(?!DFHMDF)[\s\S]){0,400}?\bXINIT=(?P<value>[0-9A-F]{4,200})", re.I | re.M
    ),
    re.compile(
        r"\bDFHMDF\b(?:(?!DFHMDF)[\s\S]){0,300}?\bDRK\b(?:(?!DFHMDF)[\s\S]){0,300}?\bINITIAL='([^'=\s]{3,100})'", re.I
    ),
    re.compile(r"\bPASSWORD=\(?(?![&,)])([A-Za-z0-9@#$]{1,8})(?:,([A-Za-z0-9@#$]{1,8}))?"),
    re.compile(
        r"\b(?:PASS(?:WORD|WD|PHRASE)?|PHRASE|MASTERPW|CONTROLPW|UPDATEPW|READPW|BINDPASSWORD)"
        r"\(\s*(?P<quote>['\"])?(?![&:)])(?P<value>[^'\")\n]{1,100})",
        re.I,
    ),
    re.compile(
        r"\bUSER[ \t]+[^\s]{1,64}[ \t\r\n]+USING[ \t]+(?![:&?])(?P<quote>['\"])?(?P<value>[^\s'\";:)]{1,64})", re.I
    ),
    re.compile(r"^[ \t]*USER[ \t]+[^\s&]+[ \t]+(?![&:])(\S{1,32})[ \t]*(?:\d{8})?$", re.I | re.M),
    re.compile(r"^[ \t]*PASS[ \t]+(?![&:])(\S{1,32})[ \t]*(?:\d{8})?$", re.I | re.M),
    re.compile(r"\bMOVE\s+" + _LITERAL + r"\s+TO\s+(?P<name>[A-Z0-9-]{1,30})", re.I),
    re.compile(r"\bSET\s+&?(?P<name>[A-Z0-9_@#$]{1,30})\s*=\s*['\"]?(?P<value>[A-Za-z0-9@#$]{1,100})", re.I),
    re.compile(
        r"\bPARM=\(?['\"][^'\"\n]{0,100}?\b(?:PASSWORD|PASSWD|PWD|PSWD|PW)[=/ ][ ]?(?![&:])([^\s,'\"/)]{3,32})", re.I
    ),
    re.compile(r"\bPARM=\(?['\"][A-Z0-9@#$]{1,8}/(?![&:])([^\s,'\"/)]{3,32})", re.I),
    re.compile(r"\b(?:IN|OUT)(?:FILE|DATASET)\([^()/\s]{1,44}/([^()\s]{1,8})\)", re.I),
    re.compile(r"\bCALL\s+'[^'\n]{1,60}'\s+'[^'/\s]{1,8}/([^'\s]{3,8})'", re.I),
)
_MAINFRAME_LANGUAGES = frozenset(
    [
        "cobol",
        "jcl",
        "pli",
        "hlasm",
        "assembly",
        "rexx",
        "bms",
        "csd",
        "sql",
        "clist",
        "ims",
        "easytrieve",
        "cics_bms",
        "cics_csd",
    ]
)
_MAINFRAME_HINT = re.compile(
    r"^//\S*\s+(?:JOB|EXEC|DD|PROC|SET)\b|\bEXEC\s+(?:CICS|SQL)\b|\bCONNECT\s+TO\b|\b(?:ADDUSER|ALTUSER)\b|\bDFHMDF\b"
    r"|\bPROGRAM-ID\b|\bPIC\s+[X9]",
    re.I | re.M,
)
# The bare `userid password` line of an FTP deck stands right after the host line.
_FTP_STEP = re.compile(r"\bPGM=(?:FTP|EZAFTP\w*)\b", re.I)
_FTP_LOGIN = re.compile(r"^(?!//|/\*)[ \t]*[A-Za-z0-9@#$._-]{1,64}[ \t]+(\S{3,64})[ \t]*$")
_KEY_BODY = re.compile(r"[A-Za-z0-9+/=]{16,}")

# The costly patterns are run only near a word they need: most files name no credential at all. Plain substrings of the
# lowercased text, because that search is far cheaper than one case-insensitive pattern.
STEMS = (
    *[
        "pass",
        "pwd",
        "pswd",
        "psw",
        "secret",
        "token",
        "credential",
        "apikey",
        "api_key",
        "api-key",
        "privatekey",
        "private_key",
        "private-key",
    ],
    *[
        "accountkey",
        "account_key",
        "account-key",
        "accesskey",
        "access_key",
        "access-key",
        "senha",
        "contrase",
        "clave",
        "kennwort",
        "wachtwoord",
    ],
    *[
        "senord",
        "adgangskode",
        "salasana",
        "haslo",
        "hasło",
        "mot-de-",
        "mot_de_",
        "motde",
        "ssh-rsa",
        "ssh-dss",
        "ssh-ed",
        "eyj",
        "gho_",
        "ghp_",
        "ghs_",
    ],
    *[
        "ghr_",
        "ghu_",
        "github_pat",
        "glpat",
        "npm_",
        "sk-",
        "sk_",
        "hf_",
        "akia",
        "aiza",
        "xox",
        "hooks.slack",
        "identified",
        "_pw",
        "pw=",
        "pw:",
        "pw_",
        "-pw",
    ],
    "private key",
)


class Found(NamedTuple):
    """The secrets of one file. `strong` values are safe to replace anywhere. A `weak` one (`PAYROLL`) is also an
    ordinary word, so it is replaced only in this file's free-text fields."""

    strong: frozenset[str]
    weak: frozenset[str]


def _mixed(value: str) -> bool:
    return any(map(str.isdigit, value)) and any(map(str.isalpha, value))


def _holds_no_secret(value: str) -> bool:
    return bool(_PLACEHOLDER.fullmatch(value) or _DULL.match(value) or value[:1] in "&:$%{<" or REDACTED in value)


def _named(name: str, value: str, bare: bool) -> str | None:
    """The value of `name = value` when it is one: a password under any quoted literal, a token or key only when dense."""
    value = value.strip()
    if _NOT_THE_VALUE.search(name) or len(value) < 2 or _holds_no_secret(value):
        return None
    if bare and (
        not _mixed(value) or len(value) < 6 or re.search(r"\w\.\w+\(|^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$", value)
    ):
        return None  # `password = user.password`, `token: String`
    if _BROAD_NAME.search(name) and not _PASSWORD_WORD.search(name):
        if len(value) < 8 or not _mixed(value) or " " in value:
            return None
    elif value.count(" ") > 3:
        return None  # a sentence shown to a user
    return value


def _windows(text: str, low: str, cobol: bool) -> Iterator[str]:
    """The stretches of `text` near a credential word."""
    hits: list[int] = []
    for stem in (*STEMS, "key") if cobol else STEMS:
        at = low.find(stem)
        while at >= 0:
            hits.append(at)
            at = low.find(stem, at + 200)  # the window reaches 1200 further, so a nearer hit adds nothing
    start = end = -1
    for at in sorted(hits):
        lo, hi = max(0, at - 200), min(len(text), at + 1200)
        if start >= 0 and lo <= end:
            end = max(end, hi)
            continue
        if start >= 0:
            yield text[start:end]
        start, end = lo, hi
    if start >= 0:
        yield text[start:end]


def _named_values(near: str, cobol: bool) -> Iterator[str]:
    for m in _SQL_PASSWORD.finditer(near):
        if m["quote"] or _mixed(m["value"]):  # `identified by clause` is prose
            yield m["value"]
    after = (
        (_AFTER_QUOTED, False),
        (_AFTER_BARE, True),
        (_AFTER_SPACE, True),
        (_AFTER_NEXT_QUOTED, False),
        *((pattern, not cobol) for pattern in _AFTER_MORE),
    )
    for name in _NAME.finditer(near):
        end = name.end()
        if near[end : end + 1].isalnum():
            continue
        for pattern, bare in after:
            if (hit := pattern.match(near, end)) and (value := _named(name["name"], hit["value"], bare)):
                yield value
        if items := _AFTER_LIST.match(near, end):
            yield from filter(_mixed, re.findall(r"[\"']([^\s\"']{16,400})[\"']", items["items"]))
    for m in _PIECES.finditer(near):
        yield from filter(_mixed, filter(None, m.groups()))


def _values(text: str, cobol: bool) -> Iterator[str]:
    low = text.lower()
    if len(low) != len(text):  # a letter whose lower case is longer would shift every position
        low = text
    for m in _TOKENS.finditer(text):
        yield m.group(0)
    for pattern, needs in _GATED:
        if any(word in low for word in needs):
            for m in pattern.finditer(text):
                yield next(group for group in m.groups() if group)
    for _, secret in url_logins(text):
        yield secret
    at = text.find("@")
    while at >= 0:
        near = text[max(0, at - 270) : at + 210]
        if ":" in near[: min(at, 270)] or "/" in near[: min(at, 270)]:
            yield from filter(_mixed, (m.group(1) or m.group(2) for m in _BARE_LOGIN.finditer(near)))
        at = text.find("@", at + 200)
    for start, end in key_spans(text):
        yield from _KEY_BODY.findall(text[start:end].replace("\\n", "\n"))
    for near in _windows(text, low, cobol):
        yield from _named_values(near, cobol)
        # what the checks report: the quoted value of a named match, else the match itself
        for pattern in secret_patterns():
            for m in pattern.finditer(near):
                quoted = re.findall(r"([\"'])((?:(?!\1).)+)\1", m.group(0))
                value = quoted[-1][1] if quoted else m.group(0)
                if not value.startswith("-----BEGIN"):
                    yield value


def _joined_cobol(text: str) -> str:
    """Fixed-form COBOL without its identification field (columns 73-80), and with continued literals joined."""
    out: list[str] = []
    for line in text.splitlines():
        body = line[:72]
        if len(body) > 7 and body[6] == "-" and out:
            rest = body[7:].strip()
            out[-1] += rest[1:] if rest[:1] in ("'", '"') else rest
        else:
            out.append(body.rstrip())
    return "\n".join(out)


_DECKS = frozenset({"jcl", "csd", "clist", "rexx", "bms"})  # an operand there is a value, not a data name
_PW = "pass|pwd|psw|pw|kennwort|senha|contrase|wachtwoord"
# For each pattern above, in order: the words its text must hold, so that most files skip most patterns.
_MAINFRAME_NEEDS = (
    (_PW, "value"),
    (_PW, "value"),
    (_PW, "init(|init (|initial(|initial ("),
    (_PW, "dfhmdf"),
    (_PW, "dfhmdf"),
    ("dfhmdf", "drk"),
    ("password=",),
    ("pass|phrase|pw(",),
    ("using", "user"),
    ("user ",),
    ("pass ",),
    (_PW, "move "),
    (_PW, "set "),
    (_PW, "parm="),
    ("parm=",),
    ("file(|dataset(",),
    ("call ",),
)
_BARE_PASS = re.compile(r"(?:^|[-_])PASS(?:[-_]|$)", re.I)


def _mainframe_values(text: str, language: str | None) -> Iterator[str]:
    low = text.lower()
    for pattern, needs in zip(_MAINFRAME, _MAINFRAME_NEEDS, strict=True):
        if not all(any(word in low for word in words.split("|")) for words in needs):
            continue
        for m in pattern.finditer(text):
            if "name" in pattern.groupindex:
                name = m["name"]
                if _NOT_THE_VALUE.search(name) or not _PASSWORD_WORD.search(name):
                    continue
                if _BARE_PASS.search(name) and not _mixed(m["value"]):
                    continue  # `TEST-PASS VALUE 'FAIL'`: a result, not a password
                yield m["value"]
            elif "quote" in pattern.groupindex:
                if m["quote"] or language in _DECKS or _mixed(m["value"]):  # `USING WS-FIELD`, `PASSWORD(WS-PW)`
                    yield m["value"]
            else:
                yield from filter(None, m.groups())
    if _FTP_STEP.search(text):
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if re.match(r"\A//\S{0,20}\s{1,40}DD\s{1,40}(?:\*|DATA)", line, re.I):
                for follow in lines[i + 1 : i + 3]:
                    if login := _FTP_LOGIN.match(follow):
                        yield login.group(1)


def find_secrets(text: str, language: str | None = None) -> Found:
    """The secret values written out in one file's text. `language` None: unknown, so every shape is tried."""
    strong: set[str] = set()
    weak: set[str] = set()
    mainframe = language is None or language in _MAINFRAME_LANGUAGES
    found = list(_values(text, mainframe))
    if mainframe and (language or _MAINFRAME_HINT.search(text)):
        found.extend(_mainframe_values(text, language))
        if language in ("cobol", None):
            found.extend(_mainframe_values(_joined_cobol(text), language))
    for raw in found:
        value = raw.strip()
        if len(value) < 2 or _holds_no_secret(value):
            continue
        if re.fullmatch(r"\w{1,100}\(.*", value) and not any(map(str.isdigit, value)):
            continue  # a call, `password=hash(raw)`
        dense = " " not in value and (_mixed(value) or re.search(r"[^\w./-]", value) is not None)
        (strong if dense and (len(value) >= STRONG or (_mixed(value) and len(value) >= 8)) else weak).add(value)
        # a parser may keep only the part up to a quote or an operator
        pieces = re.split(r"['\"=~<>!,;@\s]+", value)
        if len(pieces) > 1:
            strong.update(p for p in pieces if len(p) >= 8 and _mixed(p))
    return Found(frozenset(strong), frozenset(weak))


def redact_loose(text: str) -> str:
    """One text on its own, such as a comment, a log line or the git remote, with its secrets replaced."""
    if len(text) < 6:
        return text
    found = find_secrets(text, "")  # first: `redact_secrets` may take only the front of a token and leave its end bare
    for value in sorted(found.strong | found.weak, key=len, reverse=True):
        text = text.replace(value, REDACTED)
    return redact_secrets(text)


def redact_tree(data: Any) -> Any:
    """Plain data that belongs to no scanned file, such as a report built from the git history, with its secrets replaced."""
    if isinstance(data, str):
        return redact_loose(data)
    if isinstance(data, dict):
        return {key: redact_tree(value) for key, value in data.items()}
    if isinstance(data, (list, tuple)):
        return type(data)(redact_tree(value) for value in data)
    return data


class LogFilter(logging.Filter):
    """Keeps secrets out of the scan log, whichever module writes the line."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        clean = redact_loose(message)
        if clean != message:
            record.msg, record.args = clean, None
        return True


def guard_logs() -> None:
    """Put the filter on every handler of the root logger, once."""
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, LogFilter) for f in handler.filters):
            handler.addFilter(LogFilter())


def _trie_regex(values: Iterable[str], bounded: bool) -> "re.Pattern[str] | None":
    """One pattern for many literal values, folded into a prefix tree so its cost does not grow with their number."""
    root: dict[str, Any] = {}
    for value in values:
        node = root
        for char in value.lower():
            node = node.setdefault(char, {})
        node[""] = {}
    if not root:
        return None

    def build(node: dict[str, Any]) -> str:
        chain = ""
        while len(node) == 1 and "" not in node:  # an unbranched run, without recursion: a token may be long
            char, node = next(iter(node.items()))
            chain += re.escape(char)
        arms = [re.escape(char) + build(child) for char, child in sorted(node.items()) if char]
        if not arms:
            return chain
        return f"{chain}(?:{'|'.join(arms)})" + ("?" if "" in node else "")

    body = build(root)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])" if bounded else body, re.I)


# Fields that hold a literal or a stretch of source, never a name other records are matched by.
FREE_TEXT = frozenset(
    [
        "docstring",
        "text",
        "value_literal",
        "source",
        "instream",
        "statement_text",
        "parm",
        "parm_overrides",
        "symbols",
        "attributes",
        "where_text",
        "initial_value",
        "copy_replacing",
        "replacing",
        "value",
        "written",
        "using_args",
        "operand",
        "literal",
        "construct",
        "timing",
        "raw_text",
        "snippet",
        "threat_snippets",
        "hardcoded_secrets",
        "purpose",
        "detail",
    ]
)
# Never touched: they identify a snapshot or a file's content.
_KEEP = frozenset({"commit_hash", "content_hash", "sha", "timestamp", "latest_commit_date"})
_CONTAINERS = (str, dict, list, tuple, set, frozenset)


class Redactor:
    """Replaces the secrets of a scan in whatever is handed to it. Holds the values in memory; never writes them."""

    def __init__(self) -> None:
        self._strong: set[str] = set()
        self._fronts: dict[str, set[str]] = {}
        self._marks: dict[str, str] = {}
        self._pattern: re.Pattern[str] | None = None
        self._stale = False
        self._clean: dict[str, str] = {}
        self._plain_keys: set[str] = set()

    def learn(self, found: "Found | None") -> None:
        if found and not found.strong <= self._strong:
            for value in found.strong - self._strong:
                self._fronts.setdefault(value[:6].lower(), set()).add(value.lower())
            self._strong |= found.strong
            self._stale = True

    def _mark(self, match: "re.Match[str]") -> str:
        key = match.group(0).lower()
        return self._marks.setdefault(key, f"{REDACTED}#{len(self._marks) + 1}")

    def text(self, value: str, weak: "re.Pattern[str] | None" = None) -> str:
        """`value` with every known secret replaced, then every shape."""
        if self._stale:
            self._pattern, self._stale = _trie_regex(self._strong, bounded=False), False
            self._clean.clear()
            self._plain_keys.clear()
        done = self._clean.get(value)
        if done is None:
            done = value
            if len(value) >= 6:
                if self._pattern:
                    done = self._pattern.sub(self._mark, done)
                # what is left came from a database written before this version, or from a file that was not read whole
                done = redact_secrets(_TOKENS.sub(self._mark, done))
            self._clean[value] = done
        return weak.sub(self._mark, done) if weak and done else done

    def source_line(self, line: str, found: Found) -> str:
        """A line of a program, whatever its case, without the secrets `found` in that program."""
        self.learn(found)
        return self.text(line, _trie_regex(found.weak, bounded=True))

    def cut_end(self, value: str) -> str:
        """`value` without the front part of a secret at its end: snippets and comments are cut to a fixed length."""
        body = value.rstrip(". \u2026")
        for at in range(max(0, len(body) - 400), len(body) - 5):
            for secret in self._fronts.get(body[at : at + 6].lower(), ()):
                if secret.startswith(body[at:].lower()):
                    return body[:at] + REDACTED
        return value

    def walk(self, data: Any, weak: "re.Pattern[str] | None" = None, free: bool = False) -> Any:
        """Redact plain data in place (dicts and lists keep their identity) and return it. A file's own record brings its
        `secret_values`, which are used for its free-text fields and taken out."""
        if isinstance(data, str):
            clean = self.text(data, weak if free else None)
            if free and self._fronts and len(clean) >= 24:
                clean = self.cut_end(clean)
            return data if clean == data else clean
        if isinstance(data, dict):
            own = data.pop("secret_values", None)
            if own:
                weak = _trie_regex(own.weak, bounded=True)
            renamed = False
            for key, value in list(data.items()):
                if key in _KEEP:
                    continue
                if isinstance(value, _CONTAINERS):
                    clean = self.walk(value, weak, free or key in FREE_TEXT)
                    if clean is not value:
                        data[key] = clean
                if isinstance(key, str) and len(key) >= 6 and key not in self._plain_keys:  # few names, many records
                    if self.text(key) == key:
                        self._plain_keys.add(key)
                    else:
                        renamed = True
            if renamed:
                items = [(self.text(k) if isinstance(k, str) else k, v) for k, v in data.items()]
                data.clear()
                data.update(items)
            return data
        if isinstance(data, list):
            for i, value in enumerate(data):
                if isinstance(value, _CONTAINERS):
                    clean = self.walk(value, weak, free)
                    if clean is not value:
                        data[i] = clean
            return data
        if isinstance(data, (tuple, set, frozenset)):
            before = list(data)
            after = [self.walk(value, weak, free) for value in before]
            if all(a is b for a, b in zip(after, before, strict=True)):
                return data
            return type(data)(*after) if hasattr(data, "_fields") else type(data)(after)
        return data
