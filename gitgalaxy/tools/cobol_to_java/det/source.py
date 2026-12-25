"""A fixed-format COBOL program as the translator reads it: COPY members expanded (with REPLACING), comment and
debugging lines dropped, continued literals joined. Every logical line keeps where it came from."""

from __future__ import annotations

import importlib
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from gitgalaxy.core.cics_macro_level import (
    ASSEMBLER_SUFFIXES,
    FAMILY_ASSEMBLER,
    Hit,
    assembler_hits,
    cobol_hits,
    refusal_text,
)
from gitgalaxy.core.cobol_conditional import Conditional, options_defines
from gitgalaxy.core.cobol_preprocessor import (
    MappedLine,
    comment_at,
    copy_statements,
    drop_comment,
    free_code,
    join_continuation,
    join_copy_alone,
    library_include_as_copy,
    open_literal,
)
from gitgalaxy.core.cobol_preprocessor import (
    expand as core_expand,
)
from gitgalaxy.core.cobol_source_format import (
    FIXED_LEAD,
    FREE,
    TEXT_WIDTH,
    VARIABLE,
    directive_format,
    ispf_screen,
    join_wrapped,
    wrap_fixed,
)
from gitgalaxy.core.compiler_options import cards, compiler_options
from gitgalaxy.core.copy_libraries import copy_member_stem, iebupdte_members, pds_member_name
from gitgalaxy.core.source_text import read_source, resolve_declared_encoding
from gitgalaxy.tools.cobol_to_java.det import hlasm
from gitgalaxy.tools.cobol_to_java.det import replace as REPLACE
from gitgalaxy.tools.cobol_to_java.det.replace import ReplaceStatementRefused

# a copybook's own extensions before a program's: `COPY GETCOMPY` in GETCOMPY.cbl means the member, not the program
# (.dcl: a DCLGEN member; #8412: the four after it are claimed by no language, aperture admits them and the body decides)
BODY_JUDGED_EXTS = (".lib", ".LIB", ".cobcpy", ".COBCPY", ".cobcopy", ".COBCOPY", ".cpb", ".CPB")
COPYBOOK_EXTS = ("", ".cpy", ".CPY", ".copy", ".COPY", ".dcl", ".DCL", *BODY_JUDGED_EXTS)
PROGRAM_EXTS = (".cbl", ".CBL", ".cob", ".COB")
COPY_EXTS = COPYBOOK_EXTS + PROGRAM_EXTS


def cobol_parser():
    """tree-sitter's COBOL parser (det/layout.py and det/stmt.py). The language pack is the optional `translator`
    extra, imported on first use, so a missing install says which extra to add instead of a bare ImportError."""
    try:
        from tree_sitter_language_pack import get_parser
    except ImportError as exc:
        raise ImportError(
            "the COBOL-to-Java translator needs tree-sitter-language-pack: pip install gitgalaxy[translator]"
        ) from exc
    return get_parser("cobol")


@dataclass
class Line(MappedLine):
    """`text` is columns 8-72 (area A and B); `file` / `line` are the line map (core.cobol_preprocessor.MappedLine)."""

    cut: str = ""  # #4462: the text past column 72 of a line whose columns 8-72 end inside a literal
    lost: str = ""  # #4735: the program text past column 72 of any other fixed-form line (not a sequence / ID tag)
    lost_after: str = ""  # #4735: the last word of columns 8-72 on that line, which `lost` cuts or follows
    lost_joined: bool = False  # #4735: `lost` runs on from that word with no blank between (column 72 and 73 both text)
    member: str = ""  # #11988: member name when sliced from an IEBUPDTE `./ ADD NAME=` unload file


# ---- the survey-only what-if switch (#4270 `cics_census.py blockers --unmask`) -----------------------------------
# A refusal that stops the WHOLE program (a cut literal, a missing copybook, ...) hides every gap behind it: the blocker
# ranking only learns what a program would hit next after the refusal is fixed. `survey_unmask` switches ONE named
# refusal check off for the duration of a `with` block, so a survey can ask "what would this program hit next?".
# It is honoured ONLY inside that block, which only tests/tools/det_survey.py --unmask opens (tests pin that no module
# under gitgalaxy/ does): no environment variable, flag or default turns it on, so no production path can translate
# a program the translator refuses. What a survey reports under it is a what-if, never a translation.
UNMASKABLE = {
    "cut-literal": "text past column 72 (cut_literal): a literal cut open is read with its text past column 72, as if fixed (other "
    "lost text -- a name cut short, a comma -- stays lost)",
    "several-programs": "several programs in one source (several_programs): read as one",
    "unmodelled": "national / DBCS text, IDMS, a decimal-point literal under "
    "DECIMAL-POINT IS COMMA, the stand-in control characters (unmodelled): read as the grammar is handed them",
    "cics-macro-level": "macro-level CICS (DFHxx TYPE= macro calls, CSA / TCA addressing, #5121): read as COBOL with holes",
    "missing-copybook": "a COPY found in no directory: expanded to nothing, so its items are `no such item` holes",
}
_unmasked: frozenset[str] = frozenset()


@contextmanager
def survey_unmask(*checks: str) -> Iterator[None]:
    """SURVEY ONLY (tests/tools/det_survey.py --unmask): the named refusal checks (UNMASKABLE) are off inside the block."""
    global _unmasked
    bad = [c for c in checks if c not in UNMASKABLE]
    if bad:
        raise ValueError(f"not an unmaskable refusal check: {', '.join(bad)} (UNMASKABLE: {', '.join(UNMASKABLE)})")
    saved, _unmasked = _unmasked, _unmasked | frozenset(checks)
    try:
        yield
    finally:
        _unmasked = saved


def unmasked(check: str) -> bool:
    """Whether a survey switched `check` off (survey_unmask); always False outside such a block."""
    return check in _unmasked


def refusal(lines: list[Line]) -> str | None:
    """#4462: why the program is refused whole before the parser (unmodelled, several_programs, cut_literal), or None.
    A check a survey switched off (survey_unmask) is skipped."""
    for check, why in (("unmodelled", unmodelled), ("cics-macro-level", macro_level), ("several-programs", several_programs),
                       ("cut-literal", cut_literal)):  # fmt: skip
        if not unmasked(check):
            msg = why(lines)
            if msg:
                return msg
    return None


class MacroLevelCics(ValueError):
    """#5121: the source is a macro-level CICS program (DFHxx TYPE= macro calls, CSA / TCA addressing) or a CICS
    Assembler program: refused by name, in the family gitgalaxy.core.cics_macro_level names. Not translated."""


def macro_level(lines: list[Line]) -> str | None:
    """#5121: why `lines` is a macro-level CICS program (the first piece of evidence, by name), or None. Command-level
    `EXEC CICS`, DFHRESP and the macro TABLES are no evidence (gitgalaxy/core/cics_macro_level.py)."""
    hits = cobol_hits([ln.text for ln in lines])
    if not hits:
        return None
    ln = lines[hits[0].line - 1]
    return refusal_text(Hit(hits[0].family, hits[0].what, ln.line), Path(ln.file).name)


class NotCobol(ValueError):
    """#4735: the file is no COBOL program at all -- a saved ISPF editor screen (menu bar, `Command ===>` line, line
    numbers) -- refused by name instead of reaching the parser (and `generation failed: SystemExit: 0`)."""


def check_cobol(raw: list[str], file: str) -> None:
    """#4735: raise NotCobol when `raw` is a saved ISPF editor screen."""
    why = ispf_screen("\n".join(raw))
    if why:
        raise NotCobol(f"{Path(file).name}: not a COBOL program: ISPF editor screen ({why})")


class UndeclaredEbcdicRefused(ValueError):
    """#11988: raw EBCDIC bytes decoded without a declared code page: refused by name rather than misparsed
    as LayoutError or missing copybook. Pass `--source-encoding` (e.g. cp037, cp500, cp1047)."""


class CopyNotFound(Exception):
    pass


class CopyAmbiguous(CopyNotFound):
    """#4461: no engine answer decided a COPY (a run without an engine, or a member outside the estate) and the
    directories searched hold the member in more than one differing copy: the translator does not pick the first, it
    refuses by name and lists the candidates. A single match or byte-identical copies still resolve (#11988)."""

    def __init__(self, msg: str, *, member: str = "", candidates: tuple[Path, ...] = ()) -> None:
        super().__init__(msg)
        self.member = member
        self.candidates = candidates


class CopyUnresolved(CopyNotFound):
    """#4468: a COPY the engine did not resolve to one file (a gap, several files; a collision in strict mode, #4486),
    or that the translator never expanded where the engine resolved it: the program is refused by name, never built
    on a guessed member."""


