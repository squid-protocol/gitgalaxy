#!/usr/bin/env python3
"""Static ReDoS analysis of the regex patterns a change adds or edits under gitgalaxy/ (#3641 step 6).

The scaling sweeps time patterns on attack strings somebody thought of. This asks `recheck` (MIT, a pinned dependency
in ci/recheck/, nothing vendored) for the worst-case complexity of each *changed* pattern instead.

    npm ci --ignore-scripts --prefix ci/recheck
    python tests/tools/redos_recheck.py --base origin/main     # the patterns this branch changed
    python tests/tools/redos_recheck.py --all                  # every current pattern, report only (calibration)

Patterns are collected at the merge-base and in the working tree: every compiled (or lazy) pattern held by the
language_standards package and by changed modules, string values directly under a `rules` dict, and literal patterns of
`re.<function>(...)` calls in changed files. Changed means the (source, flags) pair is new, so a moved or identical
pattern is not analysed again. Patterns built at run time inside a function body outside those places are not seen.

recheck reads ECMAScript, so each pattern is re-written from Python's own parse tree. `\\w` `\\d` `\\s` `\\b` become the
ASCII versions. Possessive and atomic groups become greedy, and a conditional group `(?(1)yes|no)` becomes either branch
(both match more than Python does, so the verdict is advisory). ECMAScript has no scoped flags, so `(?i:...)` and
`(?-i:...)` are written as `[aA]` classes, `(?m:...)` as lookarounds and `(?s:...)` as the matching `.`; `(?a:...)` needs
nothing. A case-blind backreference in such a pattern cannot be written and is listed as not analysed. A verdict from
recheck's fuzz checker (lookarounds, backreferences, large counts) is an estimate, so it fails only when Python's `re` is
slow on its attack string.

A change FAILS only on an exact verdict that is exponential, or polynomial of degree 3 or more, and worse than the
pattern it replaced. recheck counts the unanchored search itself, so one unbounded repeat found anywhere in a string is
already degree 2: that, unknown, advisory, not analysed and over budget are printed by name and never fail.
Exit codes: 0 pass, 1 a failing pattern, 2 the analyser is missing or failed its canary (it can never pass silently).
"""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import os
import pkgutil
import re
import subprocess
import sys
import tarfile
import tempfile
import types
from collections import Counter
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "gitgalaxy"
REGISTRY = "gitgalaxy.standards.language_standards"
RECHECK_DIR = REPO_ROOT / "ci" / "recheck"
FLAG_MASK = int(re.I | re.M | re.S | re.X)
SEARCH_FLAG_ARG = {
    "compile": 1,
    "search": 2,
    "match": 2,
    "fullmatch": 2,
    "findall": 2,
    "finditer": 2,
    "split": 3,
    "sub": 4,
    "subn": 4,
}
PER_PATTERN_MS = 10_000
BUDGET_S = 600
CONFIRM_SLOW_S, CONFIRM_TIMEOUT_S = 0.5, 10
FAIL_RANK = 3  # polynomial degree; exponential ranks above any degree
EXPONENTIAL = 1000
CANARY = ({"source": "^(a+)+$", "flags": ""}, {"source": "^abc$", "flags": ""})


class Unsupported(Exception):
    """A Python construct that has no ECMAScript spelling."""


class AnalyserError(Exception):
    """recheck is missing, crashed, or answered the canary wrongly."""


# ---------------------------------------------------------------- collection (runs in a subprocess per tree)


def _pair(source: str | bytes, flags: int) -> tuple[str, int, bool] | None:
    """(source, effective flags, is_bytes), inline flags included; None when Python cannot parse it."""
    try:
        state = re._parser.parse(source, flags).state  # type: ignore[attr-defined]
    except Exception:
        return None
    raw = isinstance(source, bytes)
    return (source.decode("latin-1") if isinstance(source, bytes) else source, int(state.flags) & FLAG_MASK, raw)


