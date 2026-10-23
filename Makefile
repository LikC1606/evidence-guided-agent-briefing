.PHONY: help doctor self-test test docs manifest safety cleanliness cleanup-plan wheel-check wheel-install-check check release-check clean

PYTHON ?= python3

help:
	@printf '%s\n' 'EGAB developer commands:'
	@printf '%s\n' '  egab collaborate --knowledge ./knowledge - assist a main agent over JSONL'
	@printf '%s\n' '  egab benchmark-database --help - freeze and analyze CL-BENCH database experiments'
	@printf '%s\n' '  make doctor     - run CLI health check'
	@printf '%s\n' '  make self-test  - run offline collaborator preflight checks'
	@printf '%s\n' '  make test       - run pytest suite'
	@printf '%s\n' '  make docs       - check offline Markdown relative links'
	@printf '%s\n' '  make manifest   - check required release files and entrypoints'
	@printf '%s\n' '  egab protocol   - generate three-arm experiment protocol via scripts/generate_experiment_protocol.py'
	@printf '%s\n' '  egab arm-artifacts - generate isolated arm artifacts via scripts/generate_arm_artifacts.py'
	@printf '%s\n' '  egab process-metrics - aggregate route/process metrics via scripts/aggregate_process_metrics.py'
	@printf '%s\n' '  egab endpoint-metrics - aggregate valid-run endpoint metrics via scripts/aggregate_endpoint_metrics.py'
	@printf '%s\n' '  egab compare    - paired matched-arm deltas via scripts/compare_matched_arms.py'
	@printf '%s\n' '  egab report     - generate paper-facing experiment report via scripts/generate_experiment_report.py'
	@printf '%s\n' '  make safety     - run release-safety guardrails'
	@printf '%s\n' '  make cleanliness - report release files that need manual review'
	@printf '%s\n' '  make cleanup-plan - print dry-run cleanup commands for release review'
	@printf '%s\n' '  make wheel-check - build wheel and verify packaged data files'
	@printf '%s\n' '  make wheel-install-check - install wheel in clean venv and run CLI smoke checks'
	@printf '%s\n' '  make check      - run self-test, tests, docs, manifest, and safety checks'
	@printf '%s\n' '  make release-check - run check plus wheel build/install and release cleanliness review'
	@printf '%s\n' '  make clean      - remove local Python cache artifacts'

doctor:
	$(PYTHON) egab.py doctor

self-test:
	$(PYTHON) scripts/run_self_test_with_summary.py

test:
	$(PYTHON) -m pytest -q tests

docs:
	$(PYTHON) scripts/check_doc_links.py

manifest:
	$(PYTHON) scripts/check_repository_manifest.py

safety:
	$(PYTHON) scripts/check_release_safety.py

cleanliness:
	$(PYTHON) scripts/check_release_cleanliness.py

cleanup-plan:
	$(PYTHON) scripts/plan_release_cleanup.py --format markdown

wheel-check:
	$(PYTHON) scripts/check_wheel_build.py

wheel-install-check:
	$(PYTHON) scripts/check_wheel_install.py

check: self-test test docs manifest safety

release-check: check wheel-check wheel-install-check cleanliness

clean:
	rm -rf .pytest_cache __pycache__ scripts/__pycache__ tests/__pycache__ build dist *.egg-info
