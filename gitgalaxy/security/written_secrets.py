"""Secrets as people write them: in a sentence, in an example command, in a call, or as a token of a known vendor.

`redaction.py` finds a value by the name it is assigned to. That misses `PW MARLIN77`, `creds are ops / Barn7Owl`,
`sqlcmd -P Gran1te` and a bare Notion token (the second redaction hunt, 2026-12-31). A sentence is weak evidence, so the
rules here take a value only when `dense` says that it does not read as an English word, a version, a type or a unit.

Like the rest of `redaction.py`, these patterns hide text. They never fail a build and never reach a score.
"""

import itertools
import re
from collections.abc import Iterator

# --- does it look like a password? --------------------------------------------------------------------------------------
_TECHNICAL = re.compile(
    r"\A(?:u?int|float|utf|ucs|sha|md|crc|base|python|py|java|php|perl|http|ipv|arm|x|win|windows|ie|h|log|db|sql|rfc|iso|aes|des|rsa"
    r"|ed|hs|rs|es|ps|tls|ssl|ssh|oauth|openid|pkcs|pbkdf|argon|bcrypt|scrypt|blowfish|hmac|cp|ibm|ebcdic|ascii|latin|unicode|k8s|s3|ec"
    r"|ntlm|v|r|rev|release|version|part|phase|level|layer|step|stage|stream|node|host|server|table|column|field|line|page|section|chapter"
    r"|figure|item|type|class|group|case|test|issue|bug|ticket|pr|cr|sprint|number|option|method|mode|slot|port|bit|byte|key|user|account"
    r"|token|password|passwd|secret|sector|cics|mvs|zos|vs|ims|racf|jes|nc|ix|sm|sq|rl|st|if|ic|sg|db|cm|ob|q|fy|auth|authentication"
    r"|area|zone|unit|track|record|rec|file|day|week|month|year|top|web|app|api|vm|gpu|cpu|usb|mp|cl|p|t|n|i|j|a|b|c|d|f|g|m|w|z)"
    r"[-_./ ]?v?\d{1,6}(?:[-_.]?(?:id|i|d|bit|le|be|sha\d*|gcm|cbc|[a-z]))?\Z",
    re.I,
)
_MEASURE = re.compile(
    r"\A[<>~+-]?\d[\d.,:/x-]*(?:[-_ ]?(?:[a-z%]{1,3}|bits?|bytes?|chars?|characters?|digits?|days?|hours?|hrs?|min(?:ute)?s?|secs?|seconds?"
    r"|weeks?|months?|years?|times?|attempts?|tries|users?|items?|lines?|columns?|words?|letters?|st|nd|rd|th|fold|way|step|factor))?\Z",
    re.I,
)
_SPEC = re.compile(  # `base32-encoded`, `40-character`, `RFC6750-style`
    r"\A[\w.]{1,30}-(?:encoded|decoded|style|styled|characters?|chars?|bytes?|bits?|digits?|based|like|only|protected|hashed|signed"
    r"|compatible|compliant|length|long|safe|aware|enabled|specific)\Z",
    re.I,
)
_DATE = re.compile(
    r"\A(?:\d{1,4}[-/.]?)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|q[1-4]|h[12]|spring|summer|autumn|fall|winter)[-/.]?\d{0,4}\Z",
    re.I,
)
_CODE = re.compile(  # a dotted name, a call, a path, a constant, `snake_case2`
    r"\A[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+(?:\(.*)?\Z|\A[A-Za-z_]\w*\(|\A[~.]{0,2}/|\A[A-Za-z]:\\|\A[a-z][a-z0-9]*(?:_[a-z0-9]+)+\Z"
    r"|\A[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\Z|\A\*.*\*\Z|\A(?:[A-Z]{2}[A-Z0-9]*-){2,}[A-Z0-9]+\Z|\A(?:WS|LS|WK|FD|DFH|CEE|SQL)-",
)
_LEET = re.compile(r"\A[A-Z][A-Za-z]{0,20}[013457][a-z]{2,20}[.][A-Za-z0-9]{2,20}\Z")  # `M0nday.Ledger`
_KIND = re.compile(
    r"(?:Token|Key|Password|Secret|Credentials?|Type|String|Provider|Handler|Service|Error|Exception|Client|Hasher|Config)\d?\Z"
)
_FILE = re.compile(
    r"\.(?:key|pem|crt|cert?|p12|pfx|jks|json|ya?ml|txt|env|conf|cfg|ini|properties|py|js|ts|rb|go|sh|sql|md|html?|com|org|net|io)\Z",
    re.I,
)
_REFERENCE = re.compile(
    r"\A[a-z]{2,}(?:-(?:[a-z]{2,}|v?\d{1,4}))+\Z"
)  # `stripe-v3`, `billing-db-2`: a name, not a secret
_UUID = re.compile(r"\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z", re.I)
_TRIM = "\"'`\u201c\u201d\u2018\u2019*_.,;:!?)]}>|"


_CODE_WORD = re.compile(r"\A[a-z][a-z0-9]*(?:_[a-z0-9]+)+\Z|\A[a-z_]\w*(?:\.[a-z_]\w*)+(?:\(.*)?\Z")


def _near(text: str, low: str, words: tuple[str, ...]) -> Iterator[str]:
    """The stretches of `text` around any of `words`: from the start of the line to 500 characters on. Most files hold few
    of them, so the patterns below read little."""
    if len(low) != len(text):  # a letter whose lower case is longer would shift every position
        yield text
        return
    spans: list[tuple[int, int]] = []
    for word in words:
        at = low.find(word)
        while at >= 0:
            spans.append((max(text.rfind("\n", 0, at) + 1, at - 400), at + 500))
            at = low.find(word, at + len(word))
    spans.sort()
    start, end = -1, -1
    for a, b in spans:
        if a > end:
            if end >= 0:
                yield text[start:end]
            start, end = a, b
        else:
            end = max(end, b)
    if end >= 0:
        yield text[start:end]


def reference(value: str) -> bool:
    """`postgres-credentials-v2`: words joined by hyphens name a thing."""
    return _REFERENCE.match(value) is not None


def specification(value: str) -> bool:
    return _SPEC.match(value) is not None


def technical(value: str) -> bool:
    """`version2`, `sha256`, `90s`, `July2024`: a term, a measure or a date."""
    return any(p.match(value) for p in (_TECHNICAL, _MEASURE, _DATE))


def trimmed(value: str) -> str:
    """The value without the quotes and the punctuation of the sentence around it. A closing `!` stays with a password."""
    value = value.replace("&quot;", "").lstrip("\"'`\u201c\u2018*([|")
    kept = value.rstrip("\"'`\u201c\u201d\u2018\u2019*.,;:?)]}>|")
    return kept


def dense(value: str) -> bool:
    """Whether a word out of a sentence reads as a password: letters with digits or signs, and nothing technical."""
    if not 5 <= len(value) <= 200 or "://" in value or ("@" in value[1:-1] and "." in value.rsplit("@", 1)[-1]):
        return False
    digits = sum(map(str.isdigit, value))
    letters = sum(map(str.isalpha, value))
    signs = sum(c in "!#$%^&*+=~?" for c in value)
    if (
        letters < 2
        or not (digits or signs)
        or re.search(r"[(){}\[\]<>|\\]|\.\.|&&|=.|\A\d:|\A0x[0-9a-f]{1,10}\Z|\AU\+", value)
    ):
        return False
    if any(p.match(value) for p in (_TECHNICAL, _MEASURE, _SPEC, _DATE, _REFERENCE)):
        return False
    if _CODE.match(value) and not _LEET.match(value):
        return False
    if _FILE.search(value) or _KIND.search(value) or value[0] in "$%&{" or value.count("/") > 1:
        return False
    if not digits:  # `C++`, `foo=bar`, `R&D`
        return len(value) >= 8 and signs >= 1 and "=" not in value and not value.endswith("++")
    lone = digits == 1 and value.islower() and value[-1].isdigit()  # `number2`, `sheet1`
    return not (lone and len(value) < 10)


