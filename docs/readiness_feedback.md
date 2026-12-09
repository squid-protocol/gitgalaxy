# Cross-Customer Readiness Feedback Loop (#4727)

Customers and internal trial runs can share anonymised `gitgalaxy assess` reports (`gitgalaxy-assess/1`) without
exposing source code. `gitgalaxy/tools/readiness/aggregate.py` validates every report and aggregates them — optionally
alongside the committed burned-estate and census gap-prevalence summaries — into a single demand-ranked backlog so real
estate demand decides what GitGalaxy learns next.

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
| **Zero-identifier aggregation** | `aggregate.py` runs `schema.validate()` on every incoming report (refusing invalid or hand-edited files with exit 2) and strips all program names, copybook names, redacted labels (`P-...` / `C-...`), and input file paths from the aggregated output. Only estate counts, program counts, era distributions, closed feature names, and gap-class rules survive. |

For proof-level blockers beyond translate-only readiness (`L2–L4`), the companion anonymised format is
`blocker_report.anon.json` (see [`docs/language_status/blocker_report_schema.md`](language_status/blocker_report_schema.md)).

## Aggregation tool

```sh
# Aggregate one or more customer / trial assess reports
python -m gitgalaxy.tools.readiness.aggregate customer1.json customer2.json \
    --out backlog.json --summary-md backlog.md

# Combine customer assess reports with the burned + census gap-prevalence summaries
python -m gitgalaxy.tools.readiness.aggregate customer1.json \
    --prevalence tests/fixtures/gap_prevalence/summary.json \
                 tests/fixtures/gap_prevalence/census_summary.json \
    --exclude-source-defects \
    --out backlog.json --summary-md backlog.md
```

- **Schema:** outputs `gitgalaxy-assess-aggregate/1` JSON (`sources`, `totals`, `eras`, `copybook_gap_summary`,
  `backlog`, `features`, `other`) and an optional Markdown report (`--summary-md`).
- **Ranking:** backlog rows are ordered by `programs` blocked across all estates, then `estates` affected, then `only`
  (programs this single rule keeps from translating whole), then `one_away`, then rule name.
- **Filtering:** `--exclude-source-defects` omits rows already classified as `named source defect` (Rule 10 in
  `.claude/rules/mainframe-evidence-policy.md`) so the table focuses on actionable translator/runtime work.

## Worked example: burned estates + census corpora

Aggregating the 6 burned estates (`tests/fixtures/gap_prevalence/summary.json`, 129 programs) together with the 9
census corpora (`tests/fixtures/gap_prevalence/census_summary.json`, 39 programs — opaque `census-<hash>` aggregates,
zero census source inspected):

```sh
python -m gitgalaxy.tools.readiness.aggregate \
    --prevalence tests/fixtures/gap_prevalence/summary.json \
                 tests/fixtures/gap_prevalence/census_summary.json \
    --out /tmp/worked_backlog.json \
    --summary-md /tmp/worked_backlog.md
```

Resulting summary (15 estates, 168 programs: 139 whole, 29 not whole; Era 1: 10, Era 2: 92, Era 3: 16, Era 4: 30,
none: 20):

| Rule | Estates | Programs | Only | One away | Status | Owner |
|---|---:|---:|---:|---:|---|---|
| `refused: LayoutError: source defect: text past column 72` | 1 | 9 | 9 | 0 | refused by name | none |
| `missing copybook: clone defect (not in the clone)` | 1 | 7 | 7 | 0 | named source defect | #7709 |
| `<name>: undeclared item` | 2 | 4 | 1 | 2 | named source defect | #7647 |
| `refused: generation: ISPF editor screen, not a COBOL program` | 2 | 2 | 2 | 0 | refused by name | #4735 |
| `<name>: <name> is not defined in a record of file <name>` | 1 | 2 | 2 | 0 | named source defect | #5866 |
| `missing copybook: z/OS Connect product` | 1 | 2 | 2 | 0 | unknown | #7709 |
| `EXEC CICS map: no <name> field` | 1 | 2 | 0 | 1 | named source defect | #7647 |
| `MOVE: literal beyond the single-byte code page` | 1 | 2 | 0 | 1 | named source defect | #7526 |
| `STRING: numeric sender with P or a decimal place` | 1 | 2 | 0 | 1 | named source defect | #7523 |
| `refused: ExprError: PROCEDURE DIVISION does not parse` | 1 | 1 | 1 | 0 | refused by name | #7709 |
| `PERFORM: undeclared paragraph` | 1 | 1 | 0 | 1 | named source defect | #7647 |
| `<name> ADDRESS OF <name>: not an item of <name> or LINKAGE` | 1 | 1 | 0 | 0 | not modelled | #8059 |
| `CEEHDLR: registering an LE user condition handler is not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 |
| `CEEHDLU: unregistering an LE user condition handler is not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 |
| `EPSCSMRI: ... PICTURE N (...) is not modelled` | 1 | 1 | 0 | 0 | not modelled | #4272 |
| `EPSCSMRO: ... LE recovery point: SERVICE LABEL (...)` | 1 | 1 | 0 | 0 | not modelled | #8062 |
| `EXEC CICS SOAPFAULT CREATE` | 1 | 1 | 0 | 0 | not modelled | #8059 |
| `SET TO ENTRY: procedure / function pointers are not modelled` | 1 | 1 | 0 | 0 | not modelled | #8062 |
| `STRING: literal beyond the single-byte code page` | 1 | 1 | 0 | 0 | named source defect | #7526 |

Passing `--exclude-source-defects` strips the `named source defect` rows and leaves the open frontier and
refused-by-design items at the top.

## Process: how aggregated demand feeds issue priorities

1. **Validate and aggregate.** Drop every new customer or trial `gitgalaxy-assess/1` JSON into a local intake folder
   (never committed to the repo) and run `python -m gitgalaxy.tools.readiness.aggregate ... --exclude-source-defects`.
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
   release and re-share the report; re-running `aggregate.py` shows the dropped rules and newly whole programs without
   source ever leaving the customer site.
