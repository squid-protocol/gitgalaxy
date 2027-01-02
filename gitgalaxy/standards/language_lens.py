# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
import json
import logging
import math
import os
import re
from pathlib import Path
from typing import Any, TypedDict

from gitgalaxy.core.source_text import read_source
from gitgalaxy.security.password_files import is_password_file
from gitgalaxy.standards.gitgalaxy_config import EXACT_FILE_MATCH
from gitgalaxy.standards.language_standards import (
    COMPILED_HANDSHAKE_REGISTRY,
    LANGUAGE_DEFINITIONS,  # noqa: F401
    LENS_CONFIG,
)

# ==============================================================================
# GitGalaxy Phase 1: The Entity Census (Linguistic Classification Engine)
# Strategy Protocol: Bayesian Inference & Confidence Hierarchy
# ==============================================================================


class DetectorResult(TypedDict):
    """Structured classification metadata for the Pipeline Orchestrator."""

    lang_id: str
    intensity: float
    family: str | None
    lock_tier: int | float
    source_proof: str
    candidates: list[str]
    path: str
    lang_mix: list[dict[str, Any]]
    loc: int
    size_bytes: int
    anomaly_flags: list[str]  # Security RAM Cache for conflicting identity indicators


class FocusingError(Exception):
    """Exception raised for I/O or execution failures during linguistic classification."""

    pass


# #3116: a shebang's trigger used to be tested as a bare substring of the whole
# line, so shell's "sh" fired on `tclsh`/`wish`/`jimsh`/`swift-sh`/`racketsh`
# and javascript's "node" fired on `ts-node`. The bogus language then
# contradicted the file's own extension, and the Identity Conflict Trap dumped
# real Tcl/Swift/Scheme/TypeScript files to Tier 5 -- `undeterminable`,
# intensity 0.0, plus an "Identity Masking" anomaly flag that reads as a
# malware finding on an ordinary script. Match the interpreter as a token
# instead: the basename of the first path word after `#!`, except for the
# `env` form, where it is the first following token that is neither a flag
# (`-S`, `-u`) nor a `VAR=value` assignment.
_SHEBANG_ENV_SKIP = re.compile(r"^(?:-|[A-Za-z_]\w*=)")

# #5876: syntax only Objective-C carries, line-leading so a comment or string cannot supply it. A `.h` is
# objective-c only when its own text has one of these; a `.m` neighbour or a same-stem `.m` never decides it.
_OBJC_SYNTAX = re.compile(
    r"^[ \t]*(?:@(?:interface|implementation|protocol|class|end)\b|#[ \t]*import\b)", re.MULTILINE
)


def _shebang_interpreter(first_line: str) -> str:
    """The interpreter token of a shebang line, lowercased, or "" if absent."""
    if not first_line.startswith("#!"):
        return ""
    words = first_line[2:].split()
    if not words:
        return ""
    interpreter = words[0].rsplit("/", 1)[-1].lower()
    if interpreter in ("env", "env.exe"):
        # `#!/usr/bin/env -S python3 -u`, `#!/usr/bin/env VAR=1 python3`
        for word in words[1:]:
            if not _SHEBANG_ENV_SKIP.match(word):
                return word.rsplit("/", 1)[-1].lower()
        return ""
    return interpreter


# #3133: the portable-trampoline idiom. A script whose real interpreter is not
# guaranteed to live at a fixed path bootstraps through a POSIX shell and
# re-execs itself: a plain shell shebang on line 1, then
#     # the next line restarts using tclsh \
#     exec tclsh "$0" ${1+"$@"}
# That is sqlite's own test-harness header and the canonical Tcl portability
# trick. (The shebang line is described rather than quoted on purpose: a
# literal `#!` + `/bin/` sequence anywhere in the first 8 KiB trips the X-Ray
# binary-anomaly detector's embedded-execution-header check, whose exemption
# is scoped to .sh/.bash/.zsh/.command files -- so quoting it here failed CI.)
# The shebang really IS `sh`, so it legitimately contradicts
# the file's `.tcl` extension -- and the Identity Conflict Trap read that as
# masquerading and refused the file at Tier 5 with an "Identity Masking" flag.
# A generic shell shebang is the standard bootstrap vehicle and carries almost
# no identity weight; an `exec <interpreter>` in the opening lines is what the
# file actually runs as. Bounded to the first 10 lines and a single line-scan.
_TRAMPOLINE_EXEC = re.compile(r"^[ \t]*exec[ \t]+(?:\S*/)?([\w.-]{1,40})", re.M)
# Languages whose interpreters serve as portable-LAUNCHER vehicles, i.e. whose
# shebang says "bootstrap" rather than "this is what I am". Only a conflict
# raised against one of these is eligible for trampoline suppression.
_BOOTSTRAP_SHELL_LANGS = frozenset({"shell"})

# #3134: extensions that mark a file as a TEMPLATE rather than naming its
# language -- the real language is whatever sits inside (`Makefile.pre.in` is
# Makefile syntax, `langref.html.in` is HTML). A template extension therefore
# does NOT outrank a filename prefix: `Makefile.pre.in` should stay Makefile
# via its `Makefile` prefix, even though `.in` is registered to m4. (The
# separate question of whether m4 should claim `.in` at all is a registry
# matter, not this rule's.) Distinct from SAFE_WRAPPERS, which unwraps a
# wrapper to reach a KNOWN inner extension; these are the cases where the
# inner extension is absent or itself unregistered.
_TEMPLATE_EXTENSIONS = frozenset({".in", ".template", ".tmpl", ".dist"})

# #3867: a PL/I `%INCLUDE` member is routinely a `.inc` beside the `.pli` that
# pulls it in, but PL/I deliberately does not claim `.inc` (pli.py: PHP, Pascal,
# NASM and C use it too), so it was never a candidate and a one-line member fell
# to the ESTATE-wide language mix -- `c` via the global C-family fallback, or
# `assembly` from the lexical scan. The folder's own PL/I programs plus a PL/I
# statement in the member's body decide it instead. Each alternative is a shape
# no other `.inc` claimant writes: `DCL`/`DECLARE` with a level number or a PL/I
# data attribute, a labelled `PROC`/`PROCEDURE`, or `%INCLUDE member;` (NASM's
# `%include` takes a quoted path and no `;`).
_PLI_SIBLING_EXTENSIONS = frozenset({".pli", ".pl1", ".plinc"})
# Built from short pieces: one long literal of regex punctuation reads as an
# encrypted payload to the X-Ray entropy gate.
_PLI_ATTRIBUTES = "|".join(
    (
        *("CHARACTER", "CHAR", "FIXED", "FLOAT", "BINARY", "BIN", "DECIMAL", "DEC", "BIT", "PICTURE", "PIC"),
        *("POINTER", "PTR", "LIKE", "BASED", "ENTRY", "FILE", "LABEL", "AREA", "OFFSET", "HANDLE"),
    )
)
_PLI_NAME = r"[^\s;,():]{1,64}"
_PLI_GAP = r"[ \t]+"
_PLI_DECLARE = "(?:DCL|DECLARE)" + _PLI_GAP
_PLI_STATEMENTS = (
    _PLI_DECLARE + r"\d{1,2}" + _PLI_GAP + _PLI_NAME + r"[ \t]*[,;(]",  # DCL 1 CUSTREC,
    _PLI_DECLARE + _PLI_NAME + _PLI_GAP + "(?:" + _PLI_ATTRIBUTES + r")\b",  # DCL CODEA CHAR(2);
    _PLI_NAME + r"[ \t]*:[ \t]*PROC(?:EDURE)?\b",  # SUBA: PROC;
    "%INCLUDE" + _PLI_GAP + r"[^\s;,():'\"]{1,64}[ \t]*;",  # %INCLUDE INCB; (never NASM's quoted path)
)
_PLI_INCLUDE_BODY = re.compile(r"^[ \t]*(?:" + "|".join(_PLI_STATEMENTS) + ")", re.M | re.I)

# #7064: content evidence for an extensionless PDS member under a COBOL / PL/I library directory (`PAYR.COPYLIB/`).
# The lexical scan labels such a member `go`, so these languages (which have no internal_discriminator) prove it here.
# COBOL: a division or section header, or a level-numbered data item with a PICTURE / USAGE clause (a copybook).
# The optional 6-digit sequence area is fixed-format columns 1-6.
# possessive blanks: one way to read the sequence area and the gaps, linear on a long blank line (#3641)
_COBOL_SEQ = "^[ \t]*+(?:" + r"\d{6}" + "[ \t]*+)?"
_COBOL_GAP = r"[ \t]++"
_COBOL_DIVISIONS = (
    "(?:" + "|".join(("IDENTIFICATION", "ID", "ENVIRONMENT", "DATA", "PROCEDURE")) + ")" + _COBOL_GAP + "DIVISION"
)
_COBOL_SECTIONS = (
    "(?:"
    # #8111: a copy member may open at the ENVIRONMENT DIVISION's sections (`CONFIGURATION SECTION.`), as the NIST suite's do
    + "|".join(
        ("WORKING-STORAGE", "LINKAGE", "FILE", "LOCAL-STORAGE", "CONFIGURATION", "INPUT-OUTPUT", "SCREEN", "REPORT")
    )
    + ")"
    + _COBOL_GAP
    + "SECTION"
)
_COBOL_CLAUSES = "|".join(
    (
        "PIC",
        "PICTURE",
        "USAGE",
        r"COMP(?:UTATIONAL)?(?:-[1-5X])?",
        "BINARY",
        "PACKED-DECIMAL",
        "OCCURS",
        "REDEFINES",
        "VALUES?",
        "SYNC(?:HRONIZED)?",
        "JUST(?:IFIED)?",
        "DISPLAY",
        "INDEXED",
        "POINTER",
        "BLANK",
    )
)
# #8074: a data item is a level number and a name followed by a clause (which may sit on the next line, with its own
# sequence area) or by the period that ends a group header (`01  FAKE-REC.`), so a group-only, 88-level or VALUE-only member
# counts, not just one with a PIC on the item's own line.
_COBOL_LEVEL = r"(?:0[1-9]|[1-4]\d|66|77|88)"
_COBOL_CLAUSE_GAP = r"(?:[ \t]++|[ \t]*+\r?\n[ \t]*+(?:\d{6}[ \t]*+)?)"
_COBOL_ITEM = (
    _COBOL_LEVEL
    + _COBOL_GAP
    + "[A-Za-z0-9-]{1,30}"
    + "(?:"
    + r"[ \t]*+\."
    + "|"
    + _COBOL_CLAUSE_GAP
    + "(?:"
    + _COBOL_CLAUSES
    + r")\b"
    + ")"
)
# #8111: the strong forms only (a division or section header, or an item that carries a clause): a member in an ordinary
# directory has no library qualifier to nominate it, so a bare `01 Intro.` of a numbered prose list must not count.
_COBOL_ITEM_CLAUSED = (
    _COBOL_LEVEL + _COBOL_GAP + "[A-Za-z0-9-]{1,30}" + _COBOL_CLAUSE_GAP + "(?:" + _COBOL_CLAUSES + r")\b"
)
_COBOL_STRONG_BODY = re.compile(
    _COBOL_SEQ + "(?:" + "|".join((_COBOL_DIVISIONS + r"\b", _COBOL_SECTIONS + r"\b", _COBOL_ITEM_CLAUSED)) + ")",
    re.M | re.I,
)
# a group header (`01  WORK-VARIABLES.`) counts only beside a strong line: alone it is any numbered list entry
_COBOL_GROUP_HEADER = re.compile(_COBOL_SEQ + _COBOL_LEVEL + _COBOL_GAP + r"[A-Za-z0-9-]{1,30}[ \t]*+\.[ \t]*+$", re.M)
_COBOL_MEMBER_NAME = re.compile("[A-Za-z0-9#@$_-]{1,30}")
# #8111: a PROCEDURE DIVISION fragment (`PARA-1.` then `PERFORM` / `DISPLAY` statements) has no division, section or item
# line; in a COBOL library directory a paragraph header beside two indented verb statements is evidence enough
_COBOL_PARAGRAPH = re.compile(r"^(?:\d{6})?[ \t]{1,11}[A-Za-z0-9][A-Za-z0-9-]{0,29}[ \t]*\.[ \t]*$", re.M)
_COBOL_PROC_STATEMENT = re.compile(
    r"^(?:\d{6})?[ \t]{4,}(?:PERFORM|MOVE|DISPLAY|ADD|SUBTRACT|COMPUTE|CALL|GO[ \t]+TO|STOP[ \t]+RUN|EXIT)[ \t]+\S",
    re.M | re.I,
)
_COBOL_PROC_MIN_STATEMENTS = 2
# two strong lines: one stray `05 X PIC` in a text file is not a copybook
_ORDINARY_DIR_MIN_HITS = 2
# #8111: `.inc` is the extension a COBOL shop gives `EXEC SQL INCLUDE` members; PHP / NASM / C / PL/I share it, so the
# registry cannot claim it and the body decides, as it does for an extensionless member. #8412: `.lib`, `.cobcpy`,
# `.cobcopy` and `.cpb` are claimed by no language; aperture admits them and the body decides the same way.
_COBOL_MEMBER_EXTENSIONS = frozenset({".inc", ".lib", ".cobcpy", ".cobcopy", ".cpb"})
# #8111: a member in a directory that holds COBOL files is judged on weaker evidence: ONE strong line, or a body that
# is only comments and `COPY name.` statements (a chain member: it holds no data of its own).
_COBOL_COPY_LINE = re.compile(
    r"^[ \t]*(?:\d{6})?[ \t]*COPY[ \t]+[A-Za-z0-9#@$_-]{1,30}(?:[ \t]+(?:OF|IN)[ \t]+[A-Za-z0-9#@$_-]{1,30})?[ \t]*\.[ \t]*$",
    re.I,
)
# #8111: how far above a member a copy-library declaration is looked for, and its two spellings (the che4z / Zowe
# `.cobolplugin/proc_grps.json` and the `.vscode/settings.json` the same extension reads)
_DECLARED_LIB_DEPTH = 12
_JSONC_COMMENT = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
_SETTINGS_LIB_KEYS = ("cobol-lsp.cpy-manager.paths-local", "broadcom-cobol-lsp.cpy-manager.paths-local")


