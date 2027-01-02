<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `time_date_logic`

Child issue #12205 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that instantiates or computes with a clock or calendar value -- a now/time/date constructor, duration arithmetic, a formatting or timezone call -- at its invocation

Owner rulings:

- 2026-12-27 (#12170): parsing a date or time string into a calendar value (strptime, DateTime.Parse, time.Parse, LocalDate.parse) is a site: it instantiates a calendar value.
- 2026-12-28 (#12170, PR #12413): Owner Q5 (2026-12-02), extended to every language: reading a calendar field or epoch value of an existing date (`getFullYear`, `.Year`, `t.Unix()`, `toEpochMilli`, `.timestamp()`) is not a site; converting a duration's units (`toMillis`, `inWholeMilliseconds`) is.
- 2026-12-28 (#12170, PR #12413): timers (`setTimeout`, `time.NewTicker`, `Timer.scheduledTimer`) are thread_sleeps' (2026-12-11), not time_date_logic.
- 2026-12-28 (#12170, PR #12413): a benchmark or elapsed-time helper (`measureTimeMillis`, `Stopwatch.StartNew`, `timeit`, `Benchmark.measure`, XCTest `measure {}`) is a clock read; recording into a telemetry timer stays telemetry's.
- 2026-12-28 (#12170, PR #12413): libraries counted besides the standard library, at most two per language: Python dateutil and pytz; JavaScript date-fns and moment; Kotlin kotlinx-datetime; Rust chrono and time; C# NodaTime; C++ Howard Hinnant's date and Boost.Date_Time; Ruby ActiveSupport; PHP Carbon; Go, C and Swift the standard library only.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12205, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 88/118 (74%) | - | 12413 |
| 2026-12-29 | hidden | claude-opus | 10/10 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 155/201 (77%) | 121/201 (60%) | 12484 |
| 2026-12-30 | hidden | gemini-4-neon-high | 57/59 (96%) | 33/59 (55%) | 12560 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| clist | 2 | V4~ | 5/5 | 0/4 | 8 | 9 | 9 | 8 | 0 |
| cobol | 2 | V4~ | 10/10 | 0/3 | 28 | 27 | 40 | 15 | 0 |
| cpp | 1 | V4 | 10/10 | 0/4 | 14 | 27 | 29 | 12 | 1 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 10/10 | 0/4 | 14 | 26 | 28 | 12 | 0 |
| dart | 3 | V4~ | 6/7 | 0/4 | 14 | 11 | 17 | 8 | 1 |
| db2_sql | 2 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| dockerfile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| easytrieve | 2 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 9/10 | 0/4 | 14 | 25 | 29 | 10 | 3 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| java | 1 | V4 | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| javascript | 1 | V4 | 8/10 | 0/4 | 14 | 14 | 18 | 10 | 2 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 4 |
| livecode | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 4/4 | 0/3 | 14 | 7 | 14 | 7 | 0 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 10/10 | 0/4 | 14 | 25 | 28 | 11 | 1 |
| pli | 2 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 2 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | 6/10 | 0/4 | 14 | 14 | 20 | 8 | 7 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V4~ | 5/6 | 0/4 | 13 | 10 | 15 | 8 | 1 |
| ruby | 1 | V4 | 10/10 | 0/4 | 14 | 27 | 29 | 12 | 0 |
| rust | 1 | V4 | 8/9 | 0/4 | 12 | 24 | 24 | 12 | 2 |
| scala | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| shell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | 8/10 | 1/4 | 14 | 14 | 20 | 8 | 5 |
| typescript | 3 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| zig | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| arithmetic | 1 | 2 | 1 | 1 | 1 | . | 1 | 1 | . | . | 1 | 2 |
| calendar | 1 | 1 | . | . | . | . | 1 | . | . | 1 | . | 2 |
| clock | 3 | 1 | . | . | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 |
| constant | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| convert | . | 1 | . | . | . | . | . | . | . | . | . | . |
| counter | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| date | . | . | 2 | 1 | 1 | 3 | . | . | 1 | . | . | . |
| duration | . | 1 | 1 | 3 | 2 | . | 2 | 1 | 1 | . | 3 | 1 |
| epoch | . | . | . | 1 | . | . | . | . | 1 | . | . | . |
| format | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 2 | 1 | 1 |
| integer | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| now | 1 | 1 | 3 | 1 | 2 | 1 | 1 | 2 | 1 | 2 | 2 | 1 |
| parse | 1 | . | 1 | 1 | 1 | 2 | 1 | 2 | 2 | 2 | . | 1 |
| sleep | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| string | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| timezone | 2 | 2 | 1 | 1 | 1 | 1 | 2 | 2 | 2 | 1 | . | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-time_date_logic-first-01` | first | now | POSIX time call | counted |
| `c-time_date_logic-first-02` | first | clock | POSIX clock_gettime call | counted |
| `c-time_date_logic-first-03` | first | clock | C11 timespec_get call | missed |
| `c-time_date_logic-first-04` | first | clock | processor clock call | counted |
| `c-time_date_logic-first-05` | first | timezone | gmtime_r UTC breakdown | counted |
| `c-time_date_logic-first-06` | first | timezone | localtime_r local breakdown | counted |
| `c-time_date_logic-first-07` | first | calendar | mktime calendar conversion | counted |
| `c-time_date_logic-first-08` | first | format | strftime date formatting | counted |
| `c-time_date_logic-first-09` | first | parse | strptime date parsing | counted |
| `c-time_date_logic-first-10` | first | arithmetic | difftime elapsed calculation | counted |
| `c-time_date_logic-first-11` | first | sleep | POSIX sleep wait | left alone |
| `c-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `c-time_date_logic-first-13` | first | string | printing pre-made date string | left alone |
| `c-time_date_logic-first-14` | first | counter | clockless tick counter | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-time_date_logic-first-01` | first | now | system_clock now call | counted |
| `cpp-time_date_logic-first-02` | first | clock | steady_clock now call | counted |
| `cpp-time_date_logic-first-03` | first | duration | chrono duration constructor | counted |
| `cpp-time_date_logic-first-04` | first | arithmetic | chrono duration_cast conversion | counted |
| `cpp-time_date_logic-first-05` | first | calendar | chrono floor day truncation | counted |
| `cpp-time_date_logic-first-06` | first | timezone | chrono locate_zone lookup | counted |
| `cpp-time_date_logic-first-07` | first | timezone | chrono zoned_time constructor | missed |
| `cpp-time_date_logic-first-08` | first | convert | system_clock to_time_t conversion | left alone (ruled: owner ruling 2026-12-28 (#12170): to_time_t reads the epoch value of an existing time point, not a site) |
| `cpp-time_date_logic-first-09` | first | format | std::put_time stream formatting | counted |
| `cpp-time_date_logic-first-10` | first | arithmetic | std::difftime calculation | counted |
| `cpp-time_date_logic-first-11` | first | sleep | thread sleep wait | left alone |
| `cpp-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `cpp-time_date_logic-first-13` | first | string | printing pre-made date string | left alone |
| `cpp-time_date_logic-first-14` | first | counter | clockless elapsed counter | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-time_date_logic-first-01` | first | now | DateTime.UtcNow current | counted |
| `csharp-time_date_logic-first-02` | first | now | DateTimeOffset.Now current | counted |
| `csharp-time_date_logic-first-03` | first | date | new DateTime constructor | counted |
| `csharp-time_date_logic-first-04` | first | date | new DateOnly constructor | counted |
| `csharp-time_date_logic-first-05` | first | duration | TimeSpan.FromMinutes constructor | counted |
| `csharp-time_date_logic-first-06` | first | arithmetic | DateTime.AddDays arithmetic | counted |
| `csharp-time_date_logic-first-07` | first | parse | DateTime.ParseExact parse | counted |
| `csharp-time_date_logic-first-08` | first | format | DateTime.ToString format | counted |
| `csharp-time_date_logic-first-09` | first | timezone | TimeZoneInfo lookup | counted |
| `csharp-time_date_logic-first-10` | first | now | NodaTime GetCurrentInstant | counted |
| `csharp-time_date_logic-first-11` | first | sleep | Thread.Sleep timed wait | left alone |
| `csharp-time_date_logic-first-12` | first | integer | plain timeout integer | left alone |
| `csharp-time_date_logic-first-13` | first | string | Console.WriteLine date string | left alone |
| `csharp-time_date_logic-first-14` | first | counter | elapsed tick counter | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-time_date_logic-first-01` | first | now | time.Now current time | counted |
| `go-time_date_logic-first-02` | first | date | time.Date constructor | counted |
| `go-time_date_logic-first-03` | first | duration | time.Since elapsed | counted |
| `go-time_date_logic-first-04` | first | duration | time.Until remaining | counted |
| `go-time_date_logic-first-05` | first | parse | time.Parse layout | counted |
| `go-time_date_logic-first-06` | first | duration | time.ParseDuration string | counted |
| `go-time_date_logic-first-07` | first | format | Time.Format layout | counted |
| `go-time_date_logic-first-08` | first | arithmetic | Time.AddDate calendar arithmetic | counted |
| `go-time_date_logic-first-09` | first | timezone | time.LoadLocation timezone | counted |
| `go-time_date_logic-first-10` | first | epoch | time.Unix constructor | counted |
| `go-time_date_logic-first-11` | first | sleep | time.Sleep timed wait | left alone |
| `go-time_date_logic-first-12` | first | integer | plain timeout integer | left alone |
| `go-time_date_logic-first-13` | first | string | fmt.Println date string | left alone |
| `go-time_date_logic-first-14` | first | counter | elapsed step counter | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-time_date_logic-first-01` | first | now | Instant.now current instant | counted |
| `java-time_date_logic-first-02` | first | now | LocalDate.now current date | counted |
| `java-time_date_logic-first-03` | first | date | LocalDate.of constructor | counted |
| `java-time_date_logic-first-04` | first | duration | Duration.ofMinutes constructor | counted |
| `java-time_date_logic-first-05` | first | duration | Duration.between difference | counted |
| `java-time_date_logic-first-06` | first | arithmetic | LocalDateTime.plusHours arithmetic | counted |
| `java-time_date_logic-first-07` | first | parse | LocalDate.parse ISO | counted |
| `java-time_date_logic-first-08` | first | format | LocalDateTime.format formatter | missed |
| `java-time_date_logic-first-09` | first | timezone | ZoneId.of lookup | counted |
| `java-time_date_logic-first-10` | first | clock | System.currentTimeMillis clock | counted |
| `java-time_date_logic-first-11` | first | sleep | Thread.sleep timed wait | left alone |
| `java-time_date_logic-first-12` | first | integer | plain timeout integer | left alone |
| `java-time_date_logic-first-13` | first | string | println date string | left alone |
| `java-time_date_logic-first-14` | first | counter | elapsed tick counter | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-time_date_logic-first-01` | first | now | Date.now timestamp | counted |
| `javascript-time_date_logic-first-02` | first | date | new Date constructor | counted |
| `javascript-time_date_logic-first-03` | first | parse | Date.parse string | counted |
| `javascript-time_date_logic-first-04` | first | date | Date.UTC timestamp | counted |
| `javascript-time_date_logic-first-05` | first | format | Date.prototype.toISOString | counted |
| `javascript-time_date_logic-first-06` | first | format | Date.prototype.toLocaleDateString | counted |
| `javascript-time_date_logic-first-07` | first | timezone | Date.prototype.getTimezoneOffset | counted |
| `javascript-time_date_logic-first-08` | first | clock | performance.now monotonic | counted |
| `javascript-time_date_logic-first-09` | first | date | dayjs constructor | left alone (ruled: owner ruling 2026-12-28 (#12170): dayjs is not a counted library (JavaScript: date-fns and moment only)) |
| `javascript-time_date_logic-first-10` | first | parse | Luxon DateTime.fromISO | left alone (ruled: owner ruling 2026-12-28 (#12170): Luxon DateTime.fromISO is not a counted library (JavaScript: date-fns and moment only)) |
| `javascript-time_date_logic-first-11` | first | sleep | setTimeout timed wait | left alone |
| `javascript-time_date_logic-first-12` | first | integer | plain duration integer | left alone |
| `javascript-time_date_logic-first-13` | first | string | console.log date string | left alone |
| `javascript-time_date_logic-first-14` | first | counter | elapsed frame counter | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-time_date_logic-first-01` | first | now | Instant.now call | counted |
| `kotlin-time_date_logic-first-02` | first | calendar | LocalDate.of constructor | counted |
| `kotlin-time_date_logic-first-03` | first | timezone | ZoneId.of timezone lookup | counted |
| `kotlin-time_date_logic-first-04` | first | timezone | Instant atZone conversion | missed |
| `kotlin-time_date_logic-first-05` | first | duration | java.time Duration.ofMinutes | counted |
| `kotlin-time_date_logic-first-06` | first | duration | kotlin.time seconds duration | counted |
| `kotlin-time_date_logic-first-07` | first | clock | TimeSource.Monotonic markNow | counted |
| `kotlin-time_date_logic-first-08` | first | parse | LocalDate.parse call | counted |
| `kotlin-time_date_logic-first-09` | first | format | DateTimeFormatter ofPattern | counted |
| `kotlin-time_date_logic-first-10` | first | arithmetic | Duration.between difference | counted |
| `kotlin-time_date_logic-first-11` | first | sleep | Thread.sleep timed wait | left alone |
| `kotlin-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `kotlin-time_date_logic-first-13` | first | string | printing pre-made date string | left alone |
| `kotlin-time_date_logic-first-14` | first | counter | clockless elapsed counter | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-time_date_logic-first-01` | first | now | DateTimeImmutable now constructor | counted |
| `php-time_date_logic-first-02` | first | parse | DateTimeImmutable createFromFormat | counted |
| `php-time_date_logic-first-03` | first | duration | DateInterval constructor | counted |
| `php-time_date_logic-first-04` | first | timezone | DateTimeZone constructor | counted |
| `php-time_date_logic-first-05` | first | arithmetic | DateTimeImmutable modify arithmetic | counted |
| `php-time_date_logic-first-06` | first | timezone | DateTimeImmutable setTimezone | counted |
| `php-time_date_logic-first-07` | first | format | DateTimeImmutable format call | missed |
| `php-time_date_logic-first-08` | first | now | Unix time() call | counted |
| `php-time_date_logic-first-09` | first | parse | strtotime relative parse | counted |
| `php-time_date_logic-first-10` | first | clock | hrtime monotonic clock | counted |
| `php-time_date_logic-first-11` | first | sleep | usleep timed wait | left alone |
| `php-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `php-time_date_logic-first-13` | first | string | echoing pre-made date string | left alone |
| `php-time_date_logic-first-14` | first | counter | clockless elapsed counter | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-time_date_logic-first-01` | first | now | datetime.now current time | counted |
| `python-time_date_logic-first-02` | first | clock | time.monotonic clock | counted |
| `python-time_date_logic-first-03` | first | date | date constructor | counted |
| `python-time_date_logic-first-04` | first | duration | timedelta constructor | counted |
| `python-time_date_logic-first-05` | first | parse | datetime.strptime parse | counted |
| `python-time_date_logic-first-06` | first | format | strftime format | counted |
| `python-time_date_logic-first-07` | first | timezone | ZoneInfo lookup | missed |
| `python-time_date_logic-first-08` | first | epoch | datetime.fromtimestamp convert | counted |
| `python-time_date_logic-first-09` | first | parse | dateutil.parser.parse | missed |
| `python-time_date_logic-first-10` | first | timezone | pytz.timezone lookup | missed |
| `python-time_date_logic-first-11` | first | sleep | time.sleep timed wait | left alone |
| `python-time_date_logic-first-12` | first | integer | plain timeout integer | left alone |
| `python-time_date_logic-first-13` | first | string | print date string | left alone |
| `python-time_date_logic-first-14` | first | counter | elapsed tick counter | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-time_date_logic-first-01` | first | now | Time.now call | counted |
| `ruby-time_date_logic-first-02` | first | calendar | Time.utc constructor | counted |
| `ruby-time_date_logic-first-03` | first | clock | Time.at epoch constructor | counted |
| `ruby-time_date_logic-first-04` | first | parse | Time.parse call | counted |
| `ruby-time_date_logic-first-05` | first | format | Time#strftime format | counted |
| `ruby-time_date_logic-first-06` | first | format | Time#iso8601 format | counted |
| `ruby-time_date_logic-first-07` | first | now | Date.today call | counted |
| `ruby-time_date_logic-first-08` | first | parse | Date.strptime parse | counted |
| `ruby-time_date_logic-first-09` | first | clock | Process.clock_gettime monotonic | counted |
| `ruby-time_date_logic-first-10` | first | timezone | Time#localtime offset conversion | counted |
| `ruby-time_date_logic-first-11` | first | sleep | Kernel sleep wait | left alone |
| `ruby-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `ruby-time_date_logic-first-13` | first | string | printing pre-made date string | left alone |
| `ruby-time_date_logic-first-14` | first | counter | clockless step counter | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-time_date_logic-first-01` | first | now | SystemTime::now wall clock | counted |
| `rust-time_date_logic-first-02` | first | clock | Instant::now monotonic clock | counted |
| `rust-time_date_logic-first-03` | first | duration | Duration::from_secs constructor | counted |
| `rust-time_date_logic-first-04` | first | duration | Instant::elapsed duration | counted |
| `rust-time_date_logic-first-05` | first | duration | Instant::duration_since diff | counted |
| `rust-time_date_logic-first-06` | first | arithmetic | Instant::checked_add arithmetic | missed |
| `rust-time_date_logic-first-07` | first | now | chrono Utc::now | counted |
| `rust-time_date_logic-first-08` | first | format | chrono DateTime::format | counted |
| `rust-time_date_logic-first-09` | first | sleep | thread::sleep timed wait | left alone |
| `rust-time_date_logic-first-10` | first | integer | plain timeout integer | left alone |
| `rust-time_date_logic-first-11` | first | string | println! date string | left alone |
| `rust-time_date_logic-first-12` | first | counter | elapsed tick counter | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-time_date_logic-first-01` | first | now | Date.now call | counted |
| `swift-time_date_logic-first-02` | first | clock | ContinuousClock.now call | counted |
| `swift-time_date_logic-first-03` | first | duration | Duration.seconds constructor | counted |
| `swift-time_date_logic-first-04` | first | arithmetic | Date addingTimeInterval arithmetic | counted |
| `swift-time_date_logic-first-05` | first | arithmetic | Date timeIntervalSince difference | counted |
| `swift-time_date_logic-first-06` | first | calendar | Calendar date byAdding arithmetic | missed |
| `swift-time_date_logic-first-07` | first | calendar | DateComponents constructor | counted |
| `swift-time_date_logic-first-08` | first | timezone | TimeZone identifier lookup | counted |
| `swift-time_date_logic-first-09` | first | format | Date formatted iso8601 | missed |
| `swift-time_date_logic-first-10` | first | parse | Date parse with iso8601 strategy | counted |
| `swift-time_date_logic-first-11` | first | sleep | Task.sleep timed wait | left alone |
| `swift-time_date_logic-first-12` | first | constant | plain integer timeout | left alone |
| `swift-time_date_logic-first-13` | first | string | printing pre-made date string | left alone |
| `swift-time_date_logic-first-14` | first | counter | clockless elapsed counter | left alone |


534 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/time_date_logic.json`.