@dataclass(frozen=True)
class EngineCopies:
    """#4468 (ownership per #4273, docs/language_status/fact_ownership.md): the engine's resolution of every COPY the
    program reaches -- the program's own and its copybooks' -- which the translator takes instead of searching
    directories. The engine resolves the way the compiler does (copy libraries, SYSLIB order, COPY ... IN: #4265,
    #4420); the translator's first-hit search took the wrong library's member (#4461) and spliced a program source in
    for a member no library holds (#4460).

    `root`: the estate the engine scanned (its paths are relative to it). `edges`: importer (repo-relative, every
    estate file the program's COPYs reach) -> member -> ((file, the COPY forms' library-names: "" an unqualified COPY;
    empty: not recorded), ...). `gaps` / `collisions`: (importer, member) the engine reports no declared library
    holds, or several do (#4421; only when the scan declared copy libraries). `pages` (#4462): repo-relative file ->
    the code page the estate declares for it and the engine decoded it with (`--source-encoding`, #3909), so the
    translator reads the program and its members the same way.

    #4486: a collision is no error on z/OS -- the compiler takes the first library of the SYSLIB order holding the
    member, and the engine resolves it the same way. The translator takes the engine's member and records a warning
    in `warnings` (the member, the library chosen, the other libraries holding it in search order:
    `collision_libraries`). `strict`: refuse every collision by name instead (CopyUnresolved), as before #4486. A gap
    (no library holds the member) is refused in both modes."""

    program: Path
    root: Path
    edges: dict[str, dict[str, tuple[tuple[Path, frozenset[str]], ...]]]
    gaps: frozenset[tuple[str, str]] = frozenset()
    collisions: frozenset[tuple[str, str]] = frozenset()
    pages: dict[str, str] = field(default_factory=dict)
    collision_libraries: dict[tuple[str, str], tuple[str, tuple[str, ...]]] = field(default_factory=dict)
    strict: bool = False
    warnings: list[str] = field(default_factory=list, compare=False)
    allow_guess: bool = False
    guesses: list[dict[str, str]] = field(default_factory=list, compare=False)
    declared_encoding: object = None

    @classmethod
    def of(cls, program: Path, root: Path, deps: dict[str, dict[str, list[str]] | list[str]],
           gaps=(), collisions=(), pages: dict[str, str] | None = None, strict: bool = False) -> EngineCopies:  # fmt: skip
        """From importer -> its resolved COPY files (repo-relative; a list, or file -> library-names). A symbolic
        map generated from BMS (`map.bms#MAPSET`) is not an estate file: the translator generates its own.
        `collisions`: (importer, member[, library chosen, [other libraries]]) rows (GalaxyIR.copy_resolution)."""
        edges: dict[str, dict[str, list[tuple[Path, frozenset[str]]]]] = {}
        for imp, files in deps.items():
            mine = edges.setdefault(imp, {})
            for f in files:
                if not re.search(r"\.bms#[^/]*$", f, re.I):
                    libs = files.get(f) if isinstance(files, dict) else None
                    mine.setdefault(copy_member_stem(f), []).append((root / f, frozenset(libs or ())))
        return cls(program, root, {i: {m: tuple(v) for m, v in e.items()} for i, e in edges.items()},
                   frozenset((i, m.upper()) for i, m in gaps), frozenset((c[0], c[1].upper()) for c in collisions),
                   {_nfc(f): p for f, p in (pages or {}).items() if p},
                   {(c[0], c[1].upper()): (str(c[2] or "?"), tuple(str(x) for x in c[3] or ()))
                    for c in collisions if len(c) >= 4}, strict)  # fmt: skip

    @property
    def resolved(self) -> dict[str, tuple[Path, ...]]:
        """member -> the files the engine resolved for the program's own COPY of it."""
        own = self.edges.get(self.rel(self.program), {})
        return {m: tuple(f for f, _ in hits) for m, hits in own.items()}

    def rel(self, p: Path) -> str:
        try:
            return p.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)

    def page(self, p: Path) -> str | None:
        """#4462 / #11988: the code page the engine decoded `p` with (or the estate's --source-encoding); None: unaided."""
        rel = _nfc(self.rel(p))
        if self.pages and rel in self.pages:
            return self.pages[rel]
        if self.declared_encoding is not None:
            return resolve_declared_encoding(rel, self.declared_encoding)  # type: ignore[arg-type]
        return None

    def with_program(self, program: Path) -> EngineCopies:
        return EngineCopies(program, self.root, self.edges, self.gaps, self.collisions, self.pages,
                            self.collision_libraries, self.strict, self.warnings, self.allow_guess,
                            self.guesses, self.declared_encoding)  # fmt: skip

    def with_guess(self, allow: bool = True, declared_encoding: object = None) -> EngineCopies:
        """#11988: allow body-judged extension / IEBUPDTE unload fallback when a COPY finds nothing."""
        enc = declared_encoding if declared_encoding is not None else self.declared_encoding
        return EngineCopies(self.program, self.root, self.edges, self.gaps, self.collisions, self.pages,
                            self.collision_libraries, self.strict, self.warnings, allow, self.guesses, enc)  # fmt: skip

    def in_estate(self, p: Path) -> bool:
        return self.rel(p) != str(p)

    def member(self, importer: str, name: str, library: str | None, where: str) -> Path | None:
        """The file the engine resolved `COPY name [IN library]` in `importer` to. None: the engine resolved nothing
        for it -- a system or generated member outside the estate (DFHAID, SQLCA, a BMS symbolic map), which the
        caller then finds itself; an estate file it would find instead is refused (`unresolved`)."""
        imp = self.rel(Path(importer))
        # (a collision is the SYSLIB search's: `COPY name IN library` searches that library only)
        collision = not library and (imp, name) in self.collisions
        if collision and self.strict:
            raise CopyUnresolved(f"{where}: COPY {name}: the engine records a collision (several libraries hold it)")
        hits = self.edges.get(imp, {}).get(name, ())
        if len(hits) > 1:  # #4265: `COPY X` and `COPY X IN LIB` in one file reach two files; the COPY's own form picks
            hits = tuple(h for h in hits if (library or "") in h[1]) or hits
        if len(hits) > 1:
            raise CopyUnresolved(f"{where}: COPY {name}: the engine resolved several files: "
                                 f"{', '.join(sorted(self.rel(f) for f, _ in hits))}")  # fmt: skip
        if collision:
            if not hits:  # (the first library holds several files of the member: the engine chose none)
                raise CopyUnresolved(f"{where}: COPY {name}: the engine records a collision and resolved no member")
            self.collided(name, imp, hits[0][0])
        return hits[0][0] if hits else None

    def collided(self, name: str, importer: str, chosen: Path) -> None:
        """#4486: the warning for a collision translated through the first library's member."""
        lib, others = self.collision_libraries.get((importer, name), ("?", ()))
        note = (f"COPY {name} in {importer}: SYSLIB collision -- took {self.rel(chosen)} from library {lib} (first in "
                f"search order); also in {', '.join(others) or 'another library'}")  # fmt: skip
        if note not in self.warnings:
            self.warnings.append(note)

    def unresolved(self, importer: str, name: str, found: Path, where: str) -> None:
        """A member the engine resolved nothing for, found by the translator's own search: refused when it is an
        estate file (#4460: a program source spliced in; a gap no declared library fills)."""
        if not self.in_estate(found):
            return
        try:
            if read_source(found, limit=4096, declared=self.page(found)).ebcdic_undeclared:
                raise UndeclaredEbcdicRefused(
                    f"{where}: COPY {name}: {self.rel(found)} holds raw EBCDIC bytes with no declared code page "
                    "(pass --source-encoding, e.g. cp037 or cp500)"
                )
        except OSError:
            pass
        why = ("records a gap (no declared library holds it)" if (self.rel(Path(importer)), name) in self.gaps
               else "resolved nothing")  # fmt: skip
        cause = self.census_cause(found)
        raise CopyUnresolved(f"{where}: COPY {name}: the engine {why}; the estate holds {self.rel(found)}"
                             + (f" ({cause})" if cause else ""))  # fmt: skip

    def census_cause(self, found: Path) -> str:
        """#8074: why the engine's census lacks an estate file the translator's own search found. The aperture
        judges every ancestor directory by path rules, then the file by its gates; a file that passes both was
        left out by the language lens (it did not claim the member as COBOL). Empty when it cannot be told."""
        # Diagnostic text only: it never changes what a port translates to, so the aperture and its registries are
        # deliberately NOT translator inputs (an `import` here would put them in the survey fingerprint and
        # invalidate every proof on an aperture edit). Loaded by name, and only on a refusal.
        try:
            aperture = importlib.import_module("gitgalaxy.core.aperture")
            config = importlib.import_module("gitgalaxy.standards.gitgalaxy_config")
            langs = importlib.import_module("gitgalaxy.standards.language_standards")
            ApertureFilter = aperture.ApertureFilter
            APERTURE_CONFIG = config.APERTURE_CONFIG
            LANGUAGE_DEFINITIONS = langs.LANGUAGE_DEFINITIONS

            root = self.root.resolve()
            target = found.resolve()
            gate = ApertureFilter(root, LANGUAGE_DEFINITIONS, APERTURE_CONFIG)
            chain = [target.parent]
            while chain[-1] != root and root in chain[-1].parents:
                chain.append(chain[-1].parent)
            for d in reversed(chain):
                if d != root and not gate.evaluate_dir_integrity(d):
                    return f"cause: directory {d.relative_to(root).as_posix()} is excluded by the aperture's path rules"
            ok, _size, reason = gate.evaluate_path_integrity(target)
            if not ok:
                return f"cause: the aperture excludes the member: {reason}"
            return "cause: the aperture admits the member; the language lens did not claim it as COBOL"
        except (OSError, ValueError, ImportError, AttributeError):
            return ""

    def check_all_expanded(self, expanded: set[str]) -> None:
        """Every member the engine resolved for the program was expanded by the translator (#4459)."""
        resolved = self.resolved
        for name in sorted(set(resolved) - expanded):
            raise CopyUnresolved(f"{self.program}: COPY {name}: engine resolved "
                                 f"{', '.join(sorted(self.rel(e) for e in resolved[name]))}, "
                                 "translator expanded no COPY of it")  # fmt: skip


def _nfc(path: str) -> str:
    return unicodedata.normalize("NFC", path.replace("\\", "/"))


def _raw_lines(path: Path, engine: EngineCopies | None = None) -> list[str]:
    """#4462 / #11988: decoded the way the engine decoded it: with the code page the estate declares for the file
    (cp273, cp037, cp277 ...: EngineCopies.pages); raw EBCDIC with no declared code page is refused by name."""
    src = read_source(path, declared=engine.page(path) if engine is not None else None)
    if src.ebcdic_undeclared:
        raise UndeclaredEbcdicRefused(
            f"{path.name}: raw EBCDIC bytes with no declared code page (pass --source-encoding, e.g. cp037 or cp500)"
        )
    return src.text.splitlines()


_ID_DIVISION = re.compile(r"^(\s*)ID\s+DIVISION(?=\s*\.)", re.I)
# #4462: `PROGRAM-ID LNCALC.` (estate-crucible LOAN), the header's period left out: IBM Enterprise COBOL accepts it
# (a warning), the grammar does not
_PROGRAM_ID_NO_PERIOD = re.compile(r"^(\s*PROGRAM-ID)(?=\s+[^\s.])", re.I)


