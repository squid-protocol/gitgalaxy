import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

# Adjust the import path if necessary based on your actual module structure
from gitgalaxy.metrics import chronometer
from gitgalaxy.metrics.chronometer import Chronometer

# Seconds. Large, because GitWatchdog counts the same budget on the real clock and must never fire here.
BUDGET_S = 60.0


class TestChronometerTimeout(unittest.TestCase):
    """
    The hard stop on an endless Git stream. The sweep reads a fake clock that only the stream moves, so the
    result does not depend on how fast the runner is (#12705: a 50 ms real budget ran out before the first line).
    """

    def _sweep_endless_stream(self, delay_before_first_line: float) -> tuple[int, bool]:
        """
        Runs the sweep over an infinite git log, one second of fake time per file line, then checks that the
        zombie process was reaped at the OS level via kill() and communicate().
        """
        now = [1000.0]

        # 1. Setup the Infinite Stream
        def infinite_git_log():
            now[0] += delay_before_first_line
            while True:
                # Yields a valid line so the internal logic has to do work
                yield "@@GIT_COMMIT@@|mock_hash|1700000000|1700000000|TestAuthor\n"
                now[0] += 1.0
                yield "src/main.py\n"

        # We attach the generator to a MagicMock so we can assert .close() is called on it later
        mock_stdout = MagicMock()
        mock_stdout.__iter__.return_value = infinite_git_log()
        mock_stderr = MagicMock()

        # 2. Setup the Mock Process
        mock_process = MagicMock()
        mock_process.stdout = mock_stdout
        mock_process.stderr = mock_stderr

        # 3. Initialize Chronometer (calibration is bypassed)
        with patch.object(Chronometer, "_initialize_history_scan"):
            chrono = Chronometer(Path("/mock/repo"))

        # 4. Ignite the stream on the fake clock
        with (
            patch.object(chronometer.subprocess, "Popen", return_value=mock_process),
            patch.object(chronometer, "time", SimpleNamespace(time=lambda: now[0])),
        ):
            result = chrono._stream_git_log(
                cmd=["git", "log", "mock_args"],
                ignored_hashes=set(),
                tracked_files=set(),
                required_files=10000,
                timeout_limit=BUDGET_S,
                start_time=now[0],
            )

        # --- THE ZOMBIE KILL SWITCH VERIFICATION ---
        # Did we send the SIGKILL?
        mock_process.kill.assert_called_once()

        # Did we flush the pipes? (Crucial: kill() without communicate() leaves a zombie)
        mock_process.communicate.assert_called_once()

        # Did we close the file descriptors to prevent FD leaks?
        mock_stdout.close.assert_called_once()
        mock_stderr.close.assert_called_once()

        return result

    def test_zombie_process_kill_switch(self):
        """The timeout cuts the stream part-way: every line read within the budget is counted, no later one."""
        processed_lines, reached_target = self._sweep_endless_stream(delay_before_first_line=0.0)

        self.assertEqual(processed_lines, int(BUDGET_S))
        self.assertFalse(reached_target, "The stream should have aborted before reaching the file target.")

    def test_budget_spent_before_the_first_line(self):
        """A slow start uses up the budget: nothing is processed, and the process is still reaped."""
        processed_lines, reached_target = self._sweep_endless_stream(delay_before_first_line=BUDGET_S + 1.0)

        self.assertEqual(processed_lines, 0)
        self.assertFalse(reached_target)


if __name__ == "__main__":
    unittest.main()
