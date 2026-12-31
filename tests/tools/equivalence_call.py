"""
The equivalence harness for a CALLed subprogram (#4023 follow-up): a case with `"kind": "call"`.

A subprogram's outputs are what it leaves in its caller's storage -- its BY REFERENCE USING items -- and its
RETURN-CODE. So a case lists CALLs, each with the value of every USING item
before the call:

    "kind": "call", "program": "CSUTLDTC", "program_source": "app/cbl/CSUTLDTC.cbl",
    "using": [{"name": "LS-DATE", "size": 10}, {"name": "LS-DATE-FORMAT", "size": 10}, {"name": "LS-RESULT", "size": 80}],
    "calls": [{"name": "iso-date", "args": ["2022-07-18", "YYYY-MM-DD", ""], "why": "..."}]

COBOL side -- a generated driver (EQCALLDR) sets the items, CALLs the program, and writes one record per call:
every item as the call left it, then RETURN-CODE (S9(4) SIGN LEADING SEPARATE). Built with GnuCOBOL like the
other cases (-ftraceall: coverage), with the harness's LE service models (tests/equivalence/le: CEEDAYS) and the
abend stub. Java side -- the generated service's handleCall(CobolRef<String>, ...) (the call forge's signature:
each BY REFERENCE item a CobolRef, the RETURN-CODE returned), driven by a generated JUnit test that writes the same
record. The records are compared field by field, as a batch output is.

An elementary PIC X item is a CobolRef<String>, its record bytes compared. A group item (IBM DBB EPSNBRVL's
EPS-NUMBER-VALIDATION) is the call forge's contract DTO: the case names its layout,

    "using": [{"name": "EPS-NUMBER-VALIDATION", "size": 129,
               "record": {"copybook": "zBuilder/MortgageApplication/copybook/epsnbrpm.cpy", "name": "EPS-NUMBER-VALIDATION"}}]

and the argument is still the item's text before the call. The Java side receives a DTO built from that text field
by field (decoded with the layout, mapped to the DTO's properties by their offset comments) and writes the DTO it
gets back; the COBOL side's bytes are decoded with the same layout and every field compared by value, as a LINKed
program's COMMAREA is (equivalence_cics._same). A DTO property that nests another DTO is Unsupported.

#5561: a subprogram that owns files (CardDemo CBSTM03B: four indexed files driven through its request block) names
them as a batch case does -- `"datasets": {"TRNXFILE": {"input": ..., "organization": "indexed", "reclen": 80,
"keys": [...], "entity": "..."}}`. The COBOL side loads each input (the batch loader) and binds the DD in the run's
environment; the Java side loads the entity's repository (or copies a sequential input into the datasets area) before
the calls (a group request block, CBSTM03B's, is the DTO path: the same hooks). The files are inputs: a `compare`
dataset is Unsupported.

#4778: the item is compared whole, as #4765 compares a COMMAREA: every field of its layout and every occurrence of a
table, by name and subscript (EPS-X(3)), each side's OCCURS DEPENDING ON tables by its own count. A port that takes
the items' bytes too (a det port's withCallAreas(byte[]...)) gets each item's bytes, BY REFERENCE, beside its objects
and gives back what it left there: then the item is compared as bytes are -- every field by value and bytes, a FILLER
and any byte no field names as bytes. A port that gives back only its DTOs (a model port) has every named field
compared (one the DTO does not map is absent, never assumed equal); the bytes no field names cannot travel in a DTO,
so they are listed in the report as not compared (`not_compared`), with that reason.

#11193: a case whose items are all text is driven both ways when the port takes areas: every call through the
CobolRef arguments, then every call again on a fresh service (its WORKING-STORAGE starts over, as the COBOL run's did)
with the items' bytes in withCallAreas and blank arguments, so only the bytes can carry the input. What the program
left in the areas is compared with the same COBOL records (the report's AREAS output).
A call's `"area_sizes": [8, 8, 80]` states a caller whose items are shorter than the LINKAGE items (CardDemo's
CSUTLDPY.cpy passes CSUTLDTC 8-byte items for its PIC X(10) ones): its areas are cut to those sizes. The program reads
on into the caller's next bytes, which the COBOL side holds as blanks, so a cut that would drop anything else is refused.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
from pathlib import Path
from typing import Any

import cobol_coverage as cov
import equivalence_binary64
import equivalence_common as common
import equivalence_oracle

from gitgalaxy.core.source_text import decode_bytes

LE = common.CASES / "le"
FAULTS = common.CASES / "faults"
RC_BYTES = 5  # RETURN-CODE as S9(4) SIGN LEADING SEPARATE


class Unsupported(Exception):
    pass


def record_fields(case: dict[str, Any]) -> list[dict[str, Any]]:
    """The layout of one call's record: every USING item, then RETURN-CODE."""
    fields, off = [], 0
    for u in case["using"]:
        fields.append({"name": u["name"], "offset": off, "bytes": u["size"], "pic": f"X({u['size']})",
                       "usage": "DISPLAY"})  # fmt: skip
        off += u["size"]
    fields.append({"name": "RETURN-CODE", "offset": off, "bytes": RC_BYTES, "pic": "S9(4)", "usage": "DISPLAY",
                   "sign_separate": True})  # fmt: skip
    return fields


_DTO_FIELD = re.compile(
    r"//\s*([A-Z0-9-]+):\s*PIC[^\n]*?offset\s+(\d+),\s*(\d+)\s+bytes[^\n]*\n\s*private\s+([\w.<>]+)\s+(\w+);"
)


def dto_items(case: dict[str, Any]) -> bool:
    return any(u.get("record") for u in case["using"])


def item_layout(
    case: dict[str, Any], corpus: Path, u: dict[str, Any], occurrences: bool = False
) -> list[dict[str, Any]]:
    """A group USING item's elementary fields, from its copybook (the harness's own reader, never the translator's).
    #4778 `occurrences`: every occurrence of a table a field of its own, by subscript (common.layout_fields): the
    layout an item a call left is compared by; without it, the fields as a DTO lists them (an argument is built)."""
    rec = u["record"]
    dirs = [common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])]
    fields = common.layout_fields(corpus, rec["copybook"], rec.get("name"), copy_dirs=[*dirs, corpus],
                                  occurrences=occurrences)  # fmt: skip
    end = max((f["offset"] + f["bytes"] for f in fields), default=0)
    if end != u["size"]:
        raise Unsupported(f"{u['name']}: the case says {u['size']} bytes, its layout {end}")
    return fields


