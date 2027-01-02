#!/usr/bin/env python3
"""Golden groups (#9119): PRs that move scan output carry no snapshots; they are combined, blessed once and merged together.

    golden_group.py plan    --out DIR                  # which owed PRs go now (GitHub reads only)
    golden_group.py build   --plan DIR --out DIR       # one branch with every member's change (git only, runs no PR code)
    golden_group.py compare --build DIR --bless-movement DIR --out DIR   # did the bless move only what the members showed?
    golden_group.py publish --build DIR --bless DIR --compare DIR        # commit the snapshots, open the group's PR
    golden_group.py failed  --build DIR --run-url URL  # the bless failed: tell the members
    golden_group.py settle                             # close the members of a merged group

Run by .github/workflows/golden-group.yml. A PR joins with two labels: `golden:owed` (its author: "I moved output and commit
no snapshots") and `shepherd:merge` (a maintainer's approval of that head). `shepherd_gh.group_ready` says when it may go:
every check green except the golden ones.

  * One group at a time: the open PR on a `golden-group/` branch is the lock. A group goes at GROUP_SIZE members, or when
    the longest-waiting one has waited WAIT_MIN minutes, so one PR alone is never stuck.
  * A member whose change does not apply on main, or on the members before it, is left out with a comment. The rest go.
  * The bless runs on GitHub's runners with no secrets. `publish` holds the token and never runs a member's code: it takes
    only regular files under the snapshot folders from the bless.
  * The group's PR meets every normal check, the golden ones included, so the snapshots are measured a second time before
    they land. If the bless moved something no member showed, or missed something one did, it is opened as a draft with
    `golden:needs-fix` and the difference: that is the one case that needs a person or an LLM.
  * A value computed over the whole graph (`WHOLE_GRAPH`) does not count as such a difference while its cause moved too.
"""

# ruff: noqa: S603, S607  (fixed git/gh commands built from validated PR numbers and commit ids, never from free text)
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import golden_movement  # noqa: E402
import pr_check  # noqa: E402
import rebless_batch as rb  # noqa: E402
import shepherd_gh as sg  # noqa: E402

GROUP_SIZE = 3
GROUP_MAX = 12
WAIT_MIN = 20
BRANCH = "golden-group/"
SHOWN = 40  # differences listed in a comment
SHA = re.compile(r"[0-9a-f]{40}")
FAILED = re.compile(r"<!-- golden-group:bless-failed sha=([0-9a-f]{40}) -->")
BLESS_TRIES = 2  # after this many failed blesses a head waits for a new commit: a broken bless must not repeat for ever
LEFT_OUT = re.compile(r"<!-- golden-group:left-out sha=([0-9a-f]{40}) -->")
MEMBER = re.compile(r"^<!-- golden-group:member pr=(\d+) sha=([0-9a-f]{40}) -->$", re.M)
CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):? +#(\d+)\b", re.I)
REPO = sg.REPO_SLUG
ROSETTA_OWED = "rosetta:rebless-owed"
_FILE, _DB = r"^6\. .+/", r"^6\. .+/11\. Scan DB Snapshot/"
# (what, its path, the path of its cause). Each is computed over every file, so a change in one file shifts it in unrelated
# ones, and in which ones depends on the rest of main: a member's record from an older main names other files than the bless
# does. That was all of the 5 disagreements in the first 17 groups (2026-12-31, 2027-01-01). It is accepted only while the
# cause moved in the same snapshot: a position that moves when no file changed size is still a difference.
WHOLE_GRAPH = tuple(
    (what, re.compile(path), re.compile(cause))
    for what, path, cause in (
        (
            "map position",
            _FILE + r"2\. Topological Coordinates/[XYZ]$",
            _FILE + r"3\. Architectural Profile/Structural Magnitude$",
        ),
        ("PageRank", _DB + r"PageRank/[^/]+@\d+$", _DB + r"(Fan In|Fan Out|Calls Out To)/[^/]+@\d+$"),
        (
            "unreferenced-functions ratio",
            r"^2\. .+/unreferenced_functions_ratio$",
            r"^2\. .+/unreferenced_functions_count$",
        ),
        # one number, rounded to 3 places: two members each tipped it over the edge and together they did not (#12899)
        (
            "repository composition z-score",
            r"^2\. .+/(Repository Composition Fit \(Z-Score\)|Architectural Drift \(Z-Score\)|repo_macro_species/z_score"
            r"|repo_composition_z)$|^12\. .+/Graph SQLite/Meta/repo_z_score$",
            r"^2\. .+/File Composition Distribution/|" + _DB[1:] + r"PageRank/[^/]+@\d+$",
        ),
        # the graph sqlite writes that number into every file's row, so each row's digest moves with it
        (
            "graph row with the z-score",
            r"^12\. .+/Graph SQLite/Artifacts/",
            r"^12\. .+/Graph SQLite/Meta/repo_z_score$",
        ),
    )
)
ATTRIBUTION = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"


