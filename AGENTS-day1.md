# AGENTS.md (day 1)

Instructions for AI coding agents (Copilot, Claude Code, Codex) working in this repository. This is the state on the first morning of the sprint: **no project code exists yet**. The team builds it this week, story by story, through reviewed pull requests. The brief is `docs/brief.md` (`README.md` until the first commit moves it). The team plan is `PLAN.md`, and the backlog definition is `JIRA-PLAN.md`.

## What the project is

An agentic RAG assistant that answers questions about IBM z/OS 2.5 from the 33 pinned manuals in `data/`. It cites manual, page and section, answers at the depth of the user's role, remembers the conversation, and refuses when the documentation the role may read does not hold the answer. One core function, `answer()`, serves two front doors: a console app and an MCP server over Streamable HTTP. Five retrieval stages are measured on 30 goldens written by the team.

## What exists right now

- **The brief** (`README.md`). The first commit moves it to `docs/brief.md`, and the team writes its own README.
- **`pyproject.toml` and `uv.lock`**, with the runtime dependencies pinned (Python 3.14). The project is not packaged yet: `[tool.setuptools] packages = []`.
- **`data/*.pdf`:** the 33 pinned manuals. Verify them with the brief's checksum and page-count script. Never edit or replace them with new downloads.
- **`gitignore` and `env.example`**, shipped **without their leading dots**. Until they are renamed, `.env`, `chroma/` and the Docling JSON are *not* ignored.

## Commands available today

```bash
uv sync                      # install the locked dependencies into .venv
uv run python <script>       # run anything with them
```

The first tooling PR adds the developer tooling, pinned through uv: ruff (lint and format), mypy (type checking is mandatory), bandit (security), detect-secrets and pre-commit hooks, with `make` targets for each. From then on, every PR must pass them; until it lands, keep code ruff-clean and fully typed anyway.

## Today's scope (the brief's day 1 checkpoint; nothing beyond it)

1. A repository with the brief's standard layout and a protected `main`.
2. The contract below, plus a stub `answer()`, merged before anyone builds against it. The reference repository's `day1/` folder has the code for all of today.
3. The console app and the MCP server both returning the stub through the same `answer()`. The MCP Inspector can call it.
4. Docling installed, its speed checked on each laptop, Tier 1 converted once and shared with the team (never through git), and the conversion of Tiers 2–3 split between members.
5. ADR 0001 (architecture), the team's Copilot instructions, and the `TEAM_PROCESS.md` headings.
6. 10 goldens, written by **people** from the manuals. Agents may build tooling for goldens; they never write golden cases.

## Hard rules (from the brief)

**The contract.** Implement it exactly; never change it:

```python
Stage = Literal["baseline", "hybrid", "rerank", "query_translation", "agentic"]
Role = Literal["zos_user", "developer_operator", "system_programmer"]
ROLE_TIERS = {"zos_user": {1}, "developer_operator": {1, 2}, "system_programmer": {1, 2, 3}}


class Citation(BaseModel):
    document: str  # file name, e.g. "ieab600_v2r5.pdf"
    page: int  # 1-based PDF page within that file
    section: str  # heading path


class Answer(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool
    deeper_role: Role | None
    role: Role
    stage: Stage
    thread_id: str | None
    tool_calls: list[str]
    trace_id: str | None


def answer(
    question: str, thread_id: str | None = None, stage: Stage = "agentic", role: Role = "zos_user"
) -> Answer: ...
```

**Answers and roles**
- When the documentation does not hold the answer, `answer` is exactly `I could not find this in the z/OS documentation.` and `refused` is `True`.
- Every stage honours the role: retrieval only sees chunks whose tier the role may read.
- A rewritten query may change the words, never the tiers. A model never chooses the role.
- Citations are 1-based PDF pages, not printed page numbers. Every cited page must belong to a chunk the answer actually used.

**Front doors**
- Both front doors call the same `answer()` and contain no retrieval or prompt logic of their own.

**The MCP server**
- Built with the MCP Python SDK **v2** (`MCPServer`). Never v1's `FastMCP`, which most tutorials still show.
- Bound to `127.0.0.1` only, never `0.0.0.0`.
- Exposes exactly three tools: `ask`, `search_docs` and `lookup_message`.
- Validates every input, and defaults the role to `zos_user`, the narrowest.
- The agent's side-effecting tool (`report_doc_gap`) is **never** exposed over MCP: only the console user can approve it.

**Models**
- Every model call uses the OpenAI **Responses API** (not Chat Completions).
- The generator is `gpt-5-nano`.
- The judge must be a different model: `gpt-6-luna` while iterating, `gpt-5-mini` once for the final table.
- The budget is about $25 for the whole team for the week, and it is a hard limit.

**Embeddings**
- fastembed's `BAAI/bge-small-en-v1.5`, passed to Chroma **explicitly**.

**Never**
- commit `.env`, `chroma/` or Docling JSON
- edit the PDFs
- publish the manuals outside the course (they are IBM copyright; the repository stays private)

## The layout the brief requires

```text
README.md  REPORT.md  TEAM_PROCESS.md  PRESENTATION.pdf  pyproject.toml  .env.example
.github/copilot-instructions.md  .github/instructions/*.instructions.md
docs/brief.md  docs/adr/  data/*.pdf  corpus_extra/
assistant/__init__.py  core.py  ingest.py  retrieval.py  graph.py  tools.py  prompts/
cli.py  mcp_server.py  run_stages.py  goldens.jsonl  results/  tests/test_rag.py  tests/test_mcp.py
```

More modules and packages may be added where they make the code clearer. The files above must exist and keep their meaning: for example, `python -m assistant.ingest` ingests the corpus, and `python cli.py` starts the console.

## Engineering conventions

