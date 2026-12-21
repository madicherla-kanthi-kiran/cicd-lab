import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from cicdlab.cli import main
from cicdlab.metrics import RunRecord, percentile, summarize
from cicdlab.rollback import (Release, ReleaseHistory, decide_rollback,
                              rollback_plan, rollout_plan)

ROOT = Path(__file__).resolve().parents[1]


def history():
    h = ReleaseHistory()
    h.add(Release("1.3.0", 100.0, healthy=True))
    h.add(Release("1.4.0", 200.0, healthy=True))
    h.add(Release("1.5.0", 300.0, healthy=False))
    return h


class TestRollback(unittest.TestCase):
    def test_target_is_previous_healthy(self):
        self.assertEqual(history().rollback_target().version, "1.4.0")

    def test_skips_unhealthy_releases(self):
        h = ReleaseHistory()
        h.add(Release("1.0.0", 1.0, healthy=True))
        h.add(Release("1.1.0", 2.0, healthy=False))
        h.add(Release("1.2.0", 3.0, healthy=False))
        self.assertEqual(h.rollback_target().version, "1.0.0")

    def test_decision_thresholds(self):
        self.assertTrue(decide_rollback(history(), 3.1, 880).should_rollback)
        calm = decide_rollback(history(), 0.2, 300)
        self.assertFalse(calm.should_rollback)
        self.assertEqual(calm.reasons, [])

    def test_no_target_means_escalate_not_rollback(self):
        h = ReleaseHistory()
        h.add(Release("1.0.0", 1.0, healthy=False))
        decision = decide_rollback(h, 9.0, 900)
        self.assertFalse(decision.should_rollback)
        self.assertTrue(any("no previous healthy" in r for r in decision.reasons))

    def test_immutable_versions_and_order(self):
        h = history()
        with self.assertRaises(ValueError):
            h.add(Release("1.5.0", 400.0))
        with self.assertRaises(ValueError):
            h.add(Release("1.6.0", 250.0))

    def test_rollout_strategies(self):
        canary = rollout_plan("canary", "1.4.0", "1.5.0")
        self.assertEqual(len(canary), 5)
        self.assertIn("5%", canary[0])
        self.assertIn("100%", canary[3])
        self.assertTrue(any("router" in s for s in
                            rollout_plan("blue-green", "1.4.0", "1.5.0")))
        self.assertTrue(any("maxUnavailable=0" in s for s in
                            rollout_plan("rolling", "1.4.0", "1.5.0")))
        with self.assertRaises(ValueError):
            rollout_plan("big-bang", "1.4.0", "1.5.0")

    def test_rollback_plan_mentions_exact_artifact_and_data(self):
        plan = "\n".join(rollback_plan(history()))
        self.assertIn("1.5.0 -> 1.4.0", plan)
        self.assertIn("never rebuild", plan)
        self.assertIn("backward-compatible", plan)


class TestMetrics(unittest.TestCase):
    def test_percentile(self):
        self.assertEqual(percentile([10], 95), 10)
        self.assertEqual(percentile([0, 100], 50), 50)
        self.assertAlmostEqual(percentile(list(range(101)), 95), 95)
        with self.assertRaises(ValueError):
            percentile([], 50)

    def test_summarize_dora_numbers(self):
        records = [
            RunRecord(0, 600, True, is_deployment=True, commit_at=-3600),
            RunRecord(86400, 87000, True, is_deployment=True,
                      caused_incident=True, restored_at=88800, commit_at=82800),
            RunRecord(90000, 90300, False),
        ]
        m = summarize(records, window_days=2)
        self.assertEqual(m.deployments, 2)
        self.assertEqual(m.deployment_frequency_per_day, 1.0)
        self.assertEqual(m.change_failure_rate_pct, 50.0)
        self.assertEqual(m.mttr_s, 1800)
        self.assertEqual(m.lead_time_median_s, 4200)   # (4200 + 4200) / 2
        self.assertAlmostEqual(m.success_rate_pct, 66.67)

    def test_summarize_rejects_empty_and_bad_window(self):
        with self.assertRaises(ValueError):
            summarize([], 7)
        with self.assertRaises(ValueError):
            summarize([RunRecord(0, 1, True)], 0)

    def test_record_validation(self):
        with self.assertRaises(ValueError):
            RunRecord(10, 5, True)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_demo_and_validate(self):
        code, out = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("ROLL BACK", out)
        code, out = self.run_cli(["validate"])
        self.assertEqual(code, 0, out)

    def test_simulate_json_and_failure_exit_code(self):
        code, out = self.run_cli(["simulate", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "passed")
        code, _ = self.run_cli(["simulate", "--fail", "test"])
        self.assertEqual(code, 1)

    def test_simulate_example_file(self):
        code, out = self.run_cli(
            ["simulate", "--input", str(ROOT / "examples" / "pipeline.json")])
        self.assertEqual(code, 0, out)

    def test_gates_exit_codes(self):
        self.assertEqual(self.run_cli(["gates"])[0], 0)
        self.assertEqual(self.run_cli(["gates", "--scenario", "bad"])[0], 1)

    def test_workflow_generate_then_validate_own_ci(self):
        code, out = self.run_cli(["workflow", "generate"])
        self.assertEqual(code, 0)
        self.assertIn("actions/checkout@v4", out)
        code, out = self.run_cli(
            ["workflow", "validate", str(ROOT / ".github/workflows/ci.yml")])
        self.assertEqual(code, 0, out)

    def test_metrics_json(self):
        code, out = self.run_cli(["metrics", "--format", "json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["deployments"], 13)


if __name__ == "__main__":
    unittest.main()
