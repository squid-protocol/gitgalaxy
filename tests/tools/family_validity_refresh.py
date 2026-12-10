#!/usr/bin/env python3
"""Regenerate the derived rows of tests/family_validity_baseline.json on main, and gate pull requests on regressions only (#8863).

    python tests/tools/family_validity_refresh.py                  # dry run: what a refresh would change, regressions first
    python tests/tools/family_validity_refresh.py --check          # the PR gate: exit 1 on a regression against the committed rows
    python tests/tools/family_validity_refresh.py --write          # rewrite the derived rows (family-validity-refresh.yml, main only)
    python tests/tools/family_validity_refresh.py --summary FILE   # also write the markdown the bot PR body carries

WHY. Two sections of the baseline are a pure function of the engine and of committed case sets, and every engine-fix PR used to
re-run them and commit the result: `planted` (SOP-004, `family_planted_runner.py` over tests/planted/test_planted_*.py) and
the SOP-001 rows of `decoys` (`family_decoy_runner.py --all-langs`). In the late-November keyword-family burst (lane #8863)
parallel PRs conflicted on those rows (and on the charts, which #9490 already moved to the `generated` branch), and each
conflict cost a fix run. Main also drifted: rows a fix improved were never re-recorded. So the rows are now regenerated on
main by .github/workflows/family-validity-refresh.yml, which opens (or updates) one auto-merging bot PR from
`auto/family-validity-refresh`; a PR does not commit them.

WHAT A PR STILL GETS. `--check` (run by tests/tools/test_family_validity_refresh.py) measures the PR's tree and compares it with
the committed rows, one direction only: a planted row whose recall or precision fell (same case set), a SOP-001 gate that went
from pass to leak, a string decoy that starts to count, or a decoy row whose positive control no longer fires, fails the PR. A
row that is merely stale (the PR made it better, or the committed row predates a fix) passes; the bot records it after merge.
A PR that changes a case set is not judged on that row (it is a new measurement); the bot records it. A regression the PR means
to keep is recorded by editing that one row in the PR: the only time a PR touches the file.

NOT HERE. The parser-measured `cells` need the pinned language-crucible and a heavy scan: the box's nightly
`family_sweep_nightly.py` keeps them (draft PR from `bot/family-validity-baseline`). The hand-promoted `SOP-002-v1` decoy rows
belong to the spec-grade suites in tests/decoys/ and are never rewritten here.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(REPO))  # before any gitgalaxy import: a shared venv may be installed from another checkout
sys.path.insert(0, str(TOOLS))
import family_decoy_runner  # noqa: E402
import family_planted_runner  # noqa: E402

BASELINE = REPO / "tests" / "family_validity_baseline.json"
PLANTED_GLOB = "tests/planted/test_planted_*.py"
RUNNER_PROTOCOL = family_decoy_runner.PROTOCOL_VERSION  # SOP-001-v1: the rows the decoy runner owns
GATES = ("comment", "block_comment", "inline_comment", "ident_boundary", "string_comment_boundary")

Rows = dict[str, dict[str, dict[str, Any]]]


def case_files(repo: Path = REPO) -> list[Path]:
    """Every planted case module (one exposing LANGUAGE and CASES), sorted: the order the runner merges them in."""
    out = []
    for path in sorted(repo.glob(PLANTED_GLOB)):
        text = path.read_text(encoding="utf-8")
        if "\nLANGUAGE = " in text and "\nCASES" in text:
            out.append(path)
    return out


def fresh_planted(paths: list[Path] | None = None) -> Rows:
    """{language: {family: row}} for every planted case set, scored through the live pipeline."""
    rows: Rows = {}
    for path in case_files() if paths is None else paths:
        lang, fams, _ = family_planted_runner.run_module(family_planted_runner.load_case_module(path))
        rows.setdefault(lang, {}).update(fams)
    return rows


def fresh_decoys(existing: Rows) -> Rows:
    """{language: {family: row}}: the SOP-001 battery over every language, as `family_decoy_runner.py --all-langs` runs it."""
    results, _ = family_decoy_runner.run_decoys(None, include_parser_langs=True, existing_decoys=existing)
    return results


def runner_owned(row: Any) -> bool:
    """A decoy row the runner may rewrite: never a hand-promoted spec-grade (SOP-002) row."""
    return isinstance(row, dict) and row.get("protocol") == RUNNER_PROTOCOL


def refreshed(data: dict[str, Any], planted: Rows, decoys: Rows) -> dict[str, Any]:
    """A copy of the baseline with the derived rows replaced: every planted row the case sets produce, and every SOP-001 decoy
    row (a cell with no row yet gets one; a SOP-001 row whose positive control no longer fires is dropped). Everything else
    (`cells`, SOP-002 rows, `schema`, `decoys_about`, planted rows of a case set that no longer exists) is left as it is."""
    out = copy.deepcopy(data)
    sec = out.setdefault("planted", {})
    for lang, fams in planted.items():
        sec[lang] = dict(sorted({**sec.get(lang, {}), **fams}.items()))
    out["planted"] = dict(sorted(sec.items()))
    dec = out.setdefault("decoys", {})
    for lang in sorted(set(dec) | set(decoys)):
        bucket = dict(dec.get(lang, {}))
        for fam in [f for f, row in bucket.items() if runner_owned(row) and f not in decoys.get(lang, {})]:
            del bucket[fam]
        for fam, row in decoys.get(lang, {}).items():
            if fam not in bucket or runner_owned(bucket[fam]):
                bucket[fam] = row
        if bucket:
            dec[lang] = dict(sorted(bucket.items()))
        else:
            dec.pop(lang, None)
    out["decoys"] = dict(sorted(dec.items()))
    return out


def dumps(data: dict[str, Any]) -> str:
    """The baseline's one serialisation (the planted runner's): indent 1, sorted keys, trailing newline."""
    return json.dumps(data, indent=1, sort_keys=True) + "\n"


def _num(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0


def compare(old: dict[str, Any], new: dict[str, Any]) -> dict[str, list[str]]:
    """What a refresh changes, judged one way: {'regressed', 'improved', 'remeasured', 'new', 'dropped', 'other'}.

    planted: recall or precision lower on the same case set = regressed; higher (and neither lower) = improved; a different
    case set = remeasured (a new measurement, not judged). decoys (SOP-001 rows): a gate pass -> leak, or a string decoy that
    starts to count = regressed; leak -> pass, or a string that stops counting = improved; a committed row whose positive
    control no longer fires = dropped (counted as a regression by `regressions`)."""
    out: dict[str, list[str]] = {k: [] for k in ("regressed", "improved", "remeasured", "new", "dropped", "other")}
    for lang, fams in new.get("planted", {}).items():
        for fam, row in fams.items():
            was = old.get("planted", {}).get(lang, {}).get(fam)
            name = f"planted {lang} {fam}"
            if was is None:
                out["new"].append(f"{name}: score {row.get('score')}")
            elif was == row:
                continue
            elif was.get("case_set_sha256") != row.get("case_set_sha256"):
                out["remeasured"].append(f"{name}: case set changed, score {was.get('score')} -> {row.get('score')}")
            else:
                drops = [k for k in ("recall", "precision") if _num(row.get(k)) < _num(was.get(k))]
                gains = [k for k in ("recall", "precision") if _num(row.get(k)) > _num(was.get(k))]
                moved = ", ".join(f"{k} {was.get(k)} -> {row.get(k)}" for k in drops + gains)
                if drops:
                    out["regressed"].append(f"{name}: {moved}")
                elif gains:
                    out["improved"].append(f"{name}: {moved}")
                else:
                    out["other"].append(f"{name}: same scores, row details changed")
    old_dec, new_dec = old.get("decoys", {}), new.get("decoys", {})
    for lang in sorted(set(old_dec) | set(new_dec)):
        for fam in sorted(set(old_dec.get(lang, {})) | set(new_dec.get(lang, {}))):
            was, row = old_dec.get(lang, {}).get(fam), new_dec.get(lang, {}).get(fam)
            name = f"decoy {lang} {fam}"
            if was == row:
                continue
            if row is None:
                if runner_owned(was):
                    out["dropped"].append(f"{name}: the positive control ({was.get('keyword')!r}) no longer fires")
                continue
            if was is None:
                out["new"].append(f"{name}: keyword {row.get('keyword')!r}")
                continue
            if not runner_owned(row):
                continue
            worse = [g for g in GATES if was.get(g) == "pass" and row.get(g) == "leak"]
            better = [g for g in GATES if was.get(g) == "leak" and row.get(g) == "pass"]
            if was.get("string_counts") is False and row.get("string_counts") is True:
                worse.append("string_counts")
            if was.get("string_counts") is True and row.get("string_counts") is False:
                better.append("string_counts")
            if worse:
                out["regressed"].append(f"{name}: {', '.join(worse)} now leak")
            elif better:
                out["improved"].append(f"{name}: {', '.join(better)} now pass")
            else:
                diff = sorted(k for k in set(was) | set(row) if was.get(k) != row.get(k))
                out["other"].append(f"{name}: {', '.join(diff)} changed")
    return out


def regressions(changes: dict[str, list[str]]) -> list[str]:
    return changes["regressed"] + changes["dropped"]


def summary(changes: dict[str, list[str]], sha: str = "", limit: int = 60) -> str:
    """Markdown for the bot PR body (and the dry run): regressions first."""
    titles = (
        ("regressed", "Regressed"),
        ("dropped", "Decoy rows dropped (positive control no longer fires)"),
        ("improved", "Improved"),
        ("remeasured", "Re-measured (case set changed)"),
        ("new", "New rows"),
        ("other", "Other row changes"),
    )
    head = f"Refreshed on main `{sha[:12]}`.\n" if sha else ""
    parts = [head + f"{sum(len(v) for v in changes.values())} derived rows changed."]
    for key, title in titles:
        rows = changes[key]
        if not rows:
            continue
        shown = "\n".join(f"- {r}" for r in rows[:limit])
        more = f"\n- ... and {len(rows) - limit} more" if len(rows) > limit else ""
        parts.append(f"### {title} ({len(rows)})\n{shown}{more}")
    return "\n\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="exit 1 when the tree regresses a committed derived row")
    mode.add_argument("--write", action="store_true", help="rewrite the derived rows in the baseline (main only)")
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--summary", metavar="FILE", help="write the markdown change summary here")
    ap.add_argument("--sha", default="", help="the main commit measured, for the summary")
    args = ap.parse_args(argv)

    path = Path(args.baseline)
    old = json.loads(path.read_text(encoding="utf-8"))
    new = refreshed(old, fresh_planted(), fresh_decoys(old.get("decoys", {})))
    changes = compare(old, new)
    text = summary(changes, args.sha)
    if args.summary:
        Path(args.summary).write_text(text, encoding="utf-8")
    print(text)
    if args.check:
        bad = regressions(changes)
        if bad:
            print(
                f"{len(bad)} keyword-family regression(s) against tests/family_validity_baseline.json. Fix the rule, or, if the "
                "regression is meant, record it by editing those rows in this PR (python tests/tools/family_validity_refresh.py "
                "--write, then keep only those rows).",
                file=sys.stderr,
            )
            return 1
        print("no regression against the committed rows (stale-but-better rows are recorded on main after merge)")
        return 0
    if args.write:
        body = dumps(new)
        if body != path.read_text(encoding="utf-8"):
            path.write_text(body, encoding="utf-8")
            print(f"wrote {path}")
        else:
            print("baseline already current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