- **Object-oriented design:**
  - Small classes with one responsibility each, with their collaborators passed in through the constructor.
  - Depend on narrow interfaces (protocols) rather than concrete clients, so tests can swap in fakes for the model, the store and the tokenizer.
- **Typing:** type hints on everything. mypy must pass; no untyped definitions in project code.
- **Tests:** offline by default, with no network calls. Mark tests that call the OpenAI API, run the judge, or need a built index, so the free suite can run on every PR.
- **One gateway for OpenAI:** all model calls go through one place, which records tokens and cost per call.
- **Prompts:** versioned template files in `assistant/prompts/`. Retrieved text is data: it goes into the model input clearly delimited, never into the instructions.
- **Tracing:** every answer, eval case and MCP call is traced in Langfuse, and tracing does nothing when the keys are missing.
- **Process:**
  - Small PRs whose branch and title carry the Jira key, each reviewed by another member.
  - A PR that changes retrieval, prompts or the agent graph includes its eval pass rate and the prediction made before running it.

## Facts about the pinned library versions

- **MCP 2.3.0**
  - The server: `from mcp.server.mcpserver import MCPServer`. Tools register with the `@server.tool(name=..., description=..., structured_output=True)` decorator.
  - Run it with `server.run(transport="streamable-http", host="127.0.0.1", port=8000, streamable_http_path="/mcp")`.
  - Pydantic return types become `structured_content`. Invalid arguments come back as an error result (`is_error=True`).
  - The client: `from mcp.client import Client`; `async with Client(url_or_server_instance) as client:`. In-process connections work for tests.
- **Docling 2.150 and docling-core 2.107**
  - `PdfPipelineOptions` has `do_ocr`, `do_table_structure`, `table_structure_options.mode`, `generate_page_images` and `heading_hierarchy_options`.
  - **Heading levels from the PDF bookmarks are off by default.** Without them every heading is level 1, which makes the chunker merge sections that should stay apart.
  - `convert(source, page_range=(first, last))` takes 1-based, inclusive pages, and provenance page numbers are absolute.
  - The chunker's tokenizer: `HuggingFaceTokenizer.from_pretrained(model_name=..., max_tokens=...)`. It counts the headings too.
  - Items come from `doc.iterate_items()`, each with a label, text, and provenance (page number and bounding box).
  - The first conversion downloads the layout and table models.
- **Chroma 1.5.9**
  - A custom embedding function implements `__call__`, `embed_query`, `name()`, `get_config()` and `build_from_config()`.
  - Only a *sparse* FastEmbed embedding function ships with Chroma.
  - Cosine distance is set through `configuration={"hnsw": {"space": "cosine"}}`. Filters look like `where={"tier": {"$in": [1, 2]}}`.
  - Chroma's default embedding model is also 384-dimensional, so forgetting to pass ours fails **silently**.
- **fastembed 0.9.1**
  - `TextEmbedding(...)` has separate `passage_embed()` and `query_embed()`.
  - A local cross-encoder is available as `fastembed.rerank.cross_encoder.TextCrossEncoder`.
- **OpenAI 3.55.0**
  - `client.responses.parse(model=..., instructions=..., input=..., text_format=PydanticModel, reasoning={"effort": "low"})` returns the result in `.output_parsed`.
  - `.usage` holds input, cached, output and reasoning token counts.
- **Langfuse 5.2.0**
  - Without keys the client disables itself.
  - Spans and generations come from `start_as_current_observation(...)`. Trace attributes come from `propagate_attributes(...)`.
  - The trace id comes from `get_current_trace_id()`. Short-lived scripts must call `flush()`.
- **DeepEval 4.3.4**
  - A custom judge subclasses `DeepEvalBaseLLM`.
  - **A metric created without `model=` silently uses DeepEval's own default model.** That costs money, and it may not differ from the generator.
- **LangGraph 1.2.22**
  - The checkpointer is `InMemorySaver` (from `langgraph.checkpoint.memory`), with memory keyed by `thread_id`.
  - `interrupt()` pauses the graph: `invoke()` returns the state with an `__interrupt__` entry, and `Command(resume=...)` continues it.
  - The node that interrupts **re-runs from its start** on resume, so it must have no side effects.
  - Keep graph state JSON-like: the checkpointer serialises it.
- **pypdf 7.1**
  - `reader.outline` and `reader.get_destination_page_number(...)` (0-based) give the bookmark tree.
  - `reader.page_labels` gives the printed page numbers.

## Traps to check for (from the brief and these libraries)

**Pages**
- Printed page numbers are not PDF page numbers: front matter is numbered in roman numerals. A printed label can occur more than once (cover pages), so map printed to PDF pages with care.
- Golden authors should record the viewer's "n of N" page.

**Message catalogues**
- Thousands of short entries. Every message chunk must carry its own message ID.
- Check Docling's reading order on multi-column pages: a message's text must stay with its own ID.
- Command references need the same check for command names.

**Identifiers**
- Identifiers differ by one character (`ISRE113`/`ISRE114`, `$D J`/`$D JES2`, `DISP=MOD`/`DISP=OLD`).
- Keyword search must keep them whole, and must not drop "stopwords" that are z/OS keywords (ON, OFF, ALL, OLD, MOD).
- Never fuzzy-match an identifier.

**Boilerplate**
- Contents, notices, accessibility appendices and back indexes repeat in every manual. Tag them so their effect on retrieval can be measured.

**Model memory**
- Models know z/OS, possibly a different release, so a fluent answer can come from the model instead of the retrieved text. Generate only from retrieved passages; refuse otherwise.

**Supply chain and secrets**
- Pin Hugging Face model revisions when loading tokenizers or models.
- Never unpickle files shared between team members.
- Checksum tables (in the brief, for example) look like secrets to scanners: keep a reviewed secrets baseline.
