# Changelog

All notable changes to this project are documented here.

## [1.0.0] - 2026-08-13

### Added

- Current Codex plugin package with `.codex-plugin/plugin.json`.
- Repository marketplace metadata under `.agents/plugins/marketplace.json`.
- Bundled `skills/china-lottery-tracker/SKILL.md` plus standalone Skill compatibility entry.
- Writable plugin-data database selection through `PLUGIN_DATA`, with explicit override support.
- Independent SQLite archive for tickets, draws, settlements, recommendations, and weekly reports.
- 双色球 and 超级大乐透 rule-version selection by issue number.
- Single, multiple, banker-drag, multiplier, and 大乐透 additional-play support.
- Official-source adapters, pending-state handling, integrity checks, and backups.
- Five-combination structural diversification with explicit non-prediction safeguards.
- Reproducible plugin ZIP and SHA-256 builder.
- GitHub Actions tests, provenance attestation, and tagged-release workflow.
