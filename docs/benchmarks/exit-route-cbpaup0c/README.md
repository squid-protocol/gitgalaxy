---
description: "Worked exit-route example on CardDemo CBPAUP0C: live cobolrt quirk telemetry, simplification report, plain-Java refactor, and full 14-run GnuCOBOL equivalence proof."
---
# CBPAUP0C: cobolrt exit-route worked example

[GitGalaxy](../../../README.md) / [docs](../../README.md) / **benchmarks/exit-route-cbpaup0c**

See also: [The cobolrt exit route](../../cobolrt_exit_route.md).

This worked example demonstrates the `#4716` `cobolrt` exit route on a real burned-estate program: **CardDemo `CBPAUP0C`** (`tests/equivalence/carddemo-cbpaup0c`), an IMS BMP batch program that walks the `DBPAUTP0` pending-authorization database (`PAUTSUM0` / `PAUTDTL1`), computes authorization age in Julian `YYDDD` days, deletes expired details and emptied summaries, and takes IMS checkpoints.

## 1. Live telemetry collected

Running the committed deterministic port (`tests/equivalence/carddemo-cbpaup0c/port/service/Cbpaup0cService.java`) against the corpus IMS database (`22` roots, `202` children) with zero code changes via `-Dcobolrt.telemetry.dump=...` produced:

```json
{
  "RT-CBL-COMPARE-FIGURATIVE": 2,
  "RT-CBL-MOVE-SAME-ZONED-SHAPE": 2,
  "RT-NUM-BINARY-BYTE-ORDER": 1242,
  "RT-NUM-PACKED-SIGN": 325
}
```

Key findings from `tests/tools/cobolrt_exit_report.py` (`format: cobolrt-exit-route/1`):

- **1,571 total rule hits** across 4 exercised rules.
- **Quirk that fired — keep `cobolrt`:** `RT-CBL-COMPARE-FIGURATIVE` fired **2 times** (in `1000-INITIALIZE`, lines 368 and 373, where `P-CHKP-FREQ` and `P-CHKP-DIS-FREQ` are compared against `LOW-VALUES`). The report marks all 11 comparison call sites as **keep `cobolrt`**.
- **Quirks that never fired (0 hits) — safe to simplify:** `RT-NUM-TRUNC-BINARY`, `RT-NUM-NONDIGIT-ARITHMETIC`, `RT-NUM-NONDIGIT-GET-SIGN`, `RT-NUM-NONDIGIT-COMPARE`, `RT-CBL-MOVE-NONDIGIT`, `RT-NUM-ZONED-OVERPUNCH`, `RT-CBL-ZERO-DIVISOR-NAN`, and `RT-CBL-OSVS-INTERMEDIATE-ALIGN`. The report flags **28 of 39** scanned call sites as safe plain-Java simplification candidates.

## 2. Simplifications applied (`Cbpaup0cService.simplified.java`)

Guided strictly by the report's 0-hit evidence:

1. **Date-difference arithmetic (`4000-CHECK-IF-EXPIRED`, `p7`)** — replaced `Cobol.zoned(...)`, `Cobol.binary(...)`, and `BigDecimal.valueOf(...)` wrappers with plain Java `long` arithmetic:

   ```java
   // Before (cobolrt truncation wrappers):
   BigDecimal v7 = D99999.subtract(Cobol.num(f57_PA_AUTH_DATE_9C, CS));
   f5_WS_AUTH_DATE = Cobol.zoned(v7, 5, 0, false, false, CS);
   BigDecimal v8 = Cobol.num(f4_CURRENT_YYDDD, CS).subtract(f5_WS_AUTH_DATE);
   f7_WS_DAY_DIFF = Cobol.binary(v8, 4, true, false, CS);
   if (BigDecimal.valueOf(f7_WS_DAY_DIFF).compareTo(Cobol.num(f6_WS_EXPIRY_DAYS, CS)) >= 0) {

   // After (plain Java long):
   long authDate = 99999L - Cobol.num(f57_PA_AUTH_DATE_9C, CS).longValueExact();
   long currentYyddd = Cobol.num(f4_CURRENT_YYDDD, CS).longValueExact();
   f7_WS_DAY_DIFF = currentYyddd - authDate;
   if (f7_WS_DAY_DIFF >= Cobol.num(f6_WS_EXPIRY_DAYS, CS).longValueExact()) {
   ```

2. **Working-storage counters (`WS-NO-SUMRY-READ`, `WS-NO-SUMRY-DELETED`, `WS-NO-DTL-READ`, `WS-NO-DTL-DELETED`)** — lifted from byte-backed `Field.binary(...)` + `Cobol.store(..., Cobol.receiverNum(...).add(D1), false, CS)` to plain Java `long` counters (`wsNoSumryRead++`, `wsNoSumryDeleted++`, `wsNoDtlRead++`, `wsNoDtlDeleted++`), keeping a small `formatSigned8(long)` helper only for COBOL's `DISPLAY` format.
3. **`RETURN-CODE`** — lifted from `Field.binary` + `Cobol.move(D16, f87_GG_RETURN_CODE, CS)` to `private int returnCode;`.
4. **Deliberately kept in `cobolrt`:** `Cobol.compareFigurative(..., Figurative.LOW_VALUES, CS)` and `Cobol.compare(...)` were left untouched because `RT-CBL-COMPARE-FIGURATIVE` fired in telemetry.

## 3. Guard tests to keep

Per the report's `test_to_keep` guidance, retain boundary checks verifying that:
- `PA-AUTH-DATE-9C`, `CURRENT-YYDDD`, and `WS-EXPIRY-DAYS` are valid integers within their COBOL `PICTURE` digit limits (no high-order truncation).
- Summary/detail counts stay below `10^8` (`PIC S9(8) BINARY`).

## 4. Proof verdict and readability delta

Re-proved against the GnuCOBOL oracle via:

```bash
python tests/tools/equivalence.py run carddemo-cbpaup0c \
  --port <dir-containing-service/Cbpaup0cService.java>
```

- **Verdict:** **PROVED** across all **14 runs** (baseline + all 13 fault runs: `debug-on`, `card-defaults`, `nothing-expires`, `expiry-abend`, `gn-error`, `gnp-error`, `dlet-detail-error`, `chkp-error`, `debug-expiry-abend`, `checkpoint-display-compare`, `checkpoint-freq-compare`, `expiry-not-numeric`, `declined-expired`).
- **Outputs:** `183/183` IMS `DBPAUTP0` records equal, `12/12` `SYSOUT` lines equal, `15/16` paragraphs and `39/40` branches covered.

| Metric | Before (`Cbpaup0cService.java`) | After (`Cbpaup0cService.simplified.java`) | Change |
|---|---:|---:|---:|
| Total `Cobol.*` calls | 96 | 73 | -24% |
| `Cobol.store` / `zoned` / `binary` / `receiverNum` | 22 | 8 | -64% |
| `Cobol.displayText` calls | 24 | 14 | -42% |
| Byte-backed `Field` declarations | 31 | 26 | -16% |
| `BigDecimal.valueOf(...)` wrappers | 5 | 0 | -100% |
