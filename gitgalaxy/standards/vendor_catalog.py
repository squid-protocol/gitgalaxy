# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#11992: declarative catalog of mainframe vendor products and system runtimes.

A program that calls a vendor product ships only the load module; reporting it as a
missing application program misleads the estate owner into searching for source that
cannot be sent. This catalog maps known entry names and prefixes to their product,
purpose, suggested action, and documentation source URL.

Two rules govern every lookup:
  1. Estate first: a member present in the estate always wins over the catalog (a site
     may name its own program with a vendor-looking prefix). Callers must check estate
     resolution before calling `lookup_vendor`.
  2. Closed vocabulary: product names and notes come only from this module, so
     `gitgalaxy assess --redact` can report them without leaking customer identifiers.

No unverified clue belongs in `VENDOR_ENTRIES`: every entry must carry at least one
primary documentation URL confirming the program / prefix name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TypedDict

# Where a catalog rule applies.
APPLIES_TO = ("CALL", "EXEC PGM=", "copybook", "statement")

# Suggested actions for third-party vendor products (each is a suggestion for a person to confirm).
ACTIONS = ("replace", "stub", "retire", "ask the vendor")

# System / IBM runtime entries are not customer-supplied source and are excluded from completeness gaps.
SYSTEM_ACTION = "system"

# Valid COBOL / JCL member identifier characters for prefix matching.
_IDENT_TAIL = r"[A-Z0-9@#$]*"


@dataclass(frozen=True)
class CatalogEntry:
    """One declarative entry in the mainframe vendor / system catalog."""

    pattern: str
    match: str  # "exact" | "prefix"
    applies_to: tuple[str, ...]
    product: str
    purpose: str
    action: str
    sources: tuple[str, ...]
    tier: str = "vendor"  # "vendor" | "system"
    action_note: str = ""
    generated_code: bool = False
    model_note: str = ""
    copybook_family: str = ""
    jcl_utilities: tuple[str, ...] = ()

    def matches(self, name: str, context: str | None = None) -> bool:
        """True when `name` matches this entry's pattern and (if given) `context` is in `applies_to`."""
        if context is not None and context not in self.applies_to:
            return False
        upper = name.strip().upper()
        if not upper:
            return False
        if self.match == "exact":
            return upper == self.pattern
        if self.match == "prefix":
            if self.tier == "vendor":
                # A vendor prefix (e.g. `TIR...`) requires at least one trailing character.
                return upper.startswith(self.pattern) and len(upper) > len(self.pattern)
            return upper.startswith(self.pattern)
        return False


# ---------------------------------------------------------------------------
# Third-party vendor products (#11992). Every entry carries a verified source.
# ---------------------------------------------------------------------------
VENDOR_ENTRIES: tuple[CatalogEntry, ...] = (
    CatalogEntry(
        pattern="ADABAS",
        match="exact",
        applies_to=("CALL",),
        product="Adabas",
        purpose="Adabas database",
        action="replace",
        sources=("https://documentation.softwareag.com/adabas/azp843/pgmcard/adacall.htm",),
    ),
    CatalogEntry(
        pattern="DBNTRY",
        match="exact",
        applies_to=("CALL",),
        product="Datacom/DB",
        purpose="Datacom/DB database",
        action="replace",
        sources=(
            "https://knowledge.broadcom.com/external/article/22204/programming-data-areas-needed-when-execu.html",
        ),
    ),
    CatalogEntry(
        pattern="TIR",
        match="prefix",
        applies_to=("CALL",),
        product="CA Gen",
        purpose="CA Gen runtime (calling COBOL is probably generated)",
        action="ask the vendor",
        action_note="ask for the Gen model",
        generated_code=True,
        model_note="Calling COBOL looks CA Gen-generated; ask for the Gen model.",
        sources=(
            "https://community.broadcom.com/mainframesoftware/discussion/coolgen-functions-run-time-conversions-tir-in-cobol",
        ),
    ),
    CatalogEntry(
        pattern="DMBATCH",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="Connect:Direct",
        purpose="Connect:Direct file transfer",
        action="replace",
        sources=(
            "https://www.ibm.com/support/pages/node/1124043",
            "https://public.dhe.ibm.com/software/commerce/doc/mft/cdzos/52/cdZOSUserGuide_Book.pdf",
        ),
    ),
    CatalogEntry(
        pattern="DGADBATC",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="Connect:Direct",
        purpose="Connect:Direct file transfer",
        action="replace",
        sources=(
            "https://www.ibm.com/support/pages/node/1124043",
            "https://public.dhe.ibm.com/software/commerce/doc/mft/cdzos/52/cdZOSUserGuide_Book.pdf",
        ),
    ),
    CatalogEntry(
        pattern="EZTPA00",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="Easytrieve",
        purpose="Easytrieve reports",
        action="stub",
        action_note="stub or replace",
        sources=(
            "https://knowledge.broadcom.com/external/article/53365/instead-of-executing-ezt-or-eztcom-eztpa.html",
        ),
    ),
    CatalogEntry(
        pattern="FILEAID",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="File-AID",
        purpose="File-AID batch",
        action="retire",
        action_note="retire, unless a production job copies or edits data with it",
        sources=("https://docs.bmc.com/docs/bcfamvs/2101/examples-of-customer-uses-of-file-aid-batch-1340270074.html",),
    ),
)


