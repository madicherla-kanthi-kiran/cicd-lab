# Security

This is a local lab: it stores no credentials, deploys nothing and
executes no pipeline commands. Concept manifests use placeholder image
and repository names.

Practices modelled here, worth copying into real systems:

- Least-privilege CI tokens (`contents: read`), pinned action versions,
  no plaintext secrets (use the secrets context or OIDC federation).
- Non-root containers, dropped capabilities, read-only root filesystem,
  resource limits and health probes.
- Immutable artifact tags; promotion and rollback reference exact
  versions, with signing/SBOM steps in the release stage.
- GitOps deployment so CI never holds cluster credentials.

If you find a safety check that can be bypassed (for example a secret
pattern the workflow validator misses), please open an issue with a
minimal example — without any real secret in it.
