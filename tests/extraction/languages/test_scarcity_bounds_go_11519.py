"""Strict extraction tests for Go scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def test_go_dialect_declared_at_top_level():
    go_def = LANGUAGE_DEFINITIONS["go"]
    assert go_def.get("scarcity_bounds_dialect") == "go"
    assert "scarcity_bounds_dialect" not in go_def["rules"]


def test_go_all_six_bound_kinds_numeric_and_units():
    code = """package worker

import (
    "context"
    "net/http"
    "time"
)

func run(ctx context.Context) {
    jobs := make(chan Job, 64)
    sem := semaphore.NewWeighted(8)
    ctx2, cancel := context.WithTimeout(ctx, 5*time.Second)
    defer cancel()
    ticker := time.NewTicker(500 * time.Millisecond)
    defer ticker.Stop()
    srv := &http.Server{
        ReadTimeout: 10 * time.Second,
    }
    cfg := Config{
        MaxRetries: 3,
        MaxIterations: 20,
    }
    _ = jobs
    _ = sem
    _ = ctx2
    _ = srv
    _ = cfg
}
"""
    bounds = extract_scarcity_bounds("go", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("queue", "make(chan)", "64", None, False) in summary
    assert ("pool", "semaphore.NewWeighted", "8", None, False) in summary
    assert ("timeout", "context.WithTimeout", "5*time.Second", "time.Second", False) in summary
    assert ("interval", "time.NewTicker", "500 * time.Millisecond", "time.Millisecond", False) in summary
    assert ("timeout", "ReadTimeout", "10 * time.Second", "time.Second", False) in summary
    assert ("retry", "MaxRetries", "3", None, False) in summary
    assert ("iteration", "MaxIterations", "20", None, False) in summary


def test_go_symbolic_bounds():
    code = """package worker

func configure(cfg Config) {
    ch := make(chan int, cfg.QueueCap)
    ctx, cancel := context.WithTimeout(ctx, time.Duration(cfg.Timeout)*time.Second)
    defer cancel()
    db.SetMaxOpenConns(maxConns)
    g.SetLimit(runtime.NumCPU())
    maxRetries := envRetries
    _ = ch
    _ = ctx
    _ = maxRetries
}
"""
    bounds = extract_scarcity_bounds("go", code)
    by_construct = {b["construct"]: b for b in bounds}
    assert by_construct["make(chan)"]["symbolic"] is True
    assert by_construct["make(chan)"]["literal"] == "cfg.QueueCap"
    assert by_construct["context.WithTimeout"]["symbolic"] is True
    assert by_construct["context.WithTimeout"]["unit"] == "time.Second"
    assert by_construct["SetMaxOpenConns"]["symbolic"] is True
    assert by_construct["SetLimit"]["literal"] == "runtime.NumCPU()"
    assert by_construct["SetLimit"]["symbolic"] is True
    assert by_construct["maxRetries"]["symbolic"] is True


def test_go_exclusions_unbounded_strings_comments_and_comparisons():
    code = """package worker

// make(chan int, 64)
/* context.WithTimeout(ctx, 5*time.Second) */
func f() {
    a := 3
    ch := make(chan int)
    msg := "setTimeout(fn, 300) make(chan int, 64) MaxRetries: 5"
    raw := `time.NewTicker(1 * time.Second)`
    if maxRetries == 3 || maxRetries >= 5 {
        return
    }
    type S struct {
        Timeout time.Duration
        MaxRetries int
    }
    _ = a
    _ = ch
    _ = msg
    _ = raw
}
"""
    assert extract_scarcity_bounds("go", code) == []


@pytest.mark.parametrize(
    "payload",
    [
        "make(chan int, " + "1" * 20_000 + ")",
        "Timeout: " + " " * 20_000 + "5",
        "context.WithTimeout(" + "(" * 5_000,
    ],
    ids=["long_digits", "long_spaces", "unclosed_parens"],
)
def test_go_redos_linear_scaling(payload):
    t0 = time.perf_counter()
    extract_scarcity_bounds("go", payload)
    assert time.perf_counter() - t0 < 0.25