def dto_properties(java_root: Path, cls: str) -> dict[str, tuple[str, str]]:
    """{COBOL field: (DTO property, Java type)} of a contract DTO, from its offset comments."""
    hits = list(java_root.rglob(f"dto/contract/{cls}.java"))
    if len(hits) != 1:
        raise Unsupported(f"no generated contract DTO {cls}")
    text = hits[0].read_text(encoding="utf-8")
    if "->" in text.split("class", 1)[-1]:
        raise Unsupported(f"{cls} nests another DTO: not supported by the call harness")
    return {m.group(1): (m.group(5), m.group(4)) for m in _DTO_FIELD.finditer(text)}


def arg_bytes(case: dict[str, Any], corpus: Path, u: dict[str, Any], arg: Any) -> bytes:
    """A USING item's bytes before the call: its text, or -- a group item's argument given as {field: value}, for
    binary or packed fields text cannot spell -- the record built field by field (unnamed fields INITIALIZEd)."""
    enc = common.data_encoding(case)
    if isinstance(arg, dict):
        import equivalence_cics as ec

        if not u.get("record"):
            raise Unsupported(f"{u['name']}: field values for an item with no record layout")
        return ec.encode_record(item_layout(case, corpus, u), arg, b"init", enc)
    return str(arg).ljust(u["size"]).encode(enc)


def _value(v: Any) -> Any:
    """A decoded field as JSON: an exact decimal as its text, storage a NUMERIC test rejects as null."""
    if isinstance(v, str):
        return None if v.startswith(("<invalid", "<undecodable")) else v.rstrip(" ")
    return str(v)


def reclen(case: dict[str, Any]) -> int:
    return sum(u["size"] for u in case["using"]) + RC_BYTES


def _literal(value: str, size: int) -> str:
    if len(value) > size:
        raise Unsupported(f"argument {value!r} is longer than its item ({size})")
    if len(value) > 50 or "\n" in value:
        raise Unsupported("an argument longer than 50 characters (one source line)")
    return "SPACES" if not value.strip() else "'" + value.replace("'", "''") + "'"


def cobol_driver(case: dict[str, Any], corpus: Path | None = None) -> str:
    """EQCALLDR: each call's items set, the CALL, the items and RETURN-CODE written as one record. An argument given
    as field values is set as its bytes, 16 hexadecimal bytes per MOVE into the item's reference modification."""
    items = [f"A{i}" for i in range(len(case["using"]))]
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. EQCALLDR.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
             "FILE-CONTROL.", "    SELECT OUT-F ASSIGN TO OUTFILE ORGANIZATION IS SEQUENTIAL.", "DATA DIVISION.",
             "FILE SECTION.", "FD  OUT-F.", f"01  OUT-R PIC X({reclen(case)}).", "WORKING-STORAGE SECTION.",
             "01  CALL-REC."]  # fmt: skip
    lines += [
        f"    05 {a} PIC X({u['size']})." for a, u in zip(items, case["using"], strict=False)
    ]  # reason: length may differ
    lines += ["    05 RC-OUT PIC S9(4) SIGN LEADING SEPARATE.", "PROCEDURE DIVISION.", "    OPEN OUTPUT OUT-F"]
    for call in case["calls"]:
        args = call["args"]
        if len(args) != len(items):
            raise Unsupported(f"call {call['name']}: {len(args)} arguments for {len(items)} USING items")
        for a, u, v in zip(items, case["using"], args, strict=False):  # reason: length may differ
            if isinstance(v, dict):
                if corpus is None:
                    raise Unsupported("field-value arguments need the corpus")
                b = arg_bytes(case, corpus, u, v)
                lines += [f"    MOVE X'{b[k : k + 16].hex().upper()}' TO {a}({k + 1}:{len(b[k : k + 16])})"
                          for k in range(0, len(b), 16)]  # fmt: skip
                continue
            lines.append(f"    MOVE {_literal(v, u['size'])} TO {a}")
        lines += ["    MOVE 0 TO RETURN-CODE", f"    CALL '{case['program']}' USING {' '.join(items)}",
                  "    MOVE RETURN-CODE TO RC-OUT", "    WRITE OUT-R FROM CALL-REC"]  # fmt: skip
    lines += ["    CLOSE OUT-F", "    MOVE 0 TO RETURN-CODE", "    STOP RUN."]
    return "".join(f"       {x}\n" for x in lines)


def datasets_check(case: dict[str, Any]) -> dict[str, Any]:
    """#5561: the case's datasets, refusing by name what the call harness does not yet do."""
    datasets = case.get("datasets") or {}
    for dd, spec in datasets.items():
        if spec.get("compare"):
            raise Unsupported(
                f"{dd}: a call case's datasets are inputs; comparing one after the calls is not supported"
            )
    return datasets


def stage_inputs(case: dict[str, Any], corpus: Path, dest: Path) -> None:
    """Each dataset's input as fixed-length records in `dest/<DD>.in` (as a batch case stages them)."""
    import equivalence_inputs  # `@generate` inputs, from their record layouts

    if not datasets_check(case):
        return
    enc = common.data_encoding(case)
    generated = equivalence_inputs.generate_inputs(case, corpus)
    for dd, spec in datasets_check(case).items():
        if dd in generated:
            (dest / f"{dd}.in").write_bytes(generated[dd])
        elif "input" in spec:
            (dest / f"{dd}.in").write_bytes(common._fixed(common._input_path(case, corpus, spec["input"]),
                                                          spec["reclen"], enc))  # fmt: skip


