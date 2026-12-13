# Cross-Customer Readiness Feedback Loop (#4727)

Customers and internal trial runs can share anonymised `gitgalaxy assess` reports (`gitgalaxy-assess/1`) without
exposing source code. `gitgalaxy aggregate` (`gitgalaxy/tools/readiness/aggregate.py`) validates every report and
aggregates them — optionally alongside the committed burned-estate and census gap-prevalence summaries — into a single
demand-ranked backlog so real estate demand decides what GitGalaxy learns next.

## Sharing format (no source, optional redaction)

A customer runs the offline scanner locally (see [`docs/assess.md`](assess.md)):

```sh
gitgalaxy assess /path/to/estate --redact --out report.json
# Or with a stable site key so repeat runs after upgrades can be compared:
gitgalaxy assess /path/to/estate --redact --redact-key-file site.key --out report.json
```

The shared artifact is the `gitgalaxy-assess/1` JSON file:

| Property | Guarantee |
|---|---|
| **No source text** | `schema.project()` admits only closed-vocabulary feature names, gap classes, era tells, and counts; `schema.validate()` re-checks every field before anything is written (exit 3 on any violation). |
| **Optional redaction** | `--redact` replaces every program path (`P-<12 hex>`) and copybook name (`C-<12 hex>`) with an HMAC-SHA256 label. Without `--redact-key-file`, the key is random and discarded so labels cannot be linked across runs. |
| **Zero-identifier aggregation** | `gitgalaxy aggregate` runs offline (`offline.install()`), validates every incoming report with `schema.validate()` (refusing invalid or hand-edited files with exit 2), and strips all program names, copybook names, source filenames, redacted labels (`P-...` / `C-...`), and input file paths from the aggregated output. |

For proof-level blockers beyond translate-only readiness (`L2–L4`), the companion anonymised format is
`blocker_report.anon.json` (see [`docs/language_status/blocker_report_schema.md`](language_status/blocker_report_schema.md)).

## Aggregation tool

```sh
# Aggregate one or more customer / trial assess reports (offline, read-only)
gitgalaxy aggregate customer1.json customer2.json --out backlog.json --summary-md backlog.md

# Combine customer assess reports with the burned + census gap-prevalence summaries
gitgalaxy aggregate customer1.json \
    --prevalence tests/fixtures/gap_prevalence/summary.json \
                 tests/fixtures/gap_prevalence/census_summary.json \
    --exclude-source-defects \
    --out backlog.json --summary-md backlog.md
```

(The same command runs via `python -m gitgalaxy.tools.readiness.aggregate ...`.)

- **Schema:** outputs `gitgalaxy-assess-aggregate/1` JSON (`sources`, `totals`, `eras`, `copybook_gap_summary`,
  `backlog`, `features`, `other`) and an optional Markdown report (`--summary-md`).
- **Two-part Markdown layout:** leads with an **Executive Summary** (`whole / total` percentage, actionable vs
  non-actionable rule counts, era distribution), puts **Actionable Backlog (Translator & Runtime Gaps)** first with a
  column legend, and separates **Non-Actionable: Source Defects & Refused Inputs** below.
- **Ranking:** backlog rows are ordered by `programs` blocked across all estates, then `estates` affected, then `only`
  (sole blocker keeping a program from translating whole), then `one_away` (1 of 2 blockers), then rule name.
- **Filtering:** `--exclude-source-defects` omits non-actionable rows (`named source defect` and `refused by name`,
  Rules 8 & 10 in `.claude/rules/mainframe-evidence-policy.md`) from both JSON and Markdown.

## Worked example: burned estates + census corpora

Aggregating the 6 burned estates (`tests/fixtures/gap_prevalence/summary.json`, 129 programs) together with the 9
census corpora (`tests/fixtures/gap_prevalence/census_summary.json`, 39 programs — opaque `census-<hash>` aggregates,
zero census source inspected):

