"""#5274: the file-control family of the det CICS translator, split out of det/cics.py -- READ / READNEXT / READPREV /
STARTBR / RESETBR / ENDBR / WRITE / REWRITE / DELETE / UNLOCK onto CicsTask's files, including the RBA browse (#4213),
KEYLENGTH / GENERIC (#4411, #4270), the update TOKEN (#5078) and the generic delete (#4771). `Cics` inherits these
methods; its command dispatch and `command_key` stay the registry. The translator's shared helpers come from
det/cics_common.py (#7153): importing them back from det/cics.py closed an import cycle."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from gitgalaxy.tools.cobol_to_java.det.cics_common import (
    CicsError,
    KeylengthInvreq,
    Untranslatable,
    _arg,
    _msg,
    _requires,
    jstr,
)

if TYPE_CHECKING:
    from gitgalaxy.tools.cobol_to_java.det import expr as E


_TEMPLATE_WILD = r"@[^@.\s]+@|#+"


def has_template(names: Any) -> bool:
    """#4771: a stored CICS file named by a template (the CSD's `ZC@ID@FILE`, galaxy_ir's template join)."""
    return any("@" in n or "#" in n for n in names)


def file_key_call(names: Any, expr: str) -> str:
    """The Java expression a run-time file name is switched on: `fileKey(expr)` when a stored file is a template, else
    the name itself (a program with none keeps its text)."""
    return f"fileKey({expr})" if has_template(names) else expr


def instance_accessors(java_root: Any, entity: str) -> tuple[str, str] | None:
    """#7965 slice 3b (X22): how a generated template entity carries its instance, as `(get, set)` Java templates over a
    row variable `{r}` (set takes `{i}` too): the entity's own `vsamInstance` column (@IdClass, ESDS / RRDS), or the
    instance in its `@EmbeddedId` key. None when the shape is not one of those (or no project is known): the caller keeps
    the one shared store and its `claimInstance` Hole."""
    if java_root is None:
        return None
    path = next(java_root.rglob(f"entity/vsam/{entity}.java"), None)
    if path is None:
        return None
    text = path.read_text(encoding="utf-8")
    if "private String vsamInstance" in text:
        return "{r}.getVsamInstance()", "{r}.setVsamInstance({i})"
    m = re.search(r"@EmbeddedId[^\S\n]*+\n(?:\s*+@[^\n]*+\n)*\s*+private\s++([\w.]+)\s++id;", text)
    if m is None:
        return None
    key = next(java_root.rglob(f"entity/vsam/{m.group(1)}.java"), None)
    if key is None or "private String vsamInstance" not in key.read_text(encoding="utf-8"):
        return None
    return "{r}.getId().getVsamInstance()", "{r}.getId().setVsamInstance({i})"


class StoreMap(dict):
    """`Cics.stores` (CICS file -> Java Store expression). `unscoped`: a template store whose entity names no instance
    accessor (#7965 slice 3b), so the template keeps one shared store and its `claimInstance` Hole."""

    unscoped = False


def file_key_method(names: Any) -> list[str]:
    """#4771: `fileKey(n)`, which maps a run-time file name (ZC01FILE) onto the template store that names it
    (ZC@ID@FILE): a name that is a store's own key stays, else the one template its characters fit. One shared store
    stands behind every instance (register X22 assumption). A name outside the region's own file names never gets here:
    CicsTask answers it FILENOTFOUND (12, RESP2 1, #7960), as the COBOL stub does from files.cfg."""
    import re

    tpl = sorted(n for n in names if "@" in n or "#" in n)
    if not tpl:
        return []
    out = [
        "    private static String fileKey(String n) {",
        "        if (n == null) return n;",
        "        String t = n.stripTrailing();",
    ]
    for n in tpl:
        rx = "".join(".+" if m else re.escape(c) for c, m in _split(n))
        out.append(f"        if (t.matches({jstr(rx)})) return {jstr(n)};")
    out += ["        return n;", "    }", ""]
    if isinstance(names, StoreMap) and not names.unscoped:
        # #7965 slice 3b: every template store keeps one Store per instance (its rows told apart by instance), so there
        # is nothing to claim: the call in store() stays and does nothing
        return [*out, "    private void claimInstance(String name) { }", ""]
    # #7487: one generated table stands behind every instance of a template, so a task that reaches two defined
    # instances (ZC01FILE then ZC02FILE), or a task that reaches one while the region defines several, cannot keep their records apart: a Hole by name, never one instance's
    # command reaching the other's records. (An undefined name never gets here: FILENOTFOUND, #7960.)
    # #7487 slice 5: the region's file set. CicsTask keeps it private, and its text is shared by every port, so a port that
    # needs it reads the root task's field here (only template ports change). Fail closed if the field is gone.
    out += [
        '    @SuppressWarnings("unchecked")',
        "    private static java.util.Set<String> regionFiles(CicsTask t) {",
        "        try {",
        '            java.lang.reflect.Field up = CicsTask.class.getDeclaredField("parent");',
        '            java.lang.reflect.Field set = CicsTask.class.getDeclaredField("regionFiles");',
        "            up.setAccessible(true);",
        "            set.setAccessible(true);",
        "            CicsTask r = t;",
        "            while (up.get(r) != null) r = (CicsTask) up.get(r);",
        "            return (java.util.Set<String>) set.get(r);",
        "        } catch (ReflectiveOperationException e) {",
        '            throw new Hole("CICS file region set unreadable: " + e);',
        "        }",
        "    }",
        "",
    ]
    out += [
        "    private final java.util.Map<Object, java.util.Map<String, String>> instances = new java.util.WeakHashMap<>();",
        "",
        "    private void claimInstance(String name) {",
        "        String t = name.stripTrailing();",
        "        String k = fileKey(t);",
        "        if (k.equals(t)) return;",
        "        java.util.Set<String> defined = regionFiles(task);",
        "        if (defined != null) {",
        "            java.util.List<String> same = new java.util.ArrayList<>();",
        "            for (String d : defined) {",
        "                if (!fileKey(d).equals(d) && fileKey(d).equals(k)) same.add(d);",
        "            }",
        "            java.util.Collections.sort(same);",
        "            if (same.size() > 1) {",
        '                throw new Hole("CICS file " + t + ": the region also defines " + same + ", which share the one "',
        '                    + "generated store of " + k + " (per-instance data not modelled)");',
        "            }",
        "        }",
        "        String first = instances.computeIfAbsent(task, x -> new java.util.HashMap<>()).putIfAbsent(k, t);",
        "        if (first != null && !first.equals(t)) {",
        '            throw new Hole("CICS file " + t + ": the task also reached " + first + ", which shares the one "',
        '                + "generated store of " + k + " (per-instance data not modelled)");',
        "        }",
        "    }",
        "",
    ]
    return out