FAULT_OPS = ("OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "DELETE", "START")


def file_fault_plan(case: dict[str, Any]) -> list[str]:
    """#11193: the case's `file_faults` [{"dd", "op", "nth", "status"}] as the plan lines both runtimes read
    (`DD OP NTH STATUS`: ggfault.c on the COBOL side, CobolFiles on the Java side). The run is ONE process, so NTH counts
    that operation on that DD across every call before it: a fault belongs on a call placed after the ones that
    already use the file. A DD the case does not declare, an unknown operation or a status that is not two characters
    is refused, so a typo cannot silently plan nothing."""
    lines = []
    for f in case.get("file_faults") or []:
        dd, op, nth, status = f.get("dd"), f.get("op"), f.get("nth"), f.get("status")
        if dd not in (case.get("datasets") or {}):
            raise Unsupported(f"file_faults: {dd!r} is not one of the case's datasets")
        if op not in FAULT_OPS:
            raise Unsupported(f"file_faults: {op!r} is not one of {', '.join(FAULT_OPS)}")
        if not (isinstance(nth, int) and nth >= 1) and nth != "*":
            raise Unsupported(f"file_faults: nth {nth!r} is not a positive count or '*'")
        if not (isinstance(status, str) and len(status) == 2):
            raise Unsupported(f"file_faults: status {status!r} is not a two-character FILE STATUS")
        lines.append(f"{dd} {op} {nth} {status}")
    return lines


def check_faults_fired(case: dict[str, Any], log: Path, side: str) -> None:
    """A planned fault the run never reached is a call that tested nothing: refuse it (ggfault.c's own rule)."""
    want = file_fault_plan(case)
    if not want:
        return
    fired = [x.split() for x in log.read_text(encoding="ascii").splitlines()] if log.is_file() else []
    for ln in want:
        dd, op, nth, status = ln.split()
        if not any(x[:2] == [dd, op] and x[3] == status and (nth == "*" or x[2] == nth) for x in fired):
            raise RuntimeError(
                f"file_faults: `{ln}` never fired on the {side} side (a fault no call reaches tests nothing)"
            )


def cobol_datasets(case: dict[str, Any], src: Path, flags: str) -> tuple[list[str], str]:
    """(script lines that build and run the loaders, the run's DD environment) for the case's datasets."""
    import equivalence  # lazy: equivalence dispatches to this module

    lines, env = [], ""
    for dd, spec in datasets_check(case).items():
        env += f"{dd}=/work/{dd}.idx "
        if spec.get("organization") == "indexed":
            (src / f"LD{dd}.cbl").write_text(
                equivalence.cobol_loader(dd, spec["reclen"], spec["keys"]), encoding="ascii"
            )
            lines.append(f"cobc -x {flags} -o ld{dd} src/LD{dd}.cbl")
            if "input" in spec:
                lines.append(f"INFILE=/work/{dd}.in {dd}=/work/{dd}.idx ./ld{dd}")
        elif "input" in spec:
            lines.append(f"cp /work/{dd}.in /work/{dd}.idx")
    return lines, env


def java_datasets(case: dict[str, Any], text: bool = True) -> dict[str, str]:
    """The Java test's dataset pieces (all empty without datasets, so a no-datasets test is unchanged): the
    context property, the imports, the repository fields, the loads, and the load helper. `text` False: the DTO
    test, which declares TEXT and imports what the helper uses itself."""
    if not datasets_check(case):
        return {"prop": "", "imports": "", "text": "", "fields": "", "loads": "", "members": ""}
    import equivalence_java as ej

    fields, loads, imports, decl = [], [], "", ""
    if not text:
        imports = (
            "import java.nio.charset.Charset;\nimport java.nio.charset.StandardCharsets;\nimport java.nio.file.Files;\n"
        )
        decl = f"    static final Charset TEXT = {common.java_charset(common.data_encoding(case))};\n\n"
    for dd, spec in datasets_check(case).items():
        ent = spec.get("entity")
        if not ent:
            continue
        repo = f"{ent[0].lower()}{ent[1:]}Repository"
        imports += f"import {ej.PKG}.entity.vsam.{ent};\n"
        fields.append(f"    @Autowired {ej.PKG}.repository.vsam.{ent}Repository {repo};")
        if "input" in spec:
            loads.append(f'        load("{dd}", {spec["reclen"]}, {ent}::fromRecord, {repo});')
    members = """
    <E> void load(String dd, int reclen, BiFunction<byte[], Charset, E> fromRecord, JpaRepository<E, ?> repo)
            throws IOException {
        byte[] data = Files.readAllBytes(in.resolve(dd + ".in"));
        List<E> rows = new ArrayList<>();
        for (int i = 0; i + reclen <= data.length; i += reclen) {
            rows.add(fromRecord.apply(java.util.Arrays.copyOfRange(data, i, i + reclen), TEXT));
        }
        repo.saveAll(rows);
    }
"""
    return {"prop": ', "gitgalaxy.datasets.directory=${equivalence.datasets}"', "text": decl,
            "imports": imports + "import java.util.ArrayList;\nimport java.util.List;\n"
                       "import java.util.function.BiFunction;\n"
                       "import org.springframework.data.jpa.repository.JpaRepository;\n",
            "fields": "\n".join(fields) + ("\n" if fields else ""),
            "loads": "\n".join(loads) + ("\n" if loads else ""), "members": members}  # fmt: skip


def stage_java_datasets(case: dict[str, Any], corpus: Path, work: Path, inputs: Path) -> None:
    """#5561: an entity's input is loaded by the test (`inputs/<DD>.in`), a sequential one is a file the program opens."""
    stage_inputs(case, corpus, inputs)
    datasets = work / "datasets"
    datasets.mkdir(parents=True, exist_ok=True)
    for dd, spec in datasets_check(case).items():
        if "input" in spec and not spec.get("entity"):
            shutil.copy(inputs / f"{dd}.in", datasets / dd)


def _lower_hlasm(case: dict[str, Any], corpus: Path, source: str, rel: str | None = None) -> str:
    """#4510: lower a batch CALLable HLASM program (.asm/.hlasm) to fixed-format COBOL via det/hlasm.py."""
    prog = common.program_file(case, corpus, rel)
    if prog.suffix.lower() not in (".asm", ".hlasm", ".s"):
        return source
    from gitgalaxy.tools.cobol_to_java.det import hlasm

    dirs = [prog.parent, *(common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])), corpus]
    try:
        return hlasm.lower_text(source, prog.name, copy_dirs=dirs)
    except hlasm.Refused as e:
        raise Unsupported(f"HLASM lowering refused: {e}") from e


def le_fault_plan(case: dict[str, Any]) -> str:
    """#12394: the case's `le_faults` [{"service": "CEEDAYS", "picture", "msgno"}] as the text both runtimes read
    ("picture in hex:msgno,..."). Only the two feedback codes the CEEDAYS model cannot reach from its inputs may be
    injected (2509 and 2521, era pictures); every other answer must come from the model itself."""
    entries = []
    for f in case.get("le_faults") or []:
        service, picture, msgno = f.get("service"), f.get("picture"), f.get("msgno")
        if service != "CEEDAYS" or msgno not in (2509, 2521):
            raise Unsupported(f"le_faults: only CEEDAYS 2509 / 2521 can be injected, not {service} {msgno}")
        if not (
            isinstance(picture, str) and picture.isascii() and 0 < len(picture) < 32 and picture == picture.rstrip()
        ):
            raise Unsupported(f"le_faults: picture {picture!r} is not 1-31 ASCII characters without trailing blanks")
        entries.append(f"{picture.encode('ascii').hex().upper()}:{msgno}")
    return ",".join(entries)


def check_le_faults_fired(case: dict[str, Any], log: Path, side: str) -> None:
    """A planned feedback no call reaches tests nothing: refuse it, as for file_faults."""
    fired = set(log.read_text(encoding="ascii").split()) if log.is_file() else set()
    for entry in filter(None, le_fault_plan(case).split(",")):
        if entry not in fired:
            raise RuntimeError(f"le_faults: `{entry}` never fired on the {side} side")