def _headers(code: str) -> str:
    """IDENTIFICATION DIVISION headers in the one form the parser downstream knows: `ID DIVISION.` (IBM's
    abbreviation, IBM DBB MortgageApplication) in full, and PROGRAM-ID's period put back."""
    if _ID_DIVISION.match(code):
        code = _ID_DIVISION.sub(lambda m: m.group(1) + "IDENTIFICATION DIVISION", code, count=1)
    return _PROGRAM_ID_NO_PERIOD.sub(lambda m: m.group(1) + ".", code, count=1)


class TabInSequenceAreaRefused(ValueError):
    """#8412: a tab in columns 1-7 with program text after it inside those columns (`\\t\\t   05 ITEM`): columns 1-7 are
    cut as the sequence area and indicator, so the text would be lost or misread. A tab followed only by blanks (CardDemo's
    CSLKPCDY.cpy value lines, proven) loses nothing and is read."""


class SourceFormatRefused(ValueError):
    """#5648: a source-format directive this reader does not follow (`>>SOURCE FORMAT IS VARIABLE`)."""


def _format_switch(line: str, free: bool) -> str | None:
    """The format (`free` / `fixed`) a source-format directive on `line` switches to, or None: the directive rule is
    core.cobol_source_format.directive_format's (`>>SOURCE FORMAT [IS] FREE|FIXED`, `>>SOURCE FREE`, GnuCOBOL's
    `>>FORMAT`, Micro Focus `$SET SOURCEFORMAT`), read from column 7 of a fixed line. VARIABLE is refused by name."""
    fmt = directive_format(line if free else FIXED_LEAD[:6] + line[6:])
    if fmt == VARIABLE:
        raise SourceFormatRefused("source format VARIABLE is not read (fixed areas without the column-72 limit)")
    return fmt


# #4462: IBM's listing-control statements -- EJECT, SKIP1 / SKIP2 / SKIP3, TITLE literal -- each the only statement on
# its line (Area A or B, an optional separator period): they direct the compiler's listing, not the program, and the
# grammar has none of them (cics-java-jcics-samples EC01's EJECT after a paragraph, cics-java-recgen EDUPGM's TITLE
# before its IDENTIFICATION DIVISION)
_LISTING = re.compile(r"\A\s*(?:EJECT|SKIP[123]|TITLE\s+(?:'[^']*'|\"[^\"]*\"))\s*+\.?\s*", re.I)


# #4735: punctuation that only program text carries. Columns 73-80 hold an identification area -- a sequence number,
# a program / change tag (`00000100`, `COF00010`, `NEND-DAY`), a lone marker character (`-`, `.`, `E`) -- which has
# none of these; a comma, a quote, a colon or a parenthesis there is code the line ran on into.
_CODE_PUNCT = re.compile(r"[,'\":()]")


def _lost_text(line: str) -> str:
    """#4735: the program text past column 72 of a fixed-form code line, '' when columns 73+ hold no such text. Fixed-
    form COBOL reads columns 8-72 only, so that text is lost: a host variable cut short (`:HV-SO-IM` | `PORTO,`), a
    separator comma gone (NexusBank NEND-DAY). Only text carrying code punctuation counts (_CODE_PUNCT): a tag, a
    sequence number or a lone marker is an identification area, and a `*>` comment loses nothing. Never repaired:
    what the author meant is not guessed."""
    tail = line[72:].strip()
    if not tail or tail.startswith("*>") or not _CODE_PUNCT.search(tail):
        return ""
    return tail


def logical_lines(raw: list[str], file: str, member: bool = False, keep_replace: bool = False) -> list[Line]:
    """Columns 8-72 of each code line; comment (* /), debugging (D) and blank lines dropped; a continuation line
    (indicator '-') joined to the line before: a continued literal resumes after the continuation's first quote.
    #4462: after `>>SOURCE FORMAT FREE` (until `>>SOURCE FORMAT FIXED`) a line is code from column 1, of any length,
    up to a `*>` comment. Listing-control statements (EJECT, SKIPn, TITLE) are dropped; a line whose columns 8-72
    end inside a literal keeps its text past column 72 in `cut` (cut_literal)."""
    out: list[Line] = []
    # Compiler-option cards (CBL / PROCESS, before the program or after an END PROGRAM) are not COBOL text. The
    # engine's own reader decides which lines they are: a card may start in any column from 1, so IBM DBB's
    # `   CBL NUMPROC(MIG),...` (CBL in columns 4-6) is one, as GenApp's `       PROCESS SQL` is.
    text = "\n".join(raw)
    card_lines = {n for n, _ in cards(text)}
    # #5648: >>DEFINE / >>IF / >>ELSE / >>END-IF; a COPY member (`member`) is read alone, without the program's
    # compilation variables at the COPY, so a directive in it is refused rather than evaluated on none
    refuse = "conditional compilation in a COPY member is not read (refused by name)" if member else ""
    cond = Conditional(options_defines(compiler_options(text)), refuse)
    free = False
    for n, line in enumerate(raw, 1):
        if n in card_lines:
            continue
        where = f"{Path(file).name}:{n}"
        if free:
            if not cond.feed(line, where):
                continue
        elif line[6:8] == ">>" or (len(line) >= 7 and line[6] == " "):
            if not cond.feed(line[6:72], where):
                continue
        elif not cond.active:  # a comment, debugging or continuation line inside a branch not taken
            continue
        fmt = _format_switch(line, free)
        if fmt:
            free = fmt == FREE
            continue
        if free:
            code = free_code(line).rstrip()
            lib_inc = library_include_as_copy(code)
            if lib_inc is not None:
                out.append(Line(lib_inc, file, n))
            elif code.strip() and not code.lstrip().startswith(">>D ") and not _LISTING.fullmatch(code):
                out.append(Line(_headers(code), file, n))
            continue
        # #11988: CA Panvalet (`++INCLUDE member`) and CA Librarian (`-INC member`) may start in column 1 or
        # the code area (a `-` in column 7 stays a continuation line).
        lib_inc = library_include_as_copy(line, fixed=True)
        if lib_inc is not None:
            out.append(Line(lib_inc, file, n))
            continue
        head = line[:7]
        if "\t" in head and head[head.rindex("\t") + 1 :].strip():
            raise TabInSequenceAreaRefused(
                f"{where}: a tab in columns 1-7 with text after it inside them is not read (the sequence area and "
                "indicator would swallow the text; refused by name rather than translated cut)"
            )
        if len(line) < 7:
            continue
        ind = line[6]
        if ind in "*/Dd":
            continue
        body = line[7:72]
        if ind == "-" and out:
            prev = out[-1]
            cont = body.lstrip()
            lost = _lost_text(line)
            if lost and not prev.lost:
                prev.lost, prev.lost_after, prev.lost_joined = lost, cont.split()[-1] if cont.split() else "", False
            prev.text = join_continuation(prev.text, line, open_literal(prev.text))  # #5648: shared with the scanner
            prev.text = drop_comment(prev.text)
            continue
        body = drop_comment(body)
        if not body.strip() or _LISTING.fullmatch(body):
            continue
        body = _headers(body)
        is_open = open_literal(body)
        row = Line(body if is_open else body.rstrip(), file, n, line[72:].rstrip() if is_open else "")
        lost = _lost_text(line)
        if lost and not is_open:  # (an open literal is cut_literal's: refused with its own wording)
            words = body.split()
            row.lost, row.lost_after = lost, words[-1] if words else ""
            row.lost_joined = len(line) > 72 and line[71] != " " and line[72] != " "
        out.append(row)
    cond.finish(Path(file).name)
    for ln in out if not keep_replace else ():  # #8412: only program_lines applies a REPLACE statement (det/replace.py)
        if REPLACE.is_statement(ln.text):
            raise ReplaceStatementRefused(
                f"{Path(ln.file).name}:{ln.line}: the REPLACE statement is not read (it rewrites the text that "
                "follows it; refused by name rather than translated unreplaced)"
            )
    return out


def cut_literal(lines: list[Line]) -> str | None:
    """#4462: a literal left open where its line's program-text area ends (column 72) with more text past it and no
    continuation line closing it (NexusBank's `MOVE '...coincidere.'` with `e.'` in columns 73-75): fixed-form
    COBOL does not read past column 72, so the program does not compile as written. A source defect, refused by name
    (the PROCEDURE DIVISION had failed to parse, unnamed); a `>>SOURCE FORMAT FREE` program has no column limit and
    is read whole. None: no such line."""
    for ln in lines:
        if ln.cut.strip() and open_literal(ln.text):
            return (f"{Path(ln.file).name}:{ln.line}: source defect: source text past column 72 (`{ln.cut.strip()}`) cuts "
                    "a literal open: fixed-form COBOL reads columns 8-72 only")  # fmt: skip
    for ln in lines:
        if ln.lost:  # #4735: NexusBank NEND-DAY `:HV-SO-IM` | `PORTO,`; a comma lost in column 73
            what = (f"truncates `{ln.lost_after}`" if ln.lost_joined and ln.lost_after
                    else f"is cut off after `{ln.lost_after}`")  # fmt: skip
            return (f"{Path(ln.file).name}:{ln.line}: source defect: source text past column 72 (`{ln.lost}`) {what}: "
                    "fixed-form COBOL reads columns 8-72 only")  # fmt: skip
    return None


# #4523: a quotation mark inside a quotation-mark literal, as the grammar is handed it (`unwrap` restores `""`): the
# grammar splits `"IT""S"` into two literals (a VALUE read as two, a MOVE refused), though it reads `'IT''S'` whole
QQ = "\x1e"
# #4462: a hexadecimal literal on a re-wrapped line, as the grammar is handed it: `"<HX>C1C2"` (an alphanumeric literal,
# which it continues onto the next row; it continues no X"..."), restored to X"C1C2" by `unwrap`
HX = "\x1f"
# #4272: a character beyond Latin-1 inside a PROCEDURE DIVISION alphanumeric literal, as the grammar is handed it
# (`narrowed`): the statement holding it is a hole by name (gen.WIDE_WHY), never translated
WIDE = "\x1d"


