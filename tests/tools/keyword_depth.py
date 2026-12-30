#!/usr/bin/env python3
"""Keyword depth (#12170): how many of the common forms its contract names does a family's rule find, per language?

The method, the results so far and the reading rules are in docs/agents/keyword-depth-method.md; the procedure is the
`keyword-depth` skill. This tool is the mechanical part:

    python tests/tools/keyword_depth.py brief listeners concurrency --langs python,go --out DIR/brief.md
    python tests/tools/keyword_depth.py score first.json                      # this checkout's rules
    python tests/tools/keyword_depth.py score holdout.json --base origin/main # the same cases on the old rules too
    python tests/tools/keyword_depth.py real listeners --base origin/main     # lines gained and lost in real code
    python tests/tools/keyword_depth.py add first.json --set first            # append to the committed cases
    python tests/tools/keyword_depth.py unmark                                # after a rule change: drop stale xfail marks in batch/
    python tests/tools/keyword_depth.py ledger status                         # which cells are at which level (also init, render, audit)
    python tests/tools/keyword_depth.py ledger cells --level V4 --wave 1   # list the cells at a level (also --family, --lang, --at-least)

A case file is the JSON array the blind author returned (text around the array is ignored). `score` counts a plant as
found when the pipeline reports one or more hits, and a fake-out as a false hit when it reports any. `real` applies the
patterns to raw text, comments and strings included, so read its lines; do not quote its totals as pipeline counts.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import random
import re
import subprocess  # nosec B404 - runs git and this interpreter on this repository only
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

CASES = ROOT / "tests" / "extraction" / "keyword_depth" / "cases.json"
MAX_FILE_CHARS = 300_000
EXTENSIONS = {
    "python": "py", "javascript": "js", "typescript": "ts", "java": "java", "kotlin": "kt", "go": "go", "rust": "rs",
    "csharp": "cs", "cpp": "cpp", "c": "c", "ruby": "rb", "php": "php", "swift": "swift", "dart": "dart",
    "scala": "scala", "groovy": "groovy", "objective-c": "m", "shell": "sh", "powershell": "ps1", "lua": "lua",
    "perl": "pl", "tcl": "tcl", "elixir": "ex", "erlang": "erl", "fsharp": "fs", "haskell": "hs", "ocaml": "ml",
}  # fmt: skip

BRIEF = """You are writing a blind test set for a tool that counts constructs in source code. You have not seen the tool and must not look for it.
Use NO tools: do not read files, run commands or search the web. Answer only from your knowledge of the languages. (Reading this brief is the one exception.)

LANGUAGES: {langs}

CATEGORIES (the contract sentence decides what counts):

{families}

For EACH language and EACH category write:
- up to 10 "plant" items: DIFFERENT forms seen in real production code. Include the most common ones, and vary how the code is written (receiver names, chains, assignments, conditions, arguments). Prefer keywords and the standard library; at most 2 may be from a third-party library, and only a dominant one. Differ in kind, not spelling. If the language truly has fewer forms, write fewer. Do not invent any.
- 4 "fakeout" items: realistic code that looks like the category but does not count under the text above.

Each item's `code` is ONE short statement or block (at most 5 lines) that is valid inside a function body, with realistic names, holding exactly ONE site of the category (fakeouts: zero sites). No comments. Use the normal idiomatic spelling.
`form` names the construct in a few words. `source` is keyword, stdlib or library. `group` is one word for the kind of form.

