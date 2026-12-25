# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""The `gitgalaxy` command: one entry point for the customer-facing subcommands (#4726).

    gitgalaxy assess ESTATE [...]      the offline readiness scan (gitgalaxy/tools/readiness/assess.py)
    gitgalaxy aggregate REPORT [...]   demand-ranked readiness backlog (gitgalaxy/tools/readiness/aggregate.py)
    gitgalaxy reach SCAN_DB [...]      who depends on a file, from a finished scan (gitgalaxy/tools/sensors/reach.py)
    gitgalaxy neighbourhood SCAN_DB FUNCTION [...]  who calls a function and what it calls, two calls out (gitgalaxy/tools/sensors/neighbourhood.py)
    gitgalaxy libsurface SCAN_DB [...] which libraries a repository leans on, and how that moves (gitgalaxy/tools/sensors/libsurface.py)
    gitgalaxy activity REPO [...]      how active each file is, how long settled, who looks after it, from git history (gitgalaxy/tools/sensors/activity.py)
    gitgalaxy change REPO [...]        what a change did: repeated renames, debt markers, functions touched and who calls them (gitgalaxy/tools/sensors/change.py)
    gitgalaxy evolution REPO [...]     one-page plain-language history of a repository from git history (gitgalaxy/tools/sensors/evolution.py)
    gitgalaxy blast build|twins|outliers  compact .npz sidecar atlas builder, L1 twin/patch radar, and outlier triage (gitgalaxy/tools/sensors/blast_atlas.py)

The scan engine itself stays `galaxyscope` / `blast`.
"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    from gitgalaxy.tools.readiness import aggregate, assess
    from gitgalaxy.tools.readiness.offline import add_flag, enforce
    from gitgalaxy.tools.sensors import activity, blast_atlas, change, evolution, libsurface, neighbourhood, reach

    p = argparse.ArgumentParser(prog="gitgalaxy")
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("assess", help="the offline, read-only readiness scan of a COBOL / CICS estate")
    assess.add_arguments(a)
    ag = sub.add_parser(
        "aggregate", help="aggregate anonymised readiness reports into a demand-ranked backlog (offline, read-only)"
    )
    aggregate.add_arguments(ag)
    r = sub.add_parser("reach", help="who depends on a file: caller counts from a finished scan (read-only)")
    reach.add_arguments(r)
    nb = sub.add_parser(
        "neighbourhood", help="who calls a function and what it calls, two calls out, from a finished scan (read-only)"
    )
    neighbourhood.add_arguments(nb)
    ls = sub.add_parser(
        "libsurface", help="which libraries a repository leans on and how that surface changes (read-only)"
    )
    libsurface.add_arguments(ls)
    c = sub.add_parser(
        "change", help="what a git change did: repeated renames, debt markers, functions touched (read-only)"
    )
    change.add_arguments(c)
    ac = sub.add_parser("activity", help="how active each file is and who looks after it, from git history (read-only)")
    activity.add_arguments(ac)
    ev = sub.add_parser(
        "evolution",
        help="one-page plain-language history of a repository: work mix, sweeps, repairs and repeat spots (read-only)",
    )
    evolution.add_arguments(ev)
    bl = sub.add_parser(
        "blast",
        help="compact .npz sidecar atlas builder, L1 twin/patch radar, and extreme-outlier triage (offline, read-only)",
    )
    blast_atlas.add_arguments(bl)
    for sensor in (r, nb, ls, c, ac, ev, bl):
        add_flag(sensor)  # #8624
    args = p.parse_args(argv)
    if args.command not in ("assess", "aggregate"):
        enforce(args)  # #8624: assess and aggregate are always offline already
    if args.command == "aggregate":
        return aggregate.run(args)
    if args.command == "reach":
        return reach.run(args)
    if args.command == "neighbourhood":
        return neighbourhood.run(args)
    if args.command == "activity":
        return activity.run(args)
    if args.command == "change":
        return change.run(args)
    if args.command == "evolution":
        return evolution.run(args)
    if args.command == "blast":
        return blast_atlas.run(args)
    return libsurface.run(args) if args.command == "libsurface" else assess.run(args)


if __name__ == "__main__":
    sys.exit(main())
