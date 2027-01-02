#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy Spoke: Secrets Scanner
# Purpose: High-speed pre-commit hook to detect hardcoded secrets.
# ==============================================================================

# galaxyscope:ignore sec_hardcoded_secrets, secrets_risk

import argparse
import fnmatch
import os
import sys
import time
from pathlib import Path

# Import exclusively from the GitGalaxy Hub
from gitgalaxy.core.aperture import ApertureFilter
from gitgalaxy.core.source_text import read_source
from gitgalaxy.security.long_lines import chunk_long_lines
from gitgalaxy.security.mainframe_secrets import mainframe_secret_hits
from gitgalaxy.security.password_files import READ_ENV_FILES
from gitgalaxy.security.redaction import quoted_passwords, redact_loose
from gitgalaxy.security.secret_text import EXTRA_SECRETS, has_url_password
from gitgalaxy.security.security_lens import SecurityLens
from gitgalaxy.standards.config_resolver import path_allowlisted, resolve_config, vendor_included
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.tools.readiness.offline import add_flag, enforce
from gitgalaxy.tools.supply_chain_security.import_policy_gate import GATE_MANIFEST_NAMES

MAX_TEXT_BYTES = 5_000_000


def is_readable_text(path: Path) -> bool:
    """Whether a secret could be read out of this file. The engine's filter keeps source-like files, which is right for
    the engine and left .tf, .env, .ini, .toml and .conf files unread here (#7179): this tool wants any text."""
    try:
        if path.is_symlink() or not 0 < path.stat().st_size <= MAX_TEXT_BYTES:
            return False
        with open(path, "rb") as f:
            return b"\0" not in f.read(8192)
    except OSError:
        return False


