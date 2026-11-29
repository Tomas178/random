# z/OS documentation assistant

An agentic RAG assistant that answers questions about IBM z/OS 2.5 from the 33 pinned IBM manuals (15,876 pages), at the depth of the person asking. A newcomer, an operator and a system programmer each search only the manual tiers their role reads, and get an answer pitched for them.

People who use the course's HOL2 system spend hours searching manuals for an exact message ID, command or JCL keyword, often against the wrong manual for their level. The assistant does that search for them. Every answer cites the manual, page and section it came from. When the documentation their role may read doesn't hold the answer, it says exactly *"I could not find this in the z/OS documentation."* rather than improvising.

**How it works:**
- Docling parses the PDFs along their structure, and each message-catalogue entry becomes its own chunk.
- Chunks are embedded with bge-small, with BM25 alongside, and every chunk carries its manual's tier.
- A LangGraph agent sends identifier questions to exact lookups, grades what it retrieves, retries at most three times, refuses honestly, remembers the conversation, and asks a human before its one side effect.
- A console app and an MCP server both call the same `answer()`.

The brief is in [`docs/brief.md`](docs/brief.md) and the team plan in [`PLAN.md`](PLAN.md).

## Architecture

```text
             ┌──────────────┐               ┌──────────────────────────┐
   user ───▶ │  cli.py      │               │  mcp_server.py           │ ◀─── MCP client (Inspector)
             │  ConsoleApp  │               │  McpFrontDoor, /mcp      │      ask · search_docs ·
             └──────┬───────┘               └────────────┬─────────────┘      lookup_message
                    │  answer(question, thread_id, stage, role)  (+ approve, console only)
                    └───────────────────┬────────────────┘
                                        ▼
                    assistant/core.py: the contract + Assistant
                                        │  PipelineFactory picks the stage
          ┌────────────────────┬────────┴───────────┬───────────────────────────┐
          ▼                    ▼                    ▼                           ▼
   SinglePassPipeline   (baseline · hybrid · rerank · query_translation)   AgenticPipeline
          │  RetrieverFactory stacks:                                       │  agent/AgentGraph:
          │  dense → +BM25 (RRF) → +cross-encoder → +multi-query            │  contextualize → route →
          │                                                                 │  lookups | search → grade →
          ▼                                                                 │  rewrite (≤3) → generate →
   generation/AnswerGenerator: numbered, fenced passages; code builds       │  check citations → refuse →
   citations and the refusal                                                │  deeper_role → interrupt →
          │                                                                 │  report_doc_gap (approved)
          ▼                                                                 ▼
   ChromaDB (chroma/) + BM25 (build/indexes)     llm/LLMGateway → OpenAI Responses API     Langfuse traces
```

Roles read tiers: `zos_user` reads 1, `developer_operator` reads 1–2, and `system_programmer` reads 1–3. `TierScope.for_role()` is the only place a role becomes tiers.

## Set up

