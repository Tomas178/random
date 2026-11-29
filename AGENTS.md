# AGENTS.md

Instructions for AI coding agents (Copilot, Claude Code, Codex) working in this repository.
The brief is `docs/brief.md`; the team plan is `PLAN.md`.

## Commands

- `make setup`: install the locked dependencies and dev tools (`uv sync`), plus the git hooks
- `make check`: ruff lint, format check, mypy, bandit, detect-secrets. It must pass before a PR merges.
- `make test`: free tests (no OpenAI calls). `make test-all` also runs the eval gate, which costs money.
- `day1/` is a standalone snapshot of the rebuild's day-1 code, with its own `pyproject.toml`. `make check` and `make test` cover it; never import from it.
- `python -m assistant.ingest`: build the index. `python cli.py` is the console; `python mcp_server.py` is MCP.

## Hard rules (the contract and the brief)

- `assistant/core.py` holds the contract: `Answer`, `Citation`, `ROLE_TIERS`, `REFUSAL` and the `answer()` signature. Never change them.
- The refusal string is exactly `I could not find this in the z/OS documentation.` Code writes it, never the model.
- Roles and tiers: `zos_user` reads {1}, `developer_operator` reads {1, 2}, `system_programmer` reads {1, 2, 3}.
  - Map a role to tiers only through `TierScope.for_role()`.
  - Never let a model choose the role or the tiers.
- Citations are built in code from chunk metadata. Pages are 1-based **PDF** pages, not printed pages.
- Call OpenAI only through `assistant/llm/gateway.py`, using the Responses API (never Chat Completions):
  - the generator is `gpt-5-nano`
  - the judge must be a different model: `gpt-6-luna` while iterating, `gpt-5-mini` for the final table
- MCP uses SDK v2: `from mcp.server.mcpserver import MCPServer`, never v1's `FastMCP`.
  - Bind to `127.0.0.1` only.
  - Expose exactly `ask`, `search_docs` and `lookup_message`.
  - Never expose `report_doc_gap` (it's a side effect).
- Always pass Chroma the explicit `FastEmbedEmbeddingFunction` (bge-small).
- Never commit `.env`, `chroma/`, `build/` or `*.docling.json`. Never edit `data/*.pdf`.
- Never write or generate cases in `goldens.jsonl`: the team writes them from the manuals.

## Code conventions

- OOP:
  - One class per responsibility, with collaborators injected through constructors.
  - Depend on protocols (`ModelGateway`, `ChunkSource`, `TokenCounting`, `Reranker`), so tests can pass fakes.
- Type hints everywhere: mypy is mandatory. Ruff with a line length of 120.
- The brief's layout files (`core.py`, `ingest.py`, `retrieval.py`, `graph.py`, `tools.py`, `prompts/`) are the public entry points.
  - The implementation lives in `assistant/{corpus,ingestion,store,retrievers,llm,observability,generation,toolbox,agent,pipelines,evaluation}/`.
  - Inside the package, import from precise modules, not from package `__init__` files.
- Prompts are versioned Jinja templates in `assistant/prompts/<name>_v<N>.j2`. Add a new version; don't edit one already measured.
- Before merging anything that touches retrieval, prompts or the graph, run the eval and paste the pass rate into the PR.
