# ADR 0001: One core, two front doors, stages as strategies

- Status: Proposed (day 1: accept at planning)
- Deciders: the team (INT and AGT drafted it)

## Context

The brief requires a console app and an MCP server over Streamable HTTP that both call one `answer()`, with no retrieval or prompt logic of their own. Five stages must be selectable on identical goldens, and every stage honours the user's role. A team of five builds the parts in parallel from day 1.

## Decision

- **The contract is exactly the brief's** (`assistant/core.py`), merged first. `answer()` adds one keyword-only argument, `approve: Callable[[dict], bool] | None = None`:
  - The console passes a y/N prompt.
  - MCP and the eval pass nothing, which means "reject", so `report_doc_gap` can never run from them and no graph thread is left suspended at its `interrupt`.
- **`Assistant` is the core.** It validates the request, picks the stage's pipeline, opens one trace, and returns `Answer`. `Assistant.run()` also returns the retrieved chunks, usage and latency for the evaluation.
- **Stages are strategies:**
  - `SinglePassPipeline` serves baseline, hybrid, rerank and query_translation, which differ only in their retriever.
  - `AgenticPipeline` wraps the LangGraph graph.
  - `RetrieverFactory` stacks each stage on the previous one.
  - `StubPipeline` (`ZOS_STUB=1`) is the walking skeleton.
- **Role scoping has one choke point**, `TierScope.for_role()`. Tools take the role from their caller (graph state or a validated MCP argument), never from a model.
- **One gateway** (`llm/gateway.py`) is the only code that talks to OpenAI: Responses API, structured outputs, low reasoning effort, token and cost tally.
- **One tracing adapter** (`observability/tracing.py`) is the only code that talks to Langfuse; it does nothing without keys.
- **The code is object-oriented, with collaborators injected.** Components depend on protocols (`ModelGateway`, `ChunkSource`, `TokenCounting`, `Reranker`, `Retriever`), so tests and the gate's sabotage run can swap implementations.

## Alternatives considered

- **Front doors calling the pipelines directly.** Rejected: it duplicates validation and tracing, and breaks "one `answer()`".
- **An `Answer.pending_approval` field and a separate `resume()` API.** Rejected: it changes the contract, and leaves suspended graph threads behind when MCP never resumes.
- **A function per stage with if/else on `stage`.** Rejected: stages can't be swapped or tested in isolation, and the sabotage run would need special cases.

## Consequences

- From day 1, CLI, MCP, retrieval, the agent and the evaluation can be built in parallel against the stub.
- A new stage is one class plus one line in the factory. Without keys, tracing and the walking skeleton still work.
- Everyone has to keep to the boundaries. `AGENTS.md` and `.github/copilot-instructions.md` encode them.