def _split(name: str) -> Iterator[tuple[str, bool]]:
    import re

    pos = 0
    for m in re.finditer(_TEMPLATE_WILD, name):
        for c in name[pos : m.start()]:
            yield c, False
        yield "", True
        pos = m.end()
    for c in name[pos:]:
        yield c, False


# #7956: whether a program's tokenless file WRITE / DELETE (and its plain READ INTO) are recorded as SPEC 6.2 events. Off: the
# equivalence estates (CBSA, GenApp, zECS) compare event logs the Java side must not extend (67 ports DIFFER with it on),
# so only the cics-crucible port builders turn it on, through `record_file_updates()` around their translate call.
RECORD_FILE_UPDATES = False


@contextlib.contextmanager
def record_file_updates() -> Iterator[None]:
    """Translate, inside this block, with the file WRITE / DELETE events on (a save / restore, never process-wide)."""
    global RECORD_FILE_UPDATES
    saved, RECORD_FILE_UPDATES = RECORD_FILE_UPDATES, True
    try:
        yield
    finally:
        RECORD_FILE_UPDATES = saved


# #10822: the typed kinds RIDFLD may be when READNEXT / READPREV write it (the key or address found). They are raw
# bytes: every pattern is a binary number, not every one a DISPLAY number.
KEY_KINDS = ("X", "BIN")


