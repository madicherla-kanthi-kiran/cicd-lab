"""Command-line interface: simulate, workflow, manifests, gates, rollback,
metrics, validate, demo. Standard library only; nothing is deployed."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .gates import default_gates, evaluate_gates, render_gate_report
from .manifests import AppConfig, all_manifests, check_manifest
from .metrics import RunRecord, render_metrics, summarize
from .pipeline import STAGE_DESCRIPTIONS, PipelineSpec, render_run, simulate
from .rollback import Release, ReleaseHistory, decide_rollback, rollback_plan, rollout_plan
from .workflow import (WorkflowConfig, generate_workflow, render_validation,
                       validate_workflow)

ROOT = Path(__file__).resolve().parents[2]

GOOD_METRICS = {"test_pass_rate": 1.0, "coverage_pct": 87.0, "critical_vulns": 0,
                "high_vulns": 1, "lint_errors": 0, "p95_ms": 320.0,
                "error_rate_pct": 0.2}
BAD_METRICS = {"test_pass_rate": 0.97, "coverage_pct": 62.0, "critical_vulns": 1,
               "high_vulns": 5, "lint_errors": 3, "p95_ms": 910.0,
               "error_rate_pct": 2.4}


def _demo_history() -> ReleaseHistory:
    history = ReleaseHistory()
    history.add(Release("1.3.0", 1_000.0, healthy=True))
    history.add(Release("1.4.0", 2_000.0, healthy=True))
    history.add(Release("1.5.0", 3_000.0, healthy=False,
                        error_rate_pct=3.1, p95_ms=880.0))
    return history


def _demo_records() -> list[RunRecord]:
    records = []
    base = 1_700_000_000.0
    for i in range(14):
        start = base + i * 43_200            # twice a day for a week
        records.append(RunRecord(
            started_at=start, finished_at=start + 900 + (i % 4) * 120,
            success=i != 5, is_deployment=True,
            caused_incident=(i == 9),
            restored_at=(start + 900 + 1_800) if i == 9 else None,
            commit_at=start - 7_200))
    return records


def cmd_stages(_args) -> int:
    for stage, text in STAGE_DESCRIPTIONS.items():
        print(f"{stage.value:<8} {text}")
    return 0


def cmd_simulate(args) -> int:
    if args.input:
        spec = PipelineSpec.from_dict(json.loads(Path(args.input).read_text()))
    else:
        spec = PipelineSpec.default()
    run = simulate(spec, seed=args.seed,
                   inject_failures=set(args.fail or []))
    print(json.dumps(run.to_dict(), indent=2) if args.format == "json"
          else render_run(run))
    return 0 if run.status == "passed" else 1


def cmd_workflow(args) -> int:
    if args.action == "generate":
        cfg = WorkflowConfig(
            name=args.name, python_versions=tuple(args.python.split(",")),
            test_command=args.test_command)
        text = generate_workflow(cfg)
        if args.out:
            Path(args.out).write_text(text)
            print(f"wrote {args.out}")
        else:
            print(text, end="")
        return 0
    text = Path(args.file).read_text()
    report = validate_workflow(text)
    print(json.dumps(report.to_dict(), indent=2) if args.format == "json"
          else render_validation(report))
    return 0 if report.ok else 1


def cmd_manifests(args) -> int:
    cfg = AppConfig(name=args.app, tag=args.tag, replicas=args.replicas)
    bundle = all_manifests(cfg)
    if args.out:
        out = Path(args.out)
        for rel, text in bundle.items():
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
        print(f"wrote {len(bundle)} concept manifests under {out}")
    else:
        for rel, text in bundle.items():
            print(f"===== {rel} =====\n{text}")
    problems = [p for rel, text in bundle.items() for p in check_manifest(rel, text)]
    for problem in problems:
        print(f"CHECK FAILED: {problem}")
    return 1 if problems else 0


def cmd_gates(args) -> int:
    metrics = BAD_METRICS if args.scenario == "bad" else GOOD_METRICS
    if args.input:
        metrics = json.loads(Path(args.input).read_text())
    report = evaluate_gates(default_gates(), metrics)
    print(json.dumps(report.to_dict(), indent=2) if args.format == "json"
          else render_gate_report(report))
    return 0 if report.passed else 1


def cmd_rollback(args) -> int:
    history = _demo_history()
    decision = decide_rollback(history, args.error_rate, args.p95)
    print(f"Current: {history.current.version}  "
          f"rollback target: {decision.target_version}")
    print(f"Decision: {'ROLL BACK' if decision.should_rollback else 'hold'}")
    for reason in decision.reasons:
        print(f"  - {reason}")
    if decision.should_rollback:
        print("Rollback plan:")
        for i, step in enumerate(rollback_plan(history, args.strategy), 1):
            print(f"  {i}. {step}")
    print(f"\nRollout plan ({args.strategy}) for the next release:")
    for i, step in enumerate(rollout_plan(args.strategy, "1.4.0", "1.5.1"), 1):
        print(f"  {i}. {step}")
    return 0


def cmd_metrics(args) -> int:
    metrics = summarize(_demo_records(), window_days=7)
    print(json.dumps(metrics.to_dict(), indent=2) if args.format == "json"
          else render_metrics(metrics))
    return 0


def cmd_validate(_args) -> int:
    problems: list[str] = []
    for rel, text in all_manifests().items():
        problems += check_manifest(rel, text)
    templates = ROOT / "templates"
    if templates.is_dir():
        for path in sorted(templates.rglob("*")):
            if path.is_file():
                problems += check_manifest(
                    str(path.relative_to(ROOT)), path.read_text())
    ci = ROOT / ".github" / "workflows" / "ci.yml"
    if ci.is_file():
        report = validate_workflow(ci.read_text())
        problems += [f".github/workflows/ci.yml: {e}" for e in report.errors]
    example = ROOT / "examples" / "pipeline.json"
    if example.is_file():
        PipelineSpec.from_dict(json.loads(example.read_text()))
    if problems:
        print("Validation FAILED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("Validation OK: manifests, templates, CI workflow and examples "
          "pass safety checks (concept files only, nothing deployed).")
    return 0


def cmd_demo(_args) -> int:
    print("== 1. Lifecycle stages ==")
    cmd_stages(_args)
    print("\n== 2. Healthy pipeline run ==")
    print(render_run(simulate(PipelineSpec.default(), seed=7)))
    print("\n== 3. Failing test stage stops promotion ==")
    print(render_run(simulate(PipelineSpec.default(), seed=7,
                              inject_failures={"test"})))
    print("\n== 4. Quality gates (good vs bad metrics) ==")
    print(render_gate_report(evaluate_gates(default_gates(), GOOD_METRICS)))
    print(render_gate_report(evaluate_gates(default_gates(), BAD_METRICS)))
    print("\n== 5. Generated GitHub Actions workflow validates ==")
    print(render_validation(validate_workflow(generate_workflow())))
    print("\n== 6. Concept manifests ==")
    for rel in all_manifests():
        print(f"  templates/{rel}")
    print("\n== 7. Rollback decision on a bad release ==")
    cmd_rollback(argparse.Namespace(error_rate=3.1, p95=880.0, strategy="canary"))
    print("\n== 8. Delivery metrics from sample records ==")
    print(render_metrics(summarize(_demo_records(), window_days=7)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cicdlab",
        description="CI/CD lab: pipeline simulator, workflow generator/"
                    "validator, concept manifests, gates, rollback, metrics.")
    parser.add_argument("--version", action="version",
                        version=f"cicdlab {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stages", help="list the 8 lifecycle stages").set_defaults(
        func=cmd_stages)
    sub.add_parser("demo", help="run the full guided demo").set_defaults(
        func=cmd_demo)
    sub.add_parser("validate", help="validate templates/examples/CI").set_defaults(
        func=cmd_validate)

    p = sub.add_parser("simulate", help="simulate a pipeline run")
    p.add_argument("--input", help="pipeline JSON (see examples/pipeline.json)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--fail", action="append", metavar="STAGE",
                   help="force a stage to fail (repeatable)")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("workflow", help="generate or validate a GitHub Actions workflow")
    p.add_argument("action", choices=("generate", "validate"))
    p.add_argument("file", nargs="?", help="workflow file (validate only)")
    p.add_argument("--name", default="CI")
    p.add_argument("--python", default="3.10,3.12")
    p.add_argument("--test-command",
                   default="PYTHONPATH=src python -m unittest discover -s tests -v")
    p.add_argument("--out", help="write generated workflow to this path")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.set_defaults(func=cmd_workflow)

    p = sub.add_parser("manifests", help="render Docker/K8s/Terraform/ArgoCD concepts")
    p.add_argument("--app", default="demo-api")
    p.add_argument("--tag", default="0.1.0")
    p.add_argument("--replicas", type=int, default=2)
    p.add_argument("--out", help="directory to write manifests into")
    p.set_defaults(func=cmd_manifests)

    p = sub.add_parser("gates", help="evaluate quality gates")
    p.add_argument("--scenario", choices=("good", "bad"), default="good")
    p.add_argument("--input", help="metrics JSON file")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.set_defaults(func=cmd_gates)

    p = sub.add_parser("rollback", help="rollback decision + rollout plans")
    p.add_argument("--error-rate", type=float, default=3.1)
    p.add_argument("--p95", type=float, default=880.0)
    p.add_argument("--strategy", choices=("canary", "blue-green", "rolling"),
                   default="canary")
    p.set_defaults(func=cmd_rollback)

    p = sub.add_parser("metrics", help="DORA-style metrics from sample records")
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.set_defaults(func=cmd_metrics)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
