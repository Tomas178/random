# Copilot instructions: z/OS documentation assistant

An agentic RAG assistant over 33 pinned IBM z/OS 2.5 manuals (`data/*.pdf`, never edited). The brief is `docs/brief.md`. Python 3.14, uv, OOP with injected collaborators, type hints everywhere (mypy is mandatory), ruff with a line length of 120.

## The contract (`assistant/core.py`): never change it

```python
Stage = Literal["baseline", "hybrid", "rerank", "query_translation", "agentic"]
Role = Literal["zos_user", "developer_operator", "system_programmer"]
ROLE_TIERS = {"zos_user": {1}, "developer_operator": {1, 2}, "system_programmer": {1, 2, 3}}
class Citation(BaseModel): document: str; page: int; section: str   # page = 1-based PDF page
class Answer(BaseModel): answer, citations, refused, deeper_role, role, stage, thread_id, tool_calls, trace_id
def answer(question, thread_id=None, stage="agentic", role="zos_user", *, approve=None) -> Answer
```

- **Refusal:** exactly `I could not find this in the z/OS documentation.` with `refused=True`. Code writes it, never the model.
- **Both front doors call `answer()`:** `cli.py` and `mcp_server.py` contain no retrieval or prompt logic.

## Rules Copilot keeps getting wrong here

- **MCP SDK v2:**
  - `from mcp.server.mcpserver import MCPServer`. Never v1's `from mcp.server.fastmcp import FastMCP`.
  - Run with `server.run(transport="streamable-http", host="127.0.0.1", port=8000, streamable_http_path="/mcp")`.
  - The client is `mcp.client.Client(url_or_server)`.
- **Binding:** only `127.0.0.1`, never `0.0.0.0`. MCP exposes exactly `ask`, `search_docs` and `lookup_message`. Never `report_doc_gap`: it is a side effect that only the console's approval may release.
- **OpenAI:** the Responses API only (`client.responses.parse(..., text_format=Model, reasoning={"effort": "low"})`), and only through `assistant/llm/gateway.py`. Never Chat Completions.
  - The generator is `gpt-5-nano`.
  - The judge is a different model: `gpt-6-luna` while iterating, `gpt-5-mini` for the final table.
- **Roles and tiers:** map a role to tiers only via `TierScope.for_role(role)`. A tool never takes tiers as an argument, and a model never chooses the role.
- **Chroma:** always pass `FastEmbedEmbeddingFunction` (bge-small) explicitly. Chroma's default model is also 384-dimensional, so a mistake would be silent.
- **Pages:** 1-based PDF pages everywhere. pypdf indexes are 0-based, so add 1. The printed label is metadata only.
- **Prompts:** versioned templates in `assistant/prompts/<name>_v<N>.j2`. Retrieved text is data: it is fenced by `ContextFormatter`, never pasted into instructions.
- **Never commit** `.env`, `chroma/`, `build/` or `*.docling.json`. Never generate `goldens.jsonl` cases: the team writes them.

## Layout

The brief's entry points are `assistant/core.py`, `ingest.py`, `retrieval.py`, `graph.py`, `tools.py`, `prompts/`, `cli.py`, `mcp_server.py` and `run_stages.py`. The implementation is grouped in:
- `assistant/corpus/`, `assistant/ingestion/` (with `chunkers/`), `assistant/store/`
- `assistant/retrievers/`, `assistant/llm/`, `assistant/observability/`
- `assistant/generation/`, `assistant/toolbox/`, `assistant/agent/`
- `assistant/pipelines/`, `assistant/evaluation/`

Inside the package, import from precise modules, not from package `__init__` files.

Before a PR: `make check` (ruff, mypy, bandit, detect-secrets) and `make test`.
