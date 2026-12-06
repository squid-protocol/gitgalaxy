"""Canary probe: a test that must fail."""


def test_the_planted_failure():
    assert 1 == 2
