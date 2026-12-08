#!/usr/bin/env python3
"""CLI for nativeness conformance scoring (#3123).

Usage:
    # Score a scanned master DB against the pinned Spring Boot baseline:
    python tests/tools/nativeness_score.py path/to/repo_galaxy_master.db --profile java-spring-boot

    # Rebuild / update a baseline profile from one or more scanned reference DBs:
    python tests/tools/nativeness_score.py --build-baseline db1.db db2.db \\
        --profile java-spring-boot --language java \\
        --repo https://github.com/spring-projects/spring-boot \\
        --commit 5cecd3922fc --scope "smoke-test + core (src/main/java)" \\
        --path-contains /src/main/java/ --write
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gitgalaxy.metrics.nativeness import (
    build_baseline_from_dbs,
    format_report,
    save_baseline,
    score_db,
)


def _head_sha() -> str:
    try:
        out = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short=9", "HEAD"], text=True)
        return out.strip()
    except Exception:
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Nativeness conformance scoring (#3123)")
    ap.add_argument("db", nargs="?", help="Path to a scanned *_galaxy_master.db to score")
    ap.add_argument("--profile", default="java-spring-boot", help="Reference baseline profile name")
    ap.add_argument("--path-contains", default=None, help="Only include files whose path contains this substring")
    ap.add_argument("--min-files", type=int, default=5, help="Minimum code files before marking low_sample")
    ap.add_argument("--max-offenders", type=int, default=15, help="Max offender files to print")
    ap.add_argument("--json", action="store_true", help="Emit JSON instead of human-readable report")
    ap.add_argument("--build-baseline", nargs="+", metavar="DB", help="Build a baseline profile from reference DB(s)")
    ap.add_argument("--language", default="java", help="Language for --build-baseline")
    ap.add_argument("--repo", default="", help="Reference repo URL for --build-baseline provenance")
    ap.add_argument("--commit", default="", help="Reference repo commit SHA for --build-baseline provenance")
    ap.add_argument("--scope", default="", help="Scope description for --build-baseline provenance")
    ap.add_argument("--write", action="store_true", help="Write built baseline into nativeness_baselines.json")
    args = ap.parse_args(argv)

    if args.build_baseline:
        entry = build_baseline_from_dbs(
            args.build_baseline,
            profile=args.profile,
            language=args.language,
            repo=args.repo,
            commit=args.commit,
            scope=args.scope,
            path_contains=args.path_contains,
            engine_commit=_head_sha(),
        )
        if args.write:
            out_path = save_baseline(entry)
            print(f"Wrote baseline {args.profile!r} ({entry['provenance']['file_count']} files) to {out_path}")
        else:
            print(json.dumps(entry, indent=2, sort_keys=True))
        return 0

    if not args.db:
        ap.error("Provide a *_galaxy_master.db path to score, or use --build-baseline")

    result = score_db(args.db, profile=args.profile, path_contains=args.path_contains, min_files=args.min_files)
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(format_report(result, max_offenders=args.max_offenders))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