def walk_patterns(value, key: str, out: dict, stack: set, in_rules: bool = False) -> None:
    """Record every pattern reachable from `value` through containers, and the strings directly under `rules`."""
    source = getattr(value, "pattern", None)
    if isinstance(value, re.Pattern) or (type(value).__name__ == "LazyPattern" and isinstance(source, (str, bytes))):
        flags = value.flags if isinstance(value, re.Pattern) else getattr(value, "_flags", 0)
        if isinstance(source, str):
            flags &= ~re.UNICODE
        found = _pair(source, flags)
        if found:
            out[key] = found
        return
    if isinstance(value, str):
        found = _pair(value, 0) if in_rules else None
        if found:
            out[key] = found
        return
    if not isinstance(value, (dict, list, tuple, set, frozenset)) or id(value) in stack:
        return
    stack.add(id(value))
    if isinstance(value, dict):
        under_rules = key.rsplit(".", 1)[-1].rsplit(":", 1)[-1] == "rules"
        for k, v in value.items():
            walk_patterns(v, f"{key}.{k}", out, stack, under_rules)
    else:
        unordered = isinstance(value, (set, frozenset))
        for i, v in enumerate(value):
            walk_patterns(v, f"{key}[{'*' + repr(v) if unordered else i}]", out, stack)
    stack.discard(id(value))


def module_patterns(module: types.ModuleType, out: dict) -> None:
    for name, value in list(vars(module).items()):
        if name.startswith("__"):
            continue
        if isinstance(value, type) and value.__module__ == module.__name__:
            for attr, member in list(vars(value).items()):
                if not attr.startswith("__"):
                    walk_patterns(member, f"{module.__name__}:{name}.{attr}", out, set())
        else:
            walk_patterns(value, f"{module.__name__}:{name}", out, set())


def _literal_flags(node: ast.expr | None) -> int:
    if isinstance(node, ast.Attribute):
        value = getattr(re, node.attr, 0)
        return int(value) if isinstance(value, re.RegexFlag) else 0
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _literal_flags(node.left) | _literal_flags(node.right)
    return 0


def literal_patterns(text: str, path: str) -> dict:
    """Constant patterns passed to `re.<function>(...)`, keyed by enclosing definition and order within it."""
    out: dict = {}
    seen: Counter = Counter()

    def visit(node: ast.AST, scope: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = f"{scope}.{node.name}" if scope else node.name
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in ("re", "_re")
            and node.func.attr in SEARCH_FLAG_ARG
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, (str, bytes))
        ):
            position = SEARCH_FLAG_ARG[node.func.attr]
            flag_node = node.args[position] if len(node.args) > position else None
            flag_node = next((k.value for k in node.keywords if k.arg == "flags"), flag_node)
            found = _pair(node.args[0].value, _literal_flags(flag_node))
            if found:
                out[f"{path}::{scope}#{seen[scope]}"] = found
                seen[scope] += 1
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(ast.parse(text), "")
    return out


def collect(tree: Path, files: list[str]) -> dict:
    """{"patterns": {key: [source, flags, is_bytes]}, "problems": [...]} for the checkout at `tree`."""
    sys.path.insert(0, str(tree))
    patterns: dict = {}
    problems: list[str] = []
    names: list[str] = []
    if (tree / Path(*REGISTRY.split("."))).is_dir():
        registry = importlib.import_module(REGISTRY)
        if not Path(str(registry.__file__)).resolve().is_relative_to(tree.resolve()):
            raise RuntimeError(f"{REGISTRY} was imported from {registry.__file__}, not from {tree}")
        names.append(REGISTRY)
        names += [m.name for m in pkgutil.walk_packages(registry.__path__, REGISTRY + ".")]
    for path in files:
        if not (tree / path).is_file():
            continue
        parts = list(Path(path).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts and parts[-1] != "__main__" and all(p.isidentifier() for p in parts):
            names.append(".".join(parts))
        try:
            patterns.update(literal_patterns((tree / path).read_text(encoding="utf-8"), path))
        except (SyntaxError, UnicodeDecodeError) as exc:
            problems.append(f"{path}: not parsed ({type(exc).__name__})")
    for name in dict.fromkeys(names):
        try:
            module = importlib.import_module(name)
        except BaseException as exc:  # an optional dependency or an import-time exit: say so, read the literals only
            problems.append(f"{name}: not imported ({type(exc).__name__}); only its literal re.* calls were read")
            continue
        if Path(str(module.__file__ or "")).resolve().is_relative_to(tree.resolve()):
            module_patterns(module, patterns)
    return {"patterns": patterns, "problems": problems}


def collect_in_subprocess(tree: Path, files: list[str]) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "patterns.json"
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(tree)}
        cmd = [sys.executable, str(Path(__file__).resolve()), "--dump", str(tree), "--out", str(out), "--files", *files]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"collecting patterns from {tree} failed:\n{proc.stderr[-3000:]}")
        return json.loads(out.read_text(encoding="utf-8"))