# ---------------------------------------------------------------------------
# IBM / z/OS system runtimes, utilities, and copybooks.
# Existing name lists (`galaxy_ir._SYSTEM_PROGRAM`, `galaxy_ir._SYSTEM_COPYBOOK`,
# `job_flow._UTILITIES`, `gap_prevalence._COPYBOOK_FAMILIES`) derive from here.
# ---------------------------------------------------------------------------
_IBM_DFSMS_UTIL = "https://www.ibm.com/docs/en/zos/3.1.0?topic=utilities-dfsmsdfp"
_IBM_AMS = "https://www.ibm.com/docs/en/zos/3.1.0?topic=services-access-method-commands"
_IBM_DFSORT = "https://www.ibm.com/docs/en/zos/3.1.0?topic=dfsort"
_IBM_TSO = "https://www.ibm.com/docs/en/zos/3.1.0?topic=tsoe"
_IBM_LE = "https://www.ibm.com/docs/en/zos/3.1.0?topic=environment-language"
_IBM_CICS = "https://www.ibm.com/docs/en/cics-ts/6.x"
_IBM_DB2 = "https://www.ibm.com/docs/en/db2-for-zos/13"
_IBM_IMS = "https://www.ibm.com/docs/en/ims/15.4.0"
_IBM_MQ = "https://www.ibm.com/docs/en/ibm-mq/9.3?topic=reference-calls"
_IBM_COBOL = "https://www.ibm.com/docs/en/cobol-zos/6.4"
_IBM_HLASM = "https://www.ibm.com/docs/en/hla-and-tf/1.6"
_IBM_PLI = "https://www.ibm.com/docs/en/epfz/6.1"
_IBM_BINDER = "https://www.ibm.com/docs/en/zos/3.1.0?topic=management-program-binder"
_IBM_USS = "https://www.ibm.com/docs/en/zos/3.1.0?topic=services-bpxbatch"
_IBM_DFSMSDSS = "https://www.ibm.com/docs/en/zos/3.1.0?topic=dfsmsdss"
_IBM_DFSMShsm = "https://www.ibm.com/docs/en/zos/3.1.0?topic=dfsmshsm"
_IBM_COMM = "https://www.ibm.com/docs/en/zos/3.1.0?topic=server-communications"
_IBM_ISPF = "https://www.ibm.com/docs/en/zos/3.1.0?topic=ispf"
_IBM_SDSF = "https://www.ibm.com/docs/en/zos/3.1.0?topic=sdsf"
_IBM_SMF = "https://www.ibm.com/docs/en/zos/3.1.0?topic=facilities-smf-dump-programs"
_IBM_ICKDSF = "https://www.ibm.com/docs/en/zos/3.1.0?topic=ickdsf"
_IBM_ZFS = "https://www.ibm.com/docs/en/zos/3.1.0?topic=utilities-ioeagfmt"
_IBM_SPZAP = "https://www.ibm.com/docs/en/zos/3.1.0?topic=utilities-amaspzap"
_IBM_ZCON = "https://www.ibm.com/docs/en/zos-connect/3.0"
_IBM_CWT = "https://www.ibm.com/docs/en/zos/3.1.0?topic=toolkit-zos-client-web-enablement"
_SYNCSORT_DOC = "https://docs.precisely.com/docs/sftw/mfx/3.1/en-us/webhelp/mfx_prog_guide/index.html"