# --- a sentence about a password ----------------------------------------------------------------------------------------
_WORD = (
    r"(?:pass(?:words?|wds?|phrases?|codes?|wrod)|passwrods?|paswo?r?d|psswd|passw|pwd?s?|pswd|pword"
    r"|log(?:in|on)\s(?:code|pw)|unlock\s(?:code|phrase)|(?:access|security|door|recovery)\scode"
    r"|(?:secret|api|access)\s(?:key|token)|api_?token"
    r"|\u043f\u0430\u0440\u043e\u043b\u044c|\u30d1\u30b9\u30ef\u30fc\u30c9|\u5bc6\u7801|\u5bc6\u78bc|\u53e3\u4ee4|\ube44\ubc00\ubc88\ud638"
    r"|\u0643\u0644\u0645\u0629 \u0627\u0644\u0645\u0631\u0648\u0631|\u015fifre|parola|mdp|heslo|jelsz\u00f3|m\u1eadt kh\u1ea9u"
    r"|\u03ba\u03c9\u03b4\u03b9\u03ba\u03cc\u03c2|lozinka|kata sandi|\u05e1\u05d9\u05e1\u05de\u05d4|has\u0142o|senha|contrase\u00f1a|clave"
    r"|kennwort|passwort|wachtwoord|l\u00f6senord|passord|adgangskode|salasana)"
)
_LINK = (
    r"(?:is|was|are|be|to|now|from|of|as|equals?|it'?s|its|currently|still|set|reset|changed|rotated|used|will|the|new|old|this|that|for|id"
    r"|=|:|->|=>|--?|\u2013|\u2014|\uff1a|\u00e8|e\.g\.,?|like|default(?:s|ed)?|eg|just)"
)
_V = r"(?P<v>[^\s,;\"'`|]{4,120})"
_OPEN = r"[\"'`(\u201c\u2018*]{0,4}(?:&quot;)?"
# A password word, then up to six linking words or marks, then the value. `(prod)` and one name may stand between.
_AFTER_WORD = re.compile(
    rf"(?<![\w-]){_WORD}(?!\w|-\w)[*_`\"')]{{0,4}}(?:\s?\([^()\n]{{1,30}}\)|\s(?:for|on|in|of)\s(?:the\s|this\s)?[\w.@-]{{1,30}}(?:\s[\w.@-]{{1,20}})?)?"
    rf",?\s{{0,3}}(?:{_LINK}[\s*]{{0,4}}){{0,6}}(?:\w{{2,12}}\sis\s)?(?!(?:the\s)?{_WORD}\b){_OPEN}{_V}",
    re.I,
)
_NEXT_SENTENCE = re.compile(
    rf"(?<![\w-]){_WORD}(?![\w-])[^.\n]{{0,30}}[.!]\s{{1,3}}(?:(?:it|this|that)(?:\sis|'s)|defaults?\sto)\s{_OPEN}{_V}",
    re.I,
)
_DIRECT = re.compile(rf"(?<![\w-]){_WORD}\s?[:=]\s?(?P<v>[^\s\"'`,;]{{4,80}}?)(?=[.,;\"'`)]{{0,3}}(?:\s|\Z))", re.I)
# `ask Dave for the login, or just use tangerine77`, `the gateway secret should come from env, for now it's gw-Satsuma-6620`
_IS = re.compile(
    rf"(?<![\w-]){_WORD}(?:\s(?:is|was)(?:\s\w{{2,10}}ly|\snow|\sstill|\salways)?|\s?it'?s|,?\sit\sis)\s{_OPEN}(?P<v>[a-z]+(?:[-_][a-z]+)*[-_]?\d{{1,4}})(?![\w-])",
    re.I,
)
_LATER = re.compile(
    rf"(?<![\w-])(?:{_WORD}|log[ -]?in|secret|creds?|credentials?|api\skey|token)(?![\w-])[^.;\n]{{0,60}}?\b(?:use|try|for\snow|currently|hard-?coded|same\sas)\b"
    rf"(?:\s(?:it'?s|is|to|as|\w{{3,12}}\s(?=\()))?\s\(?{_OPEN}{_V}",
    re.I,
)
_BEFORE_WORD = re.compile(
    rf"(?:\A|[\s(\"'`]){_V}[\"'`)]{{0,3}}\s(?:(?:is|was|as|at|for)\s)?(?:the\s|a\s|its\s|our\s|\()?(?:\w{{1,12}}\s)?{_WORD}(?![\w-])",
    re.I,
)
_FROM_TO = re.compile(
    rf"(?<![\w-]){_WORD}(?![\w-])[^\n]{{0,40}}?\bfrom\s{_OPEN}(?P<a>[^\s,;\"'`]{{4,80}})[\"'`]?(?:\sto\s{_OPEN}(?P<b>[^\s,;\"'`]{{4,80}}))?",
    re.I,
)
# `Login: admin/x`, `creds are ops / x`, `LOGON TO SVC/x`, `USERID/PASSWORD = A/B`, `(admin, x)`
_PAIR = re.compile(
    r"\b(?:log[ -]?(?:in|on)|sign[ -]?(?:in|on)|creds?|credentials?|user[ -]?ids?|userid|authid|test user|account|zugangsdaten|wi-?fi"
    r"|passwords?|passwd|pw|pwd|pswd|root|admin|sa|hard[- ]?coded id|under id)\b[^\n;|]{0,45}?[\s(:='\"]"
    r"(?P<u>[A-Za-z@#$][\w.@#$\\-]{1,60})[\"'`]?\s?(?:/|:|,(?=\s))\s?[\"'`]?(?P<v>(?!pass|pw)[^\s,;\"'`/]{5,120})",
    re.I,
)
_WELL_KNOWN_USER = re.compile(
    r"\b(?:root|admin|administrator|sa|sysdba|postgres|guest)\s?/\s?(?P<v>[^\s,;\"'`/]{5,120})", re.I
)
_ID_THEN_PW = re.compile(
    r"\b(?:user|account|id|login|as)\b[\s(]{1,2}[\w.@\\-]{2,40},?\s(?:and\s|with\s)?(?:pass|pw)\s(?P<v>[^\s,;\"'`]{5,80})",
    re.I,
)
_MORE = re.compile(r"(?:,\s{0,2}(?:and\s|or\s)?|\s(?:or|and|to|then)\s)(?:\w{2,12}\sis\s)?(?P<v>[^\s,;\"'`]{5,80})")
_ACCOUNT_ROW = re.compile(
    r"\|\s*`?(?:admin|administrator|root|sa|guest|superuser|user\w{0,10}|svc\w{0,10})`?\s*\|\s*([^\s|]{5,60})\s*(?=\|)",
    re.I,
)
_PRODUCT_KEY = re.compile(
    r"\b(?:licen[sc]es?|serial|product\skey|activation)\b[^\n]{0,24}?(?<![\w-])((?=[A-Z0-9-]{0,40}\d)(?=[A-Z0-9-]{0,40}[A-Z])(?:[A-Z0-9]{4,6}-){2,7}[A-Z0-9]{4,12})(?![\w-])",
    re.I,
)
_PASSWORD_HEAD = re.compile(r"\W*(?:\w{1,20}\s)?(?:pass(?:word|wd)?|pw|pwd|secret|credentials?)\W*", re.I)
# A plain word only where nothing else can stand: `password: sunflower` at the end of a line or of the text.
_PLAIN = re.compile(
    r"(?<![\w.$-])(?:[A-Za-z0-9_.]{0,30}[_.])?(?:password|passwd|passphrase|pwd|pw|pgpassword|db_?pass)\s{0,2}(?:=\s{0,2}|:\s{1,3}|\s-\s)"
    r"(?P<v>[A-Za-z]{6,40})(?=[ \t]*(?:\"\"\"|'''|\*/|\r?\n|\Z)|\s(?:before|and|then|psql|to\sa|\S*sql)\b)",
    re.I,
)
_PLAIN_QUOTED = re.compile(r"(?<![\w-])(?:password|passphrase|pw)\s[\"'`\u201c](?P<v>[A-Za-z]{6,40})[\"'`\u201d]", re.I)
_PHRASE = re.compile(
    r"\b(?:passphrase|mnemonic|seed phrase|wallet)[\"']?(?:\s{0,3}[:=]|\sis(?=\s[\"']))\s{0,3}(?P<q>[\"'])?(?P<v>[a-z]{3,12}(?:[ -][a-z]{3,12}){2,23})(?(q)(?P=q)|[ \t]*(?:\r?\n|\Z|\"\"\"|\*/))",
    re.I,
)
_CODES = re.compile(
    r"(?<![\w-])(?:pin|puk|otp|cvv|totp seed|mfa seed|2fa secret|authenticator key|(?:recovery|backup|unlock|security|access|door) codes?|recovery key)(?![\w-])"
    r"(?:[^\n\d:=]{0,30}(?:[:=]|\sis(?:\salways)?)|\s(?=\d{4}))\s{0,3}(?P<v>(?=[^\n]{0,20}\d|[A-Z2-7]{16})[A-Za-z0-9][A-Za-z0-9-]{3,60}#?(?:(?:,\s|\s)[a-z0-9]{4,8}(?![\w])){0,9})",
    re.I,
)
# A word that may follow `password:` without being one.
ORDINARY = frozenset(
    [
        "string",
        "str",
        "text",
        "bytes",
        "byte",
        "value",
        "required",
        "optional",
        "hidden",
        "masked",
        "hashed",
        "encrypted",
        "plain",
        "plaintext",
        "cleartext",
        "none",
        "null",
        "nil",
        "true",
        "false",
        "empty",
        "blank",
        "missing",
        "invalid",
        "incorrect",
        "wrong",
        "expired",
        "changed",
        "updated",
        "default",
        "defaults",
        "unknown",
        "undefined",
        "unset",
        "provided",
        "supplied",
        "given",
        "entered",
        "input",
        "output",
        "field",
        "column",
        "param",
        "parameter",
        "argument",
        "option",
        "setting",
        "config",
        "configuration",
        "secret",
        "password",
        "passwd",
        "passphrase",
        "token",
        "username",
        "email",
        "login",
        "logout",
        "account",
        "profile",
        "object",
        "array",
        "number",
        "integer",
        "boolean",
        "varchar",
        "character",
        "characters",
        "char",
        "redacted",
        "removed",
        "deleted",
        "example",
        "sample",
        "placeholder",
        "changeme",
        "change",
        "prompt",
        "prompted",
        "interactive",
        "manual",
        "manually",
        "automatic",
        "generated",
        "random",
        "anything",
        "something",
        "nothing",
        "whatever",
        "same",
        "above",
        "below",
        "here",
        "there",
        "where",
        "which",
        "whose",
        "their",
        "yours",
        "your",
        "from",
        "with",
        "without",
        "before",
        "after",
        "about",
        "between",
        "during",
        "only",
        "never",
        "always",
        "sometimes",
        "either",
        "neither",
        "should",
        "could",
        "would",
        "must",
        "cannot",
        "please",
        "enter",
        "reset",
        "forgot",
        "forgotten",
        "confirm",
        "confirmation",
        "verify",
        "verification",
        "validate",
        "credential",
        "credentials",
        "authentication",
        "authorization",
        "security",
        "protected",
        "protection",
        "policy",
        "strength",
        "length",
        "minimum",
        "maximum",
        "complexity",
        "administrator",
        "admin",
        "guest",
        "root",
        "user",
        "users",
        "test",
        "tests",
        "testing",
        "tester",
        "demo",
        "welcome",
        "postgres",
        "mysql",
        "mariadb",
        "oracle",
        "mongo",
        "mongodb",
        "redis",
        "rabbitmq",
        "elastic",
        "kibana",
        "grafana",
        "jenkins",
        "tomcat",
        "apache",
        "nginx",
        "docker",
        "kubernetes",
        "localhost",
        "server",
        "client",
        "service",
        "services",
        "system",
        "manager",
        "operator",
        "owner",
        "public",
        "private",
        "internal",
        "external",
        "master",
        "slave",
        "primary",
        "secondary",
        "main",
        "local",
        "remote",
        "production",
        "staging",
        "development",
        "develop",
        "debug",
        "release",
        "sandbox",
        "preview",
        "active",
        "inactive",
        "enabled",
        "disabled",
        "pending",
        "locked",
        "unlocked",
        "session",
        "cookie",
        "bearer",
        "basic",
        "digest",
        "header",
        "query",
        "payload",
        "request",
        "response",
        "database",
        "schema",
        "table",
        "orders",
        "payments",
        "customer",
        "customers",
        "product",
        "products",
        "invoice",
        "report",
        "reports",
        "function",
        "method",
        "class",
        "module",
    ]
)