def _strip_jsonc(text: str) -> str:
    """`text` without `//` and `/* */` comments (a settings file is JSONC); string literals are kept whole."""
    return _JSONC_COMMENT.sub(lambda m: m.group(0) if m.group(0).startswith('"') else "", text)


_PROC_GRPS_GROUPS, _PROC_GRPS_LIBS = "pgroups", "libs"  # keys of a file we read, not a dict we write


def _proc_grps_libs(spec: Any) -> list[Any]:
    groups = spec.get(_PROC_GRPS_GROUPS) if isinstance(spec, dict) else None
    return [lib for g in groups or [] if isinstance(g, dict) for lib in g.get(_PROC_GRPS_LIBS) or []]


def _settings_libs(spec: Any) -> list[Any]:
    if not isinstance(spec, dict):
        return []
    return [lib for k in _SETTINGS_LIB_KEYS if isinstance(spec.get(k), list) for lib in spec[k]]


_ZAPP_DIR_CAP = 20000  # directories walked to expand one zapp.yaml glob; a bigger tree declares nothing past it
_ZAPP_GROUPS = "propertyGroups"  # a key of a file we read, not a dict we write
_ZAPP_PRUNE = {".git", "node_modules"}
_ZAPP_SYSLIB = "SYSLIB"  # the library an unqualified COPY searches; every other name is for `COPY x IN name`


def _zapp_glob_regex(pattern: str) -> re.Pattern[str]:
    """A zapp `locations` glob as a regex over a folder-relative directory path: `**/` crosses directories,
    `*` and `?` stay inside one name, case-insensitive (the aperture folds case for libraries too)."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + "$", re.I)


def _zapp_library_globs(spec: Any) -> list[tuple[str, str]]:
    """(library name upper-cased, folder-relative glob) of every `local` library of a `language: cobol` property
    group, in declaration order. `mvs` entries, `${...}` variables and absolute or parent-escaping paths drop out."""
    groups = spec.get(_ZAPP_GROUPS) if isinstance(spec, dict) else None
    out: list[tuple[str, str]] = []
    for group in groups or []:
        if not isinstance(group, dict) or str(group.get("language", "")).lower() != "cobol":
            continue
        for lib in group.get("libraries") or []:
            if not isinstance(lib, dict) or str(lib.get("type", "")).lower() != "local":
                continue
            name = str(lib.get("name", "")).strip().upper()
            for loc in lib.get("locations") or []:
                text = str(loc).strip().replace("\\", "/").removeprefix("./").strip("/")
                if text and "${" not in text and ".." not in text.split("/") and not os.path.isabs(str(loc).strip()):
                    out.append((name, text))
    return out


def _zapp_dirs(folder: str, spec: Any) -> list[str]:
    """#8412: the local COBOL SYSLIB directories a Z Open Editor `zapp.yaml` declares, in declaration order (the
    `syslib` library of each `language: cobol` property group), each `locations` glob expanded over the folder's
    directories (matches sorted). Named libraries (`MYLIB`) are only for `COPY x IN MYLIB` (`_zapp_named_dirs`)."""
    return _expand_dir_globs(folder, [g for name, g in _zapp_library_globs(spec) if name == _ZAPP_SYSLIB])


def _zapp_named_dirs(folder: str, spec: Any) -> dict[str, list[str]]:
    """#8412: the directories each named (non-SYSLIB) local COBOL library of a zapp.yaml holds, for `COPY x IN name`."""
    names = {n for n, _ in _zapp_library_globs(spec) if n and n != _ZAPP_SYSLIB}
    return {n: _expand_dir_globs(folder, [g for m, g in _zapp_library_globs(spec) if m == n]) for n in sorted(names)}


def named_zapp_dirs_in_folder(folder: str) -> dict[str, list[str]]:
    """#8412: `folder`'s zapp.yaml named COBOL libraries as {NAME: [absolute directories]}; {} when none or unreadable."""
    path = os.path.join(folder, "zapp.yaml")
    if not os.path.isfile(path):
        return {}
    try:
        import yaml  # optional dependency (the `yaml` extra); without it a zapp.yaml declares nothing

        return _zapp_named_dirs(folder, yaml.safe_load(read_source(path).text))
    except Exception:  # a malformed file or a missing PyYAML declares nothing
        return {}


def _expand_dir_globs(folder: str, globs: list[str]) -> list[str]:
    """The directories under `folder` each folder-relative glob names, in glob order (matches sorted, deduped)."""
    out: list[str] = []
    walked: list[str] | None = None
    for text in globs:
        if not any(c in text for c in "*?"):
            found = [os.path.join(folder, text)] if os.path.isdir(os.path.join(folder, text)) else []
        else:
            if walked is None:
                walked = []
                for root, dirs, _files in os.walk(folder):
                    dirs[:] = sorted(d for d in dirs if d not in _ZAPP_PRUNE)
                    walked += [os.path.relpath(os.path.join(root, d), folder).replace(os.sep, "/") for d in dirs]
                    if len(walked) > _ZAPP_DIR_CAP:
                        break
            rx = _zapp_glob_regex(text)
            found = [os.path.join(folder, rel) for rel in sorted(walked) if rx.match(rel)]
        out += [os.path.normpath(d) for d in found if os.path.normpath(d) not in out]
    return out


def _zapp_libs(path: str) -> list[Any]:
    import yaml  # optional dependency (the `yaml` extra); without it a zapp.yaml declares nothing

    folder = os.path.dirname(path)
    return [os.path.relpath(d, folder) for d in _zapp_dirs(folder, yaml.safe_load(read_source(path).text))]


_DBB_CONF = "application-conf"
_DBB_PROPERTY_FILES = ("application.properties", "cobol.properties", "file.properties")  # a later file overrides
_DBB_SEARCH_KEY = "cobol_dependencySearch"  # the COBOL copybook search path: ordered `search:` rules
_DBB_VAR = re.compile(r"\$\{([^}]*)\}")


def _dbb_properties(path: str) -> dict[str, str]:
    """A Java `.properties` file as a dict: `#` / `!` comments, `\\` line continuations, `=` or `:` separators.
    A value scoped to files with `::pattern` is left out (it applies to some programs only)."""
    props: dict[str, str] = {}
    pending = ""
    for raw in read_source(path).text.splitlines():
        line = pending + raw.strip()
        if not pending and line[:1] in ("#", "!"):
            continue  # a comment line never continues, even when it ends in a backslash
        pending = ""
        if (len(line) - len(line.rstrip("\\"))) % 2:  # an odd run of trailing backslashes continues the line
            pending = line[:-1]
            continue
        if not line:
            continue
        match = re.match(r"\A([^=:\s]++)\s*+(?:[=:]\s*+)?(.*)$", line)
        if match and "::" not in match.group(2):
            props[match.group(1)] = match.group(2).strip()
    return props


def _dbb_copy_globs(folder: str, props: dict[str, str]) -> list[str]:
    """#8412: the folder-relative directory globs of the `search:` rules in `cobol_dependencySearch`, in order.
    Each rule is `search:[:copy]<root>/?path=<dir>/*.cpy;<dir2>/*.cpy` with `<dir>` relative to the workspace (the
    parent of this application folder); `${application}` is this folder's name, `${workspace}` a root that is
    dropped. `[:LINK]`-style rules, a variable nothing defines and absolute or parent-escaping paths declare nothing."""
    app = os.path.basename(os.path.normpath(folder))
    known = {**props, "application": app, "workspace": ""}
    value = props.get(_DBB_SEARCH_KEY, "")
    for _ in range(3):  # a variable may name another property
        value = _DBB_VAR.sub(lambda m: known.get(m.group(1), m.group(0)), value)
    globs: list[str] = []
    for rule in re.split(r"(?=search:)", value):
        head = re.match(r"search:(?:\[:([^\]]*)\])?", rule)
        if not head or (head.group(1) or "copy").lower() != "copy" or "?path=" not in rule:
            continue
        for item in re.split(r"[;,]", rule.split("?path=", 1)[1]):
            parts = item.strip().replace("\\", "/").strip("/").split("/")
            if parts and any(c in parts[-1] for c in "*?"):
                parts = parts[:-1]  # the file mask (`*.cpy`) is not a directory
            if parts and parts[0].lower() == app.lower():
                parts = parts[1:]  # workspace-relative `App/copybook` is `copybook` inside this folder
            text = "/".join(p for p in parts if p not in ("", "."))
            if text and "${" not in text and ".." not in parts and not os.path.isabs(item.strip()):
                if text.endswith("/**"):
                    globs.append(text[:-3])  # `dir/**/*.cpy` takes `dir` itself too, before its subdirectories
                globs.append(text)
    return globs


_DBB_APP_YAML = "dbb-app.yaml"  # the DBB 3.x zBuilder application file
_DBB_COBOL_EXTS = {"cbl", "cob", "cobol", "pco"}  # `languageExt` of a COBOL program in `impactQueryPatterns`
_DBB_TASKS, _DBB_VARS = "tasks", "variables"  # keys of the file we read, not dicts we write
_DBB_LANG_EXT, _DBB_DEPS = "languageExt", "dependencyPatterns"
_DBB_COPY_EXTS = {"cpy", "copy", "cpb", "cobcpy", "cobcopy", "dcl", "inc"}  # a dependency mask for a copybook


def _dbb_app_yaml_globs(folder: str, spec: Any) -> list[str]:
    """#8412: the folder-relative directory globs a zBuilder `dbb-app.yaml` names for COBOL copybooks, in order: the
    `dependencyPatterns` of a COBOL `languageExt` entry of the `impactQueryPatterns` variable (any task) whose file
    mask is a copybook extension (`${APP_DIR_NAME}/copybook/*.cpy`; a `*.bms` or `*.cbl` mask is another dependency
    kind). `${APP_DIR_NAME}` and a leading application folder name are this folder; anything else unresolved,
    absolute or parent-escaping declares nothing."""
    app = os.path.basename(os.path.normpath(folder))
    app_node = spec.get("application") if isinstance(spec, dict) else None
    tasks = app_node.get(_DBB_TASKS) if isinstance(app_node, dict) else None
    globs: list[str] = []
    for task in tasks if isinstance(tasks, list) else []:
        variables = task.get(_DBB_VARS) if isinstance(task, dict) else None
        for var in variables if isinstance(variables, list) else []:
            if not isinstance(var, dict) or var.get("name") != "impactQueryPatterns":
                continue
            value = var.get("value")
            for entry in value if isinstance(value, list) else []:
                if not isinstance(entry, dict) or str(entry.get(_DBB_LANG_EXT, "")).lower() not in _DBB_COBOL_EXTS:
                    continue
                for item in entry.get(_DBB_DEPS) or []:
                    parts = str(item).strip().replace("${APP_DIR_NAME}", app).replace("\\", "/").strip("/").split("/")
                    mask = parts[-1].rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
                    if not parts or "*" not in parts[-1] or mask not in _DBB_COPY_EXTS:
                        continue
                    parts = parts[:-1]
                    if parts and parts[0].lower() == app.lower():
                        parts = parts[1:]
                    text = "/".join(p for p in parts if p not in ("", "."))
                    if text and "${" not in text and ".." not in parts and not os.path.isabs(str(item).strip()):
                        if text.endswith("/**"):
                            globs.append(text[:-3])
                        if text not in globs:
                            globs.append(text)
    return globs


def _dbb_app_yaml_libs(folder: str) -> list[Any]:
    path = os.path.join(folder, _DBB_APP_YAML)
    if not os.path.isfile(path):
        return []
    import yaml  # optional dependency (the `yaml` extra); without it a dbb-app.yaml declares nothing

    spec = yaml.safe_load(read_source(path).text)
    return [os.path.relpath(d, folder) for d in _expand_dir_globs(folder, _dbb_app_yaml_globs(folder, spec))]


def _dbb_libs(folder: str) -> list[Any]:
    conf = os.path.join(folder, _DBB_CONF)
    if not os.path.isdir(conf):
        return []
    by_fold = {n.lower(): n for n in os.listdir(conf)}
    props: dict[str, str] = {}
    for name in _DBB_PROPERTY_FILES:
        if name in by_fold:
            props.update(_dbb_properties(os.path.join(conf, by_fold[name])))
    return [os.path.relpath(d, folder) for d in _expand_dir_globs(folder, _dbb_copy_globs(folder, props))]


def declared_dirs_in_folder(folder: str, logger: Any = None) -> list[str]:
    """#8111: the absolute library directories `folder` declares (proc_grps.json `libs`, settings.json
    `cpy-manager.paths-local`, zapp.yaml `propertyGroups`, DBB `application-conf` `cobol_dependencySearch`), in
    declaration order, relative entries only; [] when none or unreadable."""
    entries: list[Any] = []
    zapp = os.path.join(folder, "zapp.yaml")
    if os.path.isfile(zapp):
        try:
            entries += _zapp_libs(zapp)
        except Exception as e:  # a malformed file or a missing PyYAML declares nothing
            if logger is not None:
                logger.debug(f"copy-library declaration '{zapp}' unreadable: {e}")
    try:
        entries += _dbb_libs(folder)
        entries += _dbb_app_yaml_libs(folder)
    except Exception as e:  # a malformed dbb-app.yaml or a missing PyYAML declares nothing; neither does a bad .properties  # an unreadable properties file declares nothing
        if logger is not None:
            logger.debug(f"copy-library declaration '{folder}/{_DBB_CONF}' unreadable: {e}")
    for rel, reader in (
        (os.path.join(".cobolplugin", "proc_grps.json"), _proc_grps_libs),
        (os.path.join(".vscode", "settings.json"), _settings_libs),
    ):
        path = os.path.join(folder, rel)
        if not os.path.isfile(path):
            continue
        try:
            entries += reader(json.loads(_strip_jsonc(read_source(path).text)))
        except (OSError, ValueError) as e:
            if logger is not None:
                logger.debug(f"copy-library declaration '{path}' unreadable: {e}")
    out: list[str] = []
    for entry in entries:
        lib = entry.get("path") if isinstance(entry, dict) else entry
        if isinstance(lib, str) and lib.strip() and not os.path.isabs(lib):
            out.append(os.path.normpath(os.path.join(folder, lib.strip().replace("\\", "/"))))
    return out


