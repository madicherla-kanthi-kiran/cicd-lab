import unittest

from cicdlab.cli import BAD_METRICS, GOOD_METRICS
from cicdlab.gates import Gate, default_gates, evaluate_gates
from cicdlab.workflow import (WorkflowConfig, generate_workflow,
                              validate_workflow)


class TestGates(unittest.TestCase):
    def test_good_metrics_pass(self):
        report = evaluate_gates(default_gates(), GOOD_METRICS)
        self.assertTrue(report.passed)
        self.assertEqual(report.blocking_failures, [])

    def test_bad_metrics_blocked_with_warnings(self):
        report = evaluate_gates(default_gates(), BAD_METRICS)
        self.assertFalse(report.passed)
        self.assertEqual(len(report.blocking_failures), 5)
        self.assertEqual(len(report.warnings), 2)

    def test_missing_metric_fails_blocking_gate(self):
        report = evaluate_gates([Gate("cov", "coverage_pct", ">=", 80)], {})
        self.assertFalse(report.passed)
        self.assertIsNone(report.results[0].value)

    def test_warning_gate_does_not_block(self):
        gate = Gate("p95", "p95_ms", "<=", 100, blocking=False)
        report = evaluate_gates([gate], {"p95_ms": 999})
        self.assertTrue(report.passed)
        self.assertEqual(len(report.warnings), 1)

    def test_invalid_operator_rejected(self):
        with self.assertRaises(ValueError):
            Gate("x", "m", "!=", 1)


class TestWorkflow(unittest.TestCase):
    def test_generated_workflow_is_valid_and_safe(self):
        text = generate_workflow()
        report = validate_workflow(text)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.warnings, [])
        self.assertIn("'on':", text)                 # YAML 1.1 boolean trap
        self.assertIn("permissions:\n  contents: read", text)
        self.assertIn("actions/checkout@v4", text)
        self.assertIn("timeout-minutes:", text)
        self.assertIn("concurrency:", text)
        self.assertIn('"3.10"', text)

    def test_generator_options(self):
        text = generate_workflow(WorkflowConfig(
            name="Release checks", branches=("main", "release"),
            python_versions=("3.12",), install_command="pip install -e .",
            pull_request=False))
        self.assertIn("name: Release checks", text)
        self.assertIn("branches: [main, release]", text)
        self.assertNotIn("pull_request:", text)
        self.assertIn("pip install -e .", text)
        self.assertTrue(validate_workflow(text).ok)

    def test_config_rejects_write_all_and_bad_version(self):
        with self.assertRaises(ValueError):
            WorkflowConfig(permissions="write-all")
        with self.assertRaises(ValueError):
            WorkflowConfig(python_versions=("3",))

    def test_validator_catches_structure_problems(self):
        report = validate_workflow("name: X\njobs:\n  a:\n    steps: []\n")
        self.assertFalse(report.ok)
        self.assertTrue(any("on" in e for e in report.errors))
        self.assertTrue(any("runs-on" in e for e in report.errors))

    def test_validator_catches_unpinned_and_moving_actions(self):
        base = ("name: CI\n'on': [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
                "    steps:\n      - uses: {uses}\n")
        self.assertFalse(validate_workflow(base.format(uses="actions/checkout")).ok)
        self.assertFalse(validate_workflow(
            base.format(uses="actions/checkout@main")).ok)
        self.assertTrue(validate_workflow(
            base.format(uses="actions/checkout@v4")).ok)

    def test_validator_catches_plaintext_secrets_but_allows_refs(self):
        bad = generate_workflow() + "\nenv:\n  password: hunter2hunter2\n"
        self.assertFalse(validate_workflow(bad).ok)
        good = generate_workflow() + "\nenv:\n  TOKEN: ${{ secrets.MY_TOKEN }}\n"
        self.assertTrue(validate_workflow(good).ok, validate_workflow(good).errors)

    def test_validator_warns_without_permissions_timeout_concurrency(self):
        text = ("name: CI\n'on': [push]\njobs:\n  t:\n"
                "    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n")
        report = validate_workflow(text)
        self.assertTrue(report.ok)
        self.assertEqual(len(report.warnings), 3)

    def test_tabs_and_empty_rejected(self):
        self.assertFalse(validate_workflow("name:\tCI\n").ok)
        self.assertFalse(validate_workflow("").ok)


if __name__ == "__main__":
    unittest.main()
