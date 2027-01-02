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

import base64
import binascii
import html
import itertools
import json
import logging
import re
import urllib.parse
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
from gitgalaxy.security.written_secrets import (
    HASHES,
    ORDINARY,
    VENDOR_TOKENS,
    by_shape,
    dense,
    in_code,
    in_commands,
    in_prose,
    literals_near_credentials,
    near_credentials,
    on_the_mainframe,
    random_words,
    reference,
    specification,
    technical,
)

# Set to "1" by the COBOL translator for its own scan: it ports the literals, so its database must hold them.
KEEP_SOURCE_LITERALS = "GITGALAXY_KEEP_SOURCE_LITERALS"

WAIT_SNIPPET = 60  # `wait_sites` keeps the last characters of a construct
STRONG = 12  # a value this long, or shorter with letters and digits mixed, may be replaced anywhere in the scan

# --- secrets with a shape of their own ---------------------------------------------------------------------------------
# A very specific prefix may be glued to what stands before it; the others need a lookbehind. No closing `\b`: a token may
# end in `-`, `+` or `/`.
_TOKENS = re.compile(
    r"gh[pousr]_[0-9A-Za-z]{30,255}|github_pat_\w{40,255}|LS0tLS1CRUdJTi[0-9A-Za-z+/=]{20,}"
    r"|(?<![A-Za-z0-9])(?:gl(?:pat|oas|dt|rt|rtr|cbt|ptt|ft|imt|agent|wt|soat|ffct)-(?=[A-Za-z_-]{0,60}[0-9])[0-9A-Za-z_-]{18,}(?:\.[0-9A-Za-z_-]+){0,3}"
    r"|xox[a-z](?:\.xox[a-z])?-[0-9A-Za-z-]{10,}|xapp-\d-[0-9A-Za-z-]{10,}|xwfp-(?=[A-Za-z-]{0,60}\d)[0-9A-Za-z-]{10,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|GOCSPX-[0-9A-Za-z_-]{20,}|ya29\.[0-9A-Za-z_-]{20,}"
    r"|[rs]k_(?:live|test)_[0-9A-Za-z]{16,}|whsec_[0-9A-Za-z+/=]{20,}|SG\.[0-9A-Za-z_-]{16,}\.[0-9A-Za-z_-]{16,}"
    r"|npm_[0-9A-Za-z]{30,}|pypi-[0-9A-Za-z_-]{40,}|dckr_pat_[0-9A-Za-z_-]{20,}|hf_[0-9A-Za-z]{30,}"
    r"|sk-(?=[A-Za-z_-]{0,60}[0-9])[0-9A-Za-z_-]{20,}|gsk_[0-9A-Za-z]{30,}|dapi[0-9a-f]{32}(?:-\d)?"
    r"|shp(?:at|ca|pa|ss|ua)_[0-9a-fA-F]{32}|\d{8,10}:AA[0-9A-Za-z_-]{32,34}|do[opr]_v1_[0-9a-f]{64}"
    r"|hv[sbr]\.[0-9A-Za-z_-]{20,}|glsa_[0-9A-Za-z_]{30,}|AGE-SECRET-KEY-1[0-9A-Z]{50,}"
    r"|PMAK-[0-9a-f]{24}-[0-9a-f]{34}|lin_api_[0-9A-Za-z]{32,}|dp\.(?:pt|st|ct|sa|scim|audit)\.[0-9A-Za-z._-]{30,}"
    r"|cf(?:k|ut|at|oat)_[0-9A-Za-z._-]{40,}|sntry[a-z]_[0-9A-Za-z+/=_-]{40,}|rubygems_[0-9a-f]{48}|ATATT3[0-9A-Za-z_=-]{50,}"
    r"|eyJ[0-9A-Za-z_-]{8,}\.[0-9A-Za-z_-]{8,}(?:\.[0-9A-Za-z_-]*){1,3})"
)
# `sk-loading-indicator-2x-large`, `hf_tokenizerloader`: a prefix that is also the start of ordinary names
_WORDED = re.compile(r"\A(?:sk|hf|sk_test|npm)[-_](?:[a-z]+|\d[a-z]{0,2})(?:[-_](?:[a-z]+|\d[a-z]?))*\Z")
_HOOKS = re.compile(  # a secret that is part of an address's path
    r"(?:hooks\.slack\.com/(?:services|workflows|triggers)/|discord(?:app)?\.com/api/webhooks/\d+/|api\.telegram\.org/bot"
    r"|webhook\.office\.com/webhookb?\d?/)"
    r"([^\s\"'<>`)]{16,})",
    re.I,
)
_QUERY = re.compile(
    r"[?&;](?!(?:page|next|cursor|continuation)[_-]?token)(?:[A-Za-z0-9_.-]{0,30}(?:token|secret|password|passwd|pwd|api[_-]?key|signature|credential)|sig|key|auth)"
    r"=([^\s&#\"'<>`;,)]{6,})",
    re.I,
)
_HEADER = re.compile(
    r"\b(?:bearer|basic)\s{1,3}(?![\w.-]{1,80}/[a-z]{4,40}/)(?=[A-Za-z._~+/=-]{0,80}[0-9])([A-Za-z0-9._~+/=-]{12,})",
    re.I,
)
_AUTHORIZATION = re.compile(  # any scheme; dense, or it is prose
    r"\bauthorization[\"']?\s{0,3}[:=,]\s{0,3}[\"']?(?:token|basic|bearer|apikey|api-key|digest|negotiate)\s{1,3}"
    r"(?=[^\s\"']{0,200}(?:[0-9=]|(?-i:[a-z][A-Z][^\s\"']{0,20}[a-z][A-Z][^\s\"']{0,20}[a-z][A-Z])))([A-Za-z0-9._~+/=-]{8,})",
    re.I,
)
_CURL_USER = re.compile(
    r"\bcurl\b(?:\\\r?\n|[^\n]){0,300}?\s(?:-u|--user)[ =]?[\"']?[^\s:\"']{0,100}:([^\s\"']{3,})", re.I
)
_FLAG = re.compile(
    r"\bsshpass\s{1,3}-p\s{0,3}[\"']?([^\s\"']{3,200})|\bmysql\w{0,10}\b[^\n]{0,200}?\s-p(?!ort)([^\s\"']{4,200})"
    r"|\b(?:docker|podman|buildah|skopeo|nerdctl|registry|oc)\s{1,3}login\b[^\n]{0,200}?\s-p[ =]?[\"']?([^\s\"'$<{-][^\s\"']{2,200})"
    r"|\bredis-cli\b[^\n]{0,200}?\s-a[ ]?[\"']?([^\s\"'$<{-][^\s\"']{2,200})"
    r"|(?<!\S)-{1,2}(?:password|passwd|passphrase|pass|storepass|keypass|srcstorepass|deststorepass|token|secret|api-key)[= ][\"']?(?=[^\s\"']{0,200}\d)([^\s\"'$<{-][^\s\"']{5,200})",
    re.I,
)
_DOCKER_AUTH = re.compile(r"(?:\"auth\"\s{0,3}:\s{0,3}\"|\b_auth\s{0,3}=\s{0,3}\"?)([A-Za-z0-9+/=_-]{12,})")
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
    (_HOOKS, ("hooks.slack", "discord", "api.telegram", "webhook.office")),
    (_QUERY, ("=",)),
    (_HEADER, ("bearer", "basic")),
    (_AUTHORIZATION, ("authorization",)),
    (_DOCKER_AUTH, ('"auth"', "_auth")),
    (_CURL_USER, ("curl",)),
    (
        _FLAG,
        (
            "sshpass",
            "mysql",
            " -pass",
            "--pass",
            "--token",
            "--secret",
            "--api-key",
            "storepass",
            "keypass",
            " login",
            "redis-cli",
        ),
    ),
)

