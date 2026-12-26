# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""The `gitgalaxy` command: the one installed command, and every subcommand under it (#4726, #12084).

    gitgalaxy scan TARGET [...]        run the engine over a repository and write its reports (gitgalaxy/galaxyscope.py)
    gitgalaxy change REPO [...]        what a change did: repeated renames, debt markers, functions touched and who calls them (gitgalaxy/tools/sensors/change.py)
    gitgalaxy calls SCAN_DB FUNCTION [...]  who calls a function and what it calls, two calls out (gitgalaxy/tools/sensors/neighbourhood.py)
    gitgalaxy reach SCAN_DB [...]      who depends on a file, from a finished scan (gitgalaxy/tools/sensors/reach.py)
    gitgalaxy libraries SCAN_DB [...]  which libraries a repository leans on, and how that moves (gitgalaxy/tools/sensors/libsurface.py)
    gitgalaxy activity REPO [...]      how active each file is, how long settled, who looks after it, from git history (gitgalaxy/tools/sensors/activity.py)
    gitgalaxy evolution REPO [...]     one-page plain-language history of a repository from git history (gitgalaxy/tools/sensors/evolution.py)
    gitgalaxy similar build|twins|outliers  functions that nearly match, or stand out from, another scan's (gitgalaxy/tools/sensors/blast_atlas.py)
    gitgalaxy check secrets|binaries|imports|apis  one check on its own (gitgalaxy/tools/supply_chain_security, network_auditing)
    gitgalaxy logs pii|search          large log files (gitgalaxy/tools/log_scanning)
    gitgalaxy assess ESTATE [...]      the offline readiness scan (gitgalaxy/tools/readiness/assess.py)
    gitgalaxy aggregate REPORT [...]   demand-ranked readiness backlog (gitgalaxy/tools/readiness/aggregate.py)
    gitgalaxy cobol TOOL [...]         the COBOL and mainframe tools (gitgalaxy/tools/cobol_to_cobol, cobol_to_java)

`scan`, `check`, `logs` and `cobol` forward to a program with its own parser and exit codes. Only the program named is
imported, so no other command pays for the engine's import.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from typing import Any

SCAN = ("gitgalaxy.galaxyscope", "scan a repository and write its reports")

_CHECKS = "gitgalaxy.tools.supply_chain_security"
_COBOL = "gitgalaxy.tools.cobol_to_cobol"

# group -> (what the group is for, {subcommand: (module whose main() runs it, one-line help)})
GROUPS: dict[str, tuple[str, dict[str, tuple[str, str]]]] = {
    "check": (
        "run one check on its own",
        {
            "secrets": (f"{_CHECKS}.vault_sentinel", "exposed keys, tokens and credential files"),
            "binaries": (f"{_CHECKS}.binary_anomaly_detector", "disguised, embedded or high-entropy binaries"),
            "imports": (f"{_CHECKS}.import_policy_gate", "a scan's imports against your block and allow lists"),
            "apis": (
                "gitgalaxy.tools.network_auditing.full_api_network_map",
                "declared routes against an OpenAPI file",
            ),
        },
    ),
    "logs": (
        "work on large log files",
        {
            "pii": ("gitgalaxy.tools.log_scanning.pii_leak_hunter", "find and mask personal data"),
            "search": ("gitgalaxy.tools.log_scanning.log_scanner", "search for keywords, with a time histogram"),
        },
    ),
    "cobol": (
        "COBOL and mainframe tools",
        {
            "refractor": ("gitgalaxy.cobol_refractor_controller", "stage an estate for the Java translation"),
            "to-java": ("gitgalaxy.cobol_to_java_controller", "generate a Spring Boot project from a staged estate"),
            "test-batch": (
                "gitgalaxy.tools.cobol_to_java.batch_test_harness",
                "stage, generate and compile many estates",
            ),
            "compiler-forge": (f"{_COBOL}.cobol_compiler_forge", "compile JCL for each program"),
            "dag-architect": (f"{_COBOL}.cobol_dag_architect", "run order, from the datasets programs share"),
            "etl-unpacker": (f"{_COBOL}.cobol_etl_unpacker", "an EBCDIC file to CSV"),
            "graveyard-finder": (f"{_COBOL}.cobol_graveyard_finder", "dead code"),
            "jcl-forge": (f"{_COBOL}.cobol_jcl_forge", "JCL to run a program"),
            "microservice-slicer": (f"{_COBOL}.cobol_microservice_slicer", "the logic that touches one variable"),
            "schema-forge": (f"{_COBOL}.cobol_schema_forge", "SQL and JSON schemas from record layouts"),
            "system-limits": (f"{_COBOL}.cobol_system_limits_reporter", "code that rewrites its own control flow"),
        },
    ),
}