def run_cobol(case: dict[str, Any], corpus: Path, work: Path) -> bytes:
    work.mkdir(parents=True, exist_ok=True)
    src = work / "src"
    src.mkdir(exist_ok=True)
    source, staged = common.read_program(case, common.program_file(case, corpus))
    source = _lower_hlasm(case, corpus, source)
    program, option_flags = common.compile_options(case, source)
    try:  # #5867 (C6): EPSMPMT's payment formula, binary64 by the owner's ruling, computed by ggb64.c
        lowered = equivalence_binary64.lower(program)
    except equivalence_binary64.Unsupported as e:
        raise RuntimeError(f"not runnable faithfully: {e}") from e
    plain, program = program, lowered
    (src / "PROGRAM.cbl").write_text(program, encoding=staged)
    sub_files: list[str] = []
    for i, rel in enumerate(case.get("subprograms", [])):
        sub_src, sub_enc = common.read_program(case, common.program_file(case, corpus, rel))
        sub_src = _lower_hlasm(case, corpus, sub_src, rel=rel)
        sub_prog, _ = common.compile_options(case, sub_src)
        sub_name = f"SUB{i}.cbl"
        (src / sub_name).write_text(sub_prog, encoding=sub_enc)
        sub_files.append(f"src/{sub_name}")
    common.stage_copybooks(case, corpus, src)
    common.comp5_layout_guard(src)  # #4751: a 1- or 2-digit COMP-5 is one byte in GnuCOBOL, a halfword on z/OS (C16)
    (src / "EQCALLDR.cbl").write_text(cobol_driver(case, corpus), encoding="ascii")
    stubs = [p for p in [*LE.glob("*.c"), FAULTS / "ggabend.c"] if p.is_file()]
    if program != plain:
        stubs.append(FAULTS / equivalence_binary64.STUB)
    le_cond = common.le_condition_models(plain)  # #11114 (L8): ceecond.c + ggframes.c, only for a source calling them
    stubs += le_cond
    for p in stubs:
        shutil.copy(p, src / p.name)
    flags = " ".join(["-std=ibm -fsign=EBCDIC", *option_flags, cov.TRACE_FLAG, "-I /work/src"])
    stage_inputs(case, corpus, work)
    loaders, dd_env = cobol_datasets(case, src, flags)  # #5561: the subprogram's own files
    plan = file_fault_plan(case)
    if plan:  # #11193: file-status faults, injected in front of libcob as a batch fault run does
        (work / "fault.plan").write_text("".join(x + "\n" for x in plan), encoding="ascii")
        shutil.copy(FAULTS / "ggfault.c", src / "ggfault.c")
        loaders = [*loaders, "gcc -shared -fPIC -O2 -o /work/ggfault.so src/ggfault.c -ldl"]
        dd_env += "GGFAULT_PLAN=/work/fault.plan GGFAULT_LOG=/work/FAULTS LD_PRELOAD=/work/ggfault.so "
    le_plan = le_fault_plan(case)
    if le_plan:
        (work / "LEFAULTS").unlink(missing_ok=True)
        dd_env += f"GGLE_FAULTS={le_plan} GGLE_LOG=/work/LEFAULTS "
    sub_arg = (" " + " ".join(sub_files)) if sub_files else ""
    script = ["set -e", "cd /work",
              f"cobc -x {flags} -o call src/EQCALLDR.cbl src/PROGRAM.cbl{sub_arg} {' '.join('src/' + p.name for p in stubs)}"
              + (f" {common.LE_CONDITION_LIBS}" if le_cond else ""),
              *loaders,
              (f"{cov.trace_env('/work/' + cov.TRACE_NAME)}GG_ABEND=/work/ABEND OUTFILE=/work/CALLS.out {dd_env}./call "
               "> /work/stdout.txt 2>&1")]  # fmt: skip
    (work / "run.sh").write_text("\n".join(script) + "\n", encoding="ascii")
    proc = common.run_cobol_step(work)
    if proc.returncode != 0:
        out = decode_bytes((work / "stdout.txt").read_bytes()) if (work / "stdout.txt").is_file() else ""
        stopped = common.bound_violation(out)
        if stopped:  # #4449 (X8): a call that drives a subscript / reference modification past its item has no oracle
            raise RuntimeError(f"the run drives an item past its bounds ({stopped}) -- not runnable faithfully (X8)")
        raise RuntimeError(f"COBOL side failed:\n{proc.stdout}\n{proc.stderr}\n{out}")
    check_faults_fired(case, work / "FAULTS", "COBOL")
    check_le_faults_fired(case, work / "LEFAULTS", "COBOL")
    return (work / "CALLS.out").read_bytes()