# --- a value named as a password ---------------------------------------------------------------------------------------
_PASSWORD_NAME = (
    r"(?<!by)(?<!com)(?<!tres)(?<!sur)(?<!sub)pass(?!ed|es|ing|eng|ive|age|ion|thr|port)(?:word|wd|phrase|code)?|pwd|pswd|psw|passw|psswd|paswo?r?d|pwrd|passwort|kennwort"  # noqa: S105 -- names, not a password
    r"|senha|contrase(?:n|ñ)a|wachtwoord|passord"
)
_NAME = re.compile(
    rf"(?<![A-Za-z0-9_.&-])(?P<name>[A-Za-z0-9_.&-]{{0,60}}?(?:{_PASSWORD_NAME}|{CODE_CREDENTIAL_ALTERNATION}"
    r"|access[_-]?key|account[_-]?key|(?:signing|encryption|master|app)[_-]?key|pw)[A-Za-z0-9_-]{0,40})",
    re.I,
)
_LITERAL = r"[XNGZ]?(?P<q>['\"])(?P<value>(?:(?!(?P=q))[^\n]|(?P=q){2}){1,400})(?P=q)"
# What may follow a name and hold its value. Each is tried where a name ends, so the names are searched for only once.
_AFTER_QUOTED = re.compile(  # name = "x", "name": "x", name: str = "x"
    r"[\"'\])]{0,3}(?:\s{0,3}:\s{0,3}[A-Za-z_&][\w<>\[\]&?.,]{0,30})?\s{0,20}(?::=|=>|==|[:=])\s{0,20}"
    r"(?:[A-Za-z&]{0,2}|[$@]{1,2}|b?r#{1,3})\(?(?P<q>[\"'`])(?P<value>(?:(?!(?P=q))[^\n\\]|\\.|(?P=q){2}){1,400})(?P=q)",
    re.I,
)
_AFTER_BARE = re.compile(r"[\"']?\s{0,3}[:=]\s{0,3}(?P<value>[^\s\"'`,;(){}\[\]<>]{4,400})(?![^\s\"'`,;){}\]<>])")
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
_AFTER_XML = re.compile(r">(?P<value>[^<\s]{2,200})</")  # <password>x</password>
_AFTER_PAIR = re.compile(  # name: DB_PASSWORD / value: x, <add key="DbPassword" value="x"/>, {"name": "DB_PASSWORD", "value": "x"}
    r"[\"']?[ \t]{0,10},?[ \t]{0,10}(?:\r?\n[\s#*/;!>-]{0,40})?[\"']?\bvalue[\"']?\s{0,3}[:=]\s{0,3}"
    r"(?:(?P<q>[\"'])(?P<value>[^\"'\n]{2,400})(?P=q)|(?P<plain>[^\s\"'<>{},]{4,400}))",
    re.I,
)
_AFTER_BLOCK = re.compile(
    r"[\"']?:\s{0,3}[|>][-+]?\d?[ \t]{0,10}\r?\n[\s#*/;!>-]{0,40}(?P<value>\S{4,400})"
)  # token: |-
_AFTER_CALL = re.compile(r"\(\s{0,3}" + _LITERAL + r"\s{0,3}\)", re.I)  # setPassword("x")
_AFTER_WRAPPED = re.compile(  # secret := []byte("x"), Buffer.from("x"); not getenv("DB_PASS2")
    r"\s{0,20}(?::=|[:=])\s{0,20}(?:new\s{1,3})?(?![\w.]{0,60}?(?:get|env|read|load|fetch|config|input|prompt|lookup|find))"
    r"[\w.\[\]]{1,60}\(\s{0,3}" + _LITERAL,
    re.I,
)
_AFTER_LINE = re.compile(
    r"[ \t]{0,30}[=:][ \t]{0,30}(?![=:])(?P<value>[^\s\"'`]{6,200})[ \t]*(?=\r?\n|\Z)"
)  # db.password   = x
_AFTER_BLANK = re.compile(r"[ \t]{1,8}(?P<value>[^\s\"'=]{6,200})")
_LINE_START = re.compile(r"(?:\A|\n)[\s#*/;!>-]{0,40}(?:export\s|set\s)?\Z", re.I)
_ENV_WORD = re.compile(r"\b(?:ENV|ARG|setenv)[ \t]{1,5}\Z")
_GETTER = re.compile(r"(?:getenv|environ\.get|\benv|fetch|getProperty|getOrDefault)\(\s{0,3}[\"']\Z", re.I)
_SETTER = re.compile(r"(?:\A|[._])(?:set|with|use)", re.I)
_AFTER_LIST = re.compile(r"\s{0,3}[:=]\s{0,3}\[(?P<items>[^\[\]\n]{1,2000})\]")
_SQL_PASSWORD = re.compile(
    r"\b(?:(?:ROLE|USER)\s{1,20}[^\s;]{1,64}[^;\n]{0,80}?\sPASSWORD|IDENTIFIED\s{1,20}BY(?:\s{1,20}VALUES)?|ENCRYPTION\s{1,20}PASSWORD(?:\s{0,20}=)?)\s{0,40}(?P<quote>[\"'])?(?P<value>[^\s\"';,)]{3,200})",
    re.I,
)
_SQL_VERB = re.compile(r"(?i:\b(?:create|alter|grant|connect|set)\b)|IDENTIFIED\s{1,20}BY")

