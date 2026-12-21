"""Quality gates: explicit, measurable promotion criteria.

A gate compares one named metric against a threshold. Blocking gates stop
promotion; warning gates are reported but do not stop it. A missing metric
fails a blocking gate — absence of evidence is not evidence of quality.
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field

_OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt,
        "<": operator.lt, "==": operator.eq}


@dataclass(frozen=True)
class Gate:
    name: str
    metric: str
    op: str
    threshold: float
    blocking: bool = True
    rationale: str = ""

    def __post_init__(self) -> None:
        if self.op not in _OPS:
            raise ValueError(f"{self.name}: op must be one of {sorted(_OPS)}")
        if not self.name.strip() or not self.metric.strip():
            raise ValueError("gate name and metric must not be empty")


@dataclass
class GateResult:
    gate: str
    metric: str
    value: float | None
    requirement: str
    passed: bool
    blocking: bool
    message: str


@dataclass
class GateReport:
    results: list[GateResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results if r.blocking)

    @property
    def blocking_failures(self) -> list[GateResult]:
        return [r for r in self.results if r.blocking and not r.passed]

    @property
    def warnings(self) -> list[GateResult]:
        return [r for r in self.results if not r.blocking and not r.passed]

    def to_dict(self) -> dict:
        return {"passed": self.passed,
                "results": [vars(r) for r in self.results]}


def default_gates() -> list[Gate]:
    return [
        Gate("unit-tests", "test_pass_rate", ">=", 1.0,
             rationale="Every test must pass; a red suite never promotes."),
        Gate("coverage", "coverage_pct", ">=", 80.0,
             rationale="Coverage floor keeps untested code from creeping in."),
        Gate("critical-vulns", "critical_vulns", "==", 0,
             rationale="No known critical vulnerabilities in the artifact."),
        Gate("high-vulns", "high_vulns", "<=", 2, blocking=False,
             rationale="High findings are tracked, not silently ignored."),
        Gate("lint-errors", "lint_errors", "==", 0),
        Gate("p95-latency", "p95_ms", "<=", 500.0, blocking=False,
             rationale="Performance regression is visible before users feel it."),
        Gate("error-rate", "error_rate_pct", "<=", 1.0,
             rationale="Canary error budget for promotion to full rollout."),
    ]


def evaluate_gates(gates: list[Gate], metrics: dict[str, float]) -> GateReport:
    report = GateReport()
    for gate in gates:
        requirement = f"{gate.metric} {gate.op} {gate.threshold:g}"
        if gate.metric not in metrics:
            report.results.append(GateResult(
                gate.name, gate.metric, None, requirement, False, gate.blocking,
                f"metric {gate.metric!r} missing — cannot prove the gate"))
            continue
        value = float(metrics[gate.metric])
        ok = _OPS[gate.op](value, gate.threshold)
        report.results.append(GateResult(
            gate.name, gate.metric, value, requirement, ok, gate.blocking,
            "ok" if ok else f"{value:g} does not satisfy {requirement}"))
    return report


def render_gate_report(report: GateReport) -> str:
    lines = [f"Quality gates: {'PASS' if report.passed else 'BLOCKED'} "
             f"({len(report.blocking_failures)} blocking failure(s), "
             f"{len(report.warnings)} warning(s))"]
    for r in report.results:
        mark = "PASS" if r.passed else ("FAIL" if r.blocking else "WARN")
        value = "missing" if r.value is None else f"{r.value:g}"
        lines.append(f"  [{mark}] {r.gate:<16} {r.requirement:<28} actual={value}")
    return "\n".join(lines)