def changed(base: dict, head: dict) -> list[dict]:
    """Head patterns whose (source, flags, bytes) is new, each with the patterns it replaced at the same keys."""
    old = {tuple(v) for v in base.values()}
    current = {tuple(v) for v in head.values()}
    new: dict = {}
    for key, value in sorted(head.items()):
        pair = tuple(value)
        if pair in old:
            continue
        entry = new.setdefault(pair, {"source": pair[0], "flags": pair[1], "keys": [], "previous": []})
        entry["keys"].append(key)
        # A "previous version" is gone from head: a pattern that only shifted to another key is not one.
        before = base.get(key)
        if before and tuple(before) not in current and tuple(before)[:2] not in entry["previous"]:
            entry["previous"].append(tuple(before)[:2])
    return list(new.values())


# ---------------------------------------------------------------- Python -> ECMAScript


def _char(code: int, wide: list) -> str:
    if code < 128 and (chr(code).isalnum() or chr(code) == "_"):
        return chr(code)
    if code < 256:
        return f"\\x{code:02x}"
    if code <= 0xFFFF:
        return f"\\u{code:04x}"
    wide.append(code)
    return f"\\u{{{code:x}}}"


_CATEGORY = {
    "CATEGORY_DIGIT": r"\d",
    "CATEGORY_NOT_DIGIT": r"\D",
    "CATEGORY_SPACE": r"\s",
    "CATEGORY_NOT_SPACE": r"\S",
    "CATEGORY_WORD": r"\w",
    "CATEGORY_NOT_WORD": r"\W",
}


def _scoped_bits(node) -> int:
    """Every flag some group inside the parse tree switches on or off."""
    bits = 0
    if isinstance(node, tuple) and len(node) == 2 and str(node[0]) == "SUBPATTERN":
        bits = node[1][1] | node[1][2]
    if isinstance(node, (list, tuple, re._parser.SubPattern)):  # type: ignore[attr-defined]
        for child in node:
            bits |= _scoped_bits(child)
    return bits


def _cases(code: int) -> list[int]:
    """The code points an ignore-case literal matches: itself first, then its other case."""
    char = chr(code)
    return [code, *sorted({ord(c) for c in (char.lower(), char.upper()) if len(c) == 1 and c != char})]


def _other_case_spans(low: int, high: int) -> list[tuple[int, int]]:
    """The ranges to add to `low-high` so that it matches either case."""
    others = {other for code in range(low, high + 1) for other in _cases(code)[1:] if not low <= other <= high}
    spans: list[tuple[int, int]] = []
    for code in sorted(others):
        if spans and code == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], code)
        else:
            spans.append((code, code))
    return spans