# A name that talks about a password without holding one.
_NOT_THE_VALUE = re.compile(
    r"^(?:num|max|min|n|total|count)_?tokens?|public_?key|(?:flag|(?<!p)sw|switch|stat|result|hasher|hash_?algo(?:rithm)?|required|invalid|incorrect|forgot|mismatch|prompt|msg|message|expired?|expiry|len|length|file|path|name|label|field|column|header|title|(?<!plain)(?<!clear)text"
    r"|hint|help|error|url|uri|type|status|count|cnt|min|max|attempts?|policy|regex|pattern|id|ind|format|days|date|env|var)"
    r"s?\d{0,3}$",
    re.I,
)
_BROAD_NAME = re.compile(r"token|secret|key|clave|credentials|haslo|hasło", re.I)
_PASSWORD_WORD = re.compile(_PASSWORD_NAME + r"|pw\d{0,3}(?![A-Za-z0-9])", re.I)
_DULL = re.compile(
    r"\A(?:true|false|null|none|name|path|value|user|username|key|nil|yes|no|on|off|undefined|optional|required|string|str|text|spaces?|zeros?|zeroes|low-values?"
    r"|high-values?|change[-_ ]?me|password|passwd|secret|token|example|redacted|x{1,80}|\*{1,80}|\.{1,80}|-{1,80}|<[^>]{0,80}>|your[-_ ].{0,80}|.{0,80}[-_]here)\Z",
    re.I,
)

# The name of a method, not a secret: `pbkdf2_sha256`, `argon2id`, `aes-256-gcm`, `oauth2_pkce`.
_ALGORITHM = re.compile(
    r"\A(?:pbkdf2|argon2(?:id|i|d)?|bcrypt|scrypt|sha\d{0,3}(?!\d)|md5|hmac|aes|[rhep]s(?=\d)|ed(?=\d)|x(?=\d)|rsa|ecdsa|oauth2?(?!\d)|pkce"
    r"|hash|gcm|cbc|v(?=\d)|base(?=\d)|utf(?=\W?\d)|\d{1,5}(?!\d)|[_:/.-])+\Z",
    re.I,
)
# A name made of words, as a type is: `OAuth2Token`, `Ed25519Key`.
_TYPE_NAME = re.compile(
    r"\A[A-Z]\w{0,60}(?:Token|Key|Password|Secret|Credentials?|Type|String|Provider|Handler|Service)\Z"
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
        r"\bCONNECT\b[^;.]{0,120}?\bUSER[ \t]+[^\s]{1,64}[ \t\r\n]+USING[ \t]+(?![:&?])(?P<quote>['\"])?(?P<value>[^\s'\";:)]{1,64})",
        re.I,
    ),
    re.compile(r"^[ \t]*USER[ \t]+[^\s&]+[ \t]+(?![&:])(\S{1,32})[ \t]*(?:\d{8})?$", re.I | re.M),
    re.compile(r"^[ \t]*PASS[ \t]+(?![&:])(\S{1,32})[ \t]*(?:\d{8})?$", re.I | re.M),
    re.compile(  # one or more receiving fields on the line
        r"\bMOVE\s+" + _LITERAL + r"\s+TO\s+(?P<name>[A-Z0-9-]{1,30}(?:[ \t,]{1,4}[A-Z0-9-]{1,30}){0,6})", re.I
    ),
    re.compile(r"\bSTRING\s+" + _LITERAL + r"[^.'\"]{0,200}?\bINTO\s+(?P<name>[A-Z0-9-]{1,30})", re.I),
    re.compile(  # // SET ENV=PROD,DBPASS=x
        r"\bSET\s+(?:&?[A-Z0-9_@#$]{1,30}=[^,\s]{0,60},\s{0,3}){0,10}?&?"
        + _ITEM
        + r"\s*=\s*['\"]?(?P<value>[A-Za-z0-9@#$]{1,100})",
        re.I,
    ),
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
        "psswd",
        "paswd",
        "paswrd",
        "pwrd",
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
        "pw ",
        'pw"',
        "pw'",
        "pw)",
        "signing",
        "encryption",
        "master",
        "app_key",
        "appkey",
        "app-key",
        "pw=",
        "pw:",
        "pw_",
        "-pw",
    ],
    "private key",
)


class Found(NamedTuple):
    """The secrets of one file. `strong` values are safe to replace anywhere. A `weak` one (`PAYROLL`) is also an
    ordinary word, so it is replaced only in this file's free-text fields. A `loose` one (`EndGame1`) may be a name in the
    code: it is replaced in the free text of every file, and never in a name, path or import. A `near` one only stands
    close to a word like `signon`: it is treated as `loose`, unless the scan knows it as the name of a program."""

    strong: frozenset[str]
    weak: frozenset[str]
    loose: frozenset[str] = frozenset()
    near: frozenset[str] = frozenset()

    def every(self) -> frozenset[str]:
        return self.strong | self.weak | self.loose | self.near


