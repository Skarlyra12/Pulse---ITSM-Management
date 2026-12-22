# Pulse developer commands. Run `make help` for the list.
# Gate targets run the same commands as the matching CI steps. `make check` is the fast
# subset; CI additionally builds the web app, runs e2e against the full stack, and scans
# history for secrets.

.DEFAULT_GOAL := help
# make never rebuilds this file: without the empty rule, an implicit rule could write it
# from another file (for example Makefile.sh) before a target runs (FM-01).
Makefile: ;
API := apps/api
UV := uv run --project $(API)
# Host-side run targets read the repository's root .env, if present. Tests never do.
WITH_ENV := set -a; [ ! -f "$(CURDIR)/.env" ] || . "$(CURDIR)/.env"; set +a;

.PHONY: help
help: ## List available commands
	@grep -hE '^[a-z][a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-16s %s\n", $$1, $$2}'

# --- Setup -----------------------------------------------------------------------

.PHONY: setup
setup: ## Install API (uv) and web (npm) dependencies and the Playwright browser
	cd $(API) && uv sync --frozen
	npm ci
	npx -w @pulse/e2e playwright install chromium

# --- Running ---------------------------------------------------------------------

.PHONY: up
up: ## Build and start the full stack; returns once every service is healthy
	docker compose up --build --wait

.PHONY: down
down: ## Stop the stack (data is kept; use `docker compose down -v` to erase it)
	docker compose down

.PHONY: services
services: ## Start only PostgreSQL and Redis (for running the API or tests on the host)
	docker compose up --wait postgres redis

.PHONY: logs
logs: ## Follow logs from every service
	docker compose logs --follow

.PHONY: api-dev
api-dev: ## Run the API on the host with auto-reload (needs `make services` and a root .env)
	$(WITH_ENV) cd $(API) && uv run uvicorn --factory pulse.main:create_app --reload --port 8000

.PHONY: web-dev
web-dev: ## Run the web app on the host with hot reload
	$(WITH_ENV) npm run dev

# --- Stack commands with fixed recipes (FM-01) ---
# Each recipe is one script in scripts/stack/ and nothing else: no variable, no argument.
# Design and limits: docs/engineering/ai-engineering/maintenance/fm-01-routine-stack-commands.md

.PHONY: app-refresh
app-refresh: ## Rebuild and restart api, worker, scheduler and web; refuses if the schema would change
	@sh scripts/stack/app-refresh.sh

.PHONY: app-stop
app-stop: ## Stop api, worker, scheduler and web (PostgreSQL, Redis and volumes stay)
	@sh scripts/stack/app-stop.sh

.PHONY: db-report
db-report: ## Read-only report: databases with size and connections, schema version, row counts
	@sh scripts/stack/db-report.sh

.PHONY: db-report-role
db-report-role: ## One-time setup of the read-only role that `make db-report` uses
	@sh scripts/stack/db-report-role.sh

.PHONY: migration-rehearsal
migration-rehearsal: ## Try pending migrations (up, back, up) on a database of its own, then remove it
	@sh scripts/stack/migration-rehearsal.sh

.PHONY: bench-variants
bench-variants: ## The whole variant benchmark suite in one container run (hours); report in dist/bench/
	@sh scripts/stack/bench-variants.sh

# --- Database --------------------------------------------------------------------

.PHONY: migrate
migrate: ## Apply migrations up to the latest revision (reads the root .env)
	$(WITH_ENV) cd $(API) && uv run alembic upgrade head

.PHONY: migration
migration: ## Create a migration from model changes: make migration name="add event logs"
	@test -n "$(name)" || (echo 'usage: make migration name="describe the change"' && exit 1)
	$(WITH_ENV) cd $(API) && uv run alembic revision --autogenerate -m "$(name)"

# --- Quality gates -----------------------------------------------------------------

.PHONY: lint
lint: ## Ruff (lint + format check), import contracts and ESLint
	$(UV) ruff check $(API) scripts
	$(UV) ruff format --check $(API) scripts
	cd $(API) && uv run lint-imports
	npm run lint

.PHONY: format
format: ## Apply Ruff formatting and safe fixes
	$(UV) ruff format $(API) scripts
	$(UV) ruff check --fix $(API) scripts

.PHONY: typecheck
typecheck: ## Mypy (strict) and TypeScript in every workspace
	cd $(API) && uv run mypy
	$(UV) mypy --config-file $(API)/pyproject.toml scripts
	npm run typecheck

.PHONY: test-unit
test-unit: ## API unit tests (no services needed)
	cd $(API) && uv run pytest -m "not integration"

.PHONY: test
test: test-web ## All API tests, unit and integration (needs `make services`), and the web tests
	cd $(API) && uv run pytest --cov

.PHONY: test-web
test-web: ## Web component and library tests (Vitest, jsdom; no services needed)
	npm run test -w @pulse/web -- --coverage

.PHONY: e2e
e2e: ## Playwright end-to-end tests against the running stack (needs `make up`)
	npm run e2e

.PHONY: contracts
contracts: ## Regenerate the OpenAPI document and TypeScript types
	$(UV) python scripts/export_openapi.py
	npm run contracts:generate

.PHONY: contracts-check
contracts-check: contracts ## Fail if the committed contract differs from the code
	@test -z "$$(git status --porcelain -- packages/contracts)" || \
		(git status --short -- packages/contracts; git diff -- packages/contracts; \
		 echo "Contract out of date or uncommitted: run 'make contracts' and commit." && exit 1)

# --- Licenses and SBOM ---------------------------------------------------------------

.PHONY: notices
notices: ## Regenerate THIRD_PARTY_NOTICES.md from the lockfiles
	$(UV) python scripts/third_party_notices.py

.PHONY: notices-check
notices-check: ## Fail if THIRD_PARTY_NOTICES.md does not match the lockfiles
	$(UV) python scripts/third_party_notices.py --check

.PHONY: sbom
sbom: ## CycloneDX SBOMs of the API and web runtime dependencies, in dist/sbom/
	@mkdir -p dist/sbom
	uv export --project $(API) --frozen --no-dev --no-emit-project --preview-features sbom-export \
		--format cyclonedx1.5 > dist/sbom/pulse-api.cdx.json
	npm sbom --omit dev --sbom-format cyclonedx --workspace apps/web > dist/sbom/pulse-web.cdx.json
	@echo "Wrote dist/sbom/pulse-api.cdx.json and dist/sbom/pulse-web.cdx.json"

.PHONY: agents-check
agents-check: ## Agent configuration: permission policy, sandbox, roles and guard, shared rules, links, ADRs
	$(UV) python scripts/check_agent_config.py

.PHONY: check
check: agents-check lint typecheck test contracts-check notices-check ## Fast gates (CI also builds web, runs e2e, scans secrets)
