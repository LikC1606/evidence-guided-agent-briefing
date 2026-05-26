.PHONY: help doctor self-test test safety check clean

PYTHON ?= python

help:
	@printf '%s\n' 'EGAB developer commands:'
	@printf '%s\n' '  make doctor     - run CLI health check'
	@printf '%s\n' '  make self-test  - run offline collaborator preflight checks'
	@printf '%s\n' '  make test       - run pytest suite'
	@printf '%s\n' '  make safety     - run release-safety guardrails'
	@printf '%s\n' '  make check      - run self-test, tests, and safety checks'
	@printf '%s\n' '  make clean      - remove local Python cache artifacts'

doctor:
	$(PYTHON) egab.py doctor

self-test:
	$(PYTHON) egab.py self-test

test:
	$(PYTHON) -m pytest -q tests

safety:
	$(PYTHON) scripts/check_release_safety.py

check: self-test test safety

clean:
	rm -rf .pytest_cache __pycache__ scripts/__pycache__ tests/__pycache__ *.egg-info