def _mixed(value: str) -> bool:
    return any(map(str.isdigit, value)) and any(map(str.isalpha, value))


# Unquoted code: a number in base 16, a constant's name.
_CODE_NAME = re.compile(r"\A(?:0[xX][0-9A-Fa-f]{1,16}[uUlL]{0,3}|[A-Z][A-Z0-9]{0,40}(?:_[A-Z0-9]{1,40}){1,12})\Z")
_FILE_NAME = re.compile(
    r"\A[\w./-]{1,200}\.(?:key|pem|crt|cert?|p12|pfx|jks|json|ya?ml|txt|env|conf|cfg|ini|properties)\Z", re.I
)


# The next setting, when the one before it is empty: `AWS_SECRET_ACCESS_KEY=` / `AWS_DEFAULT_REGION=us-east-1`.
_NEXT_SETTING = re.compile(
    r"\A[A-Za-z_][\w.-]{1,80}=(?!=?\Z)|\A(?=[A-Za-z0-9]{1,40}[._])[A-Za-z][\w.]{1,200}=\Z|\A@?[^\s@]{1,200}@[^\s@]{1,60}:\Z"
)


_DATA_NAME = re.compile(r"\A[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){2,}\Z")  # COBOL: `IF SEC-USR-PWD = WS-SEC-X1`
_SECRET_ID = re.compile(r"secret_?id\Z", re.I)
_LABEL_NAME = re.compile(
    r"tokeni[sz]er|passthr|passport|(?:page|next|cursor|csrf_?field)_?token|(?:forgot|reset|change|confirm)_?pass", re.I
)
_SIGNING_SETTING = re.compile(
    r"(?:jwt|session|cookie|signing|hmac|encryption|flask|django)_?(?:secret|key|secret_?key)\Z", re.I
)
_SIGNING_NAME = re.compile(r"(?:secret|secret[_-]?key|api[_-]?key|api_?token)\Z", re.I)
_PASSPHRASE = re.compile(r"phrase|(?:password|secret)\Z", re.I)


def _holds_no_secret(value: str, quoted: bool = False) -> bool:
    if quoted and value[:1] in "$&<" and dense(value[1:]) and value[-1:] not in ">;}":
        return False  # '$ummer2024', '&hT9kLm2q'
    if value.startswith("arn:") or value[:2] in ('""', "''"):  # the second: a docstring after `password):`
        return True
    if HASHES.match(value):
        return False
    if _PLACEHOLDER.fullmatch(value) or _DULL.match(value) or REDACTED in value or _FILE_NAME.match(value):
        return True
    if value[:1] in "$%":  # a variable, unless it holds a sign no variable has: `$ecret99!Mango`
        return not (_mixed(value) and re.fullmatch(r"[$%]\w+[!#@^*~?][^\s(){}\[\]]*", value))
    return value[:1] in "&:{<" or (len(value) <= 60 and _ALGORITHM.match(value) is not None)


def _named(name: str, value: str, bare: bool) -> str | None:
    """The value of `name = value` when it is one: a password under any quoted literal, a token or key only when dense."""
    value = value.strip()
    held = not bare and dense(value) and name.lower().endswith("field")  # a form field that holds one, quoted
    if _NOT_THE_VALUE.search(name) and not _SECRET_ID.search(name) and not held:
        return None
    if len(value) < 2 or _holds_no_secret(value, quoted=not bare) or specification(value) or _LABEL_NAME.search(name):
        return None
    if value.lower() in ORDINARY or (bare and technical(value) and not value.isdigit()):
        return None  # `password="admin"`: hiding a word everyone uses would only blank it out of the comments
    if re.sub(r"\W|_", "", value).lower() in re.sub(r"\W|_", "", name).lower():
        return None  # S3_SECRET_KEY = "s3_secret_key"
    if bare and (
        _CODE_NAME.match(value)
        or _DATA_NAME.match(value)
        or _NEXT_SETTING.match(value)
        or not _mixed(value)
        or _TYPE_NAME.match(value)
        or len(value) < 6
        or re.search(r"\w\.\w+\(|^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$", value)
    ):
        return None  # `password = user.password`, `token: String`
    if _BROAD_NAME.search(name) and not _PASSWORD_WORD.search(name):
        letters = not bare and len(value) >= 12 and value.isalpha() and _SIGNING_NAME.search(name)
        signing = len(value) >= 12 and _SIGNING_SETTING.search(
            name
        )  # words joined by hyphens, under a signing key's name
        if (
            len(value) < 8
            or not (_mixed(value) or letters or signing)
            or " " in value
            or (reference(value) and not signing)
        ):
            return None
    elif value.count(" ") > 3 and (value[:1].isupper() or value[-1:] in ".?!:" or not _PASSPHRASE.search(name)):
        return None  # a sentence shown to a user
    return value


_QUOTED_PASSWORD = re.compile(  # db_password = "x", "password": "x", password: str = "x"
    rf"(?<![A-Za-z0-9_.-])(?P<name>[A-Za-z0-9_.-]{{0,40}}?(?:{_PASSWORD_NAME}|l(?:o|ö)senord|adgangskode|salasana)"
    r"[A-Za-z0-9_-]{0,20})[\"'\])]{0,3}(?:[ \t]{0,3}:[ \t]{0,3}[A-Za-z_&][\w<>\[\]&?.,]{0,30})?[ \t]{0,20}(?::=|=>|[:=])[ \t]{0,20}"
    r"[bBrRuU@$]?(?P<q>[\"'])(?P<value>[^\s\"'`\\]{8,64})(?P=q)",
    re.I,
)
_PASSWORD_HINT = re.compile(
    r"pass|pwd|psw|paswo?r?d|pwrd|kennwort|senha|contrase|wachtwoord|senord|adgangskode|salasana", re.I
)


