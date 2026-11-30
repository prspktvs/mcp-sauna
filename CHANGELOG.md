# Changelog

## 2.0.0 — 2026-11-30

Breaking: grades are gone, and `results.json` has a new shape.

- Apply **AX Rules v1** (<https://spektiv.io/tools/rules>), the rulebook mcp-sauna now shares with ax-lint, vendored as `standards/ax-rules-v1.md`. Record `rules_version: "ax-rules-v1"`. `standards/mcp-sauna-rules-v1.md` stays at its URL as the superseded historical v1.
- Add the new rules: SPEC-1 and SPEC-2 (static, Tool design), SPEC-3 (P2 probe, Errors), T6, T7 and T8 (static, Tool design), and E3 (P1/P2 probe, Errors). Every other rule keeps its ID, test and severity. The new rule IDs are accepted only in runs that declare `ax-rules-v1`.
- Remove the A–F grades, overall and per dimension. The report now gives a severity summary (*Do not ship*, *Fix before production*, *Fix soon*, *Polish*, *No findings in scope*) and coverage (complete or incomplete), overall and per dimension. Task outcomes are reported as counts; the task success rate is removed.
- `results.json` is now `schema_version: 2`: `summary.overall_grade` is replaced by `severity_summary`, `highest_severity`, `coverage` and `finding_counts`; `scorecard` is renamed `dimensions` (each with `severity_summary`, `highest_severity`, `coverage`); `metrics.task_success_rate` is replaced by `failed_tasks`. `run.json` input stays `schema_version: 1` and gains an optional `run.ax_lint`.
- `grade.py --compare` compares the severity summary, coverage and High/Critical findings. `check_reference_eval.py` accepts both result versions. The script keeps the name `grade.py` so existing installs and commands keep working.
- Add an optional ax-lint pass at the start of static review (`npx -y mcp-ax-lint --format json`, never `--probe`), whose findings the agent confirms before reporting. The safety gates are unchanged.
- Add an E3 no-match case and a SPEC-3 check to probe P2.
- Add `examples/run.example.json`; the example report is generated from it.
- README: add "Part of the AX toolkit" and link the AX Field Guide and the shared rulebook.

## 1.0.0 — 2026-11-09

- Publish the stable mcp-sauna skill release.
- Freeze the review rules as the versioned **mcp-sauna rules v1** standard.
- Add a public site with example reports and clear host-validation status.

## 0.1.0 — prerelease

- Add the portable mcp-sauna Agent Skill and written rule/probe/report standards.
- Add a standard-library grader and repeat-run comparison command.
- Add naive and good local MCP reference servers with synthetic wholesale data.
- Add a reference evaluation checker and cross-agent test record.
