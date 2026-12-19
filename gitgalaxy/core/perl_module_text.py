"""The code a Perl file runs outside every sub (#10708).

A call at file level (`helper();`, `helper 1, 2;`, `Helper->help;`, `my $f = sub { helper() };`) belongs to the
file's `<module>` unit. What follows a line holding only `__END__` or `__DATA__` is data, never code (the
interpreter stops reading there), so it is blanked and no call is read out of it (C8: a call dropped is better than
one given a wrong caller). Newlines are kept.
"""

from __future__ import annotations

import re

PERL_MODULE_LANGS = ("perl",)

_NON_NEWLINE = re.compile(r"[^\n]")
_DATA_SECTION = re.compile(r"^[ \t]{0,8}__(?:END|DATA)__[ \t]{0,8}\r?$", re.MULTILINE)


def module_text(text: str) -> str:
    """`text` with everything from the first `__END__` / `__DATA__` line to the end blanked."""
    m = _DATA_SECTION.search(text)
    if m is None:
        return text
    return text[: m.start()] + _NON_NEWLINE.sub(" ", text[m.start() :])
