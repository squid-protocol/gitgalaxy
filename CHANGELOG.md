# Changelog

## Unreleased

- **Breaking: the minimum Python is now 3.11.** Python 3.9 and 3.10 are no longer supported (`requires-python = ">=3.11"`), so `pip install` on those versions is refused. 3.9 reached end of life in October 2025 and 3.10 follows in October 2026. CI runs 3.11 and 3.12, and the pre-3.11 compatibility shims are gone. Upgrade the interpreter before upgrading GitGalaxy (#3322). Measured on one engine commit (`phase_ab.py`, 3 rounds, A-vs-A control): scan wall time is 6.5-10.4% lower on 3.11 than on 3.9 across curl, PowerShell, a TypeScript repo and a multi-language repo, with the per-file phase CPU sums within noise and identical output (`docs/perf_speed_testing.md`).
- **Renamed: supply-chain firewall is now the import policy gate.** The tool gates the repository's own imports against block/allow lists plus one secrets-risk score; it does not read installed dependencies or install scripts. The `supply-chain-firewall` command, `tool: supply-chain-firewall` in the GitHub Action, the `FIREWALL_*` config keys (now `IMPORT_GATE_*`) and `ecosystem_audits.firewall` (now `ecosystem_audits.import_policy_gate`) are removed with no alias. No behaviour change (#8623).