def quoted_passwords(text: str) -> int:
    """How many written-out passwords the secret checks fail a build on beside the 16-character rule of `SecurityLens`:
    a quoted value of 8 or more characters, letters and digits mixed, under a password's name. Stricter than what
    `find_secrets` hides, because a wrong guess here stops somebody's build."""
    if not _PASSWORD_HINT.search(text):
        return 0
    return sum(
        1
        for m in _QUOTED_PASSWORD.finditer(text)
        if m["name"] not in ("PWD", "OLDPWD")  # the shell's working folder
        and _mixed(m["value"])
        and dense(m["value"])
        and _named(m["name"], m["value"], bare=False)
    )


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


def _named_by_place(near: str, name: "re.Match[str]") -> Iterator[str]:
    """Values whose shape alone says little: what stands before the name, or around the value, decides."""
    end, word = name.end(), name["name"]
    before = near[max(0, name.start() - 60) : name.start()]
    if near[end : end + 1] == ">" and (hit := _AFTER_XML.match(near, end)):
        yield from filter(None, [_named(word, hit["value"], False)])
    if hit := _AFTER_PAIR.match(near, end):
        yield from filter(None, [_named(word, hit["value"] or hit.group("plain"), not hit["value"])])
    if hit := _AFTER_BLOCK.match(near, end):
        yield from filter(None, [_named(word, hit["value"], True)])
    if hit := _AFTER_CALL.match(near, end):
        yield from filter(None, [_named(word, hit["value"], not _SETTER.search(word))])
    if hit := _AFTER_WRAPPED.match(near, end):
        yield from filter(None, [_named(word, hit["value"], True)])
    if (hit := _AFTER_MORE[0].match(near, end)) and _GETTER.search(before):
        yield from filter(None, [_named(word, hit["value"], False)])
    if (hit := _AFTER_BLANK.match(near, end)) and _ENV_WORD.search(before):
        yield from filter(None, [_named(word, hit["value"], True)])
    if (hit := _AFTER_LINE.match(near, end)) and _LINE_START.search(before):
        value = hit["value"]
        special = re.search(r"[!#^~@$%]", value) and re.search(r"[A-Za-z]", value)
        if (_mixed(value) or special) and not re.search(r"\w\([^()]*\)[;,]?\Z|[;,{(\[]\Z", value):
            yield from filter(None, [_named(word, value, not special)])


def _named_values(near: str, cobol: bool) -> Iterator[str]:
    for m in _SQL_PASSWORD.finditer(near):
        # `identified by clause` and `the user identified by 'attr_name'` are prose
        if _mixed(m["value"]) or (m["quote"] and _SQL_VERB.search(near, max(0, m.start() - 300), m.end())):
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
        yield from _named_by_place(near, name)
        if items := _AFTER_LIST.match(near, end):
            listed = re.findall(r"[\"']([^\s\"']{8,400})[\"']", items["items"])
            yield from (v for v in listed if _mixed(v) and (len(v) >= 16 or dense(v)))
    for m in _PIECES.finditer(near):
        yield from filter(_mixed, filter(None, m.groups()))


def _values(text: str, cobol: bool) -> Iterator[str]:
    low = text.lower()
    if len(low) != len(text):  # the lower case of U+0130 is two characters and would shift every position
        low = text.replace("\u0130", "I").lower()
        low = low if len(low) == len(text) else text
    yield from (m.group(0) for m in _TOKENS.finditer(text) if not _WORDED.match(m.group(0)))
    yield from by_shape(text)
    yield from in_commands(text)
    yield from in_code(text)
    for pattern, needs in _GATED:
        if any(word in low for word in needs):
            for m in pattern.finditer(text):
                value = next(group for group in m.groups() if group)
                if not (
                    pattern is _HEADER and re.fullmatch(r"[a-z]+(?:-[a-z0-9]+)*\d{0,4}", value)
                ):  # `basic configuration2026`
                    yield value
    for _, secret in url_logins(text):
        yield secret
    at = text.find("@")
    while at >= 0:
        near = text[max(0, at - 270) : at + 210]
        if ":" in near or "/" in near:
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


def _joined_cobol(text: str, blanks: bool) -> str:
    """Fixed-form COBOL without its identification field (columns 73-80), and with continued literals joined. By the rules a
    continued literal runs to column 72, `blanks` included; a person means it without them."""
    out: list[str] = []
    for line in text.splitlines():
        body = line[:72]
        if len(body) > 7 and body[6] == "-" and out:
            rest = body[7:].strip()
            out[-1] += rest[1:] if rest[:1] in ("'", '"') else rest
        else:
            out.append(body if blanks else body.rstrip())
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
    (_PW, "string "),
    (_PW, "set "),
    (_PW, "parm="),
    ("parm=",),
    ("file(|dataset(",),
    ("call ",),
)
_FTP_LINES = tuple(
    p for p, needs in zip(_MAINFRAME, _MAINFRAME_NEEDS, strict=True) if needs in (("user ",), ("pass ",))
)
_CONTROL_LANGUAGE = re.compile(r"\b(?:CRTUSRPRF|CHGUSRPRF|STRPASTHR|DCL\s+VAR\(&)")  # IBM i
_BARE_PASS = re.compile(r"(?:^|[-_])PASS(?:[-_]|$)", re.I)


def _is_operand(value: str) -> bool:
    """Whether an unquoted operand is a value. A data name has a hyphen or says what it holds."""
    return _mixed(value) and "-" not in value and not _PASSWORD_WORD.search(value)


