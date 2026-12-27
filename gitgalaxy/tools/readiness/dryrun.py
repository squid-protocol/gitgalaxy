# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#4726: the translate-only dry run of `gitgalaxy assess`.

Each COBOL program is translated by the det translator (no model, no Docker, Db2 or JDK) against a synthetic service
stub and an empty generated project, and only the outcome is kept: whole / holes / refused, the statement counts, and
the class name of a refusal. A hole's text (it can quote the program) is reduced at once to a closed gap class
(`schema.gap_class`, or `other`) and then dropped: the outcome never holds it.

The stub stands in for the estate's generated project, so this is a LOWER BOUND on what the full translate does: a
CICS program's COMMAREA contract and a CALL / LINK target's service are not resolved, and a callee's holes are not
credited to its caller (#4803). It is a translation status, not a proof level.

#5649: given the estate's scan DB, a program is translated on the engine's record layouts ("engine" mode by default; a record
that does not pair with the engine's fields refuses the program as LayoutDisagrees). Without a scan the translator lays
its own records out.
"""

from __future__ import annotations

import re
import signal
import tempfile
from pathlib import Path
from typing import Any

WHOLE, HOLES, REFUSED = "whole", "holes", "refused"
TRANSLATIONS = (WHOLE, HOLES, REFUSED)
TIMEOUT_S = 60
PKG = "com.gitgalaxy.modernized"
BATCH_STUB = "public class {svc}Service {{\n}}\n"
CICS_STUB = "public class {svc}Service {{\n  void runTask(CicsTask task) {{\n  }}\n}}\n"


class Timeout(Exception):
    pass


def _alarm(_sig: int, _frame: Any) -> None:
    raise Timeout


def _with_timeout(fn: Any, seconds: int) -> Any:
    """`fn()` under a SIGALRM fuse where the platform has one (main thread, POSIX); plain elsewhere."""
    if not hasattr(signal, "SIGALRM"):
        return fn()
    old = signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(seconds)
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def translate_program(
    prog: Path,
    copy_dirs: list[Path],
    estate_opt: Any,
    project: Path,
    timeout: int = TIMEOUT_S,
    layouts: Any = None,
    estate_programs: frozenset[str] = frozenset(),
    engine_copies: Any = None,
    declared_encoding: str | None = None,
) -> dict[str, Any]:
    """{"translation": whole | holes | refused, "statements", "translated_statements", "holes"} of one program, or
    {"translation": refused, "refusal": <exception class name>}. `layouts`: the program's engine record layouts
    (det.engine_layout.EngineLayouts) or None. `engine_copies`: the engine's COPY resolution (det.source.EngineCopies)."""
    from gitgalaxy.core.estate_options import effective_options
    from gitgalaxy.core.source_text import read_source
    from gitgalaxy.tools.cobol_to_java.det import program as P
    from gitgalaxy.tools.readiness.schema import gap_class

    try:
        dec = engine_copies.page(prog) if engine_copies is not None and engine_copies.page(prog) else declared_encoding
        src = read_source(prog, declared=dec)
        text = src.text
        svc = re.sub(r"[^A-Za-z0-9]", "", prog.stem.title()) or "Program"
        stub = (CICS_STUB if re.search(r"(?i)\bEXEC\s+CICS\b", text) else BATCH_STUB).format(svc=svc)
        layers = effective_options(case=None, estate=estate_opt, program=prog.stem).layers
        r = _with_timeout(
            lambda: P.translate(
                prog,
                copy_dirs,
                stub,
                PKG,
                None,
                project,
                "dispatch",
                True,  # typed, groups: the product default (#10822)
                True,
                layers,
                layouts=layouts,
                engine_copies=engine_copies,
            ),
            timeout,
        )
    except Timeout:
        return {"translation": REFUSED, "refusal": "Timeout"}
    except Exception as e:
        return {"translation": REFUSED, "refusal": type(e).__name__}
    stats = [r.stats, *(x.stats for x in r.extra)]  # #5106: each sibling program the unit CALLs counts for it
    holes = sum(len(st["holes"]) for st in stats)
    return {
        "translation": HOLES if holes else WHOLE,
        "statements": sum(int(st["statements"]) for st in stats),
        "translated_statements": sum(int(st["translated"]) for st in stats),
        "holes": holes,
        "gap_classes": sorted(
            {gap_class(h, estate_programs=estate_programs) for st in stats for h in st["holes"]}
        ),  # closed names, never the text
    }


def _estate_program_names(programs: list[Path], ir: Any) -> frozenset[str]:
    """#11992 estate-first rule: every program name present in the estate wins over the vendor catalog."""
    names = {p.stem.upper() for p in programs}
    if ir is not None:
        from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import _CALLEE_LANGUAGES, _declares_programs

        for p, f in ir.files.items():
            if f.language in _CALLEE_LANGUAGES or f.language == "cobol":
                names.add(Path(p).stem.upper())
            if _declares_programs(f):
                names.update(pid.upper() for pid in f.program_ids)
    return frozenset(names)


def dry_run(
    estate: Path,
    copy_dirs: list[Path],
    estate_opt: Any,
    programs: list[Path],
    timeout: int = TIMEOUT_S,
    scan_db: Path | None = None,
    layouts: str | None = "engine",
    source_encoding: Any = None,
) -> dict[str, dict[str, Any]]:
    """{estate-relative program path: outcome} for `programs`; nothing is written into `estate`. `scan_db`: the
    estate's scan (galaxy master DB), supplying both the engine's COPY resolution (#11988) and record layouts (#5649)."""
    from gitgalaxy.core.source_text import resolve_declared_encoding
    from gitgalaxy.tools.cobol_to_java.det import source as S
    from gitgalaxy.tools.cobol_to_java.det.engine_layout import EngineLayouts

    ir = None
    if scan_db is not None:
        from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

        ir = load_galaxy_ir(scan_db)
    estate_programs = _estate_program_names(programs, ir)
    out: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="gitgalaxy-dryrun-") as tmp:
        project = Path(tmp) / "project"
        (project / "src" / "main" / "java").mkdir(parents=True)
        for prog in programs:
            rel = str(prog.relative_to(estate)).replace("\\", "/")
            lay = EngineLayouts.from_ir(ir, rel, estate, layouts) if (ir is not None and layouts) else None
            eng = S.engine_copies_from_ir(ir, rel, estate) if ir is not None else None
            if eng is not None:
                eng = eng.with_guess(True, declared_encoding=source_encoding)
            decl = resolve_declared_encoding(rel, source_encoding)
            out[rel] = translate_program(
                prog,
                copy_dirs,
                estate_opt,
                project,
                timeout,
                lay,
                estate_programs,
                engine_copies=eng,
                declared_encoding=decl,
            )
    return out
