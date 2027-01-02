<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `system_config_mutation`

Child issue #12216 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that durably mutates shared infrastructure or subsystem configuration -- a resource-definition update against a system catalog or control store, a persistent system-parameter, registry or service-configuration write -- in the mutating utility's or primitive's own invocation or statement form

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 2/10 (20%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 11/19 (57%) | 5/19 (26%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| acs | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| csd | 2 | V4~ | 6/9 | 0/4 | 14 | 13 | 19 | 8 | 6 |
| csharp | 1 | V3~ | - | - | 14 | 0 | 10 | 4 | 6 |
| elixir | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| jcl | 2 | V4~ | 5/10 | 1/4 | 27 | 27 | 39 | 15 | 26 |
| julia | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| r | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| tcl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | csharp |
|---|---:|
| env-machine | 1 |
| env-process | 1 |
| own-settings | 1 |
| pg-alter-system | 1 |
| process-reg | 1 |
| process-sc | 1 |
| registry-api | 1 |
| registry-delete | 1 |
| registry-read | 1 |
| registry-subkey | 1 |
| service-start | 1 |
| sql-alter-database | 1 |
| sql-sp-configure | 1 |
| wmi | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-system_config_mutation-first-01` | first | registry-api | Registry.SetValue on HKLM path | counted |
| `csharp-system_config_mutation-first-02` | first | registry-subkey | writable OpenSubKey then SetValue | counted |
| `csharp-system_config_mutation-first-03` | first | registry-delete | DeleteValue on writable Run key | counted |
| `csharp-system_config_mutation-first-04` | first | env-machine | SetEnvironmentVariable with Machine target | counted |
| `csharp-system_config_mutation-first-05` | first | process-sc | Process.Start sc.exe config start type | missed |
| `csharp-system_config_mutation-first-06` | first | process-reg | ProcessStartInfo running reg.exe add | missed |
| `csharp-system_config_mutation-first-07` | first | wmi | WMI Win32_Service ChangeStartMode call | missed |
| `csharp-system_config_mutation-first-08` | first | sql-sp-configure | sp_configure then RECONFIGURE via SqlCommand | missed |
| `csharp-system_config_mutation-first-09` | first | sql-alter-database | ALTER DATABASE SET option via SqlCommand | missed |
| `csharp-system_config_mutation-first-10` | first | pg-alter-system | ALTER SYSTEM SET via NpgsqlCommand | missed |
| `csharp-system_config_mutation-first-11` | first | registry-read | Registry.GetValue read of build number | left alone |
| `csharp-system_config_mutation-first-12` | first | service-start | net start of a service, not a config write | left alone |
| `csharp-system_config_mutation-first-13` | first | env-process | process-scope environment variable set | left alone |
| `csharp-system_config_mutation-first-14` | first | own-settings | application settings write and save | left alone |


81 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/system_config_mutation.json`.