def java_test(case: dict[str, Any], svc_text: str = "") -> str:
    """The generated JUnit run: each call through the service's handleCall, its record written as the COBOL's.
    #11612: given the service text, each call runs under the OPPOSITE of the profile the program swaps in; a port
    that does not give it back writes LEAK! where the record's RETURN-CODE goes."""
    import equivalence_cics as ec
    import equivalence_java as ej

    before, after = ec.jvm_profile_probe(svc_text, ej.PKG)
    code = 'String.format(Locale.ROOT, "%s%04d", rc < 0 ? "-" : "+", Math.abs(rc) % 10000)'
    if before:
        code = f'(profLeak ? "LEAK!" : {code})'

    svc = ej._service_class(case["program"])
    var = svc[0].lower() + svc[1:]
    refs = ", ".join(f"a{i}" for i in range(len(case["using"])))
    sets = "\n".join(f"            CobolRef<String> a{i} = CobolRef.of(pad(c.get({i}).asText(), {u['size']}));"
                     for i, u in enumerate(case["using"]))  # fmt: skip
    rec = " + ".join(f"pad(a{i}.get(), {u['size']})" for i, u in enumerate(case["using"]))
    ds = java_datasets(case)
    area_field, area_pass = "", ""
    if drives_areas(case, svc_text):
        n = len(case["using"])
        blanks = ", ".join('CobolRef.of("")' for _ in range(n))
        area_field = "    @Autowired org.springframework.beans.factory.config.AutowireCapableBeanFactory beans;\n"
        area_pass = f"""        {ej.PKG}.service.{svc} fresh = beans.createBean({ej.PKG}.service.{svc}.class);
        try (OutputStream o = Files.newOutputStream(out.resolve("AREAS.out"))) {{
            for (JsonNode c : new ObjectMapper().readTree(in.resolve("areas.json").toFile())) {{
                byte[][] areas = new byte[{n}][];
                for (int k = 0; k < areas.length; k++) {{
                    areas[k] = java.util.HexFormat.of().parseHex(c.get(k).asText());
                }}
                int[] sizes = {{{", ".join(str(u["size"]) for u in case["using"])}}};
                fresh.withCallAreas(areas);
{before}                int rc = fresh.handleCall({blanks});
{after}                for (int k = 0; k < areas.length; k++) {{
                    o.write(areas[k]);
                    o.write(" ".repeat(sizes[k] - areas[k].length).getBytes(TEXT));  // the caller's bytes past its item
                }}
                o.write(({code}).getBytes(TEXT));
            }}
        }}
"""
    return f"""package {ej.PKG};

import {ej.PKG}.call.CobolRef;
{ds["imports"]}import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Locale;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.annotation.DirtiesContext;

/** #4023 follow-up: the CALLs of {case["program"]} ({case["name"]}) -- generated by tests/tools/equivalence_call.py. */
@SpringBootTest(properties = {{{ej.SPRING_TEST_PROPERTIES}, "gitgalaxy.clock={ej._clock(case)}"{ds["prop"]}}})
@DirtiesContext  // --one-jvm: a session JVM runs this class again, each on a context of its own
class EquivalenceRunTest {{

    static final Charset TEXT = {common.java_charset(common.data_encoding(case))};
    final Path in = Path.of(System.getProperty("equivalence.in"));
    final Path out = Path.of(System.getProperty("equivalence.out"));

    @Autowired {ej.PKG}.service.{svc} {var};
{area_field}{ds["fields"]}
    @Test
    void run() throws IOException {{
{ds["loads"]}        try (OutputStream o = Files.newOutputStream(out.resolve("CALLS.out"))) {{
            for (JsonNode c : new ObjectMapper().readTree(in.resolve("calls.json").toFile())) {{
{sets}
{before}                int rc = {var}.handleCall({refs});
{after}                o.write(({rec} + {code})
                        .getBytes(TEXT));
            }}
        }}
{area_pass}    }}

    static String pad(Object v, int n) {{
        String s = v == null ? "" : v.toString();
        return s.length() >= n ? s.substring(0, n) : s + " ".repeat(n - s.length());
    }}
{ds["members"]}}}
"""


def run_java(case: dict[str, Any], corpus: Path, work: Path, port: bool, port_dir: Path | None,
             one_jvm: bool = False) -> bytes:  # fmt: skip
    import equivalence_java as ej

    if dto_items(case):
        return run_java_dto(case, corpus, work, port, port_dir, one_jvm)
    project = ej.prepare_project(case, corpus, work, java_test(case), port, port_dir)
    svc = next((project / "src/main/java").rglob(f"{ej._service_class(case['program'])}.java"), None)
    if svc is None or "handleCall(CobolRef<String>" not in svc.read_text(encoding="utf-8"):
        raise Unsupported(f"{case['program']}'s service has no handleCall(CobolRef<String>, ...) to drive")
    test = next(project.rglob("EquivalenceRunTest.java"))
    svc_text = svc.read_text(encoding="utf-8")
    test.write_text(java_test(case, svc_text), encoding="utf-8")
    inputs = work / "in"
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / "calls.json").write_text(json.dumps([c["args"] for c in case["calls"]]), encoding="utf-8")
    areas = drives_areas(case, svc_text)
    (work / "AREAS.out").unlink(missing_ok=True)
    if areas:
        (inputs / "areas.json").write_text(
            json.dumps([[a.hex().upper() for a in caller_areas(case, corpus, call)] for call in case["calls"]]),
            encoding="utf-8")  # fmt: skip
    stage_java_datasets(case, corpus, work, inputs)
    out = _run_calls(ej, case, project, work, inputs, one_jvm)
    if areas:  # empty when the run wrote none: every record then reads as missing, never as not driven
        left = out / "AREAS.out"
        (work / "AREAS.out").write_bytes(left.read_bytes() if left.is_file() else b"")
    return (out / "CALLS.out").read_bytes() if (out / "CALLS.out").is_file() else b""


def sessions_for(case: dict[str, Any], project: Path, one_jvm: bool) -> Any:
    """#4047: the proof's session-JVM holder (equivalence_java._Sessions) when `one_jvm` asks for it and the case can
    have one (a Db2 / IMS case keeps a JVM per run); else None. The CICS runner uses it too."""
    import equivalence_java as ej

    if not one_jvm or case.get("db2") or case.get("ims"):
        return None
    return ej._Sessions(project, ej.environment("default"))


def _run_calls(ej: Any, case: dict[str, Any], project: Path, work: Path, inputs: Path, one_jvm: bool) -> Path:
    """The one run of the calls (#4047: in a session JVM under --one-jvm, when the project can run directly)."""
    sessions = sessions_for(case, project, one_jvm)
    props = ej.data_charset_arg(case)
    plan = file_fault_plan(case)
    if plan:  # #11193: the plan CobolFiles reads (`gitgalaxy.faults.plan`): the lines the COBOL side's ggfault.c reads
        (work / "fault.plan").write_text("".join(x + "\n" for x in plan), encoding="ascii")
        (work / "FAULTS").unlink(missing_ok=True)
        props = (
            f"{props} -Dgitgalaxy.faults.plan={work / 'fault.plan'} -Dgitgalaxy.faults.log={work / 'FAULTS'}".strip()
        )
    le_plan = le_fault_plan(case)
    if le_plan:
        (work / "LEFAULTS").unlink(missing_ok=True)
        props = f"{props} -Dgitgalaxy.le.faults={le_plan} -Dgitgalaxy.le.log={work / 'LEFAULTS'}".strip()
    try:
        out = ej.run_maven(project, work, inputs, props=props,
                           session=sessions.get() if sessions else None)  # fmt: skip
    finally:
        if sessions:
            sessions.close()
    check_faults_fired(case, work / "FAULTS", "Java")
    check_le_faults_fired(case, work / "LEFAULTS", "Java")
    return out


def handle_call_types(svc_text: str) -> list[str]:
    m = re.search(r"public int handleCall\(([^)]*)\)", svc_text)
    return [p.strip().rsplit(" ", 1)[0] for p in m.group(1).split(",") if p.strip()] if m else []


