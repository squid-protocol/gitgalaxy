# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, sec_io, llm_hooks
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at [https://polyformproject.org/licenses/noncommercial/1.0.0/](https://polyformproject.org/licenses/noncommercial/1.0.0/)
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, sec_io, llm_hooks

# galaxyscope:ignore sec_high_risk_execution, sec_io, llm_hooks

import logging
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from gitgalaxy.core.aperture import VIRTUALENV_CANDIDATE_NAMES, VendorDirectoryDetector, looks_like_virtualenv
from gitgalaxy.core.git_limits import GIT_CALL_TIMEOUT_S, GitWatchdog
from gitgalaxy.core.source_text import open_source
from gitgalaxy.core.unicode_paths import nfc
from gitgalaxy.standards.config_resolver import resolve_config

# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, sec_io, llm_hooks
# GitGalaxy Phase 3: Chronometer (Time-Series Analyzer)
# Strategy Protocol: Bulk Survey, Dynamic Windowing & Thread-Safety
# ==============================================================================

# galaxyscope:ignore sec_high_risk_execution, sec_io, llm_hooks

# S607 hardening: resolve once to an absolute path, same rationale as
# galaxyscope.py's identical _GIT_BIN constant.
_GIT_BIN = shutil.which("git") or "git"


# #4107: the history window is "the last year", which git measures against
# today's date -- so the same pinned history yields different churn/ownership
# numbers as the calendar moves. GITGALAXY_HISTORY_NOW=<epoch seconds> pins
# "today" (a deterministic-fixture hook; unset, the scan is unchanged).
HISTORY_NOW_ENV = "GITGALAXY_HISTORY_NOW"
_YEAR_SECONDS = 365 * 24 * 3600


# temporal-crucible#29: AS-OF mode for forward prediction. A scan of a detached
# historical checkout already sees only that commit's ancestors, but three things
# still tie it to the wall clock or to timing: the window is "1 year before
# today" (empty for any commit older than a year), the volume/time guards stop
# the stream at a timing-dependent point (so which files get history varies run
# to run), and a file with no commit in the window falls back to its on-disk
# mtime (the checkout time). GITGALAXY_HISTORY_ASOF=1 (or CHRONOMETER_CONFIG
# HISTORY_AS_OF_HEAD) anchors "now" to HEAD's commit time, streams the whole
# window, and dates out-of-window files by their last ancestor commit -- every
# history field is then a deterministic function of the checked-out commit.
HISTORY_ASOF_ENV = "GITGALAXY_HISTORY_ASOF"


def _since_arg(now: float | None = None) -> str:
    """The `git log --since` bound: an explicit GITGALAXY_HISTORY_NOW pin wins, then
    the as-of anchor `now` (HEAD's commit time), else git's wall-clock `1.year`."""
    pinned = os.environ.get(HISTORY_NOW_ENV, "").strip()
    if pinned.isdigit():
        return f"--since=@{int(pinned) - _YEAR_SECONDS}"
    if now is not None:
        return f"--since=@{int(now) - _YEAR_SECONDS}"
    return "--since=1.year"


class Chronometer:
    """
    The GitGalaxy Chronometer.

    PURPOSE: Acts as a high-fidelity VCS Analyzer. It measures Git churn
    and physical file-system stability, providing raw telemetry to the
    Signal Processor for exposure calculations.

    ARCHITECTURE:
    1. Survey-First Logic: Performs a bulk metadata sweep during initialization
       to ensure Pass 2 threading is a zero-I/O memory lookup.
    2. Dynamic Windowing: Calculates a rolling window based on 10% of the project's
       total lifespan; falls back to volume-based if the sector is dormant.
    3. Boundary Lock: Restores absolute project Min/Max time detection via
       Git rev-list and log-head analysis.
    4. Resource Guard: Uses buffered Popen streaming with explicit pipe
       finalization to prevent zombie processes and FD leaks.
    """

    def __init__(
        self,
        root_path: Path,
        parent_logger: logging.Logger | None = None,
        resolved_config=None,
    ):
        """Initializes the Time-Series Analyzer and ignites the Bulk Survey Pass."""
        if parent_logger:
            self.logger = parent_logger.getChild("chronometer")
            self.logger.setLevel(parent_logger.level)
        else:
            self.logger = logging.getLogger("chronometer")
            self.logger.setLevel(logging.INFO)

        self.root = Path(root_path).resolve()
        self.is_git_enabled = False
        # #4548: False when git history cannot date files (shallow clone, or a
        # single-commit span): every file then carries the checkout commit's time.
        self.history_reliable = True

        # #335: was `from gitgalaxy.standards import gitgalaxy_config as
        # config`, the raw unmerged module -- meant no YAML/CLI override
        # (#332) could ever reach the Chronometer, even the APERTURE_CONFIG
        # keys galaxyscope.py's main() already merges correctly. Falls back
        # to an unconfigured resolve_config() only when the caller doesn't
        # already have a resolved config to hand over (e.g. direct/test
        # use). Uses .get() rather than getattr() because the caller may
        # hand over either a ResolvedConfig or Orchestrator's plain
        # full_config dict -- both support .get(), but getattr() on a
        # plain dict silently always returns the default, which is exactly
        # the reachability bug this migration exists to close.
        config_source = resolved_config if resolved_config is not None else resolve_config()
        self.chrono_config = config_source.get("CHRONOMETER_CONFIG", {})
        self.aperture_config = config_source.get("APERTURE_CONFIG", {})
        # temporal-crucible#29: see HISTORY_ASOF_ENV.
        self.history_as_of = bool(self.chrono_config.get("HISTORY_AS_OF_HEAD", False)) or (
            os.environ.get(HISTORY_ASOF_ENV, "") == "1"
        )

        # --- INTERNAL STATE (The Sensor Cache) ---
        self.churn_map: dict[str, int] = {}
        self.mtime_map: dict[str, float] = {}
        self.author_map: dict[str, dict[str, int]] = {}
        # temporal-crucible#29: Hassan change entropy, the frozen HCM1_LD_30 variant
        # (temporal-crucible docs/hcm_variants.md). period index -> path -> changes.
        self.hcm_period_counts: dict[int, dict[str, int]] = {}
        self._change_entropy: dict[str, float] | None = None
        # The activity readings (wiki 08-27): their own complete pass, anchored at HEAD's commit time (see _scan_activity). `activity_complete` is
        # False when the pass was cut by its commit cap or failed; then no reading is reported (NULL), never a partial count.
        self.act_commits: dict[str, int] = {}
        self.act_recent: dict[str, int] = {}
        self.act_authors: dict[str, dict[str, int]] = {}
        self.act_last: dict[str, float] = {}
        self.last_commit_map: dict[str, float] = {}
        self.activity_complete = False

        # Signal 1: Global Temporal Boundaries
        self.repo_min_time = time.time()
        self.repo_max_time = time.time()

        self.logger.debug(f"Initializing Time-Series Analyzer for: '{self.root.name}'...")

        # 1. Git Binary Verification & Boundary Survey
        self._initialize_history_scan()

    def _initialize_history_scan(self):
        """Dispatches the survey engines to establish boundaries and churn cache."""
        t_start = time.time()

        # Step A: Git Worktree Verification
        # #2976: `.git` only exists at the repository ROOT, so the old check
        # `(self.root / ".git").exists()` silently disabled the entire temporal
        # pipeline for any scan rooted at a SUBDIRECTORY of a repo (galaxyscope
        # path/to/repo/src, or a control-corpus language folder) -- the mtime
        # fallback then fired, a fresh checkout's uniform mtimes tripped the
        # TEMPORAL COLLAPSE guard below, and every file read the neutral
        # (stability 50, churn 0). Ask git itself: rev-parse resolves upward
        # from any subdirectory, and a linked worktree's `.git` FILE pointer
        # passes the same way. A non-git directory still lands in the OS-walk
        # fallback exactly as before.
        #
        # Determinism-sensitive harnesses (the golden-crucible pins scan a
        # subdirectory of a pinned checkout whose git history is NOT part of
        # the measured structure) opt out EXPLICITLY here -- before the fix
        # they got temporal neutrality by accident of the broken root check.
        if (
            self.chrono_config.get("DISABLE_GIT_HISTORY", False)
            or os.environ.get("GITGALAXY_DISABLE_GIT_HISTORY", "") == "1"
        ):
            # is_git_enabled stays False: Steps B/C below run the same OS-walk
            # fallback (including the collapse guard) a non-git directory gets.
            self.logger.info("Git history disabled by configuration. Using OS-walk fallback.")
        else:
            try:
                res = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                    [_GIT_BIN, "rev-parse", "--is-inside-work-tree"],
                    cwd=self.root,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=self._git_limit(),
                )
                if res.stdout.strip() == "true":
                    self.is_git_enabled = True
                    self.logger.debug("Git worktree verified. Commencing Deep Boundary Survey.")
            except subprocess.TimeoutExpired as e:
                self.logger.warning(f"git did not answer within {e.timeout:.0f}s. Falling back to OS Walk.")
            except (subprocess.CalledProcessError, FileNotFoundError, OSError):
                self.logger.warning("Not inside a git worktree (or git unavailable). Falling back to OS Walk.")

        # Step B: Establish Absolute Project Boundaries (Min/Max Time)
        self._determine_commit_bounds()

        # Step C: Populate Churn and MTime Maps
        if self.is_git_enabled:
            self._scan_git_history()
            self._check_history_reliable()
        else:
            self._survey_filesystem_mtimes()

            # ---> NEW: THE TEMPORAL COLLAPSE SANITY CHECK <---
            # If the OS walk returns a timeline spanning less than 5 minutes (300 seconds),
            # we are likely inside a shallow-clone CI/CD environment where every file
            # was just stamped with the exact same download time.
            delta = self.repo_max_time - self.repo_min_time
            if delta < 300.0:
                self.logger.warning(
                    f"⏱️ TEMPORAL COLLAPSE DETECTED: Filesystem timeline spans only {delta:.1f}s. "
                    "This indicates a shallow CI/CD clone. Neutralizing temporal math to prevent false positives."
                )
                # Safely peg the boundaries to force a 100% stability ratio (0.0 churn) in the SignalProcessor
                self.repo_min_time = self.repo_max_time - 31536000  # Artificially peg to 1 year ago

        duration = time.time() - t_start
        self.logger.info(
            f"Chronometer Calibration Complete ({duration:.2f}s) | "
            f"Visible Timeline: {self.repo_max_time - self.repo_min_time:.0f}s | "
            f"Cached Artifacts: {len(self.mtime_map)}"
        )

    def _git_limit(self) -> float | None:
        """Seconds a git call may take, or a git stream may stay silent (#12438); none in as-of mode, by contract."""
        return None if self.history_as_of else GIT_CALL_TIMEOUT_S

    def _check_history_reliable(self):
        """#4548: a shallow clone (or a one-commit span) dates every file at the checkout commit.

        Stability then reads 0 or 100 for the whole repo (an artifact of clone depth, not of
        the code), so the signal processor is told to report the neutral instead.
        """
        shallow = False
        try:
            res = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                [_GIT_BIN, "rev-parse", "--is-shallow-repository"],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=True,
                timeout=self._git_limit(),
            )
            shallow = res.stdout.strip() == "true"
        except subprocess.TimeoutExpired as e:
            self.logger.warning(f"git did not say within {e.timeout:.0f}s whether the clone is shallow; assuming not.")
        except (subprocess.CalledProcessError, OSError):
            pass
        if shallow or self.repo_max_time - self.repo_min_time < 300.0:
            self.history_reliable = False
            self.logger.warning(
                "Shallow or single-commit git history: stability and churn are unavailable (reported neutral)."
            )

    def _determine_commit_bounds(self):
        """
        [SIGNAL 1: ABSOLUTE BOUNDARIES]
        Determines the project's start and end dates for temporal normalization.
        """
        if self.is_git_enabled:
            try:
                # Get Most Recent Commit (Max Time)
                res_max = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                    [_GIT_BIN, "log", "-1", "--format=%ct"],
                    cwd=self.root,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=self._git_limit(),
                )
                if res_max.stdout.strip():
                    self.repo_max_time = float(res_max.stdout.strip())

                # Get First Commit (Min Time)
                res_min = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                    [_GIT_BIN, "rev-list", "--max-parents=0", "HEAD"],
                    cwd=self.root,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=self._git_limit(),
                )
                first_commits = res_min.stdout.strip().split("\n")
                if first_commits and first_commits[0]:
                    # first_commits[0] is git's own prior stdout (git rev-list), not external input.
                    res_min_time = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute
                        [_GIT_BIN, "log", "-1", "--format=%ct", first_commits[0]],
                        cwd=self.root,
                        capture_output=True,
                        text=True,
                        check=True,
                        timeout=self._git_limit(),
                    )
                    if res_min_time.stdout.strip():
                        self.repo_min_time = float(res_min_time.stdout.strip())

                self.logger.debug(f"Boundaries Locked (Git): {self.repo_min_time} to {self.repo_max_time}")
                return
            except Exception as e:
                self.logger.warning(f"Git boundary survey failed, falling back to FS scan: {e}")

        # Fallback: OS Walk for boundaries utilizing global Aperture configs
        ignored_dirs = self.aperture_config.get("IGNORED_DIRECTORIES", set())
        include_vendor = bool(self.aperture_config.get("INCLUDE_VENDOR", False))
        scan_limit = self.chrono_config.get("FALLBACK_SCAN_LIMIT", 25000)

        min_t, max_t = float("inf"), 0.0
        count = 0
        vendor_dirs = VendorDirectoryDetector(self.root)
        for root, dirs, files in os.walk(self.root):
            # Skip noise sectors dynamically (#4545: vendored copies too, unless the scan admits them)
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".")
                and d not in ignored_dirs
                and not (d.lower() in VIRTUALENV_CANDIDATE_NAMES and looks_like_virtualenv(Path(root) / d))
                and (include_vendor or not vendor_dirs.is_vendored((Path(root) / d).relative_to(self.root).as_posix()))
            ]
            for f in files:
                try:
                    m = os.path.getmtime(os.path.join(root, f))
                    if m < min_t:
                        min_t = m
                    if m > max_t:
                        max_t = m
                    count += 1
                except OSError:
                    pass
                if count > scan_limit:
                    break
            if count > scan_limit:
                break

        if count > 0:
            self.repo_min_time, self.repo_max_time = min_t, max_t

    def _load_ignored_revs(self) -> set:
        """Loads non-functional cosmetic commits to filter out of the churn math."""
        ignored = set()
        ignore_file = self.root / ".git-blame-ignore-revs"

        if ignore_file.exists():
            try:
                with open_source(ignore_file) as f:
                    for line in f:
                        line = line.strip()
                        # Skip comments and empty lines
                        if line and not line.startswith("#"):
                            ignored.add(line)
            except Exception as e:
                self.logger.warning(f"Could not load .git-blame-ignore-revs: {e}")

        return ignored

    def _scan_git_history(self):
        """
        [BOUNDED HISTORY SCAN]
        Streams history backwards for exactly 1 year to guarantee deep churn data,
        bypassing the coverage early-exit trap while respecting the strict time budget.
        """
        start_time = time.time()

        # 1. Establish the Denominator (Total Tracked Files)
        try:
            # #2555: `-z` disables core.quotepath quoting so paths with unusual bytes
            # are not double-quote-wrapped (keeps this denominator count consistent with
            # the census built in galaxyscope._build_file_census).
            res = subprocess.run(  # noqa: S603 -- _GIT_BIN resolved absolute, fixed args
                [_GIT_BIN, "ls-files", "-z"],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=True,
                timeout=self._git_limit(),
            )
            tracked_files = {nfc(p) for p in res.stdout.split("\0") if p}  # #3815: keyed as the scan stores
            total_files = len(tracked_files)
        except Exception as e:
            self.logger.warning(f"Chronometer: git ls-files failed ({e}). Aborting stream to prevent timeout trap.")
            return

        # ======================================================================
        # DEFENSIVE ARCHITECTURE: Compute & RAM Starvation Guard
        # Parsing a decade-long Git log for a monolithic repository will crash
        # the CI/CD runner by exhausting available RAM and stalling the CPU.
        # We enforce a dual-axis kill switch:
        # Axis 1 (Volume): Stop scanning once 50% of active files are mapped (max 5000).
        # Axis 2 (Time): Hard abort after 'timeout_limit' seconds.
        # ======================================================================
        # #2976: a tiny subtree's year-log parses in milliseconds -- the 50% early
        # exit only ever protected monorepo scans, and on a 6-file control-corpus
        # folder it stopped after mapping 3 files, leaving the rest with no history
        # at all. Full coverage at or below 200 files; the monorepo math is
        # unchanged above that, and the Axis-2 time budget still applies to both.
        required_files = total_files if total_files <= 200 else min(int(total_files * 0.50), 5000)
        timeout_limit = self.chrono_config.get("STREAM_TIMEOUT_SECONDS", 15.0)
        since = _since_arg()
        if self.history_as_of:
            # temporal-crucible#29: the whole window, every time. Neither guard may
            # fire: which files carry history must not depend on machine speed.
            required_files = total_files + 1
            timeout_limit = float("inf")
            since = _since_arg(self.repo_max_time)

        self.logger.info(
            f"Chronometer: Engaging 1-Year Historical Sweep ({since}). Budget: {timeout_limit}s"
            + (" [as-of HEAD]" if self.history_as_of else "")
        )

        ignored_hashes = self._load_ignored_revs()

        # 3. The Command: Limit Git to the last year of commits.
        # This generates massive churn spikes without getting bogged down in decade-old bedrock.
        # #2976: `--relative -- .` scopes the stream to the scanned subtree and names
        # files relative to cwd. Without it, a subdirectory scan streams the WHOLE
        # repo's log (burning the time budget on unrelated files) and `--name-only`
        # emits repo-relative paths while `git ls-files` above emits cwd-relative
        # ones -- so churn_map/mtime_map would be keyed differently from both the
        # tracked-files denominator and the scanner's scan-root-relative rel_path,
        # and every lookup would miss. At the repository root both flags are no-ops:
        # the output is byte-identical to the previous command.
        # #3815: `core.quotepath=off` -- by default git octal-escapes a non-ASCII path in
        # `--name-only` output, so such a file never matched its churn / author / mtime entry.
        cmd = [
            _GIT_BIN,
            "-c",
            "core.quotepath=off",
            "log",
            since,
            "--name-only",
            "--relative",
            "--pretty=format:@@GIT_COMMIT@@|%H|%at|%ct|%an",
            "--no-merges",
            "--",
            ".",
        ]

        # Execute the stream
        processed_events, _ = self._stream_git_log(
            cmd,
            ignored_hashes,
            tracked_files,
            required_files,
            timeout_limit,
            start_time,
        )

        if self.history_as_of:
            self._backfill_last_commit_times(tracked_files, ignored_hashes)

        try:
            self._scan_activity(tracked_files, ignored_hashes)
        except Exception as e:  # the readings are an extra: a failure must never cost the scan its history
            self.activity_complete = False
            self.logger.error(f"Activity pass failure: {e}")

        duration = time.time() - start_time

        # Filter our churn map to only count currently tracked files for the final pct
        coverage_achieved = len([k for k in self.churn_map if k in tracked_files])
        pct = coverage_achieved / max(total_files, 1) * 100

        self.logger.info(
            f"Temporal Sync Complete | Sweep finished in {duration:.2f}s. "
            f"Achieved {pct:.1f}% active coverage ({coverage_achieved}/{total_files} files via {processed_events} events)."
        )

    def _stream_git_log(
        self,
        cmd: list[str],
        ignored_hashes: set,
        tracked_files: set,
        required_files: int,
        timeout_limit: float,
        start_time: float,
    ) -> tuple[int, bool]:
        """Executes Git log via Popen stream, halting dynamically based on coverage or time."""
        processed_lines = 0
        process = None
        current_ts = self.repo_max_time
        current_ct = self.repo_max_time
        current_author = "Unknown"
        skip_current_commit = False
        reached_target = False

        # Local tracker to ensure we only count files that currently exist
        valid_files_seen: set[str] = set()

        try:
            process = subprocess.Popen(  # noqa: S603 -- cmd is built above from _GIT_BIN + fixed args, no external input
                cmd,
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            # Safe: type-narrowing for mypy, not a runtime security gate --
            # stdout=subprocess.PIPE above guarantees this is never None.
            assert process.stdout is not None  # noqa: S101

            # The guard in the loop runs only when git prints a line; the watchdog ends a silent git (#12438).
            watchdog = GitWatchdog(process, budget_s=timeout_limit - (time.time() - start_time))
            for line in watchdog.lines(process.stdout):
                # [TIMEOUT GUARD] Enforce the hard compute timeout
                if time.time() - start_time > timeout_limit:
                    break

                # [COVERAGE GUARD] Enforce the dynamic file coverage target
                if len(valid_files_seen) >= required_files:
                    reached_target = True
                    break

                clean_line = line.strip()
                if not clean_line:
                    continue

                # Check if this is the commit header (@@GIT_COMMIT@@|Hash|Timestamp|Author)
                # Header: @@GIT_COMMIT@@|hash|author-time|committer-time|author
                if clean_line.startswith("@@GIT_COMMIT@@|"):
                    parts = clean_line.split("|", 4)
                    if len(parts) >= 4 and parts[2].isdigit() and parts[3].isdigit():
                        commit_hash = parts[1]
                        current_ct = float(parts[3])
                        skip_current_commit = commit_hash in ignored_hashes
                        if skip_current_commit:
                            continue
                        current_ts = float(parts[2])
                        current_author = parts[4].strip() if len(parts) > 4 else "Unknown"
                        continue

                if clean_line.startswith('"') and clean_line.endswith('"'):
                    clean_line = clean_line[1:-1]

                path_key = nfc(Path(clean_line).as_posix())  # #3815: the scan's stored (NFC) path

                # temporal-crucible#29: change entropy counts EVERY non-merge commit in
                # the window, ignored revs included -- that is the validated HCM1_LD_30
                # definition, whose evidence this column carries. Bucketed by committer
                # time, like the variant sweep that selected it.
                self._record_hcm_change(path_key, current_ct)

                if skip_current_commit:
                    continue

                # Only count towards our goal if it's an active file (avoids being tricked by renamed/deleted files)
                if path_key in tracked_files:
                    valid_files_seen.add(path_key)

                # Track Churn
                self.churn_map[path_key] = self.churn_map.get(path_key, 0) + 1

                # Track Ownership Entropy
                if path_key not in self.author_map:
                    self.author_map[path_key] = {}
                self.author_map[path_key][current_author] = self.author_map[path_key].get(current_author, 0) + 1

                # Track Stability (MTime)
                if current_ts > self.mtime_map.get(path_key, 0.0):
                    self.mtime_map[path_key] = current_ts

                processed_lines += 1

            if watchdog.fired:
                self.logger.warning(
                    f"git log went silent: history sweep stopped at its {timeout_limit}s budget. Churn is partial."
                )

        except Exception as e:
            self.logger.error(f"Git log streaming failure: {e}")
        finally:
            # ==================================================================
            # DEFENSIVE ARCHITECTURE: Zombie Process & FD Leak Prevention
            # Because our Compute Guards will frequently break the Popen stream
            # *before* Git finishes outputting the log, the OS pipe remains open.
            # If we do not explicitly send a SIGKILL and flush the File Descriptors
            # via communicate(), we will spawn thousands of Zombie Processes that
            # will eventually take down the host machine.
            # ==================================================================
            if process:
                process.kill()
                process.communicate()
                if process.stdout:
                    process.stdout.close()
                if process.stderr:
                    process.stderr.close()

        return processed_lines, reached_target

    # temporal-crucible#29: HCM1_LD_30 -- 30-day periods over the 365-day window,
    # share-weighted attribution, linear decay by period midpoint. Frozen: this is
    # the variant validated out-of-selection (AUC 0.868 vs LOC 0.830 on fresh bug
    # labels); change a parameter and the column no longer carries that evidence.
    _HCM_PERIOD_DAYS = 30
    _HCM_WINDOW_DAYS = 365
    _HCM_N_PERIODS = math.ceil(_HCM_WINDOW_DAYS / _HCM_PERIOD_DAYS)

    def _record_hcm_change(self, path_key: str, commit_time: float) -> None:
        age_days = max(self.repo_max_time - commit_time, 0.0) / 86400.0
        k = min(int(age_days // self._HCM_PERIOD_DAYS), self._HCM_N_PERIODS - 1)
        bucket = self.hcm_period_counts.setdefault(k, {})
        bucket[path_key] = bucket.get(path_key, 0) + 1
        self._change_entropy = None

    def _compute_change_entropy(self) -> dict[str, float]:
        """Hassan's History Complexity Metric, HCM1 attribution with linear decay.

        Per period: H = -sum p_i log2 p_i over the change counts of the files
        changed in it, normalised by log2(n_files) (periods with < 2 files add
        nothing). A file's score = sum over periods of
        decay(age) * (its share of the period's changes) * H, with
        decay = max(0, 1 - age / 365) and age = the period's midpoint in days.
        High = the file kept changing while change was scattered across the code.
        """
        scores: dict[str, float] = {}
        for k, counts in self.hcm_period_counts.items():
            n = len(counts)
            if n < 2:
                continue
            total = sum(counts.values())
            h = -sum((c / total) * math.log2(c / total) for c in counts.values()) / math.log2(n)
            age = k * self._HCM_PERIOD_DAYS + self._HCM_PERIOD_DAYS / 2.0
            weight = max(0.0, 1.0 - age / self._HCM_WINDOW_DAYS)
            if h == 0.0 or weight == 0.0:
                continue
            for path, c in counts.items():
                scores[path] = scores.get(path, 0.0) + weight * (c / total) * h
        return scores

    def _backfill_last_commit_times(
        self,
        tracked_files: set,
        ignored_hashes: set,
        target: dict[str, float] | None = None,
        max_commits: int | None = None,
        dated: dict[str, float] | None = None,
    ) -> bool:
        """temporal-crucible#29: date every tracked file the window missed by its last
        ancestor commit (same filters as the window: --no-merges, ignored revs).

        Without this, a file untouched for over a year falls back to its filesystem
        mtime -- the checkout time -- and reads as freshly changed. Streams newest
        first and stops once every missing file is dated. A file with no qualifying
        commit at all (only ever touched by merges or ignored revs) is dated at the
        repository's first commit: the oldest age history can support.
        """
        # `target` / `max_commits` serve the activity readings: they date into their own map and stop after a fixed number of commits, so a normal
        # scan never changes the maps the churn and stability gauges read. The as-of call passes neither and behaves exactly as before.
        out = self.mtime_map if target is None else target
        already = self.mtime_map if dated is None else dated
        missing = {p for p in tracked_files if p not in already and p not in out}
        if not missing:
            return True
        complete = True
        seen_commits = 0
        cmd = [
            _GIT_BIN,
            "-c",
            "core.quotepath=off",
            "log",
            "--name-only",
            "--relative",
            "--pretty=format:@@GIT_COMMIT@@|%H|%at",
            "--no-merges",
            "--",
            ".",
        ]
        process = None
        current_ts = None
        try:
            process = subprocess.Popen(  # noqa: S603 -- cmd is built from _GIT_BIN + fixed args, no external input
                cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
            )
            assert process.stdout is not None  # noqa: S101 -- type narrowing only
            watchdog = GitWatchdog(process, idle_s=self._git_limit())
            for line in watchdog.lines(process.stdout):
                clean_line = line.strip()
                if not clean_line:
                    continue
                if clean_line.startswith("@@GIT_COMMIT@@|"):
                    seen_commits += 1
                    if max_commits is not None and seen_commits > max_commits:
                        complete = False
                        break
                    parts = clean_line.split("|", 2)
                    if len(parts) == 3 and parts[2].isdigit():
                        current_ts = None if parts[1] in ignored_hashes else float(parts[2])
                    continue
                if current_ts is None:
                    continue
                if clean_line.startswith('"') and clean_line.endswith('"'):
                    clean_line = clean_line[1:-1]
                path_key = nfc(Path(clean_line).as_posix())
                if path_key in missing:
                    out[path_key] = current_ts
                    missing.discard(path_key)
                    if not missing:
                        break
            if watchdog.fired:
                complete = False
                self.logger.warning("git log went silent: stopped dating files by their last commit.")
        except Exception as e:
            complete = False
            self.logger.error(f"Git log backfill failure: {e}")
        finally:
            if process:
                process.kill()
                process.communicate()
                if process.stdout:
                    process.stdout.close()
        if complete:
            for path_key in missing:
                out[path_key] = self.repo_min_time
        return complete

    def _scan_activity(self, tracked_files: set, ignored_hashes: set) -> None:
        """The activity readings: one complete pass over the year before HEAD's commit time (never cut by file coverage or by time), then dating of
        the files the year did not touch. Same filters as the churn pass (non-merge commits, ignored revisions left out, scan-root-relative paths).
        Cut only by a commit count, so the result is a function of the history and not of machine speed."""
        max_commits = int(self.chrono_config.get("ACTIVITY_MAX_COMMITS", 150000))
        cmd = [
            _GIT_BIN,
            "-c",
            "core.quotepath=off",
            "log",
            f"--since=@{int(self.repo_max_time) - _YEAR_SECONDS}",
            "--name-only",
            "--relative",
            "--pretty=format:@@GIT_COMMIT@@|%H|%at|%an",
            "--no-merges",
            "--",
            ".",
        ]
        recent_floor = self.repo_max_time - 90 * 86400
        process = None
        seen = 0
        skip = False
        ts = 0.0
        author = "Unknown"
        complete = True
        try:
            process = subprocess.Popen(  # noqa: S603 -- cmd is built from _GIT_BIN + fixed args, no external input
                cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
            )
            assert process.stdout is not None  # noqa: S101 -- type narrowing only
            watchdog = GitWatchdog(process, idle_s=self._git_limit())
            for line in watchdog.lines(process.stdout):
                clean = line.strip()
                if not clean:
                    continue
                if clean.startswith("@@GIT_COMMIT@@|"):
                    seen += 1
                    if seen > max_commits:
                        complete = False
                        break
                    parts = clean.split("|", 3)
                    skip = len(parts) < 3 or not parts[2].isdigit() or parts[1] in ignored_hashes
                    if not skip:
                        ts = float(parts[2])
                        author = parts[3].strip() if len(parts) > 3 else "Unknown"
                    continue
                if skip:
                    continue
                if clean.startswith('"') and clean.endswith('"'):
                    clean = clean[1:-1]
                key = nfc(Path(clean).as_posix())
                if key not in tracked_files:
                    continue
                self.act_commits[key] = self.act_commits.get(key, 0) + 1
                if ts >= recent_floor:
                    self.act_recent[key] = self.act_recent.get(key, 0) + 1
                who = self.act_authors.setdefault(key, {})
                who[author] = who.get(author, 0) + 1
                if ts > self.act_last.get(key, 0.0):
                    self.act_last[key] = ts
            if watchdog.fired:
                complete = False
                self.logger.warning("git log went silent: the activity readings are not available for this scan.")
        except Exception as e:
            complete = False
            self.logger.error(f"Activity pass streaming failure: {e}")
        finally:
            if process:
                process.kill()
                process.communicate()
                if process.stdout:
                    process.stdout.close()
        self.activity_complete = complete
        if not complete:
            return
        # Files the year did not touch: date them by their last commit, cut by a commit count (as-of scans were dated by the as-of backfill already).
        if self.history_as_of:
            self.last_commit_map = {
                p: t for p, t in self.mtime_map.items() if p in tracked_files and p not in self.act_last
            }
        else:
            self._backfill_last_commit_times(
                tracked_files,
                ignored_hashes,
                target=self.last_commit_map,
                max_commits=int(self.chrono_config.get("ACTIVITY_DATING_MAX_COMMITS", 250000)),
                dated=self.act_last,
            )

    def _survey_filesystem_mtimes(self):
        """OS-level fallback to populate mtime_map in non-Git environments."""
        for root, _, files in os.walk(self.root):
            for name in files:
                try:
                    full_path = Path(root) / name
                    rel_path = nfc(full_path.relative_to(self.root).as_posix())  # #3815: stored form
                    self.mtime_map[rel_path] = os.path.getmtime(full_path)
                except (OSError, ValueError):
                    continue

    def get_file_history_metrics(self, rel_path: str) -> dict[str, Any]:
        """
        ========================================================================
        DEFENSIVE ARCHITECTURE: Zero-I/O Thread Safety
        This method is called thousands of times per second by the isolated
        Multi-Processing worker pool during Phase 1. If it triggered disk reads
        or Git CLI commands, it would cause an IPC deadlock. All lookups here
        are guaranteed to be O(1) RAM dictionary accesses.
        ========================================================================
        """
        lookup_key = nfc(Path(rel_path).as_posix())  # #3815: the maps are keyed in NFC

        # Stability (MTime) lookup
        mtime = self.mtime_map.get(lookup_key)
        if mtime is None:
            try:
                mtime = os.path.getmtime(self.root / rel_path)
            except OSError:
                mtime = self.repo_max_time

        # Churn lookup
        commit_count = self.churn_map.get(lookup_key, 0)

        if self._change_entropy is None:
            self._change_entropy = self._compute_change_entropy()

        out: dict[str, Any] = {
            # Unusable history (#4548) reports the neutral, as churn and stability do.
            "change_entropy": round(self._change_entropy.get(lookup_key, 0.0), 6) if self.history_reliable else 0.0,
            "commit_count": commit_count,
            "mtime": mtime,
            "repo_min_time": self.repo_min_time,
            "repo_max_time": self.repo_max_time,
            "is_git_tracked": self.is_git_enabled,
            "authors": self.author_map.get(lookup_key, {}),
        }
        if not self.history_reliable:
            out["history_unreliable"] = True  # #4548: added only when set
        elif self.is_git_enabled and self.activity_complete:
            # The activity readings in plain units (wiki 08-27). A reading is added only when measured; NULL downstream means "not measured".
            who = self.act_authors.get(lookup_key, {})
            out["commits_365d"] = self.act_commits.get(lookup_key, 0)
            out["commits_90d"] = self.act_recent.get(lookup_key, 0)
            out["authors_365d"] = len(who)
            if who:
                out["top_author_share_365d"] = round(max(who.values()) / sum(who.values()), 3)
            last = self.act_last.get(lookup_key, self.last_commit_map.get(lookup_key))
            if last is not None:
                out["days_since_last_change"] = round(max(self.repo_max_time - last, 0.0) / 86400.0, 1)
        return out