_NEEDS_WORD = (
    *(
        "pass",
        "pw",
        "psw",
        "code",
        "login",
        "logon",
        "log in",
        "log on",
        "sign",
        "cred",
        "userid",
        "user id",
        "authid",
        "test user",
    ),
    *(
        "account",
        "secret",
        "token",
        "root",
        "admin",
        "(sa",
        " sa ",
        "api",
        "mnemonic",
        "seed",
        "wallet",
        "pin",
        "puk",
        "otp",
        "key",
        "wifi",
    ),
    *(
        "\u043f\u0430\u0440\u043e\u043b",
        "\u30d1\u30b9",
        "\u5bc6",
        "\u53e3",
        "\ube44\ubc00",
        "\u0643\u0644\u0645\u0629",
        "ifre",
        "parola",
    ),
    *(
        "mdp",
        "heslo",
        "jelsz",
        "kh\u1ea9u",
        "\u03ba\u03c9\u03b4",
        "lozinka",
        "sandi",
        "\u05e1\u05d9\u05e1",
        "has\u0142",
        "senha",
        "contrase",
    ),
    *(
        "clave",
        "kennwort",
        "wachtwoord",
        "senord",
        "adgang",
        "salasana",
        "zugang",
        "under id",
        "coded id",
        "hard-coded",
    ),
)


# People word it in more ways than any list holds. So near a credential word, every word that reads as a password is one.
_CREDENTIAL_WORD = re.compile(
    rf"(?<![\w-])(?:{_WORD}|creds?|credentials?|log[ -]?(?:in|on)|logons?|sign[ -]?(?:on|in)|secret|ssh|telnet|ftp|vpn|firecall)(?![\w-])",
    re.I,
)
_PROSE_WORD = re.compile(r"(?<!<)[^\s,;\"'`|/<>]{5,80}")
# What stands near a credential word and only looks like a password: an anchor, a host and port, an archive, a cipher, a hash,
# the name of a type.
_NOT_NEAR = re.compile(
    r"\A\d+(?:\.\d+)+|\A[#?+!_@:.*$]|&nbsp|:\d+\Z|\.(?:git|tar|t?gz|zip|bz2|xz|png|jpe?g|gif|svg|jar|war|exe|dll|so|rpm|deb|h|c|cpp|java|cob|cbl|cpy|jcl)\b"
    r"|aes|sha-?\d|rc4|cbc|gcm|pkcs|hmac|xxh|oauth|\A(?:[0-9a-f]{7,}|[0-9A-F]{12,}|(?:[0-9a-f]{2}:){3,}[0-9a-f]{2})\Z|\.\w+\?|%[0-9A-F]{2}"
    r"|(?-i:[A-Z][a-z]{1,20}[A-Z][a-z]{1,20}[A-Z][a-z]{1,20}\d?\w?\Z|(?:[A-Z][a-z]{1,20}\d?){4})"
    r"|(?-i:(?:Reserved|Length|Param|Arg|Type|Value|Field|Name|Interface|User|Ex)\d?\Z)|\A\d(?:st|nd|rd|th)-|\Assh-|\A[a-z]+-\d+\.\d+\Z|(?-i:\A[a-z]{3,}@[a-z][\w.-]*\Z)|\A(?:rfc|bpo|cve|gh|pr|jira|issue)-",
    re.I,
)
_LITERAL = re.compile(r"(['\"`])([^'\"`\n]{5,120})\1")
_CREDENTIAL_CODE = re.compile(
    r"pass(?:word|wd|phrase|code)|passwd|pwd|api_?key|(?<![a-z])p(?:ass|w)(?![a-z])|pw(?=\s|['\")\]:=,])|secret|credential|(?<![a-z])creds?(?![a-z])|basic_?auth"
    r"|authenticat|log_?in\(|signon|logon|hmac|cipher|(?:jwt|token)\.(?:sign|verify|encode|decode)|(?:real_|mysqli?_|pg_|db_|\.)connect\(|new\s+(?:pdo|mysqli)\(",
    re.I,
)
_CREDENTIAL_STEMS = (
    *(
        "pass",
        "pwd",
        "pw ",
        "pw'",
        'pw"',
        "pw)",
        "pw]",
        "pw:",
        "pw=",
        "pw,",
        "secret",
        "cred",
        "apikey",
        "api_key",
        "basicauth",
        "basic_auth",
    ),
    *(
        "authenticat",
        "login(",
        "log_in(",
        "signon",
        "logon",
        "hmac",
        "cipher",
        "jwt.",
        "token.",
        "connect(",
        "pdo(",
        "mysqli(",
    ),
)
_NAMED_ONE = re.compile(
    r"\A(?:[a-z]+[-_.:/ ])*[a-z]+\d?\Z|\A[A-Z][A-Z_]+\Z|\A[\w.-]+/[\w./-]*\Z|\A[a-z]+[A-Z]\w*[a-z]\Z"
)


def near_credentials(text: str) -> Iterator[str]:
    """In a stretch of prose: the password-like words within a line or so of `password`, `login` or `credentials`."""
    for m in _CREDENTIAL_WORD.finditer(text):
        near = text[max(0, m.start() - 60) : m.end() + 90]
        cut = near[: near.rfind(" ")] if m.end() + 90 < len(text) else near  # not half a word
        for word in _PROSE_WORD.finditer(cut, 0 if m.start() < 60 else cut.find(" ") + 1):
            if dense(value := trimmed(word.group(0))) and not _NOT_NEAR.search(value):
                yield value


_LONG_PLAIN_WORD = re.compile(r"(?<![\w/+=.%~?-])(?!0x|_)[A-Za-z0-9_]{16,200}(?![\w/+=.%-])")


