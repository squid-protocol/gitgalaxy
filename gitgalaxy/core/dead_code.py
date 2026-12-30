# ==============================================================================
# GitGalaxy Core: True Dead Code Detection (#3266)
#
# Uses the repo-wide call graph (calls_out_to, transfers_to, decorated_by,
# references_to, property_reads, ctor_forms, fcall_sites, and func_fan_in)
# to flag genuinely unreferenced, non-public, non-entrypoint functions across
# the entire repository.
#
# Runs in Phase 4 immediately after `_resolve_function_calls()` in both full
# scans and delta scans so both modes produce identical results.
# ==============================================================================
from __future__ import annotations

from typing import Any

from gitgalaxy.core.call_resolver import (
    _GROUP_OF,
    CASE_INSENSITIVE_CALL_LANGS,
    CONFIDENT_RESOLUTIONS,
)
from gitgalaxy.core.function_population import is_population_function
from gitgalaxy.core.reachability_facts import (
    ENTRY_UNIT,
    FALL_THROUGH,
    REACHED,
    SECTION_FALL_THROUGH,
    SECTION_HEADER,
)

FunctionKey = tuple[str, str, int]  # (path, name, start_line)

# Standard runtime, language-lifecycle, and test-harness entrypoints that are
# invoked externally by a runtime or framework rather than by an in-repo call.
_RUNTIME_ENTRYPOINTS = frozenset(
    {
        "main",
        "Main",
        "wmain",
        "WinMain",
        "wWinMain",
        "DllMain",
        "init",
        "constructor",
        "finalize",
        "dispose",
        "setUp",
        "tearDown",
        "setUpClass",
        "tearDownClass",
        "setup_method",
        "teardown_method",
        "setup_function",
        "teardown_function",
        "setup_module",
        "teardown_module",
    }
)

_TEST_DIRS = frozenset({"test", "tests", "spec", "specs", "__tests__"})


def _is_test_path(rel_path: str) -> bool:
    """Return True if *rel_path* is in a test directory or uses a standard test filename."""
    if not rel_path:
        return False
    parts = rel_path.lower().split("/")
    if any(p in _TEST_DIRS for p in parts[:-1]):
        return True
    name = parts[-1]
    if name.startswith("test_") and len(name) > 5:
        return True
    for marker in ("_test.", ".test.", ".spec."):
        idx = name.find(marker)
        if idx != -1 and idx + len(marker) < len(name):
            return True
    return False


_TEST_FUNC_PREFIXES = ("test_", "Test", "Benchmark", "Example", "Fuzz")

# Non-executable or macro-synthesized declarations that cannot be reached by
# their extracted name.
_SKIP_DEF_SHAPES = frozenset({"signature", "macro"})


def _link_group(lang_id: str) -> str:
    low = (lang_id or "").lower()
    return _GROUP_OF.get(low, low)


def _norm_name(name: str, case_insensitive: bool) -> str:
    return name.casefold() if case_insensitive else name


def is_runtime_entrypoint(func: dict[str, Any], rel_path: str, lang_id: str) -> bool:
    """Return True if *func* is a known runtime, lifecycle, or test entrypoint."""
    name = str(func.get("name") or "")
    if not name:
        return True

    if name in _RUNTIME_ENTRYPOINTS:
        return True

    # Python dunder / magic methods (__init__, __new__, __repr__, __enter__, ...)
    if len(name) > 4 and name.startswith("__") and name.endswith("__"):
        return True

    # C++ / C# destructors (~ClassName)
    if name.startswith("~"):
        return True

    # COBOL PROGRAM-ID main line (#7170) is the program's external entrypoint.
    if func.get("def_shape") == "main_line":
        return True

    # Class constructors (Java / C++ / C# / PHP): method name == parent class name.
    parent_cls = func.get("parent_class_name")
    if parent_cls:
        low_lang = (lang_id or "").lower()
        ci = low_lang in CASE_INSENSITIVE_CALL_LANGS
        if _norm_name(name, ci) == _norm_name(str(parent_cls), ci):
            return True

    # Test functions: explicit test signal hit or standard test prefix in a test file.
    hv = func.get("hit_vector")
    if isinstance(hv, dict) and (hv.get("test", 0) or 0) > 0:
        return True

    return bool(_is_test_path(rel_path or "") and name.startswith(_TEST_FUNC_PREFIXES))


