# day1/: the code day 1 creates, starting from scratch

This folder is the new repository's code as it should stand at the end of day 1 (Mon 30 Nov 2026). It covers the brief's day-1 checkpoint and nothing beyond it. It mirrors the repository layout, so each file lands at the same path in the new repository, and it runs and passes its own checks on its own.

## What day 1 gets from it

- **The contract and a stub `answer()`.** These are `assistant/core.py` and `assistant/pipelines/`, merged before anyone builds against them. Later, a stage gets real answers by handing `Assistant` its own `StagePipeline`, without touching `answer()` or either front door.
- **Both front doors on the stub.** `cli.py` is the console, with a role picker and slash commands. `mcp_server.py` serves Streamable HTTP on 127.0.0.1 with one tool, `ask`, and the MCP Inspector can call it.
- **The corpus check.** `assistant/corpus/` and `scripts/check_corpus.py` verify the 33 PDFs against their pinned checksums and page counts.
- **Docling.**
  - `assistant/ingestion/conversion.py` holds the frozen options and a cache, with a manifest beside each JSON.
  - `python -m assistant.ingest --convert-only` runs the conversion.
  - `scripts/docling_speed.py` checks the speed on each laptop.
  - `scripts/split_conversion.py` splits Tiers 2–3 between members.
- **Goldens tooling for the first 10 cases.** This is `assistant/evaluation/goldens.py`, `scripts/validate_goldens.py` and `scripts/page_of.py`. People write the cases themselves, from the manuals.
- **The brief's layout.** `retrieval.py`, `graph.py`, `tools.py`, `prompts/`, `run_stages.py`, `tests/test_rag.py` and `results/` all exist, and each one says which day fills it.
- **The tooling.** `pyproject.toml`, `Makefile`, `.pre-commit-config.yaml`, `.secrets.baseline`, `.gitignore` and `.env.example`.

The same principles hold throughout:
- one class per responsibility, with collaborators passed in through constructors
- narrow protocols (`AnswerFn`, `PdfInspector`, `DocumentBackend`), so every test runs offline with fakes
- mypy on everything

## The day-1 PRs, in order (PLAN.md §3)

| PR | Owner | Files |
|---|---|---|
| First commit | INT | `.gitignore` and `.env.example` (the week's dotless files, renamed); the brief moved to `docs/brief.md`; `AGENTS.md` from `../AGENTS-day1.md` |
| Tooling | INT | `pyproject.toml`, `Makefile`, `.pre-commit-config.yaml`, `.secrets.baseline`, `tests/__init__.py`, `tests/unit/__init__.py` |
| Contract and stub (merged before lunch) | INT | `assistant/__init__.py`, `assistant/core.py`, `assistant/pipelines/`, `tests/conftest.py` (later PRs add their fixtures), `tests/unit/test_contract.py` |
| Front doors on the stub | INT | `cli.py`, `mcp_server.py`, `tests/test_mcp.py`, `tests/unit/test_cli.py` |
| Corpus | ING | `assistant/config.py`, `assistant/corpus/`, `scripts/check_corpus.py`, `tests/fakes.py`, `tests/unit/test_corpus.py` |
| Docling conversion | ING | `assistant/ingestion/`, `assistant/ingest.py`, `scripts/docling_speed.py`, `scripts/split_conversion.py`, `tests/unit/test_conversion.py`, `test_conversion_plan.py`, `test_ingest.py` |
| Goldens tooling | EVL | `assistant/evaluation/`, `scripts/validate_goldens.py`, `scripts/page_of.py`, `tests/unit/test_goldens.py` |
| Layout placeholders | INT | `assistant/retrieval.py`, `graph.py`, `tools.py`, `prompts/README.md`, `run_stages.py`, `tests/test_rag.py`, `results/.gitkeep` |

Day 1 also needs some files that are not code. The team writes them, so they are not here:
- `docs/adr/0001-architecture.md` (the reference repository has a template)
- `TEAM_PROCESS.md` (template in the reference)
- the Copilot instructions in `.github/` (template in the reference)
- `goldens.jsonl`, with the first 10 cases

## Run it

In the new repository:

```bash
make setup                         # uv sync, then the git hooks
make check test                    # ruff, mypy, bandit, detect-secrets; then the tests
make corpus                        # "OK: 33/33 manuals verified"
python scripts/docling_speed.py    # seconds per page on this laptop
python scripts/split_conversion.py --members 4 --seconds-per-page 0.5
python -m assistant.ingest --convert-only --tiers 1
python cli.py                      # the console
python mcp_server.py               # MCP; then: npx @modelcontextprotocol/inspector
```

In the reference repository it runs in place, using the root environment and the root `data/`:

```bash
make day1-check day1-test                                                # from the repository root
cd day1 && ZOS_DATA_DIR=../data uv run --project .. python scripts/check_corpus.py
```

## Left out on purpose

Everything past the day-1 checkpoint is left out:
- **Day 2:** the models and the OpenAI gateway, Langfuse tracing and the eval harness, chunking, the store, retrieval and the baseline.
- **Day 3:** the other retrieval stages, plus the graph and its tools.
- **Day 4:** the agent's grading, memory and approval gate, and the hardening of MCP input.
