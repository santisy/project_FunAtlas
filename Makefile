UV = uv run --frozen
.DEFAULT_GOAL := help
include scripts/studio/tasks.mk

.PHONY: help db setup mcp check test verify benchmark offline
help:
	@echo "make offline         Build the one-round demo without a database or model key"
	@echo "make test            Check the archived study and run the offline test suite"
	@echo "make studio-lexical  Install text search in PostgreSQL"
	@echo "make setup           Install vector search in PostgreSQL"
	@echo "make studio-quick    Start the private playtest and Studio on loopback"

db:
	docker compose up --wait -d db

setup: studio-install
mcp: studio-mcp
check: studio-check
test: studio-unit
verify: studio-verify

benchmark:
	$(UV) python -m scripts.studio.benchmark
	$(UV) python -m scripts.studio.evidence_eval

offline:
	$(UV) python -m scripts.studio.diner_site --quick --out dist/FunAtlas.html
