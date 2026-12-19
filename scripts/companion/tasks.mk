# The checkout includes the local reference library. The Studio archive stands alone.
.PHONY: try demo companion reference-data experiments companion-check companion-test
try:
	@$(UV) python -m scripts.companion.ask

demo:
	@$(UV) python -m scripts.companion.demo

companion:
	@uv run --offline --frozen python -m scripts.companion

mcp: companion

reference-data:
	@$(UV) python -m scripts.companion.export

experiments:
	@$(UV) python -m research.companion.explorer

companion-check:
	$(UV) ruff format --check scripts/companion research/companion tests/companion
	$(UV) ruff check scripts/companion research/companion tests/companion
	MYPYPATH="$(CURDIR)/src" $(UV) mypy --explicit-package-bases --follow-imports=silent src/funatlas scripts/companion

companion-test:
	$(UV) python -m pytest -q tests/companion

test: companion-test
check: companion-check

# The dataset reader is optional and lives outside the agent environment.
DATASET_PYTHON = uv run --no-project --no-env-file --python 3.13 --with-requirements scripts/publication/requirements.txt python

.PHONY: dataset publication-check
dataset: reference-data
	@$(DATASET_PYTHON) -m scripts.publication.hub
	@$(DATASET_PYTHON) -m scripts.publication.private_upload

publication-check:
	$(UV) ruff format --check scripts/publication tests/publication
	$(UV) ruff check scripts/publication tests/publication
	$(UV) python -m pytest -q tests/publication
