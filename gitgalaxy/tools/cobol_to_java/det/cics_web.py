"""#5274: the web and document commands: WEB, EXTRACT WEB / TCPIP (#4767, #4940, #4941, #4972) and DOCUMENT (#4769), split out of det/cics.py onto CicsTask. `Cics` inherits these methods, and its COMMAND_FAMILIES
registry calls `dispatch`. The translator's shared helpers come from det/cics_common.py (#7153)."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gitgalaxy.tools.cobol_to_java.det.cics_common import (
    CicsError,
    _arg,
    _msg,
    _requires,
)
from gitgalaxy.tools.cobol_to_java.det.cvda import CVDA
from gitgalaxy.tools.cobol_to_java.det.source import Line, _outside_literals, expand, logical_lines

# #7525: IBM's bare forms of WEB CONVERSE METHOD(cvda); written out here as the spec's METHOD_FLAGS (a test pins them equal)
METHOD_WORDS = ("DELETE", "GET", "HEAD", "OPTIONS", "POST", "PUT", "TRACE")


# #8331 (register X33): DOCUMENT CREATE DOCSIZE. IBM states only an upper bound for the number CICS returns there, so none
# is invented: where nothing can read the receiving item, both translators drop the operand; elsewhere it is refused.
_CREATE = re.compile(r"\bEXEC\s+CICS\s+DOCUMENT\s+CREATE\b", re.I)
_END_EXEC = re.compile(r"\bEND-EXEC\b", re.I)
_DOCSIZE = re.compile(r"(?<![A-Z0-9_-])DOCSIZE\s*\(\s*([A-Z0-9-]+)\s*\)", re.I)
_DOCSIZE_ON_LINE = re.compile(r"(?<![A-Z0-9_-])DOCSIZE[ \t]*\([ \t]*([A-Z0-9-]+)[ \t]*\)", re.I)
_SECTION = re.compile(r"(?<![A-Z-])([A-Z-]+)\s+SECTION\s*\.", re.I)


def _fullword_alone(text: str, name: str) -> bool:
    """`name` is declared in WORKING-STORAGE as an elementary 01 / 77 fullword binary with no other clause (so no OCCURS,
    REDEFINES, EXTERNAL or GLOBAL), and no 88 names its value."""
    entry = re.search(
        rf"\.\s+(?:01|1|77)\s+{name}\s+PIC(?:TURE)?\s+(?:IS\s+)?S(?:9\(0*[5-9]\)|9{{5,9}})\s+(?:USAGE\s+(?:IS\s+)?)?"
        r"(?:COMPUTATIONAL-4|COMPUTATIONAL|COMP-4|COMP|BINARY)(?:\s+VALUE\s+(?:IS\s+)?(?:\+?0+|ZERO(?:ES|S)?))?\s*\."
        r"(?=\s*(?:(?:01|1|77)\s|LINKAGE\s|LOCAL-STORAGE\s|PROCEDURE\s))",
        text,
        re.I,
    )
    if not entry:
        return False
    sections = _SECTION.findall(text[: entry.start() + 1])
    return bool(sections) and sections[-1].upper() == "WORKING-STORAGE"


def _create_docsizes(text: str) -> list[str]:
    """The DOCSIZE operand of every DOCUMENT CREATE ... END-EXEC in `text` (one pass, no backtracking to END-EXEC)."""
    out: list[str] = []
    pos = 0
    while head := _CREATE.search(text, pos):
        end = _END_EXEC.search(text, head.end())
        if not end:
            break
        out += [m.group(1).upper() for m in _DOCSIZE.finditer(text[head.end() : end.start()])]
        pos = end.end()
    return out


def unread_docsize(lines: list[Line]) -> set[str]:
    """The DOCSIZE receiving items of `lines` (one source, COPY members expanded) that nothing can read: declared alone
    (`_fullword_alone`), and the name appears nowhere but that declaration and DOCUMENT CREATE's DOCSIZE operands."""
    text = "\n".join(_outside_literals(ln.text).split("*>")[0] for ln in lines)
    operands = _create_docsizes(text)
    on_line = [m.group(1).upper() for m in _DOCSIZE_ON_LINE.finditer(text)]
    out = set()
    for name in set(operands):
        mentions = len(re.findall(rf"(?<![A-Z0-9_-]){name}(?![A-Z0-9_-])", text, re.I))
        # (an operand split over lines cannot be dropped line by line: it stays refused)
        if (
            mentions == 1 + operands.count(name)
            and on_line.count(name) >= operands.count(name)
            and _fullword_alone(text, name)
        ):
            out.add(name)
    return out


def _without(text: str, names: set[str]) -> str:
    """`text` (one line of code) with each DOCSIZE(name) of `names` blanked, its other columns where they were."""
    for m in reversed(list(_DOCSIZE_ON_LINE.finditer(_outside_literals(text)))):
        if m.group(1).upper() in names:
            text = text[: m.start()] + " " * (m.end() - m.start()) + text[m.end() :]
    return text


def drop_unread_docsize(lines: list[Line]) -> list[Line]:
    """The det translator's lines without the DOCSIZE operands nothing can read."""
    names = unread_docsize(lines)
    return [dataclasses.replace(ln, text=_without(ln.text, names)) for ln in lines] if names else lines


def drop_unread_docsize_text(source: str, dirs: list[Path]) -> str:
    """The equivalence oracle's form of `drop_unread_docsize`, on a fixed-form program's text (COPY members found in
    `dirs`). Unchanged when a COPY cannot be read: the command is then refused for its DOCSIZE."""
    if not re.search(r"(?i)\bDOCSIZE\b", source):
        return source
    raw = source.split("\n")
    try:
        names = unread_docsize(expand(logical_lines(raw, "<program>"), list(dirs)))
    except ValueError:  # (CopyNotFound and the reader's other refusals)
        return source
    return "\n".join(r[:7] + _without(r[7:72], names) + r[72:] if len(r) > 7 and r[6] not in "*/" else r for r in raw)


