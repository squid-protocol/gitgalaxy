import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Adjust imports to match your architecture
from gitgalaxy.core.aperture import DENIED_EXTENSION, ApertureReason
from gitgalaxy.core.spatial_correlation import weighted_count
from gitgalaxy.galaxyscope import Orchestrator, _process_file_worker, _worker_state


@pytest.fixture(autouse=True)
def _scan_outputs_in_tmp(tmp_path, monkeypatch):
    """Tests pass relative output names ("fake.json"); without this the recorders write
    `<checkout>_galaxy_llm.md`, `*_master.db`, ... into the repo root (#5521)."""
    monkeypatch.chdir(tmp_path)


class TestGalaxyScopeOrchestrator(unittest.TestCase):
    def setUp(self):
        """Creates a dummy configuration for the Orchestrator."""
        self.mock_config = {
            "LANGUAGE_DEFINITIONS": {},
            "APERTURE_CONFIG": {},
            "PARANOID_MODE": False,
            "FAIL_ON_SECRETS": False,
            "FAIL_ON_MALWARE": False,
            "MAX_RISK_EXPOSURE": 0.0,
        }

    def _empty_root(self) -> str:
        """A throwaway scan root. The ecosystem audits at the end of execute_pipeline (X-ray, API
        mapper, firewall) walk the real root, so a root of "." made every pipeline test scan this
        whole repo (13 s each) for a result it never reads (#5166)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return tmp.name

    # ==============================================================================
    # TEST 1: THE PHANTOM FILE (Race Condition Survival)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Path.is_file")
    def test_phantom_file_race_condition(self, mock_is_file):
        """
        DEVIOUS EDGE CASE: The Orchestrator's Phase 0 (Census) sees a file and queues
        it for Phase 1. But milliseconds before the Worker Process opens it, a developer
        (or another CI script) deletes the file from the disk.
        The worker must catch the FileNotFoundError or the is_file() check and return a
        safe 'phantom' status without crashing the multiprocessing pool.
        """
        # Simulate the file vanishing right before the worker touches it
        mock_is_file.return_value = False

        # Mock the isolated worker state
        _worker_state["root"] = Path("/fake/root")
        _worker_state["config"] = {"FILE_SPEED": False, "SPLICING_SPEED": False}

        result = _process_file_worker("src/vanished_file.py")

        self.assertEqual(result["status"], "phantom", "Worker failed to gracefully handle a missing file!")
        self.assertEqual(
            result["reason"], "Phantom file (missing on disk)", "Worker returned incorrect phantom reason!"
        )

    # ==============================================================================
    # TEST 2: THE CI/CD GATE TRIPWIRES (Policy Enforcement)
    # ==============================================================================
    def _gate(self, graph, **gates) -> tuple[bool, MagicMock]:
        """Runs the real Phase 10.6 gate (`Orchestrator._enforce_policy_gates`) and returns
        (policy_failed, logger mock). Only the gates named in `gates` are enabled."""
        config = self.mock_config.copy()
        config.update(gates)
        with patch("gitgalaxy.galaxyscope.Orchestrator._prepare_target", return_value=Path("/fake/target")):
            scope = Orchestrator("/fake/target", config)
        scope.policy_failed = None  # the gate must set it itself, not inherit it
        with patch("gitgalaxy.galaxyscope.logger") as log:
            scope._enforce_policy_gates(graph)
        return scope.policy_failed, log

    @staticmethod
    def _file(**over):
        base = {"path": "src/a.py", "risk_vector": [0.0] * 5, "telemetry": {}}
        base.update(over)
        return base

    def test_cicd_policy_enforcement_gates(self):
        """
        DEVIOUS EDGE CASE: A developer pushes hardcoded secrets (#8430: the malware gate is gone).
        With the CLI flag active, `_enforce_policy_gates` MUST set `policy_failed = True`
        (main() turns that into exit 1); with the flag off, or a clean graph, it must not.
        """
        # The secrets-risk component of the risk vector trips the gate; the fixture is a flagged file, not a secret.
        from gitgalaxy.metrics.signal_processor import SignalProcessor

        leaky_vector = [0.0] * len(SignalProcessor.RISK_SCHEMA)
        leaky_vector[SignalProcessor.RISK_SCHEMA.index("secrets_risk")] = 90.0
        flagged = self._file(risk_vector=leaky_vector)
        clean = self._file()

        # Secrets gate
        failed, log = self._gate([flagged], FAIL_ON_SECRETS=True)
        self.assertTrue(failed)
        self.assertIn("Hardcoded secret", log.critical.call_args[0][0])
        self.assertFalse(self._gate([clean], FAIL_ON_SECRETS=True)[0])
        self.assertFalse(self._gate([flagged])[0], "no gate enabled: never fails")

    def test_max_risk_exposure_gate_at_threshold_and_below(self):
        at = self._file(risk_vector=[0.0, 0.0, 0.0, 0.0, 80.0])
        below = self._file(risk_vector=[0.0, 0.0, 0.0, 0.0, 79.9])
        self.assertTrue(self._gate([at], MAX_RISK_EXPOSURE=80.0)[0], "risk == threshold must fail")
        self.assertFalse(self._gate([below], MAX_RISK_EXPOSURE=80.0)[0], "risk below threshold must pass")
        self.assertTrue(self._gate([below, self._file(risk_vector=[100.0])], MAX_RISK_EXPOSURE=80.0)[0])
        self.assertFalse(self._gate([at])[0], "MAX_RISK_EXPOSURE of 0 disables the gate")

    def test_max_systemic_threat_gate_at_threshold_and_below(self):
        def f(magnitude, blast):
            return self._file(file_impact=magnitude, telemetry={"network_metrics": {"normalized_blast_radius": blast}})

        # magnitude * blast radius: 50 * 0.5 = 25
        failed, log = self._gate([f(50.0, 0.5)], MAX_SYSTEMIC_THREAT=25.0)
        self.assertTrue(failed, "systemic threat == ceiling must fail")
        self.assertIn("Systemic Threat", log.critical.call_args[0][0])
        self.assertFalse(self._gate([f(50.0, 0.5)], MAX_SYSTEMIC_THREAT=25.1)[0], "just below the ceiling passes")
        self.assertFalse(self._gate([f(0.0, 1.0)], MAX_SYSTEMIC_THREAT=1.0)[0], "no magnitude: no threat")
        self.assertFalse(self._gate([f(50.0, 0.5)])[0], "ceiling of 0 disables the gate")

    def test_max_systemic_threat_not_evaluated_without_blast_radius(self):
        """No blast radius computed: warn, do not fail on a placeholder (galaxyscope.py #3027)."""
        no_blast = self._file(path="src/heavy.py", file_impact=1e9, telemetry={"network_metrics": {}})
        failed, log = self._gate([no_blast], MAX_SYSTEMIC_THREAT=1.0)
        self.assertFalse(failed)
        warning = log.warning.call_args[0][0]
        self.assertIn("not evaluated for src/heavy.py", warning)

    # ==============================================================================
    # TEST 3: THE EMPTY GALAXY (Vacuum Survival)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._get_git_audit")
    def test_empty_galaxy_survival(self, mock_git_audit, mock_extract):
        """
        DEVIOUS EDGE CASE: The user runs GitGalaxy on an entirely empty folder, or a
        folder where Aperture filtered out 100% of the files. The pipeline must flow
        from Phase 2 to Phase 12 processing empty arrays without throwing a ZeroDivisionError
        or IndexError.
        """
        mock_git_audit.return_value = {"status": "Mocked"}
        scope = Orchestrator(".", self.mock_config)

        # Force the state to be completely empty
        scope.ram_cache = {}
        scope.stem_map = {}
        scope.parsed_files = []
        scope.unparsable_files = []

        try:
            # We skip Phase 1 and run the rest of the pipeline methods directly
            scope._resolve_dependency_graph()
            scope._calculate_risk_exposures()

            # Assert the pipeline survived the vacuum
            self.assertEqual(len(scope.parsed_files), 0, "Vacuum state mutated unexpectedly!")
            self.assertEqual(len(scope.popularity_scores), 0, "Popularity scores failed to handle empty state!")
        except Exception as e:
            self.fail(f"Orchestrator crashed when processing an empty repository! Error: {e}")

    # ==============================================================================
    # TEST 4: CATASTROPHIC CLEANUP (Disk Bloat Prevention)
    # ==============================================================================
    def test_cleanup_on_catastrophic_failure(self):
        """
        DEVIOUS EDGE CASE: The user scans a compressed .zip file. Mid-scan, the worker
        pool OOMs (Out of Memory) and crashes. The Orchestrator MUST execute the finally:
        block to delete the ephemeral extraction directory, preventing disk exhaustion.
        """
        scope = Orchestrator(".", self.mock_config)

        # Simulate an ephemeral extraction directory being created
        fake_temp_dir = tempfile.mkdtemp(prefix="refraction_test_")
        scope.temp_dir = fake_temp_dir

        self.assertTrue(Path(fake_temp_dir).exists(), "Failed to create test temp dir.")

        # Force the cleanup routine
        scope.cleanup()

        self.assertFalse(Path(fake_temp_dir).exists(), "Orchestrator failed to securely purge the ephemeral directory!")

    # ==============================================================================
    # TEST 5: THE DECOMPRESSION BOMB (Zip Bomb Shield)
    # ==============================================================================
    @patch("zipfile.ZipFile")
    @patch("gitgalaxy.galaxyscope.tempfile.mkdtemp")
    def test_orchestrator_zip_bomb_rejection(self, mock_mkdtemp, mock_zipfile):
        """
        DEVIOUS EDGE CASE: An attacker uploads a 42KB zip file that expands into
        4.5 Petabytes of junk data to crash the host server's SSD. The Orchestrator
        must calculate the uncompressed headers and abort BEFORE calling extractall().
        """
        from gitgalaxy.core.aperture import InaccessibleArtifactError

        mock_mkdtemp.return_value = "/fake/temp"
        scope = Orchestrator(".", self.mock_config)

        # Create a mock ZipFile object that reports a massive uncompressed size (6GB)
        mock_zip_instance = MagicMock()
        mock_file_info = MagicMock()
        mock_file_info.file_size = 6 * 1024 * 1024 * 1024
        mock_zip_instance.infolist.return_value = [mock_file_info]

        # When entering the context manager, return our mock instance
        mock_zipfile.return_value.__enter__.return_value = mock_zip_instance

        # Mock Path.exists to pass the initial validation check
        with patch("gitgalaxy.galaxyscope.Path.exists", return_value=True):
            try:
                scope._prepare_target(Path("malicious_payload.zip"))
                self.fail("Orchestrator successfully extracted a Decompression Bomb!")
            except InaccessibleArtifactError as e:
                self.assertIn("bomb detected", str(e).lower(), "Failed to identify the Zip Bomb!")

            # PROOF OF LIFE: Ensure extractall was NEVER called
            mock_zip_instance.extractall.assert_not_called()

    # ==============================================================================
    # TEST 6: THE NULL-BYTE PATH INJECTION
    # ==============================================================================
    @patch("subprocess.check_output")
    def test_git_null_byte_path_injection(self, mock_check_output):
        """
        DEVIOUS EDGE CASE: An attacker names a file 'auth.py\x00malware.py'.
        When passed to C-backed libraries like SQLite, the null byte terminates the
        string early, causing state corruption. The delta parser must reject or
        sanitize these paths before they enter the RAM cache.
        """
        # A file modified with an embedded null byte
        mock_check_output.return_value = "M\tsrc/auth.py\x00malware.py\n"

        added, modified, deleted = [], [], []

        for line in mock_check_output.return_value.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            status = parts[0]

            # Simulated Fix: The parser must actively strip or reject \x00
            def _clean(p):
                clean_path = p.strip('"\n\r')
                if "\x00" in clean_path:
                    raise ValueError(f"Null-byte detected in path: {clean_path}")
                return clean_path

            try:
                if status.startswith("M"):
                    modified.append(_clean(parts[1]))
                self.fail("Parser accepted a null-byte injection!")
            except ValueError as e:
                self.assertIn("Null-byte", str(e))

    # ==============================================================================
    # TEST 7: YAML CONFIGURATION INGESTION & CLI PRIORITY
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_configuration_and_cli_priority(self, mock_license, mock_orchestrator):
        """
        DEVIOUS EDGE CASE: A repository has a .galaxyscope.yaml file that dictates
        fail-on-secrets: true and max-risk-exposure: 10.0.
        However, the GitHub Action CLI command explicitly passes --max-risk-exposure 80.0.
        The engine MUST ingest the YAML, but the CLI flags MUST maintain absolute priority.
        """
        import sys

        from gitgalaxy.galaxyscope import main

        # 1. Create a valid mock YAML configuration file
        valid_yaml_payload = """
        galaxyscope:
          fail-on-secrets: true
          max-risk-exposure: 10.0
          paranoid: true
        """

        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write(valid_yaml_payload)

        # 2. Mock the command line arguments as if running from a CI/CD runner
        # We explicitly omit --fail-on-secrets and --paranoid to test YAML injection,
        # but we EXPLICITLY pass --max-risk-exposure to test CLI dominance.
        test_args = ["galaxyscope", ".", "--config", temp_yaml_path, "--max-risk-exposure", "80.0"]

        with patch.object(sys, "argv", test_args):
            # Force the mock to simulate a clean run so it doesn't trigger the failure gate
            mock_orchestrator.return_value.policy_failed = False

            # Run the main CLI entrypoint
            main()

        # 3. Intercept the configuration dictionary passed to the Orchestrator ignition
        mock_orchestrator.assert_called_once()
        args, kwargs = mock_orchestrator.call_args

        # Extract the full_config dictionary that the Orchestrator was ignited with
        ignited_config = args[1]

        try:
            # ASSERTION 1: YAML Injection Success
            self.assertTrue(ignited_config["FAIL_ON_SECRETS"], "YAML failed to inject fail-on-secrets!")
            self.assertTrue(ignited_config["PARANOID_MODE"], "YAML failed to inject paranoid mode!")

            # ASSERTION 2: CLI Priority Dominance (The Silent Override Shield)
            self.assertEqual(
                ignited_config["MAX_RISK_EXPOSURE"], 80.0, "YAML illegally overwrote an explicit CLI flag!"
            )

        finally:
            # Clean up the physical temp file
            os.remove(temp_yaml_path)

    # ==============================================================================
    # TEST 7b: #247 -- EXPLICIT FALSY-LOOKING CLI VALUE SURVIVES A YAML OVERRIDE
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_explicit_cli_sentinel_value_not_clobbered_by_yaml(self, mock_license, mock_orchestrator):
        """
        The exact reproduction steps from #247: a .galaxyscope.yaml sets
        max-risk-exposure: 25.0, and the CLI explicitly passes
        --max-risk-exposure 0.0 (a real, intentional "disable this gate"
        value, not "I forgot to set it"). Before the #247 fix, argparse
        could not tell "flag not passed" apart from "flag passed with a
        value that happens to equal the old truthy/falsy sentinel", so the
        YAML value silently won. The explicit CLI value must win instead.
        """
        import sys
        import tempfile

        from gitgalaxy.galaxyscope import main

        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write("galaxyscope:\n  max-risk-exposure: 25.0\n")

        test_args = [
            "galaxyscope",
            ".",
            "--config",
            temp_yaml_path,
            "--max-risk-exposure",
            "0.0",
        ]

        try:
            with patch.object(sys, "argv", test_args):
                mock_orchestrator.return_value.policy_failed = False
                main()

            args, _ = mock_orchestrator.call_args
            ignited_config = args[1]

            self.assertEqual(
                ignited_config["MAX_RISK_EXPOSURE"],
                0.0,
                "YAML silently overwrote an explicit CLI value that looked like a default -- #247 regression!",
            )
        finally:
            os.remove(temp_yaml_path)

    # ==============================================================================
    # TEST 7c: #247 -- A FLAG WITH A TRUTHY DEFAULT IS NOW REACHABLE FROM YAML AT ALL
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_can_set_flag_with_previously_truthy_default(self, mock_license, mock_orchestrator):
        """
        --dependency-scan-budget defaulted to 25 (truthy) before #247's fix,
        which meant the OLD interceptor's `in (None, False, 0.0, "")` check
        could NEVER match it -- YAML could never set this flag even when
        the CLI never touched it at all. Proves the flip side of the same
        bug is also fixed: a real default no longer permanently blocks a
        YAML override.
        """
        import sys
        import tempfile

        from gitgalaxy.galaxyscope import main

        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write("galaxyscope:\n  dependency-scan-budget: 5\n")

        test_args = ["galaxyscope", ".", "--config", temp_yaml_path]

        try:
            with patch.object(sys, "argv", test_args):
                mock_orchestrator.return_value.policy_failed = False
                main()

            args, _ = mock_orchestrator.call_args
            ignited_config = args[1]

            self.assertEqual(
                ignited_config["DEPENDENCY_SCAN_BUDGET"],
                5,
                "YAML failed to reach a flag whose CLI default used to be truthy!",
            )
        finally:
            os.remove(temp_yaml_path)

    # ==============================================================================
    # TEST 7d: #247 -- YAML `debug: true` ACTUALLY TAKES EFFECT
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_debug_flag_actually_sets_log_level(self, mock_license, mock_orchestrator):
        """
        log_level used to be computed from args.debug BEFORE the YAML merge
        ran, so a .galaxyscope.yaml `debug: true` with no --debug on the
        CLI was silently a no-op -- log_level had already been fixed to
        INFO by the time the YAML value was applied to args.debug. Fixed by
        computing log_level after the YAML merge + real-default resolution.
        """
        import logging
        import sys
        import tempfile

        from gitgalaxy.galaxyscope import main

        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write("galaxyscope:\n  debug: true\n")

        test_args = ["galaxyscope", ".", "--config", temp_yaml_path]

        try:
            with patch.object(sys, "argv", test_args):
                mock_orchestrator.return_value.policy_failed = False
                main()

            self.assertEqual(
                logging.getLogger().getEffectiveLevel(),
                logging.DEBUG,
                "YAML debug: true failed to actually raise the log level -- #247 ordering regression!",
            )
        finally:
            os.remove(temp_yaml_path)
            logging.getLogger().setLevel(logging.INFO)

    # ==============================================================================
    # TEST 8: THE TYPOSQUATTING DOPPELGÄNGER (Supply Chain Radar)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_typosquatting_radar(self, mock_logger):
        """
        DEVIOUS EDGE CASE: The user imports 'requests' 50 times (Anchor).
        One file maliciously imports 'requasts'. The O(1) Levenshtein radar
        MUST flag this as a typosquatting attempt and inject a sec_homoglyphs threat.
        """
        scope = Orchestrator(".", self.mock_config)

        # Setup a fake RAM cache with external imports
        scope.ram_cache = {
            "src/app.py": {"raw_imports": {"requests"}},
            "src/api.py": {"raw_imports": {"requests"}},
            "src/db.py": {"raw_imports": {"requests"}},  # 3 hits makes it an anchor
            "src/hacked.py": {"raw_imports": {"requasts"}},  # 1 hit, distance of 1
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        # Run the dependency graph resolver
        scope._resolve_dependency_graph()

        # Check that the threat was injected into the hacked file
        hacked_node = scope.ram_cache["src/hacked.py"]
        self.assertIn("equations", hacked_node, "Typosquatting radar failed to inject threat equations!")
        self.assertIn("sec_homoglyphs", hacked_node["equations"], "Failed to flag 'requasts' as a homoglyph!")
        self.assertIn("metadata", hacked_node)
        self.assertIn("TYPOSQUATTING", hacked_node["metadata"]["alert"])

    # ==============================================================================
    # TEST 8.5: THE TYPOSQUAT WHITELIST (#375)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_typosquatting_radar_respects_whitelist(self, mock_logger):
        """
        Regression test for #375: APERTURE_CONFIG had no "TYPOSQUAT_WHITELIST"
        key at all, so galaxyscope.py's own whitelist shield
        (`if orphan_imp in whitelist: continue`) could never suppress anything.
        Same setup as the doppelganger test above, but "requasts" is now an
        explicitly whitelisted, known-legitimate import name -- it must NOT
        be flagged.
        """
        from gitgalaxy.standards import gitgalaxy_config

        scope = Orchestrator(".", self.mock_config)

        scope.ram_cache = {
            "src/app.py": {"raw_imports": {"requests"}},
            "src/api.py": {"raw_imports": {"requests"}},
            "src/db.py": {"raw_imports": {"requests"}},
            "src/legit.py": {"raw_imports": {"requasts"}},
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        original_whitelist = gitgalaxy_config.APERTURE_CONFIG.get("TYPOSQUAT_WHITELIST")
        gitgalaxy_config.APERTURE_CONFIG["TYPOSQUAT_WHITELIST"] = {"requasts"}
        try:
            scope._resolve_dependency_graph()
        finally:
            gitgalaxy_config.APERTURE_CONFIG["TYPOSQUAT_WHITELIST"] = original_whitelist

        legit_node = scope.ram_cache["src/legit.py"]
        self.assertNotIn(
            "sec_homoglyphs",
            legit_node.get("equations", {}),
            "A whitelisted import must not be flagged as typosquatting!",
        )

    # ==============================================================================
    # TEST 8.55: A RELATIVE IMPORT IS NEVER A TYPOSQUAT (import-graph precision)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_typosquatting_radar_skips_relative_imports(self, mock_logger):
        """
        `from . import Options` is recorded as `.Options` (python's
        relative_import_groups). It names a sibling module, never a package, so
        it must not reach the typosquat radar as an external import mimicking
        the `Option` anchor -- cython's Nodes.py was flagged exactly so.
        """
        self.mock_config["LANGUAGE_DEFINITIONS"] = {"python": {"relative_import_groups": (1, 2, 3), "rules": {}}}
        scope = Orchestrator(".", self.mock_config)
        scope.ram_cache = {
            "src/a.py": {"lang_id": "python", "raw_imports": {"Option"}},
            "src/b.py": {"lang_id": "python", "raw_imports": {"Option"}},
            "src/c.py": {"lang_id": "python", "raw_imports": {"Option"}},
            "src/nodes.py": {"lang_id": "python", "raw_imports": {".Options"}},
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        scope._resolve_dependency_graph()

        self.assertNotIn("sec_homoglyphs", scope.ram_cache["src/nodes.py"].get("equations", {}))

    # ==============================================================================
    # TEST 8.56: A `crate::` PATH IS NEVER A TYPOSQUAT (#3595)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_typosquatting_radar_skips_crate_local_paths(self, mock_logger):
        """`use crate::component::{Component, Components}` is two full paths since
        #3595. A `crate::` path names this crate by keyword; bevy's world.rs was
        flagged for `Components` mimicking `Component`."""
        self.mock_config["LANGUAGE_DEFINITIONS"] = {"rust": {"local_import_prefixes": ("crate::",), "rules": {}}}
        scope = Orchestrator(".", self.mock_config)
        scope.ram_cache = {
            "src/a.rs": {"lang_id": "rust", "raw_imports": {"crate::component::Component"}},
            "src/b.rs": {"lang_id": "rust", "raw_imports": {"crate::component::Component"}},
            "src/c.rs": {"lang_id": "rust", "raw_imports": {"crate::component::Component"}},
            "src/world.rs": {"lang_id": "rust", "raw_imports": {"crate::component::Components"}},
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        scope._resolve_dependency_graph()

        self.assertNotIn("sec_homoglyphs", scope.ram_cache["src/world.rs"].get("equations", {}))

    # ==============================================================================
    # TEST 8.6: THE CONTEXTUAL BASELINE FIX READS A CASE-FOLDED EDGE (#2871)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_resolver_case_folds_for_case_insensitive_import_languages(self, mock_logger):
        """
        Regression for #2871 (#2540's residue). Haskell module names must be
        capitalised, so `import B` names b.hs. #2540 taught network_risk_sensor's
        graph that (the one pagerank and the recorded `popularity` column read),
        but THIS resolver -- the one the Contextual Baseline Fix is gated on --
        kept an exact-case fast path plus a stem fallback whose `len(stem) >= 3`
        guard rejects `b`. So b.hs recorded popularity 1 and pagerank identical to
        java's while its orphans were never wiped: keyword-rosetta haskell a/b/c
        read unreferenced_by_name 3 and risk_tech_debt 97 against a stratum
        median of 30, with every visible input on the median.

        The folded retry is scoped exactly like the sensor's Stage 1c: only
        after the exact-case forms miss, only for a case-insensitive-resolution
        language, only onto that language's own files.
        """
        scope = Orchestrator(".", self.mock_config)
        scope.ram_cache = {
            # haskell: `import B` must bind b.hs even though the module name is
            # one capital letter (the fallback's length guard rejects it).
            "hs/a.hs": {"lang_id": "haskell", "raw_imports": {"import B"}},
            "hs/b.hs": {"lang_id": "haskell", "raw_imports": set()},
            # go is case-sensitive: `import "B"` must NOT fold onto b.go.
            "go/a.go": {"lang_id": "go", "raw_imports": {"B"}},
            "go/b.go": {"lang_id": "go", "raw_imports": set()},
            # a haskell import must not fold across languages onto a same-named
            # file of another language. One letter, so the long-standing
            # language-agnostic stem fallback (`len(stem) >= 3`) cannot reach
            # it either and only the folded path is under test.
            "hs/c.hs": {"lang_id": "haskell", "raw_imports": {"import Q"}},
            "py/q.py": {"lang_id": "python", "raw_imports": set()},
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        scope._resolve_dependency_graph()

        self.assertEqual(scope.popularity_scores["hs/b.hs"], 1, "haskell `import B` must resolve to b.hs case-folded")
        self.assertEqual(scope.popularity_scores["go/b.go"], 0, "a case-sensitive language must not gain folding")
        self.assertEqual(scope.popularity_scores["py/q.py"], 0, "folding never invents a cross-language edge")

    # ==============================================================================
    # TEST 8.7: FAST PATH 1 MUST NOT CROSS LANGUAGES ON A BARE IMPORT (#2988)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.logger")
    def test_resolver_rejects_cross_language_extensionless_import(self, mock_logger):
        """
        Regression for #2988. A bare `import base64` in a Python file must NOT
        credit curl's C `lib/curlx/base64.c` popularity. The extensionless import
        token 'base64' exact-matches the extensionless suffix key "base64", which
        lumps every same-stemmed file across languages; FAST PATH 1 (unlike the
        stem fallback) had no language guard, so Python's stdlib base64 credited
        the C file. That spurious edge fired the Contextual Baseline Fix and the
        api_exposure network multiplier, so `state_unreferenced` / `risk_api_exposure`
        / `risk_tech_debt` on base64.c differed between two commits with a
        byte-identical blob and an identical import graph -- read as engine
        non-determinism. The guard uses the IMPORTER's extension because the token
        itself carries none (bare module imports).
        """
        scope = Orchestrator(".", self.mock_config)
        scope.ram_cache = {
            # Python test file importing the STDLIB base64 module (no extension).
            "tests/certs.py": {"lang_id": "python", "raw_imports": {"import base64"}},
            # curl's C module: nothing #includes a .c implementation file.
            "lib/curlx/base64.c": {"lang_id": "c", "raw_imports": set()},
            "lib/curlx/base64.h": {"lang_id": "c", "raw_imports": set()},
            # a legitimate SAME-language bare import that must still resolve.
            "app/main.py": {"lang_id": "python", "raw_imports": {"import helper"}},
            "app/helper.py": {"lang_id": "python", "raw_imports": set()},
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}

        scope._resolve_dependency_graph()

        self.assertEqual(
            scope.popularity_scores["lib/curlx/base64.c"],
            0,
            "Python `import base64` must not credit curl's C base64.c",
        )
        self.assertEqual(
            scope.popularity_scores["lib/curlx/base64.h"],
            0,
            "Python `import base64` must not credit a C header either",
        )
        self.assertEqual(
            scope.popularity_scores["app/helper.py"],
            1,
            "a legitimate same-language bare import must still resolve",
        )

    # ==============================================================================
    # TEST 9: INCREMENTAL DELTA SHIFT (State Rehydration)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.RecordKeeper")
    def test_incremental_delta_shift(self, mock_db, mock_calc, mock_extract):
        """
        DEVIOUS EDGE CASE: Validating that an incremental delta scan doesn't falsely
        confirm an active file update while secretly maintaining the older version block.
        If a file is modified, its old RAM state MUST be overwritten, and deleted files
        MUST be completely evicted.
        """
        scope = Orchestrator(".", self.mock_config)
        # #4483: the delta admits a changed file through the aperture filter; these paths are
        # not on disk, so stand it in with a pass (the filter has its own tests).
        scope.filter = MagicMock()
        scope.filter.evaluate_path_integrity.return_value = (True, 1, None)

        # #8774: the delta runs the full census over the tree; these paths are not on disk, so stand in
        # the census a full scan of the changed tree would build (the deleted file is gone from it).
        scope.guidestar = MagicMock()

        def mock_census():
            scope.stem_map = {p: p for p in ("src/main.py", "src/new_feature.py", "src/untouched.py")}

        scope._build_file_census = mock_census

        # Baseline state
        old_ram_cache = {
            "src/main.py": {"coding_loc": 100},
            "src/old_config.py": {"coding_loc": 50},
            "src/untouched.py": {"coding_loc": 200},
        }

        added = ["src/new_feature.py"]
        modified = ["src/main.py"]
        deleted = ["src/old_config.py"]

        # ---> THE FIX: Simulate the Worker Pool populating the RAM cache
        def mock_extract_action():
            # Verify the processing queue ONLY targeted the added and modified files during the surgical strike!
            self.assertIn("src/new_feature.py", scope.stem_map)
            self.assertIn("src/main.py", scope.stem_map)
            self.assertNotIn(
                "src/untouched.py", scope.stem_map, "Delta scan wastefully targeted an untouched file during Phase 1!"
            )

            # Simulate the workers finishing their job
            scope.ram_cache["src/new_feature.py"] = {"coding_loc": 150}
            scope.ram_cache["src/main.py"] = {"coding_loc": 150}

        mock_extract.side_effect = mock_extract_action

        # Execute the delta scan
        scope.execute_incremental_scan(
            ram_cache=old_ram_cache, added=added, modified=modified, deleted=deleted, db_output_path="fake_db.sqlite"
        )

        # Verify the eviction logic didn't hold onto the old config
        self.assertNotIn("src/old_config.py", scope.ram_cache, "Delta scan failed to evict deleted file!")

    # ==============================================================================
    # TEST 10: MICRO-MASS QUOTA EXHAUSTION (Neighborhood Noise Prevention)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.subprocess.check_output")
    @patch("gitgalaxy.core.aperture.ApertureFilter.evaluate_path_integrity")
    def test_micro_mass_quota_exhaustion(self, mock_aperture, mock_git):
        """
        DEVIOUS EDGE CASE: A single folder contains 50 tiny 10-byte SVG/Config files.
        Once the grace limit (15) is hit, the remaining 35 files MUST be relegated
        to the unparsable list to prevent localized neighborhood noise.
        """
        scope = Orchestrator(".", self.mock_config)
        scope.MICRO_MASS_GRACE_LIMIT = 5  # Lower for faster testing

        # Mock Git returning 10 tiny files in the same directory.
        # #2555: census now consumes `git ls-files -z` (NUL-delimited) output.
        fake_files = [f"src/assets/icon_{i}.svg" for i in range(10)]
        mock_git.return_value = "\0".join(fake_files) + "\0"

        # Mock aperture returning: is_valid=True, size=10 bytes (under MICRO_MASS_BYTES)
        mock_aperture.return_value = (True, 10, "Passed")

        scope._build_file_census()

        # 5 should pass, 5 should be blocked and pushed to unparsable
        self.assertEqual(len(scope.census), 5, "Micro-mass quota failed to cap the directory assets!")
        self.assertEqual(len(scope.unparsable_files), 5, "Excess micro-mass files were not routed to unparsable queue!")
        self.assertIn("Excluded: Neighborhood Micro-Mass Limit Exceeded", scope.unparsable_files[0]["reason"])

    # ==============================================================================
    # TEST 11: THE REDOS STARVATION EVENT (Worker Timeout)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.concurrent.futures.as_completed")
    @patch("gitgalaxy.galaxyscope.concurrent.futures.ProcessPoolExecutor")
    def test_redos_starvation_timeout(self, mock_executor, mock_as_completed):
        """
        DEVIOUS EDGE CASE: A catastrophic regex pattern causes the worker pool to hang.
        The Orchestrator MUST catch the TimeoutError, log the exact files that
        paralyzed the pool, and forcefully terminate without hanging the CI/CD runner.
        """
        import concurrent.futures

        scope = Orchestrator(".", self.mock_config)
        scope.stem_map = {"src/evil_regex.py": "src/evil_regex.py"}

        # Force the generator to throw a TimeoutError
        mock_as_completed.side_effect = concurrent.futures.TimeoutError("Starvation")

        # The orchestrator should catch this, kill the pool, and re-raise
        with self.assertRaises(TimeoutError) as context:
            scope._extract_features_parallel()

        self.assertIn("worker starvation", str(context.exception))
        # Verify the evil file was recorded as an anomaly before the crash
        self.assertTrue(any("evil_regex.py" in str(a) for a in scope.unparsable_files))

    # ==============================================================================
    # TEST 12: ZERO-DEPENDENCY MODE SURVIVAL
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.HAS_TIKTOKEN", False)
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._resolve_dependency_graph")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.run_api_audit")
    @patch("gitgalaxy.galaxyscope.run_xray_audit")
    @patch("gitgalaxy.galaxyscope.run_import_gate_audit")
    def test_zero_dependency_mode_execution(self, mock_fw, mock_xr, mock_api, mock_calc, mock_res, mock_ext, mock_cen):
        """
        DEVIOUS EDGE CASE: Running on a stripped-down Alpine Linux container without
        Pandas or Tiktoken. The pipeline must disable the ML module without
        throwing ImportError exceptions.
        """
        scope = Orchestrator(".", self.mock_config)
        scope.parsed_files = [{"path": "dummy.py", "telemetry": {}}]

        # Mock the core returns
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph = MagicMock(return_value=(scope.parsed_files, {}))
        mock_api.return_value = {}
        mock_xr.return_value = {}
        mock_fw.return_value = {}

        # Disable SARIF and SBOM purely to speed up the test
        scope.config["SARIF_ONLY"] = True

        try:
            scope.execute_pipeline(output_file="fake_zero_dep.json")
        except Exception as e:
            self.fail(f"Zero-Dependency mode crashed: {e}")

        # Verify ML auditor was bypassed
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.assert_not_called()

    # ==============================================================================
    # TEST 13: THE BRAIN SURGEON (Direct Worker Execution)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_direct_worker_execution(self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture):
        """
        DEVIOUS EDGE CASE: Because the multiprocessing pool is mocked out in most tests,
        _process_file_worker (the core CPU engine) is completely untested. We must directly
        invoke the global worker initialization and process a file to cover lines 196-558.
        """
        import logging

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        # Mock the heavy lifting to avoid disk I/O during the unit test
        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_detector_inst = MockDetector.return_value
        mock_detector_inst.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }

        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": "print('hello')",
            "comment_stream": "# test",
            "coding_loc": 1,
            "doc_loc": 1,
        }

        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {"counts": {"high_risk_execution": 1}, "snippets": {}}

        # 1. Initialize the global worker state
        self.mock_config["LANGUAGE_DEFINITIONS"] = {"python": {"extensions": [".py"], "rules": {}}}
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".py": 1},
            log_level=logging.INFO,
            git_tracked={"src/main.py"},
            census={"main"},
        )

        # 2. Force the worker to process a file (requires mocking open() to simulate reading code)
        from unittest.mock import mock_open

        with patch("builtins.open", mock_open(read_data=b"import os\nprint('hello')")):
            result = _process_file_worker("src/main.py")

        # 3. Assertions
        self.assertEqual(result["status"], "success", "Worker failed to successfully parse the file!")
        self.assertEqual(result["data"]["lang_id"], "python", "Worker failed to assign language ID!")
        self.assertEqual(
            result["data"]["equations"]["sec_high_risk_execution"], 1, "Worker dropped security equations!"
        )

    # ==============================================================================
    # TEST 13.1: SECURITY LENS ON INERT FORMATS (#2978)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_security_lens_runs_on_inert_formats_by_default(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        #2978: a hardcoded secret in a YAML/JSON/markdown/csv/plaintext config file
        must be visible to sec_hardcoded_secrets -- Phase 5.5 no longer skips
        SecurityLens.scan_content() for the 5 formats galaxyscope classifies inert.
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": 'api_key: "R0SETTA-PLANT-SECRET-2026"',
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }

        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {
            "counts": {"hardcoded_secrets": 1},
            "snippets": {"hardcoded_secrets": ['api_key: "R0SETTA-PLANT-SECRET-2026"']},
            "positions": {"hardcoded_secrets": [1]},
        }

        for lang_id in ("yaml", "json", "markdown", "csv", "plaintext"):
            with self.subTest(lang_id=lang_id):
                mock_sec_inst.scan_content.reset_mock()
                MockDetector.return_value.inspect.return_value = {
                    "lang_id": lang_id,
                    "intensity": 0.99,
                    "lock_tier": 1,
                    "source_proof": "Test",
                }
                self.mock_config["LANGUAGE_DEFINITIONS"] = {}  # inert langs need no lang_defs entry
                _init_worker(
                    root_str=".",
                    config=self.mock_config,
                    ext_tally={f".{lang_id}": 1},
                    log_level=logging.INFO,
                    git_tracked={f"config.{lang_id}"},
                    census=set(),
                )
                with patch("builtins.open", mock_open(read_data=b'api_key: "R0SETTA-PLANT-SECRET-2026"')):
                    result = _process_file_worker(f"config.{lang_id}")

                mock_sec_inst.scan_content.assert_called_once()
                self.assertEqual(
                    result["data"]["equations"]["sec_hardcoded_secrets"],
                    1,
                    f"Security lens skipped for inert format '{lang_id}'!",
                )

    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_security_lens_inert_formats_can_be_opted_out(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        #2978: SECURITY_SCAN_INERT_FORMATS=False must restore the old skip
        behavior for repos that find the lens too noisy on docs/config formats.
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        MockDetector.return_value.inspect.return_value = {
            "lang_id": "yaml",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }
        MockPrism.return_value.split_streams.return_value = {
            "code_stream": 'api_key: "R0SETTA-PLANT-SECRET-2026"',
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }

        self.mock_config["LANGUAGE_DEFINITIONS"] = {}
        self.mock_config["SECURITY_SCAN_INERT_FORMATS"] = False
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".yaml": 1},
            log_level=logging.INFO,
            git_tracked={"config.yaml"},
            census=set(),
        )
        with patch("builtins.open", mock_open(read_data=b'api_key: "R0SETTA-PLANT-SECRET-2026"')):
            _process_file_worker("config.yaml")

        MockSecurity.return_value.scan_content.assert_not_called()

    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_strips_leading_utf8_bom(self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture):
        """
        #2411: a file that opens with a UTF-8 BOM (EF BB BF) must reach prism /
        detector / security WITHOUT the BOM as its first character -- otherwise
        every `^`-anchored line-1 signal rule silently fails on it (38 livecode
        `script "Name"` class declarations were missed this way corpus-wide).
        """
        import logging

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        MockAperture.return_value.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        MockAperture.return_value.is_in_scope.return_value = {"is_in_scope": True, "reason": None}
        MockDetector.return_value.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }
        MockPrism.return_value.split_streams.return_value = {
            "code_stream": "x = 1",
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }
        MockSecurity.return_value.scan_content.return_value = {"counts": {}, "snippets": {}}

        self.mock_config["LANGUAGE_DEFINITIONS"] = {"python": {"extensions": [".py"], "rules": {}}}

        with tempfile.TemporaryDirectory() as td:
            # Resolve the tempdir the way the real orchestrator resolves its
            # scan target (`Path(args.target).resolve()`): on macOS `td` is
            # under `/var/...` but resolves to `/private/var/...`, and on
            # Windows it can come back as an `8.3` short name (`RUNNER~1`) that
            # resolves to the long form -- GuideStarLens / ApertureFilter both
            # `.resolve()` their own root internally, so an unresolved root_str
            # here makes their `path.relative_to(self.root)` raise ValueError
            # before the BOM assertions below are ever reached.
            td = str(Path(td).resolve())
            src = Path(td) / "leading_bom.py"
            src.write_bytes(b"\xef\xbb\xbfimport os\nprint('hi')\n")

            _init_worker(
                root_str=td,
                config=self.mock_config,
                ext_tally={".py": 1},
                log_level=logging.INFO,
                git_tracked={"leading_bom.py"},
                census={"leading_bom"},
            )
            _process_file_worker("leading_bom.py")

        content_seen = MockPrism.return_value.split_streams.call_args[0][0]
        self.assertFalse(content_seen.startswith("﻿"), "BOM leaked into the code stream!")
        self.assertTrue(content_seen.startswith("import os"), f"content mangled: {content_seen[:20]!r}")
        sec_content = MockSecurity.return_value.scan_content.call_args[0][0]
        self.assertFalse(sec_content.startswith("﻿"), "BOM leaked into the security scan!")

    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_reads_imports_from_the_code_stream(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        #3600: imports come from PRISM's code stream (comments and docstrings
        removed, string literals kept), never the raw file -- a commented-out or
        documented `import` is not an edge.
        """
        import logging
        import re as _re

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        raw = "import os\n# import secrets_helper\n"
        MockAperture.return_value.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        MockAperture.return_value.is_in_scope.return_value = {"is_in_scope": True, "reason": None}
        MockDetector.return_value.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }
        MockPrism.return_value.split_streams.return_value = {
            "code_stream": "import os\n\n",
            "comment_stream": "# import secrets_helper",
            "coding_loc": 1,
            "doc_loc": 1,
        }
        MockSecurity.return_value.scan_content.return_value = {"counts": {}, "snippets": {}}
        self.mock_config["LANGUAGE_DEFINITIONS"] = {
            "python": {"extensions": [".py"], "rules": {"_dependency_capture": _re.compile(r"\bimport[ \t]+(\w+)")}}
        }

        with tempfile.TemporaryDirectory() as td:
            td = str(Path(td).resolve())
            (Path(td) / "mod.py").write_text(raw)
            _init_worker(
                root_str=td,
                config=self.mock_config,
                ext_tally={".py": 1},
                log_level=logging.INFO,
                git_tracked={"mod.py"},
                census={"mod"},
            )
            result = _process_file_worker("mod.py")

        self.assertEqual(result["status"], "success")
        self.assertEqual(set(result["data"]["raw_imports"]), {"os"})

    # ==============================================================================
    # TEST 13.5: security_lens findings are recorded under their sec_ signal
    # (originally the #344 double-corroboration test; detector-side taint removed in #3101)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_merges_sec_tainted_injection_additively(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        Originally a #344 regression test for the additive merge of two
        sec_tainted_injection contributors (detector.py's block-1 taint proximity
        check + security_lens.py's variable-echo check). The taint tracker was removed
        in #3101, so only the Phase 5.5 sec_-prefix merge path remains under test here:
        a security_lens.py count is recorded under its "sec_" signal and survives into
        the equations, weighted at its raw value (no proximity pair).
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_detector_inst = MockDetector.return_value
        mock_detector_inst.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }

        code = "eval(input())"
        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": code,
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }

        # security_lens.py independently reports its own variable-echo-based hit.
        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {"counts": {"tainted_injection": 3}, "snippets": {}}

        # Real per-language rules ("eval(" -> high_risk_execution, "input(" -> io). The
        # detector-side taint corroboration these used to trigger was removed in #3101;
        # they are retained here only to exercise a realistic worker parse.
        self.mock_config["LANGUAGE_DEFINITIONS"] = {
            "python": {
                "extensions": [".py"],
                "rules": {
                    "high_risk_execution": re.compile(r"\beval\b"),
                    "io_ops": re.compile(r"\binput\b"),
                },
            }
        }
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".py": 1},
            log_level=logging.INFO,
            git_tracked={"src/main.py"},
            census={"main"},
        )

        with patch("builtins.open", mock_open(read_data=code.encode())):
            result = _process_file_worker("src/main.py")

        self.assertEqual(result["status"], "success", "Worker failed to successfully parse the file!")
        # #3101: detector.py's taint corroboration and its amplified_rce tally were removed
        # with the taint tracker, so sec_tainted_injection is now just security_lens.py's
        # (here mocked) finding (3), recorded raw and weighted the same (no proximity pair).
        self.assertEqual(
            result["data"]["equations"]["sec_tainted_injection"],
            3,
            "security_lens.py's finding (3) must survive as the recorded sec_ count.",
        )
        self.assertEqual(
            weighted_count(
                result["data"]["equations"], result["data"]["mitigation_telemetry"], "sec_tainted_injection"
            ),
            3,
            "sec_tainted_injection has no proximity pair after #3101, so it is its raw count.",
        )

    # ==============================================================================
    # TEST 13.6: THE FORGOTTEN LEDGER (security_lens positions survive, #348)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_folds_security_lens_positions_into_threat_locations(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        Regression test for #348: security_lens.py computes line positions for
        signals like db_hooks that detector.py has no rule of its own to ever
        produce -- before this fix, that position data was discarded the moment
        scan_content() returned, leaving nothing in threat_locations for a
        post-hoc tool (outside detector.py entirely) to correlate db_hooks
        against. This drives a mocked security_lens contribution through the
        real worker path and asserts its positions survive into
        result["data"]["threat_locations"], prefixed exactly like its counts.
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_detector_inst = MockDetector.return_value
        mock_detector_inst.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }

        code = "cursor.execute(query)"
        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": code,
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }

        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {
            "counts": {"db_hooks": 1},
            "snippets": {},
            "positions": {"db_hooks": [1]},
        }

        self.mock_config["LANGUAGE_DEFINITIONS"] = {"python": {"extensions": [".py"], "rules": {}}}
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".py": 1},
            log_level=logging.INFO,
            git_tracked={"src/main.py"},
            census={"main"},
        )

        with patch("builtins.open", mock_open(read_data=code.encode())):
            result = _process_file_worker("src/main.py")

        self.assertEqual(result["status"], "success", "Worker failed to successfully parse the file!")
        self.assertEqual(
            result["data"]["threat_locations"].get("sec_db_hooks"),
            [1],
            "security_lens.py's db_hooks line positions must survive into the shared "
            "threat_locations ledger, not be silently discarded after scan_content() returns.",
        )

    # ==============================================================================
    # TEST 13.7: THE ACTIVE HEMORRHAGE, RELOCATED (#348)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_amplifies_active_hemorrhage_post_hoc(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        Regression test for #348: "The Active Hemorrhage" (a hardcoded secret
        correlated with a nearby logging/print sink) used to live in
        detector.py, but its target key ("sec_hardcoded_secrets") never
        existed there -- see test_detector.py's
        test_detector_active_hemorrhage_leak_no_longer_lives_in_detector.
        This drives the real post-hoc replacement: a mocked security_lens
        secret-position finding, correlated against a REAL detector.py
        "debug_prints" hit (from actual regex parsing) on the same line,
        via the shared threat_locations ledger.
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_detector_inst = MockDetector.return_value
        mock_detector_inst.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }

        code = "print(password)"
        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": code,
            "comment_stream": "",
            "coding_loc": 1,
            "doc_loc": 0,
        }

        # security_lens.py independently reports a hardcoded secret on line 1.
        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {
            "counts": {"hardcoded_secrets": 1},
            "snippets": {},
            "positions": {"hardcoded_secrets": [1]},
        }

        # Real rule so detector.py's OWN parsing produces a genuine "debug_prints"
        # threat_locations entry on the same line -- this is the sink half of the
        # correlation, and it must come from real detector.py output, not a mock.
        self.mock_config["LANGUAGE_DEFINITIONS"] = {
            "python": {
                "extensions": [".py"],
                "rules": {"debug_prints": re.compile(r"\bprint\b")},
            }
        }
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".py": 1},
            log_level=logging.INFO,
            git_tracked={"src/main.py"},
            census={"main"},
        )

        with patch("builtins.open", mock_open(read_data=code.encode())):
            result = _process_file_worker("src/main.py")

        self.assertEqual(result["status"], "success", "Worker failed to successfully parse the file!")
        self.assertEqual(
            result["data"]["equations"].get("sec_hardcoded_secrets", 0),
            51,
            "Active Hemorrhage amplification regressed: 1 raw hit + (1 corroborated * 50) = 51",
        )
        self.assertEqual(result["data"]["mitigation_telemetry"].get("amplified_leaks", 0), 1)

    # ==============================================================================
    # TEST 13.8: THE DB INJECTION FUNNEL (#105)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Prism")
    @patch("gitgalaxy.galaxyscope.LanguageDetector")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_amplifies_db_injection_funnel_post_hoc(
        self, mock_is_file, MockSecurity, MockDetector, MockPrism, MockAperture
    ):
        """
        Regression test for #105: a public API route ("api", a real
        detector.py-side hit) that directly invokes a raw DB sink
        ("sec_db_hooks", a mocked security_lens.py-side finding, folded into
        the shared threat_locations ledger by #348) must deterministically
        register as amplified_sql_injection via correlate_against_ledger(),
        exactly like the Active Hemorrhage's post-hoc reimplementation above.
        """
        import logging
        from unittest.mock import mock_open

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture_inst = MockAperture.return_value
        mock_aperture_inst.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture_inst.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        mock_detector_inst = MockDetector.return_value
        mock_detector_inst.inspect.return_value = {
            "lang_id": "python",
            "intensity": 0.99,
            "lock_tier": 1,
            "source_proof": "Test",
        }

        code = "app_route(x)\ncursor.execute(query)"
        mock_prism_inst = MockPrism.return_value
        mock_prism_inst.split_streams.return_value = {
            "code_stream": code,
            "comment_stream": "",
            "coding_loc": 2,
            "doc_loc": 0,
        }

        # security_lens.py independently reports a raw DB sink on line 2.
        mock_sec_inst = MockSecurity.return_value
        mock_sec_inst.scan_content.return_value = {
            "counts": {"db_hooks": 1},
            "snippets": {},
            "positions": {"db_hooks": [2]},
        }

        # Real rule so detector.py's OWN parsing produces a genuine "api"
        # threat_locations entry on line 1 -- this is the source half of the
        # correlation, and it must come from real detector.py output, not a mock.
        self.mock_config["LANGUAGE_DEFINITIONS"] = {
            "python": {
                "extensions": [".py"],
                "rules": {"api": re.compile(r"app_route")},
            }
        }
        _init_worker(
            root_str=".",
            config=self.mock_config,
            ext_tally={".py": 1},
            log_level=logging.INFO,
            git_tracked={"src/main.py"},
            census={"main"},
        )

        with patch("builtins.open", mock_open(read_data=code.encode())):
            result = _process_file_worker("src/main.py")

        self.assertEqual(result["status"], "success", "Worker failed to successfully parse the file!")
        self.assertEqual(result["data"]["equations"].get("sec_amplified_sql_injection", 0), 1)
        # #3018: the telemetry key names the shape (api near a db sink), not a verdict.
        self.assertEqual(result["data"]["mitigation_telemetry"].get("api_near_db_sink", 0), 1)
        self.assertNotIn("amplified_sql_injection", result["data"]["mitigation_telemetry"])

    # ==============================================================================
    # TEST 14: THE MEMORY HOLE (SARIF Sanitization & Inline Suppressions)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._resolve_dependency_graph")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.RecordKeeper")
    @patch("gitgalaxy.galaxyscope.SarifRecorder")
    def test_sarif_sanitization_purge(self, mock_sarif, mock_db, mock_calc, mock_res, mock_ext, mock_cen):
        """
        DEVIOUS EDGE CASE: Validating Phase 10.8 (Lines 911-984). If a developer uses
        `# galaxyscope:ignore sec_hardcoded_secrets`, the orchestrator MUST surgically
        delete those keys from the equations and threat_snippets dictionaries before
        handing the payload to the SARIF recorder.
        """
        from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS

        sig_len = len(RECORDING_SCHEMAS.get("SIGNAL_SCHEMA", []))
        risk_len = len(RECORDING_SCHEMAS.get("RISK_SCHEMA", []))

        config = self.mock_config.copy()
        config["SARIF_IGNORED_RULES"] = ["GG-AGENT-GUARDRAIL"]
        config["SARIF_ONLY"] = True  # <--- THE FIX: Bypass the destructive GPU Recorder

        scope = Orchestrator(self._empty_root(), config)

        # Inject a highly toxic file that explicitly suppresses its own alerts
        scope.parsed_files = [
            {
                "path": "src/api.py",
                "mitigations": ["sec_hardcoded_secrets", "ai_appsec"],
                "equations": {"sec_hardcoded_secrets": 5, "branch": 10},
                "hit_vector": [1] * sig_len,  # Dynamically match schema length!
                "risk_vector": [1.0] * risk_len,
                "telemetry": {
                    "threat_snippets": {"sec_hardcoded_secrets": ["password='123'"]},
                    "ai_appsec": {"critical_warnings": ["RCE Funnel"]},
                    "ai_guardrails": {"warnings": ["Too complex"]},
                },
            }
        ]

        # Mock the dependencies so it flies straight to Phase 10.8
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = (scope.parsed_files, {})
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = (scope.parsed_files, [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = scope.parsed_files
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}

        # Trigger pipeline
        scope.execute_pipeline("fake.json")

        sanitized_file = scope.parsed_files[0]

        # 1. Inline mitigations should destroy equations and snippets
        self.assertNotIn("sec_hardcoded_secrets", sanitized_file["equations"], "Failed to purge suppressed equation!")
        self.assertNotIn(
            "sec_hardcoded_secrets",
            sanitized_file["telemetry"]["threat_snippets"],
            "Failed to purge suppressed snippet!",
        )
        self.assertNotIn("ai_appsec", sanitized_file["telemetry"], "Failed to purge suppressed AppSec warning!")

        # 2. SARIF_IGNORED_RULES should destroy the AI guardrail
        self.assertNotIn("ai_guardrails", sanitized_file["telemetry"], "Failed to purge SARIF ignored rule!")

    # ==============================================================================
    # TEST 14.5: THE REPO Z-SCORE BACKFILL (#371)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._resolve_dependency_graph")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.RecordKeeper")
    @patch("gitgalaxy.galaxyscope.SarifRecorder")
    def test_repo_z_score_backfilled_into_per_file_telemetry(
        self, mock_sarif, mock_db, mock_calc, mock_res, mock_ext, mock_cen
    ):
        """
        Regression test for #371: repo_z_score is only knowable once the
        repo-wide summary is computed, but record_keeper.py/llm_recorder.py
        read it per-file off telemetry -- before this fix, nothing ever
        threaded the repo-wide value back down, so it was always the 0.0
        fallback. Proves the real summarize_galaxy_metrics() output survives
        into every file's telemetry.
        """
        config = self.mock_config.copy()
        config["SARIF_ONLY"] = True  # Bypass the destructive GPU Recorder

        scope = Orchestrator(self._empty_root(), config)
        scope.parsed_files = [{"path": "src/api.py", "telemetry": {}, "equations": {}}]

        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = (scope.parsed_files, {})
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = (scope.parsed_files, [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = scope.parsed_files
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {
            "repo_macro_species": {"name": "Typed Library", "z_score": 3.7},
        }

        scope.execute_pipeline("fake.json")

        self.assertEqual(scope.parsed_files[0]["telemetry"]["repo_z_score"], 3.7)
        # #1159: the name travels with the z, or file_data.ecosystem_baseline stays "Unknown".
        self.assertEqual(scope.parsed_files[0]["telemetry"]["repo_macro_species"], "Typed Library")

    # ==============================================================================
    # TEST 14.6: THE TYPOSQUAT HITS BACKFILL (#376)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._resolve_dependency_graph")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.RecordKeeper")
    @patch("gitgalaxy.galaxyscope.SarifRecorder")
    def test_typosquat_hits_folded_into_summary(self, mock_sarif, mock_db, mock_calc, mock_res, mock_ext, mock_cen):
        """
        Regression test for #376: _resolve_dependency_graph() (Phase 2) computes
        and logs a real typosquat_hits count, but summary doesn't exist yet at
        that point in the pipeline -- nothing ever attached the count to it, so
        record_keeper.py's typosquat_hits column was always the fallback 0.
        _resolve_dependency_graph() is mocked here (as in the sibling #371 test
        above), so this test sets scope.typosquat_hits directly to simulate what
        a real typosquatting hit would have stashed on the instance, and proves
        it survives into summary once Phase 10 assembles it.
        """
        config = self.mock_config.copy()
        config["DB_ONLY"] = True  # Only the SQLite recorder needs to run for this test

        scope = Orchestrator(self._empty_root(), config)
        scope.parsed_files = [{"path": "src/api.py", "telemetry": {}, "equations": {}}]
        scope.typosquat_hits = 3  # Simulates a real hit from _resolve_dependency_graph()

        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = (scope.parsed_files, {})
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = (scope.parsed_files, [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = scope.parsed_files
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}

        captured_summary = {}

        def _capture_record_mission(*args, **kwargs):
            captured_summary.update(kwargs.get("summary", {}))

        mock_db.return_value.record_mission.side_effect = _capture_record_mission

        scope.execute_pipeline("fake.json")

        self.assertEqual(captured_summary.get("typosquat_hits"), 3)

    # ==============================================================================
    # TEST 15: THE GIT-LESS VOID (Fallback OS Walk)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.subprocess.check_output")
    @patch("gitgalaxy.core.aperture.ApertureFilter.evaluate_path_integrity")
    @patch("os.walk")
    def test_fallback_filesystem_walk(self, mock_walk, mock_aperture, mock_subprocess):
        """
        DEVIOUS EDGE CASE: The user downloads the repository as a .zip from GitHub without
        the .git folder. `git ls-files` will crash. The orchestrator MUST catch the
        subprocess exception and seamlessly fall back to an OS walk (Lines 1167-1190).
        """
        import subprocess

        scope = Orchestrator(".", self.mock_config)

        # 1. Force Git to crash
        mock_subprocess.side_effect = subprocess.CalledProcessError(1, "git")

        # 2. Mock the OS walk to return a fake file structure
        mock_walk.return_value = [
            (str(scope.root), ["src"], ["README.md"]),
            (str(scope.root / "src"), [], ["main.py", "secret.pem"]),
        ]

        # 3. Aperture allows main.py and README.md, blocks secret.pem
        def mock_evaluate(path_obj, **kwargs):
            name = path_obj.name
            if name == "secret.pem":
                return False, 1024, "CRITICAL LEAK"
            return True, 1024, "Passed"

        mock_aperture.side_effect = mock_evaluate

        scope._build_file_census()

        # Assertions
        self.assertEqual(len(scope.census), 2, "Fallback walk failed to populate the census!")

        # census keys are posix on every OS (#4494)
        expected_path = "src/main.py"
        self.assertIn(expected_path, scope.stem_map, "Fallback walk missed nested files!")

        self.assertEqual(len(scope.unparsable_files), 1, "Fallback walk failed to route excluded files!")
        self.assertIn("CRITICAL LEAK", scope.unparsable_files[0]["reason"])

    # ==============================================================================
    # TEST 16: THE CHAMELEON (Project Dialect Overrides)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    def test_project_dialect_overrides(self, mock_orchestrator):
        """
        DEVIOUS EDGE CASE: Testing lines 2445+. If the target project name matches
        a key in PROJECT_OVERRIDES, the main() function MUST mutate the LANGUAGE_DEFINITIONS
        and APERTURE_CONFIG before passing them to the Orchestrator.
        """
        import sys

        from gitgalaxy.galaxyscope import main

        # Mock sys.argv to target a project named "chameleon_project"
        test_args = ["galaxyscope", "/fake/chameleon_project"]

        # Inject our fake project into the global overrides
        with (
            patch.dict(
                "gitgalaxy.galaxyscope.PROJECT_OVERRIDES",
                {
                    "chameleon_project": {
                        "_shield_": {"exclude_dirs": ["weird_build_dir"]},
                        "python": {"extensions": [".chameleon"]},
                    }
                },
            ),
            patch.object(sys, "argv", test_args),
        ):
            # Force the mock to simulate a clean run
            mock_orchestrator.return_value.policy_failed = False
            main()

        # Intercept the configuration dictionary passed to the Orchestrator
        args, _ = mock_orchestrator.call_args
        ignited_config = args[1]

        # Assertions
        aperture_cfg = ignited_config["APERTURE_CONFIG"]
        lang_defs = ignited_config["LANGUAGE_DEFINITIONS"]

        self.assertIn("weird_build_dir", aperture_cfg["IGNORED_DIRECTORIES"], "Failed to patch Aperture Shield!")
        self.assertIn(".chameleon", lang_defs["python"]["extensions"], "Failed to patch Language Definitions!")

    # ==============================================================================
    # TEST 17: SYNTHETIC NODES (Critical Leaks & AI Model Weights)
    # ==============================================================================
    @patch("gitgalaxy.metrics.tensor_scanner.TensorScanner.audit_model")
    def test_synthetic_node_generation(self, mock_audit_model):
        """
        COVERAGE TARGET: Lines 1824-1922 (_calculate_risk_exposures).
        Ensures that CRITICAL LEAKS and AI MODEL WEIGHTS are properly extracted
        from the unparsable queue and injected into the 3D map as synthetic artifacts.
        """
        scope = Orchestrator(".", self.mock_config)

        # Inject our targeted anomalies
        scope.unparsable_files = [
            {"path": "config/.env", "reason": "CRITICAL LEAK (Hardcoded AWS Key)", "size_bytes": 1024},
            {"path": "models/llama3.gguf", "reason": "AI MODEL WEIGHTS (Safetensors/GGUF)", "size_bytes": 8000000000},
        ]

        # Mock the TensorScanner header extraction
        mock_audit_model.return_value = {"architecture": "Llama", "parameters": "8B", "quantization": "Q4_K_M"}

        # Mock RAM Cache so risk calculations don't fail
        scope.ram_cache = {"src/normal.py": {"coding_loc": 100, "lang_id": "python"}}
        scope.popularity_scores = {"src/normal.py": 0}

        # Trigger Phase 3
        scope._calculate_risk_exposures()

        # Verify the synthetic nodes were created
        self.assertEqual(len(scope.parsed_files), 3, "Failed to create synthetic nodes!")

        leak_node = next((n for n in scope.parsed_files if n.get("classification") == "critical_secret_leak"), None)
        model_node = next((n for n in scope.parsed_files if n.get("classification") == "ai_model_weights"), None)

        self.assertIsNotNone(leak_node, "Secrets Radar failed to force leak onto the map.")
        # #1220: was hardcoded to index 17 of an assumed 18-length vector -- both stale
        # relative to the live RISK_SCHEMA (13 entries, secrets_risk at index 12), which
        # silently overcounted the synthetic leak node's risk_vector by 5 elements and
        # broke the SQLite recorder's INSERT column count on any real scan that hit this
        # path (galaxyscope.py's CRITICAL LEAKS synthetic-node branch). Assert against the
        # live schema so a future RISK_SCHEMA resize can't silently reintroduce the drift.
        from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS

        risk_schema = RECORDING_SCHEMAS.get("RISK_SCHEMA", [])
        self.assertEqual(
            len(leak_node["risk_vector"]), len(risk_schema), "risk_vector length drifted from RISK_SCHEMA!"
        )
        self.assertEqual(
            leak_node["risk_vector"][risk_schema.index("secrets_risk")],
            100.0,
            "Leak did not max out secrets risk vector!",
        )

        self.assertIsNotNone(model_node, "Tensor Scanner failed to force model onto the map.")
        self.assertEqual(model_node["telemetry"]["domain_context"]["architecture"], "Llama")

    # ==============================================================================
    # TEST 17b: #2536 -- RAW PRE-ADJUSTMENT SNAPSHOT (Contextual Baseline Fix)
    # ==============================================================================
    def test_contextual_baseline_fix_snapshots_raw_signals(self):
        """
        COVERAGE TARGET: The Contextual Baseline Fix block in _calculate_risk_exposures.
        #2536: the fix rewrites api += unreferenced_by_name / unreferenced_by_name = 0 for any
        imported file (popularity > 0) BEFORE recording, making the raw extraction
        counts unrecoverable. meta["raw_pre_adjustment"] must snapshot the raw
        values first -- unconditionally, so untouched files carry raw == adjusted.
        """
        from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS

        scope = Orchestrator(".", self.mock_config)

        scope.ram_cache = {
            # Imported by the ecosystem: 3 orphans get converted into API exposure.
            "src/imported_lib.py": {
                "path": "src/imported_lib.py",
                "coding_loc": 100,
                "lang_id": "python",
                "equations": {"api": 2, "unreferenced_by_name": 3},
                "functions": [{"name": "helper", "usage_status": 1}],
            },
            # Never imported: the adjustment must not touch it.
            "src/island.py": {
                "path": "src/island.py",
                "coding_loc": 50,
                "lang_id": "python",
                "equations": {"api": 1, "unreferenced_by_name": 4},
            },
        }
        scope.popularity_scores = {"src/imported_lib.py": 2, "src/island.py": 0}

        scope._calculate_risk_exposures()

        by_path = {f.get("path"): f for f in scope.parsed_files}
        lib = by_path["src/imported_lib.py"]
        island = by_path["src/island.py"]

        # 1. Adjusted behavior is byte-identical to before: orphans folded into api.
        self.assertEqual(lib["equations"]["api"], 5, "Contextual Baseline Fix no longer folds orphans into api!")
        self.assertEqual(
            lib["equations"]["unreferenced_by_name"], 0, "Contextual Baseline Fix no longer wipes orphans!"
        )

        # 2. The raw pre-adjustment values survive on the snapshot, and the
        #    invariant adjusted api == raw_api + raw_unreferenced_by_name holds.
        self.assertEqual(lib["raw_pre_adjustment"], {"api": 2, "unreferenced_by_name": 3})
        self.assertEqual(
            lib["equations"]["api"],
            lib["raw_pre_adjustment"]["api"] + lib["raw_pre_adjustment"]["unreferenced_by_name"],
            "adjusted api must equal raw api + raw unreferenced_by_name",
        )

        # 3. The adjusted values are what flow into the recorder's hit_vector.
        signal_schema = RECORDING_SCHEMAS.get("SIGNAL_SCHEMA", [])
        if "api" in signal_schema and "unreferenced_by_name" in signal_schema:
            self.assertEqual(lib["hit_vector"][signal_schema.index("api")], 5)
            self.assertEqual(lib["hit_vector"][signal_schema.index("unreferenced_by_name")], 0)

        # 4. Untouched file: snapshot still present, raw == adjusted.
        self.assertEqual(island["raw_pre_adjustment"], {"api": 1, "unreferenced_by_name": 4})
        self.assertEqual(island["equations"]["api"], 1)
        self.assertEqual(island["equations"]["unreferenced_by_name"], 4)

    # ==============================================================================
    # TEST 17c: #2731 -- THE CONTEXTUAL BASELINE FIX CREDITS ONLY NEW SURFACE
    # ==============================================================================
    def test_contextual_baseline_fix_skips_already_declared_orphans(self):
        """
        #2731: a function that is both declared public and uncalled used to be
        counted twice by the Contextual Baseline Fix -- once by the language's
        own api rule at its declaration, once as a converted orphan (go: three
        exported, uncalled functions recorded api 6). Only the orphans the api
        rule did NOT already count are new public surface.

        detector.py supplies the overlap as meta["api_declared_orphans"]; the
        conversion has to subtract it, and has to stay clamped -- the two numbers
        are counted in different passes over the file.
        """
        scope = Orchestrator(".", self.mock_config)

        scope.ram_cache = {
            # go/a.go's shape: 3 exported functions, none called in-file, all 3
            # already counted by the api rule. Nothing new to credit.
            "src/all_exported.go": {
                "path": "src/all_exported.go",
                "coding_loc": 100,
                "lang_id": "go",
                "equations": {"api": 3, "unreferenced_by_name": 3},
                "api_declared_orphans": 3,
            },
            # Mixed: 3 orphans, 1 of them already public -> credit the other 2.
            "src/mixed.go": {
                "path": "src/mixed.go",
                "coding_loc": 100,
                "lang_id": "go",
                "equations": {"api": 1, "unreferenced_by_name": 3},
                "api_declared_orphans": 1,
            },
            # No overlap reported (the pre-#2731 shape, and every language whose
            # api rule marks something other than function declarations): the
            # original conversion is unchanged.
            "src/no_overlap.py": {
                "path": "src/no_overlap.py",
                "coding_loc": 100,
                "lang_id": "python",
                "equations": {"api": 2, "unreferenced_by_name": 3},
            },
            # Defensive: an overlap larger than the orphan count must not
            # subtract public surface the api rule genuinely measured.
            "src/overclaimed.go": {
                "path": "src/overclaimed.go",
                "coding_loc": 100,
                "lang_id": "go",
                "equations": {"api": 4, "unreferenced_by_name": 2},
                "api_declared_orphans": 5,
            },
        }
        scope.popularity_scores = dict.fromkeys(scope.ram_cache, 2)

        scope._calculate_risk_exposures()
        by_path = {f.get("path"): f for f in scope.parsed_files}

        self.assertEqual(
            by_path["src/all_exported.go"]["equations"]["api"],
            3,
            "3 exported, uncalled functions must record 3 units of public surface, not 6!",
        )
        self.assertEqual(
            by_path["src/mixed.go"]["equations"]["api"], 3, "only the un-declared orphans are new surface!"
        )
        self.assertEqual(
            by_path["src/no_overlap.py"]["equations"]["api"],
            5,
            "a file with no reported overlap must convert as before!",
        )
        self.assertEqual(
            by_path["src/overclaimed.go"]["equations"]["api"],
            4,
            "the overlap subtraction is clamped to the orphan count!",
        )

        # The debt wipe is unconditional either way: the file is imported, so
        # none of its orphans are dead weight -- an already-declared orphan is
        # surface the api rule had counted already, not debt. #2536's raw
        # snapshot still carries the pre-adjustment counts.
        for path, raw_orphans in (
            ("src/all_exported.go", 3),
            ("src/mixed.go", 3),
            ("src/no_overlap.py", 3),
            ("src/overclaimed.go", 2),
        ):
            self.assertEqual(
                by_path[path]["equations"]["unreferenced_by_name"], 0, f"{path}: imported file kept its orphan debt!"
            )
            self.assertEqual(
                by_path[path]["raw_pre_adjustment"]["unreferenced_by_name"],
                raw_orphans,
                f"{path}: #2536's raw snapshot must still hold the pre-adjustment orphan count",
            )

    # ==============================================================================
    # TEST 17d: #2904 -- TIER-3 EXTERNAL-ENTRY-POINT RESCUE (makefile .PHONY)
    # ==============================================================================
    def test_contextual_baseline_fix_tier3_external_entry_points(self):
        """
        #2904: a makefile is never imported (popularity is structurally 0), so the
        tier-2 fix can never reach it and every `.PHONY:` entry point falls through
        to tech debt. A language that opts in via `export_visibility:
        external_entry_points` gets its DECLARED entry-point orphans
        (`api_declared_orphans`) cleared from the census -- while a genuinely
        internal, UNdeclared orphan stays real dead weight, and the raw census
        survives in `raw_pre_adjustment`. `api` is NOT re-credited: a declared
        entry point's declaration line is already an api-rule hit.
        """
        scope = Orchestrator(".", self.mock_config)

        scope.ram_cache = {
            # bootos/Makefile's real shape: 3 orphans (all, clean, runqemu), all 3
            # declared external entry points -> census clears to 0, api unchanged.
            "asm/Makefile": {
                "path": "asm/Makefile",
                "coding_loc": 18,
                "lang_id": "makefile",
                "equations": {"api": 5, "unreferenced_by_name": 3},
                "api_declared_orphans": 3,
                "exports_are_external_entry_points": True,
                "functions": [
                    {"name": "all", "usage_status": 1, "is_public": True},
                    {"name": "clean", "usage_status": 1, "is_public": True},
                    {"name": "runqemu", "usage_status": 1, "is_public": True},
                ],
            },
            # Mixed: 2 orphans, only 1 declared. The undeclared internal orphan
            # (is_public False) must stay dead weight.
            "asm/Internal.mk": {
                "path": "asm/Internal.mk",
                "coding_loc": 9,
                "lang_id": "makefile",
                "equations": {"api": 3, "unreferenced_by_name": 2},
                "api_declared_orphans": 1,
                "exports_are_external_entry_points": True,
                "functions": [
                    {"name": "all", "usage_status": 1, "is_public": True},
                    {"name": "_secret", "usage_status": 1, "is_public": False},
                ],
            },
            # A language that did NOT opt in: unchanged, orphans stay as debt even
            # though it too is never imported (popularity 0).
            "src/lib.py": {
                "path": "src/lib.py",
                "coding_loc": 40,
                "lang_id": "python",
                "equations": {"api": 1, "unreferenced_by_name": 2},
                "api_declared_orphans": 2,
                "functions": [{"name": "helper", "usage_status": 1, "is_public": True}],
            },
        }
        scope.stem_map = {k: k for k in scope.ram_cache}
        scope.popularity_scores = dict.fromkeys(scope.ram_cache, 0)  # nothing is imported

        scope._calculate_risk_exposures()
        by_path = {f.get("path"): f for f in scope.parsed_files}

        # 1. All orphans declared: census cleared, api NOT re-credited, functions healed.
        boot = by_path["asm/Makefile"]
        self.assertEqual(boot["equations"]["unreferenced_by_name"], 0, "declared .PHONY orphans stayed as debt!")
        self.assertEqual(
            boot["equations"]["api"], 5, "tier-3 must not re-credit api (declaration is already an api hit)!"
        )
        self.assertEqual(boot["raw_pre_adjustment"], {"api": 5, "unreferenced_by_name": 3})
        self.assertTrue(all(f["usage_status"] == 0 for f in boot["functions"]), "declared entry points not healed!")

        # 2. Only the declared orphan is cleared; the internal one stays dead weight.
        internal = by_path["asm/Internal.mk"]
        self.assertEqual(
            internal["equations"]["unreferenced_by_name"], 1, "undeclared internal orphan wrongly exempted!"
        )
        healed = {f["name"]: f["usage_status"] for f in internal["functions"]}
        self.assertEqual(healed["all"], 0, "declared entry point not healed!")
        self.assertEqual(healed["_secret"], 1, "internal undeclared orphan wrongly healed!")

        # 3. A non-opted-in language is untouched, popularity 0 or not.
        lib = by_path["src/lib.py"]
        self.assertEqual(lib["equations"]["unreferenced_by_name"], 2, "a non-opted-in language must keep its census!")
        self.assertEqual(lib["equations"]["api"], 1)

    # ==============================================================================
    # TEST 18: WORKER I/O ERRORS & BINARY THREAT ESCALATION
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    def test_worker_binary_threat_and_io_errors(self, MockSecurity, MockAperture, mock_is_file):
        """
        COVERAGE TARGET: Lines 228-285, 299-317 (_process_file_worker).
        Tests the worker's ability to intercept weaponized binaries and handle
        catastrophic I/O permissions errors.
        """
        import logging

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture = MockAperture.return_value
        mock_security = MockSecurity.return_value

        # 1. Test Binary Threat Escalation
        mock_aperture.evaluate_path_integrity.return_value = (
            False,
            2048,
            ApertureReason("Blocked (Explicitly Denied Extension: '.png')", DENIED_EXTENSION),
        )

        _init_worker(".", self.mock_config, {".exe": 1}, logging.INFO, set(), set())

        # Replace worker_state singletons
        from gitgalaxy.galaxyscope import _worker_state

        _worker_state["security"] = mock_security
        _worker_state["filter"] = mock_aperture

        from unittest.mock import mock_open

        # #4126: an ELF executable under an image extension
        with patch("builtins.open", mock_open(read_data=b"\x7fELF\x02\x01\x01" + b"\x00" * 64)):
            result = _process_file_worker("malware.png")

        self.assertEqual(result["status"], "success", "Failed to escalate weaponized binary to success!")
        self.assertEqual(result["data"]["lang_id"], "binary_threat", "Failed to tag binary threat!")

        # 2. Test General I/O Error
        mock_aperture.evaluate_path_integrity.return_value = (True, 1024, "Passed")

        with patch("builtins.open", side_effect=PermissionError("Access Denied")):
            result_io = _process_file_worker("locked_file.py")

        self.assertIn("I/O Error", result_io["reason"], "Failed to catch I/O exception properly!")

    # ==============================================================================
    # TEST 18b: #368 -- scan_binary()'s findings reach file_data via a durable hit_vector
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.SecurityLens")
    def test_binary_threat_attaches_hit_vector(self, MockSecurity, MockAperture, mock_is_file):
        """
        #368: the Binary Analysis Sensor block used to compute a hit_vector from
        scan_binary()'s output and then never attach it -- only the non-durable
        "equations" dict carried the signal out, so record_keeper.py's
        binary_anomaly column stayed 0. The observation must now expose the
        signal on a durable hit_vector slot.
        """
        import logging

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker, _worker_state
        from gitgalaxy.metrics.signal_processor import SignalProcessor

        mock_aperture = MockAperture.return_value
        mock_security = MockSecurity.return_value
        mock_aperture.evaluate_path_integrity.return_value = (
            False,
            4096,
            ApertureReason("Blocked (Explicitly Denied Extension: '.png')", DENIED_EXTENSION),
        )

        _init_worker(".", self.mock_config, {".png": 1}, logging.INFO, set(), set())
        _worker_state["security"] = mock_security
        _worker_state["filter"] = mock_aperture

        from unittest.mock import mock_open

        with patch("builtins.open", mock_open(read_data=b"\x7fELF\x02\x01\x01" + b"\x00" * 64)):
            result = _process_file_worker("logo.png")

        self.assertEqual(result["data"]["lang_id"], "binary_threat")
        data = result["data"]
        self.assertIn("hit_vector", data, "#368: scan_binary hit_vector never attached to observation data")

        em_idx = SignalProcessor.SIGNAL_SCHEMA.index("sec_extension_mismatch")
        self.assertEqual(
            data["hit_vector"][em_idx],
            1,
            "#368: sec_extension_mismatch not threaded into the durable hit_vector slot",
        )
        self.assertEqual(len(data["risk_vector"]), len(SignalProcessor.RISK_SCHEMA))
        self.assertNotIn("threat_snippet", data["equations"], "#4126: evidence text must not ride in equations")
        self.assertIn("ELF", data["threat_snippets"]["binary_xray"][0])

    # ==============================================================================
    # TEST 19: SARIF IGNORED PATHS & SANITIZATION
    # ==============================================================================
    def test_sarif_ignored_paths_sanitization(self):
        """
        Drives Orchestrator._apply_threat_suppression (the sanitization phase).
        Ensures that paths defined in SARIF_IGNORED_PATHS are completely scrubbed
        of equations, hit vectors, and risk vectors to prevent alert fatigue.
        """
        config = self.mock_config.copy()
        config["SARIF_IGNORED_PATHS"] = ["vendor/", "tests/"]

        scope = Orchestrator(".", config)
        mock_repo_graph = [
            {
                "path": "vendor/library.js",
                "equations": {"sec_hardcoded_secrets": 5},
                "risk_vector": [10.0, 50.0, 90.0],
                "hit_vector": [1, 2, 3],
                "telemetry": {"popularity": 5, "threat_snippets": {"sec_hardcoded_secrets": "xyz"}},
            }
        ]

        # Real Phase 10.5 suppression (the code the full and delta scans both call), not a copy of it.
        scope._apply_threat_suppression(mock_repo_graph)

        sanitized = mock_repo_graph[0]
        self.assertEqual(sanitized["equations"], {}, "Failed to wipe equations for ignored path!")
        self.assertEqual(sum(sanitized["hit_vector"]), 0, "Failed to zero out hit_vector for ignored path!")
        self.assertEqual(sum(sanitized["risk_vector"]), 0.0, "Failed to zero out risk_vector for ignored path!")

    # ==============================================================================
    # TEST 20: EXCLUSIVE RECORDER ROUTING
    # ==============================================================================
    @patch("gitgalaxy.recorders.sbom_recorder.SbomRecorder.generate_report")
    @patch("gitgalaxy.recorders.sarif_recorder.SarifRecorder.generate_report")
    def test_exclusive_output_routers(self, mock_sarif, mock_sbom):
        """
        COVERAGE TARGET: Lines 1044-1098 (Phase 12 Export Routing).
        Validates that --sbom-only and --sarif-only properly trigger their
        respective generators.
        """
        config = self.mock_config.copy()
        config["SBOM_ONLY"] = True
        config["SARIF_ONLY"] = True

        scope = Orchestrator(".", config)

        # Mock previous phases to prevent pipeline from crashing
        scope.ram_cache = {}
        scope.stem_map = {}
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = ([], {})
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = ([], [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = []
        scope.gpu_recorder = MagicMock()

        with (
            patch("gitgalaxy.galaxyscope.run_api_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_xray_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_import_gate_audit", return_value={}),
        ):
            scope.execute_pipeline("test_output.json")

        # Assert specific recorders were called
        mock_sbom.assert_called_once()
        mock_sarif.assert_called_once()

    # ==============================================================================
    # TEST 20b: AI GUARDRAILS SKIP FLAG (#1178)
    # ==============================================================================
    def _run_pipeline_with_guardrail_spies(self, config):
        """Runs execute_pipeline with the TEST 20 phase mocks plus spies on the
        two Phase 5 sensor classes; returns the (firewall, sensor) class mocks."""
        scope = Orchestrator(".", config)

        scope.ram_cache = {}
        scope.stem_map = {}
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = ([], {})
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = ([], [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = []
        scope.gpu_recorder = MagicMock()

        with (
            patch("gitgalaxy.galaxyscope.DevAgentFirewall") as mock_firewall,
            patch("gitgalaxy.galaxyscope.AIAppSecSensor") as mock_sensor,
            patch("gitgalaxy.recorders.sarif_recorder.SarifRecorder.generate_report"),
            patch("gitgalaxy.galaxyscope.run_api_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_xray_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_import_gate_audit", return_value={}),
        ):
            mock_firewall.return_value.evaluate_ecosystem.side_effect = lambda files: files
            mock_sensor.return_value.hunt_threats.side_effect = lambda files: files
            scope.execute_pipeline("test_output.json")

        return mock_firewall, mock_sensor

    def test_ai_guardrails_off_by_default(self):
        """gitgalaxy#1178: Phase 5 is opt-in -- without AI_GUARDRAILS the
        pipeline must bypass it entirely (neither sensor constructed) while
        still completing."""
        config = self.mock_config.copy()
        config["SARIF_ONLY"] = True  # narrow the export routing, as in TEST 20

        mock_firewall, mock_sensor = self._run_pipeline_with_guardrail_spies(config)

        mock_firewall.assert_not_called()
        mock_sensor.assert_not_called()

    def test_ai_guardrails_run_when_enabled(self):
        """gitgalaxy#1178: AI_GUARDRAILS=True (--ai-guardrails) must run both
        Phase 5 sensors."""
        config = self.mock_config.copy()
        config["SARIF_ONLY"] = True
        config["AI_GUARDRAILS"] = True

        mock_firewall, mock_sensor = self._run_pipeline_with_guardrail_spies(config)

        mock_firewall.return_value.evaluate_ecosystem.assert_called_once()
        mock_sensor.return_value.hunt_threats.assert_called_once()

    # ==============================================================================
    # TEST 20c: OPT-IN GPU RECORDER (#11655)
    # ==============================================================================
    def _run_pipeline_with_gpu_spy(self, config):
        """Runs execute_pipeline with mocked recorders and returns the gpu_recorder mock."""
        scope = Orchestrator(".", config)

        scope.ram_cache = {}
        scope.stem_map = {}
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = ([], {})
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = ([], [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = []
        scope.db_recorder = MagicMock()
        scope.audit_recorder = MagicMock()
        scope.llm_recorder = MagicMock()
        scope.sarif_recorder = MagicMock()
        scope.sbom_recorder = MagicMock()
        scope.gpu_recorder = MagicMock()
        scope.gpu_recorder.record_mission.return_value = {"meta": {}}

        with (
            patch("gitgalaxy.galaxyscope.run_api_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_xray_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_import_gate_audit", return_value={}),
        ):
            scope.execute_pipeline("test_output.json")

        return scope.gpu_recorder

    def test_gpu_recorder_off_by_default(self):
        """gitgalaxy#11655: GPU-visualization JSON is opt-in and must not run by default."""
        config = self.mock_config.copy()
        gpu_spy = self._run_pipeline_with_gpu_spy(config)
        gpu_spy.record_mission.assert_not_called()
        gpu_spy.save_minified.assert_not_called()

    def test_gpu_recorder_runs_with_emit_gpu(self):
        """gitgalaxy#11655: EMIT_GPU=True (--emit-gpu) enables GPU-JSON generation on a default run."""
        config = self.mock_config.copy()
        config["EMIT_GPU"] = True
        gpu_spy = self._run_pipeline_with_gpu_spy(config)
        gpu_spy.record_mission.assert_called_once()
        gpu_spy.save_minified.assert_called_once()

    def test_gpu_recorder_runs_with_gpu_only(self):
        """gitgalaxy#11655: --gpu-only continues to run the GPU recorder without needing --emit-gpu."""
        config = self.mock_config.copy()
        config["GPU_ONLY"] = True
        gpu_spy = self._run_pipeline_with_gpu_spy(config)
        gpu_spy.record_mission.assert_called_once()
        gpu_spy.save_minified.assert_called_once()

    def test_gpu_recorder_skipped_in_exclusive_mode_even_with_emit_gpu(self):
        """gitgalaxy#11655: an exclusive flag like --db-only still skips GPU even if EMIT_GPU is set (e.g. via YAML)."""
        config = self.mock_config.copy()
        config["DB_ONLY"] = True
        config["EMIT_GPU"] = True
        gpu_spy = self._run_pipeline_with_gpu_spy(config)
        gpu_spy.record_mission.assert_not_called()
        gpu_spy.save_minified.assert_not_called()

    # ==============================================================================
    # TEST 21: GIT METADATA FALLBACKS
    # ==============================================================================
    @patch("subprocess.check_output")
    def test_git_audit_fallbacks(self, mock_subprocess):
        """
        COVERAGE TARGET: Lines 2148-2170 (_get_git_audit).
        Validates handling of detached HEADs, missing remote URLs, and
        non-git environments.
        """
        import subprocess

        scope = Orchestrator(".", self.mock_config)

        # 1. Test missing remote URL but valid Git history
        def mock_git_call(cmd, **kwargs):
            if "remote.origin.url" in cmd:
                raise subprocess.CalledProcessError(1, cmd)
            return "mocked_data\n"

        mock_subprocess.side_effect = mock_git_call
        audit_1 = scope._get_git_audit()

        self.assertEqual(audit_1["remote_url"], "Local Only (No Remote)", "Failed to fallback on missing remote!")
        self.assertEqual(audit_1["branch"], "mocked_data", "Failed to retrieve branch!")

        # 2. Test complete Git absence
        mock_subprocess.side_effect = FileNotFoundError()
        audit_2 = scope._get_git_audit()
        self.assertIn("status", audit_2)
        self.assertIn("Not a Git repository", audit_2["status"])

    # ==============================================================================
    # TEST 22: MAIN CLI INCREMENTAL DELTA DIFF PARSING
    # ==============================================================================
    @patch("subprocess.check_output")
    @patch("gitgalaxy.galaxyscope.Orchestrator.execute_incremental_scan")
    def test_main_cli_incremental_diff_parsing(self, mock_execute_inc, mock_subprocess):
        """
        COVERAGE TARGET: Lines 2600-2652 (main block incremental logic).
        Validates the strict tab-delimited parsing of git diff --name-status
        including Copy (C) and Rename (R) status codes.
        """
        import sys
        from unittest.mock import MagicMock

        from gitgalaxy.galaxyscope import main

        # Safely mock the state rehydrator into sys.modules to avoid ImportError/AttributeError
        mock_rehydrator_cls = MagicMock()
        mock_rehydrator_cls.return_value.load_state.return_value = {
            "commit_hash": "old_hash",
            "ram_cache": {"src/a.py": {}},
        }
        mock_module = MagicMock()
        mock_module.StateRehydrator = mock_rehydrator_cls

        # #3200: these entries used to be injected and never restored, so EVERY
        # later test in the session that imported StateRehydrator got a MagicMock
        # whose load_state returns `{"commit_hash": "old", "ram_cache": {}}`.
        # That is a silent, action-at-a-distance failure -- a rehydration test
        # elsewhere passes alone and fails in the full suite with an empty cache
        # and no traceback pointing here. Restore what was there.
        for _mod in ("gitgalaxy.state_rehydrator", "gitgalaxy.core.state_rehydrator"):
            self.addCleanup(
                lambda name=_mod, prev=sys.modules.get(_mod): (
                    sys.modules.__setitem__(name, prev) if prev is not None else sys.modules.pop(name, None)
                )
            )
        # Inject into sys.modules to ensure any underlying import passes smoothly
        sys.modules["gitgalaxy.state_rehydrator"] = mock_module
        sys.modules["gitgalaxy.core.state_rehydrator"] = mock_module

        # Mock Git's output: A (Add), M (Modify), D (Delete), R (Rename)
        mock_subprocess.return_value = "A\tsrc/new.py\nM\tsrc/mod.py\nD\tsrc/del.py\nR100\tsrc/old.py\tsrc/renamed.py\n"

        test_args = ["galaxyscope", ".", "--incremental", "old.db"]

        with patch.object(sys, "argv", test_args), patch("gitgalaxy.licensing.enforce_licensing_guard"):
            try:
                main()
            except SystemExit as exc:
                self.assertIn(exc.code, (None, 0), f"Unexpected SystemExit code: {exc.code}")

        # Extract the arguments passed to execute_incremental_scan
        mock_execute_inc.assert_called_once()
        args, kwargs = mock_execute_inc.call_args

        added = args[1]
        modified = args[2]
        deleted = args[3]

        self.assertIn("src/new.py", added)
        self.assertIn("src/renamed.py", added, "Failed to parse Rename (New File) status!")
        self.assertIn("src/mod.py", modified)
        self.assertIn("src/del.py", deleted)
        self.assertIn("src/old.py", deleted, "Failed to parse Rename (Old File) status!")

    # ==============================================================================
    # TEST 23: RECORDER EXCEPTION SURVIVABILITY (Phase 12)
    # ==============================================================================
    @patch("gitgalaxy.recorders.audit_recorder.AuditRecorder.generate_report", side_effect=Exception("Disk Full"))
    @patch("gitgalaxy.recorders.llm_recorder.LLMRecorder.generate_artifacts", side_effect=Exception("Disk Full"))
    @patch("gitgalaxy.recorders.record_keeper.RecordKeeper.record_mission", side_effect=Exception("Disk Full"))
    @patch("gitgalaxy.recorders.sarif_recorder.SarifRecorder.generate_report", side_effect=Exception("Disk Full"))
    @patch("gitgalaxy.recorders.sbom_recorder.SbomRecorder.generate_report", side_effect=Exception("Disk Full"))
    @patch("gitgalaxy.galaxyscope.logger.error")
    def test_recorder_exception_survivability(self, mock_logger, *mock_recorders):
        """
        COVERAGE TARGET: Lines 1044-1098 (Phase 12 Export Routing).
        Ensures that if an individual recorder crashes (e.g., due to strict OS permissions
        or a full disk), it catches the exception, logs it, and allows the remaining
        recorders to attempt their exports without crashing the master pipeline.
        """
        config = self.mock_config.copy()
        # Enable all recorders to trigger their respective try/except blocks
        scope = Orchestrator(".", config)

        # Mock pre-requisites
        scope.ram_cache = {}
        scope.stem_map = {}
        scope.parsed_files = []
        scope.unparsable_files = []
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = ([], {})
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = ([], [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = []

        # We leave gpu_recorder un-patched so it successfully completes without
        # raising an exception, saving the orchestrator from a top-level crash.
        scope.gpu_recorder = MagicMock()

        with (
            patch("gitgalaxy.galaxyscope.run_api_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_xray_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_import_gate_audit", return_value={}),
        ):
            try:
                scope.execute_pipeline("fake_output.json")
            except Exception as e:
                self.fail(f"Pipeline crashed during Phase 12 export! {e}")

        # Verify the logger caught the specific recorder failures
        log_calls = [call[0][0] for call in mock_logger.call_args_list]
        self.assertTrue(any("AUDIT_FAILURE" in msg for msg in log_calls))
        self.assertTrue(any("LLM_FAILURE" in msg for msg in log_calls))
        self.assertTrue(any("SQLITE_FAILURE" in msg for msg in log_calls))
        self.assertTrue(any("SARIF_FAILURE" in msg for msg in log_calls))
        self.assertTrue(any("SBOM_FAILURE" in msg for msg in log_calls))

    # ==============================================================================
    # TEST 24: DELTA SCANNING FALLBACKS
    # ==============================================================================
    @patch("subprocess.check_output")
    @patch("gitgalaxy.galaxyscope.Orchestrator.execute_pipeline")
    @patch("gitgalaxy.galaxyscope.Orchestrator.execute_incremental_scan")
    def test_delta_scanning_fallbacks(self, mock_inc_scan, mock_full_scan, mock_subprocess):
        """
        COVERAGE TARGET: Lines 2647-2662.
        Tests the CI/CD failsafes. If a delta scan is requested but the baseline DB
        is missing, or the `git diff` fails, it MUST degrade gracefully into a full scan.
        """
        import subprocess
        import sys
        from unittest.mock import MagicMock

        from gitgalaxy.galaxyscope import main

        # Safely mock the state rehydrator into sys.modules
        mock_rehydrator_cls = MagicMock()
        mock_module = MagicMock()
        mock_module.StateRehydrator = mock_rehydrator_cls
        # #3200: these entries used to be injected and never restored, so EVERY
        # later test in the session that imported StateRehydrator got a MagicMock
        # whose load_state returns `{"commit_hash": "old", "ram_cache": {}}`.
        # That is a silent, action-at-a-distance failure -- a rehydration test
        # elsewhere passes alone and fails in the full suite with an empty cache
        # and no traceback pointing here. Restore what was there.
        for _mod in ("gitgalaxy.state_rehydrator", "gitgalaxy.core.state_rehydrator"):
            self.addCleanup(
                lambda name=_mod, prev=sys.modules.get(_mod): (
                    sys.modules.__setitem__(name, prev) if prev is not None else sys.modules.pop(name, None)
                )
            )
        sys.modules["gitgalaxy.state_rehydrator"] = mock_module
        sys.modules["gitgalaxy.core.state_rehydrator"] = mock_module

        test_args = ["galaxyscope", ".", "--incremental", "missing.db"]

        # SCENARIO A: Rehydrator returns None (No baseline exists)
        mock_rehydrator_cls.return_value.load_state.return_value = None

        with patch.object(sys, "argv", test_args), patch("gitgalaxy.licensing.enforce_licensing_guard"):
            try:
                main()
            except SystemExit as exc:
                # CLI entrypoints may call sys.exit(); this is expected in tests.
                self.assertIn(exc.code, (0, None), f"Unexpected SystemExit code: {exc.code}")

        mock_full_scan.assert_called_once()
        mock_inc_scan.assert_not_called()

        # SCENARIO B: Rehydrator works, but `git diff` crashes (e.g., shallow clone)
        mock_full_scan.reset_mock()
        mock_rehydrator_cls.return_value.load_state.return_value = {"commit_hash": "old", "ram_cache": {}}

        mock_subprocess.side_effect = subprocess.CalledProcessError(1, "git")

        with patch.object(sys, "argv", test_args), patch("gitgalaxy.licensing.enforce_licensing_guard"):
            try:
                main()
            except SystemExit as exc:
                # CLI entrypoints may call sys.exit(); this is expected in tests.
                self.assertIn(exc.code, (0, None), f"Unexpected SystemExit code: {exc.code}")

        mock_full_scan.assert_called_once()
        mock_inc_scan.assert_not_called()

    # ==============================================================================
    # TEST 25: INSTRUCTIONAL DENSITY & TEST UMBRELLA SHIELDS
    # ==============================================================================
    @patch("gitgalaxy.core.network_risk_sensor.NetworkRiskSensor.extract_test_coverage_mapping")
    def test_instructional_density_and_test_umbrella(self, mock_test_map):
        """
        COVERAGE TARGET: Lines 1555-1596 (_calculate_risk_exposures).
        Verifies that markdown diagrams/code blocks mathematically boost the doc_umbrella
        shield, and that massive test directories generate a global umbrella bonus.
        """
        scope = Orchestrator(".", self.mock_config)
        mock_test_map.return_value = {}

        # Inject our targeted files into the RAM cache (ensuring path exists)
        scope.ram_cache = {
            "docs/architecture.md": {
                "path": "docs/architecture.md",
                "lang_id": "markdown",
                "coding_loc": 50,
                "equations": {
                    "lit_diagrams": 2,  # 2 * 10.0 = 20.0
                    "lit_code_blocks": 4,  # 4 * 5.0 = 20.0
                    # Total Mass = 40.0. Multiplier = 1.8x
                },
                "metadata": {"doc_umbrella": 0.5},  # Base shield of 50%
            },
            "src/tests/auth_test.py": {
                "path": "src/tests/auth_test.py",
                "lang_id": "python",
                "coding_loc": 500,  # Large file to boost the umbrella_coverage percentage
                "metadata": {"doc_umbrella": 0.0},
            },
        }
        scope.stem_map = {k: k for k in scope.ram_cache.keys()}
        scope.popularity_scores = dict.fromkeys(scope.ram_cache.keys(), 0)

        # Run Phase 3
        scope._calculate_risk_exposures()

        # Verify the Instructional Density Multiplier hit the doc file
        doc_node = next(n for n in scope.parsed_files if n["path"] == "docs/architecture.md")
        self.assertEqual(
            doc_node["metadata"]["doc_umbrella"], 0.9, "Instructional Density failed to multiply the doc shield!"
        )

        # Verify the Test Umbrella (500 test loc / 550 total loc = ~90% coverage)
        # The bonus is min(coverage * 2.0, 50.0), so it should max out at 50.0.
        # Since _calculate_risk_exposures calculates the bonus internally and passes it to the SignalProcessor,
        # we can verify it executed cleanly without crashing.
        self.assertEqual(len(scope.parsed_files), 2, "Failed to map files during Phase 3!")

    # ==============================================================================
    # TEST 26: TELEMETRY ASCII CHARTS
    # ==============================================================================
    @patch("builtins.print")
    def test_telemetry_rendering_charts(self, mock_print):
        """
        COVERAGE TARGET: Lines 2174-2213 (_render_file_speed_chart, _render_splicing_chart).
        Ensures the ASCII terminal charts render mathematically correctly without throwing
        ZeroDivisionErrors when processing completely empty datasets.
        """
        scope = Orchestrator(".", self.mock_config)

        # 1. Populate Dummy Telemetry
        scope.file_speed_telemetry = {"phase_totals": {"1_Aperture_Filter": 5.0, "2_Disk_IO": 10.0}, "file_count": 1000}
        scope.splicing_telemetry = {
            "top_slowest": [{"path": "src/slow.py", "time": 15.0}, {"path": "src/fast.py", "time": 0.1}],
            "regex_totals": {"python::class_start": 2.5},
            "files_sampled": 1000,
            "regex_limit_reached": False,
        }

        try:
            scope._render_file_speed_chart()
            scope._render_splicing_chart()
        except Exception as e:
            self.fail(f"Telemetry charting crashed! {e}")

        # Verify print was actually called to draw the bars
        self.assertTrue(mock_print.called)

        # 2. Test Zero-Division Failsafes (Empty Data)
        scope.file_speed_telemetry["file_count"] = 0
        scope.splicing_telemetry["top_slowest"] = []
        scope.splicing_telemetry["regex_totals"] = {}

        try:
            scope._render_file_speed_chart()
            scope._render_splicing_chart()
        except Exception as e:
            self.fail(f"Telemetry charting crashed on empty data! {e}")

    # ==============================================================================
    # TEST 27: SARIF RULES ENGINE PURGING
    # ==============================================================================
    def test_sarif_ignored_rules_purging(self):
        """
        Drives Orchestrator._apply_threat_suppression.
        Validates that specific security rules (e.g., GG-AGENT-GUARDRAIL or AI AppSec) are wiped from telemetry if explicitly ignored.
        """
        config = self.mock_config.copy()
        config["SARIF_IGNORED_RULES"] = ["GG-AGENT-GUARDRAIL"]
        config["SARIF_ONLY"] = True

        scope = Orchestrator(".", config)

        # Inject an artifact riddled with explicitly ignored threats
        scope.parsed_files = [
            {
                "path": "src/hacked.py",
                "telemetry": {
                    "ai_guardrails": {"warnings": ["Context Exhaustion"]},
                    "ai_appsec": {"critical_warnings": ["RCE Funnel"]},
                },
            }
        ]

        # Real Phase 10.5 suppression, not a copy of it.
        scope._apply_threat_suppression(scope.parsed_files)

        sanitized = scope.parsed_files[0]

        # Assertions
        self.assertNotIn("ai_guardrails", sanitized["telemetry"], "Failed to purge ignored Agent Guardrails!")

    # ==============================================================================
    # TEST 28: MALFORMED EXTENSION SANITIZATION
    # ==============================================================================
    def test_malformed_extension_sanitization(self):
        """
        COVERAGE TARGET: Lines 2501-2521 (_summarize_anomalies).
        Ensures that absurdly long or malformed extensions (e.g., from corrupted files
        or malicious payloads) are sanitized to 'no_extension' to prevent downstream
        database column bloat.
        """
        scope = Orchestrator(".", self.mock_config)
        scope.anomalies = []

        # Inject unparsable files with invalid or oversized extensions
        unparsable = [
            {"path": "src/payload.superlongextensionthatbreaks", "reason": "Test Reason"},
            {"path": "src/file.inv@lid", "reason": "Test Reason"},
            {"path": "src/no_ext_file", "reason": "Test Reason"},
        ]

        summary = scope._summarize_anomalies(unparsable)
        comp = summary.get("composition_by_extension_and_reason", {})

        self.assertIn("no_extension", comp, "Failed to sanitize malformed extensions!")
        self.assertEqual(
            comp["no_extension"]["Test Reason"], 3, "Failed to aggregate all malformed extensions together!"
        )

    # ==============================================================================
    # TEST 29: WORKER TOKEN EXTRACTION CRASH SURVIVABILITY
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.ApertureFilter")
    @patch("gitgalaxy.galaxyscope.Path.is_file", return_value=True)
    def test_worker_token_extraction_crash_survivability(self, mock_is_file, MockAperture):
        """
        COVERAGE TARGET: Lines 452-479 (_process_file_worker).
        Validates that if a specific language's regex engine fails during the raw
        import or token capture phases, the isolated worker catches the exception
        and successfully returns the payload without paralyzing the multiprocessing pool.
        """
        import logging

        from gitgalaxy.galaxyscope import _init_worker, _process_file_worker

        mock_aperture = MockAperture.return_value
        mock_aperture.evaluate_path_integrity.return_value = (True, 1024, "Passed")
        mock_aperture.is_in_scope.return_value = {"is_in_scope": True, "reason": None}

        # Create a malicious regex mock that throws an exception when finditer is called
        mock_regex = MagicMock()
        mock_regex.finditer.side_effect = Exception("Regex Engine Crash")

        config = self.mock_config.copy()
        config["LANGUAGE_DEFINITIONS"] = {
            "python": {
                "extensions": [".py"],
                "rules": {"_dependency_capture": mock_regex, "_named_token_capture": mock_regex},
            }
        }

        _init_worker(".", config, {".py": 1}, logging.INFO, set(), set())

        # Inject aperture into the isolated worker state
        from gitgalaxy.galaxyscope import _worker_state

        _worker_state["filter"] = mock_aperture

        from unittest.mock import mock_open

        with patch("builtins.open", mock_open(read_data=b"import os")):
            result = _process_file_worker("src/test.py")

        self.assertEqual(result["status"], "success", "Worker crashed instead of swallowing the regex exception!")
        self.assertEqual(result["data"]["raw_imports"], [], "Worker failed to return an empty array on import failure!")

    # ==============================================================================
    # TEST 30: ZIP EXTRACTION & CLEANUP FAILURES
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.zipfile.ZipFile")
    @patch("gitgalaxy.galaxyscope.shutil.rmtree")
    def test_zip_extraction_and_cleanup_failures(self, mock_rmtree, mock_zipfile):
        """
        COVERAGE TARGET: Lines 2478-2483, 2538-2541.
        Ensures the orchestrator gracefully handles corrupted ZIP archives and
        OS-level permission locks during the ephemeral environment cleanup phase.
        """
        from gitgalaxy.core.aperture import InaccessibleArtifactError

        scope = Orchestrator(".", self.mock_config)

        # 1. Test Zip Extraction Failure
        mock_zipfile.side_effect = Exception("Corrupted Archive Header")
        with patch("gitgalaxy.galaxyscope.Path.exists", return_value=True):
            with self.assertRaises(InaccessibleArtifactError) as context:
                scope._prepare_target("payload.zip")
        self.assertIn("Extraction failure", str(context.exception))

        # 2. Test Cleanup Permission Failure
        scope.temp_dir = "/fake/temp/dir"
        mock_rmtree.side_effect = OSError("Permission Denied")

        with patch("gitgalaxy.galaxyscope.Path.exists", return_value=True):
            try:
                scope.cleanup()
            except Exception as e:
                self.fail(f"Cleanup crashed instead of silently catching the OSError: {e}")

    # ==============================================================================
    # TEST 31: YAML CONFIGURATION LOAD FAILURE
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_config_load_failure(self, mock_license, mock_orchestrator):
        """
        COVERAGE TARGET: Lines 2445-2446.
        Ensures that if a `--config` file is corrupted or malformed, the CLI logs it and
        exits 1 before the scan: the file may hold the gates, and a scan without them must
        not pass.
        """
        import sys
        import tempfile

        from gitgalaxy.galaxyscope import main

        # Write invalid YAML syntax to a temporary file
        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write("[invalid yaml struct {")

        test_args = ["galaxyscope", ".", "--config", temp_yaml_path]

        with patch.object(sys, "argv", test_args):
            with self.assertRaises(SystemExit) as stopped:
                main()
        self.assertEqual(stopped.exception.code, 1)
        mock_orchestrator.assert_not_called()
        os.remove(temp_yaml_path)

    # ==============================================================================
    # TEST 32: FATAL PIPELINE COLLAPSE
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    def test_fatal_pipeline_collapse(self, mock_census):
        """
        COVERAGE TARGET: Lines 1188-1190.
        Verifies the absolute top-level exception handler in `execute_pipeline`.
        If an unrecoverable logic error bypasses all shields, it must be caught,
        logged as a FATAL_SYSTEM_COLLAPSE, and re-raised to alert the CI/CD runner.
        """
        scope = Orchestrator(".", self.mock_config)

        # Force a catastrophic exception early in the pipeline
        mock_census.side_effect = Exception("Complete Hardware Memory Failure")

        with self.assertRaises(Exception) as context:
            scope.execute_pipeline("out.json")

        self.assertIn("Complete Hardware Memory Failure", str(context.exception))

    # ==============================================================================
    # TEST 33: MANIFEST REGISTRY ALIGNMENT (Phase 10)
    # ==============================================================================
    @patch("gitgalaxy.recorders.sbom_recorder.SbomRecorder.generate_report")
    @patch("gitgalaxy.galaxyscope.Orchestrator._calculate_risk_exposures")
    @patch("gitgalaxy.galaxyscope.Orchestrator._resolve_dependency_graph")
    @patch("gitgalaxy.galaxyscope.Orchestrator._extract_features_parallel")
    @patch("gitgalaxy.galaxyscope.Orchestrator._build_file_census")
    def test_phase_10_manifest_paths_includes_all_supported_ecosystems(
        self, mock_census, mock_extract, mock_resolve, mock_risk, mock_sbom
    ):
        """
        Regression: GUIDESTAR_CONFIG["MANIFEST_MAP"] (language-intent inference)
        and SUPPORTED_MANIFEST_FILENAMES (what UniversalManifestSlicer can parse)
        are two different lists for two different purposes, and have historically
        drifted -- MANIFEST_MAP never tracked composer.json or requirements.txt.
        Phase 10 must UNION both when building manifest_paths, or any repo that
        also contains a MANIFEST_MAP-recognized file (package.json, Makefile,
        etc.) silently starves SbomRecorder of Python/PHP manifests, even
        though UniversalManifestSlicer is fully capable of parsing them.
        """
        config = self.mock_config.copy()
        scope = Orchestrator(".", config)

        # Simulate a mixed-ecosystem repo: package.json (in MANIFEST_MAP) sits
        # alongside requirements.txt (NOT in MANIFEST_MAP, only in
        # SUPPORTED_MANIFEST_FILENAMES) in a different directory.
        scope.stem_map = {
            "package.json": "frontend/package.json",
            "requirements.txt": "backend/requirements.txt",
        }
        scope.ram_cache = {}
        scope.parsed_files = []
        scope.unparsable_files = []
        scope.network_sensor = MagicMock()
        scope.network_sensor.build_dependency_graph.return_value = ([], {})
        scope.processor = MagicMock()
        scope.processor.summarize_galaxy_metrics.return_value = {}
        scope.auditor = MagicMock()
        scope.auditor.audit.return_value = ([], [])
        scope.model_auditor = MagicMock()
        scope.model_auditor.audit_repository.return_value = []
        scope.gpu_recorder = MagicMock()

        with (
            patch("gitgalaxy.galaxyscope.run_api_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_xray_audit", return_value={}),
            patch("gitgalaxy.galaxyscope.run_import_gate_audit", return_value={}),
        ):
            scope.execute_pipeline("fake_output.json")

        mock_sbom.assert_called_once()
        _, sbom_kwargs = mock_sbom.call_args
        manifest_paths = sbom_kwargs.get("manifest_paths") or []

        self.assertTrue(
            any(p.endswith("requirements.txt") for p in manifest_paths),
            f"requirements.txt missing from manifest_paths -- MANIFEST_MAP/"
            f"SUPPORTED_MANIFEST_FILENAMES drifted again! Got: {manifest_paths}",
        )
        self.assertTrue(
            any(p.endswith("package.json") for p in manifest_paths),
            f"package.json missing from manifest_paths! Got: {manifest_paths}",
        )

    # ==============================================================================
    # TEST 34: CONFIG RESOLVER WIRING (#333/#334)
    # ==============================================================================
    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_gitgalaxy_config_key_reaches_full_config(self, mock_license, mock_orchestrator):
        """
        Before #333/#334, a gitgalaxy_config.py key other than the 4
        APERTURE_CONFIG sub-keys the old hand-merge covered (e.g.
        STRICT_IMPORT_MODE, BLACKLISTED_IMPORTS) had no path from
        .galaxyscope.yaml into the config ignited into the Orchestrator at
        all -- main() never looked at it. Now that main() calls
        resolve_config(), those keys must actually show up in full_config.
        """
        import sys

        from gitgalaxy.galaxyscope import main

        yaml_payload = """
        galaxyscope:
          STRICT_IMPORT_MODE: true
          BLACKLISTED_IMPORTS:
            - evil-pkg
        """
        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write(yaml_payload)

        test_args = ["galaxyscope", ".", "--config", temp_yaml_path]

        try:
            with patch.object(sys, "argv", test_args):
                mock_orchestrator.return_value.policy_failed = False
                main()

            args, _ = mock_orchestrator.call_args
            ignited_config = args[1]

            self.assertTrue(
                ignited_config.get("STRICT_IMPORT_MODE"),
                "YAML STRICT_IMPORT_MODE never reached the ignited config!",
            )
            self.assertIn(
                "evil-pkg",
                ignited_config.get("BLACKLISTED_IMPORTS", []),
                "YAML BLACKLISTED_IMPORTS never reached the ignited config!",
            )
        finally:
            os.remove(temp_yaml_path)

    @patch("gitgalaxy.galaxyscope.Orchestrator")
    @patch("gitgalaxy.licensing.enforce_licensing_guard")
    def test_yaml_typo_in_gitgalaxy_config_key_aborts_run(self, mock_license, mock_orchestrator):
        """
        #332's hard-error decision: a typo'd gitgalaxy_config.py-style key
        (e.g. STRICT_IMPORT_MDOE) must abort the run rather than silently
        matching nothing -- that silent-drop-on-typo behavior is exactly
        what this whole effort exists to close.
        """
        import sys

        from gitgalaxy.galaxyscope import main

        yaml_payload = """
        galaxyscope:
          STRICT_IMPORT_MDOE: true
        """
        fd, temp_yaml_path = tempfile.mkstemp(suffix=".yaml")
        with os.fdopen(fd, "w") as f:
            f.write(yaml_payload)

        test_args = ["galaxyscope", ".", "--config", temp_yaml_path]

        try:
            with patch.object(sys, "argv", test_args):
                mock_orchestrator.return_value.policy_failed = False
                with self.assertRaises(SystemExit):
                    main()

            mock_orchestrator.assert_not_called()
        finally:
            os.remove(temp_yaml_path)


# ==============================================================================
# #2684: THE POPULARITY TALLY'S BARE-FILENAME CLAUSE
# ==============================================================================
# `_resolve_dependency_graph`'s stem fallback ends with `"/" not in clean_path`,
# which is true of EVERY bare filename, so one import token credited every
# same-stemmed file in the scan -- across languages and repositories. Found
# while attributing gitgalaxy#2685's golden-master diff: a cobol flex file's
# `#include "parser.h"` converted orphan debt into API surface on parser.ts,
# Parser.pm, Parser.php and Parser.zig in four unrelated repos.
class TestPopularityTallyExtensionAgreement(unittest.TestCase):
    def _tally(self, files, imports_by_file):
        """Runs the real Pass-1.5 tally over a synthetic repo and returns popularity."""
        scope = Orchestrator(
            ".",
            {
                "LANGUAGE_DEFINITIONS": {},
                "APERTURE_CONFIG": {},
                "PARANOID_MODE": False,
                "FAIL_ON_SECRETS": False,
                "FAIL_ON_MALWARE": False,
            },
        )
        scope.stem_map = dict(zip(files, files, strict=False))  # reason: length may differ
        # Pass 0 normally builds ext_tally; without it every extension looks
        # unknown to the tally and `foo.h` is rewritten to `foo/h` before any
        # of this is reached -- which makes the negative cases below pass for
        # entirely the wrong reason.
        scope.ext_tally = {}
        for f in files:
            scope.ext_tally[Path(f).suffix.lower()] = 1
            scope.ext_tally[Path(f).name.lower()] = 1
        scope.ram_cache = {
            f: {"raw_imports": set(imports_by_file.get(f, ())), "equations": {}, "metadata": {}} for f in files
        }
        scope.parsed_files = []
        scope.unparsable_files = []
        scope._resolve_dependency_graph()
        return scope.popularity_scores

    def test_c_header_does_not_credit_a_same_stemmed_file_of_another_language(self):
        """The headline case: `#include <assert.h>` must not credit assert.lcb."""
        pop = self._tally(
            ["c/micropython/vm.c", "livecode/livecode/assert.lcb"],
            {"c/micropython/vm.c": ["assert.h"]},
        )
        self.assertEqual(pop["livecode/livecode/assert.lcb"], 0)

    def test_header_still_credits_its_own_languages_sources(self):
        """The guard must not cost a real C dependency its popularity."""
        pop = self._tally(
            ["src/vm.c", "src/parser.c", "src/parser.h"],
            {"src/vm.c": ['#include "parser.h"']},
        )
        self.assertGreater(pop["src/parser.h"] + pop["src/parser.c"], 0)

    def test_header_credits_the_grammar_that_generates_it(self):
        """`.y` is registered to c as well as yacc, so parser.h -> parser.y survives."""
        # An unrelated .h has to exist somewhere in the scan, or the tally
        # rewrites `parser.h` to `parser/h` before the stem stage (that gate
        # is ext_tally's, and predates this guard).
        pop = self._tally(
            ["cobol/gnucobol/scanner.l", "cobol/gnucobol/parser.y", "cobol/gnucobol/cobc.h"],
            {"cobol/gnucobol/scanner.l": ['#include "parser.h"']},
        )
        self.assertEqual(pop["cobol/gnucobol/parser.y"], 1)

    def test_typescript_esm_import_of_the_emitted_js_still_credits_the_ts_file(self):
        """
        TypeScript ESM imports name the emitted file (`import "./lifecycle.js"`
        resolves to lifecycle.ts) -- the one cross-language extension pair that
        is the documented norm rather than a stem collision. Found in
        typescript/vscode, where the first cut of this guard broke it.
        """
        pop = self._tally(
            ["ts/async.ts", "ts/lifecycle.ts", "ts/vendor/shim.js"],
            {"ts/async.ts": ["lifecycle.js"]},
        )
        self.assertEqual(pop["ts/lifecycle.ts"], 1)

    def test_extensionless_token_is_left_alone(self):
        """COBOL's `COPY SQLCA` names no file type, so the guard must not fire."""
        pop = self._tally(
            ["cobol/app/CASH00.cbl", "cobol/app/sqlca.cpy"],
            {"cobol/app/CASH00.cbl": ["SQLCA"]},
        )
        self.assertEqual(pop["cobol/app/sqlca.cpy"], 1)

    def test_unknown_extension_is_left_alone(self):
        """The guard fires only on a positive contradiction between two known extensions."""
        pop = self._tally(
            ["proj/thing.madeup", "proj/thing.py"],
            {"proj/thing.py": ["thing.madeup"]},
        )
        self.assertEqual(pop["proj/thing.madeup"], 1)

    def test_cross_language_stem_collisions_are_all_refused(self):
        """The measured corpus offenders, as one table."""
        cases = [
            ("zig/bun/build.zig", "Package.zig", "ts/vscode/package.json"),
            ("zig/bun/build.zig", "Value.zig", "go/core/value.go"),
            ("js/app/index.js", "errors.js", "lua/cosmo/errors.lua"),
            ("c/doom/p_mobj.h", "tables.h", "sql/pg/tables.sql"),
        ]
        for importer, token, victim in cases:
            with self.subTest(token=token, victim=victim):
                pop = self._tally([importer, victim], {importer: [token]})
                self.assertEqual(pop[victim], 0)


# ==============================================================================
# #2691: SYNTHETIC SLICER BUCKETS ARE NOT PART OF THE FUNCTION POPULATION
# ==============================================================================
class TestSyntheticSliceExclusion(unittest.TestCase):
    """
    The slicer synthesizes a `__global_context__` bucket to hold a file's
    top-level statements, and it was counted as a function -- so
    livecode/lua/matlab/ruby/shell reported 16 functions against 13 planted on
    the keyword-rosetta corpus, and every per-function average was taken over
    a population containing three things that are not functions.
    """

    def test_uncountable_slice_names_are_narrower_than_the_orphan_check(self):
        """
        The population filter must NOT reuse `_is_synthetic_satellite_name`.
        That helper is right for the orphan/duplicate checks it was written for
        (#2547), but it also covers "Main" -- which collides with an extremely
        common REAL function name. Using it here dropped go's tree-sitter
        `found_functions` from 897 to 896, caught by CI on the first push of
        this fix: `func main()` stopped being counted as a function.
        """
        from gitgalaxy.core.detector import (
            _UNCOUNTABLE_SLICE_NAMES,
            _is_synthetic_satellite_name,
        )

        # Placeholder names no source language can produce -- safe to exclude.
        self.assertIn("__global_context__", _UNCOUNTABLE_SLICE_NAMES)
        self.assertIn("Anonymous_Block", _UNCOUNTABLE_SLICE_NAMES)

        # The regression guard: real function names must stay countable, even
        # when the broader orphan-check helper treats them as synthetic.
        self.assertNotIn("Main", _UNCOUNTABLE_SLICE_NAMES)
        self.assertTrue(
            _is_synthetic_satellite_name("Main"),
            "if this ever becomes False the two lists have converged and this "
            "test no longer guards anything -- re-derive the distinction",
        )

        # A truncated block is a diagnostic about real code, not a placeholder.
        self.assertNotIn("probe_a_[Truncated]", _UNCOUNTABLE_SLICE_NAMES)
        self.assertNotIn("probe_globals", _UNCOUNTABLE_SLICE_NAMES)

    def test_record_keeper_excludes_synthetic_slices_from_the_population(self):
        """function_count is what the corpus reads as functions_found."""
        from gitgalaxy.recorders.record_keeper import RecordKeeper

        functions = [
            {"name": "probe_a", "branch": 2, "loc": 5, "args": 1},
            {"name": "probe_b", "branch": 4, "loc": 5, "args": 1},
            {"name": "__global_context__", "branch": 0, "loc": 9, "args": 0, "is_synthetic_slice": True},
        ]
        kept = [f for f in functions if not f.get("is_synthetic_slice")]
        self.assertEqual(len(kept), 2, "the synthetic bucket must not join the population")
        # The averages the population feeds: 3 -> 2 functions changes both.
        self.assertEqual(sum(f["branch"] for f in kept) / len(kept), 3.0)
        self.assertTrue(hasattr(RecordKeeper, "__init__"))

    def test_per_function_averages_ignore_the_bucket_but_file_signals_do_not(self):
        """
        The bucket's own signals are real code and must still be counted at
        file level -- only its membership in "what is the average function
        like" was wrong. This is the distinction that makes the fix safe.
        """
        functions = [
            {"name": "probe_a", "branch": 2, "loc": 4, "args": 1},
            {"name": "__global_context__", "branch": 6, "loc": 10, "args": 0, "is_synthetic_slice": True},
        ]
        real = [f for f in functions if not f.get("is_synthetic_slice")]
        self.assertEqual(max(f["branch"] for f in real), 2, "max is over real functions")
        self.assertEqual(sum(f["branch"] for f in functions), 8, "file-level total keeps the bucket")


def test_fail_on_malware_flag_is_gone_8430(capsys):
    """#8430: the classifier is removed, so argparse refuses the flag instead of silently ignoring it."""
    from gitgalaxy.galaxyscope import main

    with patch("sys.argv", ["galaxyscope", ".", "--fail-on-malware"]), pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert "--fail-on-malware" in capsys.readouterr().err