```sh
gitgalaxy aggregate \
    --prevalence tests/fixtures/gap_prevalence/summary.json \
                 tests/fixtures/gap_prevalence/census_summary.json \
    --out /tmp/worked_backlog.json \
    --summary-md /tmp/worked_backlog.md
```

Verbatim Markdown output:

> ### Executive Summary
>
> - **Translation readiness:** `139 / 168` (`82.7%`) whole (`29` not whole)
> - **Distinct blocking rules:** `8` actionable translator/runtime gaps, `11` source defects / refused inputs
> - **Programs by era:** Era 1: `10`, Era 2: `92`, Era 3: `16`, Era 4: `30`, Unclassified: `20`
>
> ### Actionable Backlog (Translator & Runtime Gaps)
>
> | Rule | Estates | Programs | Only | One away | Status | Owner |
> |---|---:|---:|---:|---:|---|---|
> | `missing copybook: z/OS Connect product` | 1 | 2 | 2 | 0 | unknown | #7709 |
> | `<name> ADDRESS OF <name>: not an item of <name> or LINKAGE` | 1 | 1 | 0 | 0 | not modelled | #8059 (CICS) |
> | `CEEHDLR: registering an LE user condition handler is not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 (LE) |
> | `CEEHDLU: unregistering an LE user condition handler is not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 (LE) |
> | `EXEC CICS SOAPFAULT CREATE` | 1 | 1 | 0 | 0 | not modelled | #8059 (CICS) |
> | `SET TO ENTRY: procedure / function pointers are not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 (LE) |
> | `callee refused: <source>: the PICTURE N (…) is not modelled (…): the translator reads...` | 1 | 1 | 0 | 0 | not modelled | #4272 |
> | `callee refused: LE recovery point: SERVICE LABEL (…): the resume point after <name>,...` | 1 | 1 | 0 | 0 | not modelled | #8062 (LE) |
>
> *`Only`: sole blocker keeping a program from translating whole. `One away`: 1 of 2 blockers on a program.*

The remaining 11 rules (source defects and refused non-COBOL/layout inputs, e.g. `text past column 72`, missing clone
copybooks, ISPF screens) are placed in the **Non-Actionable: Source Defects & Refused Inputs** section below, or omitted
altogether with `--exclude-source-defects`.

## Process: how aggregated demand feeds issue priorities

1. **Validate and aggregate.** Drop every new customer or trial `gitgalaxy-assess/1` JSON into a local intake folder
   (never committed to the repo) and run `gitgalaxy aggregate ... --exclude-source-defects --summary-md backlog.md`.
2. **Triage by class before scheduling work:**
   - **Actionable translator/runtime gaps (`not modelled` / `unknown`):** ranked by total `programs` blocked across
     estates, then `estates` breadth, then `only` unlocks. A rule that blocks programs in multiple customer estates
     outranks a single-estate edge case.
   - **`named source defect` (Rule 10) and `refused by design` (Rule 8):** stay out of the engineering backlog unless an
     IBM manual citation is refuted or an oracle becomes available.
   - **Product copybook frontiers (Rule 6, e.g. MQ, z/OS Connect):** tracked as frontier work rather than clone defects.
3. **Route to owners and `#4710` (`cobolrt`) priorities:**
   - Match each top rule to its standing owner (`#8059` CICS, `#8060` Db2, `#8062` LE, `#4893` IMS, `#4272` COBOL data
     types) or open a new issue when no owner exists (deduplicated per construct, as in `blocker_estate_feed.py queue`).
   - Any rule requiring a new Java runtime primitive (COBOL numeric/string semantics, CICS/LE/VSAM runtime surface) feeds
     the `#4710` (`cobolrt`) priority queue in the same demand order so runtime work unblocks the highest-demand
     customer estates first.
4. **Verify burn-down after each release.** Customers using `--redact-key-file` can re-run `gitgalaxy assess` on the new
   release and re-share the report; re-running `gitgalaxy aggregate` shows the dropped rules and newly whole programs
   without source ever leaving the customer site.