_DECIMAL_COMMA = re.compile(r"\bDECIMAL-POINT\s+(?:IS\s+)?COMMA\b", re.I)
# #4462: a PICTURE character-string (its `.` and `,` are editing symbols, never a literal's decimal point)
_PICTURE = re.compile(r"(?<![\w-])PIC(?:TURE)?(?:\s+IS)?\s+\S+", re.I)
# #4272: PIC / PICTURE [IS] at the end of a line whose character-string sits on the next line
_PICTURE_DANGLE = re.compile(r"(?<![\w-])PIC(?:TURE)?(?:\s+IS)?\s*$", re.I)
# #4462: under DECIMAL-POINT IS COMMA, a numeric literal's decimal point: a comma between digits (a separator comma
# is followed by a space), and a point between digits (which the clause makes no decimal point)
_COMMA_POINT = re.compile(r"(?<![\w.,-])[+-]?\d+(,)\d+(?![\w-]|[.,]\d)")
_POINT_POINT = re.compile(r"(?<![\w.,-])[+-]?\d+\.\d+(?![\w-]|[.,]\d)")
# #4462: an IDMS program (CA IDMS / IDMS-DC, the DMLC precompiler's input): its ENVIRONMENT DIVISION's IDMS-CONTROL
# SECTION (PROTOCOL. MODE IS IDMS-...) or its DATA DIVISION's SCHEMA SECTION (DB subschema WITHIN schema)
# #4664, #4272: national / DBCS / UTF-8 data and literals, which the translator lays out and reads as one byte a
# character (a PIC N / G item is two bytes a character, PIC U is variable UTF-8, a N'..' / G'..' / NX'..' / U'..'
# literal is national / DBCS / UTF-8 data): refused by name, never read as text.
_NATIONAL_USAGE = re.compile(r"(?<![\w-])(?:NATIONAL|DISPLAY-1|UTF-8)(?![\w-])", re.I)
_NATIONAL_CLASS = re.compile(r"(?<![\w-])IS\s+(?:NOT\s+)?(DBCS|KANJI)(?![\w-])", re.I)
_NATIONAL_LITERAL = re.compile(r"(?<![\w-])(?:NX|GX|UX|N|G|U)(?=['\"])", re.I)
_SO_SI = re.compile(
    "[\x0e\x0f]"
)  # shift-out / shift-in: the bytes that delimit a DBCS name or literal in EBCDIC source

_IDMS = re.compile(r"^\s*(?:IDMS-CONTROL\s+SECTION|SCHEMA\s+SECTION)\s*\.|\bMODE\s+IS\s+IDMS(?:-DC|-CICS)?\b", re.I)


def _outside_literals(text: str) -> str:
    """`text` with each literal's content blanked (its quotes kept)."""
    out, quote = [], None
    for ch in text:
        if quote is None:
            quote = ch if ch in "'\"" else None
            out.append(ch)
        elif ch == quote:
            quote = None
            out.append(ch)
        else:
            out.append(" ")
    return "".join(out)


_NATIONAL_WORD = re.compile(rb"(?<![0-9A-Za-z\x80-\xff-])[0-9A-Za-z\x80-\xff-]*[\x80-\xff][0-9A-Za-z\x80-\xff-]*")


def ascii_for_grammar(src: bytes) -> bytes:
    """#4664: `src` (one byte a character, Latin-1) handed to the tree-sitter COBOL grammar, which reads ASCII words only:
    each single-byte national letter (a byte beyond ASCII: `BETRÄGE`, cp273 / cp277 / cp278) becomes `9` in a word
    that holds an ASCII letter, and `a` in a word of national letters alone -- a column for a column, so every node's
    text is still cut from the real source. A digit, never a letter: `ÄLL` read as `aLL` would be the keyword ALL, and
    `ÄND` the operator AND (a word starting with a digit is a COBOL word: `0000-MAIN`)."""

    def word(m: re.Match) -> bytes:
        w = m.group(0)
        return re.sub(rb"[\x80-\xff]", b"9" if re.search(rb"[A-Za-z]", w) else b"a", w)

    return _NATIONAL_WORD.sub(word, src)


def _national_pic(pic: str) -> str | None:
    """#4664, #4272: whether `pic` (a PICTURE character-string) carries a national / DBCS (N, G) or UTF-8 (U) symbol."""
    syms = set(re.sub(r"\(\d+\)", "", pic).upper())
    if syms & set("NG"):
        return f"the PICTURE {pic} (a national / DBCS item)"
    if "U" in syms:
        return f"the PICTURE {pic} (a UTF-8 / national item)"
    return None


# #11114: the one national data entry that is modelled, on one line: `PIC N [USAGE [IS]] NATIONAL.`, one character (register X86).
# layout holds it to an elementary 01 / 77, and gen to a closed list of statements.
_NATIONAL_ITEM = re.compile(
    r"(?<![\w-])PIC(?:TURE)?(?:\s++IS)?\s++N(?:\(1\))?\s++(?:USAGE\s++(?:IS\s++)?)?NATIONAL(?=\s*+\.)", re.I
)


def _national_data(bare: str) -> str | None:
    """#4664, #4272: what national / DBCS / UTF-8 data `bare` (a line without its literals' content or its comment)
    declares, or None: a PICTURE with an N, G or U symbol, USAGE NATIONAL / DISPLAY-1 / UTF-8, IS [NOT] DBCS / KANJI,
    or a N / NX / G / GX / U / UX literal. #11114: a `PIC N USAGE NATIONAL` entry (_NATIONAL_ITEM) is not one."""
    bare = _NATIONAL_ITEM.sub(lambda m: " " * len(m.group(0)), bare)
    for m in _PICTURE.finditer(bare):
        why = _national_pic(m.group(0).split()[-1].rstrip("."))
        if why is not None:
            return why
    bare = _PICTURE.sub(lambda m: " " * len(m.group(0)), bare)
    use = _NATIONAL_USAGE.search(bare)
    if use is not None:
        return f"USAGE {use.group(0).upper()}"
    cls = _NATIONAL_CLASS.search(bare)
    if cls is not None:
        return f"the {cls.group(1).upper()} class condition (national / DBCS data)"
    lit = _NATIONAL_LITERAL.search(bare)
    if lit is not None:
        return f"the {lit.group(0).upper()} literal (national data)"
    return None


def unmodelled(lines: list[Line]) -> str | None:
    """#4462: why the translator cannot read `lines` (a refusal by name, before the parser), or None.

    - A character beyond Latin-1 (national / DBCS text: a Kanji name or literal, an ideographic space, a PIC G
      literal; estate-crucible KYUY): the translator lays records out, and hands the parser its text, in one byte a
      character. It had raised UnicodeEncodeError; a DBCS estate is refused, never laid out wrong.
    - #4664: national / DBCS DATA that needs no wide character to be seen: a PICTURE with N or G, USAGE NATIONAL /
      DISPLAY-1, a N / NX / G / GX / U / UX literal, and the shift-out / shift-in bytes (X'0E' / X'0F') that delimit a
      DBCS name or literal in EBCDIC source. Each was read as one byte a character (a PIC N item is two); refused by name.
      A single-byte national letter in a name (`BETRÄGE`) is modelled instead (ascii_for_grammar).
    - #4462: under DECIMAL-POINT IS COMMA (modelled: comma_literals, Item.decimal_comma), a numeric literal written
      with a decimal POINT (`1.5`): the clause makes `,` the decimal point, so it is no number the compiler reads.
    - #4462: IDMS (IDMS-CONTROL SECTION, SCHEMA SECTION; estate-crucible LOAN LNIDMS01): its DML (BIND RUN-UNIT,
      READY, OBTAIN CALC, FINISH, DC RETURN) and subschema records are not modelled, so the program is refused by name
      (#4532 tracks IDMS support), never parsed as COBOL with holes.
    - #4523: the control characters U+001E and U+001F, which the grammar is handed for a doubled `""` and a hex
      literal's `X"` (as_fixed_rows), and U+001D, which it is handed for a wide character in a literal (`narrowed`).

    #4272: not refused here -- a character beyond Latin-1 in a `*>` comment (no parser reads it), or inside an
    alphanumeric literal of the PROCEDURE DIVISION (a UTF-8 em dash in `MOVE 'Conto — bloccato' TO MSG`): its
    bytes and length are what the source's transfer to a single-byte code page made of it, so the statement holding
    it is a hole by name (`narrowed`, gen.WIDE_WHY) and the rest of the program translates. A VALUE (it lays storage
    out) and a national / DBCS literal (N'...', G'...', NX'...', U'...': national data, #4272) stay refused here.

    The IDENTIFICATION DIVISION's paragraphs after PROGRAM-ID (AUTHOR, REMARKS ...) are free text no parser reads."""
    in_id = in_proc = pending_pic = False
    comma = decimal_comma(lines)
    for ln in lines:
        head = ln.text.lstrip().upper()
        if re.match(r"(?:IDENTIFICATION|ID)\s+DIVISION\b", head):
            in_id, in_proc, pending_pic = True, False, False
        elif re.match(r"(?:ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b", head):
            in_id, in_proc, pending_pic = False, head.startswith("PROCEDURE"), False
        elif in_id and not head.startswith("PROGRAM-ID"):
            continue
        ctl = next((c for c in (QQ, HX, WIDE) if c in ln.text), None)
        if ctl is not None:  # #4523, #4462, #4272: a character the grammar is handed for `""` / `X"` / a wide one
            return f"{Path(ln.file).name}:{ln.line}: the control character U+{ord(ctl):04X} is not modelled"
        wide = next((c for c in _wide_chars(ln.text, in_proc) if c[1] == "refused"), (None,))[0]
        if wide is not None:
            return (f"{Path(ln.file).name}:{ln.line}: national / DBCS text ({wide!r}, U+{ord(wide):04X}) is not modelled: the "
                    "translator reads a single-byte code page")  # fmt: skip
        bare = _outside_literals(ln.text[: comment_at(ln.text)])  # (#4272: a `*>` comment is no name)
        shift = _SO_SI.search(ln.text[: comment_at(ln.text)])
        if shift is not None:
            return (f"{Path(ln.file).name}:{ln.line}: shift-out / shift-in (U+{ord(shift.group(0)):04X}) delimits DBCS text in "
                    "a name or literal: not modelled (national / DBCS text, #4664)")  # fmt: skip
        if pending_pic and bare.strip():  # #4272: PIC / PICTURE [IS] on the previous line, character-string on this one
            rest = re.sub(r"^IS\s+", "", bare.lstrip(), flags=re.I)
            tok = rest.split()[0].rstrip(".") if rest.split() else ""
            pending_pic = False
            why = _national_pic(tok)
            if why is not None:
                return f"{Path(ln.file).name}:{ln.line}: {why} is not modelled (national / DBCS data, #4664): the translator reads one byte a character"  # fmt: skip
        why = _national_data(bare)
        if why is not None:
            return f"{Path(ln.file).name}:{ln.line}: {why} is not modelled (national / DBCS data, #4664): the translator reads one byte a character"  # fmt: skip
        if _PICTURE_DANGLE.search(bare):
            pending_pic = True
        if _IDMS.search(bare):
            return f"{Path(ln.file).name}:{ln.line}: IDMS DML not supported (an IDMS-DC / DMLC program: {bare.strip()})"
        point = _POINT_POINT.search(_numeric_text(ln.text)) if comma else None
        if point is not None:
            return (f"{Path(ln.file).name}:{ln.line}: the literal {point.group(0)} has a decimal point under "
                    "DECIMAL-POINT IS COMMA: not modelled")  # fmt: skip
    return None


