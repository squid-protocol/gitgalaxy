#!/usr/bin/env python3
"""The census of a #4270 CICS command slice: which programs use a command and its options, and whether the det
translator takes them whole, before and after the change -- split burned / non-burned.

    python tests/tools/cics_census.py usage ASSIGN ["SEND TEXT" ...] [--json]
    python tests/tools/cics_census.py survey --out DIR --label before [--verb ASSIGN ...] [--compile]
    python tests/tools/cics_census.py compare DIR --verb ASSIGN [...]
    python tests/tools/cics_census.py blockers DIR [--label before] [--all-programs] [--json]

    python tests/tools/cics_census.py survey --baseline [--root DIR] [--sha SHA]   # once per main SHA, cached
    python tests/tools/cics_census.py blockers --baseline [--sha SHA] [--unmask GAPKEY]
    python tests/tools/cics_census.py compare DIR --before-baseline --verb ASSIGN   # survey only your branch (after)
    python tests/tools/cics_census.py check [--jobs 2] [--force]   # HEAD + census vs the baseline, counts only (#7961)
    python tests/tools/cics_census.py history append --pr N [--note TEXT] | history show

`usage` counts, per corpus and program, the option names each `EXEC CICS <VERB>` uses, and per option the programs
(and the non-burned ones) that use it. Names and counts only: no source text is printed. RESP / RESP2 / NOHANDLE are
left out of the options (every command takes them) unless --all-options. COBOL programs (.cbl/.cob/.cobol, as
det_survey surveys them); --pli adds PL/I programs, flagged, since the det translator takes COBOL only.

`survey` runs tests/tools/det_survey.py (translation only, --no-compile unless --compile) over the burned corpora
into DIR/<label>-b and the non-burned ones into DIR/<label>-nb (census corpora) and DIR/<label>-nb-local (non-burned
corpora fetched under GITGALAXY_MAINFRAME_CORPORA). With --verb, only the corpora where a program uses the verb.

`compare` reads DIR/before-*/survey.json and DIR/after-*/survey.json and prints, for every program using the verb(s):
translated / statements and holes before -> after, burned or not, the holes left after (deduplicated, line numbers
stripped), and the summary counts (programs translated whole, all and non-burned).

`blockers` reads DIR/<label>-*/survey.json (a survey with no --verb: every program) and ranks every gap class --
a CICS command / option, an EXEC SQL gap, a grammar gap (#4462), a missing copybook, a refusal -- by the programs
fixing it would make translate WHOLE: those for which it is the only gap class left (burned / non-burned), those it
leaves one gap class from whole, and all it touches; plus programs whole / total and how many distinct gap classes
each program has. Only programs with an EXEC CICS command unless --all-programs. Pick the next slice by this, the
usage census is the tiebreaker.

The BASELINE (#4270): `survey --baseline` surveys a commit (origin/main, fetched, by default) ONCE and caches it at
<root>/census-cache/<sha>/ (root: --root, else $GG_SCRATCH, else <worktrees dir>/_shared-scratch -- the worktrees dir
is $GITGALAXY_WORKTREES, else the directory holding this worktree, else <main checkout>/../gitgalaxy-worktrees): the commit's own
translator and survey tools (`git archive <sha> gitgalaxy tests/tools pyproject.toml` into src/), its before-*/
surveys, cics_programs.json, blockers.txt/json and meta.json (written last: the cache is complete). Run again for a
cached SHA it does nothing (a lock serialises two agents surveying one SHA). The census clones are --census-corpora,
$CICS_CENSUS_CORPORA, else <root>/census (tests/tools/equivalence_env.py --provision). `blockers --baseline` and
`compare --before-baseline` read it, so an agent only surveys its own branch.

`blockers --unmask GAPKEY` (a `*` row: a refusal that stops the whole program) re-translates only the programs that
gap refuses, with that one refusal check of the det translator switched off (det.source.survey_unmask, honoured only
in det_survey's what-if mode), and reports the gaps hidden behind it and whether any program would become whole.
Burned programs get a row; non-burned (census) ones only counts under opaque census-<hash> labels, gap keys through
gap_prevalence.scrub_key (no repo or program name, #7709).
WHAT-IF, NOT A TRANSLATION: it uses this checkout's translator and the surveyed estates.

#4863: the nightly Evidence Refresh surveys main once (burned / pinned corpora, no census) and publishes blockers.txt /
.json / meta.json plus one `history append --nightly` line to the `generated` branch (docs/language_status/blockers/,
via `publish --into DIR`); `blockers --generated` and `history show --generated` read them. Nothing is committed on main.

#11407 (owner, 2026-12-18): `survey --baseline --estate-crucible DIR` also surveys the Open World level apps of an
estate-crucible checkout (DIR named estate-crucible; ESTATE_CRUCIBLE_APPS: BDLD, AIXA, HKEP, MQSA, never the other apps)
as the burned corpus `estate-crucible`, the corpus their equivalence cases name. They are development estates for the
L1-L4 ladder only: evidence_report.py caps them at L4 and runs no det mutation for them.

`history append --pr N` adds one JSON line (main SHA, date, whole / total, burned + non-burned, refused whole, top 5
gaps, PR) to docs/language_status/blockers_history.jsonl from the cached baseline of origin/main (or --sha); `history
show` prints the series. Names and counts only.

`check` (#7961, tests/tools/census_check.py): the worktree HEAD surveyed WITH the census (nice 10, --jobs 2, box_status
GREEN or exit 3), against the cached origin/main baseline; prints whole a -> b (census, burned), accounted c -> d and the
gap rows gone / new by scrubbed key. Counts only; it refuses to print a census repo, path or program name.

Burned / non-burned comes from ONE place: tests/tools/estate4_draw.py. A corpus is BURNED when its name is one of
the burned estates (BURNED_NAMES: CardDemo, CBSA, GenApp, zECS, DBB MortgageApplication, the async credit-card example);
every other corpus is non-burned. The census repos (estate4_draw.INELIGIBLE_LIST, docs census/INELIGIBLE_FOR_BLIND_ESTATE.md)
are not in .mainframe_corpora: clone them into a scratch directory and pass it as --census-corpora DIR or
$CICS_CENSUS_CORPORA. Blind-estate rule: those repos are read only through translator output and these option
counts; nothing from them is committed. A census-root corpus that is NOT on the census list is warned about: reading
an eligible blind-estate candidate through the translator burns it.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import generated_branch  # noqa: E402
from det_survey import is_program_path  # noqa: E402

CENSUS_ENV = "CICS_CENSUS_CORPORA"
PROGRAM_EXTS = {".cbl", ".cob", ".cobol"}  # det_survey.EXTS
PLI_EXTS = {".pli", ".pl1"}  # counted and flagged: the det translator takes COBOL only
EXCEPTION_OPTIONS = {"RESP", "RESP2", "NOHANDLE"}
_LINE_NO = re.compile(r"^line \d+: ")


CRUCIBLE_CORPUS = "cics-crucible"
# #11407 (owner, 2026-12-18): four Open World level apps of estate-crucible are development (burned) estates for the
# L1-L4 ladder only (no det mutation, no L5; evidence policy rules 2 and 5). The survey takes only their programs, as
# one corpus named like the checkout the equivalence cases name (`"corpus": "estate-crucible"`), so the cases join.
ESTATE_CRUCIBLE_CORPUS = "estate-crucible"
ESTATE_CRUCIBLE_APPS = ("AIXA", "BDLD", "HKEP", "MQSA")


def burned_names() -> set[str]:
    import estate4_draw

    # #5054: the cics-crucible checkout is development data too (blocker_estate_feed counts it as a burned estate);
    # #11407: so are the estate-crucible level apps the survey takes (ESTATE_CRUCIBLE_APPS, never the other apps)
    return {n.lower() for n in estate4_draw.BURNED_NAMES} | {CRUCIBLE_CORPUS, ESTATE_CRUCIBLE_CORPUS}


def estate_crucible_programs(checkout: Path, apps: tuple[str, ...] = ESTATE_CRUCIBLE_APPS) -> list[str]:
    """#11407: the COBOL programs (checkout-relative paths, as det_survey's --program and the cases' program_source
    name them) of the estate-crucible level apps `apps`, under estate/apps/<APP>/. Every other app is left out."""
    out = []
    for app in apps:
        base = checkout / "estate" / "apps" / app
        if not base.is_dir():
            raise SystemExit(f"--estate-crucible {checkout}: no estate/apps/{app} (is it estate-crucible at its pin?)")
        out += [
            p.relative_to(checkout).as_posix()
            for p in sorted(base.rglob("*"))
            if p.is_file() and p.suffix.lower() in PROGRAM_EXTS and is_program_path(p.relative_to(checkout).parts)
        ]
    return out


ESTATE_SCOPE = f"{ESTATE_CRUCIBLE_CORPUS} level apps ({', '.join(ESTATE_CRUCIBLE_APPS)}; L1-L4)"


def estate_survey_programs(checkout: Path) -> list[str]:
    """The programs `survey --baseline --estate-crucible CHECKOUT` surveys; refuses a checkout the cases cannot join on
    (the survey names the corpus after the directory, and the cases name it ESTATE_CRUCIBLE_CORPUS)."""
    if not checkout.is_dir():
        raise SystemExit(f"--estate-crucible {checkout} is not a directory")
    if checkout.name != ESTATE_CRUCIBLE_CORPUS:
        raise SystemExit(f"--estate-crucible {checkout}: the directory must be named {ESTATE_CRUCIBLE_CORPUS} (the "
                         "survey names the corpus after it, and the equivalence cases name that corpus)")  # fmt: skip
    progs = estate_crucible_programs(checkout)
    if not progs:
        raise SystemExit(f"--estate-crucible {checkout}: no COBOL program under the level apps")
    return progs


def census_names() -> set[str]:
    """Repo names (not owners) of the census-counted repos: estate4_draw.INELIGIBLE_LIST minus the burned estates."""
    import estate4_draw

    burned = burned_names()
    return {r.split("/")[-1].lower() for r in estate4_draw.INELIGIBLE_LIST} - burned


def is_burned(corpus: str, burned: set[str] | None = None) -> bool:
    return corpus.lower() in (burned_names() if burned is None else burned)


# ---- reading EXEC CICS commands (names only) --------------------------------------------------------------------
_DIVISION = re.compile(r"\b(?:IDENTIFICATION|ID|PROCEDURE)\s+DIVISION\b")
_PROGRAM_ID = re.compile(r"\bPROGRAM-ID\b")
COPY_MEMBER_REASON = "no IDENTIFICATION / PROCEDURE DIVISION and no PROGRAM-ID: data description entries only"


def copy_member_reason(text: str) -> str | None:
    """#7901: why `text` is a copy member and no program (None: a program). A member with a PROCEDURE DIVISION but no
    PROGRAM-ID is still a program (a defective one, refused and reported), never silently dropped."""
    code = fixed_format_text(text)
    if _DIVISION.search(code) or _PROGRAM_ID.search(code):
        return None
    return COPY_MEMBER_REASON


from gitgalaxy.tools.readiness.listings import (  # noqa: E402, F401 -- #8411: moved to the package, re-exported
    LISTING_DIRS,
    LISTING_MARKERS,
    LISTING_NAME,
    LISTING_NUMBER_MIN_LINES,
    _LISTING_NUMBER,
    duplicate_reasons,
    fixed_format_text,
    listing_reason,
    program_id,
    source_lines,
)


def not_program_rows(texts: dict[str, str], parts: dict[str, tuple[str, ...]]) -> dict[str, str]:
    """path -> reason for every listing shape or duplicate among `texts` (the programs of one estate)."""
    out = {p: r for p, t in texts.items() if (r := listing_reason(t, parts[p]))}
    out.update(duplicate_reasons({p: t for p, t in texts.items() if p not in out}))
    return out


def top_level_words(body: str) -> list[str]:
    """The words of a command body outside parentheses and literals: the verb and its option names."""
    words: list[str] = []
    depth, quote, cur = 0, "", []
    for ch in body:
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth == 0 and (ch.isalnum() or ch == "-"):
            cur.append(ch)
            continue
        if cur:
            words.append("".join(cur))
        cur = []
    if cur:
        words.append("".join(cur))
    return words


def commands(text: str, pli: bool = False) -> list[list[str]]:
    """Each EXEC CICS command of a fixed-format COBOL program (or a PL/I one: ended by `;`), as its top-level words."""
    if pli:
        code = "\n".join(ln[:72] for ln in text.splitlines())  # columns 73-80: sequence numbers
        src = re.sub(r"/\*.*?\*/", " ", code, flags=re.S).upper()
        return [top_level_words(m.group(1)) for m in re.finditer(r"\bEXEC\s+CICS\s+([^;]*);", src)]
    src = fixed_format_text(text)
    return [top_level_words(m.group(1)) for m in re.finditer(r"\bEXEC\s+CICS\s+(.*?)\bEND-EXEC\b", src, re.S)]


def verb_words(verb: str) -> list[str]:
    return verb.upper().replace("-", " ").split()


def options_of(cmd: list[str], verb: list[str], all_options: bool = False) -> list[str] | None:
    """The options of `cmd` when it is the verb, else None."""
    if cmd[: len(verb)] != verb:
        return None
    return [o for o in cmd[len(verb) :] if o[:1].isalpha() and (all_options or o not in EXCEPTION_OPTIONS)]


@dataclass
class ProgramUse:
    corpus: str
    program: str  # path relative to the corpus, as det_survey records it
    burned: bool
    options: dict[str, set[str]] = field(default_factory=dict)  # verb -> option names
    commands: dict[str, int] = field(default_factory=dict)  # verb -> number of commands
    language: str = "cobol"

    @property
    def stem(self) -> str:
        return Path(self.program).stem


def corpus_dirs(roots: list[Path]) -> list[tuple[str, Path]]:
    """(name, dir) of every corpus under the roots, first root wins on a name clash."""
    seen: dict[str, Path] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
            seen.setdefault(d.name, d)
    return sorted(seen.items())


def usage(roots: list[Path], verbs: list[str], all_options: bool = False, pli: bool = False) -> list[ProgramUse]:
    from gitgalaxy.core.source_text import read_source

    burned = burned_names()
    vws = {v: verb_words(v) for v in verbs}
    out = []
    for name, corpus in corpus_dirs(roots):
        progs = sorted(p for p in corpus.rglob("*") if p.is_file() and p.suffix.lower() in (PROGRAM_EXTS | PLI_EXTS if pli else PROGRAM_EXTS)
                       and is_program_path(p.relative_to(corpus).parts))  # fmt: skip
        for prog in progs:
            try:
                text = read_source(prog).text
            except OSError:
                continue
            is_pli = prog.suffix.lower() in PLI_EXTS
            use = ProgramUse(name, prog.relative_to(corpus).as_posix(), is_burned(name, burned),
                             language="pli" if is_pli else "cobol")  # fmt: skip
            for cmd in commands(text, is_pli):
                for verb, vw in vws.items():
                    opts = options_of(cmd, vw, all_options)
                    if opts is not None:
                        use.options.setdefault(verb, set()).update(opts)
                        use.commands[verb] = use.commands.get(verb, 0) + 1
            if use.commands:
                out.append(use)
    return out


def totals(uses: list[ProgramUse], verb: str) -> list[tuple[str, int, int, int]]:
    """[(option, programs, non-burned programs, PL/I programs)], most used first."""
    progs: dict[str, int] = defaultdict(int)
    nb: dict[str, int] = defaultdict(int)
    pli: dict[str, int] = defaultdict(int)
    for u in uses:
        for o in u.options.get(verb, ()):
            progs[o] += 1
            nb[o] += not u.burned
            pli[o] += u.language == "pli"
    return sorted(((o, progs[o], nb[o], pli[o]) for o in progs), key=lambda t: (-t[1], t[0]))


# ---- roots ------------------------------------------------------------------------------------------------------
def mainframe_root(arg: Path | None) -> Path:
    if arg:
        return arg
    import pr_gates

    env = pr_gates.environment(e2e=False)
    return Path(env.get("GITGALAXY_MAINFRAME_CORPORA") or REPO / ".mainframe_corpora")


def census_root_problems(path: Path) -> list[str]:
    """#6064: what is wrong with a census root, as `label: name, ...` parts (empty: it holds exactly the census repos
    (equivalence_env.census_repos()), each with at least one program). Shared by check_census_root and preflight (#7964)."""
    import equivalence_env

    expected = {r.split("/")[-1].lower(): r for r in equivalence_env.census_repos()}
    found = dict(corpus_dirs([path]))
    have = {n.lower(): d for n, d in found.items()}
    missing = sorted(expected[n] for n in expected if n not in have)
    unexpected = sorted(n for n in found if n.lower() not in expected)
    empty = sorted(
        expected[n]
        for n in expected
        if n in have
        and not any(
            f.is_file() and f.suffix.lower() in PROGRAM_EXTS and is_program_path(f.relative_to(have[n]).parts)
            for f in have[n].rglob("*")
        )
    )
    return [f"{label}: {', '.join(names)}" for label, names in
            (("missing", missing), ("unexpected", unexpected), ("no COBOL program", empty)) if names]  # fmt: skip


def check_census_root(path: Path) -> None:
    """#6064: a census root a survey counts must hold exactly the census repos, each with at least one program. A wrong
    root otherwise gives a silent 0/0 or placeholder corpora (`main`, `scratch`)."""
    parts = census_root_problems(path)
    if parts:
        raise SystemExit(
            f"{path} is not the census root (it must hold exactly equivalence_env.census_repos(), each with a "
            f"program): {'; '.join(parts)}. Provision it with `equivalence_env.py --provision`, or pass --no-census"
        )


def census_root(arg: Path | None, required: bool, strict: bool = False) -> Path | None:
    path = arg or (Path(os.environ[CENSUS_ENV]) if os.environ.get(CENSUS_ENV) else None)
    if path is None or not path.is_dir():
        if not required:
            return None
        raise SystemExit(
            f"the non-burned census corpora are not given{f' ({path} is not a directory)' if path else ''}: clone the "
            f"census repos (tests/tools/estate4_draw.py INELIGIBLE_LIST, minus the burned estates) into a scratch "
            f"directory and pass --census-corpora DIR or set {CENSUS_ENV} (never commit anything from them), or "
            f"pass --no-census to count the burned / local corpora only"
        )
    if strict:
        check_census_root(path)
    known = census_names()
    for name, _ in corpus_dirs([path]):
        if name.lower() not in known and not is_burned(name):
            print(f"warning: {name} (in {path}) is not on estate4_draw.py's census list: if it could be the blind "
                  f"4th estate, reading it through the translator burns it", file=sys.stderr)  # fmt: skip
    return path


def blind_root_problems(path: Path) -> list[str]:
    """#8077: what is wrong with a blind-estate root, as `label: count` parts (empty: it is a directory of corpora, none
    of them a census or burned estate, each with a COBOL program). Counts only: a name is never put in a message."""
    if not path.is_dir():
        return ["not a directory"]
    found = corpus_dirs([path])
    if not found:
        return ["no corpus: 1 needed"]
    known = census_names() | burned_names()
    named = [n for n, _ in found if n.lower() in known]
    empty = [
        n
        for n, d in found
        if not any(
            f.is_file() and f.suffix.lower() in PROGRAM_EXTS and ".git" not in f.relative_to(d).parts
            for f in d.rglob("*")
        )
    ]
    return [f"{label}: {len(names)}" for label, names in
            (("census or burned corpora", named), ("corpora with no COBOL program", empty)) if names]  # fmt: skip


def blind_root(path: Path) -> Path:
    """#8077: the blind-estate root a `--blind-root` survey counts. Only this root is surveyed, so a census or burned
    corpus in it is refused (it would be counted under the wrong series); the source is never read here."""
    parts = blind_root_problems(path)
    if parts:
        raise SystemExit(f"--blind-root is not a blind-estate root ({'; '.join(parts)})")
    return path


def blind_runs(root: Path, only: list[str] | None = None) -> list[tuple[str, Path, list[str]]]:
    """The one det_survey run of a blind root: [("blind", root, corpus names)]."""
    names = [n for n, _ in corpus_dirs([root]) if not only or n in only]
    return [("blind", root, names)] if names else []


def roots_from(args: argparse.Namespace, strict: bool = False) -> list[Path]:
    roots = [mainframe_root(args.corpora)]
    census = (
        None if args.no_census else census_root(args.census_corpora, required=True, strict=strict)
    )  # (--no-census: no env either)
    return roots + ([census] if census else [])


# ---- usage ------------------------------------------------------------------------------------------------------
def cmd_usage(args: argparse.Namespace) -> int:
    uses = usage(roots_from(args), args.verbs, args.all_options, args.pli)
    if args.json:
        rows = [{"corpus": u.corpus, "program": u.program, "burned": u.burned, "language": u.language,
                 "commands": u.commands,
                 "options": {v: sorted(o) for v, o in u.options.items()}} for u in uses]  # fmt: skip
        tot = {
            v: [{"option": o, "programs": n, "non_burned": k, "pli": p} for o, n, k, p in totals(uses, v)]
            for v in args.verbs
        }
        print(json.dumps({"programs": rows, "totals": tot}, indent=1))
        return 0
    for verb in args.verbs:
        vu = [u for u in uses if verb in u.commands]
        corpora = {u.corpus for u in vu}
        cobol = [u for u in vu if u.language == "cobol"]
        print(f"# EXEC CICS {verb.upper()}: {len(cobol)} COBOL programs ({sum(not u.burned for u in cobol)} "
              f"non-burned) + {len(vu) - len(cobol)} PL/I, in {len(corpora)} corpora, "
              f"{sum(u.commands[verb] for u in vu)} commands")  # fmt: skip
        for u in vu:
            tag = ("B " if u.burned else "NB") + (" PLI" if u.language == "pli" else "    ")
            print(f"{tag}  {u.corpus:<46} {u.program:<40} {' '.join(sorted(u.options[verb]))}")
        print(f"\n{'option':<16} {'programs':>8} {'non-burned':>10} {'of them PL/I':>12}")
        for o, n, k, p in totals(uses, verb):
            print(f"{o:<16} {n:>8} {k:>10} {p:>12}")
        print()
    return 0


# ---- survey -----------------------------------------------------------------------------------------------------
def survey_runs(mainframe: Path, census: Path | None, uses: list[ProgramUse] | None,
                only: list[str] | None, crucible: Path | None = None,
                estate: Path | None = None) -> list[tuple[str, Path, list[str]]]:  # fmt: skip
    """[(suffix, corpora root, corpus names)] -- one det_survey run each. `crucible` (#5054): a cics-crucible checkout,
    surveyed as one more burned corpus named after its directory (it is not under the mainframe corpora root).
    `estate` (#11407): an estate-crucible checkout, the run `estate`, whose programs run_det_survey limits to the level
    apps (estate_crucible_programs)."""
    wanted = {u.corpus for u in uses} if uses is not None else None

    def pick(root: Path, burned: bool | None) -> list[str]:
        names = [n for n, _ in corpus_dirs([root]) if burned is None or is_burned(n) == burned]
        if wanted is not None:
            names = [n for n in names if n in wanted]
        if only:
            names = [n for n in names if n in only]
        return names

    runs = [("b", mainframe, pick(mainframe, True)), ("nb-local", mainframe, pick(mainframe, False))]
    if census:
        local = set(runs[0][2]) | set(runs[1][2])
        runs.append(("nb", census, [n for n in pick(census, None) if n not in local]))
    if crucible is not None:
        runs.append(("crucible", crucible.parent, [crucible.name]))
    if estate is not None:
        runs.append(("estate", estate.parent, [estate.name]))
    return [r for r in runs if r[2]]


def cmd_survey(args: argparse.Namespace) -> int:
    if args.baseline:
        return cmd_survey_baseline(args)
    if args.out is None:
        raise SystemExit("survey needs --out DIR (or --baseline)")
    if args.blind_root:  # #8077: only the blind estate; no verb filter (that reads source for usage)
        if args.verb:
            raise SystemExit("--blind-root does not take --verb")
        runs = blind_runs(blind_root(args.blind_root), args.corpus)
        return run_det_survey(args.out, args.label, runs, jobs=args.jobs, compile_ports=args.compile)
    mainframe = mainframe_root(args.corpora)
    census = None if args.no_census else census_root(args.census_corpora, required=True, strict=True)  # (#6064)
    uses = usage([mainframe, *([census] if census else [])], args.verb) if args.verb else None
    runs = survey_runs(mainframe, census, uses, args.corpus)
    return run_det_survey(args.out, args.label, runs, jobs=args.jobs, compile_ports=args.compile)


# ---- compare ----------------------------------------------------------------------------------------------------
def load_surveys(d: Path, label: str) -> dict[tuple[str, str], dict[str, Any]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for f in sorted(d.glob(f"{label}-*/survey.json")):
        for corpus, rows in json.loads(f.read_text(encoding="utf-8")).items():
            for r in rows:
                if "copy_member" not in r and "not_program" not in r:  # #7901, #8112: listed, never a program
                    out[(corpus, r["program"])] = r
    return out


def load_copy_members(d: Path, label: str) -> dict[tuple[str, str], str]:
    """(corpus, member) -> reason of every survey row det_survey marked a copy member (#7901)."""
    out: dict[tuple[str, str], str] = {}
    for f in sorted(d.glob(f"{label}-*/survey.json")):
        for corpus, rows in json.loads(f.read_text(encoding="utf-8")).items():
            out.update({(corpus, r["program"]): r["copy_member"] for r in rows if "copy_member" in r})
    return out


def load_not_programs(d: Path, label: str) -> dict[tuple[str, str], str]:
    """(corpus, file) -> reason of every survey row det_survey marked a listing or duplicate (#8112)."""
    out: dict[tuple[str, str], str] = {}
    for f in sorted(d.glob(f"{label}-*/survey.json")):
        for corpus, rows in json.loads(f.read_text(encoding="utf-8")).items():
            out.update({(corpus, r["program"]): r["not_program"] for r in rows if "not_program" in r})
    return out


def whole(r: dict[str, Any] | None) -> bool:
    return r is not None and "error" not in r and "statements" in r and not r.get("holes")


def describe(r: dict[str, Any] | None) -> str:
    if r is None:
        return "MISSING"
    if "error" in r:
        return "ERROR " + re.sub(r"/\S+", "<path>", r["error"])[:60]
    return f"{r['translated']}/{r['statements']} holes={len(r['holes'])}"


def holes(r: dict[str, Any] | None) -> list[str]:
    return sorted({_LINE_NO.sub("", h) for h in (r or {}).get("holes", [])})


def compare_rows(uses: list[ProgramUse], before: dict[tuple[str, str], dict[str, Any]],
                 after: dict[tuple[str, str], dict[str, Any]], verbs: list[str]) -> dict[str, Any]:  # fmt: skip
    rows = []
    summary = {"programs": len(uses), "non_burned": sum(not u.burned for u in uses),
               "whole_before": 0, "whole_after": 0, "whole_before_nb": 0, "whole_after_nb": 0,
               "missing_before": 0, "missing_after": 0, "verb_holes_before": 0, "verb_holes_after": 0}  # fmt: skip
    vws = [" ".join(verb_words(v)) for v in verbs]
    for u in sorted(uses, key=lambda u: (u.burned, u.corpus, u.program)):
        k = (u.corpus, u.program)
        b, a = before.get(k), after.get(k)
        for tag, r in (("before", b), ("after", a)):
            summary[f"whole_{tag}"] += whole(r)
            summary[f"whole_{tag}_nb"] += whole(r) and not u.burned
            summary[f"missing_{tag}"] += r is None
            summary[f"verb_holes_{tag}"] += sum(any(v in h.upper() for v in vws) for h in holes(r))
        rows.append({"corpus": u.corpus, "program": u.program, "burned": u.burned,
                     "options": sorted({o for v in verbs for o in u.options.get(v, ())}),
                     "before": describe(b), "after": describe(a), "holes_after": holes(a)})  # fmt: skip
    return {"rows": rows, "summary": summary}


def cmd_compare(args: argparse.Namespace) -> int:
    uses = [u for u in usage(roots_from(args), args.verb, args.all_options) if u.language == "cobol"]  # det: COBOL
    before_dir = baseline_dir(args) if args.before_baseline else args.dir
    before = load_surveys(before_dir, "before" if args.before_baseline else args.before)
    after = load_surveys(args.dir, args.after)
    if not before or not after:
        raise SystemExit(f"no {args.before}-*/survey.json (under {before_dir}) or {args.after}-*/survey.json under {args.dir} "
                         f"(run `cics_census.py survey --out {args.dir} --label ...` before and after)")  # fmt: skip
    res = compare_rows(uses, before, after, args.verb)
    if args.json:
        print(json.dumps(res, indent=1))
        return 0
    for r in res["rows"]:
        print(f"{'B ' if r['burned'] else 'NB'}  {r['corpus'][:30]:<30} {Path(r['program']).stem:<10} "
              f"{','.join(r['options'])[:30]:<30} {r['before']} -> {r['after']}")  # fmt: skip
        for h in r["holes_after"]:
            print(f"      hole: {h[:110]}")
    s = res["summary"]
    print(
        f"\nprograms using {' / '.join(v.upper() for v in args.verb)}: {s['programs']} ({s['non_burned']} non-burned)"
    )
    print(f"translated whole: {s['whole_before']} -> {s['whole_after']} (non-burned {s['whole_before_nb']} -> "
          f"{s['whole_after_nb']})")  # fmt: skip
    print(f"holes naming the verb: {s['verb_holes_before']} -> {s['verb_holes_after']}")
    if s["missing_before"] or s["missing_after"]:
        print(f"not surveyed: {s['missing_before']} before, {s['missing_after']} after (a corpus left out of a run?)")
    return 0


# ---- blockers ---------------------------------------------------------------------------------------------------
# #8076: the DTO property types det.cics.dto() refuses to convert, the one fact that classifies the gap; a closed
# vocabulary (a generated class name is source, so any other type keeps no suffix)
DTO_TYPES = ("Double", "Float", "Boolean", "Byte", "Character", "Object")
_DTO_TYPE = re.compile(r"a property the port cannot convert \((%s)\)\s*$" % "|".join(map(re.escape, DTO_TYPES)))
_TAIL_PAREN = re.compile(r"\s*\((?:[^()]|\([^()]*\))*\)\s*$")
_PATH = re.compile(r"(?:[A-Za-z]:)?[/\\]\S+?(?::\d+)?(?=:|\s|$)")
_AT_LINE = re.compile(r"(?:\bat )?\bline \d+:?\s*", re.I)
REFUSES = ("refused", "missing copybook")  # gap classes that stop the whole program (no statements translated)


def _generic(text: str) -> str:
    """A hole / error message without its specifics: literals, argument lists, data / paragraph / map names, numbers.
    A name with no hyphen and no digit (DIBSTAT, CBLTDLI, an IBM routine) is kept: it often IS the gap."""
    text = re.sub(r"`[^`]*`", "`…`", text)  # quoted source text (a cut literal's tail): never kept, never a key
    text = re.sub(r"'[^']*'|\"[^\"]*\"", "'…'", text)
    text = re.sub(r"\((?:[^()]|\([^()]*\))*\)", "(…)", text)
    text = re.sub(r"\b[A-Z][A-Za-z0-9]*\.[a-z]\w*\b", "<class>.<property>", text)  # a generated Java name
    text = re.sub(r"\b[A-Z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+\b", "<name>", text)  # WS-AREA, WS-Qarea, DATA_ITEM
    text = re.sub(r"\b[A-Z][A-Z]*\d[A-Z0-9]*\b", "<name>", text)  # BNK1CCM, C1
    text = re.sub(r"\b(map|COMMAREA) [A-Z][\w-]*", r"\1 <name>", text)
    text = re.sub(r"\b\d+\b", "N", text)
    return re.sub(r"\s+", " ", text).strip(" :")


def gap_key(hole: str) -> str:
    """One hole -> its gap class, line numbers and specifics stripped: `EXEC CICS GETMAIN`, `EXEC CICS ASSIGN APPLID`,
    `EXEC SQL: ...`, `EXEC DLI`, `grammar: does not parse`, `CALL CBLTDLI`, `<name>: no such item`, ..."""
    h = _LINE_NO.sub("", hole).strip()
    kind, _, why = h.partition(" ")
    t = _DTO_TYPE.search(why)
    why = _TAIL_PAREN.sub("", why).strip()  # the issue / slice / oracle_assumptions note in parentheses
    if kind == "EXEC" and why.startswith(("EXEC CICS", "CICS")):
        why = why.split(":", 1)[1].strip() if ":" in why else ""
        m = re.fullmatch(r"(?:EXEC CICS )?([A-Z][A-Z0-9 ]*?):? (?:option )?not modelled", why)
        if m:
            return "EXEC CICS " + m.group(1)
        return "EXEC CICS " + (_generic(why) or "(no reason given)") + (f" ({t.group(1)})" if t else "")
    if kind == "EXEC" and why.startswith("EXEC SQL"):
        return "EXEC SQL: " + _generic(why.split(":", 1)[-1].strip())
    if kind == "EXEC":
        return _generic(why)  # EXEC DLI, ...
    if kind == "HOLE":  # the statement parser's own holes: grammar gaps (#4462), unmodelled verbs
        if why in ("does not parse", "not parsed") or why.startswith("grammar node"):
            return "grammar: " + _generic(why)
        return _generic(why)
    # a map field, DIBSTAT, an undeclared host variable ...: one class whatever the name
    if re.fullmatch(r"[A-Z][\w-]*: (?:no such|undeclared) item", why):
        return "<name>: " + why.split(": ", 1)[1]
    if why.startswith(kind + " ") or re.match(r"[A-Z][\w-]*: ", why):  # CALL CALL X / MOVE ITEM: no such item
        return _generic(why)
    return _generic(f"{kind} {why}")


def error_key(error: str) -> str:
    """A program the translator refused whole -> its gap class: `missing copybook BAQRI`, `refused: ExprError: ...`."""
    m = re.search(r"\bCOPY\s+([A-Z0-9@#$_-]+)", error, re.I)
    if error.startswith(("CopyNotFound", "CopyAmbiguous")) and m:
        return f"missing copybook {m.group(1).upper()}" + (" (ambiguous)" if error.startswith("CopyAmbiguous") else "")
    etype, _, msg = error.partition(": ")
    msg = re.sub(r"^\S+\.\w+:\d+:\s*", "", msg)  # the member and line it stopped at
    fam = re.match(r"(macro-level CICS|CICS Assembler) not supported", msg)  # #5121: one gap per family, not per macro
    if fam:
        return f"refused: {fam.group(1)}"
    msg = re.sub(r"\s*\[[^\]]*\]", "", _AT_LINE.sub("", _PATH.sub("<path>", msg)))
    return f"refused: {etype}: {_generic(msg)}"[:120]


def gap_classes(r: dict[str, Any]) -> set[str]:
    """The distinct gap classes keeping one survey row from translating whole (empty: whole). A row that already
    carries `gap_classes` (an evidence report's `translation`, #4725) is read as it stands."""
    if "gap_classes" in r:
        return set(r["gap_classes"])
    if "error" in r:
        return {error_key(r["error"])}
    if "statements" not in r:
        return {"refused: no result"}
    return {gap_key(h) for h in r.get("holes", [])}


def cics_programs(roots: list[Path], extra: list[Path] | None = None) -> set[tuple[str, str]]:
    """(corpus, program) of every COBOL program with an EXEC CICS command (names only, as `usage` reads them), and of
    every CICS Assembler / macro-level assembler member (#5158: det_survey.assembler_rows, refused by name)."""
    from det_survey import assembler_rows

    from gitgalaxy.core.source_text import read_source

    out = set()
    for name, corpus in [*corpus_dirs(roots), *((d.name, d) for d in extra or [])]:
        for prog in corpus.rglob("*"):
            if (
                prog.is_file()
                and prog.suffix.lower() in PROGRAM_EXTS
                and is_program_path(prog.relative_to(corpus).parts)
            ):
                try:
                    if commands(read_source(prog).text):
                        out.add((name, prog.relative_to(corpus).as_posix()))
                except OSError:
                    continue
        out.update((name, r["program"]) for r in assembler_rows(corpus))
    return out


def blockers(rows: dict[tuple[str, str], dict[str, Any]], only: set[tuple[str, str]] | None = None) -> dict[str, Any]:
    """Rank every gap class by the programs fixing it would make translate WHOLE: `only` = programs for which it is
    the only gap class left (split burned / non-burned), `one_away` = programs it leaves one gap class from whole,
    `touched` = programs with it at all. A `refused` class stops the whole program: what fixing it reveals is not
    known yet, so its `only` count is an upper bound."""
    burned = burned_names()
    progs = {k: (is_burned(k[0], burned), gap_classes(r)) for k, r in rows.items() if only is None or k in only}
    stats: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    hist: dict[int, int] = defaultdict(int)
    for b, classes in progs.values():
        hist[len(classes)] += 1
        for g in classes:
            st, tag = stats[g], "burned" if b else "non_burned"
            st["touched"] += 1
            st[f"touched_{tag}"] += 1
            if len(classes) <= 2:
                which = "only" if len(classes) == 1 else "one_away"
                st[which] += 1
                st[f"{which}_{tag}"] += 1
    keys = ("only", "only_burned", "only_non_burned", "one_away", "one_away_burned", "one_away_non_burned",
            "touched", "touched_burned", "touched_non_burned")  # fmt: skip
    gaps: list[dict[str, Any]] = [
        {"gap": g, **{k: st.get(k, 0) for k in keys}, "refuses_program": g.startswith(REFUSES)}
        for g, st in stats.items()
    ]
    gaps.sort(key=lambda d: (-d["only"], -d["only_non_burned"], -d["one_away"], -d["touched"], d["gap"]))
    nb = [k for k, (b, _) in progs.items() if not b]
    return {
        "programs": len(progs),
        "non_burned": len(nb),
        "whole": sum(not g for _, g in progs.values()),
        "whole_non_burned": sum(not progs[k][1] for k in nb),
        "refused": sum(any(x.startswith(REFUSES) for x in g) for _, g in progs.values()),
        "histogram": {str(n): hist[n] for n in sorted(hist)},
        "gaps": gaps,
    }


def note_copy_members(res: dict[str, Any], n: int, not_programs: int = 0) -> None:
    """#7901: name the copy members the inventory listed and did not count (added only when there are some);
    #8112: the same for listings and duplicate PROGRAM-IDs."""
    if n:
        res["copy_members"] = n
    if not_programs:
        res["not_programs"] = not_programs


def non_burned_text(res: dict[str, Any]) -> str:
    """#6064: a --no-census run that counted no non-burned program (no local ones either) says `non-burned: not
    surveyed`, never `non-burned 0 / 0`."""
    if res.get("census_surveyed") is False and not res["non_burned"]:
        return "non-burned: not surveyed"
    return f"non-burned {res['whole_non_burned']} / {res['non_burned']}"


def format_blockers(res: dict[str, Any], where: str, top: int = 0) -> str:
    out = [f"# blockers in {where}: {res['scope']}",
           f"translated whole: {res['whole']} / {res['programs']} ({non_burned_text(res)}); refused whole (no statements translated): {res['refused']}"]  # fmt: skip
    if res.get("copy_members"):
        out.append(f"basis: {res['programs']} programs; {res['copy_members']} copy member(s) listed, not counted "
                   f"({COPY_MEMBER_REASON})")  # fmt: skip
    if res.get("not_programs"):
        out.append(f"basis: {res['not_programs']} compile listing / expanded copy / duplicate PROGRAM-ID file(s) listed, "
                   "not counted")  # fmt: skip
    if res.get("cics_programs_not_surveyed"):
        out.append(
            f"CICS programs with no survey row: {res['cics_programs_not_surveyed']} (a corpus left out of the run?)"
        )
    out.append("distinct gap classes per program: " + ", ".join(f"{n}: {c}" for n, c in res["histogram"].items()))
    out.append(f"\n{'only gap (B/NB)':>16} {'one away (B/NB)':>16} {'touched':>8}  gap  (* = refuses the whole program: "
               f"its count is an upper bound; `--unmask GAP` shows what it hides)")  # fmt: skip
    for g in res["gaps"][: top or None]:
        out.append(f"{g['only']:>6} ({g['only_burned']:>2}/{g['only_non_burned']:>2}) {g['one_away']:>6} "
                   f"({g['one_away_burned']:>2}/{g['one_away_non_burned']:>2}) {g['touched']:>8}  "
                   f"{'*' if g['refuses_program'] else ' '}{g['gap'][:110]}")  # fmt: skip
    return "\n".join(out)


def cmd_blockers(args: argparse.Namespace) -> int:
    if args.generated:  # the nightly ranking published on the generated branch (#4863)
        res = json.loads(read_generated(f"{GENERATED_DIR}/blockers.json"))
        meta = json.loads(read_generated(f"{GENERATED_DIR}/meta.json"))
        where = f"nightly {meta['sha'][:12]} ({meta['scope']}, surveyed {meta['surveyed_utc']})"
        if args.json:
            print(json.dumps(res, indent=1))
            return 0
        print(format_blockers(res, where, args.top))
        return 0
    if args.baseline:
        d, label = baseline_dir(args), "before"
        if args.unmask:
            only = None if args.all_programs else {tuple(p) for p in json.loads((d / "cics_programs.json").read_text())}
            slug = re.sub(r"[^a-z0-9]+", "-", args.unmask.lower()).strip("-")[:60]
            return cmd_unmask(args, d, label, only, d / "unmask" / slug)  # type: ignore[arg-type]
        res = baseline_blockers(d, args.all_programs)
        where = f"baseline {d.name[:12]} ({json.loads((d / 'meta.json').read_text())['scope']})"
    else:
        if args.dir is None:
            raise SystemExit("blockers needs a survey DIR or --baseline")
        rows = load_surveys(args.dir, args.label)
        if not rows:
            raise SystemExit(f"no {args.label}-*/survey.json under {args.dir} (run `cics_census.py survey --out "
                             f"{args.dir} --label {args.label}` first)")  # fmt: skip
        only = None if args.all_programs else cics_programs(roots_from(args, strict=True))
        if args.unmask:
            return cmd_unmask(args, args.dir, args.label, only, args.dir / f"unmask-{args.label}")
        res = blockers(rows, only)
        res["scope"] = "every surveyed program" if only is None else "programs with an EXEC CICS command"
        res["census_surveyed"] = not args.no_census
        if only is not None:
            res["cics_programs_not_surveyed"] = len(only - set(rows))
        note_copy_members(
            res, len(load_copy_members(args.dir, args.label)), len(load_not_programs(args.dir, args.label))
        )
        where = f"{args.dir}/{args.label}-*"
    if args.json:
        print(json.dumps(res, indent=1))
        return 0
    print(format_blockers(res, where, args.top))
    return 0


# ---- the baseline cache (#4270): one before-survey per main SHA, shared by every agent ---------------------------
CACHE = "census-cache"
SNAPSHOT_PATHS = ("gitgalaxy", "tests/tools", "pyproject.toml")  # what det_survey needs from the surveyed commit
HISTORY = REPO / "docs" / "language_status" / "blockers_history.jsonl"
# #4863: the nightly baseline (blockers.txt / .json / meta.json) and its history are published to the `generated` branch by
# evidence-refresh.yml (one survey a night), not committed on main. The per-slice HISTORY above stays on main as the seed.
GENERATED_DIR = "docs/language_status/blockers"
GENERATED_FILES = ("blockers.txt", "blockers.json", "meta.json")
GENERATED_HISTORY = f"{GENERATED_DIR}/blockers_history.jsonl"
# #6064: the LOCAL census series (tests/tools/census_nightly.py): one line per main SHA, census repos included, counts only
GENERATED_CENSUS_HISTORY = f"{GENERATED_DIR}/census_history.jsonl"
# #8077: the blind-trial series (`--blind-root`): its own cache and its own generated file, never mixed with the census
BLIND_CACHE = "blind-cache"
GENERATED_BLIND_HISTORY = f"{GENERATED_DIR}/blind_history.jsonl"


def _git(*argv: str) -> str:
    res = subprocess.run(["git", "-C", str(REPO), *argv], capture_output=True, text=True, check=False)  # noqa: S603, S607
    if res.returncode:
        raise SystemExit(f"git {' '.join(argv)} failed: {res.stderr.strip()[:300]}")
    return res.stdout.strip()


def resolve_sha(sha: str | None, fetch: bool = False) -> str:
    """The full commit SHA of `sha`, default origin/main (fetched first when `fetch`; a failed fetch is a warning)."""
    if sha is None and fetch:
        res = subprocess.run(["git", "-C", str(REPO), "fetch", "-q", "origin", "main"],  # noqa: S603, S607
                             capture_output=True, text=True, check=False)  # fmt: skip
        if res.returncode:
            print(f"warning: git fetch origin main failed ({res.stderr.strip()[:200]}): using the local origin/main",
                  file=sys.stderr)  # fmt: skip
    return _git("rev-parse", "--verify", f"{sha or 'origin/main'}^{{commit}}")


def scratch_root(arg: Path | None) -> Path:
    import equivalence_env

    return equivalence_env.scratch_root(arg)


def cache_dir(root: Path, sha: str, blind: bool = False) -> Path:
    return root / (BLIND_CACHE if blind else CACHE) / sha


@contextlib.contextmanager
def _locked(path: Path) -> Iterator[None]:
    """An exclusive lock on `path` (another agent surveying the same SHA waits, then finds the cache)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        try:
            import fcntl
        except ImportError:  # Windows: no shared box there
            yield
            return
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def snapshot(sha: str, dest: Path) -> Path:
    """The surveyed commit's translator and survey tools (SNAPSHOT_PATHS of `sha`), unpacked at `dest`."""
    if (dest / "tests" / "tools" / "det_survey.py").is_file():
        return dest
    import tarfile
    import tempfile

    tmp = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as td:
        tar = Path(td) / "src.tar"
        _git("archive", "--format=tar", "-o", str(tar), sha, *SNAPSHOT_PATHS)
        with tarfile.open(tar) as tf:
            tf.extractall(tmp, filter="data")  # noqa: S202 (our own git archive)
    tmp.rename(dest)
    return dest


def run_det_survey(out: Path, label: str, runs: list[tuple[str, Path, list[str]]], *, jobs: int = 4,
                   compile_ports: bool = False, src: Path = REPO, extra: list[str] | None = None,
                   programs: dict[str, list[str]] | None = None) -> int:  # fmt: skip
    """det_survey.py (from `src`: this checkout, or a commit's snapshot) once per run into OUT/<label>-<suffix>.
    `programs`: suffix -> the only programs that run surveys (det_survey --program; #11407's estate run)."""
    import pr_gates

    env = pr_gates.environment(e2e=True)
    env["PYTHONPATH"] = str(src)
    out.mkdir(parents=True, exist_ok=True)
    rc = 0
    for suffix, root, names in runs:
        work = out / f"{label}-{suffix}"
        argv = [
            sys.executable,
            str(src / "tests" / "tools" / "det_survey.py"),
            "--work",
            str(work),
            "--jobs",
            str(jobs),
        ]
        argv += [] if compile_ports else ["--no-compile"]
        for n in names:
            argv += ["--corpus", n]
        for prog in (programs or {}).get(suffix, []):
            argv += ["--program", prog]
        argv += extra or []
        log = out / f"{label}-{suffix}.log"
        print(f"{label}-{suffix}: {len(names)} corpora from {root} -> {work} (log {log})", flush=True)
        with log.open("wb") as fh:
            res = subprocess.run(argv, cwd=src, env=dict(env, GITGALAXY_MAINFRAME_CORPORA=str(root)),  # noqa: S603
                                 stdout=fh, stderr=subprocess.STDOUT, check=False)  # fmt: skip
        if res.returncode or not (work / "survey.json").is_file():
            print(f"  det_survey exited {res.returncode} (survey.json written: {(work / 'survey.json').is_file()}): "
                  f"see {log}", file=sys.stderr)  # fmt: skip
            rc = 1
    (out / f"{label}-runs.json").write_text(json.dumps({s: str(r) for s, r, _ in runs}, indent=1) + "\n",
                                            encoding="utf-8")  # fmt: skip
    return rc


def baseline_census(args: argparse.Namespace, root: Path) -> Path | None:
    """The census clones a baseline surveys: --census-corpora, $CICS_CENSUS_CORPORA, else the provisioned
    <root>/census (equivalence_env.py --provision); None with --no-census."""
    if args.no_census:
        return None
    provisioned = root / "census"
    arg = args.census_corpora or (None if os.environ.get(CENSUS_ENV) else provisioned if provisioned.is_dir() else None)
    return census_root(arg, required=True, strict=True)


def cmd_survey_blind_baseline(args: argparse.Namespace) -> int:
    """#8077: `survey --baseline --blind-root DIR`: the blind estate alone, at --sha, into <root>/blind-cache/<sha>.
    Same translator snapshot and det_survey as the census baseline; meta.json says `blind` and never `census`."""
    root = scratch_root(args.root)
    sha = resolve_sha(args.sha, fetch=not args.no_fetch)
    d = cache_dir(root, sha, blind=True)
    blind = blind_root(args.blind_root)
    with _locked(d.parent / f"{sha}.lock"):
        if (d / "meta.json").is_file() and not args.force:
            print(f"blind baseline {sha[:12]} already surveyed: nothing to do (--force surveys it again)")
            return 0
        for p in d.glob("before-*"):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        for name in ("meta.json", "cics_programs.json", "blockers.json", "blockers.txt"):
            (d / name).unlink(missing_ok=True)
        start = time.time()
        src = snapshot(sha, d / "src")
        runs = blind_runs(blind, args.corpus)
        print(f"blind baseline {sha[:12]}: surveying with that commit's translator", flush=True)
        rc = run_det_survey(d, "before", runs, jobs=args.jobs, compile_ports=args.compile, src=src)
        if rc:
            print(
                f"blind baseline {sha[:12]}: a survey run failed; the cache is left incomplete: rerun", file=sys.stderr
            )
            return rc
        progs = sorted(cics_programs([blind], None))
        (d / "cics_programs.json").write_text(json.dumps([list(p) for p in progs], indent=0) + "\n", encoding="utf-8")
        scope = "blind estate (counts only)"
        meta = {"sha": sha, "surveyed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scope": scope,
                "census": False, "blind": True, "crucible": False, "seconds": round(time.time() - start),
                "runs": {s_: {"corpora": len(names)} for s_, _, names in runs},
                "translator": f"git archive {sha} ({', '.join(SNAPSHOT_PATHS)})"}  # fmt: skip
        res = baseline_blockers(d, census=False)
        (d / "blockers.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")  # last: marks it complete
    print(
        f"blind baseline {sha[:12]} surveyed in {meta['seconds']}s (counts only; the survey stays under the scratch root)"
    )
    return 0


def cmd_survey_baseline(args: argparse.Namespace) -> int:
    if args.blind_root:
        return cmd_survey_blind_baseline(args)
    root = scratch_root(args.root)
    sha = resolve_sha(args.sha, fetch=not args.no_fetch)
    d = cache_dir(root, sha)
    mainframe = mainframe_root(args.corpora)
    census = baseline_census(args, root)
    crucible = args.crucible
    if crucible is not None and not crucible.is_dir():
        raise SystemExit(f"--crucible {crucible} is not a directory")
    estate = args.estate_crucible
    estate_progs = estate_survey_programs(estate) if estate is not None else []
    with _locked(d.parent / f"{sha}.lock"):
        meta_file = d / "meta.json"
        if meta_file.is_file() and not args.force:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if (meta.get("census") != (census is not None) or meta.get("crucible", False) != (crucible is not None)
                    or meta.get("estate_crucible", False) != (estate is not None)):  # fmt: skip
                print(f"baseline {sha[:12]} is cached at {d} surveyed {meta.get('scope')}, but this run asks for "
                      f"{'burned + census' if census else 'no census'}"
                      f"{' + cics-crucible' if crucible else ''}{' + ' + ESTATE_SCOPE if estate else ''}: pass "
                      "--force to survey it again",
                      file=sys.stderr)  # fmt: skip
                return 2
            print(f"baseline {sha[:12]} already surveyed ({meta.get('scope')}, {meta.get('surveyed_utc')}): {d} -- "
                  f"nothing to do")  # fmt: skip
            print(format_blockers(baseline_blockers(d), f"baseline {sha[:12]}", top=args.top or 10))
            return 0
        if args.force:
            for p in d.glob("before-*"):
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            for name in ("meta.json", "cics_programs.json", "blockers.json", "blockers.txt"):
                (d / name).unlink(missing_ok=True)
        start = time.time()
        src = snapshot(sha, d / "src")
        runs = survey_runs(mainframe, census, None, args.corpus, crucible, estate)
        print(f"baseline {sha[:12]}: surveying with that commit's translator ({src})", flush=True)
        rc = run_det_survey(d, "before", runs, jobs=args.jobs, compile_ports=args.compile, src=src,
                            programs={"estate": estate_progs} if estate is not None else None)  # fmt: skip
        if rc:
            print(f"baseline {sha[:12]}: a survey run failed; the cache is left incomplete (no meta.json): rerun",
                  file=sys.stderr)  # fmt: skip
            return rc
        roots = [mainframe, *([census] if census else [])]
        found = cics_programs(roots, [crucible] if crucible else None)
        if estate is not None:  # #11407: only the level apps' programs, never the rest of estate-crucible
            wanted = set(estate_progs)
            found |= {(n, p) for n, p in cics_programs([], [estate]) if p in wanted}
        progs = sorted(found)
        (d / "cics_programs.json").write_text(json.dumps([list(p) for p in progs], indent=0) + "\n", encoding="utf-8")
        scope = "burned + local + census corpora" if census else "burned + local corpora (no census)"
        scope += " + cics-crucible" if crucible else ""
        scope += f" + {ESTATE_SCOPE}" if estate else ""
        meta = {"sha": sha, "surveyed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scope": scope,
                "census": census is not None, "crucible": crucible is not None,
                **({"estate_crucible": True, "estate_programs": estate_progs} if estate is not None else {}),
                "seconds": round(time.time() - start),
                "runs": {s: {"root": str(r), "corpora": names} for s, r, names in runs},
                "translator": f"git archive {sha} ({', '.join(SNAPSHOT_PATHS)})"}  # fmt: skip
        res = baseline_blockers(d, census=census is not None)
        (d / "blockers.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        text = format_blockers(res, f"baseline {sha[:12]} ({scope})")
        (d / "blockers.txt").write_text(text + "\n", encoding="utf-8")
        (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")  # last: marks it complete
    print(f"baseline {sha[:12]} surveyed in {meta['seconds']}s: {d}")
    print("\n".join(text.splitlines()[: 4 + (args.top or 10)]))
    return 0


def baseline_blockers(d: Path, all_programs: bool = False, census: bool | None = None) -> dict[str, Any]:
    rows = load_surveys(d, "before")
    only = None if all_programs else {tuple(p) for p in json.loads((d / "cics_programs.json").read_text())}
    res = blockers(rows, only)  # type: ignore[arg-type]
    res["scope"] = "every surveyed program" if only is None else "programs with an EXEC CICS command"
    if census is None:  # (meta.json is written last: a fresh survey passes the flag)
        census = bool(json.loads((d / "meta.json").read_text(encoding="utf-8")).get("census"))
    res["census_surveyed"] = census
    if only is not None:
        res["cics_programs_not_surveyed"] = len(only - set(rows))
    note_copy_members(res, len(load_copy_members(d, "before")), len(load_not_programs(d, "before")))
    return res


def baseline_dir(args: argparse.Namespace) -> Path:
    """The cached baseline of --sha (default origin/main, not fetched); a clear error naming the cached ones."""
    root = scratch_root(args.root)
    sha = resolve_sha(args.sha)
    d = cache_dir(root, sha)
    if not (d / "meta.json").is_file():
        have = sorted((p for p in (root / CACHE).glob("*/meta.json")), key=lambda p: -p.stat().st_mtime)
        listed = ", ".join(p.parent.name[:12] for p in have[:5]) or "none"
        raise SystemExit(f"no baseline for {sha[:12]} under {root / CACHE} (cached: {listed}): run "
                         f"`cics_census.py survey --baseline` first (or pass --sha)")  # fmt: skip
    return d


# ---- --unmask: what a whole-program refusal hides (a what-if, never a translation) -------------------------------
# a gap class (error_key) -> the det translator's refusal check a survey may switch off (det.source.UNMASKABLE)
UNMASK_CHECKS = (
    (re.compile(r"source defect: source text past column", re.I), "cut-literal"),
    (re.compile(r"several programs in one source", re.I), "several-programs"),
    (re.compile(r"national / DBCS|national letter|IDMS DML|DECIMAL-POINT IS COMMA|control character", re.I),
     "unmodelled"),
    (re.compile(r"^missing copybook \S+$"), "missing-copybook"),  # not an ambiguous one: that member exists twice
)  # fmt: skip


def unmask_check(gap: str) -> str | None:
    return next((check for rx, check in UNMASK_CHECKS if rx.search(gap)), None)


def load_runs(d: Path, label: str) -> dict[str, dict[tuple[str, str], dict[str, Any]]]:
    """{run suffix: {(corpus, program): row}} of DIR/<label>-<suffix>/survey.json."""
    out: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
    for f in sorted(d.glob(f"{label}-*/survey.json")):
        suffix = f.parent.name[len(label) + 1 :]
        out[suffix] = {
            (c, r["program"]): r
            for c, rows in json.loads(f.read_text(encoding="utf-8")).items()
            for r in rows
            if "copy_member" not in r and "not_program" not in r  # #7901, #8112: no program
        }
    return out


def unmask_targets(runs: dict[str, dict[tuple[str, str], dict[str, Any]]], gap: str) -> tuple[list[str], str]:
    """(the refusing gap classes `gap` names, the one check behind them). Exact first, else a case-insensitive
    substring; every class must map to the same check. SystemExit (2) with the candidates otherwise."""
    gap = gap.strip().lstrip("*").strip()
    refusing = sorted({error_key(r["error"]) for rows in runs.values() for r in rows.values() if "error" in r})
    keys = [g for g in refusing if g == gap] or [g for g in refusing if gap.lower() in g.lower()]
    if not keys:
        import gap_prevalence as gp  # lazy: gap_prevalence imports this module

        raise SystemExit("no whole-program refusal (a `*` row) matches " + repr(gap) + "; the refusing gaps are "
                         "(census names scrubbed):\n  " + "\n  ".join(sorted({gp.scrub_key(g) for g in refusing})))  # fmt: skip
    checks = {unmask_check(k) for k in keys}
    if checks == {None}:
        names = ", ".join(k for k in keys if unmask_check(k) is None)
        raise SystemExit(f"no survey-mode switch for {names}: the det translator can lift only these refusal checks "
                         f"in a what-if (det.source.UNMASKABLE): {', '.join(c for _, c in UNMASK_CHECKS)}")  # fmt: skip
    if len(checks) > 1:
        raise SystemExit(f"{gap!r} matches gaps behind different checks ({', '.join(sorted(map(str, checks)))}; None: "
                         "no switch): "
                         "name one of them:\n  " + "\n  ".join(keys))  # fmt: skip
    return keys, checks.pop()  # type: ignore[return-value]


def unmask_report(before: dict[tuple[str, str], dict[str, Any]], after: dict[tuple[str, str], dict[str, Any]],
                  keys: list[str], check: str, only: set[tuple[str, str]] | None) -> dict[str, Any]:  # fmt: skip
    """The what-if as counts. A burned program keeps its row; a non-burned (census) one is an aggregate under an opaque
    `census-<hash>` label with every gap key through `gap_prevalence.scrub_key`: no repo or program name, no error text
    (blind-estate rule: census repos are counted by tools only)."""
    import gap_prevalence as gp  # lazy: gap_prevalence imports this module

    burned = burned_names()
    hidden: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    programs: list[dict[str, Any]] = []
    census: dict[str, dict[str, Any]] = {}
    for k in sorted(before):
        r = after.get(k)
        b = is_burned(k[0], burned)
        classes = sorted(gap_classes(r)) if r is not None else ["(not re-surveyed)"]
        if not b:
            classes = sorted({gp.scrub_key(g) for g in classes})
        for g in classes:
            hidden[g]["programs"] += 1
            hidden[g]["burned" if b else "non_burned"] += 1
        is_whole, refused = whole(r), r is not None and "error" in r
        if b:
            programs.append({"corpus": k[0], "program": k[1], "burned": True, "cics": only is None or k in only,
                             "after": describe(r), "whole": is_whole, "gaps": classes,
                             "still_refused": refused})  # fmt: skip
        else:
            c = census.setdefault(gp.census_label(k[0]), {"label": gp.census_label(k[0]), "programs": 0,
                                                          "would_be_whole": 0, "still_refused": 0})  # fmt: skip
            c["programs"] += 1
            c["would_be_whole"] += is_whole
            c["still_refused"] += refused
    gaps: list[dict[str, Any]] = [{"gap": g, **v} for g, v in hidden.items()]
    gaps.sort(key=lambda d: (-d["programs"], d["gap"]))
    n_whole_nb = sum(c["would_be_whole"] for c in census.values())
    return {"what_if": True, "note": "WHAT-IF, NOT A TRANSLATION: one refusal check was switched off in survey mode",
            "gap": sorted({gp.scrub_key(g) for g in keys}), "check": check, "programs": len(before),
            "non_burned": len(before) - len(programs),
            "would_be_whole": sum(p["whole"] for p in programs) + n_whole_nb,
            "would_be_whole_non_burned": n_whole_nb,
            "still_refused": sum(p["still_refused"] for p in programs) + sum(c["still_refused"] for c in census.values()),
            "hidden_gaps": gaps, "per_program": programs,
            "census": sorted(census.values(), key=lambda c: c["label"])}  # fmt: skip


def format_unmask(res: dict[str, Any], where: str) -> str:
    out = [f"# WHAT-IF, NOT A TRANSLATION -- {' | '.join(res['gap'])}",
           f"# refusal check `{res['check']}` switched off in survey mode only (det.source.survey_unmask; "
           f"translator: {where})",
           f"programs it refuses whole: {res['programs']} (non-burned {res['non_burned']})",
           f"would translate whole with it lifted: {res['would_be_whole']} (non-burned "
           f"{res['would_be_whole_non_burned']}); still refused by another check: {res['still_refused']}",
           "", f"{'programs':>8} {'B/NB':>7}  gap hidden behind it"]  # fmt: skip
    out += [f"{g['programs']:>8} {g.get('burned', 0):>3}/{g.get('non_burned', 0):<3}  {g['gap'][:110]}"
            for g in res["hidden_gaps"]]  # fmt: skip
    out += ["", "per burned program (what-if):"]
    out += [f"  B   {p['corpus'][:30]:<30} {Path(p['program']).stem:<12} refused -> "
            f"{p['after']}{'  WHOLE' if p['whole'] else ''}" for p in res["per_program"]]  # fmt: skip
    out += ["", "non-burned (census: counts only, opaque labels):"]
    out += [f"  NB  {c['label']:<14} programs {c['programs']}, would be whole {c['would_be_whole']}, "
            f"still refused {c['still_refused']}" for c in res.get("census", [])]  # fmt: skip
    return "\n".join(out)


def cmd_unmask(args: argparse.Namespace, d: Path, label: str, only: set[tuple[str, str]] | None,
               out: Path) -> int:  # fmt: skip
    runs = load_runs(d, label)
    keys, check = unmask_targets(runs, args.unmask)
    roots_file = d / f"{label}-runs.json"
    roots: dict[str, str] = json.loads(roots_file.read_text(encoding="utf-8")) if roots_file.is_file() else {}
    if (d / "meta.json").is_file():
        roots |= {s: v["root"] for s, v in json.loads((d / "meta.json").read_text(encoding="utf-8"))["runs"].items()}
    shutil.rmtree(out, ignore_errors=True)
    before: dict[tuple[str, str], dict[str, Any]] = {}
    plan: list[tuple[str, Path, list[str], list[str]]] = []
    for suffix, rows in runs.items():
        hit = {k: r for k, r in rows.items() if "error" in r and error_key(r["error"]) in keys
               and (only is None or k in only)}  # fmt: skip
        if not hit:
            continue
        if suffix not in roots:
            raise SystemExit(f"which corpora root {label}-{suffix} was surveyed from is not recorded ({roots_file}): "
                             f"re-run its survey with this tool")  # fmt: skip
        before |= hit
        plan.append((suffix, Path(roots[suffix]), sorted({c for c, _ in hit}), sorted({p for _, p in hit})))
    if not before:
        raise SystemExit(f"no {'CICS ' if only is not None else ''}program is refused by {' | '.join(keys)}")
    rc = 0
    for suffix, root, corpora, progs in plan:
        extra = ["--unmask", check, "--estate-from", str(d / f"{label}-{suffix}")]
        for p in progs:
            extra += ["--program", p]
        rc |= run_det_survey(out, "whatif", [(suffix, root, corpora)], extra=extra)
    after = load_surveys(out, "whatif")
    res = unmask_report(before, after, keys, check, only)
    head = _git("rev-parse", "--short=12", "HEAD")
    (out / "whatif.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=1))
    else:
        print(format_unmask(res, f"this checkout {head}"))
        print(f"\n(what-if rows: {out}/whatif-*/survey.json)")
    return rc


# ---- history: the whole counts per merged slice -------------------------------------------------------------------
def history_entry(res: dict[str, Any], sha: str, date: str, pr: int, note: str | None, scope: str) -> dict[str, Any]:
    total, nb = res["programs"], res["non_burned"]
    w, wnb = res["whole"], res["whole_non_burned"]
    top = [{k: g[k] for k in ("gap", "only", "only_burned", "only_non_burned", "refuses_program")}
           for g in res["gaps"][:5]]  # fmt: skip
    entry = {"pr": pr, "main_sha": sha, "date": date, "whole": w, "total": total, "whole_burned": w - wnb,
             "total_burned": total - nb, "whole_non_burned": wnb, "total_non_burned": nb,
             "refused_whole": res["refused"], "top_gaps": top, "scope": scope}  # fmt: skip
    if res.get("census_surveyed") is False and not nb:  # #6064: not 0 / 0 -- the census was not surveyed
        entry |= {"whole_non_burned": None, "total_non_burned": None, "census_surveyed": False}
    if res.get("copy_members"):
        entry["copy_members"] = res["copy_members"]
    if res.get("not_programs"):
        entry["not_programs"] = res["not_programs"]
    if note:
        entry["note"] = note
    return entry


def read_history(path: Path = HISTORY) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def nb_cell(e: dict[str, Any]) -> str:
    return "not surveyed" if e.get("total_non_burned") is None else f"{e['whole_non_burned']}/{e['total_non_burned']}"


def cmd_history(args: argparse.Namespace) -> int:
    path = args.file or HISTORY
    if args.action == "show":
        if args.generated:  # the nightly series published by evidence-refresh.yml (#4863)
            series = {"census": GENERATED_CENSUS_HISTORY, "blind": GENERATED_BLIND_HISTORY}.get(
                args.series, GENERATED_HISTORY
            )
            rows = [json.loads(ln) for ln in read_generated(series).splitlines() if ln.strip()]
        else:
            rows = read_history(path)
        if args.json:
            print(json.dumps(rows, indent=1))
            return 0
        print(f"{'date':<10} {'PR':>6} {'main SHA':<10} {'whole':>9} {'burned':>7} {'non-burned':>10} {'refused':>7}"
              f"  top gap")  # fmt: skip
        for e in rows:
            top = e["top_gaps"][0]["gap"] if e.get("top_gaps") else "-"
            ref = "?" if e.get("refused_whole") is None else e["refused_whole"]
            print(f"{e['date'][:10]:<10} {('#' + str(e['pr'])) if e['pr'] else 'nightly':>6} {e['main_sha'][:9]:<10} "
                  f"{e['whole']:>4}/{e['total']:<4} {e['whole_burned']:>3}/{e['total_burned']:<3} "
                  f"{nb_cell(e):>10} {ref!s:>7}  {top[:70]}"
                  f"{'  (note)' if e.get('note') else ''}")  # fmt: skip
        return 0
    if args.pr is None and not args.nightly:
        raise SystemExit("history append needs --pr N (the merged slice), or --nightly")
    return append_history(path, baseline_dir(args), 0 if args.nightly else args.pr, args.note, args.nightly)


def append_history(path: Path, d: Path, pr: int, note: str | None, nightly: bool = False) -> int:
    """One history line from the baseline in `d`. A slice line is keyed (pr, SHA); a nightly line (pr 0) by SHA alone."""
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    sha = meta["sha"]
    rows = read_history(path)
    if any(e["main_sha"] == sha and (nightly and e["pr"] == 0 or e["pr"] == pr) for e in rows):
        what = "a nightly line" if nightly else f"#{pr}"
        print(f"history already has {what} at {sha[:12]}: nothing appended", file=sys.stderr)
        return 2
    stamp = _git("show", "-s", "--format=%ct", sha)
    date = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(stamp))) if stamp.isdigit() else stamp
    entry = history_entry(baseline_blockers(d), sha, date, pr, note, meta["scope"])
    if nightly:
        entry["nightly"] = True
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"appended to {path}: {'nightly' if nightly else '#' + str(pr)} {sha[:12]} whole {entry['whole']}/"
          f"{entry['total']} (non-burned {nb_cell(entry)}), refused whole "
          f"{entry['refused_whole']}")  # fmt: skip
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    """Lay the baseline of --sha into a checkout of the `generated` branch (#4863): blockers.txt / .json / meta.json and
    one nightly history line, seeded from main's per-slice history when the branch has none. Counts and names only."""
    d = baseline_dir(args)
    out = args.into / GENERATED_DIR
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    if meta.get("census"):
        raise SystemExit(
            "publish: this baseline includes the census repos; only the burned / pinned scope is published"
        )
    hist = args.into / GENERATED_HISTORY
    if not hist.is_file() and HISTORY.is_file():
        shutil.copyfile(HISTORY, hist)
    for name in GENERATED_FILES:
        shutil.copyfile(d / name, out / name)
    rc = append_history(hist, d, 0, args.note, nightly=True)
    return 0 if rc in (0, 2) else rc  # 2: this SHA is already in the series (a rerun)


def read_generated(path: str) -> str:
    """A file of the published `generated` branch, through the shared reader (#4963; it fetches the tip itself). These
    files have no committed copy on main, so a branch or file that is not published yet is an error, not a fallback."""
    try:
        data = generated_branch.read_published(path, REPO)
    except RuntimeError as e:
        raise SystemExit(f"cannot read the generated branch: {e}") from e
    if data is None:
        raise SystemExit(f"{path} is not published on the generated branch (evidence-refresh.yml writes it nightly)")
    return data.decode("utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--corpora", type=Path, help="the burned / local corpora root (default: "
                        "$GITGALAXY_MAINFRAME_CORPORA, else <main checkout>/.mainframe_corpora)")  # fmt: skip
    common.add_argument("--census-corpora", type=Path, help=f"the non-burned census clones (default: ${CENSUS_ENV})")
    common.add_argument("--no-census", action="store_true", help="count without the census corpora")
    common.add_argument("--all-options", action="store_true", help="keep RESP / RESP2 / NOHANDLE among the options")
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--root", type=Path, help="the shared scratch root holding census-cache/ (default: $GG_SCRATCH, "
                      "else <worktrees dir>/_shared-scratch)")  # fmt: skip
    base.add_argument("--sha", help="the baseline commit (default: origin/main)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("usage", parents=[common], help="option names per program and totals")
    u.add_argument("verbs", nargs="+", metavar="VERB", help='e.g. ASSIGN, START, "SEND TEXT" (or SEND-TEXT)')
    u.add_argument("--json", action="store_true")
    u.add_argument("--pli", action="store_true", help="also count PL/I programs (flagged; the det translator takes "
                   "COBOL only)")  # fmt: skip
    s = sub.add_parser("survey", parents=[common, base], help="det_survey.py over the burned and non-burned corpora")
    s.add_argument("--out", type=Path, help="the survey directory (not with --baseline)")
    s.add_argument("--baseline", action="store_true", help="survey --sha (origin/main) once into the shared cache")
    s.add_argument("--no-fetch", action="store_true", help="--baseline: do not fetch origin/main first")
    s.add_argument("--force", action="store_true", help="--baseline: survey a cached SHA again")
    s.add_argument("--top", type=int, default=0, help="--baseline: gaps printed (default 10)")
    s.add_argument("--label", default="before", help="before | after (the run directory prefix)")
    s.add_argument("--verb", nargs="+", help="only the corpora where a program uses one of these")
    s.add_argument("--corpus", nargs="+", help="only these corpus names")
    s.add_argument("--compile", action="store_true", help="also compile each port (det_survey without --no-compile)")
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--blind-root", type=Path, help="#8077: survey ONLY this blind-estate root (a trial's per-merge "
                   "measurement); its own cache and series, counts only, never with the census or burned corpora")  # fmt: skip
    s.add_argument(
        "--crucible", type=Path, help="--baseline: also survey this cics-crucible checkout as a burned corpus (#5054)"
    )
    s.add_argument("--estate-crucible", type=Path, help="--baseline: also survey this estate-crucible checkout's Open "
                   f"World level apps ({', '.join(ESTATE_CRUCIBLE_APPS)}) as the burned corpus "
                   f"{ESTATE_CRUCIBLE_CORPUS}, L1-L4 only (#11407); the directory must be named so")  # fmt: skip
    c = sub.add_parser("compare", parents=[common, base], help="before / after table of the programs using the verb")
    c.add_argument("dir", type=Path)
    c.add_argument("--verb", nargs="+", required=True)
    c.add_argument("--before", default="before")
    c.add_argument("--after", default="after")
    c.add_argument("--json", action="store_true")
    c.add_argument("--before-baseline", action="store_true", help="the before rows from the cached baseline of --sha "
                   "(survey --baseline), the after rows from DIR")  # fmt: skip
    k = sub.add_parser("blockers", parents=[common, base], help="rank every gap by the programs fixing it makes whole")
    k.add_argument("dir", type=Path, nargs="?", help="a survey directory (or --baseline)")
    k.add_argument("--baseline", action="store_true", help="the cached baseline of --sha (survey --baseline)")
    k.add_argument("--generated", action="store_true", help="the nightly ranking published on origin/generated "
                   "(blockers.json there; fetched first)")  # fmt: skip
    k.add_argument("--unmask", metavar="GAPKEY", help="WHAT-IF: re-translate the programs this whole-program refusal "
                   "(a `*` row; a unique substring will do) refuses, with its check off; report what it hides")  # fmt: skip
    k.add_argument("--label", default="before", help="the survey run prefix (DIR/<label>-*/survey.json)")
    k.add_argument("--all-programs", action="store_true", help="every surveyed program, not only the CICS ones "
                   "(then no corpora are read)")  # fmt: skip
    k.add_argument("--top", type=int, default=0, help="print only the first N gaps (default: all)")
    k.add_argument("--json", action="store_true")
    h = sub.add_parser("history", parents=[base], help="the whole counts per merged slice (blockers_history.jsonl)")
    h.add_argument("action", choices=["append", "show"])
    h.add_argument("--pr", type=int, help="append: the merged PR")
    h.add_argument("--nightly", action="store_true", help="append: a nightly line (no PR; one per SHA)")
    h.add_argument("--generated", action="store_true", help="show: the nightly series on origin/generated "
                   "(blockers_history.jsonl there; fetched first)")  # fmt: skip
    h.add_argument("--series", choices=["nightly", "census", "blind"], default="nightly", help="show --generated: the CI "
                   "nightly series, or the local census series (census_nightly.py, #6064)")  # fmt: skip
    h.add_argument("--note", help="append: a note (e.g. what the survey left out)")
    h.add_argument("--file", type=Path, help=f"the history file (default {HISTORY.relative_to(REPO)})")
    h.add_argument("--json", action="store_true")
    ck = sub.add_parser("check", parents=[base], help="HEAD vs the cached origin/main baseline, with the census, counts "
                        "only (#7961)")  # fmt: skip
    ck.add_argument("--corpora", type=Path, help="the burned / local corpora root (as survey)")
    ck.add_argument(
        "--census-corpora", type=Path, help=f"the census clones (default: ${CENSUS_ENV}, else <root>/census)"
    )
    ck.add_argument("--jobs", type=int, default=2)
    ck.add_argument("--force", action="store_true", help="run although box_status.py does not say GREEN")
    ck.set_defaults(no_census=False)
    pf = sub.add_parser("preflight", parents=[base], help="counts-only checks before a blind trial: copy members, "
                        "unknown copybook prefixes, gap owners open, census dir, T0 SHA (#7964)")  # fmt: skip
    pf.add_argument(
        "--census-corpora", type=Path, help=f"the census clones (default: ${CENSUS_ENV}, else <root>/census)"
    )
    pf.add_argument("--t0", help="the T0 SHA (default: the sha in <root>/census-t0.json)")
    pf.set_defaults(no_census=False)
    pub = sub.add_parser("publish", parents=[base], help="lay the baseline + a nightly history line into a checkout of "
                         "the generated branch (evidence-refresh.yml, #4863)")  # fmt: skip
    pub.add_argument("--into", type=Path, required=True, help="the checkout of the `generated` branch")
    pub.add_argument("--note", help="a note for the history line")
    args = ap.parse_args(argv)
    if getattr(args, "no_census", False) and getattr(args, "census_corpora", None):  # #4598
        ap.error("--no-census and --census-corpora contradict each other: give one")
    if getattr(args, "blind_root", None) and (  # #8077
        args.census_corpora or args.no_census or args.crucible or args.corpora or args.estate_crucible
    ):
        ap.error("--blind-root surveys the blind estate alone: it contradicts --census-corpora, --no-census, "
                 "--crucible, --estate-crucible and --corpora")  # fmt: skip
    if getattr(args, "estate_crucible", None) and not args.baseline:  # #11407
        ap.error("--estate-crucible is a --baseline option (the nightly evidence survey)")
    if args.cmd == "check":
        import census_check  # lazy: it imports census_nightly, which imports this module

        return census_check.cmd_check(args)
    if args.cmd == "preflight":
        import cics_preflight  # lazy: it imports this module

        return cics_preflight.cmd_preflight(args)
    cmds = {"usage": cmd_usage, "survey": cmd_survey, "compare": cmd_compare, "blockers": cmd_blockers,
            "history": cmd_history, "publish": cmd_publish}  # fmt: skip
    return cmds[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
