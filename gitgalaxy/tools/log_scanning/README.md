# Log scanning and PII leak detection

[GitGalaxy](../../../README.md) / [gitgalaxy](../../README.md) / [tools](../README.md) / **log_scanning**

This folder holds two standalone streaming scanners for large log files: a keyword search and a PII detector.

`log_scanner.py` (CLI: `log-scanner`; deprecated alias: `terabyte-log-scanner`) searches for keywords and prints time-series histograms. `pii_leak_hunter.py`
finds and masks exposed PII. Neither uses the GitGalaxy scanning engine. A production log or a database
dump can run to tens or hundreds of gigabytes, too large to load into memory or index for a single search.

## How they work

Both scripts open the target file in binary mode and process it line by line in a single pass. Neither
reads the whole file into memory or builds an index. Search patterns are compiled as byte regexes, so
a line that matches nothing costs one regex check and no UTF-8 decode. A line is decoded to text only
after something in it matches. Both tools take a timestamp from each matching line (ISO-style or
syslog-style `Mon DD HH`) and bucket hits by hour into an ASCII histogram printed in the terminal.

## `log_scanner.py`: keyword search across a log

Streams a log file looking for one or more keywords and reports the hours in which each one appeared.

```bash
python log_scanner.py /path/to/app.log -k PGM_BILLING PGM_SHIPPING
```

`--input_state ir_state.json` reads the keywords from the `analysis.known_programs` array of a
GitGalaxy IR state file. Program names that static extraction found in the source can then be searched
for in a runtime log without retyping them.

**Output**, written next to the input file (or to `--out <dir>`):
- `<name>_results.txt`: every matching line, unmodified.
- `dynamic_telemetry.json`: a small sidecar with per-keyword hit counts.

## `pii_leak_hunter.py`: exposed PII detection and masking

Streams a log file or data dump looking for a fixed set of PII patterns. Visa and Mastercard
card numbers and AWS API keys (`AKIA`/`ASIA`/`AGPA`/`AIDA`/`AROA`/`AIPA` prefixes) are always
checked. National identifiers come in region packs, all on by default (#3832):

| Pack | Identifier | Guard against ordinary numbers |
|---|---|---|
| `us` | US Social Security number | `ddd-dd-dddd` shape |
| `iban` | IBAN (any country) | ISO 13616 mod-97 check |
| `uk` | UK National Insurance number (NINO) | HMRC prefix/suffix letter rules |
| `in` | Aadhaar (India) | Verhoeff check digit |
| `br` | CPF (Brazil) | both mod-11 check digits |
| `nl` | BSN (Netherlands) | 11-proof, and `BSN`/`burgerservicenummer` on the same line |

```bash
python pii_leak_hunter.py /path/to/dump.log
python pii_leak_hunter.py /path/to/dump.log --regions us,iban   # cards/AWS plus two packs
```

Every matching line is masked before it is written. The raw PII is never written to disk, only a
redacted stand-in (the last 4 digits of a card, SSN or national ID; the first and last 4 characters
of an AWS key). The evidence log shows that a leak happened and where, without a second copy of the data.

**Output**, written next to the input file (or to `--out <dir>`):
- `<name>_pii_leak_evidence.log`: one masked line per hit, prefixed with which category
  matched (`[VISA]`, `[MASTERCARD]`, `[AWS_KEY]`, `[SSN]`, and for the region packs `[IBAN]`, `[NINO]`, `[AADHAAR]`, `[CPF]`, `[BSN]`).

The summary line also reports throughput (GB/s or MB/s).

## Example run

Output from a small synthetic log containing one Visa number, one SSN, and one AWS key (license banner
and per-hit histograms trimmed):

```bash
$ python pii_leak_hunter.py sample_app.log
```
```text
[COMPLETE] Processed sample_app.log in 0.00 seconds.
Processing Velocity: 1.18 MB/s
Redacted Evidence Log: sample_app_pii_leak_evidence.log
```

The evidence log it wrote:

```text
[VISA] 2026-08-01T09:12:04 INFO  Payment attempt with card VISA-MASKED-1111 for order 5521
[SSN] 2026-08-01T10:03:23 INFO  User SSN on file: XXX-XX-9999 flagged for manual review
[AWS_KEY] 2026-08-01T10:15:40 INFO  AWS credential loaded: AKIA-XXXX-MNOP
```

The original numbers exist only in memory, for the single line being processed.
