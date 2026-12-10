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

_CONSTANT = r"[A-Z]\w{0,255}+(?:::[A-Z]\w{0,255}+){0,15}+"
_NAMESPACE = re.compile(r"(?:module|class)[ \t]++((?:::)?" + _CONSTANT + r")")
# `self` is not the enclosing namespace in these bodies
_OTHER_SELF = re.compile(
    r"class[ \t]*+<<|(?:[\w:.]{0,255}\.)?(?:class|module|instance)_(?:eval|exec)\b.{0,200}\bdo\b"
    r"|[\w:.]{0,255}\b(?:Class|Module)\.new\b.{0,200}\bdo\b"
)
_EXTEND = re.compile(
    r"extend(?![\w?!])[ \t(]{1,8}+(?:(?:::)?" + _CONSTANT + r"[ \t]*+,[ \t]*+){0,15}+"
    r"(?:::)?(ActiveSupport::(?:Dependencies::)?)?Autoload(?![\w:.])"
)
_PATH_BLOCK = re.compile(r"autoload_(under|at)(?![\w?!])[ \t(]{0,8}+(.{0,300}?)[ \t]*+(?:\bdo\b|\{)[ \t]*+(?:\|.*)?$")
_LITERAL = re.compile(r"""(['"])([^'"#\\]{1,300}+)\1[ \t]*+\)?""")
_AUTOLOAD = re.compile(
    r"(?:self\.)?autoload(?:[ \t]*+\([ \t]*+|[ \t]++)(?::([A-Z]\w{0,255}+)|(['\"])([A-Z]\w{0,255}+)\2)"
    r"[ \t]*+\)?+[ \t]*+(?:$|;|(?:if|unless)\b)"
)
_CLOSER = re.compile(r"(?:end(?![\w?!:])|\})")
_ONE_LINE = re.compile(r"\bend[ \t]*+$")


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
    parts = [*namespace.split("::"), *([blocks["under"]] if "under" in blocks else []), constant]
    return "/".join(_elixir_underscore(str(part)).replace("-", "_") for part in parts)