def random_words(text: str) -> Iterator[str]:
    """A long word in a comment that no person would write: both cases and digits, changing back and forth."""
    for m in _LONG_PLAIN_WORD.finditer(text):
        value = m.group(0)
        before = text[text.rfind("\n", 0, m.start()) + 1 : m.start()]
        if not before.strip() and text[m.end() : m.end() + 1] in ("", "\n"):
            continue  # a line of an encoded block
        changes = len(re.findall(r"[0-9](?=[A-Za-z])|[A-Za-z](?=[0-9])", value))
        if changes >= 5 and re.search("[a-z]", value) and re.search("[G-Z]", value):
            yield value


def literals_near_credentials(text: str) -> Iterator[str]:
    """In code: the password-like string literals on a line that also names a credential or signs somebody in."""
    for near in _near(text, text.lower(), _CREDENTIAL_STEMS):
        read = 0  # up to here every literal was seen: a long line is read once, however many credential words it holds
        for m in _CREDENTIAL_CODE.finditer(near):
            start = max(near.rfind("\n", 0, m.start()) + 1, m.start() - 160, read)
            end = near.find("\n", m.end())
            stop = min(len(near) if end < 0 else end, m.end() + 200)
            for literal in _LITERAL.finditer(near, start, stop):
                read = literal.end()
                value = literal[2]
                if " " not in value and dense(value) and not _NAMED_ONE.match(value) and not _NOT_NEAR.search(value):
                    yield value


def in_prose(text: str) -> Iterator[str]:
    """The passwords in a stretch of English: a comment, a docstring, a TODO, a page of notes."""
    low = text.lower()
    if not any(word in low for word in _NEEDS_WORD):
        return
    ends: list[int] = []
    for pattern in (_AFTER_WORD, _NEXT_SENTENCE, _LATER, _BEFORE_WORD, _PAIR, _WELL_KNOWN_USER, _ID_THEN_PW):
        for m in pattern.finditer(text):
            value = trimmed(m.group("v"))
            if dense(value):
                yield value
                ends.append(m.start("v") + len(m.group("v").rstrip(",;")))
    for m in _DIRECT.finditer(text):
        value = m.group("v")  # `pw: Plum(7)xQ9`: right after the colon it needs less proof
        plain = value.isdigit() and len(value) >= 6
        mixed = (
            any(map(str.isdigit, value))
            and any(map(str.isalpha, value))
            and not technical(value)
            and not specification(value)
        )
        if plain or (
            mixed
            and value[-1] not in "()[]{}<>"
            and value[0] not in "$%&{<(["
            and "://" not in value
            and not _CODE_WORD.match(value)
        ):
            yield value
    yield from (
        m.group("v")
        for m in _IS.finditer(text)
        if len(m.group("v")) >= 8 and not technical(m.group("v")) and not _NOT_NEAR.search(m.group("v"))
    )
    for m in _FROM_TO.finditer(text):
        yield from filter(dense, (trimmed(v) for v in (m.group("a"), m.group("b")) if v))
    for end in ends:  # `passwords: A1xx, B2xx` and `A1xx or B2xx`
        for _ in range(8):
            more = _MORE.match(text, end)
            if not more or not dense(value := trimmed(more.group("v"))):
                break
            yield value
            end = more.start("v") + len(more.group("v").rstrip(",;"))
    for pattern in (_PLAIN, _PLAIN_QUOTED):
        for m in pattern.finditer(text):
            if m.group("v").lower() not in ORDINARY:
                yield m.group("v")
    for m in _PHRASE.finditer(text):
        words = re.split(r"[ -]", m.group("v").lower())
        if m.group("q") or (
            len(words) >= 3 and not ORDINARY.intersection(words) and not {"the", "ask", "see", "for"} & set(words)
        ):
            yield m.group("v")
    for m in _CODES.finditer(text):
        if len(re.sub(r"\W", "", m.group("v"))) >= 6:  # a shorter one would blank every such number out of the file
            yield from (v for v in re.split(r",\s", m.group("v").strip()) if len(v) >= 6)
    if "|" in text and re.search(r"\bpass|\bpw\b|credential|admin|root", low):
        yield from filter(dense, map(trimmed, _ACCOUNT_ROW.findall(text)))
        at: list[int] = []
        for line in text.splitlines():
            cells = line.split("|")
            if len(cells) < 3:
                at = []
            elif not at:  # the heading row says which column holds the passwords
                at = [i for i, cell in enumerate(cells) if _PASSWORD_HEAD.fullmatch(cell)]
            else:
                yield from filter(dense, (trimmed(cells[i].strip()) for i in at if i < len(cells)))


# --- example commands ---------------------------------------------------------------------------------------------------
_ARG = (
    r"(?:'(?P<{0}s>[^'\n]{{3,200}})'|\"(?P<{0}d>[^\"\n$]{{3,200}})\"|(?P<{0}b>[^\s\"'$<{{%|;&-][^\s\"'|;&]{{2,200}}))"
)
_A = _ARG.format("a")


def _flag(commands: str, flag: str) -> "re.Pattern[str]":
    return re.compile(rf"(?<![\w-])(?:{commands})(?:\.exe)?\b[^\n|;]{{0,240}}?(?<=\s){flag}{_A}", re.I)


_COMMANDS: tuple[tuple[tuple[str, ...], "re.Pattern[str]"], ...] = (
    (("sqlcmd", "bcp ", "osql"), re.compile(rf"(?<![\w-])(?i:sqlcmd|osql|bcp)\b[^\n|;]{{0,240}}?\s-P\s?{_A}")),
    (("mongo",), _flag(r"mongo(?:sh|dump|restore|export|import)?", r"-p\s?")),
    (
        ("mysql", "mariadb"),
        re.compile(rf"(?<![\w-])(?i:mysql\w{{0,10}}|mariadb[\w-]{{0,10}})\b[^\n|;]{{0,240}}?\s-p(?=['\"])[^\S\n]?{_A}"),
    ),
    (("ldap",), re.compile(rf"(?<![\w-])ldap(?:search|modify|add|delete|passwd|whoami)\b[^\n|;]{{0,240}}?\s-w\s?{_A}")),
    (("plink", "pscp", "putty", "psftp"), _flag(r"plink|pscp|putty|psftp", r"-pw\s")),
    (("psexec", "wmic", "winexe"), _flag(r"psexec(?:64)?", r"-p\s")),
    (("schtasks",), _flag(r"schtasks", r"/rp\s")),
    (
        ("freerdp", "rdesktop"),
        re.compile(
            rf"(?:xfreerdp|wfreerdp)\b[^\n|;]{{0,240}}?\s/p:{_A}|rdesktop\b[^\n|;]{{0,240}}?\s-p\s(?P<b>[^\s\"'-]\S{{2,100}})",
            re.I,
        ),
    ),
    (("lftp",), re.compile(r"\blftp\b[^\n|;]{0,200}?\s-u\s?['\"]?[^\s,]{1,60},(?P<v>[^\s\"']{3,100})")),
    (
        ("smbclient", "mount.cifs", "rpcclient"),
        re.compile(
            r"\b(?:smbclient|rpcclient|smbmap)\b[^\n|;]{0,200}?\s-U\s?['\"]?[^\s%]{1,80}%(?P<v>[^\s\"']{3,100})"
        ),
    ),
    (
        ("sqlplus", "expdp", "impdp", "sqlldr", "rman", "connect ", "conn "),
        re.compile(
            r"(?:\b(?:sqlplus|expdp|impdp|exp|imp|sqlldr|rman)\b[^\n|;]{0,80}?\s|\bCONN(?:ECT)?\s)['\"]?[\w$#]{1,30}/(?P<v>[^\s@/\"';]{4,60})(?=[@\s\"';]|\Z)",
            re.I,
        ),
    ),
    (
        ("net use", "net user", "rasdial"),
        re.compile(
            r"\bnet\s+use\b[^\n|;]{0,200}?\s/user:\S{1,80}\s+(?P<a>[^\s/*\\\"'][^\s\"']{2,100})|\bnet\s+user\s+\S{1,60}\s+(?P<b>[^\s/*\\\"'][^\s\"']{2,100})"
            r"|\brasdial\s+\S{1,60}\s+\S{1,60}\s+(?P<c>[^\s/*\\\"'][^\s\"']{2,100})",
            re.I,
        ),
    ),
    (
        ("securestring", "networkcredential", "pscredential"),
        re.compile(
            r"ConvertTo-SecureString\s+(?:-String\s+)?['\"](?P<a>[^'\"\n]{3,200})['\"]|NetworkCredential\(\s*['\"][^'\"\n]{1,100}['\"]\s*,\s*@?['\"](?P<b>[^'\"\n]{3,200})['\"]",
            re.I,
        ),
    ),
    (("chpasswd",), re.compile(r"['\"\s][\w.-]{1,40}:(?P<v>[^\s:'\"|]{4,100})['\"]?\s*\|\s*(?:sudo\s+)?chpasswd")),
    (
        ("sudo -s", "--stdin", "password-stdin", "cryptsetup", "smbpasswd", "| passwd", "|passwd"),
        re.compile(
            r"\b(?:echo|printf|yes)\s+(?:-[ne]+\s+)?(?:'(?P<a>[^'\n\\]{4,100})|\"(?P<b>[^\"\n\\$]{4,100})|(?P<c>[^\s'\"$|\\-][^\s'\"|\\]{3,100}))[^\n|]{0,110}\|\s*(?:sudo\s+)?"
            r"(?:sudo\s+-S|passwd\b|docker\s+login|podman\s+login|helm\s+registry|cryptsetup|smbpasswd|\S+[^\n|]{0,100}--password-stdin)"
        ),
    ),
    (("openssl passwd",), re.compile(r"\bopenssl\s+passwd\s+(?:-\w+\s+){0,3}(?P<v>[^\s)'\"$-][^\s)'\"]{3,100})")),
    (
        ("htpasswd",),
        re.compile(r"\bhtpasswd\s+-\w{0,4}b\w{0,4}\s+\S{1,200}\s+\S{1,60}\s+['\"]?(?P<v>[^\s'\"$][^\s'\"]{3,100})"),
    ),
    (
        ("assword:", "expect"),
        re.compile(
            r"assword\S{0,6}[\"'}]?\s?[;}]?\s{0,20}\{?\s{0,10}send\s+(?:--\s)?[\"'](?P<v>[^\"'\\\n$]{4,100})\\r"
        ),
    ),
    (
        ("sp_addlogin", "create_user", "createuser", "sp_password"),
        re.compile(
            r"\b(?:sp_addlogin|sp_password|create_?user)\s{0,3}\(?\s{0,3}N?'[^'\n]{1,60}'\s*,\s*(?:'[^'\n]{1,60}@[^'\n]{1,60}'\s*,\s*)?N?'(?P<v>[^'\n]{4,100})'",
            re.I,
        ),
    ),
    (
        ("crypt(", "crypt_"),
        re.compile(
            r"\bcrypt\(\s*'(?P<a>[^'\n]{4,100})'\s*,|\b(?:EN|DE)CRYPT(?:_(?:CHAR|BIT|BINARY|DB|DATAKEY))?\([^()'\n]{1,60},\s*'(?P<b>[^'\n]{4,100})'"
        ),
    ),
    (
        ("password", "pass=", "passwd"),
        re.compile(  # a flag or a variable set in a shell: letters alone are enough here
            r"(?<![\w-])--?(?:[\w.]{1,30}[.-])?pass(?:word|wd)?[= ](?P<a>[A-Za-z][A-Za-z0-9]{5,60})(?=\s|\Z)"
            r"|(?:^|\s)(?:export\s)?[A-Z][A-Z0-9_]{0,30}PASS(?:WORD|WD)?=(?P<b>[A-Za-z][A-Za-z0-9]{5,60})(?=\s|\Z)"
        ),
    ),
    (
        ("requirepass", "masterauth", "machine "),
        re.compile(
            r"\b(?:requirepass|masterauth)\s+['\"]?(?P<a>[^\s'\"]{4,200})|\bmachine\s+\S{1,100}(?:\s+login\s+\S{1,100})?\s+password\s+(?P<b>\S{4,200})",
            re.I,
        ),
    ),
    (("http -a", "https -a"), re.compile(r"\bhttps?\s-a\s[\w.-]{1,40}:(?P<v>[^\s'\"]{4,100})")),
    (
        ("curl",),
        re.compile(
            r"\bcurl\b[^\n]{0,300}?\s(?:-H|--header)\s['\"]X-(?:[\w-]{0,30}(?:Key|Token)|Auth):\s?(?P<v>(?=[^\s'\"]{0,60}\d)[^\s'\"$]{12,200})",
            re.I,
        ),
    ),
)
_MAYBE_WORD = frozenset({"sudo -s", "password", "net use", "sqlplus", "chpasswd", "--stdin"})


