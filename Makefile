UV = uv run --frozen
.DEFAULT_GOAL := help
# A client can invoke a launcher from a nested build. Keep stdout for JSON-RPC.
ifneq ($(filter mcp companion studio-mcp,$(MAKECMDGOALS)),)
MAKEFLAGS += --no-print-directory
endif
include scripts/studio/tasks.mk
ifneq ($(wildcard scripts/companion/tasks.mk),)
include scripts/companion/tasks.mk
else
mcp: studio-mcp
endif

.PHONY: help db setup mcp check test verify benchmark offline example doctor
help:
ifneq ($(wildcard scripts/companion/tasks.mk),)
	@echo "make try             Ask a game design question through a local MCP client"
	@echo "make demo            Play Honey Hop and compare the two makers on port 8867"
	@echo "make mcp             Start the reference server on stdio after uv sync --frozen"
	@echo "make reference-data  Export JSON Lines, relationships and source checksums"
	@echo "make dataset         Build and verify the four Hugging Face tables locally"
	@echo "make experiments     Read 480 assigned questions and their results offline"
	@echo "make companion-test  Run the local reference and conversation tests"
	@echo "make studio-mcp      Start the earlier PostgreSQL gateway"
endif
	@echo "make offline         Build the one-round demo without a database or model key"
	@echo "make evidence-desk   Build the v0.5 offline explorer and agent brief editor"
	@echo "make studio-explorer Build the offline data explorer and verify the audit"
	@echo "make studio-data     Export checked data, schemas and evidence ledgers"
	@echo "make studio-report   Render the technical report as a standalone HTML file"
	@echo "make test            Check the data and playtest evidence and run the offline test suite"
	@echo "make studio-lexical  Install text search in PostgreSQL"
	@echo "make setup           Install vector search in PostgreSQL"
	@echo "make example         Run three local MCP calls without a model key"
	@echo "make doctor          Check the active database edition and local model settings"
	@echo "make studio-sky      Start the private playtest and Studio on loopback"

db:
	docker compose up --wait -d db

setup: studio-install
doctor:
	$(UV) funatlas-studio doctor
example:
	$(UV) python -m scripts.studio.agent_example
check: studio-check
test: studio-unit
verify: studio-verify

benchmark:
	$(UV) python -m scripts.studio.benchmark
	$(UV) python -m scripts.studio.evidence_eval

offline:
	$(UV) python -m scripts.studio.trial4.site --out dist/FunAtlas.html

.PHONY: evidence-desk
evidence-desk:
	$(UV) python -m scripts.studio.evidence_desk
