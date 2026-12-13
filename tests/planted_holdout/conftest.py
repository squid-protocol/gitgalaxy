"""Put the repository root on sys.path so the holdout case files can `from tests.tools import ...` the same way
under CI's rootdir as they do locally (tests/ is not a package, so pytest's own path insertion does not provide it)."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