class FileControlCommands:
    """The file-control commands of `Cics` (det/cics.py), which defines the members declared below."""

    if TYPE_CHECKING:

        def __getattr__(self, name: str) -> Any:
            """The members `Cics` defines, for the type checker."""

        g: Any
        gp: Any
        region: str

        def ref(self, text: str) -> E.Ref: ...
        def name(self, text: str) -> str: ...
        def file_name(self, text: str) -> str: ...
        def int_(self, text: str) -> str: ...
        def field(self, text: str) -> str: ...
        def read_field(self, text: str) -> str: ...
        def into_field(self, text: str, kinds: tuple[str, ...] | None = None) -> str: ...
        def size(self, text: str) -> int: ...
        def store(self, opts: dict) -> str: ...
        def constant(self, text: str | None) -> str | None: ...
        def constant_int(self, text: str) -> int | None: ...
        def pointer(self, text: str | None) -> str: ...
        def outcome(self, opts: dict, resp: str, resp2: str, ind: str) -> list[str]: ...

    # -- #4213: an ESDS browsed by relative byte address (IBM DBB EPSMLIST)
    def _rba(self, verb: str, opts: dict) -> bool:
        """Whether the command addresses its file by RBA; what is not modelled is a hole by name. Modelled: STARTBR /
        READNEXT / READPREV ... RBA (CicsTask's RBA browse, oracle_assumptions.md X13). XRBA, RRN, READ / WRITE / DELETE
        by RBA, and GTEQ / KEYLENGTH / GENERIC / REQID in an RBA browse are not (IBM: GTEQ "is not valid for directly
        browsing an ESDS")."""

        if "XRBA" in opts or ("RRN" in opts and verb != "READ"):
            raise CicsError(f"{verb} {'XRBA' if 'XRBA' in opts else 'RRN'}: not modelled")
        if "RBA" not in opts and "RRN" not in opts:
            return False
        how = "RRN" if "RRN" in opts else "RBA"
        if "RRN" in opts and "RBA" in opts:
            raise CicsError(f"{verb} RBA with RRN: not modelled")
        if verb == "READ":  # #11410 (X87): one record by RBA (an ESDS) or RRN (an RRDS), INTO only, no hold, no search
            for o in ("UPDATE", "TOKEN", "GTEQ", "KEYLENGTH", "GENERIC", "REQID"):
                if o in opts:
                    raise CicsError(f"READ {how} {o}: not modelled")
        elif verb not in ("STARTBR", "READNEXT", "READPREV"):
            raise CicsError(f"{verb} {how}: not modelled")
        for o in ("GTEQ", "KEYLENGTH", "GENERIC", "REQID"):
            if o in opts:
                raise CicsError(f"{verb} RBA {o}: not modelled")
        if self.size(opts["RIDFLD"]) < 4:
            raise CicsError(f"{verb} {how}: RIDFLD {opts['RIDFLD']} is shorter than the fullword an {how} is")
        return True

    def rba_browse(self, verb: str, opts: dict, ind: str) -> list[str]:

        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        rid = (
            self.read_field(opts["RIDFLD"])
            if verb in ("READ", "STARTBR")
            else self.into_field(opts["RIDFLD"], kinds=KEY_KINDS)
        )
        rba = f"CicsTask.rba(DetCics.bytes({rid}, 4))"
        if verb == "READ":  # #11410 (X87): CicsTask.readRba / readRrn; LENGERR copies what INTO takes
            r = self.g.tmpname("read")
            fn = "readRrn" if "RRN" in opts else "readRba"
            into = self.into_field(opts["INTO"])
            return [f"{ind}CicsTask.FileRead<byte[]> {r} = task.{fn}({file}, {rba}, {self.size(opts['INTO'])});",
                    f"{ind}if ({r}.record() != null) {{",
                    f"{ind}    DetCics.put({into}, {r}.record());",
                    f"{ind}}}",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        if verb == "STARTBR":
            r = self.g.tmpname("resp")
            return [f"{ind}int {r} = task.startbrRba({file}, {rba});", *self.outcome(opts, r, "task.resp2()", ind)]
        r = self.g.tmpname("read")
        fn = "readnextRba" if verb == "READNEXT" else "readprevRba"
        into = self.into_field(opts["INTO"])
        return [f"{ind}CicsTask.BrowsedRba {r} = task.{fn}({file}, {rba}, {self.size(opts['INTO'])});",
                f"{ind}if ({r}.record() != null) {{",
                f"{ind}    DetCics.put({rid}, CicsTask.rbaBytes({r}.rba()));",
                f"{ind}    DetCics.put({into}, {r}.record());",
                f"{ind}}}",
                *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip

    def _keylength(self, verb: str, opts: dict) -> int | None:
        """#4411: KEYLENGTH is honoured only as what it changes nothing for, the file's full key (a shorter one is a
        generic key, an unequal one INVREQ): a known value equal to the key's length, on a file the port knows.

        #4270 READ GENERIC (oracle_assumptions.md X22): the generic key's length -- a known value above zero and
        shorter than the key (IBM, EXEC CICS READ: INVREQ RESP2 25 for one "greater than or equal to the length of a
        full key", 42 below zero; zero undocumented), refused by name otherwise. Returns the length searched: the
        generic key's, else the full key's (None without KEYLENGTH)."""
        import re

        generic = verb == "READ" and "GENERIC" in opts
        if "KEYLENGTH" not in opts:
            return None
        arg = _arg(opts["KEYLENGTH"])
        n = self.constant_int(arg)
        if n is None and re.fullmatch(r"-\s*\d+", arg.strip()):  # a negative literal (IBM: INVREQ 42 for GENERIC)
            n = -int(re.sub(r"\D", "", arg))
        name = self.constant(opts.get("DATASET") or opts.get("FILE"))
        mapped = self.gp.file(name) if name is not None else None
        if n is None or mapped is None:
            raise CicsError(f"{verb} KEYLENGTH({arg}): not a known length on a known file, so maybe not the full key")
        _, key = self.gp.entity_key(mapped[1], mapped[2])
        # #5092 (X52), IBM, EXEC CICS READ: INVREQ RESP2 25 GENERIC KEYLENGTH "greater than or equal to the length of a
        # full key", 42 "less than zero", 26 a KEYLENGTH without GENERIC that is not the key's length; zero is undocumented
        if generic and n < 0:
            raise KeylengthInvreq(f"{verb} GENERIC KEYLENGTH({arg}) = {n}: INVREQ (RESP2 42)", 42)
        if generic and n >= key:
            raise KeylengthInvreq(f"{verb} GENERIC KEYLENGTH({arg}) = {n}, the key is {key}: INVREQ (RESP2 25)", 25)
        if generic and n == 0:
            raise CicsError(f"{verb} GENERIC KEYLENGTH({arg}) = {n}: not above zero (INVREQ / undocumented)")
        if not generic and n != key:
            raise KeylengthInvreq(f"{verb} KEYLENGTH({arg}) = {n}, the key is {key}: INVREQ (RESP2 26)", 26)
        return n

    def _search(
        self, opts: dict, file: str, st: str, rec: str, form: str = "into", length: str | None = None
    ) -> tuple[str, str] | None:
        """#4270 READ GTEQ / GENERIC (oracle_assumptions.md X22): the read call and the held key's expression, None for
        a plain keyed READ. IBM, EXEC CICS READ: GENERIC -- "the search key is a generic key whose length is
        specified in the KEYLENGTH option"; GTEQ -- "if the search for a record that has the same key (complete or
        generic) ... is unsuccessful, the first record that has a greater key is retrieved"; NOTFND RESP2 80
        (CicsTask.readSearch). A READ UPDATE holds the record found (its key, not RIDFLD's).

        #7487: recorded as the SPEC 6.2 READ event (CicsTask.readSearchEvent) for the SET form and, where the program
        records file events (`_records_file_events`), the INTO forms; `length` is INTO's LENGTH operand. #7965: a TOKEN
        read is recorded the same way (`token`: held by its token, `upd=1` only for a written UPDATE, as the stub logs)."""

        gteq, generic = "GTEQ" in opts, "GENERIC" in opts
        if not (gteq or generic):
            return None
        if gteq and "EQUAL" in opts:
            raise CicsError(_msg("READ", "at_most_one", "EQUAL", "EQUAL", "GTEQ"))
        if generic and "KEYLENGTH" not in opts:
            raise CicsError(_msg("READ", "requires", "GENERIC"))
        n = self._keylength("READ", opts)
        rid = _arg(opts.get("RIDFLD"))
        gt = "true" if gteq else "false"
        update = "true" if "UPDATE" in opts and "TOKEN" not in opts else "false"  # a TOKEN read is held by its token
        recorded = form == "set" or self._records_file_events()
        flag = "true" if "UPDATE" in opts else "false"
        token = "true" if "TOKEN" in opts else "false"

        def call(lookup: str) -> str:
            if not recorded:
                return f"task.readSearch({file}, {update}, () -> {lookup})"
            into = "null" if form == "set" or length is None else self.int_(length)
            return (
                f"task.readSearchEvent({file}, {rec}, {flag}, {token + ', ' if 'TOKEN' in opts else ''}{into}, "
                f"{'true' if form == 'set' else 'false'}, "
                f"() -> {lookup})"
            )

        if n is None:  # GTEQ on the full key: the file's
            name = self.constant(opts.get("DATASET") or opts.get("FILE"))
            if name is None:
                # #4771 (zECS FILE(ZF-FCT)): a file named at run time -- its key length is the one of the store that name
                # picks then; a name the project stores no file for is a Hole then, as store() makes it for every other
                # command on such a file; a RIDFLD shorter than that key is refused then, as below (X6)
                if not self.gp.files:
                    hole = f'throw new Hole("CICS file " + {file} + ": the program names no file the generated project stores");'
                    return call(f"{{ {hole} }}"), f"{st}.keyOf({{}}.record())"
                k = self.g.tmpname("keylen")
                search = (f"{{ int {k} = {self._runtime_keylength(file)}; if ({rec}.length < {k}) throw new "
                          f'DetCics.PastFrom("READ RIDFLD({rid}) shorter than the key searched: not modelled"); '
                          f"return {st}.search({rec}, {k}, {gt}); }}")  # fmt: skip
                return call(search), f"{st}.keyOf({{}}.record())"
            mapped = self.gp.file(name) if name is not None else None
            if mapped is None:
                raise CicsError(
                    "READ GTEQ: not a known file, so not a known key length"
                    + f" (FILE {name!r} is no file the project stores)"
                )
            _, n = self.gp.entity_key(mapped[1], mapped[2])
        if self.size(rid) < n:  # CICS would read the storage after RIDFLD, laid out unlike IBM's by GnuCOBOL (X6)
            raise CicsError(f"READ RIDFLD({rid}) is {self.size(rid)} bytes, shorter than the {n} bytes searched")
        return call(f"{st}.search({rec}, {n}, {gt})"), f"{st}.keyOf({{}}.record())"

    def _read_length(self, verb: str, opts: dict) -> str | None:
        """A read's LENGTH (IBM, EXEC CICS READ: "the length ... of the data area where the record is to be put. On
        completion ... the actual length of the record"; a longer record "is truncated", LENGERR RESP2 11).

        #4436: a keyed READ models it (DetCics.readInto): the LENGTH operand is returned for the code to emit, or None
        where it changes nothing -- a literal or LENGTH OF equal to INTO's own length, nothing to set back. READNEXT /
        #7956: a keyed READNEXT / READPREV models it too (browse_length); the RBA browse still honours only INTO's own
        length (#4411); any other is refused by name."""
        import re

        if "LENGTH" not in opts:
            return None
        arg = _arg(opts["LENGTH"])
        n = self.constant_int(arg)
        into = self.size(_arg(opts.get("INTO")))
        fixed = re.fullmatch(r"(?is)\d+|LENGTH\s+OF\s+.+", arg.strip()) is not None
        if n is not None and n == into and (fixed or "RBA" in opts or "RRN" in opts):
            return None
        if "RBA" not in opts and "RRN" not in opts:
            return arg
        raise CicsError(f"{verb} LENGTH({arg}): not INTO's length (LENGERR, the length read: not modelled)")

    def read(self, verb: str, opts: dict, ind: str) -> list[str]:
        """READ / READNEXT / READPREV. #5042 (X58) SET(pointer): the record in a new block of task storage the pointer
        addresses (DetCics.setBlock), valid -- IBM, EXEC CICS READ -- "until the next READ command for the same file or until
        completion of a corresponding REWRITE, DELETE, or UNLOCK command, or a SYNCPOINT in the case of READ UPDATE SET";
        READNEXT / READPREV: "until the next READNEXT or READPREV command specifies SET for the same browse (REQID) for the
        same file ... no longer valid after an ENDBR or SYNCPOINT" (CicsTask.acquireSet / invalidateSet). RBA, a LENGTH on
        a browse and a SET with INTO are refused by name; READ's LENGTH(data-area) is set to the record's length."""

        if bool(opts.get("INTO")) == ("SET" in opts):
            raise CicsError(_msg(verb, "one_of", "INTO", verb))
        if "SET" in opts and ("RBA" in opts or "RRN" in opts or "XRBA" in opts):
            raise CicsError(
                f"{verb} SET with RBA / RRN / XRBA: not modelled (the block would hold a relative-byte record)"
            )
        if self._rba(verb, opts):
            self._read_length(verb, opts)
            return self.rba_browse(verb, opts, ind)
        searched = verb == "READ" and ("GTEQ" in opts or "GENERIC" in opts)
        if verb == "READ":
            try:
                self._keylength(verb, opts)
            except (
                KeylengthInvreq
            ) as bad:  # #5092 (X52): the read is not done: INVREQ with IBM's RESP2 (CicsTask.readInvalid)
                r = self.g.tmpname("read")
                file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
                update = "true" if "UPDATE" in opts and "TOKEN" not in opts else "false"
                call = f"task.readInvalid({file}, {update}, {bad.resp2})"
                if (
                    "RIDFLD" in opts and self._records_file_events()
                ):  # #7965: the stub logs a READ for the refused command
                    call = (f"task.readInvalidEvent({file}, DetCics.bytes({self.read_field(opts['RIDFLD'])}), "
                            f"{'true' if 'UPDATE' in opts else 'false'}, {update}, "
                            f"{'true' if 'SET' in opts else 'false'}, {bad.resp2})")  # fmt: skip
                return [
                    f"{ind}CicsTask.FileRead<byte[]> {r} = {call};",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind),
                ]
        elif not searched:
            self._keylength(verb, opts)
        if "SET" in opts:
            return self.read_set(verb, opts, ind)
        length = self._read_length(verb, opts)
        st = self.store(opts)
        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        into = self.into_field(opts["INTO"])
        rid = self.read_field(opts["RIDFLD"]) if verb == "READ" else self.into_field(opts["RIDFLD"], kinds=KEY_KINDS)
        if verb == "READ" and length is not None:
            return self.read_length(opts, length, file, st, into, rid, ind)
        g = self.g
        r, rec = g.tmpname("read"), g.tmpname("rec")
        if verb == "READ":
            fn = "readForUpdate" if "UPDATE" in opts and "TOKEN" not in opts else "read"  # TOKEN: held by the token
            call, held = f"task.{fn}({file}, () -> {st}.find({rec}))", rec
            search = self._search(opts, file, st, rec)
            if search is not None:
                call, held = search[0], search[1].format(r)
            elif self._records_file_updates():  # #7956: the READ event, no LENGTH to cut at; #7965: TOKEN too
                call = (f"task.readInto({file}, {rec}, {str('UPDATE' in opts).lower()}, {'true, ' if 'TOKEN' in opts else ''}"
                        f"Integer.MAX_VALUE, () -> {st}.find({rec}))")  # fmt: skip
            out = [
                f"{ind}byte[] {rec} = DetCics.bytes({rid});",
                f"{ind}CicsTask.FileRead<byte[]> {r} = {call};",
                f"{ind}if ({r}.record() != null) {{",
                f"{ind}    DetCics.put({into}, {r}.record());",
                *([f"{ind}    heldKey.put({file}, {held});"] if "UPDATE" in opts and "TOKEN" not in opts else []),
                *self.token_out(opts, file, st, r, f"{ind}    "),
                f"{ind}}}",
            ]
            return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)
        if length is not None:
            return self.browse_length(verb, opts, length, file, st, into, rid, ind)
        fn = "readnext" if verb == "READNEXT" else "readprev"
        out = [f"{ind}CicsTask.Browsed {r} = task.{fn}({file}, new String(DetCics.bytes({rid}), CS));",
               f"{ind}if ({r}.normal()) {{",
               f"{ind}    DetCics.put({rid}, {r}.key().getBytes(CS));",
               f"{ind}    {st}.find({r}.key().getBytes(CS)).ifPresent(b -> DetCics.put({into}, b));",
               f"{ind}}}"]  # fmt: skip
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def set_target(self, text: str) -> tuple[str, str]:
        """#6876 (X47): what a file read's SET names: (the Field, the DetCics method that gives it the record's block). A
        POINTER item takes the block's handle (setBlock); `ADDRESS OF rec`, a LINKAGE 01 record, is addressed to the block
        as SET ADDRESS OF rec TO ptr would (setBlockAt). Any other record is refused by name."""
        import re

        m = re.fullmatch(r"(?is)\A\s*ADDRESS\s+OF\s+([A-Z][A-Z0-9-]*)\s*", text)
        if m is None:
            return self.pointer(text), "setBlock"
        try:
            return self.g.address_record(m.group(1)), "setBlockAt"
        except Untranslatable as e:
            raise CicsError(str(e)) from None

    def read_set(self, verb: str, opts: dict, ind: str) -> list[str]:
        """#5042 (X58): READ / READNEXT / READPREV SET(pointer): as the INTO form (the same store lookups, holds and
        tokens), but the record goes into a new block the pointer addresses. READ's LENGTH(data-area) is set to the
        record's length (IBM: "the LENGTH parameter contains the actual length of the record"); a LENGTH that is a
        literal, on a browse, or with a READ UPDATE LENGERR has nothing to say here and is refused."""
        import re

        g = self.g
        ptr, put = self.set_target(opts["SET"])
        st = self.store(opts)
        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        rid = self.read_field(opts["RIDFLD"]) if verb == "READ" else self.into_field(opts["RIDFLD"], kinds=KEY_KINDS)
        length = None
        if "LENGTH" in opts:
            arg = _arg(opts["LENGTH"])
            if verb != "READ" or re.fullmatch(r"(?is)[+-]?\d+|LENGTH\s+OF\s+.+", arg.strip()) is not None:
                raise CicsError(f"{verb} SET with LENGTH({arg}): only a data area on READ is modelled (it is set to the "
                                "record's length)")  # fmt: skip
            length = arg
        r, rec = g.tmpname("read"), g.tmpname("rec")
        if verb == "READ":
            update = "UPDATE" in opts or "TOKEN" in opts  # TOKEN implies UPDATE
            fn = "readForUpdate" if "UPDATE" in opts and "TOKEN" not in opts else "read"
            call, held = f"task.{fn}({file}, () -> {st}.find({rec}))", rec
            search = self._search(opts, file, st, rec, "set")
            if search is not None:
                call, held = search[0], search[1].format(r)
            else:  # #7434: SPEC 6.2 READ event (`set`); GTEQ / GENERIC: `_search`; #7965: TOKEN too
                call = (f"task.readSetEvent({file}, {rec}, {'true' if 'UPDATE' in opts else 'false'}, "
                        f"{'true, ' if 'TOKEN' in opts else ''}() -> {st}.find({rec}))")  # fmt: skip
            out = [f"{ind}byte[] {rec} = DetCics.bytes({rid});",
                   f"{ind}CicsTask.FileRead<byte[]> {r} = {call};",
                   f"{ind}if ({r}.record() != null) {{",
                   f'{ind}    DetCics.{put}(task, {ptr}, "READ " + {file}, {r}.record(), {str(update).lower()});',
                   *([f"{ind}    heldKey.put({file}, {held});"] if "UPDATE" in opts and "TOKEN" not in opts else []),
                   *self.token_out(opts, file, st, r, f"{ind}    ")]  # fmt: skip
            if length is not None:
                out.append(
                    f"{ind}    " + g.store_into(self.ref(length), f"BigDecimal.valueOf({r}.record().length)", False)
                )
            out.append(f"{ind}}}")
            return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)
        fn = "readnext" if verb == "READNEXT" else "readprev"
        got, entry = g.tmpname("rec"), g.tmpname("rid")
        # #7434: recorded as the SPEC 6.2 READNEXT / READPREV event (with `set`); `entry` is RIDFLD as it was on entry
        call = f"task.{fn}SetEvent({file}, {entry}, new String({entry}, CS), k -> {st}.find(k.getBytes(CS)))"
        out = [f"{ind}byte[] {entry} = DetCics.bytes({rid});",
               f"{ind}CicsTask.Browsed {r} = {call};",
               f"{ind}if ({r}.normal()) {{",
               f"{ind}    DetCics.put({rid}, {r}.key().getBytes(CS));",
               f"{ind}    byte[] {got} = {st}.find({r}.key().getBytes(CS)).orElse(null);",
               f'{ind}    if ({got} != null) DetCics.{put}(task, {ptr}, "BROWSE " + {file}, {got}, true);',
               f"{ind}}}"]  # fmt: skip
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def token_out(self, opts: dict, file: str, st: str, r: str, ind: str) -> list[str]:
        """#5078 (X52): READ ... UPDATE TOKEN(d) -- the record read is held under a token (CicsTask.holdToken) that is
        stored into d, a fullword (IBM, EXEC CICS READ: "a unique identifier for this READ UPDATE request"; "If you
        specify TOKEN it implies update"). The key held is the record's own, as the stub holds it."""

        if "TOKEN" not in opts:
            return []
        if not opts["TOKEN"]:
            raise CicsError("READ TOKEN needs a data area")
        tok = self.g.tmpname("tok")
        return [f"{ind}int {tok} = task.holdToken({file}, {st}.keyOf({r}.record()));",
                f"{ind}{self.g.store_into(self.ref(_arg(opts['TOKEN'])), f'BigDecimal.valueOf({tok})', False)}"]  # fmt: skip

    def read_length(self, opts: dict, length: str, file: str, st: str, into: str, rid: str, ind: str) -> list[str]:
        """#4436: READ ... INTO LENGTH(length). LENGTH's value is the most the program takes: the record goes INTO,
        truncated to it with LENGERR (22, RESP2 11) when longer, and LENGTH is set to the record's length (on NORMAL
        and LENGERR; a literal's or LENGTH OF's temporary is set by CICS and read by no one). What IBM leaves
        undocumented or the storage layout decides is refused at run time by DetCics.readInto (a negative LENGTH; a
        record moved past INTO; LENGERR on READ UPDATE -- whether the record is still held)."""
        import re

        g = self.g
        r, rec = g.tmpname("read"), g.tmpname("rec")
        resp, resp2 = g.tmpname("resp"), g.tmpname("resp2")
        update = "UPDATE" in opts or "TOKEN" in opts  # TOKEN implies UPDATE
        fn = "readForUpdate" if "UPDATE" in opts and "TOKEN" not in opts else "read"
        call, held = f"task.{fn}({file}, () -> {st}.find({rec}))", rec
        search = self._search(opts, file, st, rec, "into", length)  # #4270: GTEQ / GENERIC
        if search is not None:
            call, held = search[0], search[1].format(r)
        elif self._records_file_events():  # #6876: the SPEC 6.2 READ event (`length`); #7965: TOKEN too
            call = (f"task.readInto({file}, {rec}, {str('UPDATE' in opts).lower()}, {'true, ' if 'TOKEN' in opts else ''}"
                    f"{self.int_(length)}, () -> {st}.find({rec}))")  # fmt: skip
        settable = re.fullmatch(r"(?is)\d+|LENGTH\s+OF\s+.+", length.strip()) is None
        out = [f"{ind}byte[] {rec} = DetCics.bytes({rid});",
               f"{ind}CicsTask.FileRead<byte[]> {r} = {call};",
               f"{ind}int {resp} = {r}.resp();",
               f"{ind}int {resp2} = {r}.resp2();",
               f"{ind}if ({r}.record() != null) {{",
               f"{ind}    {resp} = DetCics.readInto({into}, {r}.record(), {self.int_(length)}, {str(update).lower()});",
               f"{ind}    {resp2} = {resp} == 22 ? 11 : 0;"]  # fmt: skip
        if update and "TOKEN" not in opts:
            out.append(f"{ind}    heldKey.put({file}, {held});")  # (LENGERR on READ UPDATE: refused above)
        out += self.token_out(opts, file, st, r, f"{ind}    ")
        if settable:
            set_back = g.store_into(self.ref(length), f"BigDecimal.valueOf({r}.record().length)", False)
            out.append(f"{ind}    {set_back}")
        out.append(f"{ind}}}")
        return out + self.outcome(opts, resp, resp2, ind)

    def browse_length(
        self, verb: str, opts: dict, length: str, file: str, st: str, into: str, rid: str, ind: str
    ) -> list[str]:
        """#7956: READNEXT / READPREV ... INTO LENGTH(length). As READ's (read_length): LENGTH is the most the program
        takes, the record goes INTO truncated to it with LENGERR (22, RESP2 11) when longer (CicsTask.readnextInto /
        readprevInto answer it and record the SPEC 6.2 event with `length`), RIDFLD takes the key read, and LENGTH is set
        to the record's length (a literal's or LENGTH OF's temporary is set by CICS and read by no one). A record moved
        past INTO is refused at run time by DetCics.readInto (X6)."""
        import re

        g = self.g
        r, rec, data, k = (g.tmpname(x) for x in ("read", "rid", "data", "k"))
        fn = "readnextInto" if verb == "READNEXT" else "readprevInto"
        settable = re.fullmatch(r"(?is)\d+|LENGTH\s+OF\s+.+", length.strip()) is None
        out = [f"{ind}byte[] {rec} = DetCics.bytes({rid});",
               f"{ind}CicsTask.Browsed {r} = task.{fn}({file}, {rec}, new String({rec}, CS), {self.int_(length)}, " + f"{k} -> {st}.find({k}.getBytes(CS)));",
               f"{ind}if ({r}.key() != null) {{",
               f"{ind}    DetCics.put({rid}, {r}.key().getBytes(CS));",
               f"{ind}    byte[] {data} = {st}.find({r}.key().getBytes(CS)).orElse(null);",
               f"{ind}    if ({data} != null) {{",
               f"{ind}        DetCics.readInto({into}, {data}, {self.int_(length)}, false);"]  # fmt: skip
        if settable:
            set_back = g.store_into(self.ref(length), f"BigDecimal.valueOf({data}.length)", False)
            out.append(f"{ind}        {set_back}")
        out += [f"{ind}    }}", f"{ind}}}"]
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def record_from(self, opts: dict) -> str:
        """A WRITE / REWRITE's record: FROM's bytes, or LENGTH bytes from FROM's first (as CICS reads them)."""

        frm = self.read_field(opts["FROM"])
        if opts.get("LENGTH"):
            return f"DetCics.bytes({frm}, {self.int_(_arg(opts['LENGTH']))})"
        return f"DetCics.bytes({frm})"

    def _runtime_keylength(self, file: str) -> str:
        """#4771: the key length of the store a file name picks at run time (the project's stores, by name); a name it
        stores no file for is a Hole then, as store() makes it."""

        lengths = "; ".join(f"case {jstr(f)} -> {self.gp.entity_key(e, p)[1]}"
                            for f, (_repo, e, p) in self.gp.files.items())  # fmt: skip
        return (f'switch ({file_key_call(self.gp.files, file)}) {{ {lengths}; default -> throw new Hole("CICS file " + {file} + ": no store in the '
                f'generated project"); }}')  # fmt: skip

    def delete_generic(self, opts: dict, ind: str) -> list[str]:
        """#4771 (zECS ZECS003) DELETE GENERIC (IBM, EXEC CICS DELETE; register X22): every record whose key starts with
        RIDFLD's first KEYLENGTH bytes, NOTFND RESP2 80 when none does (CicsTask.deleteGeneric). #5092 (X22), IBM INVREQ
        RESP2: 42 a KEYLENGTH below zero, 25 one "greater than or equal to the length of a full key" (here when the file is
        known, at run time when it is named then), 22 on a file that is not a KSDS (CicsTask, at run time); zero is
        undocumented and refused by name."""
        import re

        for o in ("KEYLENGTH", "RIDFLD"):
            if not opts.get(o):
                raise CicsError(_requires("DELETE", "GENERIC", o))
        arg = _arg(opts["KEYLENGTH"])
        n = self.constant_int(arg)
        if n is None and re.fullmatch(r"-\s*\d+", arg.strip()):  # a negative literal
            n = -int(re.sub(r"\D", "", arg))
        if n is None:
            raise CicsError(f"DELETE GENERIC KEYLENGTH({arg}): not a known length")
        if n == 0:
            raise CicsError(f"DELETE GENERIC KEYLENGTH({arg}) = {n}: not above zero (undocumented)")
        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        name = self.constant(opts.get("DATASET") or opts.get("FILE"))
        g = self.g
        r = g.tmpname("resp")
        bad = 42 if n < 0 else None
        if name is not None and bad is None:
            mapped = self.gp.file(name)
            if mapped is None:
                raise CicsError(f"DELETE GENERIC: FILE {name!r} is no file the project stores, so not a known key")
            if n >= self.gp.entity_key(mapped[1], mapped[2])[1]:
                bad = 25
        if bad is not None:  # INVREQ: nothing is read from RIDFLD nor deleted (CicsTask.deleteInvalid)
            return [
                f"{ind}int {r} = task.deleteInvalid({file}, true, {bad});",
                *self.outcome(opts, r, "task.resp2()", ind),
            ]
        rid = _arg(opts["RIDFLD"])
        if self.size(rid) < n:  # CICS would read the storage after RIDFLD, laid out unlike IBM's by GnuCOBOL (X6)
            raise CicsError(f"DELETE RIDFLD({rid}) is {self.size(rid)} bytes, shorter than the {n}-byte generic key")
        st = self.store(opts)
        gk, found = g.tmpname("generic"), g.tmpname("found")
        out = [f"{ind}byte[] {gk} = DetCics.bytes({self.read_field(rid)});"]
        call = [f"task.deleteGeneric({file}, {st}.search({gk}, {n}, false).isPresent(), () -> {{",
                f"{ind}    java.util.Optional<byte[]> {found};",
                f"{ind}    while (({found} = {st}.search({gk}, {n}, false)).isPresent()) {st}.remove({st}.keyOf({found}.get()));",
                f"{ind}}})"]  # fmt: skip
        if name is None and self.gp.files:  # named at run time: the key of the store the name picks then
            out += [f"{ind}int {r};",
                    f"{ind}if ({n} >= {self._runtime_keylength(file)}) {r} = task.deleteInvalid({file}, true, 25);",
                    f"{ind}else {r} = {call[0]}", *call[1:-1], f"{call[-1]};"]  # fmt: skip
        else:
            out += [f"{ind}int {r} = {call[0]}", *call[1:-1], f"{call[-1]};"]
        return out + self.outcome(opts, r, "task.resp2()", ind)

    def token_update(self, verb: str, opts: dict, ind: str) -> list[str]:
        """#5078 (X52): REWRITE / DELETE / UNLOCK TOKEN(t) act on the record the READ UPDATE TOKEN that returned `t` holds
        (IBM). A token matching none in use is INVREQ RESP2 47 (CicsTask.rewriteToken / deleteToken / unlockToken)."""

        if not opts["TOKEN"]:
            raise CicsError(f"{verb} TOKEN needs a value")
        if verb == "DELETE" and opts.get("RIDFLD"):
            raise CicsError(_msg("DELETE", "at_most_one", "RIDFLD", "RIDFLD", "TOKEN"))
        st = self.store(opts)
        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        tok = self.int_(_arg(opts["TOKEN"]))
        r = self.g.tmpname("resp")
        if verb == "REWRITE":
            rec = self.g.tmpname("rec")
            out = [f"{ind}byte[] {rec} = {self.record_from(opts)};",
                   f"{ind}int {r} = task.rewriteToken({file}, {tok}, {st}.keyOf({rec}), () -> {st}.store({rec}));"]  # fmt: skip
        elif verb == "DELETE":
            out = [f"{ind}int {r} = task.deleteToken({file}, {tok}, k -> {st}.remove(k));"]
        else:  # UNLOCK
            out = [f"{ind}int {r} = task.unlockToken({file}, {tok});"]
        return out + self.outcome(opts, r, "task.resp2()", ind)

    def _browses_with_set(self) -> bool:
        """#7434: whether the program reads its browse with SET (READNEXT / READPREV SET(..)). Only such a program records
        STARTBR / ENDBR as SPEC 6.2 events: the INTO forms keep the event-free calls, since the COBOL stub the det port
        is proved against records neither (INTO-form READ / READNEXT / READPREV are the sibling gap)."""
        import re

        found = getattr(self, "_set_browse", None)
        if found is None:
            execs = getattr(getattr(getattr(self.g, "p", None), "proc", None), "execs", None) or {}
            pat = re.compile(r"(?is)\bREAD(?:NEXT|PREV)\b.*\bSET\s*\(")
            found = self._set_browse = any(pat.search(x) for x in execs.values())
        return found

    def _records_file_events(self) -> bool:
        """#6876: whether the program issues a tokenless UNLOCK (or, #7487, a READ GTEQ / GENERIC; #7965, a READ TOKEN), which is
        recorded as the SPEC 6.2 UNLOCK / READ event; such a
        program records its INTO-LENGTH READ and its REWRITE FROM as events too, so the log keeps their order. Other
        programs keep the event-free calls (the INTO / REWRITE forms elsewhere are the sibling gap). #7487: a REWRITE
        in the program no longer turns a search READ's events off (ZECS000's two differences are fixed)."""
        import re

        found = getattr(self, "_file_events", None)
        if found is None:
            execs = getattr(getattr(getattr(self.g, "p", None), "proc", None), "execs", None) or {}
            unlock = re.compile(r"(?is)\bUNLOCK\b(?!.*\bTOKEN\s*\()")
            search = re.compile(
                r"(?is)\bREAD\b(?=.*\b(?:GTEQ|GENERIC)\b)|\bREAD\b(?=.*\b(?:FILE|DATASET)\s*\()(?=.*\bTOKEN\s*\()"
            )  # #7965: a READ TOKEN is recorded too
            update = re.compile(
                r"(?is)\b(?:WRITE|DELETE)\b(?=.*\b(?:FILE|DATASET)\s*\()(?!.*\b(?:TOKEN|GENERIC|CONTAINER)\b)"
            )  # #7956
            sync = re.compile(
                r"(?is)\bSYNCPOINT\b"
            )  # #7956: a program that ends its unit of work: its file events keep the log order
            found = self._file_events = (
                any(unlock.search(x) for x in execs.values())
                or any(search.search(x) for x in execs.values())
                or (RECORD_FILE_UPDATES and any(update.search(x) or sync.search(x) for x in execs.values()))
            )
        return found

    def _records_file_updates(self) -> bool:
        """#7956: the switch is on (a crucible port builder) and the program issues a tokenless file WRITE / DELETE."""
        return RECORD_FILE_UPDATES and self._records_file_events()

    def file_update(self, verb: str, opts: dict, ind: str) -> list[str]:

        if self._rba(verb, opts):
            return self.rba_browse(verb, opts, ind)
        if verb == "DELETE" and "GENERIC" in opts:  # #4771
            if "TOKEN" in opts:
                raise CicsError(_msg("DELETE", "at_most_one", "GENERIC", "GENERIC", "TOKEN"))
            return self.delete_generic(opts, ind)
        if "TOKEN" in opts:  # #5078 (X52): the record a READ UPDATE TOKEN holds
            return self.token_update(verb, opts, ind)
        if verb == "UNLOCK":  # #5079 (X52): the file's tokenless hold, recorded as the SPEC 6.2 UNLOCK event (#6876)
            file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
            r = self.g.tmpname("resp")
            return [f"{ind}int {r} = task.unlock({file});", *self.outcome(opts, r, "task.resp2()", ind)]
        if verb == "DELETE":
            try:
                self._keylength(verb, opts)
            except KeylengthInvreq as bad:  # #5092 (X22): IBM INVREQ 26, a KEYLENGTH that is not the key's length
                file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
                r = self.g.tmpname("resp")
                return [f"{ind}int {r} = task.deleteInvalid({file}, false, {bad.resp2});",
                        *self.outcome(opts, r, "task.resp2()", ind)]  # fmt: skip
        else:
            self._keylength(verb, opts)
        st = self.store(opts)
        file = self.file_name(_arg(opts.get("DATASET") or opts.get("FILE")))
        g = self.g
        r = g.tmpname("resp")
        if verb == "WRITE":
            rid = self.read_field(opts["RIDFLD"])
            if self._records_file_updates():  # #7956: recorded as the SPEC 6.2 WRITE event (`data` as issued)
                key, frm = g.tmpname("key"), g.tmpname("from")
                out = [f"{ind}byte[] {key} = DetCics.bytes({rid});",
                       f"{ind}byte[] {frm} = {self.record_from(opts)};",
                       f"{ind}int {r} = task.writeEvent({file}, {key}, {frm}, {st}.exists({key}), () -> {st}.store({frm}));"]  # fmt: skip
            else:
                out = [f"{ind}int {r} = task.write({file}, {st}.exists(DetCics.bytes({rid})), "
                       f"() -> {st}.store({self.record_from(opts)}));"]  # fmt: skip
        elif verb == "REWRITE":
            if self._records_file_events():  # #6876: recorded as the SPEC 6.2 REWRITE event (`data` as issued)
                frm = g.tmpname("from")
                out = [f"{ind}byte[] {frm} = {self.record_from(opts)};",
                       f"{ind}int {r} = task.rewriteFrom({file}, {frm}, () -> {st}.store({frm}));"]  # fmt: skip
            else:
                out = [f"{ind}int {r} = task.rewrite({file}, () -> {st}.store({self.record_from(opts)}));"]
        elif verb == "DELETE":
            if opts.get("RIDFLD"):
                rid = self.read_field(opts["RIDFLD"])
                if self._records_file_updates():  # #7956: recorded as the SPEC 6.2 DELETE event
                    key = g.tmpname("key")
                    out = [f"{ind}byte[] {key} = DetCics.bytes({rid});",
                           f"{ind}int {r} = task.deleteEvent({file}, {key}, {st}.exists({key}), () -> {st}.remove({key}));"]  # fmt: skip
                else:
                    out = [f"{ind}int {r} = task.delete({file}, {st}.exists(DetCics.bytes({rid})), "
                           f"() -> {st}.remove(DetCics.bytes({rid})));"]  # fmt: skip
            else:
                held = g.tmpname("held")
                fn = "deleteHeldEvent" if self._records_file_updates() else "deleteHeld"  # #7956: no `ridfld`
                out = [f"{ind}byte[] {held} = heldKey.get({file});",
                       f"{ind}int {r} = task.{fn}({file}, () -> {st}.remove({held}));"]  # fmt: skip
        elif verb == "STARTBR":
            rid = self.read_field(opts["RIDFLD"])
            if self._browses_with_set():
                entry = g.tmpname("rid")  # #7434: recorded as the SPEC 6.2 STARTBR event; RIDFLD as it is on entry
                equal = "true" if "EQUAL" in opts else "false"
                call = f"task.startbrEvent({file}, {entry}, new String({entry}, CS), {equal}, () -> {st}.keys())"
                out = [f"{ind}byte[] {entry} = DetCics.bytes({rid});", f"{ind}int {r} = {call};"]
            else:
                out = [f"{ind}int {r} = task.startbr({file}, new String(DetCics.bytes({rid}), CS), "
                       f"{'true' if 'EQUAL' in opts else 'false'}, () -> {st}.keys());"]  # fmt: skip
        elif self._browses_with_set():  # ENDBR, recorded as the SPEC 6.2 ENDBR event (#7434)
            out = [f"{ind}int {r} = task.endbrEvent({file});"]
        else:
            out = [f"{ind}int {r} = task.endbr({file});"]
        return out + self.outcome(opts, r, "task.resp2()", ind)  # #4657: IBM's RESP2 (CicsTask.resp2)

    def dispatch_filecontrol(self, words: list[str], verb: str, key: str, opts: dict, ind: str) -> list[str] | None:  # noqa: ARG002
        """The file control commands, or None for a command of another family."""
        if verb in ("READ", "READNEXT", "READPREV"):
            return self.read(verb, opts, ind)
        if verb in ("WRITE", "REWRITE", "DELETE", "STARTBR", "ENDBR", "UNLOCK"):
            return self.file_update(verb, opts, ind)
        return None
