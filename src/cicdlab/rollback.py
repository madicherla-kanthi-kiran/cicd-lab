"""Release history, rollout strategies and rollback decisions.

Rollback is a planned operation, not an improvisation: keep the previous
healthy release addressable, decide from error/latency signals against
thresholds, and rehearse the steps before they are needed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

STRATEGIES = ("canary", "blue-green", "rolling")
CANARY_STEPS = (5, 25, 50, 100)      # percent of traffic per step


@dataclass
class Release:
    version: str
    deployed_at: float                 # epoch seconds (caller-supplied)
    healthy: bool = True
    error_rate_pct: float = 0.0
    p95_ms: float = 0.0
    note: str = ""


@dataclass
class ReleaseHistory:
    releases: list[Release] = field(default_factory=list)

    def add(self, release: Release) -> None:
        if any(r.version == release.version for r in self.releases):
            raise ValueError(f"version {release.version!r} already recorded; "
                             "versions are immutable")
        if self.releases and release.deployed_at < self.releases[-1].deployed_at:
            raise ValueError("releases must be added in deployment order")
        self.releases.append(release)

    @property
    def current(self) -> Release | None:
        return self.releases[-1] if self.releases else None

    def rollback_target(self) -> Release | None:
        """Most recent healthy release before the current one."""
        for release in reversed(self.releases[:-1]):
            if release.healthy:
                return release
        return None


@dataclass
class RollbackDecision:
    should_rollback: bool
    reasons: list[str]
    target_version: str | None


def decide_rollback(history: ReleaseHistory, error_rate_pct: float,
                    p95_ms: float, max_error_rate_pct: float = 1.0,
                    max_p95_ms: float = 500.0) -> RollbackDecision:
    reasons: list[str] = []
    if error_rate_pct > max_error_rate_pct:
        reasons.append(f"error rate {error_rate_pct:g}% exceeds "
                       f"{max_error_rate_pct:g}% budget")
    if p95_ms > max_p95_ms:
        reasons.append(f"p95 latency {p95_ms:g}ms exceeds {max_p95_ms:g}ms budget")
    target = history.rollback_target()
    if reasons and target is None:
        reasons.append("no previous healthy release to roll back to — "
                       "escalate: fix forward or restore from backup")
    return RollbackDecision(bool(reasons) and target is not None,
                            reasons, target.version if target else None)


def rollout_plan(strategy: str, from_version: str, to_version: str) -> list[str]:
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {STRATEGIES}")
    if strategy == "canary":
        steps = [f"deploy {to_version} to {pct}% of traffic, bake, "
                 f"check error rate + p95 gates" for pct in CANARY_STEPS]
        steps.append(f"promote {to_version} to 100%; keep {from_version} "
                     "warm for instant rollback during the bake window")
        return steps
    if strategy == "blue-green":
        return [
            f"deploy {to_version} to the idle (green) environment",
            "run smoke tests against green without user traffic",
            "switch the router/load balancer from blue to green",
            f"keep blue ({from_version}) untouched; rollback is a router switch back",
            "decommission blue only after the observation window passes",
        ]
    return [
        f"replace instances one batch at a time: {from_version} -> {to_version}",
        "maxUnavailable=0 so capacity never drops during the rollout",
        "readiness probes gate each batch before the next starts",
        f"rollback: redeploy {from_version} with the same rolling steps",
    ]


def rollback_plan(history: ReleaseHistory, strategy: str = "canary") -> list[str]:
    current, target = history.current, history.rollback_target()
    if current is None:
        raise ValueError("no releases recorded")
    if target is None:
        raise ValueError("no previous healthy release to roll back to")
    return [
        f"freeze promotions; announce rollback {current.version} -> {target.version}",
        f"redeploy the exact previous artifact {target.version} "
        f"(never rebuild old source) using {strategy} steps",
        "verify error rate and p95 return inside budget",
        "check data compatibility: schema changes must be backward-compatible "
        "or rolled back with their own reviewed migration",
        f"mark {current.version} unhealthy; open an incident note before retrying",
    ]