def decimal_comma(lines: list[Line]) -> bool:
    """#4462: whether the program declares SPECIAL-NAMES DECIMAL-POINT IS COMMA (before its DATA DIVISION)."""
    for ln in lines:
        if re.match(r"(?:DATA|PROCEDURE)\s+DIVISION\b", ln.text.lstrip(), re.I):
            return False
        if _DECIMAL_COMMA.search(_outside_literals(ln.text)):
            return True
    return False


def _numeric_text(text: str) -> str:
    """`text` with its literals' content, its `*>` comment and its PICTURE strings blanked (a column for a column):
    where a numeric literal can be."""
    bare = _outside_literals(text[: comment_at(text)]).ljust(len(text))
    return _PICTURE.sub(lambda m: " " * len(m.group(0)), bare)


def comma_literals(lines: list[Line]) -> list[Line]:
    """#4462: under DECIMAL-POINT IS COMMA (estate-crucible DEUT ZINSBER), each numeric literal's decimal comma handed
    to the grammar as a point, a column for a column (`1000,00` -> `1000.00`, `0,5` -> `0.5`), so a VALUE and a
    PROCEDURE DIVISION literal are the numbers cobc reads (a comma between digits is the decimal point; a separator
    comma is followed by a space), never a list of integers. A PICTURE keeps its characters as written: its `,` is
    the decimal point there (layout.Item.decimal_comma, and the runtime's Field.decimalComma). Without the clause,
    `lines` unchanged."""
    if not decimal_comma(lines):
        return lines
    out: list[Line] = []
    for ln in lines:
        text = list(ln.text)
        for m in _COMMA_POINT.finditer(_numeric_text(ln.text)):
            text[m.start(1)] = "."
        out.append(Line("".join(text), ln.file, ln.line, ln.cut))
    return out


def _wide_chars(text: str, in_proc: bool) -> list[tuple[str, str, int]]:
    """#4272: each character beyond Latin-1 in `text`: (the character, where, its index). Where: "comment" (in a `*>`
    comment), "literal" (inside an alphanumeric literal of the PROCEDURE DIVISION, `in_proc`: no N / G / NX / U /
    X prefix), "refused" (anywhere else: a name, a DATA DIVISION literal, a national / DBCS literal)."""
    out: list[tuple[str, str, int]] = []
    end = comment_at(text)
    quote, plain = None, False
    for i, ch in enumerate(text):
        if quote is None and i < end and ch in "'\"":
            quote = ch
            plain = in_proc and not re.search(r"(?<![\w-])(?:N|G|NX|U|X|BX)$", text[:i], re.I)
        elif ch == quote:
            quote = None
        elif ord(ch) > 0xFF:
            out.append((ch, "comment" if i >= end else "literal" if quote is not None and plain else "refused", i))
    return out


def narrowed(lines: list[Line]) -> list[Line]:
    """#4272: `lines` as the grammar can be handed them (one byte a character, after `unmodelled` let them through):
    a character beyond Latin-1 in a `*>` comment written as a space, one inside a PROCEDURE DIVISION alphanumeric
    literal as WIDE (a column for a column: every node keeps its place), so the statement holding the literal is a
    hole by name (gen.WIDE_WHY), never translated with a stand-in byte.

    A survey's what-if only (the cut-literal check off by survey_unmask): a literal cut open at column 72 is read
    with its text past column 72, as if the source were fixed, so the survey sees what the program would hit next."""
    if unmasked("cut-literal"):
        lines = [Line(ln.text + ln.cut.rstrip(), ln.file, ln.line) if ln.cut.strip() and open_literal(ln.text) else ln
                 for ln in lines]  # fmt: skip
    out: list[Line] = []
    in_proc = False
    for ln in lines:
        head = ln.text.lstrip().upper()
        if re.match(r"(?:IDENTIFICATION|ID|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b", head):
            in_proc = head.startswith("PROCEDURE")
        wide = _wide_chars(ln.text, in_proc)
        if not wide:
            out.append(ln)
            continue
        text = list(ln.text)
        for _, where, i in wide:
            text[i] = " " if where == "comment" else WIDE if where == "literal" else text[i]
        out.append(Line("".join(text), ln.file, ln.line))
    return out


# #4459: a COPY anywhere on its line (`01 WS-HEAD.  COPY RPTHDR.`), never inside a literal; its member may be on the
# next line (`COPY` / `UPDCTL.`, joined by `expand`). #5648: the statement rule is the scanner's
# (core.cobol_preprocessor), quoted file literals with an extension included (`COPY "ws-state.cpy".`, #5645)
_PROGRAM_MARK = re.compile(r"^\s*(?:IDENTIFICATION|ID)\s+DIVISION\b|^\s*PROGRAM-ID\b", re.I)


def _copy_match(text: str):
    """The COPY statement in `text` (not inside a literal), or None."""
    return next((c for c in copy_statements(text) if not open_literal(text[: c.start])), None)


def copy_names(lines: list[Line]) -> set[str]:
    """The members the COPY statements of `lines` name (each form `expand` reads: after other text, several to a
    line, the member on the next line)."""
    names: set[str] = set()
    texts = [ln.text for ln in lines]
    for i, text in enumerate(texts):
        text = join_copy_alone(texts, i) or text
        names |= {c.member for c in copy_statements(text) if not open_literal(text[: c.start])}
    return names


# #11412: a case's stand-in members
_OVERLAYS = (Path(__file__).resolve().parents[4] / "tests" / "equivalence").resolve()
_SHIPPED_COPY = (Path(__file__).parent / "copy").resolve()  # DFHEIBLK, DFHAID, DFHBMSCA: a fallback, never a rival


def _search_member(name: str, dirs: list[Path], chain: frozenset, where: str, file_name: str = "") -> Path | None:
    """#4461: the one file `COPY name` names in `dirs` (no engine answer). A copybook extension beats a program
    extension (CBSA keeps a program INQCUST.cbl beside its sources and the copybook INQCUST.cpy elsewhere); the
    translator's shipped system members (DFHAID ...) are consulted only where no other directory holds the member.
    The same file reached through several directories is one candidate; several distinct files are CopyAmbiguous.
    #5645: `file_name`, a quoted literal's file as written (`COPY "ws-state.cpy".`), is looked for first."""
    for shipped in (False, True):
        for exts in (COPYBOOK_EXTS, PROGRAM_EXTS):
            found: dict[Path, Path] = {}  # resolved -> as found; one per directory (its first name/extension)
            for d in dirs:
                if (d.resolve() == _SHIPPED_COPY) != shipped:
                    continue
                files = [file_name] if file_name else []
                files += [f"{nm}{ext}" for nm in dict.fromkeys((name, name.lower())) for ext in exts]
                hit = next((d / f for f in files if (d / f).is_file() and (d / f).resolve() not in chain), None)
                if hit is not None:
                    found.setdefault(hit.resolve(), hit)
            if len(found) > 1:
                ordered = sorted(found.values(), key=str)
                try:
                    blobs = {p.read_bytes() for p in found}
                except OSError:
                    blobs = set()
                if len(blobs) == 1:  # #11988: byte-identical copies in two folders resolve unambiguously
                    return ordered[0]
                raise CopyAmbiguous(
                    f"{where}: COPY {name} is ambiguous: no engine resolution decides it and "
                    f"{len(found)} directories hold differing copies: {', '.join(map(str, ordered))}",
                    member=name.upper(),
                    candidates=tuple(ordered),
                )
            if found:
                return next(iter(found.values()))
    return None


_FALLBACK_PRUNE = frozenset({".git", "node_modules", "__pycache__", ".venv", "venv"})
_COPY_EXTS_LOWER = frozenset(e.lower() for e in COPY_EXTS)


class _MemberKey(NamedTuple):
    """Hashable key for `core_expand`: a resolved file path, plus `member` when sliced from an IEBUPDTE unload."""

    path: Path
    member: str = ""


_COBOL_DATA_HEAD = re.compile(r"^(?:0?[1-9]|[1-4]\d|66|77|88)[ \t]++[A-Z0-9@#$-]{1,30}(?=[ \t.]|$)", re.I)
_COBOL_DATA_KW = re.compile(
    r"\b(?:PIC|PICTURE|USAGE|COMP(?:-[1-5])?|COMPUTATIONAL(?:-[1-5])?|BINARY|PACKED-DECIMAL"
    r"|VALUE|VALUES|REDEFINES|OCCURS|INDEXED|POINTER|SYNC|SYNCHRONIZED|JUSTIFIED|BLANK[ \t]++WHEN|SIGN[ \t]++IS)\b",
    re.I,
)
_COBOL_COPY_STMT = re.compile(r"^COPY[ \t]++[A-Z0-9@#$_-]{1,30}[ \t]*+\.", re.I)
_NON_COBOL_LINE = re.compile(
    r"^(?:#include\b|import[ \t]++\w|def[ \t]++\w+\(|class[ \t]++\w+[:({]|<!DOCTYPE|<html|\{[ \t]*+\")",
    re.I,
)


