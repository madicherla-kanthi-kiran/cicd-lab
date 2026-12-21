# CI/CD Lab

A local, dependency-free lab for the full delivery lifecycle: an
eight-stage pipeline simulator (**plan → code → build → test → release →
deploy → operate → monitor**), a GitHub Actions workflow generator and
validator, Docker / Kubernetes / Terraform / ArgoCD concept manifests,
quality gates, rollback planning, and DORA-style delivery metrics.

Everything runs locally with the Python standard library. There are no
credentials, no deployments and no cloud accounts in this project — the
manifests are labelled concept examples with placeholder image names,
and the simulator executes nothing. The point is the shape of a safe
delivery system and the decisions inside it, made testable.

## Problem

"CI/CD" is often learned as one YAML file. In practice it is a chain of
decisions: what stops a bad change from promoting, how a release rolls
out, how you get back when it misbehaves, and how you know delivery is
improving. This lab models each decision as small, tested Python so the
behaviour can be run, broken and measured instead of just described.

## The eight stages

| Stage | What happens | Gate / evidence |
| --- | --- | --- |
| Plan | Work, acceptance criteria, risk | Reviewed issue |
| Code | Change + review, version control as source of truth | Approved PR |
| Build | Package once into an immutable, versioned artifact | Image digest |
| Test | Unit / integration / security checks on that artifact | Test + coverage + scan reports |
| Release | Promote the exact tested artifact; tag, sign, SBOM | Signed release record |
| Deploy | Progressive rollout (canary / blue-green / rolling) | Error-rate + latency gates |
| Operate | Capacity, backups, runbooks, on-call | Runbook checks |
| Monitor | SLOs and alerts feed back into planning | SLO report |

A failed stage stops the pipeline: later stages are reported `skipped`,
never silently passed. Build and test stages retry once by default.

## Quickstart

Requires Python 3.10+. No dependencies to install.

```bash
make test        # 52 tests
make demo        # guided tour: stages, failure, gates, rollback, metrics
make validate    # templates + examples + both workflows pass safety checks
make benchmark   # simulator / validator / manifest throughput

PYTHONPATH=src python3 -m cicdlab stages
PYTHONPATH=src python3 -m cicdlab simulate --fail test     # exit code 1
PYTHONPATH=src python3 -m cicdlab simulate --input examples/pipeline.json --format json
PYTHONPATH=src python3 -m cicdlab workflow generate --python 3.10,3.12
PYTHONPATH=src python3 -m cicdlab workflow validate .github/workflows/ci.yml
PYTHONPATH=src python3 -m cicdlab manifests --app orders --tag 2.0.0 --replicas 3
PYTHONPATH=src python3 -m cicdlab gates --scenario bad     # exit code 1
PYTHONPATH=src python3 -m cicdlab gates --input examples/metrics-good.json
PYTHONPATH=src python3 -m cicdlab rollback --strategy blue-green
PYTHONPATH=src python3 -m cicdlab metrics --format json
```

## What's inside

- **Pipeline simulator** (`src/cicdlab/pipeline.py`) — ordered stages,
  seeded durations/failures, retries, failure injection, artifacts and an
  event log. Same seed, same run, every time.
- **Quality gates** (`gates.py`) — blocking vs warning gates over named
  metrics (test pass rate, coverage, critical/high vulnerabilities, lint,
  p95 latency, error rate). A missing metric fails a blocking gate:
  absence of evidence is not evidence of quality.
- **Workflow generator/validator** (`workflow.py`) — generates a
  least-privilege GitHub Actions workflow (quoted `'on'`, pinned actions,
  `contents: read`, concurrency, timeout, Python matrix) and validates
  hand-written ones: structure, unpinned/moving action refs,
  `write-all`, tabs, and plaintext secrets (`${{ secrets.X }}` references
  are allowed, literal values are not).
- **Concept manifests** (`manifests.py`, rendered into `templates/`) —
  multi-stage non-root Dockerfile with healthcheck; Kubernetes
  Deployment/Service/ConfigMap/HPA with probes, resource limits,
  `runAsNonRoot`, read-only root filesystem, `maxUnavailable: 0`;
  provider-free Terraform concept; ArgoCD `Application` for GitOps
  (promotion = reviewed tag-bump commit, rollback = revert). Mutable
  `:latest` tags and plaintext secrets are rejected by checks.
- **Rollback** (`rollback.py`) — immutable release history, previous
  healthy target, error/latency threshold decision (with an explicit
  "no target — escalate" path), and canary (5/25/50/100%), blue-green
  and rolling rollout plans.
- **Delivery metrics** (`metrics.py`) — deployment frequency, lead time
  (median/p95), change failure rate, time to restore, pipeline duration
  percentiles, computed only from records you supply.

## Example: a bad release, end to end

```text
$ python3 -m cicdlab simulate --fail test
Pipeline: app-pipeline  status=failed  ...
  [FAIL] test         803s  attempts=2  injected failure
  [SKIP] release        0s  attempts=0  skipped: earlier stage failed
  [SKIP] deploy         0s  attempts=0  skipped: earlier stage failed

$ python3 -m cicdlab gates --scenario bad
Quality gates: BLOCKED (5 blocking failure(s), 2 warning(s))

$ python3 -m cicdlab rollback
Current: 1.5.0  rollback target: 1.4.0
Decision: ROLL BACK
  - error rate 3.1% exceeds 1% budget
  - p95 latency 880ms exceeds 500ms budget
```

## Design notes

- **Build once, promote the same artifact.** The release stage promotes
  the exact image the test stage verified; rollback redeploys the exact
  previous artifact, never a rebuild of old source.
- **GitOps over CI-held cluster credentials.** ArgoCD reconciles from
  Git, so CI needs no cluster access and every promotion/rollback is a
  reviewed, revertible commit.
- **Determinism over realism.** The simulator uses a seed and explicit
  failure injection so behaviour is reproducible in tests and demos.
- See [docs/architecture.md](docs/architecture.md),
  [docs/quality-gates-and-rollback.md](docs/quality-gates-and-rollback.md)
  and [docs/decisions.md](docs/decisions.md).

## Verification status

Verified locally (Python 3.12): 52 unit tests pass, `make validate`
passes, demo/benchmark run, and all 7 YAML files parse cleanly (checked
with PyYAML as an environment tool, not a project dependency).

Not verified, by design: nothing is deployed, no Docker/Kubernetes/
Terraform/ArgoCD binary or account is used, and the workflow validator
is a safety lint for common workflow shapes — not a full YAML parser or
a substitute for running CI. The prepared `.github/workflows/ci.yml`
runs the test suite on Python 3.10 and 3.12 once the repo is published.

## License

MIT — see [LICENSE](LICENSE).
