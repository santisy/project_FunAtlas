# Install the current pack and keep the historical benchmark reproducible.
STUDIO_UV ?= uv run --frozen
STUDIO_NPM ?= npm --prefix eval/v02
STUDIO_OUTPUT ?= .cache/studio/$(shell date -u +%Y%m%dT%H%M%SZ)

.PHONY: studio-install studio-lexical studio-mcp studio-check studio-unit studio-verify studio-browsers studio-qa studio-codex studio-viewer studio-profile studio-revision studio-release

studio-install:
	uv sync --frozen
	$(STUDIO_UV) funatlas-studio --pilot install --fetch
	$(STUDIO_UV) funatlas-studio --v03 install
	$(STUDIO_UV) funatlas-studio --v04 install

studio-lexical:
	uv sync --frozen
	$(STUDIO_UV) funatlas-studio --pilot install --lexical
	$(STUDIO_UV) funatlas-studio --v03 install --lexical
	$(STUDIO_UV) funatlas-studio --v04 install --lexical

studio-mcp:
	@$(STUDIO_UV) funatlas-mcp

studio-check:
	$(STUDIO_UV) ruff format --check src/funatlas/studio scripts/studio tests/studio research/maker_questions
	$(STUDIO_UV) ruff check src/funatlas/studio scripts/studio tests/studio research/maker_questions
	$(STUDIO_UV) mypy src/funatlas/studio
	$(STUDIO_UV) python -m scripts.studio.audit
	$(STUDIO_UV) python -m scripts.studio.lab
	$(STUDIO_UV) python -m scripts.studio.field.gate_study
	$(STUDIO_UV) python -m scripts.studio.field.refinement_study
	$(STUDIO_UV) python -m scripts.studio.field.admission_study
	$(STUDIO_UV) python -m scripts.studio.field.loop_audit
	$(STUDIO_UV) python -m scripts.studio.field.wiki_rules --output src/funatlas/data/field --audit eval/v04/wiki
	$(STUDIO_UV) python -m scripts.studio.field.questions --questions eval/v04/dialogue/collection.tsv
	$(STUDIO_UV) python -m scripts.studio.v4_dialogue_audit
	$(STUDIO_UV) python -m scripts.studio.reference_release
	$(STUDIO_UV) python -m scripts.studio.reference_limits
	$(STUDIO_UV) python -m scripts.studio.followup_check
	$(STUDIO_UV) python -m scripts.studio.first_turn.run check
	$(STUDIO_UV) python -m scripts.studio.deliberate.run check
	$(STUDIO_UV) python -m scripts.studio.validation_writer.run check
	$(STUDIO_UV) pytest -q scripts/studio/first_turn/test_study.py scripts/studio/deliberate/test_study.py scripts/studio/validation_writer/test_study.py research/maker_questions
	$(STUDIO_UV) python -m scripts.studio.v4_constraints --check eval/v04/dialogue/constraints/first | cmp - eval/v04/dialogue/constraints/first/summary.json
	$(STUDIO_UV) python -m scripts.studio.v4_constraints --check eval/v04/dialogue/constraints/checked | cmp - eval/v04/dialogue/constraints/checked/summary.json
	$(STUDIO_UV) python -m scripts.studio.field.audit
	$(STUDIO_UV) python -I scripts/studio/field/review_counts.py
	$(STUDIO_UV) python -m scripts.studio.field.details
	$(STUDIO_UV) python -m scripts.studio.field.shortening
	$(STUDIO_UV) python -m scripts.studio.field.repeatability
	$(STUDIO_UV) python -m scripts.studio.field.contrast_study
	$(STUDIO_UV) python -m scripts.studio.field.contrast_reviews
	$(STUDIO_UV) python -m scripts.studio.field.backfill_audit
	$(STUDIO_UV) python -m scripts.studio.field.depth_audit
	$(STUDIO_UV) python -m scripts.studio.field.depth_search
	$(STUDIO_UV) python -m scripts.studio.field.depth_answers_score
	$(STUDIO_UV) python -m scripts.studio.field.usefulness
	$(STUDIO_UV) python -m scripts.studio.v4_activation
	$(STUDIO_UV) python -m scripts.studio.v4_index --verify docs/v04/index.json
	$(STUDIO_UV) python -m scripts.studio.v4_statistics --verify docs/v04/statistics.json
	$(STUDIO_UV) python -m scripts.studio.v4_plans --verify docs/v04/plans.json
	$(STUDIO_UV) python -m scripts.studio.v4_latency --verify docs/v04/latency.json
	$(STUDIO_UV) python -m scripts.studio.v4_feedback
	$(STUDIO_UV) python -m scripts.studio.v4_timing
	$(STUDIO_UV) python -m scripts.studio.trial4.release
	$(STUDIO_UV) python -m scripts.studio.trial4.delivery

studio-unit: studio-check
	$(STUDIO_UV) pytest -q tests/studio -m 'not db and not model'

studio-verify: studio-check
	$(STUDIO_UV) pytest -q --full tests/studio --cov=funatlas.studio --cov-report=term-missing

studio-browsers:
	$(STUDIO_NPM) ci --ignore-scripts --no-fund --no-audit
	eval/v02/node_modules/.bin/playwright install chromium --only-shell

.PHONY: studio-qa-browsers
studio-qa-browsers: studio-browsers
	eval/v02/node_modules/.bin/playwright install webkit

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
studio-diner-release:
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

.PHONY: studio-sky studio-diner-release studio-field studio-explorer studio-data studio-report
studio-report:
	$(STUDIO_UV) python -m scripts.studio.v4_report --out dist/FunAtlas-v0.4-report.html

studio-explorer:
	$(STUDIO_UV) python -m scripts.studio.field.atlas --out dist/FunAtlas-v0.4-explorer.html

studio-sky:
	$(STUDIO_UV) python -m scripts.studio.workbench --sky

studio-field:
	$(STUDIO_UV) python -m scripts.studio.field.audit

studio-data:
	$(STUDIO_UV) python -m scripts.studio.v4_release --data-only --out "$(STUDIO_OUTPUT)/data"

studio-release:
	$(STUDIO_UV) python -m scripts.studio.v4_release --out "$(STUDIO_OUTPUT)/release"