def main():
    import logging

    from gitgalaxy.licensing import enforce_licensing_guard

    enforce_licensing_guard("Secrets Scanner")

    parser = argparse.ArgumentParser(description="Secrets Scanner: High-Speed Secrets Scanner")
    parser.add_argument("target", help="Directory or file to scan")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to project-level configuration file (e.g., .galaxyscope.yaml) -- "
        "same resolver galaxyscope.py uses, so standalone runs honor the same "
        "ALLOWLIST_PATHS / DENYLIST_PATTERNS / APERTURE_CONFIG overrides (#335).",
    )
    parser.add_argument(
        "--include-vendor",
        action="store_true",
        help="Also read vendor/, third_party/ and other copied-in source folders, as `gitgalaxy scan` does with this "
        "option. Package folders such as node_modules/ stay out.",
    )
    add_flag(parser)  # #8624
    args = parser.parse_args()
    enforce(args)

    # #335: was a direct module-level gitgalaxy_config.py import, which meant
    # no YAML/CLI override (#332) could ever reach this standalone scanner.
    resolved_config = resolve_config(yaml_path=args.config)
    allowlist_paths = resolved_config.ALLOWLIST_PATHS
    denylist_patterns = resolved_config.DENYLIST_PATTERNS
    aperture_config = resolved_config.APERTURE_CONFIG
    if args.include_vendor:
        aperture_config = {**aperture_config, **vendor_included(aperture_config)}
    # Running this check is the permission: finding secrets is its job. A public certificate in a `.pem` is cleared by its text.
    aperture_config = {**aperture_config, READ_ENV_FILES: True}

    target_path = Path(args.target).resolve()
    if not target_path.exists():
        print(f"Error: Target {target_path} does not exist.")
        sys.exit(1)

    print(f"🛡️  Secrets Scanner engaging on {target_path.name}...")

    # Initialize lightweight filters
    filter_engine = ApertureFilter(target_path, LANGUAGE_DEFINITIONS, aperture_config)
    security = SecurityLens()

    # SENSOR OPTIMIZATION: only the secrets signature is read below (#5500)
    security.restrict_signatures(("hardcoded_secrets",))

    leaks_found = 0
    leaks_allowed = 0
    forbidden_blocked = 0
    files_evaluated = 0
    scan_errors = 0  # a file that couldn't be scanned isn't a clean file: the summary says so

    files_to_deep_scan = []
    skipped_folders = []  # a folder nobody read is not a clean folder: the summary names it (#12622)

    # ==============================================================================
    # PHASE 1: Path Filtering & Surface Threat Detection
    # ==============================================================================
    for root, dirs, files in os.walk(target_path):
        rel_root = str(Path(root).relative_to(target_path))

        # Path Optimization: Evaluate top-level directories against ignore rules.
        if rel_root == ".":
            kept = [d for d in dirs if filter_engine._check_ignore_rules(d)]
            skipped_folders += sorted(set(dirs) - set(kept))
            dirs[:] = kept
        elif not filter_engine._check_ignore_rules(rel_root):
            skipped_folders.append(rel_root)
            dirs[:] = []
            continue

        for file in files:
            files_evaluated += 1
            file_path = Path(root) / file

            # Create a normalized string for checking against lists
            rel_path_str = str(file_path.relative_to(target_path)).replace("\\", "/")
            is_whitelisted = path_allowlisted(rel_path_str, allowlist_paths)

            # 1. DENYLIST ENFORCEMENT (Wildcard Pattern Matching)
            is_forbidden = any(fnmatch.fnmatch(file, pattern) for pattern in denylist_patterns)
            if is_forbidden and not is_whitelisted:
                print(f"[DENYLIST MATCH] Unauthorized file pattern detected: {redact_loose(rel_path_str)}")
                forbidden_blocked += 1
                leaks_found += 1
                continue  # Skip deep scanning

            # 2. Tier 0 Path Scan (Catches .pem, id_rsa, .env immediately without I/O)
            is_valid, _size, reason = filter_engine.evaluate_path_integrity(file_path)

            if reason and "CRITICAL LEAK" in reason:
                if is_whitelisted:
                    print(f"[ALLOWLIST BYPASS] Known safe test key ignored: {redact_loose(rel_path_str)}")
                    leaks_allowed += 1
                else:
                    print(f"[PATH BREACH] Exposed Secret File: {redact_loose(rel_path_str)}")
                    leaks_found += 1
                continue

            if is_valid or is_readable_text(file_path):
                files_to_deep_scan.append((file_path, rel_path_str, is_whitelisted))

    # ==============================================================================
    # PHASE 2: Deep Content Inspection
    # ==============================================================================
    print(f"\n🔎 Scanning {len(files_to_deep_scan):,} files for internal contents of:")
    print("   - Cloud Infrastructure Keys")
    print("   - SaaS & CI/CD Tokens")
    print("   - Cryptographic Vaults")

    start_time = time.time()

    for file_path, rel_path_str, is_whitelisted in files_to_deep_scan:
        try:
            content = read_source(file_path).text  # #3813: no byte dropped

            sec_results = security.scan_content(chunk_long_lines(content))
            extra_hits = sum(1 for pattern in EXTRA_SECRETS if pattern.search(content)) + mainframe_secret_hits(content)
            extra_hits += quoted_passwords(content)
            if file_path.name.lower() in GATE_MANIFEST_NAMES and has_url_password([content]):
                extra_hits += 1  # a dependency address with a password in it (#12621)

            if sec_results["counts"].get("hardcoded_secrets", 0) > 0 or extra_hits:
                if is_whitelisted:
                    print(f"[ALLOWLIST BYPASS] Known safe secret ignored in: {redact_loose(rel_path_str)}")
                    leaks_allowed += 1
                else:
                    print(f"[CONTENT BREACH] Hardcoded Credential: {redact_loose(rel_path_str)}")
                    secret_hits = len(sec_results["snippets"].get("hardcoded_secrets", [])) + extra_hits
                    for _ in range(secret_hits):
                        # Never log any portion of a detected secret snippet.
                        print("   -> ********[REDACTED]********")
                    leaks_found += 1
        except Exception as e:
            scan_errors += 1
            logging.getLogger("vault_sentinel").debug(f"Failed to scan '{rel_path_str}': {e}")

    end_time = time.time()
    time_delta = end_time - start_time
    scan_rate = len(files_to_deep_scan) / time_delta if time_delta > 0 else 0

    # ==============================================================================
    # SCAN SUMMARY
    # ==============================================================================
    print("\n" + "=" * 75)
    print(" 🛡️  VAULT SENTINEL: SCAN SUMMARY")
    print("=" * 75)
    print(f" Files Evaluated    : {files_evaluated:,}")
    print(f" Files Deep Scanned : {len(files_to_deep_scan):,}")
    print(f" Time Elapsed       : {time_delta:.2f} seconds")
    print(f" Scan Velocity      : {scan_rate:,.0f} files/sec")
    print("-" * 75)
    print(f" SECRETS DETECTED     : {leaks_found:,}")
    print(f" Denylist Blocks      : {forbidden_blocked:,}")
    print(f" Allowlist Bypasses   : {leaks_allowed:,}")
    print(f" Files Not Scanned    : {scan_errors:,}{'  (errors: these were NOT checked)' if scan_errors else ''}")
    shown = [folder for folder in skipped_folders if not Path(folder).name.startswith(".git")]
    print(f" Folders Not Read     : {len(shown):,}{'  (these were NOT checked)' if shown else ''}")
    for folder in shown[:20]:
        print(f"   -> {folder}/")
    if len(shown) > 20:
        print(f"   -> and {len(shown) - 20:,} more")
    if shown and not args.include_vendor:
        print("   --include-vendor reads vendor/ and third_party/ too. Package folders stay out.")
    print("-" * 75)

    if leaks_found > 0:
        print(f" [BLOCKING ACTION] {leaks_found} unauthorized secrets exposed. Failing pipeline.")
        print(" TIP: If this is a false positive, add the file path to ALLOWLIST_PATHS")
        print("         in gitgalaxy/standards/gitgalaxy_config.py, or under 'galaxyscope:'")
        print("         in a --config .galaxyscope.yaml")
        sys.exit(1)
    else:
        print(" [SUCCESS] No unauthorized secrets detected.")
        if leaks_allowed > 0:
            print(f" NOTE: {leaks_allowed} known mock/safe files were bypassed via configuration.")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    main()
