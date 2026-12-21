#!/usr/bin/env python3
"""Small local benchmark: simulator + workflow validation throughput.

Numbers describe this machine and this code only; they are not a claim
about any CI service. Run: python3 scripts/benchmark.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cicdlab.manifests import all_manifests, check_manifest
from cicdlab.pipeline import PipelineSpec, simulate
from cicdlab.workflow import generate_workflow, validate_workflow


def bench(label, fn, iterations):
    start = time.perf_counter()
    for _ in range(iterations):
        fn()
    elapsed = time.perf_counter() - start
    print(f"{label:<34} {iterations:>6} runs  {elapsed:.3f}s  "
          f"({iterations / elapsed:,.0f}/s)")


def main():
    spec = PipelineSpec.default(failure_rates={"test": 0.1, "deploy": 0.05})
    workflow = generate_workflow()
    bundle = all_manifests()
    bench("simulate 8-stage pipeline",
          lambda: simulate(spec, seed=1), 2000)
    bench("validate workflow",
          lambda: validate_workflow(workflow), 2000)
    bench("render+check 8 manifests",
          lambda: [check_manifest(p, t) for p, t in all_manifests().items()],
          500)
    passed = sum(simulate(spec, seed=s).status == "passed" for s in range(500))
    print(f"\nSimulated pass rate over 500 seeds (test 10% / deploy 5% "
          f"failure rates, retries on): {passed}/500 = {passed / 5:.1f}%")
    print(f"Manifest bundle: {len(bundle)} files, "
          f"{sum(len(t) for t in bundle.values())} bytes total")


if __name__ == "__main__":
    main()