def translate(source: str, flags: int) -> tuple[str, str, str]:
    """(ECMAScript source, flags, why it only approximates the pattern or ""). Raises Unsupported."""
    tree = re._parser.parse(source, flags)  # type: ignore[attr-defined]
    effective = int(tree.state.flags)
    scoped = _scoped_bits(tree)
    # A flag some group toggles cannot be an ECMAScript flag: it is then spelled out wherever it is on.
    spell_i = bool(scoped & re.I)
    js_i = bool(effective & re.I) and not spell_i
    js_m = bool(effective & re.M) and not scoped & re.M
    wide: list = []
    approximated: dict = {}

    def item_class(op: str, av, local: int) -> str:
        fold = spell_i and local & re.I
        if op == "LITERAL":
            return "".join(_char(c, wide) for c in (_cases(av) if fold else [av]))
        if op == "RANGE":
            spans = [av, *(_other_case_spans(*av) if fold else [])]
            return "".join(f"{_char(low, wide)}-{_char(high, wide)}" for low, high in spans)
        if op == "CATEGORY" and str(av) in _CATEGORY:
            return _CATEGORY[str(av)]
        raise Unsupported(f"class item {op} {av}")

    def repeat(op: str, av, local: int) -> str:
        low, high, sub = av
        body = emit(sub, local)
        single = len(sub) == 1 and (
            str(sub[0][0]) in ("LITERAL", "NOT_LITERAL", "IN", "ANY")
            or (str(sub[0][0]) == "SUBPATTERN" and sub[0][1][0] is not None)
        )
        if not single:
            body = f"(?:{body})"
        unbounded = high == re._constants.MAXREPEAT  # type: ignore[attr-defined]
        if unbounded:
            quantifier = "*" if low == 0 else "+" if low == 1 else f"{{{low},}}"
        elif (low, high) == (0, 1):
            quantifier = "?"
        else:
            quantifier = f"{{{low}}}" if low == high else f"{{{low},{high}}}"
        if op == "POSSESSIVE_REPEAT":
            approximated["possessive/atomic read as greedy"] = True
        return body + quantifier + ("?" if op == "MIN_REPEAT" else "")

    def node(op: str, av, local: int) -> str:
        if op == "LITERAL":
            chars = item_class(op, av, local)
            return f"[{chars}]" if spell_i and local & re.I and len(_cases(av)) > 1 else chars
        if op == "NOT_LITERAL":
            return f"[^{item_class('LITERAL', av, local)}]"
        if op == "ANY":
            return r"[\s\S]" if local & re.S else r"[^\x0a]"
        if op == "IN":
            negate = str(av[0][0]) == "NEGATE"
            body = "".join(item_class(str(o), a, local) for o, a in av[1 if negate else 0 :])
            return f"[{'^' if negate else ''}{body}]"
        if op in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            return repeat(op, av, local)
        if op == "SUBPATTERN":
            group, add, delete, sub = av
            body = emit(sub, (local | add) & ~delete)
            return f"({body})" if group is not None else f"(?:{body})"
        if op == "BRANCH":
            return "(?:" + "|".join(emit(sub, local) for sub in av[1]) + ")"
        if op == "AT":
            where = str(av)
            # Multiline anchors that the ECMAScript `m` flag cannot carry are lookarounds.
            spelled = local & re.M and not js_m
            anchors = {
                "AT_BEGINNING": r"(?<![^\x0a])" if spelled else "^",
                "AT_END": r"(?![^\x0a])" if spelled else "$",
                "AT_BEGINNING_STRING": r"(?<![\s\S])" if js_m else "^",
                "AT_END_STRING": r"(?![\s\S])" if js_m else "$",
                "AT_BOUNDARY": r"\b",
                "AT_NON_BOUNDARY": r"\B",
            }
            if where in anchors:
                return anchors[where]
        if op in ("ASSERT", "ASSERT_NOT"):
            direction, sub = av
            look = ("<" if direction < 0 else "") + ("=" if op == "ASSERT" else "!")
            return f"(?{look}{emit(sub, local)})"
        if op == "GROUPREF":
            if spell_i and local & re.I:
                raise Unsupported("backreference under a scoped ignore-case flag")
            return f"(?:\\{av})"
        if op == "GROUPREF_EXISTS":
            _, yes, no = av
            approximated["conditional group read as either branch"] = True
            return f"(?:{emit(yes, local)}|{emit(no, local) if no else ''})"
        if op == "ATOMIC_GROUP":
            approximated["possessive/atomic read as greedy"] = True
            return f"(?:{emit(av, local)})"
        if op == "FAILURE":
            return "(?!)"
        raise Unsupported(f"{op} {av}")

    def emit(sub, local: int) -> str:
        return "".join(node(str(op), av, local) for op, av in sub)

    body = emit(tree, effective)
    js_flags = ("i" if js_i else "") + ("m" if js_m else "") + ("u" if wide else "")
    return body, js_flags, "; ".join(approximated)


# ---------------------------------------------------------------- analysis and verdicts

_NODE = r"""
const { check } = require(process.argv[1]);
const items = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const [timeout, budget] = [Number(process.argv[2]), Number(process.argv[3])];
(async () => {
  const start = Date.now();
  for (const it of items) {
    let out = { status: 'over-budget' };
    if (Date.now() - start < budget) {
      const r = await check(it.source, it.flags, { timeout, randomSeed: 3641 });
      out = { status: r.status, complexity: r.complexity, error: r.error && (r.error.message || r.error.kind),
              attack: r.attack && String(r.attack.pattern).slice(0, 200),
              input: r.attack && r.complexity.isFuzz ? r.attack.string : undefined };
    }
    process.stdout.write(JSON.stringify(out) + '\n');
  }
})().catch((e) => { console.error(e); process.exit(1); });
"""


