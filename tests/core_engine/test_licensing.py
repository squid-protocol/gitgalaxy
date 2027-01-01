import os
from unittest.mock import mock_open, patch

import pytest

from gitgalaxy import licensing
from gitgalaxy.licensing import TERMS, _validate_offline_key, enforce_licensing_guard


# ==============================================================================
# TEST 2: THE ZERO-DEPENDENCY .ENV LOADER
# ==============================================================================
@patch("os.path.exists")
def test_licensing_env_loader(mock_exists, monkeypatch):
    """Proves the custom .env loader parses variables without overriding existing ones."""
    # Strip the bypass so the engine actually runs the logic
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    # Pre-existing environment variable (should NOT be overwritten)
    monkeypatch.setattr(os, "environ", {"EXISTING_VAR": "keep_me"})

    mock_exists.return_value = True
    mock_env_content = (
        "# This is a comment\n"
        "\n"
        "GITGALAXY_LICENSE_KEY=COMMUNITY_FREE_TIER\n"  # gitleaks:allow
        "EXISTING_VAR=overwrite_me\n"
        'QUOTED_VAR="clean_value"\n'
    )

    with patch("builtins.open", mock_open(read_data=mock_env_content)):
        enforce_licensing_guard()

    assert os.environ.get("GITGALAXY_LICENSE_KEY") == "COMMUNITY_FREE_TIER"
    assert os.environ.get("EXISTING_VAR") == "keep_me"  # Protected!
    assert os.environ.get("QUOTED_VAR") == "clean_value"  # Quotes stripped


@patch("os.path.exists")
def test_licensing_env_loader_exception(mock_exists, monkeypatch, capsys):
    """Proves OS permission errors on the .env file are swallowed gracefully."""
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(os, "environ", {})
    mock_exists.return_value = True

    # Force a permission error when opening the .env file
    with patch("builtins.open", side_effect=PermissionError("Locked")):
        enforce_licensing_guard()  # it fails to read the file, and goes on as if there were no key
    assert capsys.readouterr().err == TERMS + "\n"


# ==============================================================================
# TEST 3: OFFLINE RSA MATH VALIDATION (_validate_offline_key)
# ==============================================================================
def test_validate_key_missing_or_malformed():
    """Proves empty or malformed keys are flagged as MALFORMED, not FORGED -- a
    fat-fingered copy-paste is not the same claim as cryptographic tampering."""
    # 1. Missing Key
    assert _validate_offline_key("") == "MISSING"
    assert _validate_offline_key(None) == "MISSING"

    # 2. Malformed Format
    assert _validate_offline_key("TOO-SHORT") == "MALFORMED"
    assert _validate_offline_key("WRONG-TIER-CUSTOMER-DATE-SIG") == "MALFORMED"  # Missing GG prefix

    # 3. Invalid Hex Signature (Throws ValueError internally)
    assert _validate_offline_key("GG-TIER-CUST-20991231-NOTHEX") == "MALFORMED"


@patch("gitgalaxy.licensing.pow")
def test_validate_key_cryptographic_authenticity(mock_pow):
    """Proves the engine authenticates exact hash matches and correctly evaluates dates."""

    # To test the math without your private key, we mock the pow() function
    # to return the exact SHA-256 integer hash of our fake payload.
    import hashlib

    payload = b"ENTERPRISE-ACME-20991231"
    expected_hash_int = int.from_bytes(hashlib.sha256(payload).digest(), byteorder="big")

    # 1. VALID KEY (Future Date)
    mock_pow.return_value = expected_hash_int
    valid_key = "GG-ENTERPRISE-ACME-20991231-1A2B"  # gitleaks:allow
    assert _validate_offline_key(valid_key) == "VALID"

    # 2. EXPIRED KEY (Authentic math, but date is in the past)
    payload_exp = b"ENTERPRISE-ACME-20000101"
    expected_hash_int_exp = int.from_bytes(hashlib.sha256(payload_exp).digest(), byteorder="big")
    mock_pow.return_value = expected_hash_int_exp

    expired_key = "GG-ENTERPRISE-ACME-20000101-1A2B"  # gitleaks:allow
    assert _validate_offline_key(expired_key) == "EXPIRED"

    # 3. FORGED KEY (Math mismatch -- the one branch that's actually tampering)
    mock_pow.return_value = 99999999999  # Incorrect decryption
    assert _validate_offline_key(valid_key) == "FORGED"

    # 4. CORRUPTED DATE FORMAT (signature checks out, but the payload itself
    # is broken -- still not tampering evidence, so it's MALFORMED not FORGED)
    payload_bad_date = b"ENTERPRISE-ACME-BAD_DATE"
    expected_hash_bad = int.from_bytes(hashlib.sha256(payload_bad_date).digest(), byteorder="big")
    mock_pow.return_value = expected_hash_bad

    corrupted_date_key = "GG-ENTERPRISE-ACME-BAD_DATE-1A2B"  # gitleaks:allow
    assert _validate_offline_key(corrupted_date_key) == "MALFORMED"