SYSTEM_ENTRIES: tuple[CatalogEntry, ...] = (
    CatalogEntry(
        pattern="IDCAMS",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM Access Method Services (IDCAMS)",
        purpose="VSAM and catalog administration utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_AMS,),
        tier="system",
        jcl_utilities=("IDCAMS",),
    ),
    CatalogEntry(
        pattern="IDC",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM Access Method Services",
        purpose="DFSMS access method services routines",
        action=SYSTEM_ACTION,
        sources=(_IBM_AMS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="IEB",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM DFSMSdfp Dataset Utilities",
        purpose="Sequential and partitioned dataset copy, compare, and update utilities",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSMS_UTIL,),
        tier="system",
        jcl_utilities=(
            "IEBCOPY",
            "IEBUPDTE",
            "IEBPTPCH",
            "IEBCOMPR",
            "IEBDG",
            "IEBEDIT",
            "IEBIMAGE",
            "IEBISAM",
            "IEBTCRIN",
        ),
    ),
    CatalogEntry(
        pattern="IEF",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM z/OS Allocation / JCL Utilities",
        purpose="z/OS dataset allocation utility (IEFBR14/IEFBR15)",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSMS_UTIL,),
        tier="system",
        jcl_utilities=("IEFBR14", "IEFBR15"),
    ),
    CatalogEntry(
        pattern="IEH",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM DFSMSdfp System Utilities",
        purpose="System catalog, VTOC, and move utilities",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSMS_UTIL,),
        tier="system",
        jcl_utilities=("IEHLIST", "IEHPROGM", "IEHMOVE"),
    ),
    CatalogEntry(
        pattern="IKJ",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM TSO/E",
        purpose="TSO/E terminal monitor program (IKJEFT01/1A/1B)",
        action=SYSTEM_ACTION,
        sources=(_IBM_TSO,),
        tier="system",
        jcl_utilities=("IKJEFT01", "IKJEFT1A", "IKJEFT1B", "IKJEFT1"),
    ),
    CatalogEntry(
        pattern="ICE",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM DFSORT",
        purpose="DFSORT and ICETOOL sort/merge utilities",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSORT,),
        tier="system",
        copybook_family="DFSORT product",
        jcl_utilities=("ICEMAN", "ICETOOL"),
    ),
    CatalogEntry(
        pattern="SORT",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM DFSORT / Sort",
        purpose="Mainframe sort/merge utility entry point",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSORT,),
        tier="system",
        jcl_utilities=("SORT", "SORTD"),
    ),
    CatalogEntry(
        pattern="DFSORT",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM DFSORT",
        purpose="IBM DFSORT sort/merge utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSORT,),
        tier="system",
    ),
    CatalogEntry(
        pattern="SYNCSORT",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="Syncsort MFX",
        purpose="Syncsort sort/merge utility",
        action=SYSTEM_ACTION,
        sources=(_SYNCSORT_DOC,),
        tier="system",
        jcl_utilities=("SYNCSORT",),
    ),
    CatalogEntry(
        pattern="IEW",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM Program Management Binder",
        purpose="z/OS linkage editor and binder",
        action=SYSTEM_ACTION,
        sources=(_IBM_BINDER,),
        tier="system",
        jcl_utilities=("IEWL", "HEWL", "IEWBLINK"),
    ),
    CatalogEntry(
        pattern="IGY",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM Enterprise COBOL",
        purpose="Enterprise COBOL compiler and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_COBOL,),
        tier="system",
        copybook_family="COBOL compiler product",
        jcl_utilities=("IGYCRCTL",),
    ),
    CatalogEntry(
        pattern="ASMA",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM High Level Assembler (HLASM)",
        purpose="HLASM assembler",
        action=SYSTEM_ACTION,
        sources=(_IBM_HLASM,),
        tier="system",
        jcl_utilities=("ASMA90", "IFOX00"),
    ),
    CatalogEntry(
        pattern="IBMZ",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM Enterprise PL/I",
        purpose="Enterprise PL/I compiler",
        action=SYSTEM_ACTION,
        sources=(_IBM_PLI,),
        tier="system",
    ),
    CatalogEntry(
        pattern="CEE",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM Language Environment (LE)",
        purpose="Language Environment callable services and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_LE,),
        tier="system",
        copybook_family="LE system",
    ),
    CatalogEntry(
        pattern="IGZ",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM COBOL Runtime (LE)",
        purpose="COBOL runtime services and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_LE,),
        tier="system",
        copybook_family="LE system",
    ),
    CatalogEntry(
        pattern="ILBO",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM OS/VS COBOL Runtime",
        purpose="OS/VS COBOL legacy runtime routines",
        action=SYSTEM_ACTION,
        sources=(_IBM_COBOL,),
        tier="system",
    ),
    CatalogEntry(
        pattern="DFH",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM CICS Transaction Server",
        purpose="CICS runtime, utilities, and system copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_CICS,),
        tier="system",
        copybook_family="CICS system",
        jcl_utilities=("DFHCSDUP", "DFHAUPLE"),
    ),
    CatalogEntry(
        pattern="DSN",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM Db2 for z/OS",
        purpose="Db2 runtime, batch utilities, and system copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_DB2,),
        tier="system",
        copybook_family="Db2 system",
        jcl_utilities=("DSNUTILB", "DSNTEP2", "DSNTEP4", "DSNTIAD", "DSNTIAUL"),
    ),
    CatalogEntry(
        pattern="SQLCA",
        match="prefix",
        applies_to=("copybook",),
        product="IBM Db2 for z/OS",
        purpose="Db2 SQL communication area copybook",
        action=SYSTEM_ACTION,
        sources=(_IBM_DB2,),
        tier="system",
        copybook_family="Db2 system",
    ),
    CatalogEntry(
        pattern="SQLDA",
        match="prefix",
        applies_to=("copybook",),
        product="IBM Db2 for z/OS",
        purpose="Db2 SQL descriptor area copybook",
        action=SYSTEM_ACTION,
        sources=(_IBM_DB2,),
        tier="system",
        copybook_family="Db2 system",
    ),
    CatalogEntry(
        pattern="DFS",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM IMS",
        purpose="IMS region controller, utilities, and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
        copybook_family="IMS system",
        jcl_utilities=("DFSRRC00",),
    ),
    CatalogEntry(
        pattern="IMS",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM IMS",
        purpose="IMS runtime entry points",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="DLI",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM IMS DL/I",
        purpose="IMS DL/I runtime and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
        copybook_family="IMS system",
    ),
    CatalogEntry(
        pattern="CBLTDLI",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM IMS DL/I",
        purpose="COBOL DL/I call interface",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="AIBTDLI",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM IMS DL/I",
        purpose="IMS Application Interface Block DL/I call interface",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="AIB",
        match="prefix",
        applies_to=("copybook",),
        product="IBM IMS DL/I",
        purpose="IMS Application Interface Block copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
        copybook_family="IMS system",
    ),
    CatalogEntry(
        pattern="PLITDLI",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM IMS DL/I",
        purpose="PL/I DL/I call interface",
        action=SYSTEM_ACTION,
        sources=(_IBM_IMS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="MQ",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM MQ",
        purpose="IBM MQ Message Queue Interface (MQI) calls",
        action=SYSTEM_ACTION,
        sources=(_IBM_MQ,),
        tier="system",
    ),
    CatalogEntry(
        pattern="CSQ",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM MQ",
        purpose="IBM MQ z/OS runtime, utilities, and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_MQ,),
        tier="system",
        copybook_family="MQ system",
    ),
    CatalogEntry(
        pattern="CMQ",
        match="prefix",
        applies_to=("copybook",),
        product="IBM MQ",
        purpose="IBM MQ COBOL copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_MQ,),
        tier="system",
        copybook_family="MQ system",
    ),
    CatalogEntry(
        pattern="ADR",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM DFSMSdss",
        purpose="DFSMSdss data movement, copy, dump, and restore utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSMSDSS,),
        tier="system",
        jcl_utilities=("ADRDSSU", "DFSMSDSS"),
    ),
    CatalogEntry(
        pattern="IRX",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM TSO/E REXX",
        purpose="TSO/E REXX runtime and batch interpreter (IRXJCL)",
        action=SYSTEM_ACTION,
        sources=(_IBM_TSO,),
        tier="system",
        jcl_utilities=("IRXJCL",),
    ),
    CatalogEntry(
        pattern="EZA",
        match="prefix",
        applies_to=("CALL", "EXEC PGM=", "copybook"),
        product="IBM Communications Server (TCP/IP Sockets)",
        purpose="z/OS TCP/IP sockets callable interface and copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_COMM,),
        tier="system",
        copybook_family="Sockets product",
        jcl_utilities=("FTP",),
    ),
    CatalogEntry(
        pattern="IOEAGFMT",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM zFS",
        purpose="z/OS File System aggregate formatting utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_ZFS,),
        tier="system",
    ),
    CatalogEntry(
        pattern="BPXBATCH",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM z/OS UNIX System Services",
        purpose="Batch utility to run z/OS UNIX shell commands or programs",
        action=SYSTEM_ACTION,
        sources=(_IBM_USS,),
        tier="system",
        jcl_utilities=("BPXBATCH",),
    ),
    CatalogEntry(
        pattern="AMASPZAP",
        match="prefix",
        applies_to=("CALL", "EXEC PGM="),
        product="IBM z/OS Service Aids (AMASPZAP)",
        purpose="Load module and dataset inspection/patching utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_SPZAP,),
        tier="system",
        jcl_utilities=("AMASPZAP",),
    ),
    CatalogEntry(
        pattern="ISP",
        match="prefix",
        applies_to=("copybook",),
        product="IBM ISPF",
        purpose="ISPF dialog manager copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_ISPF,),
        tier="system",
        copybook_family="ISPF product",
    ),
    CatalogEntry(
        pattern="ISR",
        match="prefix",
        applies_to=("copybook",),
        product="IBM ISPF",
        purpose="ISPF PDF copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_ISPF,),
        tier="system",
        copybook_family="ISPF product",
    ),
    CatalogEntry(
        pattern="BAQ",
        match="prefix",
        applies_to=("copybook",),
        product="IBM z/OS Connect",
        purpose="z/OS Connect API copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_ZCON,),
        tier="system",
        copybook_family="z/OS Connect product",
    ),
    CatalogEntry(
        pattern="HWT",
        match="prefix",
        applies_to=("copybook",),
        product="IBM z/OS Client Web Enablement Toolkit",
        purpose="z/OS HTTP/JSON toolkit copybooks",
        action=SYSTEM_ACTION,
        sources=(_IBM_CWT,),
        tier="system",
        copybook_family="z/OS client web toolkit product",
    ),
    CatalogEntry(
        pattern="SDSF",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="IBM SDSF",
        purpose="System Display and Search Facility batch utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_SDSF,),
        tier="system",
        jcl_utilities=("SDSF", "ISFAFD"),
    ),
    CatalogEntry(
        pattern="IFASMFDP",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="IBM SMF",
        purpose="SMF dataset dump utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_SMF,),
        tier="system",
        jcl_utilities=("IFASMFDP", "IFASMFDL"),
    ),
    CatalogEntry(
        pattern="ICKDSF",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="IBM ICKDSF",
        purpose="Device Support Facilities DASD utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_ICKDSF,),
        tier="system",
        jcl_utilities=("ICKDSF",),
    ),
    CatalogEntry(
        pattern="ARCCMD",
        match="exact",
        applies_to=("EXEC PGM=",),
        product="IBM DFSMShsm",
        purpose="DFSMShsm batch command utility",
        action=SYSTEM_ACTION,
        sources=(_IBM_DFSMShsm,),
        tier="system",
        jcl_utilities=("ARCCMD",),
    ),
)