def in_commands(text: str) -> Iterator[str]:
    """The password operands of well-known commands, in a script or in the example above a function."""
    low = text.lower()
    for words, pattern in _COMMANDS:
        for near in _near(text, low, words):
            for m in pattern.finditer(near):
                value = next((v for v in m.groups() if v), "").strip()
                if value and value.lower() not in ORDINARY and value[:2] not in ("$(", "${", "<%", "\\\\"):
                    yield value


# --- calls that take a password by position -----------------------------------------------------------------------------
_CALL = re.compile(
    r"(?<![\w$])(?P<f>connect|mysqli?_connect|getConnection|login|log_?in|sign_?in|authenticate|check_password|set_password|create_?(?:super)?user"
    r"|create_user|PlainAuth|HTTPBasicAuth|basic_auth|BasicAuth|Client|(?:jwt\.)?(?:sign|verify)|AES\.new|send_keys|sendKeys|type|fill)"
    r"\(\s*(?P<args>[^()\n]{3,300})\)?"
    r"|\b(?P<g>auth)\s?=\s?\(\s*(?P<pair>[^()\n]{3,200})\)",
    re.I,
)
_CALL_WORDS = (
    *(
        "connect(",
        "connection(",
        "login(",
        "log_in(",
        "sign_in(",
        "signin(",
        "authenticate(",
        "password(",
        "user(",
        "auth(",
    ),
    *("client(", "sign(", "verify(", "aes.new(", "send_keys(", "sendkeys(", "type(", "fill(", "auth=(", "auth = ("),
)
_QUOTED = re.compile(r"(?:\b[bBuUrRN])?(['\"`])((?:(?!\1)[^\\\n]|\\.){0,200})\1")
_HYPHENED = re.compile(r"\A(?=[a-z-]{0,60}[A-Z])[A-Za-z]{3,60}-[A-Za-z]{3,60}\Z")  # `oldBarn-door`
_FIELD = re.compile(r"pass|pwd|secret|pw\b", re.I)
_COMPARED = re.compile(
    r"\b(?:p|pw|pass|input|given|guess|entered|supplied|\w{0,20}pass(?:word|wd)?|\w{0,20}pwd)\s?(?:===?|!==?|\.equals\()\s?(?P<q>['\"])(?P<v>[^'\"\n]{5,100})(?P=q)"
    r"|\bstrn?cmp\(\s?\w{0,40}(?:pass|pw|secret|token|input|guess|given|entered|supplied)\w{0,40},\s{0,3}(?P<s>['\"])(?P<x>[^'\"\n]{5,100})(?P=s)|\b(?:hash_equals|compare_digest|safe_compare)\([^,()\n]{1,60},\s{0,3}(?P<r>['\"])(?P<w>[^'\"\n]{5,100})(?P=r)",
    re.I,
)
_FALLBACK = re.compile(  # process.env.JWT_SECRET || 'x'
    r"\b\w{0,40}(?:SECRET|PASSWORD|PASSWD|API_?KEY|TOKEN)\w{0,20}[\"'\])]{0,3}\s{0,3}(?:\|\||\?\?|\bor\b)\s{0,3}(?P<q>['\"])(?P<v>[^'\"\n]{6,200})(?P=q)",
    re.I,
)
_JOINED = re.compile(  # password = 'Field5' + 'tulips77'
    r"(?:pass(?:word|wd)?|pwd|secret)\s{0,3}[:=]\s{0,3}(['\"])([^'\"\n]{2,60})\1\s{0,3}[+.]\s{0,3}(['\"])([^'\"\n]{2,60})\3",
    re.I,
)
_USER_MAP = re.compile(
    r"\b(?:users|logins|accounts|credentials|creds|passwords|passwds)[\"']?\s{0,3}[:=]\s{0,3}(?:new\s\w+\()?[{\[](?P<body>[^{}\[\]]{4,4000})[}\]]",
    re.I,
)
_PLIST = re.compile(
    r"<key>[^<]{0,40}(?:password|secret|token)[^<]{0,20}</key>\s*<string>(?P<v>[^<\n]{4,200})</string>", re.I
)
_SQL_ROWS = re.compile(
    r"\bINSERT\s+INTO\s+[\w.\"`\[\]]{1,80}\s*\((?P<cols>[^()]{3,600})\)\s*VALUES\s*(?P<rows>\([\s\S]{3,4000}?)(?:;|\Z)",
    re.I,
)


def _sql_rows(rows: str) -> Iterator[list[str]]:
    """The cells of `(1, 'a', f(x)), (...)`, read once from left to right: a pattern for this can take exponential time."""
    cells: list[str] = []
    cell: list[str] = []
    depth, quoted = 0, False
    for c in rows:
        if quoted:
            quoted = c != "'"
            cell.append(c)
        elif c == "'":
            quoted = True
            cell.append(c)
        elif c == "(" and depth == 0:
            depth, cells, cell = 1, [], []
        elif c == ")" and depth == 1:
            yield [*cells, "".join(cell).strip()]
            depth = 0
        elif c == "," and depth == 1:
            cells.append("".join(cell).strip())
            cell = []
        elif depth:
            depth += (c == "(") - (c == ")")
            cell.append(c)


