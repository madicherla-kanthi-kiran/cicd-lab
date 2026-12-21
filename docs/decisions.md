# Decisions

1. **Standard library only.** The lab must run anywhere Python 3.10+
   runs, with nothing to install and no supply chain to audit. The cost
   is a hand-rolled workflow validator instead of a YAML parser; it is
   scoped and labelled as a safety lint accordingly.
2. **Seeded simulation, not real execution.** Reproducible runs make
   failure behaviour testable. Failure injection (`--fail test`) exists
   so demos show the stopped pipeline, not just the happy path.
3. **Immutable artifacts and versions.** `:latest` tags and duplicate
   release versions are rejected in code. Promotion and rollback always
   reference an exact version.
4. **Least privilege by default.** Generated workflows request
   `contents: read`; the validator flags `write-all`, unpinned actions
   and plaintext secrets. Pods run non-root with dropped capabilities
   and no service-account token.
5. **GitOps shape for deployment.** The ArgoCD example keeps cluster
   credentials out of CI and makes promotion/rollback reviewed commits.
6. **No invented numbers.** Metrics are computed from supplied records;
   benchmark output describes this machine only; no prices, no fake
   production claims.
