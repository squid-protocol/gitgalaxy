# CICS cross-program taint (#8607, step 2)

`tests/tools/cics_taint.py` follows each source the step-1 model (`gitgalaxy/standards/cics_security.py`) names to the
sinks it reaches, across `XCTL` / `LINK` / `RETURN TRANSID` and the COMMAREA's bytes. This page states what it does and
does not do. **It makes no detection claim**: step 3 of the milestone measures one, against planted vulnerabilities in
our own fixtures.

```
python tests/tools/cics_taint.py run --out report.json     # deterministic JSON; prints the counts
python tests/tools/cics_taint.py check                     # same as the committed golden?
```

Golden: `tests/cobol_mainframe/cics_taint_golden/carddemo.json`. Regenerate it with `run --out` on that path and explain
the drift in the PR.

## One estate first: CardDemo

CardDemo, because its COMMAREA is one shared copybook (`COCOM01Y`) passed by `XCTL` and `RETURN TRANSID` through a
pseudo-conversational chain, and every screen has a BMS map. GenApp `LINK`s with a different COMMAREA layout per
program: the next slice.

## A finding

The source (program, command, line, fields), the sink (program, command, operand, line), the hops between (each
`XCTL` / `RETURN` with the COMMAREA fields it carried) and `carried_at_sink`, the elementary fields holding the taint.
`numeric_tested` lists carried fields the program tests `IS NUMERIC` (step 1's one narrow sanitizer): reported, never
applied, so the finding stays.

## Unknowns, counted by name (never dropped)

| kind | meaning |
|---|---|
| `dynamic_target_unbounded` | `PROGRAM(var)` with no literal MOVE or VALUE anywhere in the estate to bound it |
| `dynamic_target_also_written` | bounded by literals, but the name is also written from something else |
| `tainted_index_selects_target` | a tainted subscript picks among table entries |
| `transid_not_in_csd` | `RETURN TRANSID` names a transaction the estate's CSD does not define |
| `static_call_not_followed`, `conduit_not_followed`, `exec_sql_not_modelled`, `source_storage_not_modelled` | a construct the model does not follow |

## Limits (also in every report's `limits`)

Flow-insensitive within a program (no kill by `MOVE SPACES`, no branch sense), so a finding may be a false positive; a
table or reference-modified item is its whole extent; a callee's COMMAREA changes are not carried back to a `LINK`
caller; files, queues, containers and `START` / `RETRIEVE` are not followed. Where CardDemo's shared copybook
`REDEFINES` one program's COMMAREA fields over another's, taint crosses between them by byte, as storage does.