# ------------------------------------------------------------------ choosing


def due(waiting: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """The members to send now, longest wait first; none while a small group may still grow."""
    ranked = sorted(waiting, key=lambda m: (m["since"], m["number"]))[:GROUP_MAX]
    if len(ranked) >= GROUP_SIZE or (ranked and now - ranked[0]["since"] >= WAIT_MIN * 60):
        return ranked
    return []


def left_out_heads(comments: list[dict[str, Any]], bots: set[str]) -> set[str]:
    """The heads this tool already left out of a group: they need a new commit, not another try."""
    text = "\n".join(c.get("body") or "" for c in comments if (c.get("user") or {}).get("login") in bots)
    failed = FAILED.findall(text)
    return set(LEFT_OUT.findall(text)) | {h for h in failed if failed.count(h) >= BLESS_TRIES}


def outdated(pr: dict[str, Any], api: sg.Api, bots: set[str]) -> bool:
    """An open group that a merge to main has put in conflict (#12655): its bless is void, so it is built again. That holds
    with `golden:needs-fix` on it too (#12788 blocked every later group): its worker fixes the member's branch, not this one."""
    ours = (pr["head"].get("repo") or {}).get("full_name") == REPO and pr["user"]["login"] in bots
    if not ours:
        return False
    return api(f"repos/{REPO}/pulls/{pr['number']}").get("mergeable_state") == "dirty"


def plan(api: sg.Api, now: float, say: Callable[[str], None] = print) -> list[dict[str, Any]]:
    prs = pr_check.paged(api, f"repos/{REPO}/pulls?state=open")
    bots, waiting = sg.trusted_bots(api), []
    for p in prs:
        if p["head"]["ref"].startswith(BRANCH):
            if not outdated(p, api, bots):
                say(f"group PR #{p['number']} is open: one group at a time")
                return []
            say(f"group PR #{p['number']} conflicts with main: its members are grouped again")
    owed = [p for p in prs if sg.OWED in {x["name"] for x in p.get("labels") or []}]
    landed = {m for _, members in merged_groups(api, bots) for m in members} if owed else set()
    for p in owed:
        n = p["number"]
        if (str(n), p["head"]["sha"]) in landed:
            say(f"#{n} is on main already: `settle` closes it")
            continue
        # GraphQL: REST check runs keep the cancelled checks of a replaced run, which read as failing for good (#11670)
        s = sg.gather(n, api, graphql=pr_check.gh_graphql)
        if why := sg.group_ready(s):
            say(f"#{n} waits: {why}")
            continue
        head = s["head_sha"]
        if head in left_out_heads(pr_check.paged(api, f"repos/{REPO}/issues/{n}/comments"), bots):
            say(f"#{n} waits: this head was left out of a group before")
            continue
        runs = pr_check.paged(api, f"repos/{REPO}/commits/{head}/check-runs", "check_runs")
        done = [t for r in runs if (t := sg._to_epoch(r.get("completed_at")))]
        waiting.append(
            {
                "number": n,
                "sha": head,
                "title": p["title"],
                "since": max(done, default=now),
                "closes": sorted({int(x) for x in CLOSES.findall(p.get("body") or "")}),
                "rosetta_owed": ROSETTA_OWED in {x["name"] for x in p.get("labels") or []},
            }
        )
    go = due(waiting, now)
    if waiting and not go:
        say(f"{len(waiting)} ready; the group goes at {GROUP_SIZE}, or {WAIT_MIN} minutes after the first was ready")
    return go


# ------------------------------------------------------------------ building


def build(members: list[dict[str, Any]], repo: Path, out: Path) -> dict[str, Any]:
    """Apply each member's hand-written change to main, one commit each. Leaves the branch checked out in `repo`."""
    git = lambda *a: rb.run("git", *a, cwd=repo)  # noqa: E731
    base, taken, left, later = git("rev-parse", "origin/main"), [], [], []
    git("checkout", "-q", "-B", "golden-group-build", base)
    attributes = repo / git("rev-parse", "--git-path", "info/attributes")
    attributes.parent.mkdir(parents=True, exist_ok=True)
    with attributes.open("a", encoding="utf-8") as fh:  # two PRs that each add a line to it do not clash (#12643)
        fh.write("CHANGELOG.md merge=union\n")
    for m in members:
        sha = m["sha"]
        if not SHA.fullmatch(sha):
            raise rb.Refused(f"#{m['number']}: not a commit id")
        git("fetch", "-q", "origin", sha)
        fork = git("merge-base", base, sha)
        files = [f for f in rb.changed_files(repo, fork, sha) if not rb.is_snapshot(f)]
        why = ""
        if any(f.startswith(".github/workflows/") for f in files):
            why = "it edits a workflow, which the group's token may not push. Bless and merge it on its own"
        elif not files:
            why = "it changes nothing outside the snapshots"
        else:
            diff = rb.hand_written_diff(repo, fork, sha)
            ok, said = rb.apply_diff(repo, diff)
            if not ok and taken:  # is it the PR, or the company it is in?
                git("reset", "-q", "--hard", "HEAD")
                git("checkout", "-q", "--detach", base)
                alone, said = rb.apply_diff(repo, diff)
                git("reset", "-q", "--hard", "HEAD")
                git("checkout", "-q", "golden-group-build")
                if alone:
                    later.append(m)
                    continue
            elif not ok:
                git("reset", "-q", "--hard", "HEAD")
            if not ok:
                why = f"its change does not apply on main: {said[:600]}"
        if why:
            left.append({**m, "why": why})
            continue
        if git("diff", "--cached", "--name-only"):
            # the title is another person's text: it goes in as one argument, never through a shell
            git("commit", "-q", "-m", f"{m['title']} (#{m['number']})\n\n{rb.TRAILER}")
        taken.append(m)
    out.mkdir(parents=True, exist_ok=True)
    if taken:
        git("bundle", "create", "-q", str(out / "group.bundle"), "golden-group-build", f"^{base}")
    result = {"base": base, "members": taken, "left_out": left, "later": later}
    (out / "build.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


# ------------------------------------------------------------------ comparing


def knock_on(path: str, moved: set[str]) -> str:
    """Which whole-graph value this path is, if its cause is among `moved`; else ""."""
    for what, value, cause in WHOLE_GRAPH:
        if value.search(path):
            return what if any(cause.search(x) for x in moved) else ""
    return ""


def difference(members: dict[int, dict[str, set[str]]], group: dict[str, set[str]]) -> dict[str, list[str]]:
    """What the group's bless moved that no member showed, and what a member showed that the group did not move. A
    whole-graph value whose cause moved on the same side goes to `knock_on`: it is reported and holds nothing up."""
    out: dict[str, list[str]] = {"unexpected": [], "absent": [], "knock_on": []}
    for name in sorted(set(group) | {k for m in members.values() for k in m}):
        shown = set().union(*(m.get(name, set()) for m in members.values()))
        moved = group.get(name, set())
        for kind, side, only in (("unexpected", moved, moved - shown), ("absent", shown, shown - moved)):
            for x in sorted(only):
                out["knock_on" if knock_on(x, side) else kind].append(f"{name}: {x}")
    return out


def knock_on_note(rows: list[str]) -> str:
    """One line for the group's PR on the whole-graph values that moved elsewhere than the members showed."""
    if not rows:
        return ""
    count = Counter(next(w for w, value, _ in WHOLE_GRAPH if value.search(x.partition(": ")[2])) for x in rows)
    kinds = ", ".join(f"{w} {n}" for w, n in sorted(count.items()))
    return (
        f"{len(rows)} whole-graph value(s) moved in other places than the members' checks showed ({kinds}). Their cause moved "
        "too: main or another member shifted them. The list is in the run's `golden-group-difference` artifact."
    )


def suspects(entry: str, members: dict[int, dict[str, set[str]]]) -> list[int]:
    """The members whose own movement comes nearest to this entry: the longest shared path, if it is more than the top."""
    name, _, path = entry.partition(": ")
    parts, best = path.split("/"), {}
    for n, moved in members.items():
        for other in moved.get(name, ()):
            shared = next((i for i, (a, b) in enumerate(zip(parts, other.split("/"), strict=False)) if a != b), 99)
            best[n] = max(best.get(n, 0), min(shared, len(parts)))
    top = max(best.values(), default=0)
    return sorted(n for n, k in best.items() if k == top) if top > 1 else []


def explain(diff: dict[str, list[str]], members: dict[int, dict[str, set[str]]]) -> str:
    lines = []
    for kind, head in (
        ("unexpected", "Moved in the group, shown by no member"),
        ("absent", "Shown by a member, not moved in the group"),
    ):
        if rows := diff[kind]:
            lines += ["", f"**{head}** ({len(rows)}):", ""]
            for r in rows[:SHOWN]:
                near = ", ".join(f"#{n}" for n in suspects(r, members))
                lines.append(f"- `{r.replace('`', chr(39))}`" + (f" (nearest: {near})" if near else ""))
            if len(rows) > SHOWN:
                lines.append(f"- and {len(rows) - SHOWN} more, in the run's `golden-group-difference` artifact")
    return "\n".join(lines).strip()


def member_movement(members: list[dict[str, Any]], folder: Path) -> tuple[dict[int, dict[str, set[str]]], list[int]]:
    """Each member's own records (`folder/<pr>/`), and the members that have none."""
    out = {m["number"]: golden_movement.read(folder / str(m["number"])) for m in members}
    return out, [n for n, moved in out.items() if not moved]


def fetch_movement(members: list[dict[str, Any]], folder: Path, api: sg.Api, run: sg.Run) -> None:
    """Download the movement files each member's golden checks left on its approved head."""
    for m in members:
        dest = folder / str(m["number"])
        dest.mkdir(parents=True, exist_ok=True)
        path = f"repos/{REPO}/actions/runs?head_sha={m['sha']}&event=pull_request"
        for r in pr_check.paged(api, path, "workflow_runs"):
            if (r.get("path") or "").rsplit("/", 1)[-1] not in ("golden-crucible.yml", "doom-rosetta.yml"):
                continue
            # a run with no such artifact is an error to gh; a member with no record at all is reported by compare
            run(["gh", "run", "download", str(r["id"]), "-R", REPO, "-p", "golden-movement-*", "-D", str(dest)])


# ------------------------------------------------------------------ publishing


def take_snapshots(bless: Path, repo: Path) -> list[str]:
    """Copy the blessed snapshots into the checkout: regular files under the snapshot folders, nothing else."""
    root, taken, dirs = bless.resolve(), [], set()
    for src in sorted(root.rglob("*")):
        if src.is_symlink():
            raise rb.Refused(f"the bless holds a link: {src.name}")
        if not src.is_file():
            continue
        rel = src.relative_to(root).as_posix()
        if not rb.is_snapshot(rel) or not re.fullmatch(r"[\w./@+ -]+\.json(\.gz)?", rel) or ".." in rel:
            raise rb.Refused(f"the bless holds a file outside the snapshots: {rel}")
        taken.append(rel)
        dirs.add(next(d for d in rb.SNAPSHOT_DIRS if rel.startswith(d)))
    if dirs != set(rb.SNAPSHOT_DIRS):
        raise rb.Refused(f"the bless is incomplete: only {', '.join(sorted(dirs)) or 'nothing'}")
    for d in dirs:  # a bless writes the whole folder, so a part it dropped must go
        shutil.rmtree(repo / d, ignore_errors=True)
    for rel in taken:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, repo / rel)
    return taken


def body(members: list[dict[str, Any]], problem: str, note: str = "") -> str:
    closes = sorted({c for m in members for c in m["closes"]})
    lines = [
        f"{len(members)} approved PR(s) that move scan output, combined and blessed once (#9119).",
        "",
        *[f"- #{m['number']} at {m['sha'][:12]}" for m in members],
        "",
        problem or ("" if note else "The bless moved what the members' own checks showed, and nothing else."),
        note,
        "",
        *[f"Fixes #{c}" for c in closes],
        "",
        *[f"<!-- golden-group:member pr={m['number']} sha={m['sha']} -->" for m in members],
        "",
        ATTRIBUTION,
    ]
    return "\n".join(lines)


def publish(
    built: dict[str, Any], build_dir: Path, bless: Path, problem: str, repo: Path, run: sg.Run, note: str = ""
) -> int:
    members = built["members"]
    git = lambda *a: rb.run("git", *a, cwd=repo)  # noqa: E731
    git("fetch", "-q", str(build_dir / "group.bundle"), "golden-group-build")
    branch = f"{BRANCH}{'-'.join(str(m['number']) for m in members)[:60]}-{git('rev-parse', '--short=8', 'FETCH_HEAD')}"
    git("checkout", "-q", "-B", branch, "FETCH_HEAD")
    take_snapshots(bless, repo)
    git("add", "-A", "--", *rb.SNAPSHOT_DIRS)
    if git("diff", "--cached", "--name-only"):
        names = ", ".join(f"#{m['number']}" for m in members)
        git("commit", "-q", "-m", f"golden: one bless for {names}\n\n{rb.TRAILER}")
    git("push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    title = f"Golden group: {', '.join('#' + str(m['number']) for m in members)}"
    cmd = ["gh", "pr", "create", "-R", REPO, "--base", "main", "--head", branch, "--title", title]
    r = run([*cmd, "--body", body(members, problem, note), *(["--draft"] if problem else [])])
    url = re.search(r"/pull/(\d+)", r.stdout or "")
    if r.returncode or not url:
        raise SystemExit(f"could not open the group's PR: {(r.stderr or r.stdout).strip()[:300]}")
    number = url.group(1)
    if any(m.get("rosetta_owed") for m in members):  # without it the group is red on what its member declared (#12803)
        run(["gh", "pr", "edit", number, "-R", REPO, "--add-label", ROSETTA_OWED])
    if problem:
        run(["gh", "pr", "edit", number, "-R", REPO, "--add-label", sg.GROUP_FIX])
        print(f"#{number} opened as a draft: the bless and the members disagree")
        return 0
    for _ in range(20):  # GitHub refuses auto-merge ("clean status") until the checks have registered
        r = run(["gh", "pr", "merge", number, "-R", REPO, "--auto", "--squash"])
        if not r.returncode or "clean status" not in (r.stderr or "") + (r.stdout or ""):
            break
        time.sleep(30)
    print(f"#{number} opened; auto-merge: {'on' if not r.returncode else 'FAILED ' + r.stderr.strip()[:200]}")
    return 1 if r.returncode else 0


def tell_left_out(left: list[dict[str, Any]], run: sg.Run) -> None:
    for m in left:
        why = m["why"].replace("`", "'")
        text = (
            f"<!-- golden-group:left-out sha={m['sha']} -->\nLeft out of the golden group: {why}\n\n"
            f"It is picked up again after a new commit and a fresh `{sg.MERGE}`."
        )
        run(["gh", "pr", "comment", str(m["number"]), "-R", REPO, "--body", text])
        run(["gh", "pr", "edit", str(m["number"]), "-R", REPO, "--add-label", sg.GROUP_FIX])


def tell_failed(members: list[dict[str, Any]], url: str, run: sg.Run) -> None:
    for m in members:
        text = (
            f"<!-- golden-group:bless-failed sha={m['sha']} -->\nThe golden group's bless failed: {url}\n\n"
            f"It is tried {BLESS_TRIES} times per commit."
        )
        run(["gh", "pr", "comment", str(m["number"]), "-R", REPO, "--body", text])


# ------------------------------------------------------------------ settling


def merged_groups(api: sg.Api, bots: set[str]) -> list[tuple[dict[str, Any], list[tuple[str, str]]]]:
    """The recently merged groups, each with the (PR number, head) of its members."""
    out = []
    for g in api(f"repos/{REPO}/pulls?state=closed&sort=updated&direction=desc&per_page=50"):
        ours = g["head"]["ref"].startswith(BRANCH) and (g["head"].get("repo") or {}).get("full_name") == REPO
        if ours and g.get("merged_at") and g["user"]["login"] in bots:
            out.append((g, MEMBER.findall(g.get("body") or "")))
    return out


def settle(api: sg.Api, run: sg.Run, say: Callable[[str], None] = print) -> int:
    """Close the members of each recently merged group, unless their head moved after the group took them, and each open
    group that main has put in conflict: `plan` groups its members again."""
    bots, failed = sg.trusted_bots(api), 0
    for g in pr_check.paged(api, f"repos/{REPO}/pulls?state=open"):
        if g["head"]["ref"].startswith(BRANCH) and outdated(g, api, bots):
            number = str(g["number"])
            text = "Closed: main moved and this group's bless conflicts with it. Its members are blessed again on the new main."
            r = run(["gh", "pr", "close", number, "-R", REPO, "--delete-branch", "--comment", text])
            failed += bool(r.returncode)
            say(f"group #{number} closed: outdated" if not r.returncode else f"group #{number} close FAILED")
    for g, members in merged_groups(api, bots):
        for number, sha in members:
            pr = api(f"repos/{REPO}/pulls/{number}")
            if pr["state"] != "open":
                continue
            if pr["head"]["sha"] != sha:
                say(f"#{number} stays open: it has commits that group #{g['number']} did not take")
                continue
            text = f"Merged as part of golden group #{g['number']} ({g['merge_commit_sha'][:12]})."
            r = run(["gh", "pr", "close", number, "-R", REPO, "--comment", text])
            failed += bool(r.returncode)
            say(f"#{number} closed: in group #{g['number']}" if not r.returncode else f"#{number} close FAILED")
    return 1 if failed else 0


# ------------------------------------------------------------------ entry


def output(**values: object) -> None:
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as fh:
            fh.writelines(f"{k}={v}\n" for k, v in values.items())


def main(argv: list[str] | None = None, api: sg.Api = pr_check.gh_api, run: sg.Run = sg._run) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, dirs in (
        ("plan", ["out"]),
        ("build", ["plan", "out"]),
        ("compare", ["build", "bless-movement", "out"]),
        ("publish", ["build", "bless", "compare"]),
        ("failed", ["build"]),
        ("settle", []),
    ):
        p = sub.add_parser(name)
        for d in dirs:
            p.add_argument(f"--{d}", type=Path, required=True)
        if name == "failed":
            p.add_argument("--run-url", required=True)
    args = ap.parse_args(argv)
    repo = Path.cwd()
    if args.cmd == "settle":
        return settle(api, run)
    if args.cmd == "plan":
        members = plan(api, time.time())
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "plan.json").write_text(json.dumps(members, indent=2), encoding="utf-8")
        output(go="true" if members else "false")
        print("going now: " + (", ".join(f"#{m['number']}" for m in members) or "none"))
        return 0
    if args.cmd == "build":
        members = json.loads((args.plan / "plan.json").read_text(encoding="utf-8"))
        result = build(members, repo, args.out)
        output(go="true" if result["members"] else "false")
        for m in result["left_out"]:
            print(f"#{m['number']} left out: {m['why']}")
        for m in result["later"]:
            print(f"#{m['number']} waits for the next group: it clashes with a member of this one")
        return 0
    built = json.loads((args.build / "build.json").read_text(encoding="utf-8"))
    if args.cmd == "compare":
        args.out.mkdir(parents=True, exist_ok=True)
        fetch_movement(built["members"], args.out / "members", api, run)
        shown, silent = member_movement(built["members"], args.out / "members")
        diff = difference(shown, golden_movement.read(args.bless_movement))
        problem = explain(diff, shown)
        if silent:
            names = ", ".join(f"#{n}" for n in silent)
            problem = f"No movement record for {names}: its golden checks left none.\n\n{problem}".strip()
        (args.out / "difference.json").write_text(json.dumps(diff, indent=2), encoding="utf-8")
        (args.out / "problem.md").write_text(problem, encoding="utf-8")
        note = knock_on_note(diff["knock_on"])
        (args.out / "note.md").write_text(note, encoding="utf-8")
        print(problem or note or "the bless moved what the members showed, and nothing else")
        return 0
    tell_left_out(built["left_out"], run)
    if args.cmd == "failed":
        tell_failed(built["members"], args.run_url, run)
        return 0
    if not built["members"]:
        return 0
    problem = (args.compare / "problem.md").read_text(encoding="utf-8")
    note = (args.compare / "note.md").read_text(encoding="utf-8")
    return publish(built, args.build, args.bless, problem, repo, run, note)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except rb.Refused as e:
        print(f"::error::{e}")
        sys.exit(2)
    except subprocess.CalledProcessError as e:
        print(f"::error::{' '.join(map(str, e.cmd))[:200]}: {(e.stderr or e.stdout or '')[-1500:]}")
        sys.exit(1)