def _record_invoke(
    invoked_by: dict[tuple[str, str], FunctionKey | None],
    group: str,
    raw_name: str,
    caller_key: FunctionKey,
    case_insensitive: bool,
) -> None:
    if not raw_name:
        return
    key = (group, _norm_name(raw_name, case_insensitive))
    existing = invoked_by.get(key)
    if key not in invoked_by:
        invoked_by[key] = caller_key
    elif existing is not None and existing != caller_key:
        # Sentinel None: invoked by 2+ distinct callers.
        invoked_by[key] = None


def _clear_fallen_into(
    parsed_file: dict[str, Any], path: str, lang_id: str, func_flags: dict[FunctionKey, bool]
) -> int:
    """Clear the flag of each unit control runs into from the one above (#12569); returns how many stay flagged.

    A unit passes control on only when control entered it. A performed COBOL paragraph returns instead, so what
    follows it is not reached; a performed SECTION runs its paragraphs and returns at the next section header.
    """
    units = sorted(
        (
            (int(u.get("start_line", 0) or 0), str(u.get("name") or ""), u)
            for u in parsed_file.get("functions") or []
            if is_population_function(u)
        ),
        key=lambda item: item[:2],
    )
    if any(u.get("reached_by") in (FALL_THROUGH, SECTION_FALL_THROUGH) for _, _, u in units):
        jumped_to = {
            str(t).casefold()
            for u in parsed_file.get("functions") or []
            if isinstance(u, dict)
            for t in u.get("transfers_to") or ()
        }
        entered = in_section = False
        for line, name, unit in units:
            key: FunctionKey = (path, name, line)
            reason = unit.get("reached_by")
            header = reason in (SECTION_FALL_THROUGH, SECTION_HEADER)
            fallen = entered and reason in (FALL_THROUGH, SECTION_FALL_THROUGH)
            performed = in_section and reason == FALL_THROUGH
            if fallen or performed:
                func_flags[key] = False
            alive = not func_flags.get(key, False)
            returns = lang_id == "cobol"  # PERFORM comes back; a REXX or CLIST label runs on
            entered = (
                fallen
                or reason == ENTRY_UNIT
                or unit.get("def_shape") == "main_line"
                or name.casefold() in jumped_to
                or (alive and not returns)
            )
            in_section = performed or (header and alive)
    return sum(func_flags.get((path, name, line), False) for line, name, _ in units)


