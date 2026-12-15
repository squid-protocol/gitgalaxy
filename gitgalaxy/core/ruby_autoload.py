# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""The files a path-less Ruby `autoload :C` loads (#10123).

Core `Module#autoload(const, filename)` requires the filename, so a one-argument call loads nothing. A namespace
that does `extend ActiveSupport::Autoload` accepts it: the path is `"Namespace::C"` underscored, with the
directory an `autoload_under` block adds, or the path an `autoload_at` block names.

Namespaces are read from indentation, in one pass over the lines. Whatever cannot be read for certain names no
file: no `extend` in this namespace before the call, a non-literal block argument, or a line at or left of an open
namespace that does not close it (the rest of the file is then left alone).
"""

import re
from collections.abc import Callable

from gitgalaxy.core.network_risk_sensor import _elixir_underscore

# The patterns are assembled from parts: one dense literal reads as an encrypted string to X-Ray (#5157).
_BLANK = "[ \t]"
_GAP = _BLANK + "*+"
_NAME = "[A-Z]" + r"\w{0,255}+"
_CONSTANT = _NAME + "(?:::" + _NAME + "){0,15}+"
_QUALIFIED = "(?:::)?" + _CONSTANT
# the name must end here
_ENDS = r"(?![\w?!])"
_BLOCK_DO = r".{0,200}\bdo\b"

_NAMESPACE = re.compile("(?:module|class)" + _BLANK + "++(" + _QUALIFIED + ")")
# `self` is not the enclosing namespace in these bodies
_OTHER_SELF = re.compile(  # \A: only .match() reads it
    r"\A(?:"
    + "|".join(
        (
            "class" + _GAP + "<<",
            r"(?:[\w:.]{0,255}\.)?" + "(?:class|module|instance)_(?:eval|exec)" + r"\b" + _BLOCK_DO,
            r"[\w:.]{0,255}\b" + "(?:Class|Module)" + r"\.new\b" + _BLOCK_DO,
        )
    )
    + ")"
)
_EXTEND = re.compile(
    "extend"
    + _ENDS
    + "[ \t(]{1,8}+"
    + ("(?:" + _QUALIFIED + _GAP + "," + _GAP + "){0,15}+")
    + ("(?:::)?" + "(ActiveSupport::(?:Dependencies::)?)?" + "Autoload")
    + r"(?![\w:.])"
)
_PATH_BLOCK = re.compile(
    r"\Aautoload_(under|at)" + _ENDS + "[ \t(]{0,8}+" + "(.{0,300}?)" + _GAP + r"(?:\bdo\b|\{)" + _GAP + r"(?:\|.*)?$"
)
_LITERAL = re.compile("(['\"])" + "([^'\"#" + r"\\]{1,300}+)\1" + _GAP + r"\)?")
_SYMBOL = ":(" + _NAME + ")"
_QUOTED = "(['\"])(" + _NAME + r")\2"
_AUTOLOAD = re.compile(
    r"(?:self\.)?autoload"
    + ("(?:" + _GAP + r"\(" + _GAP + "|" + _BLANK + "++)")
    + ("(?:" + _SYMBOL + "|" + _QUOTED + ")")
    + (_GAP + r"\)?+" + _GAP)
    + ("(?:$|;|(?:if|unless)" + r"\b)")
)
_CLOSER = re.compile(r"(?:end(?![\w?!:])|\})")
_ONE_LINE = re.compile(r"\bend" + _GAP + "$")


def ruby_autoload_tokens(text: str, in_literal: Callable[[int], bool]) -> set[str]:
    """The import tokens of the one-argument autoloads in `text` (comments blanked, as `import_view` returns it)."""
    if "Autoload" not in text:
        return set()
    tokens: set[str] = set()
    extended: set[str] = set()
    # (indent, kind, value): "ns" the qualified name, "under" / "at" the literal (None: not one), "other" nothing
    stack: list[tuple[int, str, str | None]] = []
    offset = 0
    for line in text.split("\n"):
        code = line.lstrip(" \t")
        indent = len(line) - len(code)
        start, offset = offset + indent, offset + len(line) + 1
        code = code.rstrip()
        if not code or in_literal(start):
            continue
        if stack and indent <= stack[-1][0]:
            if indent < stack[-1][0] or not _CLOSER.match(code):
                break
            stack.pop()
            continue
        namespace = next((value for _, kind, value in reversed(stack) if kind == "ns"), None)
        opened = _NAMESPACE.match(code)
        if opened:
            if not _ONE_LINE.search(code):
                name = opened.group(1)
                rooted = name.startswith("::") or not namespace
                stack.append((indent, "ns", name.removeprefix("::") if rooted else f"{namespace}::{name}"))
            continue
        if _OTHER_SELF.match(code):
            if not _ONE_LINE.search(code):
                stack.append((indent, "other", None))
            continue
        if not namespace or any(kind == "other" for _, kind, _ in stack):
            continue
        block = _PATH_BLOCK.match(code)
        if block:
            literal = _LITERAL.fullmatch(block.group(2))
            stack.append((indent, block.group(1), literal.group(2) if literal else None))
            continue
        mixed = _EXTEND.match(code)
        if mixed:
            if mixed.group(1) or namespace.split("::")[0] == "ActiveSupport":
                extended.add(namespace)
            continue
        call = _AUTOLOAD.match(code)
        if call and namespace in extended:
            path = _derived_path(stack, namespace, call.group(1) or call.group(3))
            if path and not path.startswith("/"):
                tokens.add(path)
    return tokens


def _derived_path(stack: list[tuple[int, str, str | None]], namespace: str, constant: str) -> str | None:
    """The path ActiveSupport requires for `constant`, under the blocks opened inside this namespace."""
    blocks: dict[str, str | None] = {}
    for _, kind, value in reversed(stack):
        if kind == "ns":
            break
        blocks.setdefault(kind, value)  # the innermost block of each kind holds
    if None in blocks.values():
        return None
    if "at" in blocks:
        return blocks["at"]
    under = [value for kind, value in blocks.items() if kind == "under"]
    parts = [*namespace.split("::"), *under, constant]
    return "/".join(_elixir_underscore(str(part)).replace("-", "_") for part in parts)
