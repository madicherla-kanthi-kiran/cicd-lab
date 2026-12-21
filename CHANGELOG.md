# Changelog

## 0.1.0 — 2026-12-21

- Eight-stage pipeline simulator (plan/code/build/test/release/deploy/
  operate/monitor) with seeded runs, retries and failure injection.
- GitHub Actions workflow generator and safety validator.
- Docker, Kubernetes, Terraform and ArgoCD concept manifests with
  safety checks (non-root, probes, limits, immutable tags).
- Quality gates (blocking/warning, missing-metric failure).
- Release history, canary/blue-green/rolling rollout plans, rollback
  decision and plan.
- DORA-style delivery metrics from run records.
- CLI, demo, benchmark, examples, docs and prepared CI workflow.
  52 tests, standard library only.
