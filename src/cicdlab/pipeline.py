"""Deterministic CI/CD pipeline simulator.

Models the eight DevOps lifecycle stages as an ordered, dependency-checked
pipeline. Nothing is executed: durations and failures are simulated from a
seed so runs are reproducible in tests, demos and benchmarks.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field, asdict
from enum import Enum


class Stage(str, Enum):
    PLAN = "plan"
    CODE = "code"
    BUILD = "build"
    TEST = "test"
    RELEASE = "release"
    DEPLOY = "deploy"
    OPERATE = "operate"
    MONITOR = "monitor"


STAGE_ORDER: tuple[Stage, ...] = tuple(Stage)

STAGE_DESCRIPTIONS: dict[Stage, str] = {
    Stage.PLAN: "Define work, acceptance criteria and risk before code exists.",
    Stage.CODE: "Write and review the change; version control is the source of truth.",
    Stage.BUILD: "Compile/package once into an immutable, versioned artifact.",
    Stage.TEST: "Automated unit, integration and security checks on that artifact.",
    Stage.RELEASE: "Promote the exact tested artifact; tag, sign and record provenance.",
    Stage.DEPLOY: "Roll the release out progressively (canary / blue-green / rolling).",
    Stage.OPERATE: "Run it: capacity, backups, runbooks and on-call ownership.",
    Stage.MONITOR: "Observe users and systems; feed signals back into planning.",
}

# Sensible default commands are illustrative labels, never executed here.
_DEFAULT_COMMANDS: dict[Stage, tuple[str, ...]] = {
    Stage.PLAN: ("issue:acceptance-criteria", "risk:review"),
    Stage.CODE: ("git:commit", "review:approve"),
    Stage.BUILD: ("docker:build", "artifact:push"),
    Stage.TEST: ("pytest", "lint", "sast-scan"),
    Stage.RELEASE: ("tag:version", "sign:artifact", "sbom:generate"),
    Stage.DEPLOY: ("canary:5%", "canary:25%", "canary:100%"),
    Stage.OPERATE: ("runbook:check", "backup:verify"),
    Stage.MONITOR: ("slo:check", "alerts:route"),
}
_DEFAULT_DURATION: dict[Stage, float] = {
    Stage.PLAN: 600, Stage.CODE: 3600, Stage.BUILD: 240, Stage.TEST: 420,
    Stage.RELEASE: 120, Stage.DEPLOY: 300, Stage.OPERATE: 180, Stage.MONITOR: 240,
}
_DEFAULT_ARTIFACTS: dict[Stage, tuple[str, ...]] = {
    Stage.PLAN: ("plan.md",), Stage.CODE: ("commit",),
    Stage.BUILD: ("image:sha",), Stage.TEST: ("test-report.xml", "coverage.json"),
    Stage.RELEASE: ("release-notes.md", "sbom.json"),
    Stage.DEPLOY: ("deployment-record.json",),
    Stage.OPERATE: ("runbook.md",), Stage.MONITOR: ("slo-report.json",),
}


@dataclass(frozen=True)
class StageSpec:
    stage: Stage
    duration_s: float
    failure_rate: float = 0.0          # 0..1, simulated
    max_retries: int = 0
    commands: tuple[str, ...] = ()
    artifacts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.duration_s <= 0:
            raise ValueError(f"{self.stage.value}: duration_s must be > 0")
        if not 0.0 <= self.failure_rate <= 1.0:
            raise ValueError(f"{self.stage.value}: failure_rate must be in [0, 1]")
        if self.max_retries < 0:
            raise ValueError(f"{self.stage.value}: max_retries must be >= 0")


@dataclass
class StageResult:
    stage: str
    status: str                        # passed | failed | skipped
    attempts: int = 0
    duration_s: float = 0.0
    artifacts: list[str] = field(default_factory=list)
    message: str = ""


@dataclass
class PipelineRun:
    name: str
    seed: int
    status: str                        # passed | failed
    stages: list[StageResult]
    total_duration_s: float
    events: list[str] = field(default_factory=list)

    @property
    def failed_stage(self) -> str | None:
        for s in self.stages:
            if s.status == "failed":
                return s.stage
        return None

    @property
    def artifacts(self) -> list[str]:
        return [a for s in self.stages for a in s.artifacts]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class PipelineSpec:
    name: str = "app-pipeline"
    stages: tuple[StageSpec, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("pipeline name must not be empty")
        if not self.stages:
            raise ValueError("pipeline must contain at least one stage")
        seen = [s.stage for s in self.stages]
        if len(set(seen)) != len(seen):
            raise ValueError("duplicate stage in pipeline")
        positions = [STAGE_ORDER.index(s) for s in seen]
        if positions != sorted(positions):
            raise ValueError(
                "stages must follow lifecycle order: "
                + " -> ".join(s.value for s in STAGE_ORDER))

    @classmethod
    def default(cls, name: str = "app-pipeline",
                failure_rates: dict[str, float] | None = None) -> "PipelineSpec":
        rates = failure_rates or {}
        unknown = set(rates) - {s.value for s in STAGE_ORDER}
        if unknown:
            raise ValueError(f"unknown stage(s): {sorted(unknown)}")
        return cls(name=name, stages=tuple(
            StageSpec(stage=s, duration_s=_DEFAULT_DURATION[s],
                      failure_rate=rates.get(s.value, 0.0),
                      max_retries=1 if s in (Stage.BUILD, Stage.TEST) else 0,
                      commands=_DEFAULT_COMMANDS[s],
                      artifacts=_DEFAULT_ARTIFACTS[s])
            for s in STAGE_ORDER))

    @classmethod
    def from_dict(cls, data: dict) -> "PipelineSpec":
        stages = []
        for item in data.get("stages", []):
            try:
                stage = Stage(item["stage"])
            except (KeyError, ValueError) as exc:
                raise ValueError(f"invalid stage entry: {item!r}") from exc
            stages.append(StageSpec(
                stage=stage,
                duration_s=float(item.get("duration_s", _DEFAULT_DURATION[stage])),
                failure_rate=float(item.get("failure_rate", 0.0)),
                max_retries=int(item.get("max_retries", 0)),
                commands=tuple(item.get("commands", _DEFAULT_COMMANDS[stage])),
                artifacts=tuple(item.get("artifacts", _DEFAULT_ARTIFACTS[stage]))))
        return cls(name=str(data.get("name", "app-pipeline")), stages=tuple(stages))


def simulate(spec: PipelineSpec, seed: int = 42,
             inject_failures: set[str] | None = None,
             jitter: float = 0.1) -> PipelineRun:
    """Run the simulation.

    A failed stage stops the pipeline: later stages are ``skipped`` (never
    silently passed). ``inject_failures`` forces named stages to fail on
    every attempt, which is how demos show gate/rollback behaviour.
    ``jitter`` scales durations by a seeded factor in ``[1-jitter, 1+jitter]``;
    pass 0 for exact durations.
    """
    if not 0.0 <= jitter < 1.0:
        raise ValueError("jitter must be in [0, 1)")
    injected = inject_failures or set()
    unknown = injected - {s.value for s in STAGE_ORDER}
    if unknown:
        raise ValueError(f"unknown stage(s) to fail: {sorted(unknown)}")

    rng = random.Random(seed)
    results: list[StageResult] = []
    events: list[str] = [f"pipeline {spec.name!r} started (seed={seed})"]
    blocked = False
    for spec_stage in spec.stages:
        name = spec_stage.stage.value
        if blocked:
            results.append(StageResult(name, "skipped",
                                       message="skipped: earlier stage failed"))
            events.append(f"{name}: skipped")
            continue
        attempts = 0
        duration = 0.0
        passed = False
        while attempts <= spec_stage.max_retries:
            attempts += 1
            factor = 1.0 + rng.uniform(-jitter, jitter) if jitter else 1.0
            duration += round(spec_stage.duration_s * factor, 3)
            if name in injected:
                ok = False
            else:
                ok = rng.random() >= spec_stage.failure_rate
            if ok:
                passed = True
                break
            events.append(f"{name}: attempt {attempts} failed")
        if passed:
            results.append(StageResult(
                name, "passed", attempts, round(duration, 3),
                list(spec_stage.artifacts),
                "ok" if attempts == 1 else f"ok after {attempts} attempts"))
            events.append(f"{name}: passed in {round(duration, 1)}s")
        else:
            results.append(StageResult(
                name, "failed", attempts, round(duration, 3), [],
                "injected failure" if name in injected else "simulated failure"))
            events.append(f"{name}: FAILED after {attempts} attempt(s)")
            blocked = True
    total = round(sum(r.duration_s for r in results), 3)
    status = "failed" if blocked else "passed"
    events.append(f"pipeline {status} in {total}s")
    return PipelineRun(spec.name, seed, status, results, total, events)


def render_run(run: PipelineRun) -> str:
    lines = [f"Pipeline: {run.name}  status={run.status}  "
             f"total={run.total_duration_s:.0f}s  seed={run.seed}"]
    marks = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP"}
    for s in run.stages:
        lines.append(f"  [{marks[s.status]}] {s.stage:<8} "
                     f"{s.duration_s:7.0f}s  attempts={s.attempts}  {s.message}")
    if run.failed_stage:
        lines.append(f"Stopped at: {run.failed_stage} "
                     "(later stages skipped, nothing deployed past a failure)")
    return "\n".join(lines)
