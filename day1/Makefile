# Developer commands. Run `make` (or `make help`) to list them.
# Everything runs through uv, so every tool is the version locked in uv.lock.
# Inside the reference repository this folder runs in place, with the root environment and PDFs:
#   make -C day1 check test RUN="uv run --project .." ZOS_DATA_DIR=../data

RUN ?= uv run
CODE := assistant scripts cli.py mcp_server.py run_stages.py

.DEFAULT_GOAL := help
.PHONY: help setup hooks lint lint-fix format format-check typecheck security secrets test precommit check corpus console mcp

help: ## List the available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "} {printf "  make %-13s %s\n", $$1, $$2}'

setup: ## Install the locked dependencies and dev tools (uv sync), then the git pre-commit hooks
	uv sync
	@if [ -d .git ]; then $(RUN) pre-commit install; \
	else echo "Not a git repository yet: run 'make hooks' after 'git init' or cloning the team repo."; fi

hooks: ## Install the git pre-commit hooks (needs a git repository)
	$(RUN) pre-commit install

lint: ## Lint with ruff (no changes)
	$(RUN) ruff check .

lint-fix: ## Lint with ruff and apply its safe fixes
	$(RUN) ruff check --fix .

format: ## Format with ruff
	$(RUN) ruff format .

format-check: ## Check the formatting without changing files
	$(RUN) ruff format --check .

typecheck: ## Type-check with mypy (mandatory: must pass before a PR merges)
	$(RUN) mypy

security: ## Scan the code for security issues with bandit
	$(RUN) bandit -c pyproject.toml -q -r $(CODE)

secrets: ## Check the tracked files for secrets that are not in .secrets.baseline
	@files=$$(git ls-files 2>/dev/null || find . -type f -not -path './.git/*' -not -path './.venv/*' \
		-not -path './data/*' -not -path './build/*' -not -path '*/.*_cache/*' -not -path '*/__pycache__/*'); \
	$(RUN) detect-secrets-hook --baseline .secrets.baseline $$files && echo "No new secrets."

test: ## Run the tests: all offline on day 1 (no OpenAI calls, no index, no Docling models)
	$(RUN) pytest

precommit: ## Run every pre-commit hook on all files (needs a git repository)
	$(RUN) pre-commit run --all-files

check: lint format-check typecheck security secrets ## Everything a PR must pass, except the tests

corpus: ## Verify the 33 PDFs against their pinned checksums and page counts
	$(RUN) python scripts/check_corpus.py

console: ## Start the console front door
	$(RUN) python cli.py

mcp: ## Serve MCP at http://127.0.0.1:8000/mcp (then: npx @modelcontextprotocol/inspector)
	$(RUN) python mcp_server.py