def _forward(module: str, name: str, rest: list[str]) -> Any:
    """Run `module.main()` as if it were its own command: it reads sys.argv, and its usage line shows `name`."""
    before = sys.argv
    sys.argv = [name, *rest]
    try:
        return importlib.import_module(module).main()
    finally:
        sys.argv = before


def _group_parser(group: str) -> argparse.ArgumentParser:
    about, tools = GROUPS[group]
    p = argparse.ArgumentParser(prog=f"gitgalaxy {group}", description=about)
    sub = p.add_subparsers(dest="tool", required=True)
    for tool, (_module, text) in tools.items():
        sub.add_parser(tool, help=text, add_help=False)
    return p


def main(argv: list[str] | None = None) -> Any:
    args_in = sys.argv[1:] if argv is None else list(argv)
    if args_in[:1] == ["scan"]:
        return _forward(SCAN[0], "gitgalaxy scan", args_in[1:])
    if args_in and args_in[0] in GROUPS:
        group, rest = args_in[0], args_in[1:]
        tools = GROUPS[group][1]
        if rest and rest[0] in tools:
            return _forward(tools[rest[0]][0], f"gitgalaxy {group} {rest[0]}", rest[1:])
        _group_parser(group).parse_args(rest[:1])  # prints the group's help or a usage error, and exits

    from gitgalaxy.tools.readiness import aggregate, assess
    from gitgalaxy.tools.readiness.offline import add_flag, enforce
    from gitgalaxy.tools.sensors import activity, blast_atlas, change, evolution, libsurface, neighbourhood, reach

    p = argparse.ArgumentParser(prog="gitgalaxy")
    sub = p.add_subparsers(dest="command", required=True)
    # forwarded above, before this parser is built; listed here for `gitgalaxy --help`
    sub.add_parser("scan", help=SCAN[1], add_help=False)
    for group, (about, tools) in GROUPS.items():
        sub.add_parser(group, help=f"{about}: {', '.join(tools)}", add_help=False)
    a = sub.add_parser("assess", help="the offline, read-only readiness scan of a COBOL / CICS estate")
    assess.add_arguments(a)
    ag = sub.add_parser(
        "aggregate", help="aggregate anonymised readiness reports into a demand-ranked backlog (offline, read-only)"
    )
    aggregate.add_arguments(ag)
    r = sub.add_parser("reach", help="who depends on a file: caller counts from a finished scan (read-only)")
    reach.add_arguments(r)
    nb = sub.add_parser(
        "calls", help="who calls a function and what it calls, two calls out, from a finished scan (read-only)"
    )
    neighbourhood.add_arguments(nb)
    ls = sub.add_parser(
        "libraries", help="which libraries a repository leans on and how that surface changes (read-only)"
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
        "similar",
        help="functions that nearly match, or stand out from, those in another scan (offline, read-only)",
    )
    blast_atlas.add_arguments(bl)
    for sensor in (r, nb, ls, c, ac, ev, bl):
        add_flag(sensor)  # #8624
    args = p.parse_args(args_in)
    if args.command not in ("assess", "aggregate"):
        enforce(args)  # #8624: assess and aggregate are always offline already
    if args.command == "aggregate":
        return aggregate.run(args)
    if args.command == "reach":
        return reach.run(args)
    if args.command == "calls":
        return neighbourhood.run(args)
    if args.command == "activity":
        return activity.run(args)
    if args.command == "change":
        return change.run(args)
    if args.command == "evolution":
        return evolution.run(args)
    if args.command == "similar":
        return blast_atlas.run(args)
    return libsurface.run(args) if args.command == "libraries" else assess.run(args)


if __name__ == "__main__":
    sys.exit(main())