Output ONLY one JSON array, no prose, no code fence:
[{{"lang":"...","category":"...","kind":"plant","group":"...","source":"stdlib","form":"...","code":"..."}}, ...]
Use the language and category names exactly as listed.
"""


def load_cases(paths: list[str]) -> list[dict[str, Any]]:
    """The items of one or more case files; raises ValueError on a truncated or malformed answer."""
    items: list[dict[str, Any]] = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8")
        start, end = text.find("["), text.rfind("]")
        if start < 0 or end < start:
            raise ValueError(f"{path}: no JSON array")
        for item in json.loads(text[start : end + 1]):
            missing = {"lang", "category", "kind", "form", "code"} - set(item)
            if missing or item["kind"] not in ("plant", "fakeout"):
                raise ValueError(f"{path}: bad item {item!r}")
            items.append(item)
    return items


def _wrap(lang: str) -> tuple[str, str, str]:
    """The snippet wrapper of a language: the case tests' own, then the batch tests', else a C function."""
    from tests.extraction.test_keyword_depth_batch import BRACES, WRAP

    return WRAP.get(lang, BRACES)


def count_hits(case: dict[str, Any]) -> int:
    from tests.tools.family_planted_runner import run_snippet

    head, tail, indent = _wrap(case["lang"])
    body = "\n".join(indent + line for line in case["code"].strip("\n").split("\n"))
    return run_snippet(case["lang"], case["category"], head + body + tail)


def summarise(cases: list[dict[str, Any]], hits: list[int]) -> tuple[dict[tuple[str, str], list[int]], list[str]]:
    """({(family, kind): [as expected, total]}, the misses and false hits). For a fake-out "as expected" is no hit."""
    totals: dict[tuple[str, str], list[int]] = collections.defaultdict(lambda: [0, 0])
    wrong = []
    for case, found in zip(cases, hits, strict=True):
        good = (found > 0) == (case["kind"] == "plant")
        row = totals[case["category"], case["kind"]]
        row[0] += good
        row[1] += 1
        if not good:
            label = "MISS " if case["kind"] == "plant" else "FALSE"
            wrong.append(
                f"{label} {case['lang']} {case['category']}: {case['form']} :: {case['code'].splitlines()[0][:90]}"
            )
    return dict(totals), wrong


def _export(ref: str, into: str) -> None:
    """The tracked files of `ref` this tool needs, in a scratch directory (no worktree, nothing checked out)."""
    archive = subprocess.run(  # noqa: S603  # nosec B603 B607 - fixed git arguments; `ref` is the developer's own
        ["git", "-C", str(ROOT), "archive", ref, "gitgalaxy", "tests/tools", "tests/extraction"],  # noqa: S607
        check=True, capture_output=True,
    ).stdout  # fmt: skip
    subprocess.run(["tar", "x", "-C", into], input=archive, check=True)  # noqa: S603, S607  # nosec B603 B607 - our own archive


def _in_tree(tree: str, code: str, stdin: str = "") -> Any:
    env = {**os.environ, "PYTHONPATH": tree}
    done = subprocess.run(  # noqa: S603  # nosec B603 - this interpreter on code from this file
        [sys.executable, "-c", code], cwd=tree, env=env, input=stdin, capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout.splitlines()[-1])


def base_hits(ref: str, cases: list[dict[str, Any]]) -> list[int]:
    """The same cases on the rules of `ref`, wrapped exactly as this checkout wraps them."""
    code = (
        "import json,sys\nfrom tests.tools.family_planted_runner import run_snippet\n"
        "print(json.dumps([run_snippet(*c) for c in json.load(sys.stdin)]))"
    )
    payload = []
    for case in cases:
        head, tail, indent = _wrap(case["lang"])
        body = "\n".join(indent + line for line in case["code"].strip("\n").split("\n"))
        payload.append([case["lang"], case["category"], head + body + tail])
    with tempfile.TemporaryDirectory() as tree:
        _export(ref, tree)
        return _in_tree(tree, code, json.dumps(payload))


def cmd_brief(args: argparse.Namespace) -> int:
    from gitgalaxy.standards.signal_contracts import CONTRACTS

    blocks = []
    for number, family in enumerate(args.families, 1):
        row = CONTRACTS[family]
        block = [f'{number}. {family}: "{row.contract}"', *(f"   Ruling {ruling}" for ruling in row.rulings)]
        blocks.append(
            "\n".join([*block, "   Does NOT count: <FILL IN: neighbours, declarations, type names, rulings>."])
        )
    text = BRIEF.format(langs=", ".join(args.langs.split(",")), families="\n\n".join(blocks))
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"{args.out}: fill in every 'Does NOT count' line before sending it")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    cases = load_cases(args.files)
    totals, wrong = summarise(cases, [count_hits(case) for case in cases])
    old = summarise(cases, base_hits(args.base, cases))[0] if args.base else {}
    for (family, kind), (good, total) in sorted(totals.items()):
        name = "found" if kind == "plant" else "lookalikes left alone"
        before = f"   {args.base}: {old[family, kind][0]}/{total}" if old else ""
        print(f"{family} {name}: {good}/{total} ({100 * good // total}%){before}")
    print("\n".join(wrong))
    return 0


def cmd_real(args: argparse.Namespace) -> int:
    from gitgalaxy.core.source_text import read_source

    corpus = Path(os.environ["LANGUAGE_CRUCIBLE_PATH"]) / "data"
    code = (
        "import json,sys\nfrom gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS as L\n"
        "f,ls=json.load(sys.stdin)\nout={}\n"
        "for l in ls:\n p=L.get(l,{}).get('rules',{}).get(f)\n out[l]=[p.pattern,p.flags] if p else None\nprint(json.dumps(out))"
    )
    langs = args.langs.split(",") if args.langs else list(EXTENSIONS)
    ask = json.dumps([args.family, langs])
    new = _in_tree(str(ROOT), code, ask)
    with tempfile.TemporaryDirectory() as tree:
        _export(args.base, tree)
        old = _in_tree(tree, code, ask)
    rng = random.Random(1)  # noqa: S311  # nosec B311 - a repeatable sample, not a secret
    for lang in langs:
        if old[lang] == new[lang] or not old[lang] or not new[lang]:
            continue
        files = sorted(corpus.rglob("*." + EXTENSIONS[lang]))
        rng.shuffle(files)
        before, after = re.compile(*old[lang]), re.compile(*new[lang])
        lost, gained, counts = [], [], [0, 0]
        for path in files[: args.files]:
            text = read_source(path).text
            if len(text) > MAX_FILE_CHARS:
                continue
            a = {text.count("\n", 0, m.start()): m for m in before.finditer(text)}
            b = {text.count("\n", 0, m.start()): m for m in after.finditer(text)}
            lines = text.split("\n")
            counts[0] += len(a)
            counts[1] += len(b)
            lost += [lines[n].strip()[:110] for n in a.keys() - b.keys()]
            gained += [lines[n].strip()[:110] for n in b.keys() - a.keys()]
        print(f"== {lang} {args.family}: lines {counts[0]} -> {counts[1]}")
        for sign, found in (("-", lost), ("+", gained)):
            for line in rng.sample(sorted(found), min(args.show, len(found))):
                print(f"   {sign} {line}")
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    committed = json.loads(CASES.read_text(encoding="utf-8"))
    ids = {case["id"] for case in committed}
    number: collections.Counter[tuple[str, str]] = collections.Counter()
    added = still_open = 0
    for item in load_cases(args.files):
        key = (item["lang"], item["category"])
        number[key] += 1
        case = {
            "id": f"{key[0]}-{key[1]}-{args.set}-{number[key]:02d}", "lang": key[0], "family": key[1], "set": args.set,
            "group": item.get("group", ""), "form": item["form"], "expected": int(item["kind"] == "plant"), "code": item["code"],
        }  # fmt: skip
        if case["id"] in ids:
            raise SystemExit(f"{case['id']} is already committed")
        if (count_hits(item) > 0) != bool(case["expected"]):
            case["xfail"] = True
            still_open += 1
        committed.append(case)
        added += 1
    CASES.write_text(json.dumps(committed, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"added {added}, {still_open} marked xfail: rule each one (a `ruling`, expected 0) or leave it as a known gap"
    )
    return 0


def cmd_unmark(_args: argparse.Namespace) -> int:
    """Drop the `xfail` of each batch case the rules now meet. It never adds a mark, so it cannot hide a regression."""
    from tests.extraction.test_keyword_depth_batch import holds
    from tests.tools import keyword_depth_ledger as ledger

    dropped = 0
    for path in sorted(ledger.BATCH.glob("*.json")):
        cases = json.loads(path.read_text(encoding="utf-8"))
        met = [case for case in cases if case.get("xfail") and holds(case)]
        for case in met:
            del case["xfail"]
        if met:
            rows = ",\n".join(json.dumps(case, ensure_ascii=False) for case in cases)
            path.write_text(f"[\n{rows}\n]\n", encoding="utf-8")
        dropped += len(met)
    print(f"{dropped} stale xfail mark(s) dropped" + ("; now run `ledger render`" if dropped else ""))
    return 0


def cmd_ledger(args: argparse.Namespace) -> int:
    from tests.tools import keyword_depth_ledger as ledger

    if args.action == "init":
        made = ledger.init()
        print(f"created {len(made)} ledger file(s)" + (": " + ", ".join(made) if made else ""))
        return 0
    if args.action == "render":
        for path, text in ledger.rendered(ledger.all_cells()).items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        print("rendered docs/keyword_depth/")
        return 0
    if args.action == "audit":
        problems = ledger.audit()
        print("\n".join(problems) if problems else "ledger ok")
        return int(bool(problems))
    if args.action == "cells":
        level = None if args.level is None else int(args.level.lstrip("Vv"))
        print(ledger.cells_text(ledger.all_cells(), level, args.family, args.lang, args.wave, args.at_least))
        return 0
    if args.action == "predictions":
        print(ledger.predictions_text(ledger.load_predictions(), args.family, args.lang))
        return 0
    print(ledger.status_text(ledger.all_cells()))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("brief", help="write a blind author's brief from the contract sentences")
    p.add_argument("families", nargs="+")
    p.add_argument("--langs", required=True, help="comma-separated; six per brief works well")
    p.add_argument("--out", required=True)
    p.set_defaults(run=cmd_brief)
    p = sub.add_parser("score", help="score case files through the real pipeline")
    p.add_argument("files", nargs="+")
    p.add_argument("--base", help="also score the rules of this git ref")
    p.set_defaults(run=cmd_score)
    p = sub.add_parser("real", help="lines a rule change gains and loses in $LANGUAGE_CRUCIBLE_PATH")
    p.add_argument("family")
    p.add_argument("--base", default="origin/main")
    p.add_argument("--langs", help="comma-separated; default: every language this tool knows")
    p.add_argument("--files", type=int, default=250, help="files per language")
    p.add_argument("--show", type=int, default=10, help="sample lines per direction")
    p.set_defaults(run=cmd_real)
    p = sub.add_parser("add", help="append case files to the committed depth test")
    p.add_argument("files", nargs="+")
    p.add_argument("--set", choices=("first", "holdout"), required=True)
    p.set_defaults(run=cmd_add)
    p = sub.add_parser("unmark", help="drop the xfail marks of batch cases the rules now meet (never adds one)")
    p.set_defaults(run=cmd_unmark)
    p = sub.add_parser("ledger", help="the cell ledger: per family x language level, rounds and rendered pages")
    p.add_argument("action", choices=("init", "status", "cells", "predictions", "render", "audit"))
    p.add_argument("--level", help="cells: only this reached level, e.g. V4")
    p.add_argument("--at-least", action="store_true", help="cells: with --level, that level or higher")
    p.add_argument("--family", help="cells, predictions: only this family")
    p.add_argument("--lang", help="cells, predictions: only this language")
    p.add_argument("--wave", type=int, choices=(1, 2, 3), help="cells: only this wave")
    p.set_defaults(run=cmd_ledger)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
