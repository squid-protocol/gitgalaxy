# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""`gitgalaxy evolution`: a one-page, plain-language history of a repository from git history.

    gitgalaxy evolution REPO [--name NAME] [--lang LANG] [--out DIR] [--cache DIR] [--link-base URL]

Read-only on REPO, works offline (no CDN requests, no network), and requires no third-party
dependencies. Streams git history so large repositories (250k+ commits) do not hold every
commit message in memory.

Outputs written to `--out`:
    <name>_evolution.html   self-contained offline report page
    <name>_evolution.json   every computed series and self-check result

Definitions follow the research log (`temporal-crucible`: `docs/sensor-overhaul/sensors/ripple_radius.md`,
"Accounting for all the work"): describe and size, never forecast; every figure carries a confidence label.
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import html
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gitgalaxy.core.source_text import decode_bytes
from gitgalaxy.security.redaction import redact_loose
from gitgalaxy.tools.sensors import evolution_extras, evolution_facts, evolution_scans, evolution_self_check

SCHEMA_VERSION = 1
PARSER_VERSION = "4"

FORTRAN_EXTS: tuple[str, ...] = (".f", ".F", ".f90", ".F90", ".f95", ".F95", ".for", ".FOR")
JS_EXTS: tuple[str, ...] = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
COBOL_EXTS: tuple[str, ...] = (".cbl", ".cob", ".cpy", ".CBL", ".COB", ".CPY")
EXTS: dict[str, tuple[str, ...]] = {
    "c": (".c", ".h", ".cc", ".cpp", ".hpp"),
    "go": (".go",),
    "python": (".py",),
    "rust": (".rs",),
    "fortran": FORTRAN_EXTS,
    "java": (".java",),
    "csharp": (".cs",),
    "javascript": JS_EXTS,
    "php": (".php",),
    "ruby": (".rb",),
    "perl": (".pl", ".pm"),
    "cobol": COBOL_EXTS,
}
_EXT_TO_LANG: dict[str, str] = {ext: lang for lang, exts in EXTS.items() for ext in exts}

# git names a hunk's function only for lines at column 0 unless the language's diff driver is on:
# without it a Python or Rust method edit gets the class name (or none) and is lost.
ATTRIBUTES = (
    "*.go diff=golang\n"
    "*.py diff=python\n"
    "*.rs diff=rust\n"
    "*.java diff=java\n"
    "*.cs diff=csharp\n"
    "*.php diff=php\n"
    "*.rb diff=ruby\n"
    "*.pl diff=perl\n"
    "*.pm diff=perl\n"
    + "".join(f"*{e} diff=fortran\n" for e in FORTRAN_EXTS)
    + "".join(f"*{e} diff=js\n" for e in JS_EXTS)
    + "".join(f"*{e} diff=cobol\n" for e in COBOL_EXTS)
)
_JS_XFUNCNAME = (
    r"^[ \t]*((export[ \t]+)?(default[ \t]+)?(async[ \t]+)?function[ \t]+[A-Za-z_$][A-Za-z0-9_$]*|"
    r"(const|let|var)[ \t]+[A-Za-z_$][A-Za-z0-9_$]*[ \t]*=|"
    r"(public|private|protected|static|async)[ \t]+[A-Za-z_$][A-Za-z0-9_$]*[ \t]*\()"
)
_COBOL_XFUNCNAME = r"^[ ]{0,7}[A-Za-z0-9][A-Za-z0-9-]*([ \t]+SECTION)?\."

HUNK = re.compile(r"^@@ -\S+ \+\S+ @@ ?(.*)$")
FIX = re.compile(
    r"\b(fix|fixes|fixed|bug|regression|crash|leak|overflow|race|deadlock|uaf|null)\b",
    re.I,
)
FMT = re.compile(
    r"\b(typo|typos|spelling|whitespace|style|checkpatch|indent(ation)?|licen[cs]e|docs?|documentation|comments?|copyright|spdx)\b",
    re.I,
)
FIXES_TRAILER = re.compile(r"^Fixes:\s*([0-9a-fA-F]{8,40})", re.M)
TESTPART = frozenset({"test", "tests", "testing", "__tests__", "spec", "specs", "testdata", "t"})

COMMENT: dict[str, re.Pattern[str]] = {
    "c": re.compile(r"^\s*(/\*|\*(\s|/|$)|//|$)"),
    "go": re.compile(r"^\s*(//|/\*|\*|$)"),
    "python": re.compile(r"^\s*(#|\"\"\"|'''|$)"),
    "rust": re.compile(r"^\s*(//|/\*|\*|$)"),
    "fortran": re.compile(r"^(?:[cC*](?:\s|$)|\s*!|\s*$)"),
    "java": re.compile(r"^\s*(/\*|\*(\s|/|$)|//|$)"),
    "csharp": re.compile(r"^\s*(/\*|\*(\s|/|$)|//|$)"),
    "javascript": re.compile(r"^\s*(/\*|\*(\s|/|$)|//|$)"),
    "php": re.compile(r"^\s*(/\*|\*(\s|/|$)|//|#|$)"),
    "ruby": re.compile(r"^\s*(#|$)"),
    "perl": re.compile(r"^\s*(#|$)"),
    "cobol": re.compile(r"^(?:.{6}[*/]|\s*\*|\s*$)"),
}
_VERSION_TAG_RE = re.compile(r"^(?:v|ver|rel(?:ease)?[-_]?)?\d+(?:\.\d+){0,3}$", re.I)
_MAJOR_TAG_RE = re.compile(r"^(?:v|ver|rel(?:ease)?[-_]?)?\d+(?:\.0){0,2}$", re.I)

