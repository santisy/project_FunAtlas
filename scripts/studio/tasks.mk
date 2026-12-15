# Install the current pack and keep the historical benchmark reproducible.
STUDIO_UV ?= uv run --frozen
STUDIO_NPM ?= npm --prefix eval/v02
STUDIO_OUTPUT ?= .cache/studio/$(shell date -u +%Y%m%dT%H%M%SZ)

.PHONY: studio-install studio-lexical studio-mcp studio-check studio-unit studio-verify studio-browsers studio-qa studio-codex studio-viewer studio-profile studio-revision studio-release

studio-install:
	uv sync --frozen
	$(STUDIO_UV) funatlas-studio install --fetch
	$(STUDIO_UV) funatlas-studio --current install

studio-lexical:
	uv sync --frozen
	$(STUDIO_UV) funatlas-studio install --lexical
	$(STUDIO_UV) funatlas-studio --current install --lexical

studio-mcp:
	@$(STUDIO_UV) funatlas-mcp

studio-check:
	$(STUDIO_UV) ruff format --check src/funatlas/studio scripts/studio tests/studio
	$(STUDIO_UV) ruff check src/funatlas/studio scripts/studio tests/studio
	$(STUDIO_UV) mypy src/funatlas/studio
	$(STUDIO_UV) python -m scripts.studio.audit
	$(STUDIO_UV) python -m scripts.studio.lab

studio-unit: studio-check
	$(STUDIO_UV) pytest -q tests/studio -m 'not db and not model'

studio-verify: studio-check
	$(STUDIO_UV) pytest -q --full tests/studio --cov=funatlas.studio --cov-report=term-missing

studio-browsers:
	$(STUDIO_NPM) ci --ignore-scripts --no-fund --no-audit
	eval/v02/node_modules/.bin/playwright install chromium --only-shell

studio-qa:
	$(STUDIO_UV) python -m scripts.studio.lab --repeat "$(STUDIO_OUTPUT)/play"

studio-codex:
	$(STUDIO_UV) python -m scripts.studio.arms --out "$(STUDIO_OUTPUT)/codex.json"

studio-viewer:
	$(STUDIO_UV) python -m scripts.studio.portable --out dist
	$(STUDIO_UV) python -m scripts.studio.viewer dist/FunAtlas-v0.2.html --out "$(STUDIO_OUTPUT)/viewer"

studio-profile:
	$(STUDIO_UV) python -m scripts.studio.performance --out "$(STUDIO_OUTPUT)/performance.json"

studio-revision:
	$(STUDIO_UV) python -m scripts.studio.evolution --out "$(STUDIO_OUTPUT)/evolution.json"

studio-release-v02:
	$(STUDIO_UV) python -m scripts.studio.package --out "$(STUDIO_OUTPUT)/release"

.PHONY: studio-release-v02 studio-diner studio-diner-qa
studio-release:
	$(STUDIO_UV) python -m scripts.studio.diner_release --out "$(STUDIO_OUTPUT)/release"

studio-diner:
	$(STUDIO_UV) python -m scripts.studio.workbench --diner

studio-diner-qa:
	$(STUDIO_UV) python -m scripts.studio.diner_check --out "$(STUDIO_OUTPUT)/browser"

.PHONY: studio-quick studio-quick-qa studio-quick-release
studio-quick:
	$(STUDIO_UV) python -m scripts.studio.workbench --quick

studio-quick-qa:
	$(STUDIO_UV) python -m scripts.studio.diner_check --quick --engine chromium --out "$(STUDIO_OUTPUT)/browser"

studio-quick-release:
	$(STUDIO_UV) python -m scripts.studio.quick_release --out "$(STUDIO_OUTPUT)/release"