def _is_cobol_copybook_body(text: str) -> bool:
    """#11988: strict body check for fallback-guessed copybooks (`.txt`, `.cbk`, `./ ADD NAME=`, ...).
    Accepts COBOL data description / COPY bodies; rejects programs, prose, and other languages."""
    if not text or not text.strip():
        return False
    has_cobol = False
    for raw_ln in text.splitlines():
        raw_stripped = raw_ln.lstrip(" \t")
        if raw_stripped and _NON_COBOL_LINE.match(raw_stripped):
            return False
        if len(raw_ln) > 6 and raw_ln[6] in "*/Dd":
            continue
        code = raw_ln[7:72] if len(raw_ln) > 7 else raw_ln
        stripped = code.lstrip(" \t")
        if not stripped:
            continue
        if _PROGRAM_MARK.match(code):
            return False
        if _COBOL_COPY_STMT.match(stripped) or (_COBOL_DATA_HEAD.match(stripped) and _COBOL_DATA_KW.search(stripped)):
            has_cobol = True
    return has_cobol


def _iter_estate_files(root: Path) -> Iterator[Path]:
    for base, dirs, files in root.walk() if hasattr(root, "walk") else _os_walk_paths(root):
        dirs[:] = sorted(d for d in dirs if d not in _FALLBACK_PRUNE)
        for fname in sorted(files):
            yield base / fname


def _os_walk_paths(root: Path) -> Iterator[tuple[Path, list[str], list[str]]]:
    import os

    for base, dirs, files in os.walk(root):
        yield Path(base), dirs, files


def _search_fallback_member(
    name: str, root: Path, chain: frozenset, where: str, engine: EngineCopies
) -> tuple[Path, list[Line] | None, dict[str, str]] | None:
    """#11988: when a COPY finds nothing in normal resolution, search `root` for:
      1. any text file with stem `name` (e.g. `.txt`, `.cbk`, `.cpybk`, `.copybook`, `.mbr`) whose body reads
         as COBOL copybook data (never a program or prose);
      2. a `./ ADD NAME=<name>` slice inside an IEBUPDTE unload file whose body reads as COBOL copybook data.
    Returns `(path, preloaded_lines_or_None, guess_metadata)` or None; raises CopyAmbiguous on differing duplicates
    or UndeclaredEbcdicRefused on raw undeclared EBCDIC bytes."""
    want = name.upper()
    # Phase 1: standalone file with any non-standard extension whose stem / PDS member name matches `want`.
    file_hits: dict[Path, tuple[Path, bytes]] = {}
    for cand in _iter_estate_files(root):
        if cand.resolve() in chain:
            continue
        ext = cand.suffix.lower()
        pds = pds_member_name(cand.name)
        matches_name = (pds is not None and pds[1] == want) or (
            ext not in _COPY_EXTS_LOWER and cand.stem.upper() == want
        )
        if not matches_name:
            continue
        try:
            raw = cand.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        src = read_source(cand, declared=engine.page(cand))
        if src.ebcdic_undeclared:
            raise UndeclaredEbcdicRefused(
                f"{where}: COPY {name}: {engine.rel(cand)} holds raw EBCDIC bytes with no declared code page "
                "(pass --source-encoding, e.g. cp037 or cp500)"
            )
        if _is_cobol_copybook_body(src.text):
            file_hits.setdefault(cand.resolve(), (cand, raw))
    if len(file_hits) > 1:
        ordered = sorted((p for p, _ in file_hits.values()), key=str)
        if len({raw for _, raw in file_hits.values()}) > 1:
            raise CopyAmbiguous(
                f"{where}: COPY {name} is ambiguous across fallback candidates: {', '.join(map(str, ordered))}",
                member=want,
                candidates=tuple(ordered),
            )
        chosen = ordered[0]
        return chosen, None, {"member": want, "kind": "extension", "extension": chosen.suffix.lower()}
    if file_hits:
        chosen = next(iter(file_hits.values()))[0]
        return chosen, None, {"member": want, "kind": "extension", "extension": chosen.suffix.lower()}

    # Phase 2: IEBUPDTE `./ ADD NAME=<want>` sequential unload file.
    unload_hits: list[tuple[Path, int, list[str]]] = []
    for cand in _iter_estate_files(root):
        try:
            raw = cand.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        if b"./" not in raw:
            continue
        src = read_source(cand, declared=engine.page(cand))
        if src.ebcdic_undeclared:
            continue
        members = iebupdte_members(src.text)
        if want not in members:
            continue
        start_line, mlines = members[want]
        if _is_cobol_copybook_body("\n".join(mlines)):
            unload_hits.append((cand, start_line, mlines))
    if len(unload_hits) > 1:
        distinct = {"\n".join(mlines) for _, _, mlines in unload_hits}
        if len(distinct) > 1:
            ordered = sorted({p for p, _, _ in unload_hits}, key=str)
            raise CopyAmbiguous(
                f"{where}: COPY {name} is ambiguous across IEBUPDTE unload files: {', '.join(map(str, ordered))}",
                member=want,
                candidates=tuple(ordered),
            )
    if unload_hits:
        cand, start_line, mlines = sorted(unload_hits, key=lambda t: str(t[0]))[0]
        parsed = logical_lines(mlines, str(cand), member=True)
        shifted = [
            Line(ln.text, str(cand), ln.line + start_line - 1, ln.cut, ln.lost, ln.lost_after, ln.lost_joined, want)
            for ln in parsed
        ]
        return cand, shifted, {"member": want, "kind": "iebupdte", "extension": ""}
    return None


def expand(lines: list[Line], dirs: list[Path], depth: int = 0, chain: frozenset = frozenset(),
           engine: EngineCopies | None = None, expanded_names: set[str] | None = None) -> list[Line]:  # fmt: skip
    """COPY statements replaced by their members' lines (recursively; core.cobol_preprocessor.expand); REPLACING
    ==a== BY ==b== and word-for-word `a BY b` applied. A member found nowhere raises CopyNotFound. `engine` (#4468):
    each COPY in an estate file takes the member the engine resolved (CopyUnresolved where it resolved none or
    several); without it, and for a member outside the estate, the first of `dirs` holding it. `expanded_names`
    collects the program's own members."""
    own = str(engine.program) if engine is not None else None
    preloaded: dict[_MemberKey, list[Line]] = {}

    def resolve(ln: Line, m, where: str, seen: frozenset) -> _MemberKey | None:
        name = m.member
        seen_paths = frozenset(k.path if isinstance(k, _MemberKey) else k for k in seen)
        member = engine.member(ln.file, name, m.library or None, where) if engine is not None else None
        if member is not None and engine is not None and engine.in_estate(member):
            # #11412: a member the repo's own overlays (`@repo/tests/equivalence/...` in a case's copy_dirs) lay over the
            # estate's is the one the oracle compiled: the compiler's first directory wins, not the scan's estate member
            lay = [d for d in dirs if d.resolve().is_relative_to(_OVERLAYS)]
            over = _search_member(name, lay, seen_paths, where, m.file_name) if lay else None
            if over is not None and over.resolve() != member.resolve() and over.resolve() not in seen_paths:
                return _MemberKey(over)
        if member is not None and member.resolve() in seen_paths:
            raise CopyNotFound(f"{where}: COPY {name} resolves to {member}, which is being expanded already")
        if member is None:
            member = _search_member(name, dirs, seen_paths, where, m.file_name)
            if (
                member is None
                and engine is not None
                and engine.allow_guess
                and (engine.rel(Path(ln.file)), name) not in engine.gaps
            ):
                guessed = _search_fallback_member(name, engine.root, seen_paths, where, engine)
                if guessed is not None:
                    gpath, glines, gmeta = guessed
                    if gmeta not in engine.guesses:
                        engine.guesses.append(gmeta)
                    if glines is not None:
                        vkey = _MemberKey(gpath.resolve(), name)
                        if vkey in seen:
                            raise CopyNotFound(
                                f"{where}: COPY {name} resolves to {gpath}#{name}, which is being expanded already"
                            )
                        preloaded[vkey] = glines
                        return vkey
                    return _MemberKey(gpath)
            if member is None and not unmasked("missing-copybook"):  # (a survey's what-if only: survey_unmask)
                raise CopyNotFound(f"{where}: COPY {name} found in none of {[str(d) for d in dirs]}")
            if member is not None and engine is not None and engine.in_estate(Path(ln.file)):
                engine.unresolved(ln.file, name, member, where)
        return _MemberKey(member) if member is not None else None

    def load(key: _MemberKey, where: str, m) -> list[Line]:
        if key.member:
            return [
                Line(b.text, b.file, b.line, b.cut, b.lost, b.lost_after, b.lost_joined, b.member)
                for b in preloaded[key]
            ]
        body = logical_lines(_raw_lines(key.path, engine), str(key.path), member=True)
        if any(_PROGRAM_MARK.match(b.text) for b in body):
            # #4460: a program, not a copybook: splicing it in would give the includer another program's records
            raise CopyNotFound(f"{where}: COPY {m.member} resolves to {key.path}, which is a program "
                               "(IDENTIFICATION DIVISION / PROGRAM-ID), not a copybook")  # fmt: skip
        return body

    def seen_top(ln: Line, name: str) -> None:
        if ln.file == own and expanded_names is not None:
            expanded_names.add(name)

    def _ident(key: _MemberKey) -> _MemberKey:
        return key if key.member else _MemberKey(key.path.resolve())

    return core_expand(lines, resolve, load, depth=depth, chain=chain, make=Line,
                       on_copy=seen_top if engine is not None else None, nesting_error=CopyNotFound,
                       identity=_ident)  # fmt: skip