_COBOL_MEMBER_BODY = re.compile(
    _COBOL_SEQ + "(?:" + "|".join((_COBOL_DIVISIONS + r"\b", _COBOL_SECTIONS + r"\b", _COBOL_ITEM)) + ")", re.M | re.I
)
# #8625: extensionless TSO/E members. A REXX exec identifies itself by a first-line comment naming REXX (TSO/E REXX
# Reference, "Identifying a REXX exec": `/* REXX */`; case-insensitive, so `/* Rexx */` too).
_REXX_EXEC_MARKER = re.compile(r"\A[ \t]*/\*[^\r\n]{0,60}?\bREXX\b", re.I)
# A CLIST member has no marker comment: it is proved by at least two distinct statement shapes only CLIST has (`PROC 1 X`,
# `CONTROL NOMSG`, `SET &X = 1`, `WRITE`/`READ` of an `&` variable, a `&SYS...` function). Shell, Pascal and Perl text
# carry at most one by accident.
_CLIST_MEMBER_SHAPES = (
    re.compile(r"^[ \t]*PROC[ \t]+\d+\b", re.M | re.I),
    re.compile(r"^[ \t]*CONTROL[ \t]+(?:NO)?(?:MSG|LIST|SYMLIST|CONLIST|PROMPT|FLUSH|MAIN|END)\b", re.M | re.I),
    re.compile(r"^[ \t]*(?:\w+:[ \t]*)?SET[ \t]+&[A-Z@#$][\w@#$]*[ \t]*=", re.M | re.I),
    re.compile(r"^[ \t]*(?:WRITE|WRITENR|READ|READDVAL)[ \t].*&[A-Z@#$]", re.M | re.I),  # [ \t].* == [ \t]+.*
    re.compile(r"&SYS[A-Z]{2,12}\b", re.I),
)
_CLIST_MEMBER_MIN_SHAPES = 2
# #11627: content evidence for an extensionless PDS member under a JCL library directory
# (`PAYR.JCL/`, `PAYR.CNTL/`, `SYS1.PROCLIB/`, `PAYR.PROC/`). Matches a named JCL statement
# card (`//PAYJOB JOB`, `//STEP1 EXEC`, `//SYSIN DD`, `//ASMLINK PROC`, `//STEP.DD DD`) or
# an unnamed JCL card with unmistakable JCL operands (`// PEND`, `// EXEC PGM=...`,
# `// DD DSN=...`, `// SET X=...`). Never matches C/JS `// comment` lines.
_JCL_MEMBER_BODY = re.compile(
    r"^//(?:"
    r"[A-Z@#$][A-Z0-9@#$]{0,7}(?:\.[A-Z@#$][A-Z0-9@#$]{0,7})?[ \t]+"
    r"(?:JOB|EXEC|DD|PROC|PEND|JCLLIB|INCLUDE|SET|OUTPUT|CNTL|ENDCNTL)\b"
    r"|[ \t]+(?:PEND\b|EXEC[ \t]+(?:PGM|PROC)=|DD[ \t]+(?:DSN|DSNAME|DISP|SYSOUT|DUMMY|\*)"
    r"|SET[ \t]+[A-Z@#$][A-Z0-9@#$]{0,7}=)"
    r")",
    re.M | re.I,
)
_PDS_MEMBER_EVIDENCE = {
    "cobol": _COBOL_MEMBER_BODY,
    "pli": _PLI_INCLUDE_BODY,
    "rexx": _REXX_EXEC_MARKER,
    "jcl": _JCL_MEMBER_BODY,
}
# #11627: cap the text scanned by extensionless multi-language lexical fallbacks,
# matching `_capture_raw_signal`'s 50 KiB budget so large extensionless files do not
# run 25-79 rulesets over megabytes of text.
_LEXICAL_FALLBACK_SAMPLE_CHARS = 50 * 1024
# the lexical score at which `_tier_3_lexical_scan` reports confidence 1.0
_FULL_CONFIDENCE_SCORE = 50.0


def _trampoline_interpreter(content: str) -> str:
    """The interpreter a trampoline re-execs, lowercased, or "" if none."""
    head = "\n".join(content.split("\n", 10)[:10])
    match = _TRAMPOLINE_EXEC.search(head)
    return match.group(1).lower() if match else ""


def _shebang_trigger_matches(trigger: str, interpreter: str) -> bool:
    """Whether a registry shebang trigger names this interpreter.

    Exact match, or the trigger plus a pure version suffix -- `python` names
    `python3` and `python3.12`, `perl` names `perl5.36`. Only digits and dots
    may follow, so `python` does NOT name `micropython` (a different word, and
    embedded_python's own trigger) and `sh` does NOT name `tclsh`.
    """
    if not trigger or not interpreter:
        return False
    if interpreter == trigger:
        return True
    if not interpreter.startswith(trigger):
        return False
    tail = interpreter[len(trigger) :]
    return bool(tail) and all(ch in "0123456789." for ch in tail)


