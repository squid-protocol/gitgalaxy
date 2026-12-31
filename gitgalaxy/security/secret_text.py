"""Keep secrets out of what a scan writes (#12620, #12621).

A scan copies some source text into its reports: a function's comment, a TODO line, the text a security rule matched, a
dependency's address. `redact_secrets` replaces the secret in such text and leaves the rest readable. It reads the same
patterns the checks report with, so whatever fails a build is also what gets replaced.
"""

import functools
import re
from collections.abc import Iterable, Iterator

REDACTED = "[REDACTED]"

# Secret kinds SecurityLens has no signature for (#7179). Kept out of its signatures, because those feed the engine's
# scoring and golden masters. Each opens with a literal and has bounded runs, so none can backtrack.
EXTRA_SECRETS = (
    re.compile(r"aws_secret_access_key['\"]?\s{0,4}[:=]\s{0,4}['\"]?[A-Za-z0-9/+]{40}\b", re.I),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,2000}\.eyJ[A-Za-z0-9_-]{8,4000}\.[A-Za-z0-9_-]{8,2000}"),
)

# No secret pattern can match text without one of these: a long run of key characters, a key block, or a COBOL VALUE.
_WORTH_READING = re.compile(r"[A-Za-z0-9_+/=!@#$%^&*~-]{16}|-----BEGIN|\bVALUE\b|://", re.I)
_KEY_HEADER = re.compile(r"-----BEGIN [A-Z0-9 ]{0,30}PRIVATE KEY(?: BLOCK)?-----")
_KEY_FOOTER = re.compile(r"-----END [A-Z0-9 ]{0,30}-----")
# One line of a key's body, whatever comment or string marks stand around it. A line of prose has a blank inside.
_KEY_LINE = re.compile(r"(?:Proc-Type|DEK-Info|Version|Comment|Hash):[^\n]*|(?:\\[nrt]|[A-Za-z0-9+/=])*")
_KEY_MARKS = " \t\r\n\f\v#*/;!>|\"'+,-\\)"
# The last quoted value of a match, such as `PASSWORD = "..."`: the name in front of it is not a secret.
_QUOTED_VALUE = re.compile(r"([\"'])[^\"']+\1\Z")
# `scheme://user:password@host`. The password runs to the last `@` before a blank: one that was not escaped may hold `@`,
# `/`, `#` or `?`. A user name holds none of them, so the `@` of `https://host/x@1.2` or `?to=a@b.c` is no login.
_LOGIN = re.compile(
    r"\b(?P<scheme>[a-z][a-z0-9+.-]{0,20})://(?!\[)(?P<user>[^\s:/@\"'<>?#,`]{0,4000})"
    r"(?::(?P<password>(?:(?!://)(?:\\[^\s]|[^\s\"<>`'\\])|'(?=\w)){1,4000}))?@(?=[\w\[$%{-])(?!sha\d+:)",
    re.I,
)
_WORDS = re.compile(
    r"\A(?:[A-Za-z]{1,40}|\d{1,40})(?:[-_.](?:[A-Za-z]{1,40}|\d{1,40})){1,20}\Z"
)  # `azure-devops-2026`: a name, not a token
_PORT = re.compile(r"\d{1,5}(?:[/,?#&;]|\Z)")
# A placeholder is not a password: `${TOKEN}`, `$TOKEN`, `{{ token }}`, `{token}`, `%TOKEN%`, `****`. Only the whole
# shape counts, since a password may start with any of these signs (`%40...` is an escaped `@`).
_PLACEHOLDER = re.compile(
    r"\$\{[^{}]*\}|\$[A-Za-z_]\w*|\{\{[^{}]*\}\}|\{[A-Za-z_]\w*\}|%[A-Za-z_]\w*%|\$\([^()]*\)|[*xX.]+"
)


@functools.lru_cache(maxsize=1)
def secret_patterns() -> tuple[re.Pattern[str], ...]:
    from gitgalaxy.security.security_lens import SecurityLens  # it builds its table when created; only pay once

    return (SecurityLens().THREAT_SIGNATURES["hardcoded_secrets"], *EXTRA_SECRETS)


def _hide_value(match: re.Match[str]) -> str:
    text = match.group(0)
    hidden = _QUOTED_VALUE.sub(lambda q: f"{q.group(1)}{REDACTED}{q.group(1)}", text)
    return hidden if hidden != text else REDACTED


def key_spans(text: str) -> list[tuple[int, int]]:
    """Where each private key stands. A comment may be cut before the footer: then the block ends where prose begins."""
    spans: list[tuple[int, int]] = []
    for header in _KEY_HEADER.finditer(text):
        if spans and header.start() < spans[-1][1]:
            continue
        end = header.end()
        footer = _KEY_FOOTER.search(text, end, end + 20000)
        if footer:
            end = footer.end()
        else:
            while end < len(text):
                stop = text.find("\n", end + 1)
                stop = len(text) if stop < 0 else stop
                if not _KEY_LINE.fullmatch(text[end:stop].strip(_KEY_MARKS)):
                    break
                end = stop
        spans.append((header.start(), end))
    return spans


def url_logins(text: str) -> Iterator[tuple[re.Match[str], str]]:
    """Each address that carries a secret, with the secret. A bare user name (`ssh://git@host`) or a variable is none."""
    if "://" not in text:
        return
    for match in _LOGIN.finditer(text):
        user, password = match.group("user"), match.group("password")
        if password is None:
            kinds = (str.isdigit, str.isupper, str.islower)
            dense = sum(any(map(kind, user)) for kind in kinds) >= (3 if len(user) < 16 else 2)
            if (
                len(user) >= 12
                and dense
                and any(map(str.isdigit, user))
                and not _PLACEHOLDER.fullmatch(user)
                and not _WORDS.fullmatch(user)
            ):
                yield match, user  # a token in the user's place
            continue
        if _PORT.match(password):
            continue
        if password == "x-oauth-basic":  # noqa: S105 -- GitHub's fixed filler: the token is in front of it
            password = user
        if password and not _PLACEHOLDER.fullmatch(password):
            yield match, password


def redact_url_credentials(text: str) -> str:
    """`https://user:password@host/x` -> `https://[REDACTED]@host/x`."""
    for match, _ in reversed(list(url_logins(text))):
        text = f"{text[: match.start('user')]}{REDACTED}{text[match.end() - 1 :]}"
    return text


def redact_secrets(text: str) -> str:
    """`text` with every secret the checks recognize replaced, and everything else as it was."""
    if not text or not _WORTH_READING.search(text):
        return text
    for start, end in reversed(key_spans(text)):
        text = text[:start] + REDACTED + text[end:]
    for pattern in secret_patterns():
        text = pattern.sub(_hide_value, text)
    return redact_url_credentials(text)


def has_url_password(values: Iterable[str]) -> bool:
    """Whether any address carries a written-out password. A user name alone or a variable is no leak."""
    return any(match.group("password") is not None for value in values for match, _ in url_logins(value))
