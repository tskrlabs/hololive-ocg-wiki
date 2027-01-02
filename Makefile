# hololive-ocg-wiki — task runner.
#
# `make check` is the single verification entry point. It is what the pre-commit hook
# runs and what you should run before pushing.
#
# There is deliberately no CI: verification is local, by decision. Run `make hooks`
# once per clone to have `make check` run automatically before each commit.

.DEFAULT_GOAL := help
.PHONY: help setup hooks generate golden golden-meta fixtures volume check check-schema check-py check-ts check-api check-web check-site typecheck dev dev-api dev-web preview phone clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python and Node dependencies
	uv sync
	npm install
	@echo ""
	@echo "Run 'make hooks' to enable the pre-commit check."

hooks: ## Enable the pre-commit hook (run once per clone)
	git config core.hooksPath scripts/hooks
	@echo "✓ pre-commit hook enabled — 'make check' now runs before each commit"
	@echo "  disable with: git config --unset core.hooksPath"

generate: ## Regenerate JSON Schema, TypeScript, D1 DDL, fixtures.sql, the fixture artifacts and the card URLs
	uv run python packages/schema/scripts/generate.py
	uv run python packages/schema/scripts/generate_ddl.py
	uv run python packages/schema/scripts/generate_fixtures_sql.py
	uv run python packages/schema/scripts/generate_i18n.py
	uv run python fixtures/build_local_artifacts.py
	@# The sitemap's URL list. Rewritten only when `pipeline/build/cards.json` exists —
	@# it describes all 2,463 real cards, not the 34 fixtures, so it has no other source.
	uv run python packages/schema/scripts/check_card_urls.py

fixtures: ## Re-select the fixture card set (needs `holo-data build` output)
	uv run python packages/schema/scripts/build_fixtures.py

volume: ## Re-select the bulk local cards that put page 4 in reach (needs `holo-data build` output)
	@# Separate from `fixtures` because the two corpora answer different questions: that
	@# one is coverage (34 cards, every enum, the golden-file source), this one is volume.
	uv run python packages/schema/scripts/generate_volume_sql.py

golden: ## Regenerate the localize() golden files from the Python reference
	uv run python packages/schema/scripts/golden.py

golden-meta: ## Regenerate the card-metadata golden file, then read the diff
	@node packages/schema/scripts/golden-meta.ts

check: check-schema check-py check-ts check-api check-web typecheck ## Run every verification
	@echo ""
	@echo "✓ all checks passed"

dev: ## Run the site and the API together (two processes, Ctrl-C stops both)
	@echo "→ API on :8787 (local D1 + fixtures), site on :3000"
	@echo "  the site proxies /api to the Worker — see apps/web/nuxt.config.ts"
	@trap 'kill 0' INT TERM; \
	 $(MAKE) --no-print-directory dev-api & \
	 $(MAKE) --no-print-directory dev-web & \
	 wait

dev-api: ## Just the Worker, on local D1 + R2 fixtures (no credentials)
	@cd apps/api && npm run db:local >/dev/null && ./scripts/seed-local-r2.sh
	@cd apps/api && npx wrangler dev --local --port 8787

dev-web: ## Just the site, with HMR
	@npm run dev --workspace @holo/web

preview: ## Rehearse production: generate the site and serve it from the Worker on one port
	@# The only thing that exercises the real SPA fallback and same-origin requests.
	@# `make dev` proxies /api, which is Nuxt's behaviour, not the Worker's — this is.
	@npm run generate --workspace @holo/web
	@cd apps/api && npm run db:local >/dev/null && ./scripts/seed-local-r2.sh
	@cd apps/api && npx wrangler dev --local --port 8787

phone: ## Try this branch on a phone: the built site on your network, with the real cards
	@# Read only: the cards come from the live site's public API. No credentials, no writes.
	@NUXT_PUBLIC_IMAGE_BASE_URL=/img npm run generate --workspace @holo/web --silent >/dev/null
	@node apps/web/scripts/phone-preview.mjs

check-schema: ## Fail if the committed generated files are stale
	@uv run python packages/schema/scripts/generate.py --check
	@uv run python packages/schema/scripts/generate_ddl.py --check
	@uv run python packages/schema/scripts/generate_fixtures_sql.py --check
	@uv run python packages/schema/scripts/generate_volume_sql.py --check
	@uv run python packages/schema/scripts/generate_i18n.py --check
	@uv run python fixtures/build_local_artifacts.py --check
	@uv run python packages/schema/scripts/check_card_urls.py --check

check-py: ## Run the Python tests (schema + pipeline)
	@uv run pytest packages/schema/tests pipeline/tests -q

check-ts: ## Run the TypeScript parity tests
	@npm test --workspace @holo/schema --silent

check-api: ## Run the Worker's unit tests and the endpoint smoke test
	@npm test --workspace @holo/api --silent
	@apps/api/tests/smoke.sh

check-web: ## Run the site's unit tests (the pure modules — ADR 0006)
	@npm test --workspace @holo/web --silent

check-site: ## Build the site and assert what `nuxt generate` actually emitted
	@# Deliberately **not** part of `make check` (ADR 0009 D24). It generates the site
	@# twice — once pre-launch, once with indexing on — and `nuxt generate` alone is ~11s
	@# against `make check`'s ~46s total; the pre-commit hook should stay fast.
	@#
	@# What it covers is the build output, which no unit test can see: that the prototype
	@# route did not ship, that the pre-launch build is still unindexable, that the fonts
	@# were downloaded, and that the sitemap lists every card URL with its casing intact.
	@# Each of those is a bug this repo has actually had.
	@apps/web/tests/smoke.sh

typecheck: ## Typecheck the generated TypeScript, the Worker and the site
	@npm run typecheck --workspace @holo/schema --silent
	@npm run typecheck --workspace @holo/api --silent
	@# vue-tsc probes for `vue-router/volar/sfc-route-blocks`, which vue-router 5 no
	@# longer exports, and prints a full ERR_PACKAGE_PATH_NOT_EXPORTED stack before
	@# exiting 0 with no type errors. The plugin supports `<route>` blocks in SFCs, which
	@# Nuxt does not use — it derives routing from the file system. The trace is dropped
	@# so it cannot be mistaken for a failure; real errors still print, and a non-zero
	@# exit still fails the target.
	@npm run typecheck --workspace @holo/web --silent 2>&1 \
		| grep -v -e '^\[Vue\] Resolve plugin path failed' -e '^ *at ' -e "^ *code: 'ERR_PACKAGE_PATH_NOT_EXPORTED'" -e '^}$$' \
		; exit $${PIPESTATUS[0]}

clean: ## Remove caches and build artifacts (not generated output — that is committed)
	find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
	find . -name .pytest_cache -type d -prune -exec rm -rf {} + 2>/dev/null || true
	rm -rf .venv node_modules packages/schema/node_modules
