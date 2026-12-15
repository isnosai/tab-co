.PHONY: install build regen check validate test compat run eval

install:        ## dev tooling
	uv sync --extra dev
build:          ## compile authoring/ sources into tasks/*/documents
	uv run tabco-build-docs
regen:          ## re-run every task's generator/ (documents.py, then rubric.py), then build
	for g in $$(find authoring -path '*/generator/documents.py' | sort); do uv run python $$g || exit 1; done
	for g in $$(find authoring -path '*/generator/rubric.py' | sort); do uv run python $$g || exit 1; done
	uv run tabco-build-docs
check:          ## verify committed documents match their sources
	uv run tabco-build-docs --check
validate:
	uv run tabco-validate
test:
	uv run pytest -q
compat:         ## lab-core accepts every task (needs: uv sync --extra dev --extra run)
	LAB_ROOT=$(CURDIR) uv run python scripts/check_lab_core_compat.py
run:            ## make run TASK=<area>/<task>/<scenario> MODEL=<model>
	LAB_ROOT=$(CURDIR) uv run python -m lab_core.harness.run --model $(MODEL) --task $(TASK)
eval:           ## make eval TASK=... RUN=<run-id>
	LAB_ROOT=$(CURDIR) uv run python -m tabco.grade --run-id $(RUN) --task $(TASK)