def _arguments(args: str) -> list[str]:
    return [m[2] for m in _QUOTED.finditer(args) if m[2]]


def in_code(text: str) -> Iterator[str]:
    """Passwords that code hands over without a name beside them."""
    low = text.lower()
    for near in _near(text, low, _CALL_WORDS):
        for m in _CALL.finditer(near):
            args = _arguments(m.group("args") or m.group("pair") or "")
            callee = (m.group("f") or m.group("g")).lower()
            if callee in ("send_keys", "sendkeys", "type", "fill"):
                if _FIELD.search(near, max(0, m.start() - 60), m.start()):
                    yield from filter(dense, args[:1])
            elif callee in ("aes.new", "sign", "jwt.sign", "verify", "jwt.verify"):
                yield from (a for a in args[:1] if dense(a) or (callee == "aes.new" and len(a) in (16, 24, 32)))
            else:
                first = 2 if callee == "connect" and len(args) == 2 and args[1].islower() else 1
                yield from (
                    a
                    for a in args[first:4]
                    if (dense(a) or (callee == "login" and _HYPHENED.match(a))) and not a.startswith(("dbi:", "jdbc:"))
                )
    for near in _near(
        text,
        low,
        ("== '", '== "', "=='", '=="', "!= '", '!= "', "!='", '!="', "cmp(", "equals(", "digest(", "compare("),
    ):
        yield from filter(dense, (m.group("v") or m.group("x") or m.group("w") for m in _COMPARED.finditer(near)))
    for near in _near(text, low, ("|| '", '|| "', "||'", '||"', "?? '", '?? "', " or '", ' or "')):
        yield from (
            m.group("v")
            for m in _FALLBACK.finditer(near)
            if dense(m.group("v")) or (len(m.group("v")) >= 16 and " " not in m.group("v"))
        )
    for near in _near(text, low, ("' + '", '" + "', "'+'", '"+"', "' . '", '" . "')):
        for m in _JOINED.finditer(near):
            yield from (m[2] + m[4], *(p for p in (m[2], m[4]) if dense(p)))
    for near in _near(text, low, ("users", "logins", "accounts", "credentials", "creds", "passwords", "passwds")):
        for m in _USER_MAP.finditer(near):
            yield from filter(dense, _arguments(m.group("body")))
    if "<key>" in low:
        yield from (m.group("v") for m in _PLIST.finditer(text))
    if "insert" in low and "pass" in low:
        for m in _SQL_ROWS.finditer(text):
            columns = [c.strip(' "`[]\n\r\t').lower() for c in m.group("cols").split(",")]
            at = [
                i
                for i, c in enumerate(columns)
                if re.fullmatch(r"(?:\w{0,20}_)?(?:pass(?:word|wd)?|pwd|passphrase)", c)
            ]
            if at:
                for cells in _sql_rows(m.group("rows")):
                    for value in (cells[i].lstrip("N") for i in at if i < len(cells)):
                        if len(value) > 5 and value[0] == value[-1] == "'":
                            yield value[1:-1].replace("''", "'")


# --- vendor tokens ------------------------------------------------------------------------------------------------------
_W = r"0-9A-Za-z"
VENDOR_TOKENS = re.compile(
    r"(?<![0-9A-Za-z_])(?:"
    rf"key-[0-9a-f]{{32}}|SK[0-9a-f]{{32}}|[0-9a-f]{{32}}-us\d{{1,2}}|HRKU-[0-9A-Za-z-]{{30,}}|sq0(?:atp|csp|idp)-[{_W}_-]{{20,}}|EAAA[{_W}_-]{{50,}}"
    rf"|access_token\$(?:production|sandbox)\$[0-9a-z]{{12,}}\$[0-9a-f]{{20,}}|ntn_[{_W}]{{40,}}|secret_[{_W}]{{40,}}|pat[{_W}]{{14}}\.[0-9a-f]{{60,}}"
    rf"|figd_[{_W}_-]{{30,}}|glc_[{_W}+/=]{{40,}}|NR(?:AK|AA|JS|II|RA|IQ)-[{_W}_-]{{20,}}|[0-9a-f]{{36}}NRAL|sbp_[0-9a-f]{{40}}|sb_secret_[{_W}_-]{{20,}}"
    rf"|nf[pcu]_[{_W}]{{30,}}|sk\.eyJ[{_W}_-]{{20,}}\.[{_W}_-]{{10,}}|EAACEdEose0cBA[{_W}]{{20,}}|A{{20,}}[{_W}%]{{40,}}|ATBB[{_W}]{{28,}}|pplx-[{_W}]{{40,}}"
    rf"|r8_[{_W}]{{30,}}|xai-[{_W}]{{40,}}|xkeysib-[0-9a-f]{{40,}}-[{_W}]{{10,}}|fm[12]_[{_W}+/=]{{40,}}|CCIPAT_[{_W}_]{{30,}}|bk[u]a_[0-9a-f]{{30,}}"
    rf"|[{_W}]{{14}}\.atlasv1\.[{_W}_=-]{{40,}}|pul-[0-9a-f]{{40}}|AKCp[{_W}]{{50,}}|oy2[0-9a-z]{{43}}|CLOJARS_[0-9a-f]{{50,}}|ops_eyJ[{_W}+/=_-]{{40,}}"
    rf"|[{_W}_~.-]{{3}}\dQ~[{_W}_~.-]{{31,34}}|lsv2_(?:pt|sk)_[0-9a-f]{{20,}}_[0-9a-f]{{6,}}|pcsk_[{_W}_]{{40,}}|CFPAT-[{_W}_-]{{40,}}|dt0[cs]\d\d\.[A-Z0-9]{{20,}}\.[A-Z0-9]{{40,}}"
    rf"|LTAI[{_W}]{{16,}}|AKID[{_W}]{{28,}}|[MNO][{_W}_-]{{22,28}}\.[{_W}_-]{{6}}\.[{_W}_-]{{27,}}|1//0[{_W}_-]{{40,}}|vcp_[{_W}]{{40,}}|tfp_[{_W}_-]{{30,}}"
    rf"|tskey-[a-z]{{2,10}}-[{_W}]{{8,}}-[{_W}]{{20,}}|ABSK[{_W}+/=]{{60,}}|AQ\.Ab[{_W}_-]{{40,}}|00[A-Z][{_W}_-]{{38,40}}(?![{_W}])|b3BlbnNzaC1r[{_W}+/=]{{40,}}"
    rf"|\d/\d{{12,}}/\d{{12,}}:[0-9a-f]{{32}}|AKfycb[{_W}_-]{{40,}}"
    r")"
)
HASHES = re.compile(
    r"\$(?:2[abxy]|[156]|apr1|y|sha1)\$[^\s\"'`:]{16,}|\$argon2(?:id|i|d)\$[^\s\"'`]{20,}|pbkdf2_sha\d+\$\d+\$[^\s\"'`]{20,}|\{S?SHA(?:\d{3})?\}[0-9A-Za-z+/=]{20,}"
    r"|SCRAM-SHA-\d+\$\d+:[^\s\"'`]{40,}|(?<=:)[0-9a-f]{32}:[0-9a-f]{32}(?=:::)|(?<![\w*])\*[0-9A-F]{40}(?!\w)|(?<=:)md5[0-9a-f]{32}(?!\w)"
)
_KEY_FLAG = re.compile(  # `--secret-key X`, `aws configure set aws_secret_access_key X`, `proxy_set_header X-Api-Key X;`
    r"(?:--?(?:[a-z]{1,20}-){0,3}(?:secret|api|access|private|auth|account|encryption)[-_]?key|aws_secret_access_key|x-api-key|--(?:[a-z]{1,20}-)?(?:token|secret))"
    r"[ \t]+['\"]?((?=[^\s'\";]{0,60}\d)(?=[^\s'\";]{0,60}[A-Za-z])[0-9A-Za-z+/=_.-]{12,400})",
    re.I,
)
_ONE_ARGUMENT = re.compile(
    r"\b(?:TOTP|HOTP)\(\s*['\"]([A-Z2-7]{16,64})['\"]|\bfrom_?(?:phrase|mnemonic)\(\s*['\"]([a-z]+(?: [a-z]+){11,23})['\"]"
    r"|['\"]([a-z]{4} [a-z]{4} [a-z]{4} [a-z]{4})['\"]",  # the last: a Google app password
    re.I,
)
_SPACED = re.compile(  # Dockerfile: `ENV API_TOKEN 4c1f...`
    r"\b[A-Z][A-Z0-9_]{0,40}(?:TOKEN|SECRET|PASSWORD|API_KEY)[ \t]((?=[\w-]{0,60}\d)(?=[\w-]{0,60}[A-Za-z])[\w-]{12,200})"
    r"|\b(?i:snyk)\w{0,12}\W{1,4}([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b"
)
_KUBERNETES = re.compile(
    r"^(?P<m>[#/ \t]*)kind:[ \t]*[\"']?Secret\b[^\n]*\n(?:(?![#/ \t]*---)[^\n]*\n){0,40}?[#/ \t]*(?:data|stringData):[ \t]*\n(?P<data>(?:[#/]{0,2}[ \t]+[\w.-]+:[^\n]*(?:\n|\Z)){1,60})",
    re.M,
)
_KUBERNETES_VALUE = re.compile(
    r"^[#/ \t]+(?!(?:user(?:name)?|host|port|name|type|url|database|db):)[\w.-]+:[ \t]*[\"']?([^\s\"'|>][^\s\"']{7,2000})",
    re.M | re.I,
)


