"""#10815: the programmer's own COBOL comments, carried into the port where they annotate.

The translator keeps COBOL's names and writes every statement as a `// ...` comment above its Java, but
source.logical_lines drops comment lines, and they are where the source says *why*. This module reads the main
program's raw lines once and keys each comment block by the code line that follows it, so the generator can write
the block above the Java of that statement, paragraph or data item:

- a block (consecutive `*` / `/` indicator lines, or `*>` lines; blank lines between do not end it) belongs to the
  next code line; banner lines (`*****`, `*-----`) and empty comment lines are dropped, the text is otherwise unchanged;
- an inline `*>` comment belongs to its own line;
- blocks before the DATA DIVISION (the header: purpose, author, licence) are written once above the class.

Only the main program's lines are read. A statement, paragraph or item from a COPY member has the member's own line
numbers, so a block is attached only when the code line after it also starts with what is being placed (the
statement's verb, the paragraph's name, the item's level and name): a member line with the same number never takes a
comment of the program. Comments only: no behaviour changes, and every proof stays byte-for-byte on its outputs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from gitgalaxy.tools.cobol_to_java.det import source as SRC

_BANNER = re.compile(r"^[\s*\-=_#+.~/\\|:<>]*$")  # a separator line: only punctuation (or nothing)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_DATA_DIVISION = re.compile(r"^\s*(DATA|PROCEDURE)\s+DIVISION\b", re.I)  # the end of the header
_BRANCH_WORDS = ("WHEN ", "WHEN\t", "ELSE")  # the clause lines of an EVALUATE / IF that are not statements
_FREE = re.compile(r">>\s*SOURCE\s+(FORMAT\s+)?(IS\s+)?FREE", re.I)


def _java_safe(text: str) -> str:
    """Comment text javac reads as written: a `\\u` is a Unicode escape even inside a comment (`\\u000a` would end
    it), and a control character has no place in a source file."""
    return _CONTROL.sub(" ", text.replace("\\u", "\\ u")).rstrip()


@dataclass
class SourceComments:
    blocks: dict[int, list[str]] = field(default_factory=dict)  # code line -> the comment lines before it
    inline: dict[int, str] = field(default_factory=dict)  # code line -> its `*>` comment
    code: dict[int, str] = field(default_factory=dict)  # code line -> columns 8-72, upper case, stripped
    header: list[str] = field(default_factory=list)  # the blocks before the DATA DIVISION
    used: set[int] = field(default_factory=set)  # lines whose comments were written (each once)
    file: str = ""  # the main program's path (an item's src_file is compared with it)

    def _take(self, line: int, starts: str | None = None, contains: str | None = None) -> list[str]:
        if line in self.used or line not in self.code:
            return []
        text = self.code[line]
        if starts is not None and not text.startswith(starts.upper()):
            return []
        if contains is not None and contains.upper() not in text:
            return []
        out = [*self.blocks.get(line, []), *([self.inline[line]] if line in self.inline else [])]
        if out:
            self.used.add(line)
        return out

    def for_statement(self, line: int, text: str) -> list[str]:
        """The comments for the statement at `line` whose COBOL text is `text` (its verb must open the line), and
        those before the WHEN / ELSE lines just above it: a branch's comment lands above the branch's first
        statement (WHEN and ELSE are not statements of their own)."""
        verb = text.split(None, 1)[0].upper() if text.strip() else ""
        if not verb or not self.code.get(line, "").startswith(verb):
            return []
        branch: list[int] = []
        for prev in sorted((n for n in self.code if n < line), reverse=True):
            if not self.code[prev].startswith(_BRANCH_WORDS):
                break
            branch.append(prev)
        out = [c for prev in reversed(branch) for c in self._take(prev)]
        return out + self._take(line, starts=verb)

    def for_paragraph(self, line: int, name: str) -> list[str]:
        return self._take(line, starts=name)

    def for_item(self, item) -> list[str]:
        """The comments before a data item (layout.Item) written in the main program itself."""
        if not self.file or not item.src_line or not item.name or item.name.upper() == "FILLER":
            return []
        if Path(item.src_file).resolve() != Path(self.file).resolve():
            return []  # declared in a COPY member: the program's comments are not about it
        return self._take(item.src_line, contains=item.name)


def read(program: Path, engine: SRC.EngineCopies | None = None) -> SourceComments:
    """The comments of `program`'s own lines (fixed format; a free-format source carries none yet)."""
    try:
        raw = SRC._raw_lines(program, engine)
    except OSError:
        return SourceComments()
    sc = parse(raw)
    sc.file = str(program)
    return sc


def parse(raw: list[str]) -> SourceComments:
    sc = SourceComments()
    if any(_FREE.search(ln) for ln in raw[:50]):
        return sc
    pending: list[str] = []
    in_header = True
    for n, ln in enumerate(raw, start=1):
        if len(ln) < 7:
            continue  # a blank line: does not end a block
        indicator, body = ln[6], ln[7:72]
        stripped = body.strip()
        if indicator in "*/" or stripped.startswith("*>"):
            text = body.rstrip() if indicator in "*/" else stripped[2:]
            if not _BANNER.match(text):
                pending.append(_java_safe(text))
            continue
        if indicator not in " -" or not stripped:
            continue  # a debugging line (D), or blank columns 8-72
        at = SRC.comment_at(body)
        code = body[:at].strip()
        if at < len(body):
            note = body[at + 2 :].strip()
            if note and not _BANNER.match(note):
                sc.inline[n] = _java_safe(note)
        if not code:
            continue
        sc.code[n] = code.upper()
        if in_header and _DATA_DIVISION.match(code):
            in_header = False
            sc.header += _dedent(pending)  # a block right before the DATA DIVISION is still the header's
            pending = []
        if pending:
            block = _dedent(pending)
            if in_header:
                sc.header += block
            else:
                sc.blocks[n] = block
            pending = []
    return sc


def _dedent(lines: list[str]) -> list[str]:
    """The block with the indentation its lines share removed (the text otherwise as written)."""
    width = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
    return [x[width:] for x in lines]


def java_lines(comments: list[str], ind: str) -> list[str]:
    return [f"{ind}// {c}".rstrip() for c in comments]
