# Quality gates and rollback

## Gates

| Gate | Metric | Rule | Blocking |
| --- | --- | --- | --- |
| unit-tests | test_pass_rate | >= 1.0 | yes |
| coverage | coverage_pct | >= 80 | yes |
| critical-vulns | critical_vulns | == 0 | yes |
| high-vulns | high_vulns | <= 2 | warning |
| lint-errors | lint_errors | == 0 | yes |
| p95-latency | p95_ms | <= 500 | warning |
| error-rate | error_rate_pct | <= 1.0 | yes |

Rules that matter:

- **Missing metric = failed blocking gate.** If coverage was not
  measured, promotion stops until it is.
- **Warnings are visible, not silent.** High vulnerabilities and latency
  regressions are reported on every run so they cannot be forgotten.
- **Thresholds are budgets, not targets.** Tune them from observed data;
  a gate everyone overrides is worse than no gate.

## Rollout strategies

- **Canary** — 5% → 25% → 50% → 100% of traffic, baking and checking
  error-rate/p95 gates at each step. Best default for user-facing APIs.
- **Blue-green** — full second environment, router switch, instant
  switch-back. Costs double capacity during the window.
- **Rolling** — batch replacement with `maxUnavailable: 0` and readiness
  probes. Simple; rollback is the same process in reverse.

## Rollback decision

Roll back when monitored error rate or p95 latency exceeds budget **and**
a previous healthy release exists. If no healthy target exists, the
decision says so explicitly — escalate to fix-forward or restore —
instead of pretending a rollback is possible.

Rollback steps always include data compatibility: schema changes must be
backward-compatible (expand/contract migrations) or carry their own
reviewed rollback migration. Code rollback with an incompatible schema
is how a bad deploy becomes an outage.
