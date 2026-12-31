"""Verify a Muninn scan log had no crashed, missing, or silently skipped scanners (#12074).

Upstream Muninn (v0.6.0 `runScanner` in `main.go`) logs scanner errors to stderr
(`muninn: <name>: <err>`) or missing binaries (`muninn: <name> not found, skipping`)
and returns `nil`, so a crashed scanner reads as a clean run. This stdlib-only
check parses the captured log against `muninn.yml` and exits non-zero if any
enabled scanner failed, was missing, or never reported completion.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Matches `activeScanners()` in skaldlab/muninn@v0.6.0 (`main.go`).
KNOWN_SCANNERS: tuple[str, ...] = (
    "gitleaks",
    "zizmor",
    "actionlint",
    "poutine",
    "pipeline-check",
    "semgrep",
    "osv-scanner",
    "trivy",
    "checkov",
    "skillspector",
)

# Scanners Muninn enables by default when not explicitly listed in `muninn.yml`.
DEFAULT_ENABLED_SCANNERS: frozenset[str] = frozenset({"skillspector"})

_SCANNER_LINE_RE = re.compile(r"^muninn:\s+(?P<name>[a-z0-9-]+):\s+(?P<rest>.+)$")
_FINDINGS_RE = re.compile(r"^\d+\s+finding\(s\)$")
_NOT_FOUND_RE = re.compile(r"^muninn:\s+(?P<name>[a-z0-9-]+)\s+not found,\s+skipping$")
_DISABLED_RE = re.compile(r"^muninn:\s+(?P<name>[a-z0-9-]+)\s+disabled in config,\s+skipping$")


def parse_enabled_scanners(config_text: str) -> list[str]:
    """Return scanner names expected to run from `muninn.yml` (stdlib-only YAML subset)."""
    in_scanners = False
    current: str | None = None
    configured: dict[str, bool] = {}

    for raw_line in config_text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0:
            in_scanners = stripped == "scanners:"
            current = None
            continue
        if not in_scanners:
            continue

        if indent == 2 and stripped.endswith(":"):
            current = stripped[:-1].strip()
            configured.setdefault(current, True)
        elif indent >= 4 and current is not None and stripped.startswith("enabled:"):
            val = stripped.split(":", 1)[1].strip().lower()
            configured[current] = val == "true"

    expected: list[str] = []
    for name in KNOWN_SCANNERS:
        if name in configured:
            if configured[name]:
                expected.append(name)
        elif name in DEFAULT_ENABLED_SCANNERS:
            expected.append(name)
    for name, enabled in configured.items():
        if enabled and name not in expected:
            expected.append(name)
    return expected


def check_log(log_text: str, expected_scanners: list[str]) -> list[str]:
    """Inspect a Muninn log and return a list of failure reasons (empty = healthy)."""
    known = set(KNOWN_SCANNERS) | set(expected_scanners)
    completed: set[str] = set()
    not_found: set[str] = set()
    disabled: set[str] = set()
    errors: list[tuple[str, str]] = []

    for raw_line in log_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("muninn:"):
            continue
        m_nf = _NOT_FOUND_RE.match(line)
        if m_nf:
            not_found.add(m_nf.group("name"))
            continue
        m_dis = _DISABLED_RE.match(line)
        if m_dis:
            disabled.add(m_dis.group("name"))
            continue
        m_sc = _SCANNER_LINE_RE.match(line)
        if m_sc and m_sc.group("name") in known:
            name = m_sc.group("name")
            rest = m_sc.group("rest").strip()
            if _FINDINGS_RE.match(rest):
                completed.add(name)
            else:
                errors.append((name, rest))

    problems: list[str] = []
    for name, msg in errors:
        problems.append(f"scanner {name!r} failed: {msg}")
    for name in expected_scanners:
        if name in not_found:
            problems.append(f"scanner {name!r} was not found in container")
        elif name in disabled:
            problems.append(f"scanner {name!r} was unexpectedly disabled")
        elif name not in completed and not any(err_name == name for err_name, _ in errors):
            problems.append(f"scanner {name!r} did not report completion")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail when any enabled Muninn scanner crashed or went missing.")
    parser.add_argument("log_file", type=Path, help="Captured stdout+stderr log from Muninn")
    parser.add_argument("--config", type=Path, default=Path("muninn.yml"), help="Path to muninn.yml")
    args = parser.parse_args(argv)

    log_text = args.log_file.read_text(encoding="utf-8")
    expected = parse_enabled_scanners(args.config.read_text(encoding="utf-8"))
    problems = check_log(log_text, expected)
    if problems:
        print("check_muninn_log: Muninn scanner failure(s) detected:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(f"check_muninn_log: all {len(expected)} expected scanners completed cleanly ({', '.join(expected)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