def _mainframe_values(text: str, language: str | None) -> Iterator[str]:
    low = text.lower()
    for pattern, needs in zip(_MAINFRAME, _MAINFRAME_NEEDS, strict=True):
        if not all(any(word in low for word in words.split("|")) for words in needs):
            continue
        for m in pattern.finditer(text):
            if "name" in pattern.groupindex:
                names = re.split(r"[ \t,]+", m["name"])
                name = next((n for n in names if _PASSWORD_WORD.search(n) and not _NOT_THE_VALUE.search(n)), None)
                if name is None:
                    continue
                if _BARE_PASS.search(name) and not _mixed(m["value"]):
                    continue  # `TEST-PASS VALUE 'FAIL'`: a result, not a password
                yield m["value"]
            elif "quote" in pattern.groupindex:
                if m["quote"] or (
                    "(" not in m["value"] and (language in _DECKS or _is_operand(m["value"]))
                ):  # not `USING WS-FIELD`, `PASSWORD(WS-PW)`
                    yield m["value"]
            elif (
                language in _DECKS or language is None or pattern not in _FTP_LINES or _mixed(m[1])
            ):  # not `PASS TOTALS`
                yield from filter(None, m.groups())
    yield from on_the_mainframe(text)
    if _FTP_STEP.search(text):
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if re.match(r"\A//\S{0,20}\s{1,40}DD\s{1,40}(?:\*|DATA)", line, re.I):
                deck = (row for row in lines[i + 1 : i + 12] if row.strip() and not row.lstrip().startswith((";", "*")))
                for follow in itertools.takewhile(
                    lambda row: not row.startswith(("//", "/*")), itertools.islice(deck, 3)
                ):
                    if login := _FTP_LOGIN.match(follow):
                        yield login.group(1)


def _unescaped(value: str) -> str | None:
    """The value as a JSON or string parser hands it on."""
    if "\\" not in value:
        return None
    try:
        plain = json.loads(f'"{value}"')
    except ValueError:
        return None
    return plain if plain != value else None


# The start of a token: one stays a secret even as the name of a function.
_VENDOR = re.compile(
    r"ntn_|secret_\w{40}|gh[pousr]_|github_pat_|glpat|sk_|rk_|npm_|hf_|gsk_|shp|dckr_|hv[sbr]|A[KS]IA|AIza|eyJ|xox|whsec_",
    re.I,
)


# A setting in one of these is data: nothing in the file is called or imported.
_SETTINGS = frozenset({"yaml", "json", "toml", "ini", "properties", "env", "dotenv", "plaintext"})
_NOTES = frozenset({"", "markdown", "plaintext", "text", "restructuredtext", "asciidoc"})
_COMMENTS = re.compile(
    r"(?:^|(?<=[\s;{}),]))(?:#|//|--|\*>|<!--|%|;|(?i:rem\b))[^\n]{4,2000}|(?P<open>/\*|\"{3}|'{3})"
    r"|^[^\n]{6}[*/][^\n]{4,200}|^[ \t]{0,40}\*[^\n]{4,400}",
    re.M,
)


def _comments(text: str) -> Iterator[tuple[int, int]]:
    """Where each comment and docstring starts and ends. The end of a block is looked up once, so the time stays linear."""
    at = 0
    closed = {"/*": True, '"""': True, "'''": True}
    while m := _COMMENTS.search(text, at):
        at = m.end()
        if (sign := m["open"]) is None:
            yield m.start(), at
        elif closed[sign]:
            end = text.find("*/" if sign == "/*" else sign, at)
            if end < 0:
                closed[sign] = False
            else:
                yield m.start(), min(end, m.start() + 8000)
                at = end + (2 if sign == "/*" else 3)


def _prose_of(text: str, language: str | None) -> Iterator[str]:
    """The parts of a file written for people. Neighboring comment lines stay together, since a sentence runs over them."""
    if language in _NOTES or language is None:
        yield text
        return
    block: list[str] = []
    last = -1
    for start, end in _comments(text):
        if block and start - last > 80:
            yield "\n".join(block)
            block = []
        block.append(text[start:end])
        last = end
    if block:
        yield "\n".join(block)


def _twins(value: str) -> Iterator[str]:
    """The same secret as an address, an XML file or a Kubernetes Secret spells it, and the other way round."""
    for other in (
        urllib.parse.unquote(value),
        html.unescape(value),
        urllib.parse.quote(value, safe=""),
        html.escape(value, quote=False),
    ):
        if other != value and len(other) >= 8:
            yield other
    if len(value) >= 12 and len(value) % 4 == 0 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", value):
        try:
            plain = base64.b64decode(value, validate=True).decode("ascii")
        except (binascii.Error, ValueError):
            plain = ""
        if len(plain) >= 8 and plain.isprintable() and (_mixed(plain) or dense(plain)):
            yield plain
            if ":" in plain:
                yield plain.split(":", 1)[1]
    elif 8 <= len(value) <= 64 and value.isascii():
        yield base64.b64encode(value.encode()).decode()


def _may_be_a_name(value: str, text: str) -> bool:
    """`next = EndGame1` reads as a name or as a password. Such a value is hidden in the file's own text, never in names."""
    if len(value) >= 24 or not value.isidentifier() or _VENDOR.match(value):
        return False
    if re.search(rf"[?&][\w.-]{{1,60}}={re.escape(value)}\b", text):
        return False  # `/a?token=Kite9Harbor`: an address is recorded as a call or a resource
    if len(value) < STRONG:
        return f":{value}@" not in text  # even in quotes: `"texture2d"`
    return not any(f"{before}{value}{after}" in text for before, after in ('""', "''", "``", ":@", "/@", "=@"))


def _defined(name: str, text: str) -> bool:
    """Whether the file imports, defines or calls `name`."""
    if text.count(name) < 2 and f"{name}(" not in text:
        return False
    word = re.escape(name)
    return bool(
        re.search(
            rf"\b{word}\s?\(|\b(?:import|class|def|func|fun|function|fn|struct|interface|enum|type|use|from)\b[^\n\"'=]{{0,120}}\b{word}\b",
            text,
        )
    )


