"""Delivery metrics (DORA-style) computed from run records.

Deployment frequency, lead time for changes, change failure rate and
time to restore — measured from records the caller supplies. No invented
benchmarks: bands are the widely published DORA thresholds, labelled as
reference points, and every number here is derived from the input.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass


@dataclass
class RunRecord:
    started_at: float                  # epoch seconds
    finished_at: float
    success: bool
    is_deployment: bool = False
    caused_incident: bool = False
    restored_at: float | None = None   # when service recovered, if incident
    commit_at: float | None = None     # when the change was committed

    def __post_init__(self) -> None:
        if self.finished_at < self.started_at:
            raise ValueError("finished_at must be >= started_at")
        if self.restored_at is not None and self.restored_at < self.finished_at:
            raise ValueError("restored_at must be >= finished_at")

    @property
    def duration_s(self) -> float:
        return self.finished_at - self.started_at


def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("percentile of empty list")
    if not 0 <= pct <= 100:
        raise ValueError("pct must be in [0, 100]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


@dataclass
class DeliveryMetrics:
    runs: int
    deployments: int
    deployment_frequency_per_day: float
    success_rate_pct: float
    lead_time_median_s: float | None
    lead_time_p95_s: float | None
    change_failure_rate_pct: float | None
    mttr_s: float | None
    run_duration_p50_s: float
    run_duration_p95_s: float

    def to_dict(self) -> dict:
        return vars(self)


def summarize(records: list[RunRecord], window_days: float) -> DeliveryMetrics:
    if not records:
        raise ValueError("no records to summarize")
    if window_days <= 0:
        raise ValueError("window_days must be > 0")
    deployments = [r for r in records if r.is_deployment and r.success]
    lead_times = [r.finished_at - r.commit_at for r in deployments
                  if r.commit_at is not None]
    incidents = [r for r in deployments if r.caused_incident]
    restore_times = [r.restored_at - r.finished_at for r in incidents
                     if r.restored_at is not None]
    durations = [r.duration_s for r in records]
    return DeliveryMetrics(
        runs=len(records),
        deployments=len(deployments),
        deployment_frequency_per_day=round(len(deployments) / window_days, 4),
        success_rate_pct=round(100 * sum(r.success for r in records) / len(records), 2),
        lead_time_median_s=(round(statistics.median(lead_times), 2)
                            if lead_times else None),
        lead_time_p95_s=(round(percentile(lead_times, 95), 2)
                         if lead_times else None),
        change_failure_rate_pct=(round(100 * len(incidents) / len(deployments), 2)
                                 if deployments else None),
        mttr_s=(round(statistics.mean(restore_times), 2)
                if restore_times else None),
        run_duration_p50_s=round(percentile(durations, 50), 2),
        run_duration_p95_s=round(percentile(durations, 95), 2),
    )


def render_metrics(m: DeliveryMetrics) -> str:
    def fmt(value, unit="s"):
        return "n/a (not enough data)" if value is None else f"{value:g}{unit}"
    return "\n".join([
        f"Runs: {m.runs}  deployments: {m.deployments}  "
        f"success rate: {m.success_rate_pct:g}%",
        f"Deployment frequency: {m.deployment_frequency_per_day:g}/day",
        f"Lead time (commit -> deployed): median {fmt(m.lead_time_median_s)}, "
        f"p95 {fmt(m.lead_time_p95_s)}",
        f"Change failure rate: {fmt(m.change_failure_rate_pct, '%')}",
        f"Time to restore (mean): {fmt(m.mttr_s)}",
        f"Pipeline duration: p50 {m.run_duration_p50_s:g}s, "
        f"p95 {m.run_duration_p95_s:g}s",
    ])
