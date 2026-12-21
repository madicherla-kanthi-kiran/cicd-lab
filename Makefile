PYTHON ?= python3
export PYTHONPATH := src

.PHONY: test demo validate benchmark workflow manifests gates rollback metrics clean

test:
	$(PYTHON) -m unittest discover -s tests -v

demo:
	$(PYTHON) -m cicdlab demo

validate:
	$(PYTHON) -m cicdlab validate
	$(PYTHON) -m cicdlab workflow validate .github/workflows/ci.yml
	$(PYTHON) -m cicdlab workflow validate templates/github-actions/ci.yml

benchmark:
	$(PYTHON) scripts/benchmark.py

workflow:
	$(PYTHON) -m cicdlab workflow generate

manifests:
	$(PYTHON) -m cicdlab manifests

gates:
	$(PYTHON) -m cicdlab gates --scenario good
	-$(PYTHON) -m cicdlab gates --scenario bad

rollback:
	$(PYTHON) -m cicdlab rollback

metrics:
	$(PYTHON) -m cicdlab metrics

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
