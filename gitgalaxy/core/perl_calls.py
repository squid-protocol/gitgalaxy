"""Perl calls that carry no `->`, `&`, parentheses or argument list (#11127).

`CALLS_OUT_PERL` reads a call from the text beside the name. Three shapes need more than that:

- a bare name (`helper;`, `my $x = helper;`) is a call only when the file knows the sub where the name is written:
  declared above (`sub helper`), or imported by a `use Module qw(helper)` list. Perl reads any other bareword as a
  string, or refuses it under `strict subs`;
- `sort NAME @list` names its comparator sub;
- `new Helper` is the indirect-object spelling of `Helper->new`.

Every function reads shielded text (strings, comments and quote-like literals blanked).
"""

from __future__ import annotations

import re
from collections.abc import Iterator

_NAME = r"[A-Za-z_]\w{0,80}"
_QUALIFIED = r"[A-Za-z_][\w:]{0,100}"  # `My::Order::by_name`
_SUB = re.compile(rf"(?<![$@%&>:\w-])sub[ \t]{{1,20}}({_NAME})(?![\w:])")
# read from the unshielded file: the shield blanks a `qw` list
_IMPORTS = re.compile(
    rf"^[ \t]{{0,40}}use[ \t]{{1,20}}{_QUALIFIED}[ \t]{{1,20}}qw[ \t]{{0,8}}[(\[{{/]([^)\]}}/]{{0,2000}})", re.M
)
_WORD = re.compile(rf"(?<![$@%&\w:'-])({_NAME})(?![\w:'])")
# `sort by_name @list`; a built-in in that place (`sort keys %h`, `sort map {..} @l`) is the list, not a comparator
_SORT = re.compile(
    rf"(?<![$@%&>:\w-])sort[ \t]{{1,20}}(?!(?:keys|values|map|grep|reverse|split|sort)(?![\w:]))"
    rf"({_QUALIFIED})(?=[ \t]{{1,20}}(?:@|(?:keys|values|map|grep)(?!\w)))"
)
_INDIRECT_CLASS = re.compile(rf"[ \t]{{1,20}}({_QUALIFIED})(?![\w:])")

_VALUE_AFTER_WORD = re.compile(
    r"(?<![$@%&>:\w-])(?:return|print|and|or|not|xor|if|unless|while|until|lt|gt|le|ge|eq|ne|cmp|x)\Z"
)
_ENDS_VALUE = re.compile(
    r"[;)}\],?+.*/<>]|-(?!>)|\|\||&&|==|!=|:(?!:)|(?:or|and|xor|if|unless|while|until|for|foreach|x|eq|ne|lt|gt|le|ge|cmp)(?!\w)"
)
# `{name}` after one of these is a hash subscript or a dereference, after `sub` / `do` / `eval` / `else` a block
_SUBSCRIPT_BEFORE_BRACE = re.compile(r"(?:[$@%&>\]}]|(?<!\w)(?!(?:sub|do|eval|else)\Z)\w{1,80})\Z")
_WINDOW = 200


def known_subs(shielded: str, raw: str) -> dict[str, int]:
    """Each sub the file can call by a bare name -> the line it is known from (0 for an imported name)."""
    known: dict[str, int] = {}
    for m in _SUB.finditer(shielded):
        known.setdefault(m.group(1), shielded.count("\n", 0, m.start()) + 1)
    for m in _IMPORTS.finditer(raw):
        for word in m.group(1).split():
            if word.isidentifier():
                known[word] = 0
    return known


def _is_bare_call(text: str, start: int, end: int) -> bool:
    before = text[max(0, start - _WINDOW) : start].rstrip()
    after = text[end : end + _WINDOW].lstrip()
    if after and not _ENDS_VALUE.match(after):
        return False
    # a `:` after the name ends a ternary's first branch, else it makes the name a statement label
    if after.startswith(":") and not before.endswith(("?", ":")):
        return False
    if not before:
        return True
    if before.endswith(("->", "::")):
        return False
    if before[-1] == "{" and after.startswith("}") and _SUBSCRIPT_BEFORE_BRACE.search(before[:-1].rstrip()):
        return False
    return before[-1] in ";{}(,=!?:+.*/<>|&~^-[" or bool(_VALUE_AFTER_WORD.search(before))


def unwritten_calls(text: str, known: dict[str, int], first_line: int | None) -> Iterator[tuple[str, str]]:
    """(callee, qualifier) for the bare-name and `sort NAME` calls in a unit's shielded `text`.

    `first_line` is the unit's line in the file, so a name declared below its use stays a bareword; None when the
    text's lines are not the file's (the `<module>` unit, a rescan), which takes every known name.
    """
    line, at = 0, 0
    for m in _WORD.finditer(text):
        name = m.group(1)
        if name not in known or not _is_bare_call(text, m.start(), m.end()):
            continue
        line, at = line + text.count("\n", at, m.start()), m.start()
        if first_line is None or known[name] <= first_line + line:
            yield name, ""
    for m in _SORT.finditer(text):
        package, _, name = m.group(1).rpartition("::")
        yield name, package.replace("::", ".")


def indirect_class(text: str, end: int) -> str:
    """The class of `new CLASS`, where `end` is just past `new`, as `CLASS->new` records it; "" otherwise."""
    m = _INDIRECT_CLASS.match(text, end)
    return m.group(1).replace("::", ".") if m else ""
