"""Keep secrets out of what a scan writes (#12620, #12621).

A scan copies some source text into its reports: a function's comment, a TODO line, the text a security rule matched, a
dependency's address. `redact_secrets` replaces the secret in such text and leaves the rest readable. It reads the same
patterns the checks report with, so whatever fails a build is also what gets replaced.
"""

import functools
import re
from collections.abc import Iterable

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
# A key block's body follows its header line, and a comment may be cut before the footer.
_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,30}-----|\Z)", re.S)
# The last quoted value of a match, such as `PASSWORD = "..."`: the name in front of it is not a secret.
_QUOTED_VALUE = re.compile(r"([\"'])[^\"']+\1\Z")
# What stands between `//` and `@` in an address. Up to the last `@`: a password may hold one that was not escaped.
_USERINFO = re.compile(r"(?P<scheme>\b[a-z][a-z0-9+.-]{0,20})://(?P<info>[^\s/\"'<>]{1,300})@", re.I)
# A placeholder is not a password: `${TOKEN}`, `$TOKEN`, `{{ token }}`, `{token}`, `%TOKEN%`, `****`. Only the whole
# shape counts, since a password may start with any of these signs (`%40...` is an escaped `@`).
_PLACEHOLDER = re.compile(r"\$\{[^{}]*\}|\$[A-Za-z_]\w*|\{\{[^{}]*\}\}|\{[A-Za-z_]\w*\}|%[A-Za-z_]\w*%|[*xX.]+")


@functools.lru_cache(maxsize=1)
def _patterns() -> tuple[re.Pattern[str], ...]:
    from gitgalaxy.security.security_lens import SecurityLens  # it builds its table when created; only pay once

    return (SecurityLens().THREAT_SIGNATURES["hardcoded_secrets"], *EXTRA_SECRETS)


def _hide_value(match: re.Match[str]) -> str:
    text = match.group(0)
    hidden = _QUOTED_VALUE.sub(lambda q: f"{q.group(1)}{REDACTED}{q.group(1)}", text)
    return hidden if hidden != text else REDACTED


def redact_url_credentials(text: str) -> str:
    """`https://user:password@host/x` -> `https://[REDACTED]@host/x`. A bare user name, as in `ssh://git@host`, stays."""

    def hide(match: re.Match[str]) -> str:
        web = match["scheme"].lower().rsplit("+", 1)[-1] in ("http", "https")
        if ":" not in match["info"] and not web:
            return match.group(0)
        return f"{match['scheme']}://{REDACTED}@"

    return _USERINFO.sub(hide, text) if "://" in text else text


def redact_secrets(text: str) -> str:
    """`text` with every secret the checks recognize replaced, and everything else as it was."""
    if not text or not _WORTH_READING.search(text):
        return text
    text = _KEY_BLOCK.sub(REDACTED, text)
    for pattern in _patterns():
        text = pattern.sub(_hide_value, text)
    return redact_url_credentials(text)


def has_url_password(values: Iterable[str]) -> bool:
    """Whether any address carries a written-out password. A user name alone or a variable is no leak."""
    for value in values:
        for match in _USERINFO.finditer(value):
            user, _, password = match["info"].partition(":")
            if password == "x-oauth-basic":  # noqa: S105 -- GitHub's fixed filler: the token is in front of it
                password = user
            if password and not _PLACEHOLDER.fullmatch(password):
                return True
    return False