def _in_table(text: str) -> Iterator[str]:
    """The password column of a CSV file."""
    lines = text.splitlines()
    for i, head in enumerate(lines[:200]):
        names = [c.strip(" \"'#/").lower() for c in head.split(",")]
        at = [k for k, name in enumerate(names) if name in ("password", "passwd", "pwd", "pw", "pass", "secret")]
        if at and len(names) > 1 and all(len(n) < 40 and "=" not in n and "(" not in n and ":" not in n for n in names):
            for line in lines[i + 1 : i + 2000]:
                cells = [c.strip(" \"'") for c in line.split(",")]
                if len(cells) != len(names):
                    break
                yield from (cells[k] for k in at if len(cells[k]) >= 6 and cells[k].lower() not in ORDINARY)


def in_secret_file(name: str, text: str) -> Iterator[str]:
    """What a file that exists to hold a secret holds: `secrets/db_password`, `.pgpass`, a password file in the clear."""
    base = name.rsplit("/", 1)[-1].lower()
    lines = [line for line in text.splitlines() if line.strip() and line[0] != "#"]
    if base == ".pgpass":
        yield from (line.split(":", 4)[4].strip() for line in lines if line.count(":") >= 4)
    elif "htpasswd" in base:
        yield from (line.split(":", 1)[1].strip() for line in lines if ":" in line)
    elif len(lines) == 1 and re.search(r"(?:\A|/)\.?secrets?/|pass(?:word|wd)?|token|secret|api_?key", name, re.I):
        value = lines[0].strip()
        if 6 <= len(value) <= 500 and " " not in value and "=" not in value[:-2] and value.lower() not in ORDINARY:
            yield value


_LONG_WORD = re.compile(r"[^\s\"'`<>]{20,}")
_COOKIE = re.compile(
    r"\b(?:set-)?cookie[\"']?\s{0,3}[:=,]\s{0,3}[\"']?(?P<jar>[^\n\"']{8,4000})|\bcurl\b[^\n]{0,200}?\s(?:-b|--cookie)\s['\"](?P<b>[^\n'\"]{8,4000})",
    re.I,
)
_CRUMB = re.compile(r"[\w.%-]{1,60}=([^\s;,\"']{16,4000})")
_ANY_AUTH = re.compile(
    r"\bauthorization[\"']?\s{0,3}[:=]\s{0,3}[\"']?(?:[A-Za-z]{2,12}\s)?(?P<a>(?=[^\s\"']{0,80}\d)[0-9A-Za-z._~+/=-]{16,400})"
    r"|\b(?:x-vault-token|ocp-apim-subscription-key|dd-(?:api|application)-key|x-auth-(?:key|token)|private-token)[\"']?\s{0,3}[:=]\s{0,3}[\"']?(?P<b>[0-9A-Za-z._-]{16,200})"
    r"|(?-i:\bBearer)\s(?P<c>(?=[^\s\"']{0,60}[A-Z])(?=[^\s\"']{0,60}[a-z])[0-9A-Za-z._~+/=]{32,400})",
    re.I,
)
_LINKS = re.compile(
    r"(?:hooks\.zapier\.com/hooks/catch/\d+/|hook\.[\w.]{2,20}make\.com/|maker\.ifttt\.com/trigger/[\w-]{1,60}/with/key/|hc-ping\.com/|/open-apis/bot/v2/hook/"
    r"|discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/|infura\.io/v3/|alchemy\.com/v2/|sumologic\.com/receiver/v1/http/|/calendar/ical/[^/\s]{1,80}/private-"
    r"|/(?:web)?hooks?/|/services/[A-Z0-9]{4,12}/[A-Z0-9]{4,12}/|/password/reset/|/reset[-_]?password/|--(?:extra-)?index-url[= ]https?://[^/\s]{1,100}/)(?P<v>(?=[^\s\"'<>`)?#]{0,60}[0-9A-Z])[^\s\"'<>`)?#]{8,400})"
    r"|://(?P<t>(?![A-Za-z_]+\d{1,4}@)(?=[^\s/@:]{0,60}\d)(?=[^\s/@:]{0,60}[A-Za-z])[0-9A-Za-z_]{10,200})@|[?&](?:code|appid|k)=(?P<q>(?=[^\s&#\"'<>`)]{0,60}\d)[0-9A-Za-z_-]{24,200})",
    re.I,
)
_NAMED_KEY = re.compile(
    r"\b[A-Z0-9_]{0,40}(?:FERNET_?KEY|_SALT|SECRET_ID|PRIVATE_?LINES|WALLET_?KEY|LICEN[SC]E_?KEY|PSK)[\"']?\s{0,3}[:= ]\s{0,3}[\"']?(?P<v>(?=[^\s\"',;]{0,60}\d)[0-9A-Za-z+/=_-]{10,200})"
    r"|\b(?:wallet|private)\b[^\n]{0,30}\b(?P<x>0x[0-9a-f]{64})\b|\"kty\"[^}\n]{0,200}\"d\"\s{0,3}:\s{0,3}\"(?P<d>[0-9A-Za-z_-]{20,400})\"|<D>(?P<k>[0-9A-Za-z+/=]{40,1000})(?:</D>|\Z|\s)",
    re.I,
)


def by_shape(text: str) -> Iterator[str]:
    """Tokens, hashes, cookies and secret links whose own form gives them away."""
    low = text.lower()
    long = "\n".join(_LONG_WORD.findall(text))  # every shape here is one long word
    yield from (m.group(0) for m in VENDOR_TOKENS.finditer(long))
    yield from HASHES.findall(long)
    for m in _LINKS.finditer(long):
        value = m.group("v") or m.group("t") or m.group("q")
        # `/webhooks/webhook-events-and-payloads` is a page
        if any(
            len(p) >= 7 and any(map(str.isdigit, p)) and any(map(str.isalpha, p)) and not _REFERENCE.match(p)
            for p in value.split("/")
        ):
            yield value
    for near in _near(text, low, ("token ", "secret ", "password ", "api_key ", "snyk")):
        yield from (m[1] or m[2] for m in _SPACED.finditer(near))
    for near in _near(text, low, ("-key ", "_key ", "-token ", "-secret ")):
        yield from _KEY_FLAG.findall(near)
    for near in _near(text, low, ("totp(", "hotp(", "phrase(", "mnemonic(", "login(")):
        yield from (next(filter(None, m.groups())) for m in _ONE_ARGUMENT.finditer(near))
    for near in _near(text, low, ("license", "licence", "serial", "product key", "activation")):
        yield from (v for v in _PRODUCT_KEY.findall(near) if v.upper() == v)
    if "secret" in low and "data:" in low:
        for m in _KUBERNETES.finditer(text):
            yield from _KUBERNETES_VALUE.findall(m.group("data"))
    if "\npassword" in low or ",pass" in low or ",pw" in low or low.startswith("pass"):
        yield from _in_table(text)
    for near in _near(text, low, ("cookie", "curl")):
        for m in _COOKIE.finditer(near):
            yield from (v for v in _CRUMB.findall(m.group("jar") or m.group("b")) if any(map(str.isdigit, v)))
    for near in _near(
        text, low, ("authorization", "bearer ", "x-vault", "ocp-apim", "dd-api", "dd-app", "x-auth-", "private-token")
    ):
        yield from (next(v for v in m.groups() if v) for m in _ANY_AUTH.finditer(near))
    for near in _near(
        text,
        low,
        (
            "fernet",
            "_salt",
            "secret_id",
            "license_key",
            "licence_key",
            "licensekey",
            "psk",
            "wallet",
            "private",
            '"kty"',
            "<d>",
        ),
    ):
        yield from (next(v for v in m.groups() if v) for m in _NAMED_KEY.finditer(near))


