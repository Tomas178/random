# Developer commands. Run `make` (or `make help`) to list them.
# Everything runs through uv, so every tool is the version locked in uv.lock.

UV ?= uv
CODE := assistant scripts cli.py mcp_server.py run_stages.py
# day1/ is a standalone snapshot (the rebuild's day-1 code) with its own settings. It runs here with
# this repository's environment, and its tests read this repository's PDFs.
DAY1 = $(MAKE) --no-print-directory -C day1 RUN="$(UV) run --project .."

.DEFAULT_GOAL := help
.PHONY: help setup hooks lint lint-fix format format-check typecheck security secrets test test-all precommit check day1-check day1-test

help: ## List the available commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "} {printf "  make %-13s %s\n", $$1, $$2}'

setup: ## Install the locked dependencies and dev tools (uv sync), then the git pre-commit hooks
	$(UV) sync
	@if [ -d .git ]; then $(UV) run pre-commit install; \
	else echo "Not a git repository yet: run 'make hooks' after 'git init' or cloning the team repo."; fi

hooks: ## Install the git pre-commit hooks (needs a git repository)
	$(UV) run pre-commit install

lint: ## Lint with ruff (no changes)
	$(UV) run ruff check .

lint-fix: ## Lint with ruff and apply its safe fixes
	$(UV) run ruff check --fix .

format: ## Format with ruff
	$(UV) run ruff format .

format-check: ## Check the formatting without changing files
	$(UV) run ruff format --check .

typecheck: ## Type-check with mypy (mandatory: must pass before a PR merges)
	$(UV) run mypy

security: ## Scan the code for security issues with bandit
	$(UV) run bandit -c pyproject.toml -q -r $(CODE)

secrets: ## Check the project's files for secrets that are not in .secrets.baseline
	@files=$$(git ls-files 2>/dev/null || find . -type f -not -path './.git/*' -not -path './.venv/*' \
		-not -path './data/*' -not -path './build/*' -not -path './chroma/*' -not -path '*/.*_cache/*' \
		-not -path '*/__pycache__/*'); \
	$(UV) run detect-secrets-hook --baseline .secrets.baseline $$files && echo "No new secrets."

test: ## Run the free tests: no OpenAI calls (skips the api and judged markers), then day1/'s
	$(UV) run pytest -m "not api and not judged"
	ZOS_DATA_DIR=../data $(DAY1) test

test-all: ## Run every test, including the eval gate (calls the OpenAI API: costs money)
	$(UV) run pytest

precommit: ## Run every pre-commit hook on all files (needs a git repository)
	$(UV) run pre-commit run --all-files

check: lint format-check typecheck security secrets day1-check ## Everything a PR must pass, except the tests

day1-check: ## Type-check and scan day1/ with its own settings (part of make check)
	$(DAY1) typecheck security

day1-test: ## Run day1/'s tests on this repository's PDFs (part of make test)
	ZOS_DATA_DIR=../data $(DAY1) test