VERBS: dict[str, frozenset[str]] = {
    "feature": frozenset(
        {
            "add",
            "introduce",
            "implement",
            "support",
            "enable",
            "allow",
            "new",
            "create",
            "expose",
            "provide",
            "extend",
            "export",
            "register",
            "enhance",
            "initial",
        }
    ),
    "restructure": frozenset(
        {
            "convert",
            "move",
            "rename",
            "split",
            "merge",
            "refactor",
            "simplify",
            "cleanup",
            "clean",
            "consolidate",
            "rework",
            "reorganize",
            "reorganise",
            "unify",
            "replace",
            "switch",
            "use",
            "make",
            "factor",
            "separate",
            "change",
            "remove",
            "drop",
        }
    ),
    "optimization": frozenset(
        {
            "optimize",
            "optimise",
            "speed",
            "improve",
            "reduce",
            "avoid",
            "skip",
            "cache",
            "batch",
            "prefetch",
            "defer",
            "shrink",
            "inline",
            "streamline",
            "limit",
            "tune",
            "increase",
            "decrease",
        }
    ),
    "fix": frozenset(
        {
            "correct",
            "handle",
            "prevent",
            "validate",
            "ensure",
            "protect",
            "harden",
            "restore",
            "sanitize",
            "sanitise",
            "verify",
            "guard",
            "reset",
        }
    ),
}
_KNOWN_VERBS: frozenset[str] = frozenset().union(*VERBS.values())

GROUPS: tuple[str, ...] = ("organic", "sweeps", "fixes", "mechanical")
CAT_GROUP: dict[str, str] = {
    "sweep": "sweeps",
    "revert": "mechanical",
    "tests only": "mechanical",
    "comment or whitespace only": "mechanical",
    "formatting, docs, licence (subject)": "mechanical",
}

DEFAULT_LINK_BASE = "https://github.com/squid-protocol/gitgalaxy/blob/main/docs/wiki"
_NAME_RE = re.compile(r"^[\w.-]+$")
_LINK_BASE_RE = re.compile(r"^https://[^\s\"'<>]+$")


def validate_name(name: str) -> str:
    """Validate `--name` so it is safe in filenames and titles."""
    if not _NAME_RE.fullmatch(name):
        raise ValueError("--name may contain only letters, digits, dot, underscore and hyphen")
    return name


def validate_link_base(url: str) -> str:
    """Validate `--link-base` so only clean HTTPS URLs reach rendered links."""
    cleaned = url.rstrip("/")
    if not _LINK_BASE_RE.fullmatch(cleaned):
        raise ValueError("--link-base must be a valid https:// URL without spaces or HTML characters")
    return cleaned


def _trailing_ident(text: str) -> str | None:
    """Return the trailing C identifier in `text` (ignoring trailing whitespace) in linear time."""
    s = text.rstrip()
    end = len(s)
    j = end
    while j > 0 and (s[j - 1].isalnum() or s[j - 1] == "_"):
        j -= 1
    if j < end and (s[j].isalpha() or s[j] == "_"):
        return s[j:end]
    return None


def ext_to_lang(path: str) -> str | None:
    """Map a file path's extension to its supported evolution language key."""
    idx = path.rfind(".")
    if idx < 0:
        return None
    return _EXT_TO_LANG.get(path[idx:])


def exts_for_lang(lang: str) -> tuple[str, ...]:
    """Return tracked file extensions for `lang` (or all supported languages when `lang == 'all'`)."""
    if lang == "all":
        return tuple(ext for exts in EXTS.values() for ext in exts)
    return EXTS[lang]


def func_name(ctx: str, lang: str) -> str | None:
    """Extract the function name from a git unified-diff hunk header context string."""
    if lang in ("c", "java", "csharp"):
        i = ctx.find("(")
        return _trailing_ident(ctx[:i]) if i > 0 else None
    if lang == "go":
        m = re.match(r"^func\s*(?:\([^)]*\)\s*)?(\w+)", ctx)
    elif lang in ("python", "ruby"):
        m = re.search(r"\bdef\s+(\w+)", ctx)
    elif lang == "fortran":
        m = re.search(r"\b(?:subroutine|function|program|module)\s+(\w+)", ctx, re.I)
    elif lang == "php":
        m = re.search(r"\bfunction\s+&?(\w+)", ctx)
    elif lang == "perl":
        m = re.search(r"\bsub\s+(\w+)", ctx)
    elif lang == "javascript":
        m = re.search(r"\bfunction\s+([A-Za-z_$]\w*)", ctx)
        if not m:
            m = re.search(r"\b(?:const|let|var)\s+([A-Za-z_$]\w*)\s*=", ctx)
        if not m:
            i = ctx.find("(")
            return _trailing_ident(ctx[:i]) if i > 0 else None
    elif lang == "cobol":
        m = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9-]*)(?:\s+SECTION)?\.", ctx, re.I)
    else:
        m = re.search(r"\bfn\s+(\w+)", ctx)
    return m.group(1) if m else None


def is_test(path: str) -> bool:
    """True when a repository-relative path looks like a test file."""
    parts = path.lower().split("/")
    fn = parts[-1]
    return (
        any(p in TESTPART for p in parts[:-1])
        or fn.startswith("test_")
        or fn.endswith(("_test.go", "_test.py", "_test.c", "_test.cc", "_test.cpp", "_test.rs"))
    )


def lemma(w: str) -> str:
    """Map a past-tense, -ing or plural verb to a listed bare verb ('added', 'adds', 'adding' -> 'add')."""
    for cand in (w, w[:-1], w[:-2], w[:-3], w[:-3] + "e", w[:-2] + "e", w[:-1] + "e"):
        if cand in _KNOWN_VERBS:
            return cand
    if len(w) > 3 and w[-1] == w[-2]:  # 'dropped' -> 'drop'
        for cand in (w[:-3], w[:-4]):
            if cand in _KNOWN_VERBS:
                return cand
    return w


