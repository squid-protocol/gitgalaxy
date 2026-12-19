# CardDemo operating cycle (S4 step 1, #11324, part of #8888)

Evidence level: hand-wired first cut. Every leg is proven COBOL-vs-Java by its own existing case; the wiring between
legs is `tests/tools/s4_cycle.py`'s, not a job case's and not read from the JCL. The oracle is GnuCOBOL plus our stub,
not z/OS. Burned estate only (CardDemo).

## Design note

**Nightly chain** (#8878, proven as one job case in `tests/equivalence/jobs/carddemo-nightly.json`): POSTTRAN (CBTRN02C)
-> INTCALC (CBACT04C) -> TRANBKP -> COMBTRAN -> CREASTMT -> TRANIDX.

**What the batch touches that the online side also touches** (shared VSAM, from the cases' dataset lists):

| Dataset | Batch | Online |
|---|---|---|
| TRANSACT (KSDS) | POSTTRAN writes; TRANBKP / COMBTRAN / CREASTMT / TRANIDX read | COTRN01C / COTRN00C read; COTRN02C, COBIL00C write |
| ACCTDAT (KSDS) | POSTTRAN and INTCALC read and REWRITE | COACTVWC reads; COACTUPC and COBIL00C REWRITE |
| TCATBAL, CARDXREF | POSTTRAN, INTCALC read (POSTTRAN writes TCATBAL) | COBIL00C / COTRN02C read XREF |

**Online shape.** Pseudo-conversational: each screen is one task that ends in `RETURN TRANSID COMMAREA`, and CardDemo's
case harness runs one task per scenario, each from the case's seed. A LINK chain does not occur between these programs
(`carddemo-*-linked` cases are menu / sign-on only).

**Smallest cycle touching both sides** (batch writes, online reads): POSTTRAN then COTRN01C (one task: look up one
transaction). **The cycle run here is one step longer so the hand-off runs both ways:**

1. POSTTRAN (batch): 264 daily transactions posted, 41 rejected.
2. COTRN01C (online, transaction CT01): a posted id shows the batch's record (carrying the batch's process timestamp); a
   rejected id, which IS in CardDemo's shipped seed, is "Transaction ID NOT found", so the data really came from the batch.
3. COBIL00C (online, CB00): account 1's balance 1288.10 (posted by the batch) is shown, then paid: TRANSACT gets a new
   record and ACCTDAT's balance is REWRITten to zero.
4. INTCALC (batch): reads the ACCTDAT the online payment wrote and the TCATBAL POSTTRAN wrote: account 1's balance goes
   0 -> 14.5 (record digits `00000000145`, interest on the zeroed balance), where the batch alone gives 1288.10 plus interest.

Data is handed over once: each leg's COBOL-side output (`TRANFILE.out`, `ACCTFILE.out`, `TCATBALF.out`, the CICS
scenario's post-task `files/` dataset) becomes the next leg's dataset `input` on both sides.

Run: `eval "$(python tests/tools/equivalence_env.py --shell)"; python tests/tools/s4_cycle.py run --work <scratch>`
(about 50 s).

## Result

All four legs prove: POSTTRAN (RC 4 / 4, ACCTFILE 50, TCATBALF 100, TRANFILE 264, DALYREJS 41 records equal), COTRN01C
(2 scenarios, COBOL and Java facade, 3/3 events each), COBIL00C (2 scenarios, 3/3 and 4/4 events, facade too), INTCALC
(RC 0 / 0, ACCTFILE 50, TRANSACT 50 records, SYSOUT 302 lines equal).

## First break at each hand-off

| Hand-off | First break, by name |
|---|---|
| Batch -> online (POSTTRAN TRANFILE -> COTRN01C TRANSACT) | Job harness: `check_job` refuses "a cics step is not modelled in a job case" (`equivalence_job.py`). Not a data break: hand-wired, the bytes carry and both sides agree. |
| Online -> batch (COBIL00C ACCTDAT -> INTCALC ACCTFILE) | Same refusal. The CICS case holds the post-task file per scenario only (`scenarios/<name>/files/`), so the hand-over reads it from the COBOL side's scenario directory by path; nothing hands a CICS task's datasets to the next step. |
| Online -> online (a sequence of screens) | Not run: each scenario starts from the case's seed, so a second task does not see the first task's writes (COBIL00C's "show-balance" then "pay" are two seeds). The pseudo-conversational sequence across tasks is not carried by the harness. |
| Both sides, one hand-over | The Java side is given the COBOL side's bytes (the same claim as the job harness's feeds). No break. |

Not yet in the cycle: online TRANSACT writes (COBIL00C's new record) reaching TRANBKP / COMBTRAN / CREASTMT, and
COTRN02C / COACTUPC as writers.

## Next slices

- A job-case step kind for a CICS case (one task per step, datasets fed in and left out), so the wiring leaves the script.
- Carry the TRANSACT COBIL00C wrote through TRANBKP, COMBTRAN and TRANIDX.
- Wire from the JCL (S3, #8886) rather than from the script.