def program_lines(program: Path, dirs: list[Path], engine: EngineCopies | None = None) -> list[Line]:
    """The whole program, expanded. `engine` (#4468): every COPY in an estate file takes the member the engine
    resolved; refused (CopyUnresolved) where the engine resolved none or several, or a member it resolved for the
    program is never expanded (#4459)."""
    if engine is not None and engine.program != program:
        engine = engine.with_program(program)
    names: set[str] = set()
    raw = _raw_lines(program, engine)
    if not unmasked("cics-macro-level"):
        raw = assembler_lowered(raw, str(program), [program.parent, *dirs])
    check_cobol(raw, str(program))
    own = logical_lines(raw, str(program), keep_replace=True)
    # #5121: named before COPY expansion, so a macro-level program's missing DFHCSADS / DFHTCADS is not `missing copybook`
    why = None if unmasked("cics-macro-level") else assembler_refusal(raw, str(program)) or macro_level(own)
    if why:
        raise MacroLevelCics(why)
    out = expand(own, [program.parent, *dirs],
                 chain=frozenset({program.resolve()}), engine=engine, expanded_names=names)  # fmt: skip
    if engine is not None:
        engine.check_all_expanded(names)
    return REPLACE.apply(out)  # #8412: the REPLACE statement, after COPY ... REPLACING, as IBM orders them


def assembler_refusal(raw: list[str], file: str) -> str | None:
    """#5121: why a file that is no COBOL program (no PROGRAM-ID, no DIVISION) but a CICS Assembler program is refused, or None."""
    if any(re.search(r"\bPROGRAM-ID\b|\bDIVISION\b", t, re.I) for t in raw):  # (a COBOL member: no assembler)
        return None
    hits = assembler_hits(raw)
    # a bare `EXEC CICS` is also what a COBOL member's text looks like: it counts only in an assembler file
    if Path(file).suffix.lower() not in ASSEMBLER_SUFFIXES:
        hits = [h for h in hits if h.what != "EXEC CICS"]
    return refusal_text(hits[0], Path(file).name) if hits else None


_BATCH_CSECT = re.compile(r"(?mi)^\S+\s+(?:CSECT|START)\b")


def assembler_lowered(raw: list[str], file: str, copy_dirs: list[Path] | None = None) -> list[str]:
    """#5859 / #4510: a command-level CICS assembler program (DFHEIENT) or batch CALLable CSECT program read as the
    COBOL program the HLASM front end lowers it to (det/hlasm.py). CICS assembler outside the subset raises
    MacroLevelCics (refusal_map.json shape); non-CICS assembler outside the subset is returned as-is."""
    if Path(file).suffix.lower() not in ASSEMBLER_SUFFIXES:
        return raw
    if any(re.search(r"\bPROGRAM-ID\b|\bDIVISION\b", t, re.I) for t in raw):
        return raw
    cics_refusal = assembler_refusal(raw, file)
    if cics_refusal is not None:
        hits = assembler_hits(raw)
        if any(h.family != FAMILY_ASSEMBLER for h in hits):  # (macro-level calls: era 0, no front end)
            return raw
        try:
            return hlasm.lower_text("\n".join(raw), file, copy_dirs=copy_dirs).splitlines()
        except hlasm.Refused as e:  # (refusal_text's shape: refusal_map.json and cics_census.error_key match it)
            raise MacroLevelCics(
                f"{Path(file).name}:{hits[0].line}: {FAMILY_ASSEMBLER} not supported ({hits[0].what}): outside the HLASM "
                f"lowering's subset (#5859): {e}; named and refused, never translated"
            ) from None
    text = "\n".join(raw)
    if not _BATCH_CSECT.search(text):
        return raw
    try:
        return hlasm.lower_text(text, file, copy_dirs=copy_dirs).splitlines()
    except hlasm.Refused:
        return raw


class UnitRefused(ValueError):
    """#4462: a program of a multi-program source the translator does not read on its own (a nested program that
    can see its container's GLOBAL items; END PROGRAM markers that do not nest)."""


@dataclass
class Unit:
    """#4462: one program of a source: its name (PROGRAM-ID's, upper case, unquoted), its own lines (from its
    IDENTIFICATION DIVISION up to its END PROGRAM, without the programs nested in it or the END PROGRAM markers) and
    the program containing it (None: an outermost program, the first or one compiled after it in a batch)."""

    name: str
    lines: list[Line]
    parent: str | None = None


_HEADER = re.compile(r"^\s*(?:IDENTIFICATION|ID)\s+DIVISION\s*\.", re.I)
_PROGRAM_ID = re.compile(r"^\s*PROGRAM-ID\s*\.?\s*(?:(['\"]?)([A-Z0-9#@$-]+)\1)?", re.I)
_END_PROGRAM = re.compile(r"^\s*END\s+PROGRAM\s+(['\"]?)([A-Z0-9#@$-]+)\1\s*\.?\s*$", re.I)


def program_units(lines: list[Line]) -> list[Unit]:
    """#4462: the programs of an expanded source, in source order (estate-crucible PAYMAIN: PAYCALC nested in it,
    PAYRPT batch-compiled after its END PROGRAM). A program begins at its IDENTIFICATION DIVISION (or a PROGRAM-ID
    with none before it); one beginning while another is open is nested in it; END PROGRAM closes the innermost open
    program, which it must name. A source of one program is one Unit holding `lines` as they are."""
    units: list[Unit] = []
    stack: list[Unit] = []
    pending: list[Line] = []  # an IDENTIFICATION DIVISION header, its PROGRAM-ID still to come
    want_name: Unit | None = None  # `PROGRAM-ID.` with its name on the next line
    for ln in lines:
        if want_name is not None:
            m = re.match(r"\A\s*(['\"]?)([A-Z0-9#@$-]+)\1", ln.text, re.I)
            want_name.name, want_name = (m.group(2).upper() if m else "?"), None
            stack[-1].lines.append(ln)
            continue
        if _HEADER.match(ln.text):
            pending.append(ln)
            continue
        pid = _PROGRAM_ID.match(ln.text)
        if pid:
            u = Unit(pid.group(2).upper() if pid.group(2) else "?", [*pending, ln], stack[-1].name if stack else None)
            pending = []
            if not pid.group(2):
                want_name = u
            units.append(u)
            stack.append(u)
            continue
        if pending:  # a header with no PROGRAM-ID after it: no program boundary the units can be cut at
            return [Unit(units[0].name if units else "?", lines)]
        end = _END_PROGRAM.match(ln.text)
        if end:
            name = end.group(2).upper()
            if not stack or stack[-1].name != name:
                raise UnitRefused(f"{Path(ln.file).name}:{ln.line}: END PROGRAM {name} closes no open program of "
                                  f"that name ({', '.join(u.name for u in stack) or 'none open'})")  # fmt: skip
            stack.pop()
            continue
        if not stack:
            if not units:  # text before any program (no IDENTIFICATION DIVISION / PROGRAM-ID): one unit, as read
                return [Unit("?", lines)]
            raise UnitRefused(f"{Path(ln.file).name}:{ln.line}: text after END PROGRAM {units[-1].name}, outside "
                              "any program")  # fmt: skip
        stack[-1].lines.append(ln)
    if len(units) <= 1 or pending:
        return [Unit(units[0].name if units else "?", lines)]
    return units


_GLOBAL = re.compile(r"\bGLOBAL\b", re.I)


def program_unit(lines: list[Line], name: str | None = None) -> list[Line]:
    """#4462: the lines of one program of a source (`name`: its PROGRAM-ID; None: the first). A nested program whose
    containers declare GLOBAL items (or files) is refused: it can name them, and its own lines do not hold them."""
    if lines and not any(_PROGRAM_ID.match(ln.text) for ln in lines):
        raise UnitRefused(f"{Path(lines[0].file).name}: no PROGRAM-ID: a member to be copied, not a program")
    units = program_units(lines)
    want = units[0].name if name is None else name.upper()
    unit = next((u for u in units if u.name == want), None)
    if unit is None:
        raise UnitRefused(f"no program {want} in the source (it holds {', '.join(u.name for u in units)})")
    by_name = {u.name: u for u in units}
    parent = unit.parent
    while parent is not None:
        up = by_name[parent]
        hit = next((ln for ln in up.lines if _GLOBAL.search(_outside_literals(ln.text))), None)
        if hit is not None:
            raise UnitRefused(f"{Path(hit.file).name}:{hit.line}: {unit.name} is nested in {up.name}, which declares "
                              "GLOBAL items: a nested program's view of its container's GLOBAL data is not modelled")  # fmt: skip
        parent = up.parent
    return unit.lines


def several_programs(lines: list[Line]) -> str | None:
    """#4462: why `lines` cannot be read as one program (they hold several: each is read on its own, program_unit),
    or None."""
    try:
        units = program_units(lines)
    except UnitRefused as e:
        return str(e)
    if len(units) > 1:
        return (f"several programs in one source ({', '.join(u.name for u in units)}): each is translated on its own "
                "(det.source.program_unit)")  # fmt: skip
    return None