ALL_ENTRIES: tuple[CatalogEntry, ...] = VENDOR_ENTRIES + SYSTEM_ENTRIES


# ---------------------------------------------------------------------------
# Closed vocabularies derived from VENDOR_ENTRIES (for assess schema / redaction).
# ---------------------------------------------------------------------------
class ProductMeta(TypedDict):
    product: str
    purpose: str
    action: str
    action_note: str
    generated_code: bool
    model_note: str
    sources: list[str]


def _product_meta() -> dict[str, ProductMeta]:
    out: dict[str, ProductMeta] = {}
    for entry in VENDOR_ENTRIES:
        if entry.product not in out:
            out[entry.product] = {
                "product": entry.product,
                "purpose": entry.purpose,
                "action": entry.action,
                "action_note": entry.action_note,
                "generated_code": entry.generated_code,
                "model_note": entry.model_note,
                "sources": list(entry.sources),
            }
        else:
            meta = out[entry.product]
            existing = meta["sources"]
            for url in entry.sources:
                if url not in existing:
                    existing.append(url)
            if entry.generated_code and not meta["generated_code"]:
                meta["generated_code"] = True
                meta["model_note"] = entry.model_note
    return out


VENDOR_PRODUCT_META: dict[str, ProductMeta] = _product_meta()
VENDOR_PRODUCTS: frozenset[str] = frozenset(VENDOR_PRODUCT_META)
GENERATED_CODE_PRODUCTS: frozenset[str] = frozenset(
    prod for prod, meta in VENDOR_PRODUCT_META.items() if meta["generated_code"]
)


