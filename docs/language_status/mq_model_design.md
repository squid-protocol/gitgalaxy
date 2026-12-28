# MQ model design: batch MQ, the connection model and MQ structures (#4514, #7065)

Design only. No engine, translator or runtime code changes with this note. Owner OK 2026-12-09: design slice only, no
engine build.

## 1. Where the model stands

The CICS-side model exists (register W1-W9; `gitgalaxy/standards/mq.py`; `det/mq.py`;
`det/cobolrt/mq/QueueManager.java`; the oracle's `tests/equivalence/mq/ggmq.c`). It models MQOPEN, MQGET (destructive),
MQPUT, MQPUT1 and MQCLOSE **from a CICS program**, Hconn `MQHC_DEF_HCONN`, one queue manager, local queues the case
states (W3), the CICS task's unit of work (W5). Every other MQI call is in `mq.UNMODELLED`, a translation hole named
with its reason (W6). The Warlords level estate (#7065) plants batch MQ and the other verbs with stand-in copybooks
(W9); the first-time run is measured once, then support slices start (`mainframe-evidence-policy.md`, rule 5).

IBM is the reference (rule 1); GnuCOBOL plus `ggmq.c` is the instrument, never z/OS. All page numbers are IBM MQ 9.4
"Developing Applications Reference" (`ibm-manuals/mq94.refdev.txt`).

## 2. What is modelled in a build (the order is section 5)

### 2.1 The connection: MQCONN, MQDISC, batch Hconn
IBM text (MQCONN, p. 635): "On z/OS, CICS applications do not have to issue this call ... However, the MQCONN and
MQDISC calls are still accepted from CICS applications." So a CICS program may call them; today they are holes (W6).
For batch: "For z/OS batch and TSO, only queue managers that reside on the same system as the application are
connectable", and the nonshared handle's scope on z/OS batch is "the task (excluding subtasks of the task)" (Table 580).

Modelled:
- `MQCONN(QMgrName, Hconn, CompCode, Reason)`: QMgrName is the case's one queue manager (blank = the default, which the
  case states); any other name returns `MQRC_Q_MGR_NAME_ERROR` (2058), as W3 does for an unknown object (the slice reads IBM's reason list for MQCONN to confirm the code before building). Hconn is a deterministic
  handle (extends W4: handles 1, 2, 3 ...), the value is an assumption, never IBM's.
- A second MQCONN on a live connection returns `MQCC_WARNING` / `MQRC_ALREADY_CONNECTED` (2002), the same handle
  (MQCONN usage, "completion code MQCC_WARNING and reason code MQRC_ALREADY_CONNECTED when it connects to the same
  queue manager").
- `MQDISC(Hconn, CompCode, Reason)`: "If an MQDISC call is issued when the connection still has objects open ... the
  queue manager closes those objects, with the close options set to MQCO_NONE" (MQDISC usage 1, p. 659); Hconn is then
  undefined on z/OS (the model sets it to MQHC_UNUSABLE_HCONN or leaves it, **a stated assumption**; IBM: "undefined").
- Every MQOPEN / MQGET / MQPUT / MQPUT1 / MQCLOSE / MQCMIT / MQBACK with an Hconn that is not a live handle:
  `MQRC_HCONN_ERROR` (2018). Under CICS the default handle stays valid without MQCONN (W6).
- MQCONNX: only `MQCNO_NONE`-class options and CNO version 1; every other option, the client-binding fields and the
  CD structure are refused by name (section 3). One failing call is modelled: a connection-tag option below MQCNO version 3
  answers 2046 (register W12).

### 2.2 The batch unit of work: MQCMIT, MQBACK, MQDISC and run end
IBM text: MQCMIT "On z/OS, the call is used only by batch programs (including IMS batch DL/I programs)"; MQBACK likewise
("Messages put as part of a unit of work are deleted; messages retrieved as part of a unit of work are reinstated").
This is the batch counterpart of W5. Modelled:
- Gets and puts under `MQGMO_SYNCPOINT` / `MQPMO_SYNCPOINT` join one **queue-manager-coordinated local unit of work**
  ("specify the MQPMO_SYNCPOINT or MQGMO_SYNCPOINT option on the first MQPUT, MQPUT1, or MQGET call", MQBEGIN usage 1,
  p. 608). MQCMIT makes puts visible and gets final; MQBACK deletes puts and reinstates gets, BackoutCount counted as in W5.
- MQDISC with an open unit of work: "the queue manager issues the MQCMIT call on behalf of the application. The unit of
  work is committed if possible, and backed out if not" (MQDISC usage 2a). Normal end without MQDISC on z/OS: "the actions
  described in note 2a occur" (usage 2b), i.e. committed. Abnormal end without MQDISC: usage 2c is read in the build
  slice and recorded as its own register row; until read, an abend with an open unit of work is **refused by name**
  (the case stops on both sides), not assumed.
- `MQCC_WARNING` `MQRC_BACKED_OUT` (2003) and `MQRC_OUTCOME_PENDING` (2124) on MQCMIT: the model returns neither
  (no failing resource manager exists in it); a case that needs them is refused, listed in section 3.
- **`CALL 'SRRCMIT'` / `CALL 'SRRBACK'`** (RRS, the pair a batch program linked with `CSQBRSTB` uses; #11508, register W11)
  end the same local unit of work as MQCMIT / MQBACK, with no Hconn and no MQ event. Their one fullword return code, set to
  0, is **assumed**. Under CICS they are a translation hole (`RRS_CALLS`, `gitgalaxy/standards/mq.py`).

### 2.3 MQ structures (the "MQ structures" of the level)
Today's stand-ins are the version-1 layouts of MQOD, MQMD, MQGMO, MQPMO and the modelled constants (W1). To cover the
structures the Warlords plants use, the build slices add, each from the IBM field tables and each as a register row:
- **MQCNO** (version 1) for MQCONNX; **MQBO** is NOT built (MQBEGIN refused, section 3).
- **MQMD versions 1 and 2** (GroupId, MsgSeqNumber, Offset, MsgFlags, OriginalLength): only when the level plants them;
  a put reads them only through MsgFlags (W16); MQGET of a grouped or segmented message and the grouping options stay refused.
- **MQSD / MQSO, MQCBD, MQSTS, MQPD / MQIMPO / MQSMPO message properties**: layouts are written as stand-in copybooks so
  the programs *scan and translate*, but the verbs that consume them stay refused (section 3). A structure alone never
  earns an "executed-equivalent" claim.
- Rule for every stand-in: written from the public field table, never IBM's copybook (rule 6); `MQLONG` stays a
  fullword BINARY item, COMP-5 a hole (W6); StrucId, Version and every field the model gives meaning to are checked at
  call time, a bad StrucId is `MQRC_MD_ERROR` / `MQRC_OD_ERROR` as IBM lists it, not a crash.

### 2.4 Scan-side (engine, not the model)
MQ calls from batch COBOL are scanned as ordinary CALLs today. The build adds a fact (not a score) listing, per
program, the MQI verbs called, the queue names that are literals, and whether the program is batch or CICS
(`add-fact-channel`). That feeds the "interface contracts" part of the #4514 epic (inventory of queues at the estate
boundary) and the evidence report's MQ row.

## 3. What stays ASSUMED, and what stays REFUSED, by name

ASSUMED (stated in the register, judged against the model, not z/OS):
- The queue manager's name, CCSID, queues and their contents are case facts; MSGDLVSQ / DEFPRTY / DEFPSIST as in W3 (the
  W3 contradiction on the MSGDLVSQ default is open and not widened here).
- Handle values (W4); Hconn after MQDISC; the pinned put clock (W8); a get with WAIT on an empty queue ends at once
  with 2033 because no producer runs during the task (W2), which is also the batch rule.
- One batch task, one connection at a time per Hconn; no subtasks (Table 580 scope).

REFUSED by name (a translation hole or a stop on both sides; no model is built on assumptions alone, rule 8):

| Call or feature | Reason, with the IBM text read |
|---|---|
| **MQBEGIN** (and MQBO) | IBM's MQBEGIN starts a unit "coordinated by the queue manager, and that can involve external resource managers"; those are "defined in the queue manager configuration file" (usage 5), a distributed-platform mechanism. The text read gives **no z/OS statement** for MQBEGIN, so there is no IBM z/OS behaviour to model against. Stays refused (owner OK 2026-12-09). |
| **MQSTAT** (and MQSTS) | The call's text (p. 754) gives asynchronous-put, reconnection and reconnection-error status; reconnection types are "only valid for client connections" (a client is out of scope). z/OS statements: the CICS default Hconn, and the call-names table lists stubs `CSQBSTAT` (batch), `CSQCSTAT` (CICS, TS 3.2+) and `MQSTAT` (IMS) (W9, 2026-12-15). Asynchronous puts (`MQPMO_ASYNC_RESPONSE`) are themselves unmodelled, so there is nothing to report. `MQSTAT_TYPE_ASYNC_ERROR` on a version 1 MQSTS is modelled with zero counts (#11407, register W6); the reconnection types stay refused. |
| MQCB / MQCTL | Asynchronous consumption: under MQOP_START callbacks run on a system thread; under MQOP_START_WAIT (the CICS way) on the calling thread (W17). Neither oracle has it, and no burned program gets as far as a delivery (W17), so no evidence level covers it. Registration, suspension, the control calls, their failures and delivery to a consumer registered by name are in both models (assumed from IBM's documentation) and the translator emits both verbs (W6, #11607). |
| MQSUB / MQSUBRQ (other shapes) | Modelled (register W18): a z/OS batch, non-durable subscription to a managed queue and its retained publication. Durable, resumed, altered and unmanaged subscriptions, wildcards, selectors and CICS stop by name; the reason codes are tabled in W18. |
| MQINQ / MQSET (other shapes) | Object attributes; the model answers only what the MQSA programs read: MQINQ of the modelled attributes (W13) and MQSET of selector 6 as a failed call (W6). Every other selector stops the run by name. |
| Message handles and properties (MQCRTMH that succeeds, MQDLTMH, MQSETMP, MQINQMP, MQDLTMP, MQMHBUF, MQBUFMH) | Only a failing MQCRTMH is modelled: a StrucId other than `CMHO` is 2461 and Hmsg is left alone (batch; W6, W19). No burned program reaches a successful handle; the rest is refused by name. |
| SRRCMIT / SRRBACK return codes other than 0; RRS units of work with another resource manager | Only the local MQ unit of work is modelled (register W11). Under CICS the calls are a translation hole. |
| MQRC_BACKED_OUT / MQRC_OUTCOME_PENDING / mixed outcome from MQCMIT | Need a failing second resource manager; none modelled. |
| Remote, alias, permanent dynamic and cluster queues (a model queue makes temporary dynamic queues, W3); ObjectQMgrName; client connections; shared handles; MQCNO handle-share and reconnect options; connection to a queue sharing group | W3 / W6 refusals extended to MQCONNX. |
| Message grouping and segmentation beyond puts by MsgFlags (W16), MQGMO_CONVERT beyond the no-op (W7), report options, expiry, MAXDEPTH / MAXMSGL | Unchanged from W3 / W7. |
| Abend with an open batch unit of work (until usage 2c is read) | Refused, section 2.2. |

Burned-estate rule (`mainframe-evidence-policy.md`, rule 2): the burned CICS programs name no MQCONN, MQCONNX, MQDISC or
any other verb (W6, `test_no_burned_program_is_batch_mq`). **Batch MQ has no burned consumer.** Therefore the batch
model is proven on estate-crucible Warlords programs only after the owner burns that estate (rule 2 names the burned
list; Warlords is a level estate, rule 5, "development data" after its first run). Until then batch MQ is
**scan-and-translate evidence only**; no case is written for a non-burned census repo.

## 4. Evidence levels the model supports (rule 1)
The ladder is reported with counts, never "proven": translated (whole / holes / refused, with the table in section 3 as
the reasons), executed-equivalent (cases, scenarios, diffs), paragraph and branch coverage, the assumptions of section 3
relied on, and the residual risk (the oracle is GnuCOBOL plus `ggmq.c`). A program that calls a refused verb (even
unreached) is not proven (rule 4's callee rule applied to verbs: a hole anywhere on the path caps the level).

## 5. Build slices (each at most 5 hand-written files; order matters)

1. **Level first-time run** (infra, estate-crucible, no engine): measure scan + translate of Warlords once, record the
   numbers and date in its README; this is the baseline the later slices are judged against (rule 5).
2. **Connection verbs in the models**: MQCONN / MQDISC / Hconn validity (`standards/mq.py`, `det/mq.py`,
   `QueueManager.java`, `ggmq.c`, `test_det_mq.py`) with the register rows W10 (connection) and the W6 edit.
3. **Batch unit of work**: MQCMIT / MQBACK, MQDISC and normal-end commit (the same model files, a register row W11 that
   cites usage notes 1 and 2 of MQBEGIN and MQDISC; reads usage 2c for the abend rule).
4. **MQCONNX with MQCNO v1**: the structure's stand-in copybook, the option check, the refusals of section 3, tests.
5. **MQ structure stand-ins** (MQMD v2, MQCNO, MQSD, MQSTS, MQPD, MQCBD): copybooks written from the field tables, the
   scan fact `mq_verbs` per program (`add-fact-channel`, its own PR if over the file cap), register row.
6. **Equivalence case(s)** for a batch MQ program, only once the owner burns a program that uses it (policy rule 2).
7. **Evidence report row** for MQ levels and the interface-contract inventory of queues (the #4514 part 3), counts only.
8. **Verbs left refused**: a test that pins each section 3 row to its reason (extends
   `test_every_other_mqi_verb_is_refused_by_name_with_its_reason`), so a verb cannot leave the refused set silently.

MQSUB and MQSUBRQ (W18), MQINQ and MQSET (W6, W13) were built for the MQSA programs that call them.

## 6. Open IBM-text reads before slices 2-3
- MQDISC usage 2c (abnormal end) and the MQCONN usage notes 6 (z/OS batch / IMS connect rules) are read in slice 2 / 3.
- The DEFINE QLOCAL page (MSGDLVSQ / DEFPRTY / DEFPSIST defaults) is not in the local manuals (W3's open item).
- The z/OS reason code for an MQ call on an Hconn after MQDISC is not read; slice 2 reads it or refuses the case.

## 7. Level-estate structure overlays (#11412, register W9)
Slices 2-5 of section 5 are built (W10-W13), so the batch model exists. What kept Warlords (estate-crucible `MQSA`) from
running on it was layout: the estate's own `MQSMD` / `MQSOD` / `MQSGMO` / `MQSPMO` are not IBM's version-1 structures, and
the models refuse any other StrucId. Measured at HEAD, the translator already takes MQSAGET, MQSAPUT, MQSAINQ, MQSADYN and
MQSAREP whole, and MQSASET with one MQSET hole, since closed (overlays for the estate's `MQSCNO` and `MQSTM` members came later). The fix is
`tests/equivalence/mq/mqsa_overlays/`: the estate's field names over IBM's layout, used as a case's only copy_dirs (a member held
by two directories is `CopyAmbiguous`). Cases and L2-L4 for those programs followed, MQSASET last.

**Repo-local copy_dirs (#11412).** A case's `copy_dirs` were read as `corpus / d`, always relative to the corpus clone, so a case
could not name `tests/equivalence/mq/mqsa_overlays`. An entry `@repo/<path>` now resolves to that path under this repository, through
the one resolver `equivalence_common.copy_dir` that every tool reading `copy_dirs` (or `db2.include_dirs`) calls;
`test_copy_dirs_repo_form_11412.py` fails a tool that joins them to the corpus again.

**MQSET (#11412).** MQSASET's comment says it inhibits puts, but its one selector is 6, which the model's MQINQ reads as
`MQIA_DEF_PRIORITY`, and it opens with `MQOO_SET`. IBM's MQSET page (9.4, Table 1) lists only `MQIA_DIST_LISTS`,
`INHIBIT_GET`, `INHIBIT_PUT`, the four `TRIGGER_*` integers and `MQCA_TRIGGER_DATA` as settable ("No other attributes can
be set using this call"), and names no reason code for another selector. The owner ruled (2026-12-21) that the call fails
with `MQRC_SELECTOR_ERROR` 2067 and sets nothing: an inference, not IBM text (register W6). That one shape is modelled and
translated; `test_mqsaset_plants_a_selector_ibm_does_not_list_as_settable_so_mqset_fails_it` pins it. MQSASET is the only
MQSA program that calls MQSET. Its case proves on 4 runs (1/1 paragraphs, 5/6 branches); the sixth arm, the call
succeeding, is stated infeasible on the same inference.

**Put-family cases (#11412).** MQSABKO (MQPUT under syncpoint, then MQBACK) and MQSADYN (the five MQI verb names held in data items, so
every call is a dynamic `CALL`) run on the batch model and the MQSA overlays with no model change: each case proves on 4 runs at L4 (MQSABKO 1/1 paragraphs, 6/6
branches; MQSADYN 2/2, 6/6). MQSARRS calls `SRRCMIT` / `SRRBACK` (RRS, section 2.2): its case proves on 4 runs at L4 (1/1 paragraphs, 6/6 branches). MQSADLQ runs over the `MQSDLH` overlay. MQSACNX has an MQSCNO overlay and proves its failing
connect (below).

**MQSAINQ (#11412).** It inquires `MQIA_CURRENT_Q_DEPTH` (3) and `MQIA_MAX_Q_DEPTH` (15). The model answered the first and refused the
second; it now answers the second from a per-queue `max_depth` the case states (`Q <name> <prio> <pers> <maxdepth>` in mq.cfg, both twins),
and still refuses it on a queue that states none (no source gives an installation's MAXDEPTH) or whose stated max is below its current
depth. `MQPUT` does not enforce MAXDEPTH (`MQRC_Q_FULL` is not modelled). The case proves on 5 runs at L4 (1/1 paragraphs, 6/6 branches).

**MQSATMC: a raw LINKAGE image (#11412).** A trigger monitor starts MQSATMC with the 732-byte MQTMC2 as its one parameter, with no halfword
length; a PARM is at most 100 bytes and is length-prefixed, so the case's `parm` cannot be it. A `parm` written `hex:<hex>` is now the
LINKAGE record itself: the COBOL driver passes the bytes as they are (`equivalence.raw_linkage_lines`), and the det port copies them to the
record (`program.py`, `_RAW_LINKAGE_PROGRAMS`) for the programs listed there (MQSATMC, MQSACB2, MQSACB3); every other program is written as a PARM as before, so no existing
port moves (a size test alone moved 45 CBSA / CardDemo ports, so the list is opt-in). The model never reads an MQTMC2: the image is data (queue and queue-manager names), so no model change. The `MQSTMC2` overlay is the
estate's names over IBM's MQTMC2 version 2 layout. That a z/OS trigger monitor passes the structure in this form is the IBM-documented shape
and is ASSUMED, not calibrated. MQSACB2 and MQSACB3 are entered by MQCB with several USING records, so their `parm` is one hex run per record,
in USING order, joined by `|` (`equivalence.raw_linkage_images`): Hconn, MQMD, MQGMO, the buffer and the MQCBC. That the
queue manager passes these five in this form is ASSUMED.

**Message marks (#11412, register W15).** MQSAMRK marks a message for its own handle and browses on to the next unmarked one; MQSACOP
opens with `MQOO_CO_OP` and marks for the cooperating set. Both twins model the five MQGMO mark options and `MQOO_CO_OP`; each case
runs equivalent at L4 (MQSAMRK 4/4 paragraphs, 10/10 branches, 6 runs; MQSACOP 3/3, 8/8, 5 runs).

**Group members and segments (#11412, register W16).** MQSAP1G puts two group members with MQPUT1 and MQSASEG puts an order as two
segments, then one message that allows segmentation; each sets `MsgFlags` in a version-2 MQMD, without logical order. Their cases
(7 and 6 runs) are equivalent with every live paragraph run (3/3) and every net branch taken (10/10). The warnings 2049, 2241 and
2242 are planned for MQPUT1 only.

MQSAGRP puts a group of three under `MQPMO_LOGICAL_ORDER`, where the model numbers the group (register W16); `est-mqsa-mqsagrp` is its case. MQSASGB leaves the second segment's flag off, takes the 2242 path and backs out; `est-mqsa-mqsasgb` is its case.

**Every MQSA program has a case (#11412, #11609).** MQSA has 38 programs and all 38 have one. MQSASUB and MQSASRQ were the last:
`est-mqsa-mqsasub` and `est-mqsa-mqsasrq` subscribe over the `MQSSD` overlay, whose topic string has VSLength 64, and both
models read its trailing blanks as part of the topic (register W18, **assumed**).
MQSACBK was blocked until #11607: its MQCB passes an Operation the verb does not have, so `est-mqsa-mqsacbk` proves the failing call.
MQSACBF likewise: `est-mqsa-mqsacbf` proves its failing MQCB (the overlay declares its FUNCTION-POINTER as PROCEDURE-POINTER, register W9).
MQSACNX too: it sets a connection-tag option in a version-2 MQCNO, so `est-mqsa-mqsacnx` proves the failing MQCONNX (register W12; 2046 inferred).
MQSASTA (#11407): `MQSTAT` of the asynchronous put status is modelled (register W6), and `est-mqsa-mqsasta` proves it over
the `MQSST` overlay. The put counts are zero, since no put here is asynchronous.
MQSAMHB, MQSAMHG, MQSAPMH and MQSAPRP (#11809): their MQCRTMH fails, so their cases prove that failing call.

No burned program outside MQSA reads MQSUB or MQSUBRQ.

**Dynamic queues (#11412, register W3).** MQSAMDL opens a model queue for its reply queue and closes it with `MQCO_DELETE`.
A case states the model (`"model": "temporary"`) and both models make a temporary dynamic queue from it. MQSAMDL moves
`MQS-ODM-DYNQNAME`, still `'ORDREP.*'`, to the request's ReplyToQ: IBM returns the made name in ObjectName and leaves
DynamicQName, so the request names no queue. The case records that; it is the estate's code. `est-mqsa-mqsamdl` proves
on 6 runs (3/3 paragraphs, 6/6 branches).

**Availability and match options (#11412, register W16).** MQSAGST gets a whole group or logical message
(`ALL_MSGS_AVAILABLE`, `ALL_SEGMENTS_AVAILABLE`) and MQSAAVL matches on group and sequence number, then gets outside
logical order inside a group. `est-mqsa-mqsagst` (3/3 paragraphs, 14/14 branches) and `est-mqsa-mqsaavl` (5/5, 14/14) are
their cases, 7 runs each.

**The core four (#11412, checklist c8d2ce27, 2026-12-20).** MQSAGET (4 fault runs), MQSAPUT (4) and MQSAINQ (4) hold batch-model cases at L4
(#11504, #11511, #11535); `test_the_core_mqsa_programs_hold_a_batch_mq_case_with_stated_fault_runs` pins each case's overlay-only copy_dirs,
batch mode and stated fault runs. MQSASET is the fourth, with 3 fault runs. Evidence
levels are read from the evidence report, never from this page.