def engine_copies_from_ticket(project: Path, program: Path, strict: bool = False) -> EngineCopies | None:
    """#4468: the engine's resolution of `program`'s COPYs from the port ticket the generator wrote for it
    (ai_agent_jobs/*_port_ticket.json, repo-relative): the skeleton's `copy_edges` (every estate file the program's
    COPYs reach, with library-names) and its gaps and collisions; a ticket without them (written before #4468): the
    program's own copybooks. None where no ticket names the program (the translator then searches `dirs`).
    `copy_pages` (#4462): the code pages the scan decoded the program and its members with. `strict` (#4486):
    refuse a SYSLIB collision instead of taking the first library's member (EngineCopies.strict)."""
    jobs = project / "ai_agent_jobs"
    if not jobs.is_dir():
        return None
    target = program.resolve().as_posix()
    import json

    for t in sorted(jobs.glob("*_port_ticket.json")):
        try:
            doc = json.loads(t.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        src = doc.get("source") or {}
        rel = (src.get("program") or {}).get("file")
        if not rel or not target.endswith("/" + rel.replace("\\", "/")):
            continue
        root = Path(target[: -len(rel) - 1])
        facts = (doc.get("facts") or {}).get("program") or {}
        edges = facts.get("copy_edges")
        if edges is None:
            edges = {rel: [c.get("file") or "" for c in src.get("copybooks") or [] if c.get("file")]}
        return EngineCopies.of(program, root, edges, [tuple(g) for g in facts.get("copy_gaps") or []],
                               [tuple(c) for c in facts.get("copy_collisions") or []],
                               facts.get("copy_pages"), strict)  # fmt: skip
    return None


def as_fixed(lines: list[Line]) -> str:
    """The lines as fixed-format source again (for a parser): seven blank columns, then the text."""
    return as_fixed_rows(lines)[0]


def as_fixed_rows(lines: list[Line]) -> tuple[str, list[int]]:
    """as_fixed's text, and for each of its rows the index in `lines` it came from. A line longer than columns
    8-72 (a joined continuation) is wrapped back into fixed form (#4412): split at a space outside literals, or a
    literal open at column 72 continued on the next row ('-' in column 7, the quote again in column 10). The
    grammar fails on a line run past column 72; `unwrap` joins the continued literal again. #4523: the grammar
    continues a literal only in quotation marks, so a wrapped line's apostrophe literals are written in them (same
    value), and reads `""` inside one only as QQ (`_grammar_literals`); #4462: it continues no hex literal, so a
    wrapped line's X"C1C2" is written "<HX>C1C2" (`unwrap` restores it); an EXEC block's line keeps its own text (in
    SQL an apostrophe is a string, a quotation mark a name)."""
    out: list[str] = []
    rows: list[int] = []
    in_exec = False
    for k, ln in enumerate(lines):
        bare = _outside_literals(ln.text)
        opens = _EXEC.search(bare)
        # SQL / CICS text keeps its own quote style (the grammar never reads it: blanked, or a placeholder CALL)
        code = ln.text if in_exec or opens else _grammar_literals(ln.text, apostrophes=len(ln.text) > TEXT_WIDTH)
        wrapped = wrap_fixed(code) if len(code) > TEXT_WIDTH else [FIXED_LEAD + code]
        for row in wrapped:
            out.append(row + "\n")
            rows.append(k)
        if opens or in_exec:
            in_exec = not _END_EXEC.search(bare[opens.end() :] if opens else bare)
    return "".join(out), rows


_EXEC = re.compile(r"\bEXEC(?:UTE)?\s+(?:CICS|SQL|DLI)\b", re.I)
_END_EXEC = re.compile(r"\bEND-EXEC\b", re.I)


def _grammar_literals(text: str, apostrophes: bool) -> str:
    """`text` with each quotation-mark literal's doubled `""` written QQ, and (`apostrophes`) each apostrophe
    literal written in quotation marks, its value unchanged (`''` undoubled, a `"` written QQ): the grammar continues
    a literal only in quotation marks, and every reader of a literal takes its delimiter from its first character
    (expr._unquote, layout._one). An unterminated literal is kept as it is. #4462: a hex literal's `x` is written
    `X` (the grammar reads no x'00': GenApp lgtestc1's INSPECT ... REPLACING ALL x'00' BY x'40')."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        q = text[i]
        hexa = (q in "'\"" and len(out) > 0 and out[-1] in ("x", "X")
                and not re.match(r"[\w-]", out[-2][-1:] if len(out) > 1 else " "))  # fmt: skip
        if hexa:
            out[-1] = "X"
        if q not in "'\"" or (q == "'" and not apostrophes):
            if q == "'":  # an apostrophe literal kept: copied whole (a `"` inside it is its own)
                j = i + 1
                while j < n and not (text[j] == "'" and text[j + 1 : j + 2] != "'"):
                    j += 2 if text[j] == "'" else 1
                out.append(text[i : j + 1])
                i = j + 1
                continue
            out.append(q)
            i += 1
            continue
        j, value = i + 1, []
        while j < n:
            if text[j] == q:
                if text[j + 1 : j + 2] != q:
                    break
                j += 1
            value.append(text[j])
            j += 1
        if j >= n:  # unterminated: as it is
            out.append(text[i:])
            break
        if (
            hexa and apostrophes
        ):  # #4462: X'C1C2' -> "<HX>C1C2", a literal the grammar continues (`unwrap` restores X"C1C2")
            out[-1] = '"' + HX
        else:
            out.append('"')
        out.append("".join(value).replace('"', QQ) + '"')
        i = j + 1
    return "".join(out)


def unwrap(text: str) -> str:
    """Parser text with as_fixed_rows' literal continuations joined again (a continued literal's own text), and its
    stand-ins (QQ, HX) back as `""` and `X"`."""
    return join_wrapped(text).replace(QQ, '""').replace('"' + HX, 'X"')


# #4462: the COBOL-74 / OS/VS alphabet clause, `alphabet-name IS {literal ... | STANDARD-1 | NATIVE ...}` with no
# ALPHABET keyword (IBM OS/VS COBOL; DSF PLUKKFR's `IDIOT IS 'ABCDEFGHIJKLMNOPQRSTUVWXYZÆØÅ'`)
_SPECIAL_NAMES = re.compile(r"^\s*SPECIAL-NAMES\s*\.", re.I)
_SPECIAL_TOKEN = re.compile(r"'[^']*'?|\"[^\"]*\"?|[A-Z0-9][A-Z0-9-]*|\S", re.I)
_ALPHABET_NAMED = {"STANDARD-1", "STANDARD-2", "NATIVE", "EBCDIC", "ASCII"}
# words before IS that never name an alphabet: other clauses' (CURRENCY SIGN IS '$', CLASS c IS 'A' THRU 'Z',
# ALPHABET a FOR ALPHANUMERIC IS ...); an alphabet already introduced by ALPHABET
_NOT_ALPHABET_NAMES = {"CURRENCY", "SIGN", "DECIMAL-POINT", "ALPHANUMERIC", "NATIONAL", "SYMBOLIC", "CHARACTERS"}
_NOT_AFTER = {"ALPHABET", "CLASS", "CURRENCY", "SYMBOLIC", "CHARACTERS"}


def alphabet_keywords(lines: list[Line]) -> list[Line]:
    """#4462: `lines` with ALPHABET written before each alphabet clause of SPECIAL-NAMES that has none (the OS/VS
    COBOL form IBM's compilers accept; the grammar and program.alphabets read only `ALPHABET name IS ...`). A clause
    is an alphabet when a name not introduced by another clause's word is followed by IS and a literal or STANDARD-1
    / STANDARD-2 / NATIVE / EBCDIC / ASCII (a mnemonic, `C01 IS KANAL-1`, is followed by a name). Other lines are
    the same objects."""
    out = list(lines)
    k = next((i for i, ln in enumerate(lines) if _SPECIAL_NAMES.match(ln.text)), None)
    if k is None:
        return out
    toks: list[tuple[int, int, str]] = []  # (line index, column, token) up to the paragraph's period
    first = True
    for i in range(k, len(lines)):
        text = lines[i].text
        start = _SPECIAL_NAMES.match(text).end() if first else 0  # type: ignore[union-attr]
        first = False
        ended = False
        for m in _SPECIAL_TOKEN.finditer(text, start):
            if m.group(0) == ".":
                ended = True
                break
            toks.append((i, m.start(), m.group(0)))
        if ended:
            break
    inserts: dict[int, list[int]] = {}
    for j in range(len(toks) - 2):
        w, nxt, obj = toks[j][2].upper(), toks[j + 1][2].upper(), toks[j + 2][2]
        if nxt != "IS" or not w[:1].isalpha() or w in _NOT_ALPHABET_NAMES:
            continue
        if j > 0 and toks[j - 1][2].upper() in _NOT_AFTER:
            continue
        if obj[:1] in "'\"" or obj.upper() in _ALPHABET_NAMED:
            inserts.setdefault(toks[j][0], []).append(toks[j][1])
    for i, cols in inserts.items():
        text = lines[i].text
        for c in sorted(cols, reverse=True):
            text = text[:c] + "ALPHABET " + text[c:]
        out[i] = Line(text, lines[i].file, lines[i].line)
    return out


# #4462: LABEL RECORD ARE / LABEL RECORDS IS (IBM accepts IS or ARE with either; the grammar wants RECORD IS /
# RECORDS ARE): the optional word dropped, at the same length
_LABEL_RECORDS = re.compile(r"\b(LABEL\s+RECORDS?)(\s+(?:IS|ARE))\b", re.I)


def label_records(text: str) -> str:
    """#4462: `text` with LABEL RECORD[S] IS / ARE written LABEL RECORD[S] and blanks (DSF FO04D1X1's `LABEL RECORD
    ARE STANDARD`), outside literals."""
    bare = _outside_literals(text)
    for m in reversed(list(_LABEL_RECORDS.finditer(bare))):
        text = text[: m.start(2)] + " " * len(m.group(2)) + text[m.end(2) :]
    return text


def bms_copybooks(bms_files: list[Path], out: Path) -> list[str]:
    """The symbolic-map copybooks (gitgalaxy.core.bms_symbolic, the BMS assembler's DSECT layout) of the BMS
    sources, written to `out` as <MAPSET>.cpy -- a build artefact most estates do not check in (CBSA ships none).
    Put `out` after the estate's own copybook directories: a copybook the estate does ship wins."""
    from gitgalaxy.core.bms_screen_fields import bms_screen_fields
    from gitgalaxy.core.bms_symbolic import symbolic_maps

    out.mkdir(parents=True, exist_ok=True)
    made = []
    for f in sorted(bms_files):
        maps = symbolic_maps(bms_screen_fields(read_source(f).text))
        for mapset, text in maps.items():
            # the copybook is the source member's (DFHMAPS names it by the member assembled, not the DFHMSD label):
            # CBSA's BNK1B2M.bms declares mapset BNK1TFM too, and COPY BNK1TFM means BNK1TFM.bms's
            name = f.stem.upper() if len(maps) == 1 else mapset.upper()
            (out / f"{name}.cpy").write_text(text, encoding="utf-8")
            made.append(name)
    return made


def engine_copies_from_ir(ir, rel: str, root: Path, strict: bool = False) -> EngineCopies | None:
    """#4468: the engine's resolution of every COPY the program at `rel` (repo-relative) reaches, from GalaxyIR
    (GalaxyIR.copy_resolution). None: no such file. `strict` (#4486): EngineCopies.strict."""
    if ir.files.get(rel) is None:
        return None
    res = ir.copy_resolution(rel)
    return EngineCopies.of(root / rel, root, res["edges"], [tuple(g) for g in res["gaps"]],
                           [tuple(c) for c in res["collisions"]], ir.copy_pages(rel), strict)  # fmt: skip