def detect_unreferenced_functions(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    language_defs: dict[str, Any] | None = None,
) -> tuple[dict[FunctionKey, bool], dict[str, int]]:
    """Classify every population function in *parsed_files* as referenced or unreferenced.

    Returns ``(func_flags, file_counts)`` where:
    - ``func_flags[(path, name, start_line)]`` is ``True`` iff the function is
      unreferenced (dead code candidate).
    - ``file_counts[path]`` is the number of unreferenced population functions
      in that file.
    """
    lang_defs = language_defs or {}

    # Track confident function targets directly from fcall_sites (covers both
    # standard call resolution and mainframe CALL/LINK/XCTL/JCL EXEC PGM=).
    confident_targets: set[FunctionKey] = set()
    # Map (link_group, normalized_callee_name) -> single caller FunctionKey, or
    # None when 2+ distinct callers invoke that name. Distinguishing a single
    # caller lets us ignore self-recursion while keeping O(1) memory per name.
    invoked_by: dict[tuple[str, str], FunctionKey | None] = {}

    path_to_lang: dict[str, str] = {}
    for f in parsed_files:
        path = str(f.get("path") or "")
        lang_id = str(f.get("lang_id") or "").lower()
        path_to_lang[path] = lang_id
        group = _link_group(lang_id)
        ci = lang_id in CASE_INSENSITIVE_CALL_LANGS

        # Iterate over ALL units including synthetic/calls_only module-level
        # buckets so top-level calls mark their callees alive.
        for unit in f.get("functions") or []:
            if not isinstance(unit, dict):
                continue
            caller_key: FunctionKey = (
                path,
                str(unit.get("name") or ""),
                int(unit.get("start_line", 0) or 0),
            )
            for list_field in (
                "calls_out_to",
                "transfers_to",
                "decorated_by",
                "references_to",
                "property_reads",
            ):
                for callee in unit.get(list_field) or ():
                    if isinstance(callee, str):
                        _record_invoke(invoked_by, group, callee, caller_key, ci)

            renames = unit.get("calls_out_renames")
            if isinstance(renames, dict):
                for orig_name in renames.values():
                    if isinstance(orig_name, str):
                        _record_invoke(invoked_by, group, orig_name, caller_key, ci)

            ctors = unit.get("ctor_forms")
            if isinstance(ctors, dict):
                for ctor_name in ctors:
                    if isinstance(ctor_name, str):
                        _record_invoke(invoked_by, group, ctor_name, caller_key, ci)

            bindings = unit.get("fptr_bindings")
            if isinstance(bindings, list):
                for b in bindings:
                    if isinstance(b, dict):
                        impl = b.get("implementation")
                        if isinstance(impl, str):
                            _record_invoke(invoked_by, group, impl, caller_key, ci)

    for site in fcall_sites or ():
        if not isinstance(site, dict):
            continue
        src_path = str(site.get("src_path") or "")
        src_key: FunctionKey = (
            src_path,
            str(site.get("src_name") or ""),
            int(site.get("src_line", 0) or 0),
        )
        if site.get("resolution") in CONFIDENT_RESOLUTIONS and site.get("dst_kind") == "function":
            dst_key: FunctionKey = (
                str(site.get("dst_path") or ""),
                str(site.get("dst_name") or ""),
                int(site.get("dst_line", 0) or 0),
            )
            if dst_key != src_key:
                confident_targets.add(dst_key)

        callee = site.get("callee")
        if isinstance(callee, str) and callee:
            src_lang = path_to_lang.get(src_path, "")
            _record_invoke(
                invoked_by,
                _link_group(src_lang),
                callee,
                src_key,
                src_lang in CASE_INSENSITIVE_CALL_LANGS,
            )

    func_flags: dict[FunctionKey, bool] = {}
    file_counts: dict[str, int] = {}

    for f in parsed_files:
        path = str(f.get("path") or "")
        lang_id = str(f.get("lang_id") or "").lower()
        lang_def = lang_defs.get(lang_id, {})
        is_positional = isinstance(lang_def, dict) and lang_def.get("invocation_model") == "positional"
        group = _link_group(lang_id)
        ci = lang_id in CASE_INSENSITIVE_CALL_LANGS

        for func in f.get("functions") or []:
            if not is_population_function(func):
                continue

            name = str(func.get("name") or "")
            line = int(func.get("start_line", 0) or 0)
            key: FunctionKey = (path, name, line)

            if is_positional:
                func_flags[key] = False
                continue

            if func.get("def_shape") in _SKIP_DEF_SHAPES:
                func_flags[key] = False
                continue

            if func.get("is_public") or func.get("reached_by") in REACHED:
                func_flags[key] = False
                continue

            if is_runtime_entrypoint(func, path, lang_id):
                func_flags[key] = False
                continue

            # Confidently invoked by another function (or mainframe CALL/LINK/XCTL/JCL).
            if (func.get("func_fan_in") or 0) > 0 or key in confident_targets:
                func_flags[key] = False
                continue

            # Ambiguous / name-level guard: alive if ANY other caller in the same
            # link group invokes this name (prevents false positives on untyped
            # method calls like obj.save() while still catching self-only recursion).
            invoke_key = (group, _norm_name(name, ci))
            if invoke_key in invoked_by:
                only_caller = invoked_by[invoke_key]
                if only_caller is None or only_caller != key:
                    func_flags[key] = False
                    continue

            func_flags[key] = True

        file_counts[path] = _clear_fallen_into(f, path, lang_id, func_flags)

    return func_flags, file_counts


def attach_dead_code_metrics(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    language_defs: dict[str, Any] | None = None,
) -> dict[str, int]:
    """Attach ``is_unreferenced`` per function and ``unreferenced_functions_count`` per file.

    Returns aggregate counts ``{"unreferenced_functions_count": ..., "population_functions_count": ...}``.
    """
    func_flags, file_counts = detect_unreferenced_functions(parsed_files, fcall_sites, language_defs)

    total_unref = 0
    total_pop = 0
    for f in parsed_files:
        path = str(f.get("path") or "")
        unref_loc = 0
        for func in f.get("functions") or []:
            if not isinstance(func, dict):
                continue
            if not is_population_function(func):
                func["is_unreferenced"] = False
                continue
            total_pop += 1
            key: FunctionKey = (
                path,
                str(func.get("name") or ""),
                int(func.get("start_line", 0) or 0),
            )
            is_unref = bool(func_flags.get(key, False))
            func["is_unreferenced"] = is_unref
            if is_unref:
                total_unref += 1
                unref_loc += int(func.get("loc", 0) or 0)

        f["unreferenced_functions_count"] = file_counts.get(path, 0)
        f["unreferenced_functions_loc"] = unref_loc

    return {
        "unreferenced_functions_count": total_unref,
        "population_functions_count": total_pop,
    }
