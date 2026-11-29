---
applyTo: "assistant/agent/**,assistant/toolbox/**,assistant/generation/**,assistant/pipelines/**,assistant/graph.py,assistant/tools.py"
---

# The agent and the tools: what Copilot must not get wrong

- **The role comes from graph state.** It is never a tool argument a model fills in, and every tool resolves it through `TierScope.for_role()`. A rewrite may change the query, never the tiers.
- **Routing is a rule in code** (`QuestionRouter`): message IDs → `lookup_message`; `$` commands, `KEYWORD=value` and known UPPERCASE names → `lookup_command`; everything else → `search_docs`. Lookups are exact: never fuzzy-match `ISRE113` to `ISRE114`, and the longest whole-token match wins (`$D JES2` is not `$D J`).
- **The loop is capped.** Search, then grade; rewrite and search again at most `agent_max_iterations` (3) times; then refuse. Keep `AgentGraph.RECURSION_LIMIT`.
- **Code writes the citations and the refusal.**
  - The generator returns passage numbers; `CitationBuilder` maps them to chunk metadata.
  - `check_citations` drops any page that is not in a used chunk of a readable tier.
- **The approval gate:**
  - `report_doc_gap` is the only side effect. `propose_doc_gap` calls `interrupt()` and must have no side effects, because it re-runs on resume.
  - The file write lives in its own node.
  - `AgentGraph.run()` resumes with `approve(payload)` if given, and with `False` otherwise.
- **State** holds plain JSON-like values only (dicts, lists, str), so the checkpointer never meets an unknown type.
- **`deeper_role`:** higher-tier chunks are graded, never generated from and never cited.
- **Injected dependencies:** components depend on protocols (`ModelGateway`, `ChunkSource`, `Retriever`); keep them so tests run with fakes.