def code_page_pair_refusal(opts: dict[str, str | None], key: str, region_default: bool = False) -> str | None:
    """#6876 (X37 / X38): WEB SEND / WEB RECEIVE take CHARACTERSET and HOSTCODEPAGE only as the one pair the burned
    programs state, CHARACTERSET('iso-8859-1') with HOSTCODEPAGE('037'), both literals: the model keeps the exchange in
    the program's characters, so that pair converts nothing the model can see (ASSUMED, register X37). Any other value, a
    data-area operand, or one of the two alone is refused by name. None when neither option is given or the pair is
    the identity pair.

    `region_default` (WEB SEND of a FROM buffer, #8059): IBM takes an omitted HOSTCODEPAGE as "the default code page for
    the local CICS region, as set in the LOCALCCSID system initialization parameter" (default 37), so CHARACTERSET('iso-8859-1')
    alone is the same identity pair (ASSUMED: the run's region keeps the LOCALCCSID default, register X38)."""
    if "CHARACTERSET" not in opts and "HOSTCODEPAGE" not in opts:
        return None
    if region_default and "HOSTCODEPAGE" not in opts:
        opts = {**opts, "HOSTCODEPAGE": "'037'"}
    given = {o: (opts.get(o) or "").strip() for o in ("CHARACTERSET", "HOSTCODEPAGE")}
    stated = {o: v[1:-1].lower() if v[:1] in "'\"" and v[-1:] == v[:1] else None for o, v in given.items()}
    if stated["CHARACTERSET"] != "iso-8859-1" or stated["HOSTCODEPAGE"] != "037":
        return (
            f"{key}: code-page conversion is not modelled except the literal pair "
            "CHARACTERSET('iso-8859-1') with HOSTCODEPAGE('037'), both given: the data is in the program's characters"
        )
    return None


def code_page_read_refusal(opts: dict[str, str | None], key: str, kind: str) -> str | None:
    """#8059 (X38): the same identity assumption for WEB READ / WEB STARTBROWSE of FORMFIELD and QUERYPARM. FORMFIELD takes
    the pair of `code_page_pair_refusal`; QUERYPARM (IBM lists HOSTCODEPAGE only) takes HOSTCODEPAGE('037') as a literal.
    Anything else is refused by name. None when neither option is given or the operands are the identity ones."""
    if kind == "FORMFIELD":
        return code_page_pair_refusal(opts, key)
    if "HOSTCODEPAGE" not in opts:
        return None
    given = (opts.get("HOSTCODEPAGE") or "").strip()
    if given[:1] in "'\"" and given[-1:] == given[:1] and given[1:-1] == "037":
        return None
    return (
        f"{key}: code-page conversion is not modelled except the literal HOSTCODEPAGE('037'): "
        "the data is in the program's characters"
    )


def _quoted(v: str) -> str | None:
    """A COBOL alphanumeric literal's text ('' / \"\" doubled quote inside kept as one quote), None for a data name."""
    v = v.strip()
    if len(v) >= 2 and v[0] in "'\"" and v[-1] == v[0]:
        return v[1:-1].replace(v[0] * 2, v[0])
    return None


def send_region_default(opts: dict) -> bool:
    """#8059: a WEB SEND of a FROM buffer or a DOCTOKEN document with SRVCONVERT / CHARACTERSET (never NOSRVCONVERT, IBM
    INVREQ RESP2 80) may leave HOSTCODEPAGE out. FROM: IBM's LOCALCCSID default applies. DOCTOKEN: IBM says not to specify it,
    CICS reads the host code pages the document domain recorded; the model's documents are all created without HOSTCODEPAGE
    (DOCUMENT CREATE / INSERT refuse it), and IBM does not state that default, so it is ASSUMED the region's (register X37).
    A CONTAINER body is not covered: IBM names no default for it."""
    return ("FROM" in opts or "DOCTOKEN" in opts) and "NOSRVCONVERT" not in opts


def _pair(opts: dict) -> dict:
    """#6876: the code-page pair of a WEB SEND / WEB RECEIVE, the only options its refusal check reads."""
    return {o: opts[o] for o in ("CHARACTERSET", "HOSTCODEPAGE") if o in opts}