def verb_to_context(verb: str | None) -> str | None:
    """Map an IR call verb (`CALL`, `EXEC PGM`, ...) to a catalog `applies_to` context."""
    v = (verb or "").strip().upper()
    if v == "CALL":
        return "CALL"
    if v in ("EXEC PGM", "EXEC PGM="):
        return "EXEC PGM="
    if v in ("COPY", "COPYBOOK"):
        return "copybook"
    if v == "STATEMENT":
        return "statement"
    return None


def lookup_vendor(name: str, context: str | None = None) -> CatalogEntry | None:
    """Match `name` against third-party `VENDOR_ENTRIES` for `context` (`CALL`, `EXEC PGM=`, `copybook`, `statement`).

    Callers MUST check whether `name` resolves to an estate member first (estate-first rule).
    """
    if not name:
        return None
    for entry in VENDOR_ENTRIES:
        if entry.matches(name, context):
            return entry
    return None


def system_program_prefixes() -> tuple[str, ...]:
    """Ordered prefixes/names for `galaxy_ir._SYSTEM_PROGRAM`."""
    return tuple(
        e.pattern
        for e in SYSTEM_ENTRIES
        if e.match == "prefix" and ("CALL" in e.applies_to or "EXEC PGM=" in e.applies_to)
    )


def system_program_regex() -> re.Pattern[str]:
    """Compiled regex matching IBM / z/OS system programs (derived from `SYSTEM_ENTRIES`)."""
    alts = "|".join(re.escape(p) for p in system_program_prefixes())
    return re.compile(rf"\A(?:{alts}){_IDENT_TAIL}$")