_CONFIRM = (
    "import json, re, sys, time\n"
    "source, flags, text = json.load(sys.stdin)\n"
    "pattern = re.compile(source, flags)\n"
    "start = time.process_time()\n"
    "pattern.search(text)\n"
    "print(time.process_time() - start)\n"
)


def run_recheck(items: list[dict]) -> list[dict]:
    package = RECHECK_DIR / "node_modules" / "recheck"
    if not package.is_dir():
        raise AnalyserError("recheck is not installed: npm ci --ignore-scripts --prefix ci/recheck")
    try:
        proc = subprocess.run(
            ["node", "-e", _NODE, str(package), str(PER_PATTERN_MS), str(BUDGET_S * 1000)],
            input=json.dumps(items),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=BUDGET_S + 120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AnalyserError(f"node did not run to completion: {exc}") from exc
    if proc.returncode != 0:
        raise AnalyserError(f"recheck runner failed: {proc.stderr[-2000:]}")
    # split("\n"), not splitlines(): JSON.stringify leaves U+2028 and U+0085 raw inside a string.
    return [json.loads(line) for line in proc.stdout.split("\n") if line]


def rank(verdict: dict) -> int | None:
    """0 safe, the degree when polynomial, EXPONENTIAL; None when there is no verdict."""
    if verdict.get("status") == "safe":
        return 0
    if verdict.get("status") != "vulnerable":
        return None
    complexity = verdict.get("complexity") or {}
    return EXPONENTIAL if complexity.get("type") == "exponential" else int(complexity.get("degree", 2))


def unconfirmed(source: str, flags: int, attack: str) -> str:
    """Why a fuzz verdict stays advisory, or "" when Python's own `re` is slow on recheck's attack string.

    The fuzz checker (lookarounds, backreferences, large counts) estimates growth, and can call a `{0,300}` repeat
    polynomial. A child process, because a match that backtracks cannot be interrupted.
    """
    if not attack:
        return "fuzz estimate with no attack string to confirm it"
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", _CONFIRM],
            input=json.dumps([source, flags, attack]),
            capture_output=True,
            text=True,
            timeout=CONFIRM_TIMEOUT_S,
            check=True,
        )
    except subprocess.TimeoutExpired:
        return ""
    except subprocess.CalledProcessError as exc:
        return f"fuzz estimate; the confirmation run failed: {exc.stderr[-200:]}"
    seconds = float(proc.stdout)
    if seconds >= CONFIRM_SLOW_S:
        return ""
    return f"fuzz estimate not confirmed: Python's re took {seconds:.3f} s on the attack"


def analyse(patterns: list[tuple[str, int]], runner: Callable[[list[dict]], list[dict]]) -> list[dict]:
    """One verdict per (source, flags), after the canary proves the analyser answers."""
    results: list[dict] = [{} for _ in patterns]
    items, slots = list(CANARY), []
    for i, (source, flags) in enumerate(patterns):
        try:
            js, js_flags, approximated = translate(source, flags)
        except Unsupported as exc:
            results[i] = {"status": "not-analysed", "error": str(exc)}
            continue
        items.append({"source": js, "flags": js_flags})
        slots.append((i, approximated))
    verdicts = runner(items)
    if len(verdicts) != len(items):
        raise AnalyserError(f"{len(verdicts)} verdicts for {len(items)} patterns")
    if rank(verdicts[0]) != EXPONENTIAL or rank(verdicts[1]) != 0:
        raise AnalyserError(f"canary failed: {verdicts[0]} / {verdicts[1]}")
    for (i, advisory), verdict in zip(slots, verdicts[len(CANARY) :]):
        fuzzed = (verdict.get("complexity") or {}).get("isFuzz")
        if not advisory and fuzzed and (rank(verdict) or 0) >= FAIL_RANK:
            advisory = unconfirmed(*patterns[i], verdict.get("input") or "")
        results[i] = {**verdict, "advisory": advisory}
    return results


