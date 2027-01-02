"""SOP-002-v1 specification-grade decoy suite for HashiCorp HCL / Terraform (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 35/35 code-stream keyword families defined in hcl.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.

HCL `//` and `/* ... */` comments (HCL 2.0 Native Syntax §Comments) are stripped
from `code_stream` (#9553).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import family_decoy_runner as fdr
import family_validity_chart as fvc

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("hcl", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "hcl")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All HCL code-stream families with authentic Terraform/HCL positive controls (Req C).
HCL_FAMILIES: dict[str, str] = {
    "api": 'resource "aws_api_gateway_rest_api" "api" {}',
    "auth_middleware": 'resource "aws_iam_role" "app" {}',
    "branch": "count = var.enabled ? 1 : 0",
    "cleanup": "force_destroy = true",
    "comprehensions": "vals = [for x in var.items : x]",
    "concurrency": "parallelism = 4",  # #12170: a quota (`max_concurrency`) starts no work (concurrency contract)
    "debug_prints": "TF_LOG",  # #12170: `nonsensitive(` strips a protection: safety_bypasses'
    "dependency_injection": "depends_on = [aws_s3_bucket.b]",
    "events": 'resource "aws_sns_topic" "alerts" {}',
    "explicit_casts": "n = tonumber(var.port)",
    "globals": "env = terraform.workspace",
    "high_risk_execution": 'provisioner "local-exec" {}',
    "import": 'module "vpc" {',
    "io": 'body = file("config.json")',
    "ipc_rpc_bridges": 'resource "aws_lambda_invocation" "inv" {}',
    "listeners": 'resource "aws_lb_listener" "https" {}',
    "memory_alloc": "memory_size = 512",
    "reflection_metaprogramming": 'dynamic "ingress" {',
    "regex_execution": 'm = regex("[a-z]+", var.name)',
    "safety": "validation {",
    "safety_bypasses": "prevent_destroy = false",
    "serialization_parsing": "raw = jsonencode(var.cfg)",
    "short_circuit": "ok = var.a && var.b",  # #12592
    "state_mutation": "moved {",
    "system_config_mutation": 'resource "aws_ssm_parameter" "cfg" {}',
    "test": 'run "smoke" {',
    "test_skip": "skip_cleanup = true",
    "thread_sleeps": 'create_duration = "30s"',
    "time_date_logic": "now = timestamp()",
    "ui_framework": 'resource "grafana_dashboard" "main" {}',
}


# #12170: panics_and_aborts (ruling 2026-12-11: a check that stops only when it fails) and telemetry (ruling 2026-12-27, #12194:
# only a call that records) are stated absences.
def test_hcl_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["hcl"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(HCL_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(HCL_FAMILIES.items()))
def test_hcl_positive_control_and_hash_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for hcl.{family}: {stmt!r}"
    # Req A: HCL `#` comment forms
    # 1. Full-line `#` comment
    assert _hits(family, f"# {stmt}\n") == 0, f"G2 # comment leak for hcl.{family}"
    # 2. Inline trailing `#` comment (delta over prefix)
    base_hash = _hits(family, "x = 1 # SENTINEL_NOOP\n")
    assert _hits(family, f"x = 1 # {stmt}\n") <= base_hash, f"G4 inline # leak for hcl.{family}"
    # 3. String-to-comment boundary
    base_sc = _hits(family, 'x = "http://x" # SENTINEL_NOOP\n')
    assert _hits(family, f'x = "http://x" # {stmt}\n') <= base_sc, f"G6b string-comment leak for hcl.{family}"


@pytest.mark.parametrize(
    "commented",
    [
        '// resource "aws_api_gateway_rest_api" "api" {}\n',
        '/* resource "aws_api_gateway_rest_api" "api" {} */\n',
        '/*\nresource "aws_api_gateway_rest_api" "api" {}\n*/\n',
        'x = 1 // resource "aws_api_gateway_rest_api" "api" {}\n',
    ],
)
def test_hcl_slash_and_block_comments(commented: str):
    """Req A: HCL 2.0 spec supports `//` and `/* ... */` comments."""
    assert _hits("api", commented) == 0


@pytest.mark.parametrize(
    "code",
    [
        'resource "aws_api_gateway_rest_api" "api" { url = "http://x" }\n',
        'x = "a // b"\nresource "aws_api_gateway_rest_api" "api" {}\n',
        '# note /* open\nresource "aws_api_gateway_rest_api" "api" {}\n',
        '/* c */ resource "aws_api_gateway_rest_api" "api" {}\n',
    ],
)
def test_hcl_comment_markers_in_strings_or_after_comments_keep_code(code: str):
    """A `//` in a string, or a `/*` inside a `#` comment, must not hide real code."""
    assert _hits("api", code) >= 1


def test_hcl_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all HCL rules."""
    rules = LANGUAGE_DEFINITIONS["hcl"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(HCL_FAMILIES):
        pat = rules[fam]
        for cand in fdr.scrape_candidates(pat.pattern, fam):
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{1,40}$", cand):
                continue
            bare_ctx = next((c for c in (cand, f"{cand}(x)", f"{cand}(x, y)") if _hits(fam, c + "\n") > 0), None)
            if bare_ctx is None:
                continue
            decoy = (
                f"my_{bare_ctx}\n"
                if "(" in bare_ctx
                else (f"MY_{cand}_VAL\n" if cand.isupper() else f"my_{cand}_val\n")
            )
            if _hits(fam, decoy) > 0:
                leaks.append((fam, cand, decoy.strip()))
    assert leaks == [], f"HCL G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain attribute assignment is not a branch
        ("branch", 'name = "my-service"\n'),
        # Plain resource declaration is not a state mutation
        ("state_mutation", 'resource "aws_s3_bucket" "b" {}\n'),
        # timestamp() is time_date_logic, not a thread sleep
        ("thread_sleeps", "now = timestamp()\n"),
        # prevent_destroy = true is safety, not safety_bypasses
        ("safety_bypasses", "prevent_destroy = true\n"),
    ],
)
def test_hcl_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
