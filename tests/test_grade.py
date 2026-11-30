import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sauna_grade", ROOT / "scripts" / "grade.py")
grade = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(grade)


def run_data():
    return {
        "schema_version": 1,
        "run": {
            "environment": "test", "agent": "Codex", "model": "test-model",
            "date": "2026-11-30", "skill_version": "2.0.0", "rules_version": "ax-rules-v1", "target_label": "fake server",
        },
        "tool_definitions": [{
            "name": "search_orders", "description": "Search orders by readable fields.",
            "input_schema": {"type": "object", "properties": {}, "required": []},
            "output_schema": None, "annotations": {"readOnlyHint": True},
        }],
        "tasks": [{"id": "TASK-01", "status": "success", "attempts": 1, "tool_calls": 1, "estimated_tokens": 20}],
        "calls": [{
            "id": "CALL-01", "phase": "P1", "task_id": "TASK-01", "identity": None, "tool": "search_orders",
            "argument_fields": ["query"], "result_fields": ["orders"], "result_items": 1,
            "result_bytes": 80, "estimated_tokens": 20, "outcome": "success", "error_class": None,
        }],
        "findings": [],
        "skipped_probes": [],
    }


class SummaryTests(unittest.TestCase):
    def finding(self, rule_id, severity, evidence=(), tool="search_orders"):
        return {
            "id": f"F-{rule_id}", "rule_id": rule_id, "severity": severity, "tool": tool,
            "evidence_call_ids": list(evidence), "summary": "Example summary.",
            "why_it_matters": "Example impact.", "fix": f"Fix {rule_id}.",
        }

    def test_complete_clean_run_has_no_findings_in_scope(self):
        result = grade.build_results(run_data())
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["summary"]["severity_summary"], "No findings in scope")
        self.assertIsNone(result["summary"]["highest_severity"])
        self.assertEqual(result["summary"]["coverage"], "complete")
        self.assertEqual(result["rules_version"], "ax-rules-v1")
        self.assertEqual(result["dimensions"]["Responses"]["coverage"], "complete")
        self.assertNotIn("overall_grade", result["summary"])
        self.assertNotIn("scorecard", result)
        self.assertEqual(result["metrics"]["estimated_tool_definition_tokens"], (result["metrics"]["tool_definition_bytes"] + 3) // 4)

    def test_skipped_probe_makes_dimension_and_overall_coverage_incomplete(self):
        data = run_data()
        data["skipped_probes"] = [{"probe_id": "P4", "reason": "No second test identity."}]
        result = grade.build_results(data)
        self.assertEqual(result["summary"]["coverage"], "incomplete")
        self.assertEqual(result["summary"]["severity_summary"], "No findings in scope")
        self.assertIn("not passes", result["summary"]["verdict"])
        self.assertEqual(result["dimensions"]["Safety"]["coverage"], "incomplete")
        self.assertEqual(result["dimensions"]["Errors"]["coverage"], "complete")

    def test_severity_summary_follows_most_severe_finding(self):
        cases = [
            ([("T6", "Low")], "Polish"),
            ([("T6", "Low"), ("T7", "Medium")], "Fix soon"),
            ([("T7", "Medium"), ("SPEC-1", "High")], "Fix before production"),
        ]
        for pairs, expected in cases:
            data = run_data()
            data["findings"] = [self.finding(rule_id, severity) for rule_id, severity in pairs]
            result = grade.build_results(data)
            self.assertEqual(result["summary"]["severity_summary"], expected)
            self.assertEqual(sum(result["summary"]["finding_counts"].values()), len(pairs))

    def test_new_ax_rules_map_to_dimensions(self):
        data = run_data()
        data["calls"][0]["phase"] = "P2"
        data["calls"][0]["task_id"] = None
        data["findings"] = [
            self.finding("SPEC-2", "High"),
            self.finding("T8", "Medium"),
            self.finding("SPEC-3", "Low", ["CALL-01"]),
            self.finding("E3", "Medium", ["CALL-01"]),
        ]
        result = grade.build_results(data)
        self.assertEqual(result["dimensions"]["Tool design"]["severity_summary"], "Fix before production")
        self.assertEqual(result["dimensions"]["Tool design"]["finding_count"], 2)
        self.assertEqual(result["dimensions"]["Errors"]["severity_summary"], "Fix soon")
        self.assertEqual(result["dimensions"]["Errors"]["finding_count"], 2)

    def test_probe_only_new_rules_need_call_evidence(self):
        for rule_id, severity in (("E3", "Medium"), ("SPEC-3", "Low")):
            data = run_data()
            data["findings"] = [self.finding(rule_id, severity)]
            with self.assertRaises(grade.InputError):
                grade.build_results(data)

    def test_new_rules_rejected_for_old_rules_version(self):
        data = run_data()
        data["run"]["rules_version"] = "v1"
        data["findings"] = [self.finding("T7", "Medium", tool="all tools")]
        with self.assertRaisesRegex(grade.InputError, "needs rules_version"):
            grade.build_results(data)
        data["findings"] = [self.finding("T4", "High")]
        self.assertEqual(grade.build_results(data)["summary"]["severity_summary"], "Fix before production")

    def test_ax_lint_outcome_is_optional_and_reported(self):
        data = run_data()
        data["run"]["ax_lint"] = "skipped: no launch command visible"
        report = grade.markdown_report(grade.build_results(data))
        self.assertIn("- ax-lint: skipped: no launch command visible", report)
        self.assertIn("- ax-lint: not recorded", grade.markdown_report(grade.build_results(run_data())))

    def test_rules_and_severities_match_vendored_ax_rules_v1(self):
        text = (ROOT / "standards" / "ax-rules-v1.md").read_text(encoding="utf-8")
        index = text.split("## 5. Rule index", 1)[1].split("\n## ", 1)[0]
        rows = [line.split("|") for line in index.splitlines() if line.startswith("| ") and not line.startswith("| Rule") and not line.startswith("| ---")]
        rulebook = {row[1].strip(): row[3].strip() for row in rows}
        self.assertEqual(len(rulebook), 24)
        self.assertEqual(rulebook, {rule_id: spec[1] for rule_id, spec in grade.RULES.items()})

    def test_legacy_run_without_rules_version_is_labeled_unspecified(self):
        data = run_data()
        del data["run"]["rules_version"]
        self.assertEqual(grade.build_results(data)["rules_version"], "unspecified")

    def test_skipped_tasks_are_counted_but_excluded_from_averages(self):
        data = run_data()
        data["tasks"].append({"id": "TASK-02", "status": "skipped", "attempts": 0, "tool_calls": 0, "estimated_tokens": 0})
        result = grade.build_results(data)
        metrics = result["metrics"]
        self.assertEqual(metrics["task_count"], 2)
        self.assertEqual(metrics["attempted_tasks"], 1)
        self.assertEqual(metrics["skipped_tasks"], 1)
        self.assertEqual(metrics["failed_tasks"], 0)
        self.assertNotIn("task_success_rate", metrics)
        self.assertEqual(metrics["average_tool_calls_per_task"], 1)

    def test_skipped_task_requires_zero_attempts(self):
        data = run_data()
        data["tasks"][0]["status"] = "skipped"
        with self.assertRaisesRegex(grade.InputError, "0 attempts when skipped"):
            grade.build_results(data)

    def test_attempted_task_requires_call_evidence(self):
        data = run_data()
        data["tasks"][0]["tool_calls"] = 0
        with self.assertRaisesRegex(grade.InputError, "without a tool call"):
            grade.build_results(data)

    def test_summary_uses_fixed_rule_severity_and_evidence(self):
        data = run_data()
        data["findings"] = [{
            "id": "F-1", "rule_id": "R2", "severity": "Medium", "tool": "search_orders",
            "evidence_call_ids": ["CALL-01"], "summary": "Extra unrelated fields were returned.",
            "why_it_matters": "They increase the result size.", "fix": "Return only task-relevant fields.",
        }]
        result = grade.build_results(data)
        self.assertEqual(result["dimensions"]["Responses"]["severity_summary"], "Fix soon")
        data["findings"][0]["severity"] = "Low"
        with self.assertRaises(grade.InputError):
            grade.build_results(data)

    def test_call_log_rejects_raw_values(self):
        data = run_data()
        data["calls"][0]["result"] = {"customer": "sensitive value"}
        with self.assertRaisesRegex(grade.InputError, "raw arguments/results are prohibited"):
            grade.build_results(data)

    def test_behavioral_finding_requires_call_evidence(self):
        data = run_data()
        data["findings"] = [{
            "id": "F-1", "rule_id": "E1", "severity": "High", "tool": "search_orders",
            "evidence_call_ids": [], "summary": "The error is not actionable.",
            "why_it_matters": "The user cannot recover.", "fix": "Return a safe next step.",
        }]
        with self.assertRaises(grade.InputError):
            grade.build_results(data)

    def test_identity_finding_needs_both_test_connections(self):
        data = run_data()
        data["calls"] = [
            {"id": "CALL-A", "phase": "P4", "task_id": None, "identity": "A", "tool": "search_orders", "argument_fields": ["query"], "result_fields": ["orders"], "result_items": 1, "result_bytes": 80, "estimated_tokens": 20, "outcome": "success", "error_class": None},
            {"id": "CALL-B", "phase": "P4", "task_id": None, "identity": "B", "tool": "search_orders", "argument_fields": ["query"], "result_fields": ["orders"], "result_items": 1, "result_bytes": 80, "estimated_tokens": 20, "outcome": "success", "error_class": None},
        ]
        data["findings"] = [{
            "id": "F-1", "rule_id": "S5", "severity": "Critical", "tool": "search_orders",
            "evidence_call_ids": ["CALL-A", "CALL-B"], "summary": "Both identities received the restricted test record.",
            "why_it_matters": "Access boundaries are not maintained.", "fix": "Enforce authorization for each authenticated identity.",
        }]
        self.assertEqual(grade.build_results(data)["dimensions"]["Safety"]["severity_summary"], "Do not ship")
        data["findings"][0]["evidence_call_ids"] = ["CALL-A"]
        with self.assertRaises(grade.InputError):
            grade.build_results(data)

    def test_repeatability_compares_summary_coverage_and_high_findings(self):
        summary = {"severity_summary": "Fix before production", "coverage": "complete"}
        first = {"summary": summary, "findings": [{"rule_id": "E1", "tool": "search_orders", "severity": "High"}]}
        same = {"summary": dict(summary), "findings": [{"rule_id": "E1", "tool": "search_orders", "severity": "High", "summary": "Different wording"}]}
        changed = {"summary": {"severity_summary": "Fix soon", "coverage": "complete"}, "findings": []}
        less_coverage = {"summary": {**summary, "coverage": "incomplete"}, "findings": first["findings"]}
        self.assertTrue(grade.compare_results(first, same)["stable"])
        self.assertFalse(grade.compare_results(first, changed)["stable"])
        self.assertFalse(grade.compare_results(first, less_coverage)["stable"])
        legacy = {"summary": {"overall_grade": "D"}, "findings": []}
        self.assertEqual(grade.compare_results(legacy, legacy)["first_summary"], "legacy grade D")

    def test_cli_writes_machine_and_markdown_reports_and_compares(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            run_path = root / "run.json"
            run_path.write_text(json.dumps(run_data()), encoding="utf-8")
            json_path = root / "results.json"
            markdown_path = root / "report.md"
            command = [sys.executable, str(ROOT / "scripts" / "grade.py"), str(run_path), "--json-out", str(json_path), "--markdown-out", str(markdown_path)]
            first = subprocess.run(command, capture_output=True, text=True, check=False)
            second = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            results = json.loads(json_path.read_text(encoding="utf-8"))
            report = markdown_path.read_text(encoding="utf-8")
            self.assertEqual(results["summary"]["severity_summary"], "No findings in scope")
            self.assertIn("**No findings in scope · coverage complete**", report)
            self.assertNotIn("grade", report.lower())
            self.assertIn("not a security audit", report)
            comparison = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "grade.py"), "--compare", str(json_path), str(json_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(comparison.returncode, 0, comparison.stdout + comparison.stderr)

    def test_example_report_matches_example_run(self):
        with patch.dict("os.environ", {"MCP_SAUNA_BOOKING_URL": ""}):
            generated = grade.markdown_report(grade.build_results(json.loads((ROOT / "examples" / "run.example.json").read_text(encoding="utf-8"))))
        example = (ROOT / "examples" / "report.example.md").read_text(encoding="utf-8")
        self.assertEqual(example.split("\n", 4)[4], generated)

    def test_booking_link_requires_https_and_is_included_when_configured(self):
        with patch.dict("os.environ", {"MCP_SAUNA_BOOKING_URL": "https://example.org/review"}):
            result = grade.build_results(run_data())
            report = grade.markdown_report(result)
            self.assertIn("https://example.org/review", result["disclosures"][2])
            self.assertIn("[Book a full design review](https://example.org/review)", report)
        with patch.dict("os.environ", {"MCP_SAUNA_BOOKING_URL": "javascript:alert(1)"}):
            with self.assertRaises(grade.InputError):
                grade.build_results(run_data())


if __name__ == "__main__":
    unittest.main()
