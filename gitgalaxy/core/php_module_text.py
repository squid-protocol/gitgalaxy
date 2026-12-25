"""The code a PHP file runs outside every function (#10708).

A statement at file level (`helper();`, `$x = helper(\\n 1\\n);`) belongs to the file's `<module>` unit. The detector
hands the text left after the sliced units are blanked to `module_text`, which blanks what is not PHP code either
(C8: a call dropped is better than one given a wrong caller). Newlines are kept, so a call whose arguments run on
later lines is still one statement:

* text outside `<?php` ... `?>` (inline HTML, the `<?php` tag itself, `<?=` bodies stay code);
* `namespace X;` and `use X\\Y;` heads, which hold no call;
* a function head with no body the slicer took: an interface or abstract method (`public function size(): int;`);
* an attribute (`#[Route('/a')]`): its arguments are values.

Every pattern is a single bounded class run.
"""

from __future__ import annotations

import re

PHP_MODULE_LANGS = ("php",)

_NON_NEWLINE = re.compile(r"[^\n]")
_OPEN = re.compile(r"<\?(?:php\b|=)", re.IGNORECASE)
_CLOSE = re.compile(r"\?>")
_NAME = r"[A-Za-z_\x80-\uffff][A-Za-z0-9_\x80-\uffff\\]{0,255}"
_HEAD = re.compile(r"\b(?:namespace|use)[ \t]{1,8}[^;{()]{0,400};")
_ATTRIBUTE = re.compile(r"#\[[^\]\n]{0,400}\]")
_BODILESS = re.compile(
    r"\bfunction[ \t\r\n]{1,16}&?[ \t]*"
    + _NAME
    + r"[ \t\r\n]{0,16}\([^;{}]{0,600}\)[ \t\r\n]{0,16}(?::[^;{}]{0,200})?;"
)


def _blank(m: re.Match[str]) -> str:
    return _NON_NEWLINE.sub(" ", m.group(0))


def module_text(text: str) -> str:
    """`text` with everything that is not a file-level PHP statement blanked."""
    out: list[str] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = _OPEN.search(text, pos)
        if m is None:
            out.append(_NON_NEWLINE.sub(" ", text[pos:]))
            break
        out.append(_NON_NEWLINE.sub(" ", text[pos : m.end()]))
        c = _CLOSE.search(text, m.end())
        end = c.start() if c is not None else n
        out.append(text[m.end() : end])
        if c is None:
            break
        out.append(_NON_NEWLINE.sub(" ", text[end : c.end()]))
        pos = c.end()
    joined = "".join(out)
    for pattern in (_HEAD, _ATTRIBUTE, _BODILESS):
        joined = pattern.sub(_blank, joined)
    return joined
