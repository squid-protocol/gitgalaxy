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
_GAP = r"[ \t]{1,20}"
_SIGILS = r"$@%&"
# a word before the keyword means it is a variable, a method or part of a longer name
_NOT_AFTER_SIGIL = rf"(?<![{_SIGILS}>:\w-])"
_SUB = re.compile(rf"{_NOT_AFTER_SIGIL}sub{_GAP}({_NAME})(?![\w:])")

# `use Module LIST;` and `Module->import(LIST);`, read from the unshielded file: the shield blanks a `qw` list
# the head of each statement; `_statement_rest` reads on to its `;`
_USE = re.compile(rf"^[ \t]{{0,40}}use{_GAP}({_QUALIFIED})(?![\w:])", re.M)
_IMPORT_CALL = re.compile(rf"^[ \t]{{0,40}}({_QUALIFIED})->import(?!\w)", re.M)
_VERSION = re.compile(r"v?\d[\d._]{0,20}")
_QW_BODIES = (
    r"\(([^()]{0,2000})\)",
    r"\[([^\[\]]{0,2000})\]",
    r"\{([^{}]{0,2000})\}",
    r"<([^<>]{0,2000})>",
    r"/([^/]{0,2000})/",
)
_QW_LIST = rf"(?<!\w)qw\s{{0,8}}(?:{'|'.join(_QW_BODIES)})"
_SINGLE_QUOTED = r"'([^'\n]{0,100})'"
_DOUBLE_QUOTED = r'"([^"\n]{0,100})"'
_LIST_ITEM = re.compile("|".join((_QW_LIST, _SINGLE_QUOTED, _DOUBLE_QUOTED)))
_BETWEEN_ITEMS = re.compile(r"[\s,()]*")
# the names a module exports unasked (`@EXPORT`, never `@EXPORT_OK`)
_EXPORTS = re.compile(r"^[ \t]{0,40}(?:our[ \t]{1,20}|push[ \t(]{1,20})?@EXPORT(?!\w)[ \t]{0,20}[=,]", re.M)

# a name standing alone: no sigil before it, no `::` or quote beside it
_WORD = re.compile(rf"(?<![{_SIGILS}\w:'-])({_NAME})(?![\w:'])")

# `sort by_name @list`; a built-in in that place (`sort keys %h`, `sort map {..} @l`) is the list, not a comparator
_LIST_BUILTINS = "keys|values|map|grep"
_NOT_A_COMPARATOR = rf"(?!(?:{_LIST_BUILTINS}|reverse|split|sort)(?![\w:]))"
_THEN_A_LIST = rf"(?={_GAP}(?:@|(?:{_LIST_BUILTINS})(?!\w)))"
_SORT = re.compile(rf"{_NOT_AFTER_SIGIL}sort{_GAP}{_NOT_A_COMPARATOR}({_QUALIFIED}){_THEN_A_LIST}")
_INDIRECT_CLASS = re.compile(rf"{_GAP}({_QUALIFIED})(?![\w:])")

# what may stand before a bare call that ends in a word
_WORD_OPERATORS = (
    "return", "print", "and", "or", "not", "xor", "if", "unless", "while", "until",
    "lt", "gt", "le", "ge", "eq", "ne", "cmp", "x",
)  # fmt: skip
_VALUE_AFTER_WORD = re.compile(rf"{_NOT_AFTER_SIGIL}(?:{'|'.join(_WORD_OPERATORS)})\Z")

# what may follow one: punctuation that closes or continues a value, or a word operator
_PUNCTUATION = (r"[;)}\],?+.*/<>]", r"-(?!>)", r"\|\|", "&&", "==", "!=", r":(?!:)")
_TRAILING = (
    "or", "and", "xor", "if", "unless", "while", "until", "for", "foreach",
    "x", "eq", "ne", "lt", "gt", "le", "ge", "cmp",
)  # fmt: skip
_ENDS_VALUE = re.compile("|".join(_PUNCTUATION) + rf"|(?:{'|'.join(_TRAILING)})(?!\w)")

# `{name}` after one of these is a hash subscript or a dereference, after `sub` / `do` / `eval` / `else` a block
_BLOCK_WORDS = "sub|do|eval|else"
_DEREFERENCED = rf"[{_SIGILS}>\]}}]"
_SUBSCRIPT_BEFORE_BRACE = re.compile(rf"(?:{_DEREFERENCED}|(?<!\w)(?!(?:{_BLOCK_WORDS})\Z)\w{{1,80}})\Z")
_WINDOW = 200


def known_subs(shielded: str, raw: str) -> dict[str, int]:
    """Each sub the file can call by a bare name -> the line it is known from (0 for an imported name)."""
    known: dict[str, int] = {}
    for m in _SUB.finditer(shielded):
        known.setdefault(m.group(1), shielded.count("\n", 0, m.start()) + 1)
    for _module, names in _imports(raw):
        known.update(dict.fromkeys(names or (), 0))
    return known


