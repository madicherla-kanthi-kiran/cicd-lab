import unittest

from cicdlab.pipeline import (STAGE_ORDER, PipelineSpec, Stage, StageSpec,
                              render_run, simulate)


class TestPipeline(unittest.TestCase):
    def test_eight_stages_in_lifecycle_order(self):
        self.assertEqual([s.value for s in STAGE_ORDER],
                         ["plan", "code", "build", "test", "release",
                          "deploy", "operate", "monitor"])

    def test_default_pipeline_passes_all_stages(self):
        run = simulate(PipelineSpec.default(), seed=7)
        self.assertEqual(run.status, "passed")
        self.assertEqual(len(run.stages), 8)
        self.assertTrue(all(s.status == "passed" for s in run.stages))
        self.assertIn("image:sha", run.artifacts)

    def test_deterministic_for_same_seed(self):
        a = simulate(PipelineSpec.default(), seed=3)
        b = simulate(PipelineSpec.default(), seed=3)
        self.assertEqual(a.to_dict(), b.to_dict())

    def test_injected_failure_skips_later_stages(self):
        run = simulate(PipelineSpec.default(), seed=7, inject_failures={"test"})
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.failed_stage, "test")
        by_name = {s.stage: s.status for s in run.stages}
        self.assertEqual(by_name["build"], "passed")
        for later in ("release", "deploy", "operate", "monitor"):
            self.assertEqual(by_name[later], "skipped")

    def test_retries_then_fail(self):
        spec = PipelineSpec(stages=(StageSpec(Stage.BUILD, 10, max_retries=2),))
        run = simulate(spec, inject_failures={"build"}, jitter=0)
        self.assertEqual(run.stages[0].attempts, 3)
        self.assertEqual(run.total_duration_s, 30)

    def test_exact_durations_without_jitter(self):
        run = simulate(PipelineSpec.default(), jitter=0)
        self.assertEqual(run.total_duration_s,
                         600 + 3600 + 240 + 420 + 120 + 300 + 180 + 240)

    def test_failure_rate_one_always_fails(self):
        spec = PipelineSpec.default(failure_rates={"deploy": 1.0})
        run = simulate(spec, seed=1)
        self.assertEqual(run.failed_stage, "deploy")

    def test_out_of_order_stages_rejected(self):
        with self.assertRaises(ValueError):
            PipelineSpec(stages=(StageSpec(Stage.TEST, 1),
                                 StageSpec(Stage.BUILD, 1)))

    def test_duplicate_stage_rejected(self):
        with self.assertRaises(ValueError):
            PipelineSpec(stages=(StageSpec(Stage.BUILD, 1),
                                 StageSpec(Stage.BUILD, 1)))

    def test_invalid_inputs_rejected(self):
        with self.assertRaises(ValueError):
            StageSpec(Stage.BUILD, 0)
        with self.assertRaises(ValueError):
            StageSpec(Stage.BUILD, 1, failure_rate=1.5)
        with self.assertRaises(ValueError):
            simulate(PipelineSpec.default(), inject_failures={"nope"})
        with self.assertRaises(ValueError):
            PipelineSpec.default(failure_rates={"nope": 0.1})

    def test_from_dict_round_trip(self):
        spec = PipelineSpec.from_dict({"name": "x", "stages": [
            {"stage": "build", "duration_s": 5},
            {"stage": "test", "duration_s": 5, "max_retries": 1}]})
        self.assertEqual(spec.name, "x")
        self.assertEqual(simulate(spec, jitter=0).status, "passed")
        with self.assertRaises(ValueError):
            PipelineSpec.from_dict({"stages": [{"stage": "launch"}]})

    def test_render_mentions_failure(self):
        text = render_run(simulate(PipelineSpec.default(),
                                   inject_failures={"build"}))
        self.assertIn("FAIL", text)
        self.assertIn("Stopped at: build", text)


if __name__ == "__main__":
    unittest.main()
