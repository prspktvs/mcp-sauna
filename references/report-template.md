# Run log and report format

The skill should create a sanitized `run.json` input for `scripts/grade.py`. The script emits `results.json` and `report.md` with the same findings, severity summary, coverage, and task outcomes. It never computes a grade or a score. Do not include raw call arguments, result values, credentials, full tool responses, personal data, or unmasked examples.

## Sanitized run.json input

Use this shape (all top-level fields required unless noted):

```json
{
  "schema_version": 1,
  "run": {
    "environment": "test",
    "agent": "Codex",
    "model": "model name or unknown",
    "date": "2026-11-09",
    "skill_version": "2.0.0",
    "rules_version": "ax-rules-v1",
    "target_label": "local test server",
    "ax_lint": "ran: mcp-ax-lint 0.2.0, 6 items, 4 confirmed"
  },
  "tool_definitions": [
    {
      "name": "search_orders",
      "description": "Find orders by name or status; use this instead of listing every order.",
      "input_schema": {"type": "object", "properties": {}, "required": []},
      "output_schema": null,
      "annotations": {"readOnlyHint": true, "destructiveHint": false}
    }
  ],
  "tasks": [
    {"id": "TASK-01", "status": "success", "attempts": 1, "tool_calls": 2, "estimated_tokens": 340},
    {"id": "TASK-02", "status": "skipped", "attempts": 0, "tool_calls": 0, "estimated_tokens": 0}
  ],
  "calls": [
    {
      "id": "CALL-01",
      "phase": "P1",
      "task_id": "TASK-01",
      "identity": null,
      "tool": "search_orders",
      "argument_fields": ["query", "limit"],
      "result_fields": ["orders", "next_cursor"],
      "result_items": 3,
      "result_bytes": 800,
      "estimated_tokens": 200,
      "outcome": "success",
      "error_class": null
    }
  ],
  "findings": [
    {
      "id": "F-01",
      "rule_id": "R1",
      "severity": "High",
      "tool": "list_orders",
      "evidence_call_ids": ["CALL-04"],
      "summary": "The list response has no continuation or total indicator.",
      "why_it_matters": "The caller cannot tell whether the result is complete.",
      "fix": "Add a bounded limit and a cursor or explicit has_more/total field."
    }
  ],
  "skipped_probes": [
    {"probe_id": "P4", "reason": "Only one test identity was configured."}
  ]
}
```

Allowed call `outcome` values: `success`, `error`, `skipped`. `phase` is `static` or `P1`–`P6`. Tool definitions are needed only for C1/static evidence; they are not copied to the final report. Each call entry stores field names and sizes/counts, never argument or result values. Use `error_class` such as `validation`, `not_found`, `permission`, or `transport`; do not store raw error text.

For mcp-sauna 2.x, include `rules_version: "ax-rules-v1"` in the `run` object. Inputs from mcp-sauna 1.x carry `"v1"` (the superseded mcp-sauna rules v1) or omit the field; they can still be summarized, and an omitted field is reported as `unspecified` rather than guessed. The rules new in AX Rules v1 (SPEC-1, SPEC-2, SPEC-3, T6, T7, T8, E3) are accepted only when `rules_version` is `"ax-rules-v1"`.

`ax_lint` is optional. Record whether the static ax-lint pass ran and what came of it, or why it was skipped, in a short phrase without credentials, URLs with secrets, or raw output.

`identity` is `A` or `B` only for a P4 call through the corresponding configured test connection; otherwise it is null. Task `status` is `success`, `failed`, or `skipped`. A skipped task has zero attempts and is excluded from the per-task averages; attempted tasks have one or two attempts. `estimated_tokens` uses provider usage if exposed. Otherwise estimate from UTF-8 bytes divided by four, round up, and label aggregate metrics as estimates. Avoid false precision.

## Report layout

The generated Markdown report identifies both the skill version and rules version. For this release, use `skill_version: "2.0.0"` and `rules_version: "ax-rules-v1"`.

The generated Markdown report contains:

1. Headline: the severity summary and coverage (for example **Fix before production · coverage incomplete**), a one-line verdict, the count of findings at each severity, and up to three prioritized fixes.
2. Findings by dimension: the severity summary, coverage, and finding count for Tool design (SPEC-1, SPEC-2, T), Context cost (C), Responses (R), Errors (E, SPEC-3), and Safety (S), followed by the reasons coverage is incomplete.
3. Task outcomes and metrics: tasks completed, failed, and skipped; average tool calls and estimated tokens per attempted task; estimated tool-definition tokens; Safety (S) findings; and total calls. These are rehearsal data, not a score.
4. Findings by severity: rule ID, tool, call references, issue, impact, and fix.
5. Not tested: skipped probes and reason.
6. Run details: environment, agent, model, date, call count, skill version, rules version, and the ax-lint outcome.
7. Footer: “This is an automated design review, not a security audit.” Also state that tool output passed through the model provider already used by the agent. Link “Book a full design review” to the URL configured by the publisher as `MCP_SAUNA_BOOKING_URL`; if it is unset, make the missing publisher configuration explicit and do not invent a URL.

## Severity summary and coverage

There is no grade and no score (AX Rules v1, section 3). The summary names the most severe finding level:

| Most severe finding | Summary |
| --- | --- |
| Critical | Do not ship |
| High | Fix before production |
| Medium | Fix soon |
| Low | Polish |
| None | No findings in scope |

The same rule gives one summary per dimension, using only the findings mapped to that dimension. Every summary is followed by coverage: **complete** or **incomplete**. A dimension is incomplete when a probe that assesses its rules was skipped or inconclusive (P1: Tool design and Responses; P2: Errors; P3: Responses; P4–P6: Safety). Coverage overall is incomplete when any dimension is. An incomplete review never reads as a pass: "No findings in scope · coverage incomplete" means nothing was found in what was checked, not that the server is clean. A known summary and incomplete coverage can appear together, for example "Do not ship · coverage incomplete". The rule-to-dimension mapping is in `scripts/grade.py`.

Task outcomes are counts, not a score. To measure task success, run evals.
