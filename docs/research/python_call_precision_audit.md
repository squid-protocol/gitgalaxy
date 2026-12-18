# Python call-edge precision audit (#11157, second language)

Question: when the engine draws a **confident** cross-file call edge in Python (`fcall_data`, steps `class`, `qualified`,
`typed`, `file`, `import`, `unique`, `proximate`), does it point at the function that is really called? Recall is out
of scope. One language per PR; the first was Java ([java_call_precision_audit.md](java_call_precision_audit.md)), same method.

## Method, and what it can and cannot claim

* Corpora (outside every burned set), shallow clones scanned with `galaxyscope --db-only` and
  `GITGALAXY_DISABLE_GIT_HISTORY=1`: `psf/requests` @ `656c391b60c9`, `encode/httpx` @ `e347fb5e93b9`,
  `pallets/click` @ `76dfda3dbbe3`.
* Population: `fcall_data` rows with both ends resolved, `dst_file != src_file`, confident step. requests 732 rows,
  httpx 1,247, click 3,055 (`import` is 74-93% of each). **No `file`, `unique` or `proximate` row exists** in these
  repos, so those steps are unmeasured. Python's other cross-file steps (`receiver`, `unseen`, `nearest`) are
  *ambiguous* by `RESOLUTION_OF_STEP` and out of scope.
* Sample: 150 rows, seeded (11157), round-robin over resolution step, from a 180-row draw (rows 1-150 kept). Two strata:
  **common** (callee name is also a stdlib / third-party method name: `get set open close read exit info start
  convert ...`; 58 rows) and **general** (92). Strata are oversampled, so the table is **not** a population rate.
* Labels: the reader opened each call site and, where the receiver was not obvious, the receiver's definition, and
  decided *target* (the engine's callee) or *external* (stdlib / third-party). No row was *other-repo* or undecidable.
  Decorator sites (`@click.argument(...)`, 4 rows) were judged from the decorated line above the caller.
* **Limits.** One reader, not blind: the engine's target was visible, the step was not read first. No second reader, so
  no agreement figure. The issue's two-reader blind protocol is **not** met; read this as a measured lead. All three
  repos are libraries with big test trees: about 121 of 150 sampled callers are tests, so the result is mostly about
  test-to-library edges. The "target" label for a `receiver.method()` call means the method exists on the engine's
  class and the receiver is of that class or a subclass; I did not run the code. Intervals are Wilson 95%.
* Sheet: `python_call_precision_audit_sheet.csv` (all 150 rows with call site, engine target, label).

## Result

| slice | rows | correct | precision | 95% interval | external |
|---|---|---|---|---|---|
| all | 150 | 137 | 91% | 86-95% | 13 |
| step `class` | 16 | 16 | 100% | 81-100% | 0 |
| step `qualified` | 21 | 21 | 100% | 85-100% | 0 |
| step `typed` | 58 | 58 | 100% | 94-100% | 0 |
| step `import` | 55 | 42 | 76% | 64-86% | 13 |
| common names, all steps | 58 | 45 | 78% | 65-86% | 13 |
| general names, all steps | 92 | 92 | 100% | 96-100% | 0 |
| common names, step `import` | 26 | 13 | 50% | 32-68% | 13 |
| general names, step `import` | 29 | 29 | 100% | 88-100% | 0 |
| requests | 51 | 49 | 96% | 87-99% | 2 |
| httpx | 48 | 45 | 94% | 83-98% | 3 |
| click | 51 | 43 | 84% | 72-92% | 8 |

(Call kind is not split: the classifier of #11136 is not in yet.)

**All 13 false edges are `import`-step edges to a common name and every one goes to an external target.** The other
three steps had no false edge in 95 rows (upper bound about 4% at 95%), and 29 `import` rows with a general name had
none. Same picture as Java: the loss is `import` x common name.

## False-edge mechanisms (each is a catalog `gap` case, "false edge today")

| case | mechanism | rows | issue |
|---|---|---|---|
| `CALL-PY-099` | a stdlib module function (`sys.exit(1)`) links to a same-named method of a repo class the file imports | 20, 111 | #10712 |
| `CALL-PY-100` | a method on a stdlib object built in the function (`threading.Event().set()`, `Thread.start()`) links to a repo method | 19, 51, 64, 66 | #10711 |
| `CALL-PY-101` | a method on a module-level `logging.Logger` (`logger.info(...)`) links to a repo method | 113, 144 | #10711 |
| `CALL-PY-102` | a method on a `pathlib.Path` or `py.path.local` (`p.open()`) links to a same-named repo method | 32, 95, 101, 117 | #10711 |
| `CALL-PY-103` | a third-party module function (`PIL.Image.open`) links to a same-named repo function | 131 | #10712 |

All five fixtures import something from the repo module that also defines the same-named method. A scratch control
without that import still drew the edge (the step was not read, so it may be a non-confident one); it is not a decoy,
so none is in the catalog.

`typed` is clean on this sample (58 of 58). The five fixtures show that a local built from a stdlib constructor
(`done = threading.Event()`) does not block the edge, unlike Java's `CALL-JV-026`; why those calls land on `import`
rather than `typed` was not traced.

## Not done here (Remaining slices)

* The blind second reader and the agreement figure; a sample with `file`, `unique` and `proximate` rows (needs a repo
  that produces them), and application code rather than a test-heavy library.
* TypeScript, C#, Rust and PHP (one PR each), and the call-kind split once #11136 lands.
* The Python rows go to temporal-crucible's note with the Java one: Python confident edges are 91% (86-95%) precise
  on this sample, all loss in `import` x common name. Filing it needs the owner's go-ahead (outward-facing).
