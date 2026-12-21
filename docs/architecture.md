# Architecture

```text
plan -> code -> build -> test -> release -> deploy -> operate -> monitor
                                  |           |
                           quality gates   canary gates
                                  |           |
                                  +-- rollback decision (error rate / p95)
```

## Modules

| Module | Responsibility |
| --- | --- |
| `pipeline.py` | Stage model, ordering rules, seeded simulation, retries, failure injection |
| `gates.py` | Blocking/warning quality gates over named metrics |
| `workflow.py` | GitHub Actions YAML generation + safety validation |
| `manifests.py` | Docker/Kubernetes/Terraform/ArgoCD concept renderers + safety checks |
| `rollback.py` | Release history, rollout strategies, rollback decision and plan |
| `metrics.py` | DORA-style metrics from run records |
| `cli.py` | `stages/simulate/workflow/manifests/gates/rollback/metrics/validate/demo` |

## Flow of a change

1. **Build once.** The build stage produces one immutable artifact
   (image digest). Every later stage acts on that artifact, so what was
   tested is exactly what ships.
2. **Gates decide promotion.** Test/coverage/vulnerability gates guard
   release; error-rate and latency gates guard each canary step.
3. **GitOps deploys.** Promotion is a reviewed commit bumping the image
   tag in the manifests ArgoCD watches. CI holds no cluster credentials.
4. **Rollback is a revert + redeploy** of the previous healthy artifact,
   decided from monitored signals against budgets, not from panic.
5. **Metrics close the loop.** Deployment frequency, lead time, change
   failure rate and restore time show whether delivery is improving.

## Boundaries

- The simulator executes no commands; stage commands are labels.
- Manifests are concept examples with placeholder names (`example/…`).
- The workflow validator checks safety properties, not full YAML syntax.