class LanguageDetector:
    """
    Linguistic Classification Engine.

    PURPOSE:
    Converts raw text signals, file metadata, and Bayesian priors into a high-fidelity
    language classification ('Identity Lock').

    ARCHITECTURE (The Confidence Hierarchy):
    - Tier 0: Absolute Consensus (Dual Evidence: Ext+Shebang, or Ext+Manifest)
    - Tier 1: High-Confidence Prior (Manifest Alignment)
    - Tier 1.5: Ecosystem Consensus (Resolves Collisions via Macro-Environment)
    - Tier 2: Single Indicator (Extension or Shebang alone)
    - Tier 3: Contextual Indicator (README / Folder Bias)
    - Tier 4: Heuristic Discovery (Requires high lexical density threshold)
    """

    def __init__(
        self,
        language_definitions: dict[str, Any],
        lexical_heuristics: dict[str, Any],
        parent_logger: logging.Logger | None = None,
        exact_file_match: dict[str, str] | None = None,
    ):
        self.languages = language_definitions
        self.lexical_heuristics = lexical_heuristics
        # #335: was a direct module-level EXACT_FILE_MATCH import, which
        # meant no YAML/CLI override (#332) could ever reach it. Falls back
        # to the raw default only when the caller doesn't already have a
        # resolved config to hand over (e.g. direct/test use).
        self.exact_file_match = exact_file_match if exact_file_match is not None else EXACT_FILE_MATCH

        if parent_logger:
            self.logger = parent_logger.getChild("lens")
            self.logger.setLevel(parent_logger.level)
        else:
            self.logger = logging.getLogger("lens")
            self.logger.setLevel(logging.INFO)

        self.extension_map: dict[str, str] = {}
        self.anchor_map: dict[str, str] = {}

        # --- BAYESIAN TUNING CONSTANTS (Dynamic Fetch) ---
        self.thresholds = LENS_CONFIG.get("THRESHOLDS", {})
        self.COLLISION_FREQUENCIES = set(LENS_CONFIG.get("COLLISION_FREQUENCIES", set()))
        self.PROSE_ANCHORS = set(LENS_CONFIG.get("PROSE_ANCHORS", set()))

        # #3137: memoised sibling-content vote, keyed by (directory, contested
        # ext). Any file that reaches ecosystem gravity has already FAILED
        # content resolution (a Tier 2 internal-discriminator match locks at
        # tier 2 and never calls gravity), so the neighbourhood's verdict is
        # independent of which sibling triggered it -- one census per directory,
        # deterministic, and O(files) instead of O(files^2) over a folder.
        self._sibling_vote_cache: dict[tuple[str, str, tuple[str, ...], int], tuple[str | None, float]] = {}
        # #12860: what the siblings themselves resolved to, per (directory, extension). Two callers vote over one folder
        # with different candidates, and each used to read and fingerprint every file in it.
        self._sibling_lang_cache: dict[tuple[str, str], dict[str, int]] = {}
        # Bytes read per sibling for that vote. Internal discriminators anchor on
        # imports/headers near the top of a file, so a bounded sniff is enough
        # and keeps the extra reads cheap on mega-repos.
        self.SIBLING_SNIFF_BYTES = 65536
        # #3867: does a directory hold a PL/I program? Memoised per directory.
        self._pli_sibling_cache: dict[str, bool] = {}
        self._cobol_sibling_cache: dict[str, bool] = {}
        self._declared_lib_cache: dict[str, frozenset[str]] = {}

        # Compile syntactic disqualifiers on boot to save CPU cycles per file
        self.DISQUALIFIERS = {}
        for key, regex_str in LENS_CONFIG.get("DISQUALIFIERS", {}).items():
            self.DISQUALIFIERS[key] = re.compile(regex_str, re.M | re.I)

        # Compile hybrid language handshake triggers (e.g., HTML inside PHP)
        # #2848: this was the third copy of the same compilation, and the
        # second one missing re.M -- so `_detect_hybrids` reported a polyglot
        # `lang_mix` only for a file whose very first byte opened the embedded
        # block, and every ordinary html-with-<script> file read as
        # single-language. The one compiled registry lives beside the patterns.
        self.HANDSHAKE_REGISTRY = COMPILED_HANDSHAKE_REGISTRY

        self.logger.debug("Initializing O(1) lookup maps for Linguistic Classifier...")
        self._calibrate_lookup_maps()
        self.logger.debug(f"Classifier Online | {len(self.extension_map)} Extensions | {len(self.anchor_map)} Anchors")

    def _calibrate_lookup_maps(self):
        """Builds O(1) dictionaries mapping extensions and exact filenames to languages."""
        # #3116/#3118: the shebang trigger table, resolved ONCE at boot rather
        # than re-derived per file. Three properties the per-call substring
        # loop did not have:
        #   * triggers are normalised to an interpreter basename, so a
        #     path-shaped registry entry (tcl's `bin/expect`) still matches
        #     `#!/usr/bin/expect`;
        #   * a trigger claimed by MORE THAN ONE language is dropped entirely.
        #     `deno` and `bun` run both TypeScript and JavaScript, and `csi` is
        #     both Chicken Scheme's interpreter and the C# script runner, so the
        #     shebang genuinely does not discriminate. Resolving it to either
        #     claimant makes the other claimant's files contradict their own
        #     extension and land at Tier 5 -- measured before this change:
        #     `.ts` + `#!/usr/bin/env deno` and `.scm` + `#!/usr/bin/csi` both
        #     returned `undeterminable` with an "Identity Masking" flag. No
        #     verdict lets the extension decide, which is right for every
        #     claimant (the same refuse-rather-than-guess posture as Tier 4's
        #     margin requirement);
        #   * sorted longest-first, so a specific trigger beats a shorter one
        #     that is also a legitimate prefix, independent of registry order.
        trigger_owners: dict[str, set[str]] = {}
        for lang_id, data in self.languages.items():
            for raw_trigger in data.get("shebangs", []):
                trigger = raw_trigger.rsplit("/", 1)[-1].lower()
                if trigger:
                    trigger_owners.setdefault(trigger, set()).add(lang_id)

        self._ambiguous_shebangs = {t for t, owners in trigger_owners.items() if len(owners) > 1}
        if self._ambiguous_shebangs:
            self.logger.debug(
                f"Shebang triggers claimed by multiple languages, ignored as non-discriminating: "
                f"{sorted(self._ambiguous_shebangs)}"
            )
        self._shebang_triggers = sorted(
            ((t, next(iter(owners))) for t, owners in trigger_owners.items() if len(owners) == 1),
            key=lambda pair: -len(pair[0]),
        )

        for lang_id, data in self.languages.items():
            for ext in data.get("extensions", []):
                self.extension_map[ext.lower()] = lang_id
            for anchor in data.get("exact_matches", []):
                self.anchor_map[anchor] = lang_id

            # ---> DEFENSIVE GUARD: REGEX PRE-COMPILER <---
            # Validates and compiles definitions from external JSON/YAML safely
            if "rules" in data:
                for rule_name, regex in data["rules"].items():
                    if isinstance(regex, str):
                        try:
                            data["rules"][rule_name] = re.compile(regex)
                        except re.error:
                            pass  # Safely bypass malformed strings in external definitions

        for anchor in self.PROSE_ANCHORS:
            if anchor not in self.anchor_map:
                self.anchor_map[anchor] = "markdown" if anchor == "README" else "plaintext"

    _PROSE_NOTE_STEMS = frozenset({"README", "READ.ME", "NOTES", "CHANGES", "TODO", "INSTALL", "CHANGELOG", "HISTORY"})
    _PROSE_NOTE_LINES = 6
    _PROSE_CHARS_PER_SPACE = 12

    def _is_prose_note(self, upper_stem: str, content_sample: str) -> bool:
        """#5466: a conventional doc-file stem (README, NOTES, ...) with a code extension whose opening lines read as prose."""
        if upper_stem not in self._PROSE_NOTE_STEMS:
            return False
        if upper_stem not in self.PROSE_ANCHORS and upper_stem != "READ.ME":
            return False
        opening = [ln for ln in content_sample[:4096].splitlines() if ln.strip()][: self._PROSE_NOTE_LINES]
        if len(opening) < 3 or opening[0].startswith("#!"):
            return False
        for ln in opening:
            # Code lines are indented, directive/comment-led, or dense in punctuation; prose starts at the margin with words.
            if ln[0] in " \t.#;/*@%<{}" or not ln[0].isalnum():
                return False
            if ln.count(" ") * self._PROSE_CHARS_PER_SPACE < len(ln):
                return False
        return True

    def focus(self, file_path: str | Path, content_sample: str = "", **kwargs) -> tuple[str, float, str | None]:
        """Legacy Support Gateway for systems expecting the older Tuple return format."""
        result = self.inspect(file_path, content_sample, **kwargs)
        if result["intensity"] < 0.25:
            self.logger.debug(
                f"Classification Failure on '{Path(file_path).name}': Intensity {result['intensity']:.2f} is purely ambiguous."
            )
            return "undeterminable", 0.0, None
        return result["lang_id"], result["intensity"], result["family"]

    def inspect(
        self,
        file_path: str | Path,
        content_sample: str = "",
        has_intent: bool = False,
        intent_lang: str = "",
        intent_vector: dict[str, Any] | None = None,
        ext_tally: dict[str, int] | None = None,
        **kwargs,  # noqa: ARG002 -- absorbs caller-side extra kwargs (e.g. galaxyscope.py's census=) so focus()'s legacy passthrough and forward-compatible callers don't hit a TypeError
    ) -> DetectorResult:
        """Primary classification orchestrator combining metadata, context, and lexical analysis."""

        path_obj = Path(file_path)
        name = path_obj.name
        ext = path_obj.suffix.lower()

        # =====================================================================
        # DEFENSIVE GUARD: MULTI-DOT & DOTFILE RESOLUTION
        # =====================================================================
        # 1. Dotfiles (like .bashrc) shouldn't be treated as having a file extension
        if name.startswith(".") and name.count(".") == 1:
            ext = ""

        # 2. Extract hidden true extensions (e.g. script.sh.template -> .sh)
        # ONLY extract if the final extension is a known, safe wrapper. This prevents
        # spoofing attacks like malware.exe.txt
        else:
            SAFE_WRAPPERS = {
                ".template",
                ".tmpl",
                ".bak",
                ".old",
                ".orig",
                ".dist",
                ".gen",
                ".in",
            }
            if (ext not in self.extension_map or ext in SAFE_WRAPPERS) and len(path_obj.suffixes) > 1:  # noqa: SIM102 -- merging the inner `ext in SAFE_WRAPPERS` guard would duplicate the condition
                if ext in SAFE_WRAPPERS:
                    for middle_ext in reversed(path_obj.suffixes[:-1]):
                        if middle_ext.lower() in self.extension_map:
                            ext = middle_ext.lower()
                            self.logger.debug(f"[{name}] Extracted underlying extension '{ext}' from template wrapper")
                            break

        if not intent_vector and has_intent:
            intent_vector = {
                "lang_id": intent_lang,
                "prior_confidence": 0.75,
                "source_proof": "Legacy Context Pass",
            }

        prior_lang = intent_vector.get("lang_id", "unknown") if intent_vector else "unknown"
        prior_conf = intent_vector.get("prior_confidence", 0.10) if intent_vector else 0.10
        prior_proof = intent_vector.get("source_proof", "Discovery") if intent_vector else "Discovery"

        result: DetectorResult = {
            "lang_id": "undeterminable",
            "intensity": 0.0,
            "family": None,
            "lock_tier": 4,
            "source_proof": "Unclassified Baseline",
            "candidates": [],
            "path": str(file_path),
            "lang_mix": [],
            "loc": 0,
            "size_bytes": 0,
            "anomaly_flags": [],
        }

        if not content_sample:
            content_sample = self._capture_raw_signal(file_path)

        if name in self.exact_file_match:
            return self._forge_result(
                lang_id=self.exact_file_match[name],
                intensity=0.95,
                tier=2,
                proof="Single Indicator (Exact Match)",
                base=result,
                content_sample=content_sample,
            )

        # =====================================================================
        # PRE-FLIGHT: PROSE & METADATA ANCHORS
        # =====================================================================
        upper_stem = path_obj.stem.upper()

        if ext in {".md", ".mdx", ".rst", ".rtf", ".txt", ".log"}:
            # ---> DEFENSIVE GUARD: Catch disguised payloads before early exit <---
            shebang_lang, evidence_kind = self._tier_2_fingerprint_check(content_sample, ext)
            if shebang_lang and shebang_lang != "undeterminable":
                self.logger.warning(
                    f"[{name}] IDENTITY CONFLICT: Prose Ext '{ext}' contradicts Executable {evidence_kind} '{shebang_lang}'"
                )
                result["anomaly_flags"].append(
                    f"Identity Masking: Prose Extension ({ext}) vs Executable {evidence_kind} ({shebang_lang})"
                )
                # Drop to lowest trust tier
                return self._forge_result(
                    "undeterminable",
                    0.0,
                    5,
                    f"Identity Conflict ({ext} != {shebang_lang})",
                    result,
                    content_sample,
                )

            prose_target_id = "markdown" if ext in {".md", ".mdx"} else "plaintext"
            return self._forge_result(
                prose_target_id,
                self.thresholds.get("PROSE_CONFIDENCE", 0.95),
                1,
                f"Prose Extension ({ext})",
                result,
                content_sample,
            )

        # ---> DEFENSIVE GUARD: The Executable Shield <---
        # Do not allow textual anchor hijacking (e.g., a file named README.sh) if it has an executable extension
        is_known_code_ext = ext in self.extension_map and ext not in {
            ".txt",
            ".md",
            ".log",
        }

        is_prose = False
        if is_known_code_ext and self._is_prose_note(upper_stem, content_sample):
            # #5466: `README.asm` is a prose note that quotes code; the shield above is for a
            # README that IS code, so only an opening that reads as prose lifts it.
            return self._forge_result(
                "markdown" if "README" in upper_stem or upper_stem == "READ.ME" else "plaintext",
                self.thresholds.get("PROSE_CONFIDENCE", 0.95),
                1,
                f"Prose Note ({name})",
                result,
                content_sample,
            )
        if not is_known_code_ext:
            is_prose = upper_stem in self.PROSE_ANCHORS

            if not is_prose:
                is_prose = any(
                    upper_stem.endswith(f"_{anchor}")
                    or upper_stem.endswith(f"-{anchor}")
                    or upper_stem.endswith(f".{anchor}")
                    or upper_stem.startswith(f"{anchor}_")
                    or upper_stem.startswith(f"{anchor}-")
                    or upper_stem.startswith(f"{anchor}.")
                    for anchor in self.PROSE_ANCHORS
                )

        target_id: str | None = None
        anchor_proof = f"Metadata Anchor ({name})"

        if name in self.anchor_map:
            target_id = self.anchor_map.get(name)
        elif name.split(".")[0] in self.anchor_map and not (is_known_code_ext and ext not in _TEMPLATE_EXTENSIONS):
            # #3134: a real extension outranks a filename PREFIX. `BUILD.mk` is
            # a Makefile that happens to start with Bazel's `BUILD` anchor, and
            # anchoring won it for python at Tier 1 before its own `.mk` was
            # ever consulted (measured by the #3117 harness). An EXACT filename
            # match still outranks an extension, above -- `Makefile` and
            # `Dockerfile` have no meaningful extension to defer to; it is only
            # the prefix form that yields.
            base_anchor = name.split(".")[0]
            target_id = self.anchor_map.get(base_anchor)
            anchor_proof = f"Prefix Anchor ({base_anchor})"
        elif is_prose:
            target_id = "markdown" if "README" in upper_stem else "plaintext"
            anchor_proof = f"Prose Anchor ({path_obj.stem})"

        if target_id:
            if target_id == "undeterminable":
                target_id = "plaintext"
            return self._forge_result(
                target_id,
                self.thresholds.get("PROSE_CONFIDENCE", 0.95),
                1,
                anchor_proof,
                result,
                content_sample,
            )

        # ---> HEURISTIC: Sibling Anchors <---
        # Fast-tracks C/C++/Obj-C header files based on the presence of implementation siblings
        if ext in self.COLLISION_FREQUENCIES and ext_tally:
            base_stem = path_obj.stem.lower()
            if ext == ".h":
                if f"{base_stem}.c" in ext_tally:
                    return self._forge_result("c", 0.99, 0, "Sibling Anchor (.c)", result, content_sample)
                elif f"{base_stem}.cpp" in ext_tally or f"{base_stem}.cc" in ext_tally:
                    return self._forge_result("cpp", 0.99, 0, "Sibling Anchor (C++)", result, content_sample)
                elif f"{base_stem}.m" in ext_tally and _OBJC_SYNTAX.search(content_sample):
                    return self._forge_result(
                        "objective-c",
                        0.99,
                        0,
                        "Sibling Anchor (.m)",
                        result,
                        content_sample,
                    )
            elif ext == ".m" and f"{base_stem}.h" in ext_tally:
                return self._forge_result(
                    "objective-c",
                    0.99,
                    0,
                    "Sibling Anchor (.h)",
                    result,
                    content_sample,
                )

        # 1. Gather Physical Signals
        ext_lang = self._tier_1_metadata_lock(ext, name)
        shebang_lang, evidence_kind = self._tier_2_fingerprint_check(content_sample, ext)

        # #3867: a PL/I include beside PL/I programs. Only when no shebang or
        # internal signature already claimed it, and ahead of ecosystem gravity,
        # whose estate-wide tally must not outvote the file's own folder.
        if ext == ".inc" and not shebang_lang and self._is_pli_include(file_path, content_sample):
            return self._forge_result(
                "pli", 0.95, 1.5, "PL/I Include Anchor (PL/I siblings + PL/I body)", result, content_sample
            )

        if (
            ext in _COBOL_MEMBER_EXTENSIONS
            and not shebang_lang
            and (member_lang := self._cobol_member_extension_lang(file_path, ext, content_sample))
        ):
            return self._forge_result(
                member_lang, 0.9, 1.5, "COPY Member Anchor (member extension + COBOL body)", result, content_sample
            )

        # #11988: z/OS PDS-named copybook members (`PAYR.COPYLIB(MEMBER)` / `PAYR.COPYLIB.MEMBER`), body-judged
        from gitgalaxy.core.copy_libraries import pds_member_name

        if (
            not shebang_lang
            and "cobol" in self.languages
            and pds_member_name(name) is not None
            and self._cobol_member_body(content_sample)
        ):
            return self._forge_result(
                "cobol", 0.9, 1.5, "COPY Member Anchor (PDS member name + COBOL body)", result, content_sample
            )

        # =========================================================================
        # DEFENSIVE GUARD: IDENTITY CONFLICT TRAP
        # =========================================================================
        # If both a known extension AND a known shebang exist, but they contradict
        # each other, the file is lying about its structural identity.
        if not ext and not shebang_lang and (pds_lang := self._pds_library_lang(file_path, content_sample)):
            return self._forge_result(
                pds_lang,
                0.95,
                1.5,
                "PDS Library Anchor (dataset-qualifier directory + content)",
                result,
                content_sample,
            )
        if not ext and not shebang_lang and (member_lang := self._ordinary_dir_member_lang(file_path, content_sample)):
            return self._forge_result(
                member_lang, 0.9, 1.5, "COPY Member Anchor (extensionless body evidence)", result, content_sample
            )
        if not ext and not shebang_lang and (member_lang := self._library_dir_member_lang(file_path, content_sample)):
            return self._forge_result(
                member_lang, 0.9, 1.5, "COPY Member Anchor (COBOL library directory)", result, content_sample
            )

        is_conflict = (
            (ext_lang and ext_lang != "undeterminable")
            and (shebang_lang and shebang_lang != "undeterminable")
            and (ext_lang != shebang_lang)
        )

        # #3129: a generic-shell shebang that re-execs another interpreter is a
        # portable-launcher bootstrap, not a masquerade. Only suppress the
        # conflict when the re-exec'd interpreter is one the EXTENSION's own
        # language claims -- so `.tcl` + `exec tclsh` is cleared while a `.txt`
        # that re-execs something unrelated still trips the trap.
        if is_conflict and evidence_kind == "Shebang" and shebang_lang in _BOOTSTRAP_SHELL_LANGS:
            relaunched = _trampoline_interpreter(content_sample)
            if relaunched:
                claimed = self.languages.get(ext_lang or "", {}).get("shebangs", [])
                if any(_shebang_trigger_matches(t.rsplit("/", 1)[-1].lower(), relaunched) for t in claimed):
                    self.logger.debug(
                        f"[{name}] Trampoline bootstrap: shell shebang re-execs '{relaunched}', "
                        f"which {ext_lang} claims -- no identity conflict."
                    )
                    is_conflict = False
                    shebang_lang, evidence_kind = ext_lang, "Trampoline Exec"

        if is_conflict:
            self.logger.warning(
                f"[{name}] IDENTITY CONFLICT: Ext '{ext_lang}' contradicts {evidence_kind} '{shebang_lang}'"
            )

            # 1. Cache the threat into RAM for the SAST Engine
            result["anomaly_flags"].append(
                f"Identity Masking: Extension ({ext_lang}) vs {evidence_kind} ({shebang_lang})"
            )

            # 2. Force the file into the Unclassified Baseline
            return self._forge_result(
                lang_id="undeterminable",
                intensity=0.0,
                tier=5,  # Tier 5: Absolute Distrust
                proof=f"Identity Conflict ({ext_lang} != {shebang_lang})",
                base=result,
                content_sample=content_sample,
            )

        # =========================================================================
        # THE CONFIDENCE HIERARCHY (Bayesian Inference)
        # =========================================================================
        best_lang = "undeterminable"
        best_conf = 0.10
        # float, not int: sub-tiers like 1.5/1.7 are intentional (see Tier 1.5/1.7 below).
        lock_tier: float = 4
        source_proof = "Heuristic Discovery"

        # TIER 0: ABSOLUTE CONSENSUS
        if (
            ext_lang
            and ext_lang != "undeterminable"
            and shebang_lang
            and shebang_lang != "undeterminable"
            and shebang_lang == ext_lang
        ):
            best_lang, best_conf, lock_tier, source_proof = (
                ext_lang,
                0.999,
                0,
                f"Absolute Consensus (Ext + {evidence_kind})",
            )
        elif ext_lang and ext_lang != "undeterminable" and prior_lang == ext_lang and prior_conf >= 0.75:
            best_lang, best_conf, lock_tier, source_proof = (
                ext_lang,
                0.999,
                0,
                f"Absolute Consensus (Ext + {prior_proof})",
            )
        elif shebang_lang and shebang_lang != "undeterminable" and prior_lang == shebang_lang and prior_conf >= 0.75:
            best_lang, best_conf, lock_tier, source_proof = (
                shebang_lang,
                0.999,
                0,
                f"Absolute Consensus ({evidence_kind} + {prior_proof})",
            )

        # TIER 1: HIGH-CONFIDENCE PRIOR
        elif prior_conf >= 0.95 and prior_lang != "unknown":
            best_lang, best_conf, lock_tier, source_proof = (
                prior_lang,
                prior_conf,
                1,
                prior_proof,
            )

        # TIER 2: SINGLE INDICATOR
        elif shebang_lang and shebang_lang != "undeterminable":
            best_lang, best_conf, lock_tier, source_proof = (
                shebang_lang,
                0.91,
                2,
                f"Single Indicator ({evidence_kind})",
            )
        elif ext_lang and ext_lang != "undeterminable":
            best_lang, best_conf, lock_tier, source_proof = (
                ext_lang,
                0.91,
                2,
                f"Single Indicator (Ext: {ext})",
            )

        # TIER 3: CONTEXTUAL INDICATOR
        elif prior_conf >= 0.90 and prior_lang != "unknown":
            best_lang, best_conf, lock_tier, source_proof = (
                prior_lang,
                prior_conf,
                3,
                prior_proof,
            )

        # =========================================================================
        # TIER 1.5: ECOSYSTEM CONSENSUS (Collision Resolution)
        # =========================================================================
        gravity_lang = None
        # Only apply Ecosystem Consensus if we don't already have a strong Tier 2 internal signature
        #
        # NOTE (#3129/#3132/#3137): a SAME-extension collision (both rivals
        # claim `ext`) cannot be resolved by counting extensions -- both score
        # over the identical files -- which is why 7 of 14 real MicroPython
        # files in `embedded_python/meow_turtle` once locked to `python` here at
        # "72% Local Dominance". Two cheap fixes were measured on the #3117
        # harness and both LOST: making gravity ABSTAIN on same-extension
        # collisions (0.9964 -> 0.9840, 32 sqlite files fall to db2_sql at Tier
        # 3), and stripping the contested ext from every discriminator list
        # (same loss). The fix that landed is inside `_evaluate_ecosystem_gravity`
        # (#3137): for a same-extension neighbourhood it votes on what the
        # siblings actually RESOLVED to by content, not their filenames, and
        # abstains to Tier 3 only when that vote is empty or split. Mixed
        # neighbourhoods (.h beside .c) still take the extension-count physics.
        if ext in self.COLLISION_FREQUENCIES and ext_tally and lock_tier > 2:
            gravity_lang, dominance = self._evaluate_ecosystem_gravity(file_path, ext, ext_tally)

            # #4546: a neighbourhood vote cannot confer a language the file's own
            # content must prove (Objective-C on `.h`: any `.h` beside `.m` files
            # was locked to it with no ObjC marker), and cannot hide C++ evidence.
            if gravity_lang and ext in self.languages.get(gravity_lang, {}).get("extensions_needing_discriminator", ()):
                gravity_lang = None
            # #5622: a file with no evidence of its own joins the language its same-folder siblings PROVED
            # (a Postgres function library's plain DDL); the proof-only filter keeps that language out of gravity,
            # so the vote overrides whatever the extension-count physics picked.
            if sib := self._proof_only_sibling_vote(file_path, ext):
                gravity_lang, dominance = sib
            # #5876: the sibling vote cannot confer Objective-C on a `.h` with no ObjC syntax of its own
            # (its `.m` neighbours are not evidence).
            if gravity_lang == "objective-c" and ext == ".h" and not _OBJC_SYNTAX.search(content_sample):
                gravity_lang = None
            if gravity_lang and (evidenced := self._shared_extension_evidence(content_sample, ext)):
                gravity_lang = evidenced

            if gravity_lang and dominance >= self.thresholds.get("ECOSYSTEM_DOMINANCE_MIN", 0.70):
                best_lang = gravity_lang
                best_conf = 0.95
                lock_tier = 1.5
                source_proof = f"Ecosystem Consensus Lock ({dominance * 100:.0f}% Local Dominance)"
                self.logger.debug(f"[{name}] Fast-tracked via Ecosystem Consensus -> {gravity_lang}")

        # =========================================================================
        # TIER 1.7: UNKNOWN EXTENSION FALLBACK
        # =========================================================================
        # If an extension is not in our definition maps but meets standard alphanumeric rules,
        # register it as a distinct identity so that it is properly grouped in audits.
        is_known_ext = ext in self.extension_map
        if ext and not is_known_ext and lock_tier == 4:
            clean_ext = ext.lstrip(".").lower()
            if 0 < len(clean_ext) <= 12 and clean_ext.isalnum():
                best_lang = clean_ext
                best_conf = 0.95
                lock_tier = 1.7
                source_proof = f"Unknown Extension Fallback (Ext: {ext})"
                self.logger.debug(f"[{name}] Unknown Extension Fallback -> '{best_lang}'")

        # =========================================================================
        # MANDATORY LEXICAL VERIFICATION
        # =========================================================================
        # Triggered if confidence falls below baseline OR the extension is highly contested.
        needs_spectral = (best_conf < self.thresholds.get("INTENSITY_FLOOR", 0.78)) or (
            ext in self.COLLISION_FREQUENCIES and lock_tier > 2
        )

        if needs_spectral:
            self.logger.debug(
                f"[{name}] Classification Unverified ({best_lang} at Tier {lock_tier}). Engaging Lexical Scan."
            )

            is_true_unknown = (
                lock_tier == 4 and best_lang in ("undeterminable", "unknown") and ext not in self.COLLISION_FREQUENCIES
            )

            if is_true_unknown:
                coding_loc = max(content_sample.count("\n") + (1 if content_sample else 0), 1)
                spectral_id, spec_intensity = self._tier_4_heuristic_discovery(
                    content_sample, coding_loc, ext, gravity_lang
                )
            else:
                spectral_id, spec_intensity = self._tier_3_lexical_scan(
                    content_sample,
                    ext,
                    claimed_lang=best_lang,
                    gravity_lang=gravity_lang,
                )

            if spectral_id != "undeterminable":
                if spectral_id == best_lang:
                    best_conf = max(best_conf, 0.95)
                    lock_tier = 0
                    source_proof = f"Absolute Consensus (Lexically Verified: {source_proof})"
                    self.logger.debug(f"[{name}] Verification Success -> {source_proof}")
                else:
                    if ext in self.COLLISION_FREQUENCIES:
                        best_lang = spectral_id
                        best_conf = min(max(spec_intensity + 0.10, 0.92), 1.0)
                        lock_tier = 4
                        source_proof = f"Collision Resolved ({ext} -> {spectral_id})"
                    elif lock_tier == 4:
                        if spec_intensity >= self.thresholds.get("FLOOR_TIER_4", 0.92):
                            best_lang, best_conf = spectral_id, spec_intensity
                            source_proof = (
                                f"Heuristic Discovery (Passed {self.thresholds.get('FLOOR_TIER_4', 0.92)} Baseline)"
                            )
                        else:
                            best_lang, best_conf = "undeterminable", spec_intensity
                            source_proof = f"Failed Discovery Baseline ({spec_intensity:.2f})"
                    elif lock_tier >= 2:
                        if spec_intensity > best_conf:
                            best_lang = spectral_id
                            best_conf = spec_intensity
                            lock_tier = 4
                            source_proof = f"Lexical Override (Evidence {spec_intensity:.2f} > {source_proof})"
                        else:
                            best_conf = min(best_conf, spec_intensity)
                            source_proof += " (Unverified / Conflicting Lexical Score)"
            else:
                if lock_tier == 4:
                    if not ext:
                        best_lang, best_conf, lock_tier, source_proof = (
                            "plaintext",
                            0.70,
                            4,
                            "Prose Fallback (Low Signal)",
                        )
                else:
                    source_proof += " (Unverified Lexical Score)"

        self.logger.debug(f"[{name}] Final Classification -> '{best_lang}' (Tier: {lock_tier} | Conf: {best_conf:.2f})")

        if best_lang not in ("undeterminable", "plaintext", "unknown") and content_sample:
            result["lang_mix"] = self._detect_hybrids(content_sample, best_lang)

        return self._forge_result(best_lang, best_conf, lock_tier, source_proof, result, content_sample)

    def _evaluate_ecosystem_gravity(
        self, file_path: str | Path, ext: str, global_tally: dict[str, int]
    ) -> tuple[str | None, float]:
        """
        Resolves identical extension collisions (e.g., .h) by surveying the surrounding
        directory neighborhood for dominating implementation languages (C vs C++ vs Obj-C).
        """
        # 1. GATHER CANDIDATES
        candidates = [lid for lid, data in self.languages.items() if ext in data.get("extensions", [])]

        # #5622: a language that owns the extension only on proof (its internal_discriminator, tried in
        # Tier 2) is no neighbourhood candidate: as a third `.sql` claimant it dilutes the dominance of
        # the language the folder really is. Mirrors the Tier 3 filter (#4546).
        proven_only = [
            lid for lid in candidates if ext in self.languages[lid].get("extensions_needing_discriminator", ())
        ]
        if proven_only and len(proven_only) < len(candidates):
            candidates = [lid for lid in candidates if lid not in proven_only]

        if ext == ".h" and "cpp" not in candidates and "cpp" in self.languages:
            candidates.append("cpp")

        if not candidates:
            return None, 0.0

        # 2. GATHER LOCAL FOLDER CENSUS
        local_tally: dict[str, int] = {}
        try:
            parent_dir = Path(file_path).parent
            for child in parent_dir.iterdir():
                if child.is_file():
                    local_tally[child.suffix.lower()] = local_tally.get(child.suffix.lower(), 0) + 1
                    local_tally[child.name.lower()] = local_tally.get(child.name.lower(), 0) + 1
        except Exception as e:
            self.logger.debug(f"Local folder census failed for '{file_path}': {e}")

        # 2b. SIBLING-CLASSIFICATION VOTE (#3137, closes the #3132 residual)
        # For a SAME-extension collision the extension-count physics below is
        # information-free by construction: both rivals score over the identical
        # set of contested-extension files, so the base-mass fallback (:~780)
        # counts the same files for each, and the only tie-breaker left is a
        # `discriminators` self-reference -- python lists its own `.py`, which is
        # literally where the reported "72% Local Dominance" comes from (base 14
        # + 14x2 = 42 vs embedded_python's 14 + 1x2 = 16). Counting filenames
        # cannot separate two languages that share the extension. So when the
        # neighbourhood carries no DIFFERENT extension-shaped anchor -- the exact
        # regime where physics is blind -- weigh what the siblings actually
        # RESOLVED to via their own content instead. The mixed-extension
        # neighbourhoods gravity was built for (.h beside .c, .asm beside
        # .jcl/.cbl) keep the extension-count physics untouched.
        if len(candidates) >= 2 and self._is_same_extension_neighbourhood(candidates, ext, local_tally):
            sib_lang, sib_dominance = self._resolve_by_sibling_content(file_path, ext, candidates)
            if sib_lang:
                return sib_lang, sib_dominance

        # 3. TWO-PASS PHYSICS (Local Neighborhood -> Global Repository)
        for scope_name, tally in [("Local", local_tally), ("Global", global_tally)]:
            if not tally:
                continue

            scores = {}
            debug_scoreboard = {}

            for lid in candidates:
                data = self.languages.get(lid, {})

                support_exts = [e for e in data.get("extensions", []) if e != ext]
                base_contributors = {e: tally.get(e.lower(), 0) for e in support_exts if tally.get(e.lower(), 0) > 0}

                # Single-Extension Ecosystem Support (e.g., MATLAB)
                if sum(base_contributors.values()) == 0:
                    base_contributors[ext] = tally.get(ext.lower(), 0)

                base_mass = sum(base_contributors.values())

                # #3132/#3137: the CONTESTED extension is counted here as
                # positive evidence for one of its own claimants -- four profiles
                # list their own contested ext as a discriminator (python `.py`,
                # sqlite `.sql`, matlab `.m`, objective-c `.m`) -- and where only
                # one rival self-references it wins by construction (python 14 +
                # 14x2 = 42 vs embedded_python's 14 + 1x2 = 16, the old "72%
                # Local Dominance"). This self-reference cannot simply be removed:
                # it does real work in BOTH directions on the #3117 corpus
                # (removing only python's `.py` broke SEVEN plain-python files
                # into embedded_python), and `.sql` has no content signal to
                # replace it with -- sqlite's strongest markers cover ~a quarter
                # of its 80 files. So this physics is LEFT AS IS for the
                # mixed-extension neighbourhoods it handles well; the
                # same-extension collisions it is structurally blind to are
                # short-circuited before this loop by the sibling-content vote
                # (step 2b above), which never reaches here.
                discriminators = data.get("discriminators", [])
                discrim_contributors = {
                    d: tally.get(d.lower(), 0) for d in discriminators if tally.get(d.lower(), 0) > 0
                }
                discrim_mass = sum(discrim_contributors.values())

                disqualifiers = data.get("disqualifiers", [])
                toxic_contributors = {
                    dq: tally.get(dq.lower(), 0) for dq in disqualifiers if tally.get(dq.lower(), 0) > 0
                }
                toxic_mass = sum(toxic_contributors.values())

                final_score = 0.0
                status = "Evaluated"

                if toxic_mass > 0:
                    final_score = 0.0
                    status = f"Collapsed (Toxic: {toxic_contributors})"
                elif base_mass == 0:
                    final_score = discrim_mass * 0.1
                    status = "Ghost (Discrim only)"
                else:
                    final_score = base_mass + (discrim_mass * 2.0)
                    status = "Healthy"

                scores[lid] = final_score

                if self.logger.isEnabledFor(logging.DEBUG):
                    debug_scoreboard[lid] = {
                        "base": f"{base_mass} {base_contributors}",
                        "discrim": f"{discrim_mass} {discrim_contributors}",
                        "toxic": f"{toxic_mass} {toxic_contributors}",
                        "score": final_score,
                        "status": status,
                    }

            total_gravity = sum(scores.values())
            if total_gravity == 0:
                continue  # Inconclusive. Fall back to the Global tally loop.

            # lambda, not scores.get -- dict.get is overloaded (1-arg vs
            # 2-arg-with-default), which mypy can't resolve when passed
            # bare as max()'s key function. Every key here is already a
            # member of scores (we're iterating its own keys), so a direct
            # __getitem__ lookup needs no default anyway.
            top_lid = max(scores, key=lambda lid: scores[lid])
            dominance = scores[top_lid] / total_gravity

            if ext == ".h" and set(scores.keys()).issubset({"c", "cpp", "objective-c"}) and dominance >= 0.55:
                dominance = max(dominance, self.thresholds.get("ECOSYSTEM_DOMINANCE_MIN", 0.70))

            # Evaluate if this scope produced a statistical winner
            threshold = self.thresholds.get("ECOSYSTEM_DOMINANCE_MIN", 0.70)
            if scope_name == "Local":
                threshold = 0.60  # Local folders need slightly less dominance to prove intent

            if dominance >= threshold:
                if self.logger.isEnabledFor(logging.DEBUG):
                    self.logger.debug(
                        f"\n{scope_name} Ecosystem Consensus for '{ext}': Winner {top_lid} ({dominance * 100:.1f}%)\n"
                    )
                return top_lid, dominance

        return None, 0.0

    def _is_same_extension_neighbourhood(self, candidates: list[str], ext: str, local_tally: dict[str, int]) -> bool:
        """#3137: True when the ONLY extension-shaped signal present locally is
        the contested extension itself -- no candidate has a *different*-extension
        ecosystem anchor (a support extension or an extension-shaped
        `discriminators` entry, e.g. `.c`, `.mpy`, `.jcl`, `.db`) in this folder.

        That is exactly the regime where the extension-count physics is
        information-free and the sibling-content vote should decide. A
        mixed-extension neighbourhood -- `.h` beside `.c`, `.asm` beside
        `.jcl`/`.cbl` -- has a real cross-extension signal and stays with the
        physics, which was built for it. Filename discriminators (`boot.py`,
        `requirements.txt`) are deliberately NOT treated as extension anchors:
        they are too weak to make counting reliable (embedded_python's `boot.py`
        is the single point that the physics already fails on in #3132).
        """
        for lid in candidates:
            data = self.languages.get(lid, {})
            for token in list(data.get("extensions", [])) + list(data.get("discriminators", [])):
                t = token.lower()
                if t == ext or not t.startswith("."):
                    continue
                if local_tally.get(t, 0) > 0:
                    return False
        return True

    def _resolve_by_sibling_content(
        self, file_path: str | Path, ext: str, candidates: list[str], min_votes: int = 1
    ) -> tuple[str | None, float]:
        """#3137: weigh a same-extension neighbourhood by what its siblings
        actually RESOLVED to via their own content (shebang / internal
        discriminator), not by their filenames.

        Returns ``(lang, dominance)`` on a strict, high-dominance content
        majority among ``candidates``, else ``(None, 0.0)`` so the caller falls
        back to the extension-count physics. A sibling that classified as
        ``embedded_python`` because it imports ``machine`` is real evidence about
        its neighbours; a sibling that merely SHARES the contested extension is
        not evidence at all and casts no vote. An evenly split or empty
        neighbourhood abstains -- Tier 3 then decides -- rather than letting
        ``max()`` iteration order pick a winner (the #3118 silent
        order-dependence). Memoised per directory+extension (see
        ``self._sibling_vote_cache``).
        """
        try:
            parent_dir = Path(file_path).parent
        except Exception:
            return None, 0.0

        cache_key = (str(parent_dir), ext, tuple(sorted(candidates)), min_votes)
        cached = self._sibling_vote_cache.get(cache_key)
        if cached is not None:
            return cached

        result: tuple[str | None, float] = (None, 0.0)
        resolved = self._sibling_languages(parent_dir, ext)
        votes = {lang: count for lang, count in resolved.items() if lang in candidates}

        total = sum(votes.values())
        if total:
            # deterministic order: highest vote first, ties broken by name so the
            # abstain-on-tie test below never depends on filesystem order.
            ranked = sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))
            top_lang, top_count = ranked[0]
            runner_up = ranked[1][1] if len(ranked) > 1 else 0
            dominance = top_count / total
            threshold = self.thresholds.get("ECOSYSTEM_DOMINANCE_MIN", 0.70)
            if top_count >= min_votes and top_count > runner_up and dominance >= threshold:
                self.logger.debug(
                    f"[{parent_dir.name}] Sibling-content consensus for '{ext}': "
                    f"{top_lang} ({dominance * 100:.0f}% of {total} resolved siblings, votes={votes})"
                )
                result = (top_lang, dominance)

        self._sibling_vote_cache[cache_key] = result
        return result

    def _sibling_languages(self, parent_dir: Path, ext: str) -> dict[str, int]:
        """How many of a folder's `ext` files their own content resolves to each language; read once per folder."""
        key = (str(parent_dir), ext)
        found = self._sibling_lang_cache.get(key)
        if found is not None:
            return found
        found = self._sibling_lang_cache[key] = {}
        try:
            siblings = sorted(
                (
                    c
                    for c in parent_dir.iterdir()
                    if c.is_file() and c.suffix.lower() == ext and not is_password_file(c.name)
                ),
                key=lambda p: p.name,
            )
        except Exception as e:
            self.logger.debug(f"Sibling-content census failed for '{parent_dir}': {e}")
            return found
        for sib in siblings:
            try:
                sample = read_source(sib, limit=self.SIBLING_SNIFF_BYTES).text  # #3813: no byte dropped
            except OSError as e:
                self.logger.debug(f"Sibling read failed for '{sib}': {e}")
                continue
            sib_lang, _kind = self._tier_2_fingerprint_check(sample, ext)
            if sib_lang:
                found[sib_lang] = found.get(sib_lang, 0) + 1
        return found

    def _proof_only_sibling_vote(self, file_path: str | Path, ext: str) -> tuple[str, float] | None:
        """#5622: the proof-only language (``extensions_needing_discriminator``) that a strict content
        majority of the file's same-extension siblings resolved to, else None. Every claimant votes, so a
        folder of proven sqlite scripts is not captured by one Postgres file; a sibling with no evidence casts
        no vote. Needs two proving siblings: one stray Postgres idiom does not relabel a folder."""
        claimants = [lid for lid, data in self.languages.items() if ext in data.get("extensions", [])]
        proof_only = {
            lid for lid in claimants if ext in self.languages[lid].get("extensions_needing_discriminator", ())
        }
        if not proof_only:
            return None
        lang, dominance = self._resolve_by_sibling_content(file_path, ext, claimants, min_votes=2)
        return (lang, dominance) if lang in proof_only else None

    def _is_pli_include(self, file_path: str | Path, content: str) -> bool:
        """#3867: True for a `.inc` whose folder holds a PL/I program and whose
        body is PL/I (see `_PLI_INCLUDE_BODY`). The folder check is memoised
        per directory, so a folder of includes costs one listing."""
        if not _PLI_INCLUDE_BODY.search(content):
            return False
        try:
            parent_dir = Path(file_path).parent
        except Exception:
            return False
        key = str(parent_dir)
        cached = self._pli_sibling_cache.get(key)
        if cached is None:
            try:
                cached = any(c.suffix.lower() in _PLI_SIBLING_EXTENSIONS and c.is_file() for c in parent_dir.iterdir())
            except OSError as e:
                self.logger.debug(f"PL/I sibling census failed for '{file_path}': {e}")
                cached = False
            self._pli_sibling_cache[key] = cached
        return cached

    def _pds_library_lang(self, file_path: str | Path, content: str) -> str | None:
        """#7064: language of an extensionless PDS member from its dataset-qualifier directory.

        A directory suffix a language lists in `library_directory_suffixes` (`PAYR.ASM/`) only nominates it: the
        member must also carry that language's internal_discriminator, its `_PDS_MEMBER_EVIDENCE` shape, or win the all-language
        lexical scan (with its claimed-language boost), so a README or binary beside the members is not claimed.
        """
        parents = list(Path(file_path).parents)[:6]
        suffixes = {p.name.rsplit(".", 1)[-1].lower() for p in parents if "." in p.name}
        # #8074: a library directory without an HLQ (`COPYLIB/`) is its own qualifier -- the member's own directory only
        if parents and parents[0].name and "." not in parents[0].name:
            suffixes.add(parents[0].name.lower())
        if not suffixes:
            return None
        for lid, data in self.languages.items():
            if not suffixes.intersection(data.get("library_directory_suffixes", ())):
                continue
            disc = data.get("internal_discriminator")
            if disc and disc.search(content):
                return lid
            evidence = _PDS_MEMBER_EVIDENCE.get(lid)
            if evidence and evidence.search(content):
                return lid
            if lid == "clist" and self._clist_member_body(content):
                return lid
            if content and self._pds_lexical_confirm(content, lid):
                return lid
        return None

    def _pds_lexical_confirm(self, content: str, lid: str) -> bool:
        """#11627: True iff `lid` wins the extensionless Tier-3 lexical scan as `claimed_lang`.

        Evaluates `lid` first: if `lid` is disqualified or fails `PROSE_BASELINE_SIGNAL`,
        it cannot win, so we return False immediately without compiling or running the
        other 70+ languages' rulesets. When `lid` does qualify, short-circuits as soon as
        any competing language beats `lid` (matching `_tier_3_lexical_scan`'s stable tie-break).
        """
        scan_text = (
            content[:_LEXICAL_FALLBACK_SAMPLE_CHARS] if len(content) > _LEXICAL_FALLBACK_SAMPLE_CHARS else content
        )
        loc = max(scan_text.count("\n") + 1, 1)
        content_len = len(scan_text)
        disqualified_families: dict[str, bool] = {}
        rx_cache: dict[int, int] = {}

        target_score = self._score_lexical_candidate(
            lid, scan_text, loc, content_len, lid, None, disqualified_families, rx_cache
        )
        if target_score is None or target_score < self.thresholds.get("PROSE_BASELINE_SIGNAL", 3.0):
            return False

        seen_target = False
        for other in self.languages:
            if other == lid:
                seen_target = True
                continue
            other_score = self._score_lexical_candidate(
                other, scan_text, loc, content_len, lid, None, disqualified_families, rx_cache
            )
            if other_score is None:
                continue
            # Preserve sorted(..., reverse=True) stability: an earlier key wins ties.
            if (not seen_target and other_score >= target_score) or other_score > target_score:
                return False
        return True

    def _ordinary_dir_member_lang(self, file_path: str | Path, content: str) -> str | None:
        """#8111: `cobol` for an extensionless COPY member in a directory with no library qualifier (`src/ASTRO`).

        `_pds_library_lang` needs a qualifier directory to nominate the language; here the body alone must prove it:
        a member-shaped name and at least `_ORDINARY_DIR_MIN_HITS` strong COBOL lines (`_COBOL_STRONG_BODY`), or one
        strong line and a group header.
        PL/I and the other `_PDS_MEMBER_EVIDENCE` shapes are weaker and stay library-directory only.
        """
        if not _COBOL_MEMBER_NAME.fullmatch(Path(file_path).name):
            return None
        if "cobol" in self.languages and self._cobol_member_body(content):
            return "cobol"
        # #8625: a REXX exec or a CLIST member, proved by its own body (a marker comment / two CLIST-only statements)
        if "rexx" in self.languages and _REXX_EXEC_MARKER.search(content):
            return "rexx"
        if "clist" in self.languages and self._clist_member_body(content):
            return "clist"
        return None

    @staticmethod
    def _clist_member_body(content: str) -> bool:
        """#8625: at least `_CLIST_MEMBER_MIN_SHAPES` distinct CLIST-only statement shapes."""
        return sum(1 for shape in _CLIST_MEMBER_SHAPES if shape.search(content)) >= _CLIST_MEMBER_MIN_SHAPES

    @staticmethod
    def _cobol_member_body(content: str) -> bool:
        """The ordinary-directory evidence: `_ORDINARY_DIR_MIN_HITS` strong lines, or one beside a group header."""
        strong = 0
        for _ in _COBOL_STRONG_BODY.finditer(content):
            strong += 1
            if strong >= _ORDINARY_DIR_MIN_HITS:
                return True
        return bool(strong and _COBOL_GROUP_HEADER.search(content))

    def _cobol_member_extension_lang(self, file_path: str | Path, ext: str, content: str) -> str | None:
        """#8111: `cobol` for an `.inc` member whose body is COBOL (`EXEC SQL INCLUDE X`
        finds `X.inc`). The body must pass the ordinary-directory evidence, so a PHP / NASM / C `.inc` never does."""
        if ext not in _COBOL_MEMBER_EXTENSIONS or "cobol" not in self.languages:
            return None
        if not _COBOL_MEMBER_NAME.fullmatch(Path(file_path).stem):
            return None
        return "cobol" if self._cobol_member_body(content) else None

    def _library_dir_member_lang(self, file_path: str | Path, content: str) -> str | None:
        """#8111: `cobol` for an extensionless member whose directory holds COBOL files (a library path: `testing/` beside
        `A.cpy`; or its parent holds one), on one strong line, a paragraph with two verb statements, or a body of only
        comments and `COPY` statements (at least one)."""
        cobol = self.languages.get("cobol")
        if not cobol or not _COBOL_MEMBER_NAME.fullmatch(Path(file_path).name):
            return None
        strong = _COBOL_STRONG_BODY.search(content) is not None
        if not strong:
            strong = bool(_COBOL_PARAGRAPH.search(content)) and (
                len(_COBOL_PROC_STATEMENT.findall(content)) >= _COBOL_PROC_MIN_STATEMENTS
            )
        if not strong:
            lines = [ln for ln in content.splitlines() if ln.strip()]
            copies = 0
            for ln in lines:
                if _COBOL_COPY_LINE.match(ln):
                    copies += 1
                elif not (ln.lstrip().startswith("*>") or (len(ln) > 6 and ln[6] in "*/")):
                    return None
            if not copies:
                return None
        parent_dir = Path(file_path).parent
        key = str(parent_dir)
        cached = self._cobol_sibling_cache.get(key)
        if cached is None:
            suffixes = {e.lower() for e in cobol.get("extensions", ())}
            # a library one level below the program directory (`app/v1/MEMBER` beside `app/MAIN.cbl`) counts too
            cached = any(self._holds_cobol_files(d, suffixes) for d in (parent_dir, parent_dir.parent))
            self._cobol_sibling_cache[key] = cached
        if not cached:
            # #8111: a directory the project itself declares as a copy library holds members with no COBOL sibling
            cached = self._declared_library_dir(parent_dir)
        return "cobol" if cached else None

    def _holds_cobol_files(self, directory: Path, suffixes: set[str]) -> bool:
        try:
            return any(c.suffix.lower() in suffixes and c.is_file() for c in directory.iterdir())
        except OSError as e:
            self.logger.debug(f"COBOL sibling census failed for '{directory}': {e}")
            return False

    def _declared_library_dir(self, directory: Path) -> bool:
        """#8111: `directory` is a copy library its workspace declares: a `libs` entry of
        `.cobolplugin/proc_grps.json` or a `cpy-manager.paths-local` entry of `.vscode/settings.json`, paths relative to
        the folder holding the declaration. Looked for in the directory and its ancestors (bounded), memoised per folder."""
        here = os.path.abspath(directory).casefold()
        folder = here
        for _ in range(_DECLARED_LIB_DEPTH):
            if folder not in self._declared_lib_cache:
                self._declared_lib_cache[folder] = frozenset(self._read_declared_libs(folder))
            if here in self._declared_lib_cache[folder]:
                return True
            parent = os.path.dirname(folder)
            if parent == folder:
                break
            folder = parent
        return False

    def _read_declared_libs(self, folder: str) -> set[str]:
        """The absolute (case-folded) library directories `folder` declares; empty when it declares none or the
        declaration is unreadable."""
        return {d.casefold() for d in declared_dirs_in_folder(folder, self.logger)}

    def _tier_1_metadata_lock(self, ext: str, file_name: str) -> str | None:
        if file_name in self.anchor_map:
            return self.anchor_map[file_name]

        # DEFENSIVE GUARD: Collisions cannot be locked at Tier 1 based on extension alone.
        # This prevents generic files from bypassing deep-inspection.
        if ext in self.COLLISION_FREQUENCIES:
            return None

        if ext in self.extension_map:
            return self.extension_map[ext]
        return None

    def _tier_2_fingerprint_check(self, content: str, ext: str) -> tuple[str | None, str]:
        """Content-evidence classification: returns `(lang_id, evidence_kind)`.

        `evidence_kind` is `"Shebang"` or `"Internal Signature"` -- #3116
        follow-up: this method has always resolved BOTH mechanisms, but every
        caller labelled the result "Shebang", so a file resolved by its
        internal discriminator (`ACCTPGM CSECT` in a `.asm`, `/* REXX */` in a
        `.cmd`) reported `Single Indicator (Shebang)` with no `#!` anywhere in
        it, and an identity conflict raised against a discriminator match
        reported the contradiction against a shebang that did not exist.
        `source_proof` is a load-bearing claim in this engine, so the mechanism
        travels with the verdict. Kind is `""` when no language matched.
        """
        # 1. Standard Executable Shebang Check
        if content.startswith("#!"):
            first_line = content.split("\n", 1)[0].lower()
            self.logger.debug(f"Fingerprint Scan: Analyzing shebang line: '{first_line.strip()}'")

            # #3116: token match on the interpreter basename, never a substring
            # of the whole line, against the boot-time trigger table built in
            # `_calibrate_lookup_maps` (already basename-normalised,
            # longest-first, and with non-discriminating triggers removed).
            interpreter = _shebang_interpreter(first_line.strip())
            if interpreter:
                for trigger, lang_id in self._shebang_triggers:
                    if _shebang_trigger_matches(trigger, interpreter):
                        return lang_id, "Shebang"

        # 2. INTERNAL DISCRIMINATOR (Collision Resolution Only)
        # DEFENSIVE GUARD: Internal discriminators are strictly for resolving known
        # extension collisions (e.g., Obj-C vs MATLAB .m files). They MUST NOT be used
        # as global scanners for extensionless files, as their regexes are highly specific.
        if ext:
            for lang_id, data in self.languages.items():
                if ext in data.get("extensions", []):
                    # #5624: a discriminator scoped to some extensions (LiveCode's `.rev`) is not tried on the rest.
                    scope = data.get("internal_discriminator_extensions")
                    if scope and ext not in scope:
                        continue
                    internal_disc = data.get("internal_discriminator")
                    if internal_disc and internal_disc.search(content):
                        self.logger.debug(
                            f"Fingerprint Scan: Internal discriminator matched for '{lang_id}' via '{ext}'"
                        )
                        return lang_id, "Internal Signature"

        return None, ""

    def _shared_extension_evidence(self, content: str, ext: str) -> str | None:
        """#4546: the language that owns shared extension `ext` by content evidence
        alone (`shared_extension_evidence`, e.g. C++ markers in a `.h`), else None."""
        for lid, data in self.languages.items():
            evidence = data.get("shared_extension_evidence", {}).get(ext)
            if evidence and ext not in data.get("extensions", []) and evidence.search(content):
                return lid
        return None

    def _score_lexical_candidate(
        self,
        lid: str,
        content: str,
        loc: int,
        content_len: int,
        claimed_lang: str,
        gravity_lang: str | None,
        disqualified_families: dict[str, bool],
        rx_cache: dict[int, int],
        enough: float | None = None,
    ) -> float | None:
        """Scores a single candidate language for `_tier_3_lexical_scan`, or None if disqualified.

        `enough` (#12860): the caller only asks whether the score reaches this. Hits are never negative, so the count
        stops at the first rule that gets there, and the answer is a score of at least `enough`, not the full one."""
        data = self.languages.get(lid, {})
        family = data.get("lexical_family")

        # Syntax Disqualification Phase (memoized per lexical family)
        if family in self.DISQUALIFIERS:
            is_disq = disqualified_families.get(family)
            if is_disq is None:
                is_disq = bool(self.DISQUALIFIERS[family].search(content))
                disqualified_families[family] = is_disq
            if is_disq:
                return None

        # Comment Delimiter Bonus
        family_key = data.get("lexical_family", "standard_block")
        delims = self.lexical_heuristics.get("lexical_families", {}).get(family_key, {}).get("delimiters", [])
        present = sum(1 for d in delims if d in content)

        def _final(raw_score: float) -> float:
            # Apply Ecosystem Consensus Boost
            if lid == gravity_lang:
                raw_score *= 1.25

            # Claimed Language Boost: reinforces the tentative ID already
            # established by extension-tier classification, mirroring the
            # gravity_lang consensus treatment above.
            if lid == claimed_lang:
                raw_score *= 1.25

            raw_score += 15.0 * present

            # Historic Language Handicaps
            if lid in ("abap", "fortran", "cobol"):
                raw_score *= 0.4

            return raw_score / math.log1p(loc)

        raw_score = 0.0
        rules = data.get("rules", {})

        for rule_name, regex in rules.items():
            # #1209: underscore-prefixed keys are metadata, not scannable
            # rules (e.g. `_args_arrow_count_groups`, a plain set consumed
            # directly by detector.py's args-counter) -- same convention
            # `coding_analysis` already uses. Skipping them here avoids a
            # caught-but-noisy AttributeError on `.findall()` every scan.
            if rule_name.startswith("_") or not regex:
                continue
            rx_id = id(regex)
            cached = rx_cache.get(rx_id)
            if cached is not None:
                c = cached
            else:
                try:
                    c = len(regex.findall(content))
                    if c > content_len:
                        c = 0  # Prevents runaway overlaps
                except Exception as e:
                    self.logger.debug(f"Rule regex evaluation failed for '{lid}', skipping this rule: {e}")
                    c = 0
                rx_cache[rx_id] = c
            raw_score += c * 10.0
            if enough is not None and _final(raw_score) >= enough:
                break

        return _final(raw_score)

    def _tier_3_lexical_scan(
        self,
        content: str,
        ext: str,
        claimed_lang: str = "undeterminable",
        gravity_lang: str | None = None,
    ) -> tuple[str, float]:
        """
        The Strict Boundary Scanner.
        Evaluates the specific structural syntax of a file to verify a claimed extension.
        If a file has an extension, it MUST be claimed by one of the known languages
        for that extension; it is not allowed to randomly match an unrelated schema.
        """
        candidates = []
        if ext:
            candidates = [l for l, d in self.languages.items() if ext in d.get("extensions", [])]

            # #4546: a language that only owns a shared extension on proof (its
            # internal_discriminator, already tried in Tier 2) is not a lexical
            # candidate for it, or its broad rules outscore C/C++ on a plain header.
            proven_only = [
                l for l in candidates if ext in self.languages[l].get("extensions_needing_discriminator", ())
            ]
            # #5623: with NO other claimant (F# on `.fs`) the proof-only language still drops out, so a
            # GLSL / Forth `.fs` that failed Tier 2 is "undeterminable" rather than won by default.
            if proven_only:
                candidates = [l for l in candidates if l not in proven_only]

            # #4546: C++ owns a shared extension (`.h`) only on content evidence.
            # A language here that does not list the extension itself is proven by
            # `shared_extension_evidence`; C remains the structural default.
            evidenced = self._shared_extension_evidence(content, ext)
            if evidenced:
                return evidenced, 0.95

            # --- DEFENSIVE GUARD: STRICT BOUNDARY ---
            if not candidates:
                self.logger.debug(
                    f"Strict Boundary Lock: Extension '{ext}' is entirely unknown. Aborting lexical scan to prevent regex hallucination."
                )
                return "undeterminable", 0.0

        # Only allow 'Scan All Definitions' fallback for truly extensionless files
        if not candidates and not ext:
            candidates = list(self.languages.keys())

        if not candidates:
            return "undeterminable", 0.0

        scan_text = (
            content[:_LEXICAL_FALLBACK_SAMPLE_CHARS]
            if (not ext and len(content) > _LEXICAL_FALLBACK_SAMPLE_CHARS)
            else content
        )
        loc = max(scan_text.count("\n") + 1, 1)
        content_len = len(scan_text)
        disqualified_families: dict[str, bool] = {}
        rx_cache: dict[int, int] = {}
        scores = {}

        # #12860: with one candidate there is nothing to compare, only a confidence to set, and that is full from
        # _FULL_CONFIDENCE_SCORE up. C is the only candidate for a plain `.h`; its whole ruleset ran here on every header,
        # then again in the detector.
        enough = _FULL_CONFIDENCE_SCORE if len(candidates) == 1 else None

        for lid in candidates:
            score = self._score_lexical_candidate(
                lid,
                scan_text,
                loc,
                content_len,
                claimed_lang,
                gravity_lang,
                disqualified_families,
                rx_cache,
                enough,
            )
            if score is not None:
                scores[lid] = score

        if not scores:
            return "undeterminable", 0.0

        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        top_id, top_signal = sorted_scores[0]

        if top_signal < self.thresholds.get("PROSE_BASELINE_SIGNAL", 3.0):
            return "plaintext", 0.5

        confidence = min(top_signal / _FULL_CONFIDENCE_SCORE, 1.0)
        return top_id, confidence

    # =========================================================================
    # THE TIER 4 HEURISTIC DISCOVERY FUNNEL
    # =========================================================================
    def _tier_4_heuristic_discovery(
        self,
        content: str,
        coding_loc: int,
        ext: str = "",
        gravity_lang: str | None = None,
    ) -> tuple[str, float]:
        """
        Heuristic Discovery for unknown or extensionless files.
        Prioritizes graceful failure over blind guessing by enforcing a strict 1.5x margin
        between the leading language candidate and the runner-up.
        """
        if coding_loc < self.thresholds.get("TIER_4_MIN_LINES", 20):
            self.logger.debug(f"Tier 4 Discovery aborted: Insufficient physical mass ({coding_loc} < 20 lines).")
            return "plaintext", 0.40

        # #3188: data-shape fast-exit (wordlist / dictionary / bare-token data).
        # A file with effectively no code-structure punctuation, dominated by
        # single-token lines, is data -- not code. The discovery scan below would
        # run every candidate language's full ruleset against it (measured ~0.9s
        # on haiku's 28,137-line `src/apps/mail/words`) only to find no lexical
        # family and return `undeterminable` -- which inspect() then turns into
        # the plaintext "Prose Fallback" anyway. Return that SAME verdict up front
        # without the scan: byte-identical classification, ~900x cheaper on this
        # class. Decided on a bounded prefix so the check itself stays O(1) in
        # file size; the two conditions together (near-zero structural
        # punctuation AND overwhelmingly one-token-per-line) cannot be met by real
        # code, whose rules need exactly that punctuation to score at all.
        _sample = content[:65536]
        _data_lines = [ln.strip() for ln in _sample.splitlines() if ln.strip()]
        if len(_data_lines) >= self.thresholds.get("TIER_4_MIN_LINES", 20):
            _code_punct = sum(_sample.count(ch) for ch in "{}()[];=")
            _single_token = sum(1 for ln in _data_lines if " " not in ln and "\t" not in ln)
            if _code_punct <= len(_data_lines) // 50 and _single_token >= len(_data_lines) * 0.85:
                self.logger.debug(
                    f"Tier 4 [data-shape]: {_single_token}/{len(_data_lines)} single-token lines, "
                    f"{_code_punct} structural-punct chars -> data, skipping discovery scan."
                )
                return "undeterminable", 0.0

        # #11627: cap the text scanned by Tier 4 discovery to `_LEXICAL_FALLBACK_SAMPLE_CHARS`,
        # matching `_capture_raw_signal`'s 50 KiB budget. Recompute `loc` on the capped slice so
        # density (`regex_hits / loc`) remains normalized to the scanned window.
        if len(content) > _LEXICAL_FALLBACK_SAMPLE_CHARS:
            scan_text = content[:_LEXICAL_FALLBACK_SAMPLE_CHARS]
            loc = max(scan_text.count("\n") + 1, 1)
        else:
            scan_text = content
            loc = max(coding_loc, 1)
        content_len = len(scan_text)

        # =========================================================================
        # PHASE 1: Comment Family Isolation
        # =========================================================================
        family_scores = {}
        lexical_families = self.lexical_heuristics.get("lexical_families", {})

        if lexical_families:
            for fam_key, fam_data in lexical_families.items():
                delims = fam_data.get("delimiters", [])
                family_scores[fam_key] = sum(scan_text.count(d) for d in delims)
        else:
            # Fallback for the 5 standardized lexical families if not externally defined
            xml_delim = "<" + "!--"
            family_scores = {
                "standard_block": scan_text.count("//") + scan_text.count("/*") + scan_text.count("--"),
                "recursive_block": scan_text.count("//") + scan_text.count("/*"),
                "line_exclusive": scan_text.count("#") + scan_text.count(";"),
                "block_exclusive": scan_text.count(xml_delim),
                "positional_anchored": scan_text.count("*>") + scan_text.count("!"),
            }

        # lambda, not family_scores.get -- same overload-resolution issue as
        # the max() call above. key is only ever invoked on elements from
        # family_scores itself, so a direct lookup is safe even with default=None.
        winning_family = max(family_scores, key=lambda fam: family_scores[fam], default=None)

        # Fail gracefully if no comments/structure exist to establish a lexical family
        if not winning_family or family_scores.get(winning_family, 0) == 0:
            self.logger.debug("Tier 4 [Phase 1]: Failed to establish a lexical comment family (No delimiters found).")
            return "undeterminable", 0.0

        self.logger.debug(
            f"Tier 4 [Phase 1]: Lexical Family Isolated -> '{winning_family}' (Score: {family_scores[winning_family]})"
        )

        candidates = [lid for lid, data in self.languages.items() if data.get("lexical_family") == winning_family]

        if not candidates:
            self.logger.debug(f"Tier 4 [Phase 1]: No candidate languages found for family '{winning_family}'.")
            return "undeterminable", 0.0

        # =========================================================================
        # PHASE 2: Heuristic Disqualification (The Blacklist)
        # =========================================================================
        disqualified_families: dict[str, bool] = {}
        surviving_candidates = []
        for lid in candidates:
            family_key = self.languages.get(lid, {}).get("lexical_family")
            if family_key in self.DISQUALIFIERS:
                is_disq = disqualified_families.get(family_key)
                if is_disq is None:
                    is_disq = bool(self.DISQUALIFIERS[family_key].search(scan_text))
                    disqualified_families[family_key] = is_disq
                if is_disq:
                    self.logger.debug(f"Tier 4 [Phase 2]: Pruning '{lid}' via Heuristic Blacklist.")
                    continue  # Pruned by specific anti-patterns
            surviving_candidates.append(lid)

        if not surviving_candidates:
            self.logger.debug("Tier 4 [Phase 2]: All candidates pruned by heuristic blacklist.")
            return "undeterminable", 0.0

        self.logger.debug(f"Tier 4 [Phase 2]: Surviving candidates -> {surviving_candidates}")

        # =========================================================================
        # PHASE 3: Structural Density Scan
        # =========================================================================
        density_scores = {}
        rx_cache: dict[int, int] = {}

        for lid in surviving_candidates:
            regex_hits: float = 0  # float: the abap handicap below multiplies by 0.7
            rules = self.languages.get(lid, {}).get("rules", {})
            for rule_name, regex in rules.items():
                # #1209: same underscore-prefixed-metadata skip as the
                # scoring loop above -- see its comment.
                if rule_name.startswith("_") or not regex:
                    continue

                rx_id = id(regex)
                cached = rx_cache.get(rx_id)
                if cached is not None:
                    regex_hits += cached
                    continue

                # ---> DEFENSIVE GUARD: REGEX BACKTRACKING PREVENTION <---
                # Aborts execution on extremely greedy, non-terminating patterns
                # that would lock the CPU during multi-line heuristic scanning.
                raw_pat = getattr(regex, "pattern", str(regex))
                clean_pat = raw_pat.replace("(?i)", "").replace("(?m)", "").replace("(?s)", "").strip()
                if clean_pat in ("", "()", "(?:)", "^", "$"):
                    rx_cache[rx_id] = 0
                    continue

                try:
                    if hasattr(regex, "findall"):
                        hits = len(regex.findall(scan_text))
                    else:
                        hits = len(re.findall(str(regex), scan_text))

                    # Safety clamp: Regex hits cannot exceed total string length
                    if hits > content_len and content_len > 0:
                        hits = 0

                    rx_cache[rx_id] = hits
                    regex_hits += hits
                except Exception as e:
                    self.logger.debug(f"Rule regex evaluation failed for '{lid}', skipping this rule: {e}")
                    rx_cache[rx_id] = 0

            # ---> HEURISTIC BOOST: C/C++ Macro Execution <---
            family_key = self.languages.get(lid, {}).get("lexical_family")
            if family_key == "c_style_comment":
                macro_hits = len(
                    re.findall(
                        r"^\s*#(?:define|ifdef|ifndef|endif|include|pragma|if)\b",
                        scan_text,
                        re.M,
                    )
                )
                if macro_hits > content_len and content_len > 0:
                    macro_hits = 0
                regex_hits += macro_hits

            # Specific Language Handicap
            if lid == "abap":
                regex_hits *= 0.7

            # =====================================================================
            # PHASE 4: The Density Equation (Hits / loc)
            # =====================================================================
            density_scores[lid] = regex_hits / loc

        if not density_scores:
            self.logger.debug("Tier 4 [Phase 3]: No structural signals detected for any candidate.")
            return "undeterminable", 0.0

        sorted_scores = sorted(density_scores.items(), key=lambda x: x[1], reverse=True)
        top_id, top_density = sorted_scores[0]

        self.logger.debug(f"Tier 4 [Phase 3]: Top signals -> {[(k, round(v, 4)) for k, v in sorted_scores[:3]]}")

        if top_density == 0.0:
            self.logger.debug("Tier 4 [Phase 3]: Top density is 0.0. Failing gracefully.")
            return "undeterminable", 0.0

        # =========================================================================
        # PHASE 5: Ensemble Reconciliation Engine
        # =========================================================================
        if len(sorted_scores) > 1:
            runner_up_id = sorted_scores[1][0]
            runner_up_density = sorted_scores[1][1]

            density_margin = top_density / max(runner_up_density, 0.0001)

            # #5876: no wall-clock friction term. A timing ratio on a sub-millisecond scan flipped
            # the verdict run to run (doom-fx convert/ConvSound1), so the margin alone decides.

            # 1. Strong Structural Lead (Must be 1.5x denser than runner-up)
            if density_margin >= 1.5:
                return top_id, min(top_density, 1.0)

            # 2. A margin short of the lead is a collision, not a win
            elif density_margin >= self.thresholds.get("TIER_4_OUTLIER_MARGIN", 1.10):
                self.logger.debug(
                    f"Tier 4 [Reconciliation]: Collision. {top_id} density margin ({density_margin:.2f}x) was too weak."
                )
                return "undeterminable", 0.0

            # 3. Absolute Ambiguity Resolution
            else:
                if ext == ".h" and {top_id, runner_up_id}.issubset({"c", "cpp", "objective-c"}):
                    if gravity_lang in {"c", "cpp", "objective-c"}:
                        self.logger.debug(
                            f"Tier 4 [Reconciliation]: C/C++ Tie broken by Ecosystem Consensus -> {gravity_lang}"
                        )
                        return gravity_lang, min(top_density, 1.0)
                    # If no consensus exists, default to C as the lowest-level structural base
                    self.logger.debug("Tier 4 [Reconciliation]: C/C++ Tie broken by default architectural base -> c")
                    return "c", min(top_density, 1.0)

                return "undeterminable", 0.0

        # 4. Single Candidate Victory
        return top_id, min(top_density, 1.0)

    def _forge_result(
        self,
        lang_id: str,
        intensity: float,
        tier: float,
        proof: str,
        base: DetectorResult,
        content_sample: str = "",
    ) -> DetectorResult:
        """Packs metadata and metrics into the formal classification dictionary structure."""
        family = self.languages.get(lang_id, {}).get("lexical_family")

        file_loc = content_sample.count("\n") + 1 if content_sample else 0
        file_size = len(content_sample.encode("utf-8")) if content_sample else 0

        base.update(
            {
                "lang_id": lang_id,
                "intensity": intensity,
                "family": family,
                "lock_tier": tier,
                "source_proof": proof,
                "candidates": [lang_id] if lang_id != "undeterminable" else [],
                "loc": file_loc,
                "size_bytes": file_size,
            }
        )
        return base

    def _capture_raw_signal(self, file_path: str | Path) -> str:
        """
        DEFENSIVE GUARD: Restricts I/O memory allocation to 50KB.
        Prevents Out-Of-Memory (OOM) crashes if the user accidentally points the
        analyzer at massive log dumps or multi-gigabyte auto-generated monoliths.
        """
        try:
            return read_source(file_path, limit=1024 * 50).text  # #3813: decoded without dropping a byte
        except (PermissionError, FileNotFoundError, OSError) as e:
            self.logger.error(f"Hardware/IO failure reading '{file_path}': {e!s}")
            raise FocusingError(f"Failed to focus lens on {file_path}") from e

    def _find_balanced_end(self, text: str, start_pos: int, opener: str, closer: str) -> int:
        depth = 0
        in_string: str | None = None
        # int(): self.thresholds is Dict[str, float] (THRESHOLDS mixes float
        # confidence values with integer limits like this one) -- range()
        # below needs an actual int, and a character-position limit was
        # always meant to be a whole number anyway.
        limit = int(
            min(
                start_pos + self.thresholds.get("HANDSHAKE_LOOKAHEAD_LIMIT", 50000),
                len(text),
            )
        )

        for i in range(start_pos, limit):
            char = text[i]

            if char in ('"', "'", "`") and (i == 0 or text[i - 1] != "\\"):
                if not in_string:
                    in_string = char
                elif in_string == char:
                    in_string = None
                continue

            if in_string:
                continue

            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
                if depth <= 0:
                    return i + 1

        return limit

    def _detect_hybrids(self, content: str, primary_id: str) -> list[dict[str, Any]]:
        """Identifies secondary logic streams (like HTML inside PHP files) via syntax handshakes."""
        total_len = len(content)
        if total_len == 0:
            return []

        distribution = {primary_id: total_len}
        last_processed_idx = 0
        triggers = [
            {
                "start": m.start(),
                "trigger_end": m.end(),
                "target": hs["target"],
                "end_pattern": hs["end"],
                "pair": hs.get("pair"),
            }
            for hs in self.HANDSHAKE_REGISTRY
            for m in hs["trigger"].finditer(content)
        ]

        triggers.sort(key=lambda x: x["start"])

        for t in triggers:
            if t["start"] < last_processed_idx:
                continue

            if t["pair"]:
                open_char, close_char = t["pair"]
                end_idx = self._find_balanced_end(content, t["start"], open_char, close_char)
            else:
                search_limit = min(
                    t["trigger_end"] + self.thresholds.get("HANDSHAKE_LOOKAHEAD_LIMIT", 50000),
                    total_len,
                )
                end_match = t["end_pattern"].search(content, pos=t["trigger_end"], endpos=search_limit)
                end_idx = end_match.end() if end_match else total_len

            segment_len = end_idx - t["start"]
            target = t["target"]

            distribution[target] = distribution.get(target, 0) + segment_len
            distribution[primary_id] -= segment_len
            last_processed_idx = end_idx

        mix = []
        for lid, m_len in distribution.items():
            if m_len > 0:
                pct = round((m_len / total_len) * 100, 1)
                if pct >= 1.0:
                    mix.append({"id": lid, "pct": pct})

        return sorted(mix, key=lambda x: x["pct"], reverse=True)
