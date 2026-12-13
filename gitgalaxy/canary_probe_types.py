"""Canary probe: a type error."""


def probe() -> int:
    return "not an int"