def _java_string(text: str) -> str:
    """A Java string literal of `text`."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


class WebCommands:
    """The web and document commands of `Cics` (det/cics.py), which defines the members declared below."""

    if TYPE_CHECKING:
        g: Any
        gp: Any
        generated: Any
        package: str
        region_used: bool
        passes_bytes: bool

        def __getattr__(self, name: str) -> Any:
            """The members `Cics` defines, for the type checker."""

    def dispatch_web(self, words: list[str], verb: str, key: str, opts: dict, ind: str) -> list[str] | None:  # noqa: ARG002
        """The web and document commands, or None for a command of another family."""
        if key in ("DOCUMENT CREATE", "DOCUMENT RETRIEVE"):  # #4769 (X33): the document handler
            return self.document(key, opts, ind)
        if key in ("WEB OPEN", "WEB CONVERSE", "WEB CLOSE"):  # #4767 (X35): CICS web support, HTTP client
            return self.web(key, opts, ind)
        if key == "WEB PARSE URL":  # #4767 (X36): a URL taken apart, pure
            return self.web_parse(key, opts, ind)
        if key == "WEB SEND":  # #4767 (X37): the response to the stated inbound request
            return self.web_send(key, opts, ind)
        if key in (
            "WEB EXTRACT",
            "EXTRACT WEB",
            "WEB RECEIVE",
            "WEB READ HTTPHEADER",
            "WEB WRITE HTTPHEADER",
            "WEB RETRIEVE",
        ) or key.startswith(
            ("WEB READ FORMFIELD", "WEB READ QUERYPARM", "WEB STARTBROWSE ", "WEB READNEXT ", "WEB ENDBROWSE ")
        ):  # #4767 / #4940 (X38), #4941 (X41)
            return self.web_request(key, opts, ind)
        if key == "EXTRACT TCPIP":  # #4972 (X38): the connection the run states
            return self.extract_tcpip(key, opts, ind)
        if key == "SOAPFAULT CREATE":  # register X84 (ASSUMED, #6492): SOAP fault event model
            return self.soapfault_create(key, opts, ind)
        return None

    def document(self, key: str, opts: dict, ind: str) -> list[str]:
        """DOCUMENT CREATE / DOCUMENT RETRIEVE (IBM CICS TS, EXEC CICS DOCUMENT CREATE, DOCUMENT RETRIEVE; register X33)
        on the task's documents (CicsTask). CREATE: an empty document, TEXT / BINARY(area) LENGTH(n) (the area's bytes,
        unchanged) or TEMPLATE(name) (the text the installed DOCTEMPLATE yields, as the run states it), its DOCTOKEN
        written on NORMAL only; LENGERR RESP2 1 (negative LENGTH), NOTFND RESP2 3 (no such template). RETRIEVE: the
        document INTO the area, at most MAXLENGTH bytes (rest of INTO left alone), LENGTH its length (the length it needs
        when truncated: LENGERR RESP2 2); NOTFND RESP2 1 (no such token); LENGERR RESP2 1 (MAXLENGTH below zero, no LENGTH).
        Without DATAONLY the same (ASSUMED, X33: the control information IBM does not lay out is taken as zero bytes).
        Every other option is refused by name by the spec entry (check_options); the rules that need the options together
        are the entry's groups."""
        g = self.g
        r = g.tmpname("doc")
        if not opts.get("DOCTOKEN"):
            raise CicsError(_msg(key, "required", "DOCTOKEN"))
        if key == "DOCUMENT CREATE":
            given = [o for o in ("TEXT", "BINARY", "TEMPLATE") if o in opts]
            if len(given) > 1:
                raise CicsError(_msg(key, "at_most_one", "TEXT"))
            for o in ("TEXT", "BINARY"):
                if o in opts and "LENGTH" not in opts:
                    raise CicsError(_msg(key, "requires", "TEXT"))
            if "LENGTH" in opts and not ("TEXT" in opts or "BINARY" in opts):
                raise CicsError(_msg(key, "requires", "LENGTH"))
            if "TEXT" in opts or "BINARY" in opts:
                area = _arg(opts["TEXT"] if "TEXT" in opts else opts["BINARY"])
                n = self.int_(_arg(opts["LENGTH"]))
                call = f"task.documentCreateData(DetCics.documentBytes({self.read_field(area)}, {n}), {n})"
            elif "TEMPLATE" in opts:
                template = self.name(_arg(opts["TEMPLATE"]))
                call = f"task.documentCreateTemplate({template}, CS)"
            else:
                call = "task.documentCreateEmpty()"
            return [f"{ind}CicsTask.DocumentCreated {r} = {call};",
                    f"{ind}if ({r}.resp() == 0) DetCics.putText({self.into_field(_arg(opts['DOCTOKEN']))}, {r}.doctoken(), CS);",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        for o in ("INTO", "MAXLENGTH"):
            if o not in opts:
                raise CicsError(_msg(key, "required", o))
        token = self.read_field(_arg(opts["DOCTOKEN"]))
        maxlength = self.int_(_arg(opts["MAXLENGTH"]))
        out = [f"{ind}CicsTask.DocumentData {r} = task.documentRetrieve(Cobol.text({token}, CS), {maxlength});",
               f"{ind}if ({r}.data() != null) DetCics.putDocument({self.into_field(_arg(opts['INTO']))}, {r}.data());"]  # fmt: skip
        if "LENGTH" in opts:  # (written after MAXLENGTH was read: ZECS gives both the same area)
            out.append(
                f"{ind}if ({r}.length() >= 0) "
                + g.store_into(self.ref(_arg(opts["LENGTH"])), f"BigDecimal.valueOf({r}.length())", False)
            )
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def web(self, key: str, opts: dict, ind: str) -> list[str]:
        """WEB OPEN / WEB CONVERSE / WEB CLOSE (IBM CICS TS, EXEC CICS WEB OPEN, WEB CONVERSE, WEB CLOSE; register X35) on
        the HTTP peers the run states (CicsTask.withHttpPeers). OPEN: HOST(value) HOSTLENGTH [PORTNUMBER] SCHEME, or
        URIMAP(name); the SESSTOKEN written on NORMAL only. CONVERSE: the request from METHOD, PATH / PATHLENGTH,
        URIMAP (this request's path, in place of PATH; #7525), QUERYSTRING / QUERYSTRLEN, FROM / FROMLENGTH and MEDIATYPE (each area's text and its length, checked by the
        task); on NORMAL or LENGERR 57 the response goes INTO (at most MAXLENGTH, INTO's length when omitted; MAXLENGTH
        read before TOLENGTH is written: zECS names one area for both), TOLENGTH, STATUSCODE, STATUSTEXT (the reason
        phrase's bytes) and MEDIATYPE (blank-padded to 56). CLOSE: NOTOPEN 27 for a token that is no open session's.
        Every other option is refused by name by the spec entry (check_options)."""
        g = self.g
        r = g.tmpname("web")
        if not opts.get("SESSTOKEN"):
            raise CicsError(_msg(key, "required", "SESSTOKEN"))
        if key == "WEB CLOSE":
            tok = self.value_text(_arg(opts["SESSTOKEN"]))  # #8058: IBM WEB CLOSE SESSTOKEN(data-value)
            return [f"{ind}int[] {r} = task.webClose({tok});", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
        if key == "WEB OPEN":
            if ("URIMAP" in opts) == ("HOST" in opts):
                raise CicsError(_msg(key, "one_of", "URIMAP"))
            if ("HOST" in opts) != ("HOSTLENGTH" in opts):
                raise CicsError(_requires(key, "HOST", "HOSTLENGTH"))
            if "HOST" in opts and "SCHEME" not in opts:
                raise CicsError(_requires(key, "HOST", "SCHEME"))
            for o in ("PORTNUMBER", "SCHEME"):
                if o in opts and "HOST" not in opts:
                    raise CicsError(_requires(key, "PORTNUMBER", "HOST").format(o))
            if "URIMAP" in opts:
                call = f"task.webOpenUrimap({self.name(_arg(opts['URIMAP']))})"
            else:
                host = self.value_text(_arg(opts["HOST"]))  # #8058: IBM WEB OPEN HOST(data-value)
                port = self.int_(_arg(opts["PORTNUMBER"])) if "PORTNUMBER" in opts else "0"
                call = (f"task.webOpenHost({host}, {self.int_(_arg(opts['HOSTLENGTH']))}, {port}, "
                        f"{'true' if 'PORTNUMBER' in opts else 'false'}, {self.int_(_arg(opts['SCHEME']))})")  # fmt: skip
            return [f"{ind}CicsTask.WebOpened {r} = {call};",
                    f"{ind}if ({r}.resp() == 0) DetCics.putText({self.into_field(_arg(opts['SESSTOKEN']))}, {r}.sesstoken(), CS);",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        bare = [f for f in METHOD_WORDS if f in opts]  # #7525: IBM's bare form of METHOD(cvda)
        if len(bare) + ("METHOD" in opts) != 1 or ("METHOD" in opts and not opts["METHOD"]):
            raise CicsError(_msg(key, "one_of", "METHOD"))
        if not opts.get("INTO"):
            raise CicsError(_msg(key, "required", "INTO"))
        for a, n in (("PATH", "PATHLENGTH"), ("QUERYSTRING", "QUERYSTRLEN"), ("FROM", "FROMLENGTH"),
                     ("STATUSTEXT", "STATUSLEN")):  # fmt: skip
            if (a in opts) != (n in opts):
                raise CicsError(_requires(key, a, n))
        if "URIMAP" in opts and ("PATH" in opts or "PATHLENGTH" in opts):  # IBM: PATH is not given with URIMAP
            raise CicsError(_msg(key, "at_most_one", "URIMAP"))
        if sum(o in opts for o in ("CLIENTCONV", "CLICONVERT", "NOINCONVERT", "NOOUTCONVERT", "NOCLICONVERT")) > 1:
            raise CicsError(_msg(key, "at_most_one", "CLIENTCONV"))
        if "CLIENTCONV" in opts:  # (its value changes nothing within the model, but it is read as IBM reads it)
            _arg(opts["CLIENTCONV"])

        def text(o: str) -> str:
            return f"Cobol.text({self.read_field(_arg(opts[o]))}, CS)" if o in opts else "null"

        def num(o: str, absent: str) -> str:
            return self.int_(_arg(opts[o])) if o in opts else absent

        def value(o: str) -> str:
            """#7959: IBM declares SESSTOKEN(data-value) and URIMAP(data-value) on WEB CONVERSE (CICS TS 6.x and 5.6,
            "EXEC CICS WEB CONVERSE"); a data-value is a sender and may be a constant ("Data-areas and data-values";
            "COBOL argument values": "For a data-value, you can also use a constant"). A data name keeps the area's
            text as before; a literal is read as its value instead of refused (Cics.value_text, #8058)."""
            return self.value_text(_arg(opts[o])) if o in opts else "null"

        method = str(CVDA[bare[0]]) if bare else num("METHOD", "0")
        into = _arg(opts["INTO"])
        call = (f"task.webConverse({value('SESSTOKEN')}, {value('URIMAP')}, {method}, {text('PATH')}, {num('PATHLENGTH', '0')}, "
                f"{text('QUERYSTRING')}, {num('QUERYSTRLEN', '0')}, {text('FROM')}, {num('FROMLENGTH', '0')}, "
                f"{text('MEDIATYPE')}, {num('MAXLENGTH', str(self.size(into)))}, {num('STATUSLEN', '-1')}, CS)")  # fmt: skip

        def received(area: str, data: str, what: str) -> str:
            """What a WEB CONVERSE received, at the area's start (the rest left alone); more bytes than the area holds
            refused (PastFrom): CICS writes the storage that follows it, which GnuCOBOL lays out unlike IBM's (X6)."""
            with self.receiving(what.endswith(" INTO")):
                f = self.field(area)
            return (f'{ind}    if ({data}.length > {f}.length()) throw new DetCics.PastFrom("{what} beyond its area: '
                    f'not modelled"); DetCics.put({f}, {data});')  # fmt: skip

        out = [f"{ind}CicsTask.WebResponse {r} = {call};", f"{ind}if ({r}.body() != null) {{",
               received(into, f"{r}.body()", "WEB CONVERSE INTO")]  # fmt: skip
        if "TOLENGTH" in opts:
            out.append(
                f"{ind}    "
                + g.store_into(self.ref(_arg(opts["TOLENGTH"])), f"BigDecimal.valueOf({r}.toLength())", False)
            )
        if "STATUSCODE" in opts:
            out.append(
                f"{ind}    "
                + g.store_into(self.ref(_arg(opts["STATUSCODE"])), f"BigDecimal.valueOf({r}.status())", False)
            )
        if "STATUSTEXT" in opts:
            out.append(received(_arg(opts["STATUSTEXT"]), f"{r}.statusText().getBytes(CS)", "WEB CONVERSE STATUSTEXT"))
        if opts.get("MEDIATYPE"):
            out.append(f"{ind}    DetCics.putText({self.into_field(_arg(opts['MEDIATYPE']))}, {r}.mediaType(), CS);")
        out.append(f"{ind}}}")
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def web_send(self, key: str, opts: dict, ind: str) -> list[str]:
        """WEB SEND (IBM CICS TS, EXEC CICS WEB SEND, server; register X37): CicsTask.webSend takes FROM's text and
        FROMLENGTH, MEDIATYPE's text, ACTION's value (0 when absent), STATUSCODE (-1), STATUSTEXT's text with STATUSLEN
        (-1: the whole area, ASSUMED) and the conversion flag; the response is recorded as WEB-SEND. Every option the
        spec entry does not model is refused by name (check_options)."""
        if sum(o in opts for o in ("FROM", "DOCTOKEN", "CONTAINER")) != 1:
            raise CicsError(_msg(key, "one_of", "FROM"))
        if "CHANNEL" in opts and "CONTAINER" not in opts:
            raise CicsError(_requires(key, "CHANNEL", "CONTAINER"))
        if "FROM" in opts and "FROMLENGTH" not in opts:
            raise CicsError(_requires(key, "FROM", "FROMLENGTH"))
        if "FROMLENGTH" in opts and "FROM" not in opts:
            raise CicsError(_requires(key, "FROMLENGTH", "FROM"))
        if "SRVCONVERT" in opts and "NOSRVCONVERT" in opts:
            raise CicsError(_msg(key, "at_most_one", "SRVCONVERT"))
        if "STATUSLEN" in opts and "STATUSTEXT" not in opts:
            raise CicsError(_requires(key, "STATUSLEN", "STATUSTEXT"))
        if "DOCSTATUS" in opts and "DOCTOKEN" not in opts:
            raise CicsError(_requires(key, "DOCSTATUS", "DOCTOKEN"))
        if (why := code_page_pair_refusal(_pair(opts), key, send_region_default(opts))) is not None:
            raise CicsError(why)

        def text(o: str) -> str:
            if o == "MEDIATYPE" and o in opts and (lit := _quoted(_arg(opts[o]))) is not None:
                return _java_string(lit)  # #6876: a literal media type (GTHECHO)
            if o in ("MEDIATYPE", "DOCTOKEN") and o in opts:  # #8058: IBM WEB SEND MEDIATYPE / DOCTOKEN(data-value)
                return self.value_text(_arg(opts[o]))
            return f"Cobol.text({self.read_field(_arg(opts[o]))}, CS)" if o in opts else "null"

        def num(o: str, absent: str) -> str:
            return self.int_(_arg(opts[o])) if o in opts else absent

        conv = 1 if "SRVCONVERT" in opts else 2 if "NOSRVCONVERT" in opts else 0
        r = self.g.tmpname("web")
        if "CONTAINER" in opts:  # #5037 (X37): the response is a container's data
            chan = self.name(_arg(opts["CHANNEL"])) if "CHANNEL" in opts else "null"
            call = (f"task.webSendContainer({chan}, {self.name(_arg(opts['CONTAINER']))}, {text('MEDIATYPE')}, "
                    f"{num('ACTION', '0')}, {num('STATUSCODE', '-1')}, {text('STATUSTEXT')}, {num('STATUSLEN', '-1')}, "
                    f"{conv}, CS)")  # fmt: skip
            return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
        if "DOCTOKEN" in opts:  # #4767 (X37): the response is a document the task created (DOCUMENT CREATE)
            call = (f"task.webSendDocument({text('DOCTOKEN')}, {text('MEDIATYPE')}, {num('ACTION', '0')}, "
                    f"{num('STATUSCODE', '-1')}, {text('STATUSTEXT')}, {num('STATUSLEN', '-1')}, {conv}, "
                    f"{num('DOCSTATUS', '0')}, CS)")  # fmt: skip
            return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
        frm = text("FROM")
        if "FROM" in opts and self.linkage_record(_arg(opts["FROM"])):  # #6839: an area set onto a larger block
            frm = f"DetCics.fromText({self.read_field(_arg(opts['FROM']))}, {num('FROMLENGTH', '0')}, CS)"
        call = (f"task.webSend({frm}, {num('FROMLENGTH', '0')}, {text('MEDIATYPE')}, {num('ACTION', '0')}, "
                f"{num('STATUSCODE', '-1')}, {text('STATUSTEXT')}, {num('STATUSLEN', '-1')}, {conv})")  # fmt: skip
        return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]

    def web_parse(self, key: str, opts: dict, ind: str) -> list[str]:
        """WEB PARSE URL (IBM CICS TS, EXEC CICS WEB PARSE URL; register X36): CicsTask.webParse takes the URL area's text
        and URLLENGTH apart; HOSTLENGTH / PATHLENGTH / QUERYSTRLEN are read before the pieces are written and set to
        each piece's length, SCHEMENAME is blank-padded to its area, PORTNUMBER is explicit or 80 / 443. On NORMAL only
        (an error leaves every area alone: ASSUMED). The pieces' areas are checked against the lengths by the task."""
        g = self.g
        for o in ("URL", "URLLENGTH"):
            if not opts.get(o):
                raise CicsError(_msg(key, "required", o))
        for a, n in (("HOST", "HOSTLENGTH"), ("PATH", "PATHLENGTH"), ("QUERYSTRING", "QUERYSTRLEN")):
            if (a in opts) != (n in opts):
                raise CicsError(_requires(key, a, n))
        r = g.tmpname("web")

        def length(n: str) -> str:
            return f"Integer.valueOf({self.int_(_arg(opts[n]))})" if n in opts else "null"

        def cap(a: str) -> str:
            return str(self.size(_arg(opts[a]))) if a in opts else "0"

        call = (f"task.webParse({self.value_text(_arg(opts['URL']))}, {self.int_(_arg(opts['URLLENGTH']))}, "
                f"{cap('SCHEMENAME')}, {length('HOSTLENGTH')}, {cap('HOST')}, {length('PATHLENGTH')}, {cap('PATH')}, "
                f"{length('QUERYSTRLEN')}, {cap('QUERYSTRING')})")  # fmt: skip
        out = [f"{ind}CicsTask.WebParsed {r} = {call};", f"{ind}if ({r}.resp() == 0) {{"]
        if "SCHEMENAME" in opts:
            out.append(f"{ind}    DetCics.putText({self.into_field(_arg(opts['SCHEMENAME']))}, {r}.scheme(), CS);")
        for area, ln, piece in (("HOST", "HOSTLENGTH", "host"), ("PATH", "PATHLENGTH", "path"),
                                ("QUERYSTRING", "QUERYSTRLEN", "query")):  # fmt: skip
            if area in opts:
                out.append(f"{ind}    DetCics.putText({self.into_field(_arg(opts[area]))}, {r}.{piece}(), CS);")
                out.append(
                    f"{ind}    "
                    + g.store_into(self.ref(_arg(opts[ln])), f"BigDecimal.valueOf({r}.{piece}().length())", False)
                )
        if "PORTNUMBER" in opts:
            out.append(
                f"{ind}    "
                + g.store_into(self.ref(_arg(opts["PORTNUMBER"])), f"BigDecimal.valueOf({r}.port())", False)
            )
        out.append(f"{ind}}}")
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def web_request(self, key: str, opts: dict, ind: str) -> list[str]:
        """The server reading the request it serves (IBM CICS TS, EXEC CICS WEB EXTRACT, WEB RECEIVE, WEB READ HTTPHEADER,
        WEB WRITE HTTPHEADER; register X38) on the request the run states (CicsTask.withHttpRequest). EXTRACT: each piece
        asked for, its length option read before it is written (the area's size is the cap); on NORMAL the pieces' bytes,
        their lengths, the port, SCHEME's CVDA and REQUESTTYPE's HTTPYES or HTTPNO. RECEIVE INTO: the body (at most MAXLENGTH) at
        INTO's start, LENGTH, MEDIATYPE blank-padded to 56. READ HTTPHEADER: the value at VALUE's start, VALUELENGTH.
        WRITE HTTPHEADER: the header recorded as WEB-HEADER. Every other option is refused by name (check_options)."""
        g = self.g
        r = g.tmpname("web")

        def req(o: str) -> str:
            if not opts.get(o):
                raise CicsError(_msg(key, "required", o))
            return _arg(opts[o])

        def text(o: str) -> str:
            return f"Cobol.text({self.read_field(req(o))}, CS)"

        def store(o: str, value: str) -> str:
            return f"{ind}    " + g.store_into(self.ref(_arg(opts[o])), f"BigDecimal.valueOf({value})", False)

        def put(area: str, data: str, what: str) -> str:
            """A piece at the area's start (the rest left alone); more bytes than the area holds refused (PastFrom)."""
            with self.receiving(what.endswith(" INTO")):
                f = self.field(area)
            return (f'{ind}    if ({data}.length > {f}.length()) throw new DetCics.PastFrom("{what} beyond its area: '
                    f'not modelled"); DetCics.put({f}, {data});')  # fmt: skip

        if (
            key == "WEB RETRIEVE"
        ):  # #4941 (X41): the DOCTOKEN of the last EVENTUAL document send, written on NORMAL only
            area = self.into_field(req("DOCTOKEN"))
            return [f"{ind}CicsTask.DocumentCreated {r} = task.webRetrieve();",
                    f"{ind}if ({r}.resp() == 0) DetCics.putText({area}, {r}.doctoken(), CS);",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        if key.startswith(
            ("WEB READ FORMFIELD", "WEB READ QUERYPARM", "WEB STARTBROWSE ", "WEB READNEXT ", "WEB ENDBROWSE ")
        ):
            return self.web_forms(key, opts, ind, text, req, store, put)

        def htext(o: str) -> str:
            """#6876: an HTTPHEADER name or WRITE's VALUE may be a literal, lowered as a Java string (its length is the
            area the lengths are checked against); READ's VALUE is written to, so it stays a data area."""
            lit = _quoted(req(o))
            return text(o) if lit is None else _java_string(lit)

        if key == "WEB WRITE HTTPHEADER":
            # #7525: the client form; #8058: IBM WEB WRITE HTTPHEADER SESSTOKEN(data-value)
            tok = f"{self.value_text(req('SESSTOKEN'))}, " if opts.get("SESSTOKEN") else ""
            call = f"task.webWriteHeader({tok}{htext('HTTPHEADER')}, {self.int_(req('NAMELENGTH'))}, {htext('VALUE')}, {self.int_(req('VALUELENGTH'))})"
            return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
        if key == "WEB READ HTTPHEADER":
            vl = req("VALUELENGTH")
            if _quoted(req("VALUE")) is not None:
                raise CicsError(f"{key} VALUE as a literal: it is written to, so a data area is required")
            call = (f"task.webReadHeader({htext('HTTPHEADER')}, {self.int_(req('NAMELENGTH'))}, {self.int_(vl)}, "
                    f"{self.size(req('VALUE'))})")  # fmt: skip
            return [f"{ind}CicsTask.WebHeader {r} = {call};", f"{ind}if ({r}.resp() == 0) {{",
                    put(req("VALUE"), f"{r}.value().getBytes(CS)", "WEB READ HTTPHEADER VALUE"),
                    *([] if vl.strip().isdigit() else [store("VALUELENGTH", f"{r}.value().length()")]), f"{ind}}}",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        if key == "WEB RECEIVE":
            if ("INTO" in opts) == ("SET" in opts) or not (opts.get("INTO") or opts.get("SET")):
                raise CicsError(_msg(key, "one_of", "INTO"))
            if "INTO" in opts and not opts.get("MAXLENGTH"):
                raise CicsError(_requires(key, "INTO", "MAXLENGTH"))
            if "SET" in opts and not opts.get("LENGTH"):
                raise CicsError(_requires(key, "SET", "LENGTH"))
            if "SRVCONVERT" in opts and "NOSRVCONVERT" in opts:
                raise CicsError(_msg(key, "at_most_one", "SRVCONVERT"))
            if (why := code_page_pair_refusal(_pair(opts), key)) is not None:
                raise CicsError(why)
            conv = 1 if "SRVCONVERT" in opts else 2 if "NOSRVCONVERT" in opts else 0
            nt = ", true" if "NOTRUNCATE" in opts else ""  # #7525
            if "SET" in opts and "NOTRUNCATE" in opts:
                raise CicsError(
                    f"{key} SET with NOTRUNCATE: the whole body is taken at once (IBM: NOTRUNCATE is for INTO), not modelled"
                )
            if "SET" in opts:  # #4771 (X47): the body in a new block of task storage the pointer addresses
                ptr = self.pointer(opts["SET"])
                most = self.int_(req("MAXLENGTH")) if opts.get("MAXLENGTH") else "Integer.MAX_VALUE"
                out = [f"{ind}CicsTask.WebReceived {r} = task.webReceive({most}, Integer.MAX_VALUE, {conv}{nt});",
                       f"{ind}if ({r}.body() != null) {{",
                       f"{ind}    DetCics.receivedBlock(task, {ptr}, {r}.body(), CS);"]  # fmt: skip
            else:
                into = req("INTO")
                call = f"task.webReceive({self.int_(req('MAXLENGTH'))}, {self.size(into)}, {conv}{nt})"
                out = [f"{ind}CicsTask.WebReceived {r} = {call};", f"{ind}if ({r}.body() != null) {{",
                       put(into, f"{r}.body().getBytes(CS)", "WEB RECEIVE INTO")]  # fmt: skip
            if "LENGTH" in opts:
                out.append(store("LENGTH", f"{r}.body().length()"))
            if "MEDIATYPE" in opts:
                out.append(f"{ind}    DetCics.putText({self.into_field(req('MEDIATYPE'))}, "
                           f'String.format("%-56s", {r}.mediaType()), CS);')  # fmt: skip
            out.append(f"{ind}}}")
            return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)
        pieces = (("HOST", "HOSTLENGTH", "host"), ("HTTPMETHOD", "METHODLENGTH", "method"),
                  ("HTTPVERSION", "VERSIONLEN", "version"), ("PATH", "PATHLENGTH", "path"),
                  ("QUERYSTRING", "QUERYSTRLEN", "query"))  # fmt: skip
        for a, n, _ in pieces:
            if (a in opts) != (n in opts):
                raise CicsError(_requires(key, a, n))

        def length(n: str) -> str:
            return f"Integer.valueOf({self.int_(_arg(opts[n]))})" if n in opts else "null"

        def cap(a: str) -> str:
            return str(self.size(_arg(opts[a]))) if a in opts else "0"

        call = "task.webExtract(" + ", ".join(f"{length(n)}, {cap(a)}" for a, n, _ in pieces) + ")"
        out = [f"{ind}CicsTask.WebExtracted {r} = {call};", f"{ind}if ({r}.resp() == 0) {{"]
        for a, n, piece in pieces:
            if a in opts:
                out.append(put(_arg(opts[a]), f"{r}.{piece}().getBytes(CS)", f"WEB EXTRACT {a}"))
                out.append(store(n, f"{r}.{piece}().length()"))
        if "PORTNUMBER" in opts:
            out.append(store("PORTNUMBER", f"{r}.port()"))
        if "SCHEME" in opts:
            out.append(store("SCHEME", f"{r}.scheme()"))
        if "REQUESTTYPE" in opts:
            out.append(store("REQUESTTYPE", f"{r}.requestType()"))
        out.append(f"{ind}}}")
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def extract_tcpip(self, key: str, opts: dict, ind: str) -> list[str]:
        """#4972 (register X38): EXTRACT TCPIP (IBM CICS TS, EXEC CICS EXTRACT TCPIP) over the connection the run states
        (CicsTask.withTcpip). CicsTask.extractTcpip takes each address / name area's length option (an area asked for whose
        length option is missing: 0, LENGERR RESP2 1) and its size; on NORMAL the bytes at each area's start (the rest left
        alone), the lengths, the address numbers, the IPv4 CVDA (300), the port and the SSL type's CVDA."""
        g = self.g
        r = g.tmpname("tcp")
        pieces = (("CLIENTADDR", "CADDRLENGTH", "clientAddr"), ("CLIENTNAME", "CNAMELENGTH", "clientName"),
                  ("SERVERADDR", "SADDRLENGTH", "serverAddr"), ("SERVERNAME", "SNAMELENGTH", "serverName"))  # fmt: skip
        for a, n, _ in pieces:
            if n in opts and a not in opts:
                raise CicsError(_requires(key, n, a))

        def length(a: str, n: str) -> str:
            if a not in opts:
                return "null"
            return f"Integer.valueOf({self.int_(_arg(opts[n]))})" if n in opts else "Integer.valueOf(0)"

        def cap(a: str) -> str:
            return str(self.size(_arg(opts[a]))) if a in opts else "0"

        def store(o: str, value: str) -> str:
            return f"{ind}    " + g.store_into(self.ref(_arg(opts[o])), f"BigDecimal.valueOf({value})", False)

        args = ", ".join(f"{length(a, n)}, {cap(a)}" for a, n, _ in pieces)
        flags = ", ".join(
            str(o in opts).lower() for o in ("CLIENTADDRNU", "SERVERADDRNU", "CLNTIPFAMILY", "SRVRIPFAMILY")
        )
        out = [
            f"{ind}CicsTask.TcpipExtracted {r} = task.extractTcpip({args}, {flags});",
            f"{ind}if ({r}.resp() == 0) {{",
        ]
        for a, n, piece in pieces:
            if a in opts:
                f = self.into_field(_arg(opts[a]))
                data = f"{r}.{piece}().getBytes(CS)"
                out.append(f'{ind}    if ({data}.length > {f}.length()) throw new DetCics.PastFrom("EXTRACT TCPIP {a} beyond '
                           f'its area: not modelled"); DetCics.put({f}, {data});')  # fmt: skip
                if n in opts:
                    out.append(store(n, f"{r}.{piece}().length()"))
        for o, value in (("CLIENTADDRNU", f"{r}.clientNu()"), ("SERVERADDRNU", f"{r}.serverNu()"), ("CLNTIPFAMILY", "300"),
                         ("SRVRIPFAMILY", "300"), ("PORTNUMNU", f"{r}.port()"), ("SSLTYPE", f"{r}.ssl()")):  # fmt: skip
            if o in opts:
                out.append(store(o, value))
        out.append(f"{ind}}}")
        return out + self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)

    def web_forms(self, key: str, opts: dict, ind: str, text, req, store, put) -> list[str]:
        """#4940 (register X38): WEB READ FORMFIELD / QUERYPARM and the WEB browse forms (IBM CICS TS, EXEC CICS WEB READ
        FORMFIELD, WEB READ QUERYPARM, WEB STARTBROWSE / READNEXT / ENDBROWSE HTTPHEADER, FORMFIELD, QUERYPARM) on the stated
        request (CicsTask.webReadParam / webStartBrowse / webReadNext / webEndBrowse). A read: the value at VALUE's start
        (cut to VALUELENGTH, LENGERR RESP2 5) and VALUELENGTH its whole length. READNEXT: the pair's name and value at the
        areas' starts and their whole lengths (also when cut, LENGERR RESP2 4 / 5)."""
        g = self.g
        r = g.tmpname("web")
        form, kind = key.split()[1], key.split()[2]
        ok = f"{ind}if ({r}.value() != null) {{"
        if form in ("READ", "STARTBROWSE") and (why := code_page_read_refusal(opts, key, kind)) is not None:
            raise CicsError(why)
        if form == "READ":
            # #8058: IBM WEB READ QUERYPARM(data-value) takes a constant. FORMFIELD's syntax says data-area; a constant
            # there is ASSUMED accepted (#8263, register X38), as the HTTPHEADER name of #6876
            name = self.value_text(req(kind))
            call = (f'task.webReadParam("{kind}", {name}, {self.int_(req("NAMELENGTH"))}, '
                    f"{self.int_(req('VALUELENGTH'))}, {self.size(req('VALUE'))})")  # fmt: skip
            return [f"{ind}CicsTask.WebParam {r} = {call};", ok,
                    put(req("VALUE"), f"{r}.value().getBytes(CS)", f"{key} VALUE"),
                    store("VALUELENGTH", f"{r}.length()"), f"{ind}}}",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        if form == "READNEXT":
            for o in (kind, "NAMELENGTH", "VALUE", "VALUELENGTH"):
                req(o)
            call = (f'task.webReadNext("{kind}", {self.int_(req("NAMELENGTH"))}, {self.size(req(kind))}, '
                    f"{self.int_(req('VALUELENGTH'))}, {self.size(req('VALUE'))})")  # fmt: skip
            return [f"{ind}CicsTask.WebNext {r} = {call};", f"{ind}if ({r}.name() != null) {{",
                    put(req(kind), f"{r}.name().getBytes(CS)", f"{key} {kind}"), store("NAMELENGTH", f"{r}.nameLength()"),
                    put(req("VALUE"), f"{r}.value().getBytes(CS)", f"{key} VALUE"),
                    store("VALUELENGTH", f"{r}.valueLength()"), f"{ind}}}",
                    *self.outcome(opts, f"{r}.resp()", f"{r}.resp2()", ind)]  # fmt: skip
        if form == "ENDBROWSE":
            return [f'{ind}int[] {r} = task.webEndBrowse("{kind}");', *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
        named = bool(opts.get(kind))  # STARTBROWSE
        if kind == "HTTPHEADER" and named:
            raise CicsError("WEB STARTBROWSE HTTPHEADER: a name to start at is not documented: not modelled")
        if named and not opts.get("NAMELENGTH"):
            raise CicsError(f"WEB STARTBROWSE {kind}(name) without NAMELENGTH (IBM: it is required with a name)")
        if "NAMELENGTH" in opts and not named:
            raise CicsError(f"WEB STARTBROWSE {kind} NAMELENGTH without a name")
        if named:
            call = f'task.webStartBrowse("{kind}", {text(kind)}, Integer.valueOf({self.int_(req("NAMELENGTH"))}))'
        else:
            call = f'task.webStartBrowse("{kind}", null, null)'
        return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]

    def soapfault_create(self, key: str, opts: dict, ind: str) -> list[str]:
        """EXEC CICS SOAPFAULT CREATE {CLIENT|SERVER|SENDER|RECEIVER} FAULTSTRING(area) [FAULTSTRLEN(n)]
        [DETAIL(area) DETAILLENGTH(n)] (IBM CICS TS; register X84, ASSUMED, oracle-unbacked, #6492)."""
        g = self.g
        r = g.tmpname("soap")
        codes = [c for c in ("CLIENT", "SERVER", "SENDER", "RECEIVER") if c in opts]
        if len(codes) != 1:
            raise CicsError(_msg(key, "one_of", "CLIENT"))
        if not opts.get("FAULTSTRING"):
            raise CicsError(_msg(key, "required", "FAULTSTRING"))
        if ("DETAIL" in opts) != ("DETAILLENGTH" in opts):
            raise CicsError(_requires(key, "DETAIL", "DETAILLENGTH"))
        fstr = self.value_text(_arg(opts["FAULTSTRING"]))
        flen = self.int_(_arg(opts["FAULTSTRLEN"])) if "FAULTSTRLEN" in opts else "-1"
        det = self.value_text(_arg(opts["DETAIL"])) if "DETAIL" in opts else "null"
        dlen = self.int_(_arg(opts["DETAILLENGTH"])) if "DETAILLENGTH" in opts else "-1"
        call = f'task.soapfaultCreate("{codes[0]}", {fstr}, {flen}, {det}, {dlen})'
        return [f"{ind}int[] {r} = {call};", *self.outcome(opts, f"{r}[0]", f"{r}[1]", ind)]