1. **Install.** Requires [uv](https://docs.astral.sh/uv/) and Python 3.14 (uv fetches it):

   ```bash
   make setup            # uv sync (dependencies and dev tools), then the git pre-commit hooks
   cp .env.example .env  # add OPENAI_API_KEY and the Langfuse keys; never commit .env
   ```

   `pip install -e .` also works if your training venv is active.
2. **Check the corpus.** All 33 PDFs must be the pinned copies:

   ```bash
   python scripts/check_corpus.py   # OK: 33/33 manuals verified; tiers {1: 9, 2: 8, 3: 16}
   ```

## Ingest

```bash
python -m assistant.ingest                          # both chunkers, all 33 manuals + corpus_extra/
python -m assistant.ingest --chunker pypdf --tiers 1
python -m assistant.ingest --convert-only --files hasa200_v2r5.pdf ieag100_v2r5.pdf
python -m assistant.ingest --chunker docling --files f54mc00_v2r5.pdf --page-range 396 405
```

- **Docling conversion** runs once per manual and is cached in `build/docling/`. Each `*.docling.json` has a manifest beside it.
  - On an M5 Pro it took about 0.44 s/page on a 10-page test, so the whole corpus is roughly 1.5–2 hours on one laptop.
  - Split it across laptops with `--convert-only`, then share `build/docling/` through the team channel, never through git.
- **Re-running** a full ingest rebuilds each collection, so no orphaned chunks remain.
- **Reports:** every run writes `build/reports/ingest_<chunker>.json` and `samples_<chunker>.md`. Read the samples before trusting the chunks.

## Use it

**Console.** Choose your role at the prompt, or pass `--role`. A role change applies from your next question.

```bash
python cli.py
python cli.py --role developer_operator --stage hybrid
python cli.py --question "What does ISPF message ISRE113 mean?" --role system_programmer
```

Inside the console:
- `/role` changes role
- `/stage` changes stage
- `/new` starts a new conversation
- `/quit` leaves

When the agent refuses, it may name a deeper role (offering to switch) and ask to report the gap to `doc_gaps.jsonl`.

**MCP server**, Streamable HTTP on `127.0.0.1` only:

```bash
python mcp_server.py                        # http://127.0.0.1:8000/mcp
npx @modelcontextprotocol/inspector         # Transport: Streamable HTTP, URL: http://127.0.0.1:8000/mcp
```

- **Tools:** `ask`, `search_docs` and `lookup_message`. `report_doc_gap` is never exposed.
- **Validation:**
  - questions of up to 2,000 characters
  - `k` from 1 to 20
  - roles and stages from fixed lists, with the role defaulting to `zos_user`
  - message IDs and thread IDs checked by pattern

**Walking skeleton.** `ZOS_STUB=1` makes both front doors answer through the core with no index and no API calls.

## Test and evaluate

```bash
make test                                    # free: no OpenAI calls (skips the api and judged markers)
make test-all                                # + the eval gate (tests/test_rag.py) and the real MCP cases
python run_stages.py --stage baseline        # results/stage_baseline.jsonl, mechanical checks only
python run_stages.py --stage agentic --judge luna
python run_stages.py --all --judge mini      # the final five-row table, results/staged.md (once, day 4)
python run_stages.py --compare-chunkers      # free retrieval-only hit@k (ADR 0002)
EVAL_SABOTAGE=empty_context make test-all    # proves the gate goes red
```

The goldens are written by the team, by hand, from the manuals: see [`docs/goldens-guide.md`](docs/goldens-guide.md). The thresholds are in [`eval_thresholds.yaml`](eval_thresholds.yaml).

## Developer commands

| Command | What it does |
|---|---|
| `make setup` / `make hooks` | `uv sync`, then install the pre-commit hooks |
| `make lint`, `make lint-fix`, `make format`, `make format-check` | ruff |
| `make typecheck` | mypy. Mandatory: it must pass before a PR merges |
| `make security`, `make secrets` | bandit; detect-secrets against `.secrets.baseline` |
| `make check` | All of the above: what a PR must pass |
| `make precommit` | Every pre-commit hook on every file |
| `make day1-check`, `make day1-test` | `day1/`, the rebuild's day-1 code, with its own settings (part of `make check` and `make test`) |

## Repository map

| Path | Responsibility |
|---|---|
| `assistant/core.py` | **The contract**: `Answer`, `Citation`, `ROLE_TIERS`, `REFUSAL`, `answer()`. Also `Assistant`, the one core both front doors call, and the error types |
| `assistant/config.py` | `Settings`: models, paths, `k`, token limits, the agent's limits; `ZOS_*` overrides |
| `assistant/corpus/` | `corpus.yaml`: the 33 manuals' tier, kind, pages and SHA-256. `manifest.py`: `Corpus` and the planted `ExtraDocument`s. `structure.py`: bookmarks, sections, boilerplate pages, message chapters, printed↔PDF pages |
| `assistant/ingestion/` | `conversion.py`: Docling with frozen options, cached. `chunk.py`: chunk and metadata. `metadata.py`: identifiers, command names, chunk types. `tokens.py`: the bge tokenizer. `builder.py`: the one metadata policy. `quality.py`: the QA report. `pipeline.py`: the ingestion pipeline |
| `assistant/ingestion/chunkers/` | `docling_chunker.py`: the candidate chunker. `message_chunker.py`: one message per chunk. `pypdf_chunker.py`: the baseline. `markdown_chunker.py`: `corpus_extra/` |
| `assistant/store/` | `embeddings.py`: fastembed bge-small for Chroma. `chunk_store.py`: clean rebuild, tier-filtered query, exact metadata lookups |
| `assistant/retrievers/` | `base.py`: `TierScope`, `RetrievedChunk`, `Retriever`. Then `dense_retriever.py`, `bm25.py` (tokenizer that keeps identifiers whole), `fusion.py` (RRF), `hybrid_retriever.py`, `rerank_retriever.py` (cross-encoder that keeps identifier matches pinned), `translating_retriever.py` (multi-query) |
| `assistant/retrieval.py`, `tools.py`, `graph.py`, `ingest.py` | The brief's standard-layout entry points: re-exports, plus `python -m assistant.ingest` |
| `assistant/llm/` | `gateway.py`: the only OpenAI caller (Responses API, structured output, retries). `usage.py`: prices, token and cost meters. `errors.py` |
| `assistant/observability/tracing.py` | `Tracer`: a Langfuse adapter, a no-op without keys, entrypoint tags |
| `assistant/generation/` | `answer_generator.py`: cited answers; code writes the refusal. `context.py`: fenced passages and the injection screen. `citations.py`. `roles.py`: role profiles. `prompt_library.py`: versioned prompts. `grading.py`: the retrieval grader. `translation.py`: multi-query and follow-up contextualisation |
| `assistant/prompts/` | `generate_v1`, `grade_v1`, `translate_v1`, `contextualize_v1` (Jinja) |
| `assistant/toolbox/` | `search_docs.py`, `lookup_message.py` (exact), `command_index.py` (longest whole-token match), `lookup_command.py`, `report_doc_gap.py` (the approval-gated side effect), `results.py` (typed results, `ChunkSource`) |
| `assistant/agent/` | `state.py`, `routing.py` (code router), `deeper_role.py`, `toolkit.py`, `agent_graph.py` (the LangGraph graph: loop cap, memory, `interrupt`) |
| `assistant/pipelines/` | `base.py`, `stub_pipeline.py`, `planned_pipeline.py`, `single_pass_pipeline.py`, `agentic_pipeline.py`, `retriever_factory.py` (stage stacking), `factory.py` |
| `assistant/evaluation/` | `goldens.py`: schema and validation. `checks.py`: mechanical checks. `judge.py`: DeepEval judge and triad. `results.py`: records, thresholds, `staged.md`. `runner.py`: `StageRunner`, sabotage. `benchmark.py`: chunker hit@k |
| `cli.py`, `mcp_server.py`, `run_stages.py` | The console, the MCP server and the stage runner (the brief's front doors and results) |
| `scripts/` | `check_corpus.py`, `page_of.py` (printed↔PDF page), `validate_goldens.py` |
| `tests/` | `test_mcp.py`, `test_rag.py` (the brief's two), plus `unit/` (offline, with fakes) |
| `corpus_extra/` | The planted prompt-injection document and its manifest (tier, canary) |
| `docs/` | `brief.md`, `adr/` (decisions), `goldens-guide.md` |
| `results/` | `stage_<name>.jsonl`, `staged.md`, `chunker_comparison.md` (all committed) |
| `AGENTS.md`, `.github/` | Instructions for AI coding agents and Copilot; the PR template |
| `data/` | The 33 pinned IBM manuals: never edited, and IBM copyright, so the repository stays private |
| `pyproject.toml`, `uv.lock`, `Makefile` | Pinned dependencies and dev tools; the `make` targets |
| `.pre-commit-config.yaml`, `.secrets.baseline` | The commit hooks (format, lint, types, security, secrets) and the reviewed secrets baseline |
| `.env.example`, `eval_thresholds.yaml` | The keys and optional `ZOS_*` settings; the pass thresholds, declared before the first judged run |
| `REPORT.md`, `TEAM_PROCESS.md` | The brief's report, and the team's process record (board, definition of done, stand-ups, retro) |
| `PLAN.md`, `JIRA-PLAN.md` | The day-by-day plan for rebuilding from scratch, and how to set the sprint up in Jira |
| `AGENTS-day1.md`, `day1/` | The rebuild's day-1 start: the agent instructions (they become `AGENTS.md`), and every file of code day 1 creates, runnable and checked on its own |

## Team

| Member | Workstream | Hat |
|---|---|---|
| _name_ | Ingestion and corpus (ING) | |
| _name_ | Retrieval (RET) | Scrum master |
| _name_ | Agent (AGT) | |
| _name_ | Evaluation and observability (EVL) | |
| _name_ | Interfaces and integration (INT) | Product owner |