# The core runtime copybook prefixes that `galaxy_ir` treats as never-a-gap system copybooks.
_CORE_SYSTEM_COPYBOOK_FAMILIES = frozenset({"CICS system", "Db2 system", "MQ system", "IMS system", "LE system"})
_CORE_SYSTEM_COPYBOOK_EXCLUDE = frozenset({"AIB", "CSQ"})


def system_copybook_prefixes() -> tuple[str, ...]:
    """Ordered prefixes for `galaxy_ir._SYSTEM_COPYBOOK`."""
    return tuple(
        e.pattern
        for e in SYSTEM_ENTRIES
        if "copybook" in e.applies_to
        and e.copybook_family in _CORE_SYSTEM_COPYBOOK_FAMILIES
        and e.pattern not in _CORE_SYSTEM_COPYBOOK_EXCLUDE
    )


def system_copybook_regex() -> re.Pattern[str]:
    """Compiled regex matching runtime-supplied system copybooks (derived from `SYSTEM_ENTRIES`)."""
    alts = "|".join(re.escape(p) for p in system_copybook_prefixes())
    return re.compile(rf"\A(?:{alts}){_IDENT_TAIL}$")


# Exact JCL utility program names (derived from `SYSTEM_ENTRIES`, consumed by `job_flow._UTILITIES`).
JCL_UTILITIES: frozenset[str] = frozenset(u for e in SYSTEM_ENTRIES for u in e.jcl_utilities)


def copybook_families() -> tuple[tuple[tuple[str, ...], str], ...]:
    """Ordered `(prefixes, family_label)` table for `tests/tools/gap_prevalence.py`."""
    # Group contiguous / related system copybook prefixes preserving existing family labels.
    order = (
        (("DFH",), "CICS system"),
        (("SQLCA", "SQLDA", "DSN"), "Db2 system"),
        (("CMQ",), "MQ system"),
        (("DLI", "AIB"), "IMS system"),
        (("CEE", "IGZ"), "LE system"),
        (("CSQ",), "MQ system"),
        (("DFS",), "IMS system"),
        (("ISP", "ISR"), "ISPF product"),
        (("EZA",), "Sockets product"),
        (("ICE",), "DFSORT product"),
        (("IGY",), "COBOL compiler product"),
        (("BAQ",), "z/OS Connect product"),
        (("HWT",), "z/OS client web toolkit product"),
    )
    by_pat = {e.pattern: e.copybook_family for e in SYSTEM_ENTRIES if "copybook" in e.applies_to and e.copybook_family}
    for prefixes, fam in order:
        for p in prefixes:
            if by_pat.get(p) != fam:
                raise AssertionError(f"vendor_catalog copybook family mismatch for {p}: {by_pat.get(p)!r} != {fam!r}")
    return order


COPYBOOK_FAMILIES: tuple[tuple[tuple[str, ...], str], ...] = copybook_families()