def find_secrets(text: str, language: str | None = None) -> Found:
    """The secret values written out in one file's text. `language` None: unknown, so every shape is tried."""
    strong: set[str] = set()
    weak: set[str] = set()
    loose: set[str] = set()
    close: set[str] = set()
    mainframe = language is None or language in _MAINFRAME_LANGUAGES
    found = list(_values(text, mainframe))
    if language == "" or (not mainframe and _CONTROL_LANGUAGE.search(text)):
        found.extend(on_the_mainframe(text))
    if mainframe and (language or _MAINFRAME_HINT.search(text)):
        found.extend(_mainframe_values(text, language))
        if language in ("cobol", None):
            for blanks in (False, True):
                found.extend(_mainframe_values(_joined_cobol(text, blanks), language))
    if '\\"' in text:  # a notebook or a JSON file holds its code as a string
        quoted = "\n".join(near for near in _windows(text, text.lower(), False) if '\\"' in near)
        if quoted:
            found.extend(_values(quoted.replace('\\\\\\"', '"').replace('\\"', '"').replace("\\n", "\n"), False))
    for prose in _prose_of(text, language):
        close.update(v for v in near_credentials(prose) if not _holds_no_secret(v, quoted=True))
        for value in (*in_prose(prose), *random_words(prose)):  # weak evidence: never strong enough to rename code
            digits = value.replace("-", "").isdigit()  # a PIN or a recovery code
            if digits or not _holds_no_secret(value, quoted=True):
                (loose if dense(value) else weak).add(value)
    loose.update(v for v in literals_near_credentials(text) if not _holds_no_secret(v, quoted=True))
    for raw in (*found, *filter(None, map(_unescaped, found))):
        value = raw.strip()
        if len(value) < 2 or _holds_no_secret(value, quoted=True) or value.lower() in ORDINARY:
            continue
        if re.fullmatch(r"\w{1,100}\(.*", value) and not any(map(str.isdigit, value)):
            continue  # a call, `password=hash(raw)`
        if value.isidentifier() and _mixed(value) and not _VENDOR.match(value) and _defined(value, text):
            continue  # `password = sha256_hash`, `token: OAuth2Client`
        solid = " " not in value and (_mixed(value) or re.search(r"[^\w./-]", value) is not None)
        sure = solid and (len(value) >= STRONG or (_mixed(value) and len(value) >= 8))
        named = _may_be_a_name(value, text) and not (language in _SETTINGS and len(value) >= STRONG)
        (weak if not sure else loose if named else strong).add(value)
        if sure:
            strong.update(_twins(value))
        # a parser may keep only the part up to a quote or an operator
        pieces = re.split(r"['\"=~<>!,;@\s]+", value)
        if len(pieces) > 1 and not HASHES.match(value):
            strong.update(p for p in pieces if len(p) >= 8 and _mixed(p))
    return Found(
        frozenset(strong), frozenset(weak), frozenset(loose - strong), frozenset(close - strong - weak - loose)
    )


def redact_loose(text: str) -> str:
    """One text on its own, such as a comment, a log line or the git remote, with its secrets replaced."""
    if len(text) < 6:
        return text
    found = find_secrets(text, "")  # first: `redact_secrets` may take only the front of a token and leave its end bare
    for value in sorted(found.every(), key=len, reverse=True):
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
        if record.exc_info and not record.exc_text:  # a traceback is formatted after this filter: do it here
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_loose(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_loose(record.stack_info)
        return True


def guard_logs() -> None:
    """Put the filter on every handler of the root logger, once."""
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, LogFilter) for f in handler.filters):
            handler.addFilter(LogFilter())


def _any_of(values: Iterable[str], bounded: bool) -> str:
    """The source of one pattern for many literal values, folded into a prefix tree so its cost does not grow with their
    number."""
    values = [value.lower() for value in values]
    root: dict[str, Any] = {}
    for value in values:
        node = root
        for char in value:
            node = node.setdefault(char, {})
        node[""] = {}
    if not root:
        return ""

    def build(node: dict[str, Any]) -> str:
        chain = ""
        while len(node) == 1 and "" not in node:  # an unbranched run, without recursion: a token may be long
            char, node = next(iter(node.items()))
            chain += re.escape(char)
        arms = [re.escape(char) + build(child) for char, child in sorted(node.items()) if char]
        if not arms:
            return chain
        return f"{chain}(?:{'|'.join(arms)})" + ("?" if "" in node else "")

    try:
        body = build(root)
        re.compile(body, re.I)
    except RecursionError:  # a thousand secrets, each the start of the next
        body = f"(?:{'|'.join(map(re.escape, sorted(values, key=len, reverse=True)))})"
    return rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])" if bounded else body


def values_regex(values: Iterable[str], bounded: bool) -> "re.Pattern[str] | None":
    source = _any_of(values, bounded)
    return re.compile(source, re.I) if source else None


# Fields that hold a literal or a stretch of source, never a name other records are matched by.
FREE_TEXT = frozenset(
    [
        "docstring",
        "text",
        "value_literal",
        "source",
        "instream",
        "statement_text",
        "statement",
        "where",
        "ssas",
        "initial",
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
        "commarea",
        "channel",
        "container",
        "queue",
    ]
)
# Never touched: they identify a snapshot or a file's content.
_KEEP = frozenset({"commit_hash", "content_hash", "sha", "timestamp", "latest_commit_date"})
# An address that lost its end, and with it the `@` that marks the login: `https://ci:VelvetMango`.
_CUT_LOGIN = re.compile(r"(://[^\s:/@\[\]]{1,200}:)(?!\d{0,5}\Z)(?![$%{*\[])[^\s@/\[\]]{4,400}\Z")
_CONTAINERS = (str, dict, list, tuple, set, frozenset)


def _free_texts(data: Any, free: bool = False) -> Iterator[str]:
    if isinstance(data, str):
        if free:
            yield data
    elif isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, _CONTAINERS) and key != "secret_values":
                yield from _free_texts(value, free or key in FREE_TEXT)
    elif isinstance(data, _CONTAINERS):
        for value in data:
            yield from _free_texts(value, free)