def judge(entries: list[dict], runner: Callable[[list[dict]], list[dict]]) -> list[tuple[str, dict, str]]:
    """[(outcome, entry, detail)] with outcome fail | warn | unknown | not-analysed | over-budget | safe."""
    verdicts = analyse([(e["source"], e["flags"]) for e in entries], runner)
    bad = [i for i, v in enumerate(verdicts) if (rank(v) or 0) >= FAIL_RANK and not v.get("advisory")]
    # Only a failing candidate costs an analysis of what it replaced.
    before = [(i, tuple(p)) for i in bad for p in entries[i]["previous"]]
    old_rank: dict = {}
    if before:
        for (i, _), verdict in zip(before, analyse([p for _, p in before], runner)):
            if not verdict.get("advisory"):
                old_rank[i] = max(old_rank.get(i, 0), rank(verdict) or 0)
    out = []
    for i, (entry, verdict) in enumerate(zip(entries, verdicts)):
        level = rank(verdict)
        if level is None:
            outcome, detail = verdict["status"], str(verdict.get("error") or "")
        elif level == 0:
            outcome, detail = "safe", ""
        else:
            detail = (verdict.get("complexity") or {}).get("summary", "super-linear")
            if verdict.get("attack"):
                detail += f"; attack {verdict['attack']}"
            outcome = "warn"
            if verdict.get("advisory"):
                detail += f"; advisory: {verdict['advisory']}"
            elif i in bad and old_rank.get(i, 0) < level:
                outcome = "fail"
            elif i in bad:
                detail += "; no worse than the pattern it replaced"
        out.append((outcome, entry, detail))
    return out


def report(results: list[tuple[str, dict, str]], problems: list[str]) -> str:
    counts = Counter(outcome for outcome, _, _ in results)
    lines = [
        f"recheck: {len(results)} pattern(s): " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none")
    ]
    for outcome, entry, detail in sorted(results, key=lambda r: (r[0] != "fail", r[0], r[1]["keys"])):
        if outcome == "safe":
            continue
        more = f" (+{len(entry['keys']) - 1} more)" if len(entry["keys"]) > 1 else ""
        key = min(entry["keys"], key=lambda k: (not k.startswith(REGISTRY), k))
        lines.append(f"{outcome.upper()}: {key}{more}: {detail}")
        lines.append(f"    {entry['source'][:300]!r}")
    lines += [f"NOTE: {p}" for p in problems]
    return "\n".join(lines)


# ---------------------------------------------------------------- command line


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def changed_patterns(repo: Path, base: str) -> tuple[list[dict], list[str]]:
    merge_base = _git(repo, "merge-base", base, "HEAD").strip()
    names = _git(repo, "diff", "--name-only", "--no-renames", merge_base, "--", PACKAGE).splitlines()
    names += _git(repo, "ls-files", "--others", "--exclude-standard", "--", PACKAGE).splitlines()
    files = sorted({n for n in names if n.endswith(".py")})
    if not files:
        return [], []
    with tempfile.TemporaryDirectory() as tmp:
        archive, tree = Path(tmp) / "base.tar", Path(tmp) / "tree"
        _git(repo, "archive", "--output", str(archive), merge_base, "--", PACKAGE)
        with tarfile.open(archive) as tar:
            tar.extractall(tree, filter="data")
        old = collect_in_subprocess(tree, files)
    new = collect_in_subprocess(repo, files)
    return changed(old["patterns"], new["patterns"]), new["problems"]


def every_pattern(repo: Path) -> tuple[list[dict], list[str]]:
    files = sorted(_git(repo, "ls-files", "--", f"{PACKAGE}/*.py").splitlines())
    found = collect_in_subprocess(repo, files)
    return changed({}, found["patterns"]), found["problems"]


def main(argv: list[str] | None = None, runner: Callable[[list[dict]], list[dict]] = run_recheck) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="origin/main", help="compare the working tree with its merge-base with this ref")
    ap.add_argument("--all", action="store_true", help="analyse every current pattern and never fail (calibration)")
    ap.add_argument("--repo", type=Path, default=REPO_ROOT)
    ap.add_argument("--dump", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--out", type=Path, help=argparse.SUPPRESS)
    ap.add_argument("--files", nargs="*", default=[], help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.dump:
        args.out.write_text(json.dumps(collect(args.dump, args.files)), encoding="utf-8")
        return 0
    repo = args.repo.resolve()
    entries, problems = every_pattern(repo) if args.all else changed_patterns(repo, args.base)
    try:
        results = judge(entries, runner)
    except AnalyserError as exc:
        print(f"recheck: ERROR: {exc}")
        return 2
    text = report(results, problems)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"## Static ReDoS analysis of changed patterns\n\n````\n{text[:60000]}\n````\n")
    return 1 if not args.all and any(outcome == "fail" for outcome, _, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
