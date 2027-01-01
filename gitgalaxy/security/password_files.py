# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""Files whose job is to hold passwords: `.env` and its variants, `.netrc`, `.pgpass` and the like.

A scan does not open them unless the user passes `--read-env-files` (owner, 2027-01-01: reading them needs permission).
The name alone decides, so nothing has to be read to find out.
"""

import re

READ_ENV_FILES = "READ_ENV_FILES"  # the key in APERTURE_CONFIG that `--read-env-files` sets

_PASSWORD_FILE = re.compile(
    r"(?:\A|[/\\])(?:\.env(?:rc)?(?:[._~-][^/\\]*)?|[^/\\]+\.env"
    r"|\.netrc|_netrc|\.pgpass|pgpass\.conf|\.npmrc|\.pypirc|\.my\.cnf|\.htpasswd|\.git-credentials)\Z",
    re.I,
)


def is_password_file(name: str) -> bool:
    return _PASSWORD_FILE.search(name) is not None