class Redactor:
    """Replaces the secrets of a scan in whatever is handed to it. Holds the values in memory; never writes them."""

    def __init__(self) -> None:
        self._strong: set[str] = set()
        self._loose: set[str] = set()
        self._near: set[str] = set()
        self._names: frozenset[str] = frozenset()
        self._loose_pattern: re.Pattern[str] | None = None
        self._words: set[str] = set()
        self._words_pattern: re.Pattern[str] | None = None
        self._fronts: dict[str, set[str]] = {}
        self._ends: dict[str, set[str]] = {}
        self._longest = 0
        self._marks: dict[str, str] = {}
        self._pattern: re.Pattern[str] | None = None
        self._stale = False
        self._clean: dict[str, str] = {}
        self._plain_keys: set[str] = set()

    def learn(self, found: "Found | None") -> None:
        if found:  # a plain word, `persimmons`: hidden in other files' text too, unless `settle` finds it in common use
            self._words |= {w for w in found.weak if len(w) >= (6 if _mixed(w) else 7) and w.lower() not in ORDINARY}
        if found and not found.loose <= self._loose:
            self._loose |= found.loose
            self._stale = True
        if found and not found.near <= self._near:
            self._near |= found.near
            self._stale = True
        if found and not found.strong <= self._strong:
            for value in found.strong - self._strong:
                self._fronts.setdefault(value[:6].lower(), set()).add(value.lower())
                self._ends.setdefault(value[-6:].lower(), set()).add(value.lower())
                self._longest = max(self._longest, len(value))
            self._strong |= found.strong
            self._stale = True

    def keep_names(self, names: Iterable[str]) -> None:
        """Programs and files of this scan: `COSGN00C` beside `Signon Screen` is a name, and its file's path shows it
        anyway. Only a `near` value is given back; one written as a password anywhere (`password is X`) stays hidden."""
        self._names = frozenset(n.lower() for n in names)
        self._stale = True

    def settle(self, records: Iterable[Any]) -> None:
        """Decide which plain-word passwords may be hidden in every file's text. A word the project's own comments use
        often is an ordinary word there, and hiding it would blank the reports; it stays hidden in the file that names it."""
        pattern = values_regex(self._words, bounded=True)
        if pattern is None:
            return
        seen: dict[str, int] = {}
        for text in _free_texts(records):
            for word in {w.lower() for w in pattern.findall(text)}:
                seen[word] = seen.get(word, 0) + 1
        self._words_pattern = values_regex((w for w in self._words if seen.get(w.lower(), 0) <= 3), bounded=True)

    def _mark(self, match: "re.Match[str]") -> str:
        key = match.group(0).lower()
        return self._marks.setdefault(key, f"{REDACTED}#{len(self._marks) + 1}")

    def _mark_token(self, match: "re.Match[str]") -> str:
        return match.group(0) if _WORDED.match(match.group(0)) else self._mark(match)

    def text(self, value: str, weak: "re.Pattern[str] | None" = None, free: bool = False) -> str:
        """`value` with every known secret replaced, then every shape. `free`: it is text, not a name."""
        if self._stale:
            # a short one stands alone, so `account1` leaves `account10_total` whole
            long = _any_of((v for v in self._strong if len(v) >= STRONG), bounded=False)
            short = _any_of((v for v in self._strong if len(v) < STRONG), bounded=True)
            self._pattern, self._stale = re.compile("|".join(filter(None, (long, short))) or r"(?!)", re.I), False
            self._loose_pattern = values_regex(
                self._loose | {v for v in self._near if v.lower() not in self._names}, bounded=True
            )
            self._clean.clear()
            self._plain_keys.clear()
        done = self._clean.get(value)
        if done is None:
            done = value
            if len(value) >= 6:
                if self._pattern:
                    done = self._pattern.sub(self._mark, done)
                # what is left came from a database written before this version, or from a file that was not read whole
                done = redact_secrets(VENDOR_TOKENS.sub(self._mark, _TOKENS.sub(self._mark_token, done)))
                if "://" in done:
                    done = _CUT_LOGIN.sub(rf"\1{REDACTED}", done)
            self._clean[value] = done
        if free and self._loose_pattern:
            done = self._loose_pattern.sub(self._mark, done)
        if free and self._words_pattern:
            done = self._words_pattern.sub(self._mark, done)
        return weak.sub(self._mark, done) if weak and done else done

    def source_line(self, line: str, found: Found) -> str:
        """A line of a program, whatever its case, without the secrets `found` in that program."""
        self.learn(found)
        return self.text(line, values_regex(found.weak, bounded=True), free=True)

    def cut_end(self, value: str) -> str:
        """`value` without the front part of a secret at its end: snippets and comments are cut to a fixed length."""
        body = value.rstrip(". \u2026")
        sentence = value.endswith(".") and not value.endswith("..")
        for at in range(max(0, len(body) - self._longest), len(body) - 5):
            for secret in self._fronts.get(body[at : at + 6].lower(), ()):
                front = body[at:].lower()
                # `production` ends a sentence more often than it is the front of `production2026!`
                if secret.startswith(front) and (_mixed(front) or not (sentence or len(value) < 55)):
                    return body[:at] + REDACTED
        return value

    def cut_start(self, value: str) -> str:
        """`value` without the end part of a secret at its start: a snippet may keep only a line's last characters."""
        for end in range(6, min(len(value), self._longest) + 1):
            for secret in self._ends.get(value[end - 6 : end].lower(), ()):
                if secret.endswith(value[:end].lower()):
                    return REDACTED + value[end:]
        return value

    def walk(self, data: Any, weak: "re.Pattern[str] | None" = None, free: bool = False) -> Any:
        """Redact plain data in place (dicts and lists keep their identity) and return it. A file's own record brings its
        `secret_values`, which are used for its free-text fields and taken out."""
        if isinstance(data, str):
            clean = self.text(data, weak if free else None, free)
            if free and self._fronts and len(clean) >= 24:
                clean = self.cut_end(clean)
                if len(data) == WAIT_SNIPPET:
                    clean = self.cut_start(clean)
            return data if clean == data else clean
        if isinstance(data, dict):
            own = data.pop("secret_values", None)
            if own:
                weak = values_regex(own.weak, bounded=True)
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