def dto_args(case: dict[str, Any], corpus: Path, java_root: Path, types: list[str]) -> list[list[Any]]:
    """Each call's arguments as the Java side receives them: a text item's text; a group item's DTO, as JSON."""
    enc = common.data_encoding(case)
    calls = []
    for call in case["calls"]:
        row: list[Any] = []
        for u, arg, typ in zip(case["using"], call["args"], types, strict=False):  # reason: length may differ
            if not u.get("record"):
                row.append(arg)
                continue
            raw = arg_bytes(case, corpus, u, arg)
            props = dto_properties(java_root, typ)
            obj = {}
            # #11664: a via:"dto" argument given as fields sets only the properties it names, so the port's in_ path
            # meets a null one; the COBOL side's item holds that field INITIALIZEd (arg_bytes).
            stated = arg if call.get("via") == "dto" and isinstance(arg, dict) else None
            for f in item_layout(case, corpus, u):
                if f["name"] in props and (stated is None or f["name"] in stated):
                    v = common.decode_field(raw[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"],
                                            common.sign_page(enc), f.get("sign_separate", False), enc)  # fmt: skip
                    obj[props[f["name"]][0]] = _value(v)
            row.append(obj)
        calls.append(row)
    return calls


def run_java_dto(case: dict[str, Any], corpus: Path, work: Path, port: bool, port_dir: Path | None,
                 one_jvm: bool = False) -> bytes:  # fmt: skip
    """A case with a group USING item: the Java side's CALLS.json (each call's items and RETURN-CODE)."""
    import equivalence_java as ej

    # the service's signature names the DTO types, so the project is generated first, then the test written to it
    project = ej.prepare_project(case, corpus, work, java_test_dto(case, []), port, port_dir)
    java_root = project / "src/main/java"
    svc = next(java_root.rglob(f"{ej._service_class(case['program'])}.java"), None)
    types = handle_call_types(svc.read_text(encoding="utf-8")) if svc else []
    if len(types) != len(case["using"]):
        raise Unsupported(f"{case['program']}'s service has no handleCall taking its {len(case['using'])} items")
    for u, t in zip(case["using"], types, strict=False):  # reason: length may differ
        if bool(u.get("record")) == (t == "CobolRef<String>"):
            raise Unsupported(f"{u['name']}: the case and handleCall's {t} disagree on a text vs a group item")
    test = next(project.rglob("EquivalenceRunTest.java"))
    inputs = work / "in"
    inputs.mkdir(parents=True, exist_ok=True)
    (inputs / "calls.json").write_text(json.dumps(dto_args(case, corpus, java_root, types)), encoding="utf-8")
    svc_text = svc.read_text(encoding="utf-8") if svc else ""
    test.write_text(java_test_dto(case, types, svc_text=svc_text), encoding="utf-8")
    if takes_areas(svc_text):
        test.write_text(java_test_dto(case, types, areas=True, svc_text=svc_text), encoding="utf-8")
        # #4778: each call's items as the very bytes the COBOL side's CALL passed (EQCALLDR's MOVEs)
        (inputs / "areas.json").write_text(json.dumps([None if call.get("via") == "dto" else
                                                       [arg_bytes(case, corpus, u, a).hex().upper()
                                                        for u, a in zip(case["using"], call["args"], strict=False)]  # reason: length may differ
                                                       for call in case["calls"]]), encoding="utf-8")  # fmt: skip
    stage_java_datasets(case, corpus, work, inputs)
    (work / "java_root.txt").write_text(str(java_root), encoding="utf-8")
    (work / "handle_call_types.json").write_text(json.dumps(types), encoding="utf-8")
    out = _run_calls(ej, case, project, work, inputs, one_jvm)
    return (out / "CALLS.json").read_bytes() if (out / "CALLS.json").is_file() else b""


def takes_areas(svc_text: str) -> bool:
    """#4778: whether the port takes its USING items' bytes too (a det port's withCallAreas(byte[]... areas))."""
    return re.search(r"public void withCallAreas\(byte\[\]\.\.\. \w+\)", svc_text) is not None


def drives_areas(case: dict[str, Any], svc_text: str) -> bool:
    """#11193: whether an all-text case's calls are made a second time through the port's byte areas. Not for a case
    with datasets: the second pass would run over the files the first one left."""
    return takes_areas(svc_text) and not dto_items(case) and not case.get("datasets")


def caller_areas(case: dict[str, Any], corpus: Path, call: dict[str, Any]) -> list[bytes]:
    """#11193: the call's items as its caller's areas, each cut to the call's `area_sizes` when it states them."""
    whole = [arg_bytes(case, corpus, u, a) for u, a in zip(case["using"], call["args"], strict=True)]
    sizes = call.get("area_sizes")
    if sizes is None:
        return whole
    if len(sizes) != len(whole) or not all(
        type(n) is int and 0 < n <= len(b) for n, b in zip(sizes, whole, strict=True)
    ):
        raise Unsupported(f"call {call['name']}: area_sizes {sizes} are not one size from 1 to each item's")
    blank = " ".encode(common.data_encoding(case))
    if any(b[n:].strip(blank) for n, b in zip(sizes, whole, strict=True)):
        raise Unsupported(f"call {call['name']}: area_sizes {sizes} cut bytes that are not blank")
    return [b[:n] for n, b in zip(sizes, whole, strict=True)]


def java_test_dto(case: dict[str, Any], types: list[str], areas: bool = False, svc_text: str = "") -> str:
    """The generated JUnit run for group items: each call's items built (a DTO from its JSON), handleCall, and the
    items as the call left them written as JSON with the RETURN-CODE. #4778 `areas`: the port takes the items' bytes
    too (withCallAreas): each call's (in/areas.json) passed before handleCall, and what it left in them written
    beside the items (base64). #11193: a call whose `via` is "dto" is made without them (its areas.json entry is
    null), so the port's DTO path (in_ / fill_) runs and is compared by the DTO's fields. #11193 / #11612: given the
    service text, each call runs under the OPPOSITE of the profile the program swaps in and must give it back."""
    import equivalence_cics as ec
    import equivalence_java as ej

    svc = ej._service_class(case["program"])
    var = svc[0].lower() + svc[1:]
    sets, refs, outs = [], [], []
    for i, t in enumerate(types):
        if t == "CobolRef<String>":
            sets.append(f"            CobolRef<String> a{i} = CobolRef.of(c.get({i}).asText());")
            outs.append(f"            items.add(a{i}.get());")
        else:
            sets.append(f"            {t} a{i} = mapper.treeToValue(c.get({i}), {t}.class);")
            outs.append(f"            items.add(mapper.valueToTree(a{i}));")
        refs.append(f"a{i}")
    give = (
        "            byte[][] areas = null;\n"
        "            if (!ab.get(n).isNull()) {\n"
        "                areas = new byte[ab.get(n).size()][];\n"
        "                for (int k = 0; k < areas.length; k++) {\n"
        "                    areas[k] = java.util.HexFormat.of().parseHex(ab.get(n).get(k).asText());\n"
        "                }\n"
        f"                {var}.withCallAreas(areas);\n"
        "            }\n"
        if areas
        else ""
    )
    left = (
        "            java.util.List<String> left = null;\n"
        "            if (areas != null) {\n"
        "                left = new java.util.ArrayList<>();\n"
        "                for (byte[] a : areas) {\n"
        "                    left.add(java.util.Base64.getEncoder().encodeToString(a));\n"
        "                }\n"
        "            }\n"
        if areas
        else ""
    )
    jvm_before, jvm_after = ec.jvm_profile_probe(svc_text, ej.PKG)
    body = (
        "\n".join(sets)
        + f"\n{give}{jvm_before}            int rc = {var}.handleCall({', '.join(refs)});\n{jvm_after}"
        + "            java.util.List<Object> items = new java.util.ArrayList<>();\n"
        + "\n".join(outs)
        + ("\n" + left.rstrip("\n") if areas else "")
        if types
        else ""
    )
    read_areas = '        JsonNode ab = mapper.readTree(in.resolve("areas.json").toFile());\n' if areas else ""
    put_areas = '            rec.put("areas", left);\n' if areas else ""
    put_jvm = '            rec.put("jvm_restored", !profLeak);\n' if jvm_before else ""
    cobolref = f"import {ej.PKG}.call.CobolRef;\n" if "CobolRef<String>" in types else ""
    ds = java_datasets(case, text=False)
    return (
        f"""package {ej.PKG};

{cobolref}import {ej.PKG}.dto.contract.*;
{ds["imports"]}import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.annotation.DirtiesContext;

/** The CALLs of {case["program"]} ({case["name"]}), group USING items as DTOs -- generated by tests/tools/equivalence_call.py. */
@SpringBootTest(properties = {{{ej.SPRING_TEST_PROPERTIES}, "gitgalaxy.clock={ej._clock(case)}"{ds["prop"]}}})
@DirtiesContext  // --one-jvm: a session JVM runs this class again, each on a context of its own
class EquivalenceRunTest {{

{ds["text"]}    final Path in = Path.of(System.getProperty("equivalence.in"));
    final Path out = Path.of(System.getProperty("equivalence.out"));
    final ObjectMapper mapper = new ObjectMapper();

    @Autowired {ej.PKG}.service.{svc} {var};
{ds["fields"]}
    @Test
    void run() throws IOException {{
{ds["loads"]}        java.util.List<Map<String, Object>> records = new java.util.ArrayList<>();
{read_areas}        int n = -1;
        for (JsonNode c : mapper.readTree(in.resolve("calls.json").toFile())) {{
            n++;
{body}
            Map<String, Object> rec = new LinkedHashMap<>();
            rec.put("items", items);
{put_areas}{put_jvm}            rec.put("rc", rc);
            records.add(rec);
        }}
        mapper.writeValue(out.resolve("CALLS.json").toFile(), records);
    }}
{ds["members"]}}}
"""
        if types
        else f"""package {ej.PKG};

/** placeholder: replaced once the service's handleCall types are known (equivalence_call.run_java_dto). */
class EquivalenceRunTest {{
}}
"""
    )


def compare_dto(case: dict[str, Any], corpus: Path, cobol: bytes, java_json: bytes, java_root: Path,
                types: list[str]) -> dict[str, Any]:  # fmt: skip
    """Per call, per item: a text item's text, a group item whole (#4778: compare_item), then RETURN-CODE."""
    from decimal import Decimal

    import equivalence_cics as ec

    enc = common.data_encoding(case)
    zos5 = "comp5_byte_order" in common.declared_differences(case)  # #7646
    n = reclen(case)
    try:
        java = json.loads(java_json.decode("utf-8"), parse_float=Decimal) if java_json else []
    except ValueError:
        java = []
    diffs, equal, not_compared = [], 0, {}
    for i in range(len(case["calls"])):
        rec = cobol[i * n : (i + 1) * n]
        if i >= len(java):
            diffs.append({"record": i + 1, "missing": "java"})
            continue
        jrec, fields, off = java[i], [], 0
        areas = jrec.get("areas")
        for k, u in enumerate(case["using"]):
            item = rec[off : off + u["size"]]
            jv = jrec["items"][k] if k < len(jrec.get("items", [])) else None
            if not u.get("record"):
                cv = item.decode(enc, errors="strict") if item else ""
                if not ec._same(cv, jv):
                    fields.append({"field": u["name"], "cobol": cv.rstrip(), "java": str(jv or "").rstrip()})
            else:
                area = base64.b64decode(areas[k]) if areas is not None and k < len(areas) else None
                bad, skipped = compare_item(case, corpus, u, item, jv, area, dto_properties(java_root, types[k]), enc,
                                            zos5, dto_call=case["calls"][i].get("via") == "dto")  # fmt: skip
                fields += bad
                for name in skipped:
                    not_compared.setdefault(f"{u['name']}.{name}", UNNAMED_IN_A_DTO)
            off += u["size"]
        if jrec.get("jvm_restored") is False:  # #11193: the port handed back a JVM-wide setting it had changed
            fields.append({"field": "TRUNC/NUMPROC", "cobol": "restored", "java": "not restored"})
        crc = int(rec[off : off + RC_BYTES].decode("ascii")) if rec[off : off + RC_BYTES].strip() else 0
        if crc != jrec.get("rc"):
            fields.append({"field": "RETURN-CODE", "cobol": crc, "java": jrec.get("rc")})
        if fields:
            diffs.append({"record": i + 1, "fields": fields})
        else:
            equal += 1
    out: dict[str, Any] = {"records": len(case["calls"]), "equal": equal, "diffs": diffs}
    if not_compared:
        out["not_compared"] = not_compared
    return out


UNNAMED_IN_A_DTO = ("bytes no field names: the port gave back only its DTO, which has no property for them (a port "
                    "that takes the items' bytes, withCallAreas, has them compared)")  # fmt: skip


def _unnamed(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """#4778: a FILLER as bytes of its own, named by where it lies (FILLER@20): several share no name, and the
    caller's storage holds whatever the program left there as surely as in a named field."""
    return [dict(f, name=f"FILLER@{f['offset']}", pic=f"X({f['bytes']})", usage="DISPLAY", sign_separate=False)
            if f["name"] == "FILLER" else f for f in fields]  # fmt: skip


def compare_item(case: dict[str, Any], corpus: Path, u: dict[str, Any], item: bytes, dto: Any, area: bytes | None,
                 props: dict[str, tuple[str, str]], enc: str,
                 oracle_comp5_reversed: bool = False, dto_call: bool = False) -> tuple[list[dict[str, Any]], list[str]]:  # fmt: skip
    """#4778: one group USING item as a call left it, whole -- (differences, the unnamed bytes not compared).

    `area`, the bytes the port left in the item (withCallAreas): every field of the layout, every occurrence by its
    subscripts, by value and then by bytes (common.diff_records: a C vs F sign is a difference), each FILLER as bytes,
    and the bytes no field covers. Without it, the DTO: every named field of the layout, every occurrence active by
    the COBOL side's own OCCURS DEPENDING ON counts, against the DTO's property for it -- a table's fields are its
    first occurrence's (the DTO lists them once); a field the DTO does not map is absent, compared as such.

    #7646 `oracle_comp5_reversed` (the case declares comp5_byte_order): the oracle's COMP-5 fields are read as z/OS
    holds them (reversed) on both paths: against the port's bytes, and before the DTO path decodes (and reads ODO counts).
    #11664 `dto_call` (a via:"dto" call, the DTO being all the caller gets back): a property left null is no value,
    not the zero or blank the field holds, and LOW-VALUES at the end of a text are not blanks."""
    import equivalence_cics as ec

    layout = item_layout(case, corpus, u, occurrences=True)
    if area is not None:
        d = common.diff_records(item, area, u["size"], _unnamed(layout), case.get("code_page", "cp037"), enc,
                                oracle_comp5_reversed=oracle_comp5_reversed)  # fmt: skip
        bad = [dict(fd, field=f"{u['name']}.{fd['field']}") for x in d["diffs"] for fd in x.get("fields", [])]
        bad += [
            {"field": u["name"], "cobol": "(the item)", "java": "(no bytes)"} for x in d["diffs"] if x.get("missing")
        ]
        return bad, []
    if oracle_comp5_reversed:
        item = common.comp5_zos_record(item, layout)
    first = {f["base"]: f["name"] for f in layout if f.get("subscripts") and all(k == 1 for k in f["subscripts"])}
    by_name = {first.get(cobol, cobol): prop for cobol, (prop, _t) in props.items()}
    bad, skipped = [], []
    for f in common.active_fields(item, layout, enc):
        if f["name"] == "FILLER":
            skipped.append(f"FILLER@{f['offset']}")
            continue
        cv = _value(common.decode_field(item[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"],
                                        common.sign_page(enc), f.get("sign_separate", False), enc))  # fmt: skip
        jval = (dto or {}).get(by_name[f["name"]]) if f["name"] in by_name else None
        same = ec._same_commarea if dto_call else ec._same
        unset = dto_call and f["name"] in by_name and cv is not None and jval is None
        if unset or (cv is None and jval is not None) or not same(cv, jval):
            bad.append({"field": f"{u['name']}.{f['name']}", "cobol": cv, "java": jval})
    return bad, skipped  # (item_layout refuses a layout that does not fill the item: no byte lies outside it)


def feedback_md(case: dict[str, Any], diff: dict[str, Any]) -> str:
    """Per call that differs: the call, its arguments, and every item that came back different."""
    out = []
    for x in diff["diffs"][:12]:
        call = case["calls"][x["record"] - 1] if x["record"] <= len(case["calls"]) else {"name": "?", "args": []}
        out += [f"### CALL {call['name']} with {json.dumps(call['args'])}", ""]
        if x.get("missing"):
            out.append(f"- no record on the {'COBOL' if x['missing'] == 'cobol' else 'Java'} side")
        for fd in x.get("fields", []):
            out.append(f"- {fd['field']}: COBOL `{fd['cobol']}`, Java `{fd['java']}`")
        out.append("")
    return "\n".join(out).strip()


def run_case(case: dict[str, Any], corpus: Path, work: Path, port: bool = True, port_dir: Path | None = None,
             cobol_only: bool = False, one_jvm: bool = False) -> int:  # fmt: skip
    cobol = run_cobol(case, corpus, work / "cobol")
    n = reclen(case)
    if cobol_only:
        for i, call in enumerate(case["calls"]):
            print(f"{call['name']}: {cobol[i * n : (i + 1) * n].decode('latin-1')!r}")
        return 0
    try:
        java = run_java(case, corpus, work / "java", port, port_dir, one_jvm)
    except RuntimeError as e:
        common.write_java_failure(case, work, str(e))
        return 1
    if dto_items(case):
        jw = work / "java"
        diff = compare_dto(case, corpus, cobol, java, Path((jw / "java_root.txt").read_text(encoding="utf-8")),
                           json.loads((jw / "handle_call_types.json").read_text(encoding="utf-8")))  # fmt: skip
    else:
        diff = common.diff_records(cobol, java, n, record_fields(case), case.get("code_page", "cp037"),
                                   common.data_encoding(case))  # fmt: skip
    outputs = {"CALLS": diff}
    if (work / "java" / "AREAS.out").is_file():  # #11193: the same calls through the port's byte areas
        outputs["AREAS"] = common.diff_records(cobol, (work / "java" / "AREAS.out").read_bytes(), n,
                                               record_fields(case), case.get("code_page", "cp037"),
                                               common.data_encoding(case))  # fmt: skip
    ok = all(d["equal"] == d["records"] == len(case["calls"]) and not d["diffs"] for d in outputs.values())
    prog_path = common.program_file(case, corpus)
    source, staged = common.read_program(case, prog_path)
    source = _lower_hlasm(case, corpus, source)
    program, _flags = common.compile_options(case, source)
    coverage = cov.write_run_coverage(work / "coverage.json", source=prog_path, original=source,
                                      compiled=program, traces=[work / "cobol" / cov.TRACE_NAME],
                                      compiled_name="PROGRAM.cbl", copybooks=corpus, encoding=staged)  # fmt: skip
    report = {"case": case["name"], "program": case["program"], "kind": "call", "proven": ok,
              **({"not_compared": diff["not_compared"]} if diff.get("not_compared") else {}),  # #4778
              "outputs": outputs, "coverage": coverage,
              "oracle": equivalence_oracle.for_case(case),  # #4309
              "feedback": "" if ok else "\n".join(feedback_md(case, d) for d in outputs.values() if d["diffs"])}  # fmt: skip
    (work / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    for name, d in outputs.items():
        print(f"{case['program']} {name}: {d['equal']}/{d['records']} calls equal")
        for x in d["diffs"][:10]:
            print(f"   call {x['record']}: {x.get('fields', [])[:3] or x.get('missing')}")
    if coverage:
        print(f"{case['program']} COBOL coverage: {cov.headline(coverage, len(case['calls']), ok, 'call')}")
    print(f"report: {work / 'report.json'}")
    return 0 if ok else 1