# ==============================================================================
# TEST 4: WHAT EACH KEY PRINTS (enforce_licensing_guard)
# ==============================================================================
def _notice(monkeypatch, capsys, key, status=None):
    monkeypatch.setattr(os, "environ", {} if key is None else {"GITGALAXY_LICENSE_KEY": key})
    monkeypatch.setattr("os.path.exists", lambda _path: False)  # the developer's own ~/.config/gitgalaxy/.env
    if status:
        monkeypatch.setattr(licensing, "_validate_offline_key", lambda _key: status)
    enforce_licensing_guard()
    out, err = capsys.readouterr()
    assert out == ""  # a report can be piped from stdout
    return err


@pytest.mark.parametrize("key", [None, "", "COMMUNITY_FREE_TIER"])
def test_no_key_and_the_free_key_print_the_same_two_lines(monkeypatch, capsys, key):
    assert _notice(monkeypatch, capsys, key) == TERMS + "\n"
    assert TERMS.count("\n") == 1 and "Companies need a license" in TERMS
    assert "days" not in TERMS  # no standing free trial: a company asks for one (owner, 2027-01-01)


def test_a_valid_commercial_key_prints_nothing(monkeypatch, capsys):
    assert _notice(monkeypatch, capsys, "GG-VALID-KEY", "VALID") == ""


def test_an_expired_key_gets_a_renewal_line(monkeypatch, capsys):
    err = _notice(monkeypatch, capsys, "GG-OLD-KEY", "EXPIRED")
    assert "has expired" in err and "joe@gitgalaxy.io" in err and err.count("\n") == 1


@pytest.mark.parametrize("status", ["MALFORMED", "FORGED"])
def test_a_key_that_does_not_verify_is_not_an_accusation(monkeypatch, capsys, status):
    err = _notice(monkeypatch, capsys, "GG-TRUNCATED", status)
    assert "could not be verified" in err and TERMS in err
    assert not any(word in err.lower() for word in ("forge", "tamper", "violation", "compliance"))


def test_nothing_in_the_license_check_waits():
    """The wait before a scan was removed (owner, 2026-12-31): no key state may bring it back."""
    assert not hasattr(licensing, "time")


# ==============================================================================
# TEST 5: EXPIRY IS EVALUATED IN UTC (#502)
# ==============================================================================
@patch("gitgalaxy.licensing.pow")
def test_validate_key_expiry_is_utc_and_tz_safe(mock_pow):
    """#502: expiry must be checked against UTC-midnight using two tz-AWARE
    datetimes. Guards two regressions: (a) a naive-vs-aware comparison would
    raise TypeError, and (b) expiry drifting to the server's local midnight.

    We freeze now() to a fixed UTC instant and authenticate a key whose expiry
    date is the SAME calendar day: since expiry is that day's 00:00 UTC and now
    is noon UTC, the key must read EXPIRED. A day later must read VALID.
    """
    import hashlib
    from datetime import datetime as real_datetime
    from datetime import timezone

    def authenticate(date_str):
        payload = f"ENTERPRISE-ACME-{date_str}".encode()
        mock_pow.return_value = int.from_bytes(hashlib.sha256(payload).digest(), byteorder="big")
        return f"GG-ENTERPRISE-ACME-{date_str}-1A2B"  # gitleaks:allow

    frozen_now = real_datetime(2025, 6, 15, 12, 0, 0, tzinfo=timezone.utc)

    with patch("gitgalaxy.licensing.datetime.datetime") as mock_dt:
        # now(tz) is frozen; strptime delegates to the real implementation.
        mock_dt.now.return_value = frozen_now
        mock_dt.strptime = real_datetime.strptime

        # Same UTC day: expiry is 2025-06-15 00:00 UTC, now is noon UTC -> EXPIRED.
        assert _validate_offline_key(authenticate("20250615")) == "EXPIRED"
        # One day later: expiry is 2025-06-16 00:00 UTC, still ahead of now -> VALID.
        assert _validate_offline_key(authenticate("20250616")) == "VALID"