# --- mainframe ----------------------------------------------------------------------------------------------------------
_PW_FIELD = r"[A-Z0-9@#$-]{0,30}(?:PASSWORD|PASSWD|PASWD|PSWD|PWRD|PASSWRD|PWD|PSW|PASSPHRASE)[A-Z0-9@#$-]{0,30}"
_NOT_A_FIELD = re.compile(
    r"(?:MSG|LEN|LENGTH|FLAG|FLG|SW|STAT|STATUS|RESULT|RC|ERR|ERROR|IND|TEXT|PROMPT|EXPIR[A-Z]{0,12}|COUNT|CNT|DATE|DAYS|ATTR|L|A|F)\d{0,6}\Z",
    re.I,
)
_FIGURATIVE = frozenset(
    [
        "SPACE",
        "SPACES",
        "ZERO",
        "ZEROS",
        "ZEROES",
        "LOW-VALUE",
        "LOW-VALUES",
        "HIGH-VALUE",
        "HIGH-VALUES",
        "QUOTE",
        "QUOTES",
        "FUNCTION",
        "ALL",
        "NULL",
        "NULLS",
    ]
)
_PW_COMPARED = re.compile(
    rf"\b(?P<n>{_PW_FIELD})\s+(?:IS\s+)?(?:NOT\s+)?(?:EQUALS?(?:\s+TO)?|=)\s+(?P<q>['\"])(?P<v>[^'\"\s]{{4,64}})(?P=q)",
    re.I,
)
_PW_EVALUATED = re.compile(rf"\bEVALUATE\s+(?P<n>{_PW_FIELD})\s(?P<body>[\s\S]{{0,2000}}?)(?:END-EVALUATE|\Z)", re.I)
_MOVED = re.compile(rf"\bMOVE\s+(?P<a>[A-Z][A-Z0-9-]{{0,30}})\s+TO\s+(?P<b>{_PW_FIELD})\b", re.I)
_USED = re.compile(r"\bCONNECT\b[^;.]{0,160}?\bUSING\s+:([A-Z][A-Z0-9_-]{0,30})", re.I)
_GROUP = re.compile(
    rf"^.{{0,7}}[ \t]*(?P<l>\d\d)[ \t]+(?P<n>{_PW_FIELD})[ \t]*\.[^\n]*\n(?P<body>(?:[^\n]*\n){{1,6}})", re.I | re.M
)
_FILLER = re.compile(
    r"^.{0,7}[ \t]*(?P<l>\d\d)[ \t]+FILLER\s[^'\"\n]{0,80}?VALUE\s+(?:IS\s+)?['\"](?P<v>[^'\"\n]{4,64})['\"]",
    re.I | re.M,
)
_CODE_ITEM = re.compile(
    r"(?<![A-Z0-9-])(?:[A-Z0-9-]{0,28}-)?(?:SIGNON|SIGN-ON|LOGON)-(?:CD|CODE|TX|TXT|KEY)\s[^'\".]{0,80}?\bVALUE\s+(?:IS\s+)?['\"]([^'\"\s]{4,64})['\"]"
    r"|(?<![A-Z0-9-])(?:[A-Z0-9-]{0,28}-)?(?:PIN|PIN-NO|PIN-CODE)\s[^'\".]{0,80}?\bVALUE\s+(?:IS\s+)?['\"]?(\d{6,12})\b"
    r"|(?<![A-Z0-9-])(?:[A-Z0-9-]{0,28}-)?(?:KEY|HEX-KEY|DES-KEY|AES-KEY)(?:-[A-Z0-9]+)?\s[^'\"]{0,160}?\bVALUE\s+(?:IS\s+)?X['\"]([0-9A-F]{16,128})['\"]",
    re.I,
)
_DECK = re.compile(
    r"['\"]user [^\s'\"]{1,64} (?P<z>[^\s'\"]{4,64})['\"]|\b(?:USERID|SNODEID|PNODEID)=\([^,()\s]{1,64},(?P<a>[^,()\s]{3,64})|^\.LOGON\s+[^\s,]{1,80},(?P<b>[^\s;,]{3,64})|^LOGON\s+[A-Z0-9@#$]{1,8}/(?P<k>[^\s/,;]{4,64})|\bCESN\b[^\n]{0,80}?\bPS=(?P<c>[A-Z0-9@#$]{3,64})"
    r"|\bSSIGNON\(KEY(?:MASKED|ENCRYPTED)\((?P<d>[0-9A-F]{8,64})|\bUSERID=[A-Z0-9_$#]{1,30}/(?P<e>[^\s@'\",/)]{4,64})"
    r"|\bPASS(?:WORD)?\(\s*[+-][ \t]*\n\s*(?P<f>[^\s)&]{3,64})|\b(?:PSW|PSWD|PASSWORD|PASSWD|PWD)=(?P<g>[A-Z][A-Z@#$]{4,7})(?=[,\s]|\Z)"
    r"|\b(?:RMTPWD|PASSWORD)\((?P<h>(?=[^()\s]{0,60}\d)[A-Z0-9@#$]{5,64})\)|\bVAR\(&(?:PWD|PASSWORD|PSW)\)[^\n]{0,80}?\bVALUE\('(?P<i>[^'\n]{4,64})'",
    re.I | re.M,
)
_FTP_HOST = re.compile(r"\bPGM=(?:FTP|EZAFTP\w*|SFTP)\b", re.I)
_FTP_COMMANDS = frozenset(
    [
        "ascii",
        "binary",
        "ebcdic",
        "quit",
        "close",
        "bye",
        "cd",
        "lcd",
        "get",
        "put",
        "mget",
        "mput",
        "site",
        "locsite",
        "open",
        "user",
        "pass",
        "dir",
        "ls",
        "type",
        "mode",
        "struct",
        "append",
        "delete",
        "rename",
        "prompt",
        "sendsite",
        "quote",
        "passive",
        "noop",
        "system",
        "stat",
        "status",
        "help",
        "mkdir",
        "rmdir",
        "pwd",
        "block",
        "compress",
        "stream",
        "record",
    ]
)


def on_the_mainframe(text: str) -> Iterator[str]:
    """Passwords that reach a password field by way of another field, a comparison, or a product's own logon statement."""
    up = text.upper()
    if any(
        w in up for w in ("USERID=", "'USER ", "SNODEID=", "PNODEID=", "LOGON", "CESN", "SSIGNON", "PASS", "PSW", "PWD")
    ):
        for m in _DECK.finditer(text):
            value = next(v for v in m.groups() if v)
            if value.lower() not in ORDINARY and value[0] not in "&:":
                yield value
    if "VALUE" in up:
        yield from (m[1] or m[2] or m[3] for m in _CODE_ITEM.finditer(text))
    if _FTP_HOST.search(text):
        rows = text.splitlines()
        for i, row in enumerate(rows):
            if re.match(r"//\S{0,20}\s{1,40}DD\s{1,40}(?:\*|DATA)", row, re.I):
                deck = [r[:72].strip() for r in rows[i + 1 : i + 8]]
                stop = next((k for k, r in enumerate(deck) if r.startswith(("//", "/*"))), len(deck))
                deck = [r for r in deck[:stop] if r and r[0] not in ";*"]
                if (
                    len(deck) >= 3
                    and " " not in deck[1]
                    and " " not in deck[2]
                    and not {deck[1].lower(), deck[2].lower()} & _FTP_COMMANDS
                ):
                    yield deck[2]  # the host, the user, the password
    if not any(w in up for w in ("PASS", "PASWD", "PSW", "PWD", "PWRD", "CONNECT")):
        return
    for m in _PW_COMPARED.finditer(text):
        if not _NOT_A_FIELD.search(m.group("n").rsplit("-", 1)[-1]):
            yield m.group("v")
    for m in _PW_EVALUATED.finditer(text):
        if not _NOT_A_FIELD.search(m.group("n").rsplit("-", 1)[-1]):
            yield from re.findall(r"\bWHEN\s+['\"]([^'\"\s]{4,64})['\"]", m.group("body"), re.I)
    fields = {
        m.group("a").upper() for m in _MOVED.finditer(text) if not _NOT_A_FIELD.search(m.group("b").rsplit("-", 1)[-1])
    }
    fields |= {m[1].upper() for m in _USED.finditer(text)}
    for m in re.finditer(rf"\b({_PW_FIELD})\s*=\s*([A-Z][A-Z0-9]*-[A-Z0-9-]{{1,28}})\b", text, re.I):
        if not _NOT_A_FIELD.search(m[1].rsplit("-", 1)[-1]):
            fields.add(m[2].upper())
    for name in itertools.islice(sorted(fields - _FIGURATIVE), 40):
        word = re.escape(name)
        for m in re.finditer(
            rf"\b\d\d?\s+{word}\s[^'\".]{{0,120}}?\bVALUE\s+(?:IS\s+)?['\"]([^'\"\s]{{4,64}})['\"]|\bMOVE\s+['\"]([^'\"\s]{{4,64}})['\"]\s+TO\s+{word}\b",
            text,
            re.I,
        ):
            yield m[1] or m[2]
    for group in _GROUP.finditer(text):
        for m in _FILLER.finditer(group.group("body")):
            if int(m.group("l")) > int(group.group("l")):
                yield m.group("v")
