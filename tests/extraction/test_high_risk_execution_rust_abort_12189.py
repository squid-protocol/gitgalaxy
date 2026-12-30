"""#12189: rust `abort` is a `high_risk_execution` site only when the call ends the process.

A task or abort handle's `.abort()`, an associated `Type::abort()` and an `fn abort` definition end nothing
(docs/high_risk_execution_rule_contract.md, C1a and C2).
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SITES = [
    "std::process::abort();",
    "::std::process::abort();",
    "process::abort();",
    "unsafe { libc::abort() }",
    "unsafe { ::libc::abort() }",
    "core::intrinsics::abort();",
    "std::intrinsics::abort();",
    "abort();",
    "abort ();",
    "abort::<u8>();",
    "unsafe { abort() }",
    "Err(_) => abort(),",
]

LOOKALIKES = [
    # a task or abort handle
    "handle.abort();",
    "bg_task.abort();",
    "self.abort();",
    "self.handle.abort();",
    "abort_handle.abort::<u8>();",
    "handle\n        .abort();",
    "tasks.iter().for_each(|t| t.abort());",
    # an associated or module-local function
    "JoinHandle::abort(&handle);",
    "tokio::task::AbortHandle::abort(&h);",
    "Self::abort();",
    "self::abort();",
    "crate::abort();",
    "Transaction::abort(tx)?;",
    # a definition or declaration
    "fn abort() {}",
    "pub fn abort(&mut self) {}",
    'extern "C" { fn abort() -> !; }',
    "trait Cancel { fn abort(&self); }",
    # other names, and no call
    "handle.abort_all();",
    "set_abort();",
    "use std::process::abort;",
]


_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_RUST = StructuralExtractor("rust", LANGUAGE_DEFINITIONS)


def _hits(code: str) -> int:
    source = "fn f() {\n    " + code + "\n}\n"
    streams = _PRISM.split_streams(source, "rust")
    result = _RUST.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=source
    )
    return int((result.get("equations") or {}).get("high_risk_execution", 0))


@pytest.mark.parametrize("code", SITES)
def test_a_process_abort_is_one_site(code: str) -> None:
    assert _hits(code) == 1


@pytest.mark.parametrize("code", LOOKALIKES)
def test_a_handle_or_definition_is_not_a_site(code: str) -> None:
    assert _hits(code) == 0
