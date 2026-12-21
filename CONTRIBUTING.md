# Contributing

```bash
make test        # 52 tests, must stay green
make validate    # templates/examples/workflows safety checks
make demo
```

- Python 3.10+, standard library only — no new dependencies.
- New behaviour needs a test; new templates must be generated from
  `manifests.py` (tests compare `templates/` against the renderers).
- Keep concept files clearly labelled and credential-free.
- Update the README test count when tests change.