def _listed(text: str) -> list[str] | None:
    """The names of a literal list (`qw(a b)`, `'a', "b"`), or None when `text` holds anything else."""
    if not _BETWEEN_ITEMS.fullmatch(_LIST_ITEM.sub(" ", text)):
        return None
    words = (w for m in _LIST_ITEM.finditer(text) for w in next(g for g in m.groups() if g is not None).split())
    return [w for w in words if w.isidentifier()]


def _statement_rest(code: str, start: int) -> str | None:
    """The text from `start` to the `;` ending the statement, or None when none is near."""
    end = code.find(";", start, start + 2000)
    return None if end < 0 else code[start:end].strip()


def _imports(code: str) -> Iterator[tuple[str, list[str] | None]]:
    """(module, the names it is asked for); None asks for the default exports. `use M ()` asks for nothing."""
    for pattern, is_call in ((_USE, False), (_IMPORT_CALL, True)):
        for m in pattern.finditer(code):
            text = _statement_rest(code, m.end())
            # a pragma (`use lib 'lib';`) takes settings, not sub names: only its `qw` list is read
            if text is None or (text and m.group(1).islower() and "qw" not in text):
                continue
            version = None if is_call else _VERSION.match(text)
            if version:
                text = text[version.end() :].strip()
            if not text or (is_call and text == "()"):
                yield m.group(1), None
            else:
                yield m.group(1), _listed(text) or []


def import_bindings(code: str) -> tuple[dict[str, str], set[str], set[str]]:
    """({imported name: module}, modules whose default exports are taken, names this file exports by default).

    A name asked of two modules is dropped: the call cannot say which one it means.
    """
    named: dict[str, str] = {}
    clash: set[str] = set()
    defaults: set[str] = set()
    for module, names in _imports(code):
        if names is None:
            defaults.add(module)
            continue
        for name in names:
            if named.setdefault(name, module) != module:
                clash.add(name)
    exported = {n for m in _EXPORTS.finditer(code) for n in _listed(_statement_rest(code, m.end()) or "") or ()}
    return {n: mod for n, mod in named.items() if n not in clash}, defaults, exported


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


# `->SUPER::` written before a method name; `SUPER::name(...)` without the arrow is a plain function call
_SUPER_ARROW = re.compile(r"->[ \t\r\n]{0,40}SUPER[ \t]{0,8}::[ \t]{0,8}\Z")


def super_call(code: str, name_start: int) -> bool:
    """#11127: is the name at `name_start` a `->SUPER::name` method call, answered by a parent class?"""
    return bool(_SUPER_ARROW.search(code[max(0, name_start - 120) : name_start]))


# read from the unshielded package body: the shield blanks a quoted name and a `qw` list
_NEXT_PACKAGE = re.compile(r"(?m)^[ \t]{0,80}package[ \t]{1,20}[A-Za-z_]")
_PARENTS = re.compile(
    r"(?m)(?:^|[;{])[ \t]{0,80}(?:"
    r"use[ \t]{1,20}(?:parent|base|Mojo::Base)(?![\w:])"
    r"|extends(?![\w:])(?![ \t]{0,20}=>)"
    rf"|(?:our[ \t]{{1,20}})?@(?:{_QUALIFIED}::)?ISA[ \t]{{0,20}}="
    rf"|push[ \t]{{0,20}}\(?[ \t]{{0,20}}@(?:{_QUALIFIED}::)?ISA[ \t]{{0,20}},"
    r")(?P<args>[^;]{0,600})"
)
_QW = re.compile(r"qw[ \t\r\n]{0,8}[(\[{<|/!]([^)\]}>|/!]{0,600})")
# a quoted class name; `-norequire`, a version number and a `=> { ... }` option are none
_QUOTED_CLASS = re.compile(r"""(['"])([A-Za-z_][\w:]{0,100})\1(?![ \t]{0,20}=>[ \t]{0,20}[^{'" \t])""")


def class_parents(body: str) -> list[str]:
    """#11127: the parents one package body declares, in the order Perl searches them (`use parent` / `use base`,
    `@ISA`, Moose / Moo `extends`, `use Mojo::Base`). `body` starts at the package header; a later header ends it."""
    first = body.find("\n") + 1
    following = _NEXT_PACKAGE.search(body, first) if first else None
    if following:
        body = body[: following.start()]
    parents: list[str] = []
    for m in _PARENTS.finditer(body):
        args = m.group("args")
        words = [w for found in _QW.findall(args) for w in found.split()]
        words += [name for _, name in _QUOTED_CLASS.findall(_QW.sub(" ", args))]
        parents.extend(w for w in words if re.fullmatch(_QUALIFIED, w) and w not in parents)
    return parents