def cause_verb(subject: str) -> str:
    """Type of a causing commit from its subject: fix-like first, then first verb (lemmatised); else 'other'."""
    if FIX.search(subject):
        return "fix"
    seg = subject.split(": ")[-1].strip().lower()
    w = lemma(re.split(r"[\s,/(]", seg, maxsplit=1)[0])
    for k, vs in VERBS.items():
        if w in vs:
            return k
    return "other"


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(  # noqa: S603
        ["git", "-c", "core.quotepath=off", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        check=False,
    )
    if res.returncode:
        msg = decode_bytes(res.stderr).strip()[:200]
        raise RuntimeError(f"git {' '.join(args[:2])} failed in {repo}: {msg}")
    return decode_bytes(res.stdout)


def detect_lang(repo: Path) -> str:
    """Pick the dominant supported language from tracked files in REPO (falls back to 'c')."""
    try:
        tracked = _git(repo, "ls-files").splitlines()
    except RuntimeError:
        return "c"
    counts: collections.Counter[str] = collections.Counter()
    for path in tracked:
        for lang, exts in EXTS.items():
            if path.endswith(exts):
                counts[lang] += 1
                break
    return counts.most_common(1)[0][0] if counts else "c"


def _parse_commit_block(raw_blk: bytes) -> tuple[str, dict[str, Any]] | None:
    """Parse one streamed `git log` record without retaining the full commit body."""
    head_b, sep, rest_b = raw_blk.partition(b"\x1e")
    if not sep:
        return None
    parts = head_b.split(b"\x1f", 4)
    if len(parts) < 5:
        return None
    sha = decode_bytes(parts[0]).strip()
    if not sha:
        return None
    ct = int(decode_bytes(parts[1]).strip())
    author = decode_bytes(parts[2]).strip().lower()
    subject = decode_bytes(parts[3]).strip()
    body = decode_bytes(parts[4])
    body_lower = body.lower()
    fixes_refs = tuple(m.group(1).lower() for m in FIXES_TRAILER.finditer(body))
    cc_stable = "cc: stable" in body_lower or "cc: <stable" in body_lower
    reported_by = "reported-by:" in body_lower
    rest = decode_bytes(rest_b)
    files = [f for f in rest.split("\n") if f.strip()]
    return sha, {
        "ct": ct,
        "author": author,
        "subject": subject,
        "fixes_refs": fixes_refs,
        "cc_stable": cc_stable,
        "reported_by": reported_by,
        "any_test": any(is_test(f) for f in files),
        "all_test": bool(files) and all(is_test(f) for f in files),
    }


def load_commits(repo: Path) -> dict[str, dict[str, Any]]:
    """Stream non-merge commits from git history without holding every commit body in memory."""
    # Verify HEAD exists first so an empty repository fails clearly.
    _git(repo, "rev-parse", "--verify", "HEAD")
    cmd = [
        "git",
        "-c",
        "core.quotepath=off",
        "-C",
        str(repo),
        "log",
        "--no-merges",
        "--name-only",
        "--format=%x1d%H%x1f%ct%x1f%ae%x1f%s%x1f%B%x1e",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # noqa: S603
    commits: dict[str, dict[str, Any]] = {}
    buf = b""
    assert proc.stdout is not None  # noqa: S101
    try:
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            buf += chunk
            blocks = buf.split(b"\x1d")
            buf = blocks[-1]
            for blk in blocks[:-1]:
                if not blk:
                    continue
                parsed = _parse_commit_block(blk)
                if parsed is not None:
                    commits[parsed[0]] = parsed[1]
        if buf:
            parsed = _parse_commit_block(buf)
            if parsed is not None:
                commits[parsed[0]] = parsed[1]
    finally:
        proc.stdout.close()
        stderr_bytes = proc.stderr.read() if proc.stderr is not None else b""
        if proc.stderr is not None:
            proc.stderr.close()
        proc.wait()
    if proc.returncode:
        msg = decode_bytes(stderr_bytes).strip()[:200]
        raise RuntimeError(f"git log failed in {repo}: {msg}")
    return commits


def _clean_diff_path(raw: str) -> str:
    p = raw.rstrip("\r\n").split("\t")[0]
    if p.startswith('"') and p.endswith('"'):
        p = p[1:-1]
    return p


def load_releases(repo: Path, min_ct: int, max_ct: int, max_tags: int = 16) -> list[dict[str, str]]:
    """Read git tags within `[min_ct, max_ct]` for timeline markers, capped to at most `max_tags`."""
    try:
        raw = _git(repo, "tag", "-l", "--sort=creatordate", "--format=%(refname:short)\t%(creatordate:unix)")
    except RuntimeError:
        return []
    all_tags: list[tuple[int, str]] = []
    for line in raw.splitlines():
        tag, sep, ts_s = line.partition("\t")
        if not sep or not tag or not ts_s.strip().isdigit():
            continue
        ts = int(ts_s.strip())
        if min_ct <= ts <= max_ct:
            all_tags.append((ts, tag))
    if not all_tags:
        return []
    ver_tags = [(ts, t) for ts, t in all_tags if _VERSION_TAG_RE.fullmatch(t)]
    chosen = ver_tags if ver_tags else all_tags
    if len(chosen) > max_tags:
        majors = [(ts, t) for ts, t in chosen if _MAJOR_TAG_RE.fullmatch(t)]
        if 2 <= len(majors) <= max_tags:
            chosen = majors
        else:
            step = max(1, len(chosen) // max_tags)
            chosen = chosen[::step][:max_tags]
    return [
        {
            "tag": redact_loose(tag),
            "date": datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d"),
            "quarter": qlabel(ts),
        }
        for ts, tag in chosen
    ]


def diff_pass(repo: Path, lang: str, cache_dir: Path, name: str) -> dict[str, dict[str, Any]]:
    """Stream one `git log -p -U0` pass over code paths; cached as gzip JSON with atomic writes.

    The cache key covers HEAD, language, parser version and rule tables so a stale cache is never reused.
    """
    head = _git(repo, "rev-parse", "HEAD").strip()
    exts = exts_for_lang(lang)
    comment_patterns = [COMMENT[k].pattern for k in sorted(COMMENT)] if lang == "all" else [COMMENT[lang].pattern]
    key_payload = json.dumps(
        [head, lang, PARSER_VERSION, list(exts), comment_patterns, HUNK.pattern],
        separators=(",", ":"),
    ).encode("utf-8")
    key = hashlib.sha256(key_payload).hexdigest()[:16]
    cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache_file = cache_dir / f"diff_{name}_{key}.json.gz"
    if cache_file.exists():
        try:
            with gzip.open(cache_file, "rt", encoding="utf-8") as fh:
                cached = json.load(fh)
            return {s: {**d, "funcs": [tuple(f) for f in d["funcs"]]} for s, d in cached.items()}
        except (OSError, ValueError):
            pass

    pathspec = ["--", *(f"*{e}" for e in exts)]
    attrs = cache_dir / "diff_attributes"
    attrs_tmp = cache_dir / f"diff_attributes.{os.getpid()}.tmp"
    attrs_tmp.write_text(ATTRIBUTES, encoding="utf-8")
    os.replace(attrs_tmp, attrs)

    cmd = [
        "git",
        "-c",
        "core.quotepath=off",
        "-c",
        f"core.attributesFile={attrs}",
        "-c",
        f"diff.js.xfuncname={_JS_XFUNCNAME}",
        "-c",
        f"diff.cobol.xfuncname={_COBOL_XFUNCNAME}",
        "-C",
        str(repo),
        "log",
        "--no-merges",
        "-p",
        "-U0",
        "--no-color",
        "-M",
        "--format=\x1dC %H",
        *pathspec,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # noqa: S603
    data: dict[str, dict[str, Any]] = {}
    sha: str | None = None
    cur: str | None = None
    cur_lang: str | None = None
    old: str | None = None
    new: str | None = None
    in_header = False

    assert proc.stdout is not None  # noqa: S101
    try:
        for raw_line in proc.stdout:
            line = decode_bytes(raw_line)
            if line.startswith("\x1dC "):
                sha, cur, cur_lang, in_header = line[3:].strip(), None, None, False
                data[sha] = {"funcs": set(), "add": 0, "rem": 0, "nc": 0, "files": set()}
            elif sha is None:
                continue
            elif line.startswith("diff --git "):
                cur, cur_lang, old, new, in_header = None, None, None, None, True
            elif in_header and line.startswith("--- "):
                old = _clean_diff_path(line[4:])
                old = old[2:] if old.startswith("a/") else old
            elif in_header and line.startswith("+++ "):
                new = _clean_diff_path(line[4:])
                new = new[2:] if new.startswith("b/") else new
            elif line.startswith("@@"):
                if in_header:
                    in_header = False
                    path = new if new and new != "/dev/null" else old
                    cur = path if path and path.endswith(exts) else None
                    cur_lang = (ext_to_lang(cur) if lang == "all" else lang) if cur else None
                    if cur:
                        data[sha]["files"].add(cur)
                if cur and cur_lang:
                    m = HUNK.match(line.rstrip("\r\n"))
                    n = func_name(m.group(1), cur_lang) if m else None
                    if n:
                        data[sha]["funcs"].add((cur, n))
            elif cur and cur_lang and not in_header and line[:1] in "+-":
                d = data[sha]
                if line[0] == "+":
                    d["add"] += 1
                else:
                    d["rem"] += 1
                if not COMMENT[cur_lang].match(line[1:]):
                    d["nc"] += 1
    finally:
        proc.stdout.close()
        stderr_bytes = proc.stderr.read() if proc.stderr is not None else b""
        if proc.stderr is not None:
            proc.stderr.close()
        proc.wait()

    if proc.returncode:
        msg = decode_bytes(stderr_bytes).strip()[:200]
        raise RuntimeError(f"git log -p failed in {repo}: {msg}")

    for d in data.values():
        d["funcs"] = sorted(d["funcs"])
        d["files"] = sorted(d["files"])

    tmp = cache_file.with_suffix(f".{os.getpid()}.tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, cache_file)
    return data


def resolve_pairs(commits: dict[str, dict[str, Any]]) -> list[tuple[str, str]]:
    """Match commits carrying `Fixes: <hash>` trailers to their unique earlier cause commit."""
    by8: dict[str, list[str]] = collections.defaultdict(list)
    for s in commits:
        by8[s[:8]].append(s)
    pairs: list[tuple[str, str]] = []
    for s, c in commits.items():
        for h in c["fixes_refs"]:
            cand = [x for x in by8.get(h[:8], ()) if x.startswith(h)]
            if len(cand) == 1 and cand[0] != s and commits[cand[0]]["ct"] <= c["ct"]:
                pairs.append((s, cand[0]))
    return list(dict.fromkeys(pairs))


def qlabel(ts: int) -> str:
    d = datetime.fromtimestamp(ts, UTC)
    return f"{d.year} Q{(d.month - 1) // 3 + 1}"


def _mean_bool(vals: list[bool]) -> float:
    return sum(1 for v in vals if v) / len(vals) if vals else 0.0


def git_self_check(out: dict[str, Any], repo: Path) -> list[dict[str, Any]]:
    """Validate the git-only report against git and internal accounting invariants."""
    rows: list[dict[str, Any]] = []
    rev_out = _git(repo, "rev-list", "--no-merges", "HEAD")
    n_git = sum(1 for x in rev_out.splitlines() if x)
    rows.append(
        {
            "id": "commits",
            "what": "Commit count matches git",
            "value": f"{out['commits']:,} vs {n_git:,}",
            "status": "ok" if out["commits"] == n_git else "fail",
            "detail": "The report's commits are the non-merge commits reachable from HEAD.",
        }
    )
    tot = sum(v["edits"] for v in out["categories"].values())
    rows.append(
        {
            "id": "reconcile",
            "what": "Every function edit is in exactly one category",
            "value": f"{tot:,} of {out['function_edits']:,}",
            "status": "ok" if tot == out["function_edits"] else "fail",
            "detail": "The categories partition the function edits; a mismatch means a classification gap.",
        }
    )
    s = sum(out["composition_edits"].values())
    expected_ok = (out["function_edits"] == 0 and s == 0.0) or abs(s - 1.0) < 0.002
    rows.append(
        {
            "id": "shares",
            "what": "Work-mix shares add up",
            "value": f"{s * 100:.1f}%",
            "status": "ok" if expected_ok else "fail",
            "detail": "Organic, sweeps, fixes and mechanical.",
        }
    )
    pairs_all = out.get("pairs_all", 0)
    rows.append(
        {
            "id": "pairs",
            "what": "Fixes matched to a cause",
            "value": f"{pairs_all:,} pairs",
            "status": "ok" if pairs_all >= 100 else ("warn" if pairs_all >= 30 else "fail"),
            "detail": "Repair timing needs at least 30 pairs (the report hides it below that); 100 or more give stable figures.",
        }
    )
    return rows


def _build_git_core(
    repo: Path,
    name: str,
    lang: str,
    cache_dir: Path,
    link_base: str = DEFAULT_LINK_BASE,
    *,
    blame_n: int = 0,
    blame_timeout: float = 120.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute the git-only evolution report dictionary and internal lookup structures for REPO."""
    validate_name(name)
    link_base = validate_link_base(link_base)
    if lang != "all" and lang not in EXTS:
        raise ValueError(f"unsupported language {lang!r}; choose 'all' or from {', '.join(EXTS)}")

    commits = load_commits(repo)
    if not commits:
        raise RuntimeError(f"no commits found in {repo}")

    raw_diff = diff_pass(repo, lang, cache_dir, name)
    empty_entry: dict[str, Any] = {"funcs": [], "add": 0, "rem": 0, "nc": 0, "files": []}
    diff: dict[str, dict[str, Any]] = collections.defaultdict(lambda: empty_entry, raw_diff)

    nf = {s: len(diff[s]["funcs"]) for s in commits}
    named = resolve_pairs(commits)
    trailer_fix = {s for s, c in commits.items() if c["fixes_refs"]}
    pairs = list(named)
    unnamed = [
        s
        for s, c in commits.items()
        if 1 <= nf[s] <= 60
        and not c["subject"].lower().startswith("revert")
        and s not in trailer_fix
        and FIX.search(c["subject"])
    ]
    blame_info: dict[str, Any] | None = None
    blamed: dict[str, str] = {}
    sampled_set: set[str] = set()
    if blame_n > 0:
        bp, sampled_set, blame_info = evolution_extras.blame_sample(
            repo,
            exts_for_lang(lang),
            unnamed,
            commits,
            blame_n,
            timeout_seconds=blame_timeout,
        )
        blamed = dict(bp)
        pairs = list(dict.fromkeys([*pairs, *bp]))
    cited = {i for _, i in pairs}

    cat: dict[str, str] = {}
    for s, c in commits.items():
        d = diff[s]
        n = nf[s]
        subj = c["subject"]
        if n == 0:
            cat[s] = "none"
        elif n > 60:
            cat[s] = "sweep"
        elif subj.lower().startswith("revert"):
            cat[s] = "revert"
        elif s in trailer_fix:
            cat[s] = "fix, named cause"
        elif FMT.search(subj):
            cat[s] = "formatting, docs, licence (subject)"
        elif FIX.search(subj):
            if s in blamed:
                cat[s] = "fix, cause by blame"
            elif s in sampled_set:
                cat[s] = "fix, no cause found"
            else:
                cat[s] = "fix, cause not searched"
        elif c["all_test"]:
            cat[s] = "tests only"
        elif d["nc"] == 0 and (d["add"] + d["rem"]) > 0:
            cat[s] = "comment or whitespace only"
        elif d["add"] >= 3 * max(d["rem"], 1):
            cat[s] = "adds code"
        elif d["rem"] >= 3 * max(d["add"], 1):
            cat[s] = "removes code"
        else:
            cat[s] = "modifies"

    grp: dict[str, str | None] = {
        s: CAT_GROUP.get(k, "fixes" if k.startswith("fix") else ("organic" if k != "none" else None))
        for s, k in cat.items()
    }
    total_edits = sum(nf.values())
    n_commits = len(commits)
    commits_with_functions = sum(1 for s in commits if nf[s] > 0)

    min_ct = min(c["ct"] for c in commits.values())
    max_ct = max(c["ct"] for c in commits.values())
    out: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "name": name,
        "lang": lang,
        "generated": datetime.now(UTC).strftime("%Y-%m-%d"),
        "mode": "git-only",
        "span": [qlabel(min_ct), qlabel(max_ct)],
        "commits": n_commits,
        "commits_with_functions": commits_with_functions,
        "function_edits": total_edits,
        "releases": load_releases(repo, min_ct, max_ct),
    }

    comp_e: collections.Counter[str] = collections.Counter()
    comp_c: collections.Counter[str] = collections.Counter()
    for s, g in grp.items():
        if g:
            comp_e[g] += nf[s]
            comp_c[g] += 1
    out["composition_edits"] = {g: comp_e[g] / max(total_edits, 1) for g in GROUPS}
    out["composition_commits"] = {g: comp_c[g] / max(sum(comp_c.values()), 1) for g in GROUPS}
    out["categories"] = {
        k: {
            "commits": sum(1 for v in cat.values() if v == k),
            "edits": sum(nf[s] for s, v in cat.items() if v == k),
        }
        for k in sorted(set(cat.values()))
    }

    out["label_quality"] = {
        "fixes_trailer_share_of_function_commits": sum(1 for s in trailer_fix if nf[s] > 0)
        / max(commits_with_functions, 1),
        "fixes_trailer_share_of_all": len(trailer_fix) / max(n_commits, 1),
        "cc_stable_share": _mean_bool([c["cc_stable"] for c in commits.values()]),
        "reported_by_share": _mean_bool([c["reported_by"] for c in commits.values()]),
        "named_pairs": len(named),
        "unnamed_fix_like": len(unnamed),
        "blame": blame_info,
        "fix_like_subject_share": _mean_bool([bool(FIX.search(c["subject"])) for c in commits.values()]),
    }

    citing = collections.Counter(i for _, i in pairs)
    sw = sorted(((nf[s], s) for s, k in cat.items() if k == "sweep"), reverse=True)[:12]
    out["largest_sweeps"] = [
        {
            "date": datetime.fromtimestamp(commits[s]["ct"], UTC).strftime("%Y-%m-%d"),
            "functions": n,
            "subject": redact_loose(commits[s]["subject"])[:96],
            "cited_as_cause": s in cited,
            "fixes_citing": int(citing.get(s, 0)),
        }
        for n, s in sw
    ]
    out["sweep_count"] = sum(1 for v in cat.values() if v == "sweep")

    pm = [(f, i) for f, i in pairs if nf[f] > 0 and nf[i] > 0]
    lags = [(commits[f]["ct"] - commits[i]["ct"]) / 86400.0 for f, i in pm]
    bins = (
        (0.0, 7.0, "under a week"),
        (7.0, 30.0, "1-4 weeks"),
        (30.0, 90.0, "1-3 months"),
        (90.0, 180.0, "3-6 months"),
        (180.0, 365.0, "6-12 months"),
        (365.0, 730.0, "1-2 years"),
        (730.0, 1e9, "over 2 years"),
    )
    out["lag_hist"] = [{"bin": lab, "pairs": sum(1 for x in lags if a <= x < b)} for a, b, lab in bins]
    out["lag_median_days"] = float(statistics.median(lags)) if lags else None
    out["pairs"] = len(pm)
    out["pairs_all"] = len(pairs)
    out["pairs_dropped_no_function_share"] = (1.0 - (len(pm) / len(pairs))) if pairs else None

    same_fn_flags = [
        bool(set(diff[f]["funcs"]) & set(diff[i]["funcs"])) for f, i in pm if diff[f]["funcs"] and diff[i]["funcs"]
    ]
    out["same_function_overall"] = _mean_bool(same_fn_flags) if same_fn_flags else None

    ct_rows: dict[str, list[tuple[bool | None, float]]] = collections.defaultdict(list)
    for (f, i), lg in zip(pm, lags, strict=True):
        ff, fi = set(diff[f]["funcs"]), set(diff[i]["funcs"])
        ct_rows[cause_verb(commits[i]["subject"])].append((bool(ff & fi) if ff and fi else None, lg))
    out["cause_types"] = [
        {
            "cause": k,
            "pairs": len(v),
            "same_function": (
                _mean_bool([x[0] for x in v if x[0] is not None]) if any(x[0] is not None for x in v) else None
            ),
            "median_lag": float(statistics.median([x[1] for x in v])),
        }
        for k, v in sorted(ct_rows.items(), key=lambda kv: -len(kv[1]))
    ]

    stab = [lg for (f, _), lg in zip(pm, lags, strict=True) if commits[f]["cc_stable"]]
    non = [lg for (f, _), lg in zip(pm, lags, strict=True) if not commits[f]["cc_stable"]]
    out["stable_lag"] = {
        "with": float(statistics.median(stab)) if len(stab) >= 30 else None,
        "without": float(statistics.median(non)) if len(non) >= 30 else None,
        "n_with": len(stab),
    }

    fc: collections.Counter[tuple[str, str]] = collections.Counter()
    for s, k in cat.items():
        if k.startswith("fix"):
            for fn_path, fn_name in diff[s]["funcs"]:
                fc[(str(fn_path), str(fn_name))] += 1
    tot_fix_edits = sum(fc.values())
    fn_counts = collections.Counter(fc.values())
    out["repeat_spots"] = {
        "fix_edits": tot_fix_edits,
        "functions_fixed": len(fc),
        "share_in_fixed_2plus": sum(v for v in fc.values() if v >= 2) / tot_fix_edits if tot_fix_edits else None,
        "share_in_fixed_5plus": sum(v for v in fc.values() if v >= 5) / tot_fix_edits if tot_fix_edits else None,
        "functions_fixed_2plus_share": (sum(v for k, v in fn_counts.items() if k >= 2) / len(fc)) if fc else None,
    }
    out["most_fixed"] = [{"function": k[1], "file": k[0], "fixes": v} for k, v in fc.most_common(10)]

    end = max(c["ct"] for c in commits.values())
    rows = [
        (nf[s], s in cited)
        for s, k in cat.items()
        if k in ("adds code", "removes code", "modifies") and commits[s]["ct"] <= end - 3 * 365 * 86400
    ]
    bands = ((1, 1, "1 function"), (2, 3, "2-3"), (4, 10, "4-10"), (11, 30, "11-30"), (31, 60, "31-60"))
    out["size_bands"] = []
    for a, b, lab in bands:
        in_band = [c for n, c in rows if a <= n <= b]
        out["size_bands"].append(
            {
                "band": lab,
                "commits": len(in_band),
                "later_repaired": _mean_bool(in_band) if in_band else None,
            }
        )

    out["fix_definition"] = {
        "trailer_fixes": len(trailer_fix),
        "subject_only_fixes": len(unnamed),
        "trailer_habit": len(trailer_fix) >= 0.02 * n_commits,
    }
    out["blame_complete"] = (
        (blame_n == 0 and len(unnamed) == 0)
        or bool(blame_info and blame_info["coverage"] >= 0.999)
        or (blame_n == 0 and len(named) > 0.5 * max(len(unnamed) + len(trailer_fix), 1))
    )
    out["size_bands_basis"] = "named" if blame_n == 0 else "named + blame sample (understates)"

    qs: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()
    for s, c in sorted(commits.items(), key=lambda kv: kv[1]["ct"]):
        q = qs.setdefault(
            qlabel(c["ct"]),
            {
                "commits": 0,
                "edits": collections.Counter(),
                "authors": collections.Counter(),
                "fix_commits": 0,
                "fix_with_test": 0,
            },
        )
        q["commits"] += 1
        q["authors"][c["author"]] += 1
        g = grp[s]
        if g:
            q["edits"][g] += nf[s]
        if cat[s].startswith("fix"):
            q["fix_commits"] += 1
            if c["any_test"]:
                q["fix_with_test"] += 1

    cur_q = qlabel(int(datetime.now(UTC).timestamp()))
    out["git_quarters"] = [
        {
            "label": k,
            "commits": v["commits"],
            **{f"edits_{g}": v["edits"][g] for g in GROUPS},
            "authors": len(v["authors"]),
            "top_author_share": max(v["authors"].values()) / v["commits"],
            "fix_commits": v["fix_commits"],
            "fix_with_test": v["fix_with_test"],
            "partial": k == cur_q,
        }
        for k, v in qs.items()
    ]

    out["self_check"] = {"rows": git_self_check(out, repo), "rating": None, "standing": None}
    out["link_base"] = link_base
    internal = {"cat": cat, "nf": nf, "commits": commits, "diff": diff, "pairs": pairs, "cited": cited}
    return out, internal


def build_git_report(
    repo: Path,
    name: str,
    lang: str,
    cache_dir: Path,
    link_base: str = DEFAULT_LINK_BASE,
) -> dict[str, Any]:
    """Compute the git-only evolution report dictionary for REPO."""
    out, _ = _build_git_core(repo, name, lang, cache_dir, link_base=link_base)
    return out


def build_report(
    repo: Path,
    name: str,
    lang: str,
    cache_dir: Path,
    *,
    link_base: str = DEFAULT_LINK_BASE,
    db: Path | None = None,
    snapshots: str | None = None,
    validate: bool = True,
    blame_n: int = 0,
    blame_timeout: float = 120.0,
    compute_radius: bool = False,
    gif: Path | None = None,
) -> dict[str, Any]:
    """Compute the full evolution report (git-only, or enriched with `--db` / `--snapshots` / optional extras)."""
    out, internal = _build_git_core(
        repo,
        name,
        lang,
        cache_dir,
        link_base=link_base,
        blame_n=blame_n,
        blame_timeout=blame_timeout,
    )
    db_path = db
    if snapshots:
        db_path = evolution_scans.build_snapshots(repo, snapshots, cache_dir, name)
    if db_path is not None:
        snaps = evolution_scans.load_snapshots(db_path, repo)
        out = evolution_scans.scan_series(out, snaps, internal, repo)
        last_snap = snaps[-1]
        if compute_radius:
            out["radius"] = evolution_extras.repair_radius(
                internal["pairs"],
                internal["diff"],
                {sha: c["ct"] for sha, c in internal["commits"].items()},
                [(evolution_scans.scan_time(snap, repo), snap["db"]) for snap in snaps],
            )
            if out["radius"] is None:
                out["radius_note"] = (
                    "Not enough matched fix/cause pairs with call-graph coverage to compute repair radius."
                )
        scan_rows, base = evolution_self_check.scan_checks(
            repo,
            last_snap["commit"],
            last_snap["db"],
            lang,
            validate=validate,
        )
        all_rows = [*out["self_check"]["rows"], *scan_rows]
        out["self_check"] = {
            "rows": all_rows,
            "rating": evolution_self_check.rating(all_rows, lang) if validate else None,
            "standing": evolution_self_check.STANDING.get(lang),
        }
        if base is not None:
            out["baseline_check"] = base
    elif compute_radius:
        out["radius"] = None
        out["radius_note"] = "Repair radius requires --db or --snapshots (needs the call graph)."

    if gif is not None:
        uri, nbytes, note = evolution_extras.load_gif(gif)
        if uri is not None:
            out["gif_data_uri"] = uri
            out["gif_bytes"] = nbytes
        if note is not None:
            out["gif_note"] = note

    out["facts"] = evolution_facts.build_facts(out, internal)
    return out


def render_html(data: dict[str, Any]) -> str:
    """Render the self-contained offline HTML evolution report."""
    tpl_path = Path(__file__).resolve().parent / "evolution_template.html"
    tpl = tpl_path.read_text(encoding="utf-8")
    safe_title = html.escape(f"Evolution of {data['name']}", quote=True)
    payload = (
        json.dumps(data, separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    # Replace title first so hostile text inside DATA can never alter __TITLE__.
    return tpl.replace("__TITLE__", safe_title).replace("__DATA__", payload)


def write_outputs(data: dict[str, Any], out_dir: Path) -> tuple[Path, Path, Path | None]:
    """Atomically write `<name>_evolution.json`, `<name>_evolution.html`, and `<name>_facts.json`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    name = validate_name(data["name"])
    json_path = out_dir / f"{name}_evolution.json"
    html_path = out_dir / f"{name}_evolution.html"

    json_tmp = json_path.with_suffix(f".{os.getpid()}.tmp")
    json_data = {k: v for k, v in data.items() if k != "gif_data_uri"}
    json_tmp.write_text(json.dumps(json_data, indent=1) + "\n", encoding="utf-8")
    os.replace(json_tmp, json_path)

    html_tmp = html_path.with_suffix(f".{os.getpid()}.tmp")
    html_tmp.write_text(render_html(data), encoding="utf-8")
    os.replace(html_tmp, html_path)

    facts_path: Path | None = None
    if "facts" in data and data["facts"] is not None:
        facts_path = out_dir / f"{name}_facts.json"
        facts_tmp = facts_path.with_suffix(f".{os.getpid()}.tmp")
        facts_tmp.write_text(json.dumps(data["facts"], indent=1) + "\n", encoding="utf-8")
        os.replace(facts_tmp, facts_path)
    return json_path, html_path, facts_path


def _default_name(repo: Path) -> str:
    raw = repo.resolve().name
    cleaned = re.sub(r"[^\w.-]+", "_", raw).strip("._") or "repo"
    return cleaned


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("repo", type=Path, help="path to a git repository (read-only)")
    p.add_argument(
        "--name",
        help="display and output-file name (letters, digits, dot, underscore, hyphen; default: directory name)",
    )
    p.add_argument(
        "--lang",
        default="auto",
        choices=("auto", "all", *EXTS.keys()),
        help="primary code language to track, 'all' for multi-language, or 'auto' (default: auto-detect dominant language)",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=Path("."),
        help="directory to write <name>_evolution.html and <name>_evolution.json (default: current directory)",
    )
    p.add_argument(
        "--cache",
        type=Path,
        help="directory for caching the streaming git diff pass (default: system temp cache)",
    )
    p.add_argument(
        "--db",
        type=Path,
        help="path to a finished scan SQLite DB or multi-snapshot snapshots.json manifest (adds growth, lifetimes, hubs, types, comments)",
    )
    p.add_argument(
        "--snapshots",
        metavar="INTERVAL",
        help="build multi-snapshot scans spaced by INTERVAL (e.g. 3m, 6m, 90d) into --cache, then report",
    )
    p.add_argument(
        "--no-validate",
        action="store_true",
        help="skip the scan self-check against an independent tree-sitter parse",
    )
    p.add_argument(
        "--blame",
        type=int,
        default=0,
        metavar="N",
        help=(
            "optional: sample up to N unnamed fix-like commits with parallel `git blame -w -M` to find causes "
            "(adds cause links when a project omits Fixes: trailers; cost: seconds to minutes, zero extra dependencies)"
        ),
    )
    p.add_argument(
        "--blame-timeout",
        type=float,
        default=120.0,
        metavar="SECONDS",
        help="time budget in seconds for --blame sampling (default: 120)",
    )
    p.add_argument(
        "--radius",
        action="store_true",
        help=(
            "optional (requires --db or --snapshots): compute 1-hop/2-hop/caller/callee repair radius with 95%% "
            "bootstrap CIs against same-file similar-sized functions, "
            "at the scan nearest each cause, so give several scans (cost: about a second per scan, zero extra dependencies)"
        ),
    )
    p.add_argument(
        "--gif",
        type=Path,
        metavar="FILE",
        help=(
            "optional: embed a call-graph GIF (e.g. from historical-call-graph-gif) in Growth if <= 9 MB; "
            "fails soft with a warning if missing or too large (cost: up to 9 MB added to HTML, zero extra dependencies)"
        ),
    )
    p.add_argument(
        "--link-base",
        default=DEFAULT_LINK_BASE,
        help=f"HTTPS base URL for section wiki links (default: {DEFAULT_LINK_BASE})",
    )


def run(args: argparse.Namespace) -> int:
    repo: Path = args.repo
    if not repo.exists():
        print(f"gitgalaxy evolution: no such path: {repo}", file=sys.stderr)
        return 2
    if args.db is not None and args.snapshots:
        print("gitgalaxy evolution: pass either --db or --snapshots, not both", file=sys.stderr)
        return 2
    name = args.name if args.name is not None else _default_name(repo)
    try:
        validate_name(name)
        link_base = validate_link_base(args.link_base)
    except ValueError as exc:
        print(f"gitgalaxy evolution: {exc}", file=sys.stderr)
        return 2

    lang = detect_lang(repo) if args.lang == "auto" else args.lang
    cache_dir = args.cache if args.cache is not None else Path(tempfile.gettempdir()) / "gitgalaxy-evolution-cache"

    try:
        data = build_report(
            repo,
            name,
            lang,
            cache_dir,
            link_base=link_base,
            db=args.db,
            snapshots=args.snapshots,
            validate=not args.no_validate,
            blame_n=args.blame,
            blame_timeout=args.blame_timeout,
            compute_radius=args.radius,
            gif=args.gif,
        )
        json_path, html_path, facts_path = write_outputs(data, args.out)
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"gitgalaxy evolution: {exc}", file=sys.stderr)
        return 2

    c = data["composition_edits"]
    lag_str = f"{round(data['lag_median_days'])} d" if data["lag_median_days"] is not None else "n/a"
    print(
        f"{name}: {data['commits']:,} commits, {data['function_edits']:,} function edits, mode {data['mode']}; "
        + "edits: "
        + ", ".join(f"{g} {100 * c[g]:.1f}%" for g in GROUPS)
        + f"; named pairs {data['pairs']:,}; median lag {lag_str}"
    )
    print(f"wrote {html_path}, {json_path}" + (f", and {facts_path}" if facts_path else ""))
    return 0
