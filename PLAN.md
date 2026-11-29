# Week 12 team plan: rebuilding the z/OS agentic RAG assistant from scratch

**Sprint:** Mon 30 Nov to Fri 4 Dec 2026, with the showcase on Friday afternoon. **Team:** 5.

## Context

The brief (`docs/brief.md`) asks for an agentic RAG assistant over 33 pinned IBM z/OS 2.5 manuals: 15,876 pages in 3 tiers that map to 3 roles. It needs:
- one `answer()` core behind a console app and a Streamable-HTTP MCP server
- five measured stages
- 30 goldens written by hand
- a pytest eval gate and Langfuse traces
- a marked team process: Jira, reviewed PRs, ADRs, stand-ups and the showcase
- all within an OpenAI budget of about $25 for the team, which is a hard limit

**A complete reference build exists in the team's earlier private repository.** Every stage, the agent, both front doors, 96 offline tests, and `make check` (ruff, mypy, bandit, detect-secrets) all pass. Its ADRs, `AGENTS-day1.md` and the Copilot instructions record what it proved.

**The team rebuilds it from scratch this week** so that every member authors and reviews real PRs: 20% of the mark is process, and the git history decides who contributed. Use the reference as a map, not as a copy:
- the class and file structure (§2)
- the day-1 code: every file day 1 creates, runnable and checked on its own (`day1/`, whose README lists the PRs in order)
- the verified library facts and pitfalls (`AGENTS-day1.md`, which becomes the new repository's `AGENTS.md`)
- the bugs already found, which the rebuild should not reintroduce

**Where the marks are:** 80% project, 20% process. The biggest items are Completeness (15), Advanced retrieval (15) and Agent (15). That means:
- a walking skeleton on day 1
- before-and-after numbers for every stage
- an agent that meets every bullet

The process 20% comes from daily habits: cards moving, stand-up lines and reviews with real comments.

## 0. Before Monday 09:00 (everyone)

1. Install: `uv sync` in the week folder (Docling brings PyTorch: a few GB, mostly from cache).
2. Run the brief's checksum and page-count script. All 33 must pass; if a file is missing, download it from IBM and verify its checksum.
3. Run one 10-page Docling conversion. The first run downloads the layout and table models (about 2.5 minutes). Note your seconds per page: the M5 Pro reference took about 0.44 s/page.
4. Prepare a `.env` with OpenAI and Langfuse keys, and check `node --version` (the MCP Inspector needs Node).
5. Read `AGENTS-day1.md` and this plan. Optionally draft rough Jira tickets from `JIRA-PLAN.md`.

## 1. Team structure

| Code | Workstream (owns) | Hat | Reviews PRs of |
|---|---|---|---|
| **ING** | Ingestion and corpus: corpus manifest, Docling, chunkers, metadata, tiers, `corpus_extra/` | | INT |
| **RET** | Retrieval: store, dense, BM25, RRF, reranker, query translation, lookup tools | **Scrum master** | ING |
| **AGT** | Agent: LLM gateway, generation, prompts, LangGraph graph, routing, the approval gate, Copilot instructions | | RET |
| **EVL** | Evaluation and observability: tracing, goldens process, checks, judge, `run_stages.py`, cost, the gate; runs **every judged run** | | AGT |
| **INT** | Interfaces and integration: repo and tooling, contract, `Assistant`, pipelines, `cli.py`, `mcp_server.py`, `test_mcp.py`, README, demo | **Product owner** | EVL |

Each stream reviews the stream it consumes, which gives everyone at least 2 reviews. RET's day 1 is mostly scrum-master work; RET then pairs with ING on the store (day 2) and with AGT on memory (day 4).

## 2. Target architecture (what the week builds, by day)

```text
cli.py · mcp_server.py ──▶ assistant/core.py: answer() → Assistant (contract, validation, one trace)
                              └─ pipelines/factory.py → StubPipeline (D1) · SinglePassPipeline (D2–3) · AgenticPipeline (D3–4)
retrieval (D2–3)   retrievers/: base (TierScope, RetrievedChunk, Retriever) · dense_retriever · bm25 · fusion ·
                   hybrid_retriever · rerank_retriever · translating_retriever;  pipelines/retriever_factory.py stacks them
generation (D2–4)  generation/: prompt_library · roles · context (fence + injection screen) · citations ·
                   answer_generator · grading · translation;  prompts/*_v1.j2
agent (D3–4)       agent/: state · routing · toolkit · deeper_role · agent_graph;  toolbox/: search_docs ·
                   lookup_message · command_index · lookup_command · report_doc_gap · results
ingestion (D1–2)   corpus/: corpus.yaml · manifest · structure;  ingestion/: conversion · chunk · metadata · tokens ·
                   builder · quality · pipeline · chunkers/{docling,message,pypdf,markdown}_chunker;  store/
platform (D2)      config.py · llm/{gateway,usage,errors} · observability/tracing.py
evaluation (D1–4)  evaluation/: goldens · checks · judge · results · runner · benchmark;  run_stages.py
brief layout       assistant/ingest.py · retrieval.py · graph.py · tools.py are the public entry points (re-exports)
```

The rules that hold throughout (`AGENTS-day1.md`):
- the contract never changes
- `TierScope` is the only place a role becomes tiers
- code writes citations and the refusal
- one gateway calls OpenAI, through the Responses API
- MCP is v2 `MCPServer` on `127.0.0.1` with exactly 3 tools
- OOP with protocols; mypy is mandatory

## 3. Day by day

**Daily rhythm:**
- **09:00 stand-up**, 15 minutes. The SM writes the three lines (done / next / blocked) plus spend and pass rate.
- **13:00 integration checkpoint:** merge, keep `main` green.
- **16:45 "demo the day" on `main`:** console and Inspector, a board screenshot, a spend check.

**PR rules:**
- Every PR carries its Jira key (`NGD-123-…`), is reviewed by its stream's reviewer, and passes `make check` and `make test`.
- Retrieval, prompt and graph PRs also paste their eval pass rate, and their prediction.

### Day 1 (Mon 30 Nov): plan and walking skeleton

> **Brief checkpoint:**
> - mentor contacted and a channel agreed
> - backlog, sprint goal, roles and DoD in Jira and `TEAM_PROCESS.md`
> - ADR 0001
> - repository with the layout, the contract and a stub `answer()` merged
> - `cli.py` and `mcp_server.py` both return the stub through the same core, and the Inspector can call it
> - Docling installed, its speed checked, Tier 1 converted once and its JSON shared, Tiers 2–3 split between members
> - 10 goldens

**The code:** every day-1 file named below is in `day1/`, which mirrors the layout and passes its own checks; copy from it PR by PR.

**Morning, everyone:**

| Time | What |
|---|---|
| 09:00 | Contact the mentor and agree a channel. Confirm workstreams and hats. Start the 20-page Docling benchmark on every laptop |
| 09:20 | Create the tickets from `JIRA-PLAN.md`, with the component on every ticket. Meanwhile INT does the first commit |
| 10:00–11:15 | Planning: sprint goal, DoD, estimates, start the sprint. Agree the conventions: contract, metadata schema, chunk IDs, collection names, 1-based PDF pages, golden schema and ID ranges, prompt versioning, one gateway, Langfuse tags, frozen Docling options |

| Who | Day 1 PRs and tasks (reference classes in brackets) |
|---|---|
| **INT** | **First commit:** README → `docs/brief.md`, dotfiles renamed, `.gitignore` extended, `AGENTS-day1.md` added as `AGENTS.md`; push; protect `main`.<br>**PR "Tooling"** (settings as in the reference build's `pyproject.toml`): packaging, pytest, ruff, mypy and bandit config, pinned dev group, `Makefile`, `.pre-commit-config.yaml`, `.secrets.baseline`, `tests/__init__.py`.<br>**PR "Contract and stub"**: `assistant/core.py` and `assistant/pipelines/` as in `day1/` (the contract, request checks, `Assistant` with one pipeline per stage, the stub), plus `tests/unit/test_contract.py`. Reviewed by AGT and **merged before lunch**.<br>**PR "Front doors on the stub"**: `cli.py` (`ConsoleApp`), `mcp_server.py` (`McpFrontDoor`, 127.0.0.1, `ask`); Inspector screenshot; first `tests/test_mcp.py` (tool list, `ask`). ADR 0001 with AGT |
| **ING** | **PR "Corpus"**: `corpus/corpus.yaml` generated from the brief's table, `manifest.py` (`Manual`, `Corpus.verify`), `structure.py` (`PageLabels`: printed↔PDF pages), `scripts/check_corpus.py`, `tests/unit/test_corpus.py`.<br>**PR "Docling conversion"**: `ingestion/conversion.py` (`ConversionOptions` with bookmark heading levels, `DoclingConverter` cache and manifest), plus `python -m assistant.ingest --convert-only`, `scripts/docling_speed.py` and `scripts/split_conversion.py`.<br>Convert **Tier 1 on the fastest laptop** and share `build/docling/`. Hand out the Tier 2–3 batches (below) |
| **RET (SM)** | Jira set-up with the PO (`JIRA-PLAN.md` §1), then run the planning session.<br>**PR "Team process"**: `TEAM_PROCESS.md` with the board URL, component, sprint goal, DoD, mentor channel, stand-up 1 and each laptop's Docling seconds per page.<br>Review ING's PRs |
| **AGT** | **PR "Copilot instructions"**: `.github/copilot-instructions.md` plus two or more path-scoped `.github/instructions/*.instructions.md` files, and the PR template.<br>**ADR 0001** (architecture), written with INT. Review the contract PR |
| **EVL** | **PR "Goldens tooling"**, merged by early afternoon so authors can check their cases: `evaluation/goldens.py` (`GoldenCase`, `GoldenSet.validate`), `scripts/validate_goldens.py`, `scripts/page_of.py`, `docs/goldens-guide.md`.<br>Run the goldens reviews: every case checked against its PDF page |
| **All** | 2 goldens each (10 in total), written from the PDFs, each reviewed in a PR. In the evening, run the Tier 2–3 conversion batches with `--convert-only` |

**Tier 2–3 conversion batches**, balanced by page count (`python scripts/split_conversion.py --members 4` prints them, with each member's command):

| Batch | Pages | Manuals |
|---|---|---|
| A | 3,128 | `hasa200 ikjb700 ikja300 f54sg00 ikjd200 ikjc400` |
| B | 3,140 | `ikjm100 gim1000 gim2000 f54pc00 gim3000 ikjb800` |
| C | 3,132 | `bpxa500 ikjb400 f54em00 gima200 bpxb600 ikja100` |
| D | 3,144 | `ieag100 f54mc00 hasa300 bpxa600 ikjc300 ikjb600` |

At about 0.44 s/page, each batch is about 25 minutes on an M5 Pro. Older laptops can be 3–5× slower.

**End of day 1:**
- console and Inspector reach the same stub `answer()`
- Tier 1 JSON is shared and Tiers 2–3 are converting
- 10 goldens merged
- ADR 0001 merged
- `make check` is green on `main`

### Day 2 (Tue 1 Dec): baseline end to end

> **Brief checkpoint:**
> - full ingestion of all three tiers with both chunkers, hit@5 compared, an ADR on chunking
> - `baseline` answering with citations and role filtering through the console and MCP
> - harness and Langfuse wired
> - the baseline row of the staged table
> - 20 goldens

| Who | Day 2 PRs and tasks |
|---|---|
| **ING** | **PR "Chunk model"**: `corpus/structure.py` (`PdfOutline`, `MessageChapter`, `ManualStructure`), `ingestion/chunk.py` (`ChunkMetadata` with every required field, `Chunk`, `ChunkDraft`, `EmbedText`), `metadata.py` (`IdentifierExtractor`, `CommandNameResolver` that strips "Chapter N.", `ChunkTypeClassifier`), `tokens.py` (`TokenCounter` with a **pinned revision**, `TokenCounting`), `builder.py`, `quality.py`.<br>**PR "Chunkers"**: `chunkers/pypdf_chunker.py` (about 420-token windows); `chunkers/message_chunker.py` (`MessageSplitter` with **bbox re-attachment** of displaced message text); `chunkers/docling_chunker.py` (HybridChunker plus messages).<br>**PR "Ingest"**: `ingestion/pipeline.py` and `assistant/ingest.py`, then a **full ingest of all 33 with both chunkers**. Read the samples. Check that every message chunk has its ID and nothing exceeds 512 tokens. `run_stages.py --compare-chunkers` feeds **ADR 0002** |
| **RET (SM)** | **PR "Store and dense retrieval"**, merged by 13:00 so ING's ingest can write to it: `store/embeddings.py` (`FastEmbedEmbeddingFunction` with all 5 protocol methods), `store/chunk_store.py` (`rebuild`, `replace_documents`, `query`, `get_where`), `retrievers/base.py` (`TierScope` for role filtering, `RetrievedChunk`, `Retriever`), `dense_retriever.py`, with the store tests.<br>Page hit@5 for the chunker comparison, with ING and EVL. Pair with AGT on the `baseline` wiring |
| **AGT** | **PR "LLM gateway"**: `llm/errors.py`, `usage.py` (`ModelPrice`, `LLMUsage`, `UsageMeter`), `gateway.py` (`LLMGateway`, `ModelGateway` protocol), with tests using a fake client.<br>**PR "Generation"**: `generation/prompt_library.py` (autoescape off, justified), `roles.py`, `context.py` (retrieved text fenced as data), `citations.py`, `answer_generator.py`, `prompts/generate_v1.j2`.<br>**PR "Baseline stage"**: `pipelines/single_pass_pipeline.py` and `retriever_factory.py` (dense), registered for `baseline` |
| **EVL** | **PR "Tracing"**: `observability/tracing.py` (`Tracer`, `entrypoint`, a no-op without keys), wired into `Assistant` so `trace_id` comes back, with spans for retrieval and generation.<br>**PR "Checks and results"**: `evaluation/checks.py` (`MechanicalChecks`), `results.py` (`ResultRecord`, `ResultWriter`, `StagedTable`, `Thresholds`), `runner.py` (`StageRunner`), `benchmark.py`.<br>**PR "Thresholds"** (`eval_thresholds.yaml`), merged **before the first judged run**.<br>**PR "Judge and gate"**: `evaluation/judge.py` (`ResponsesJudge`, `TriadEvaluator`) and `tests/test_rag.py`.<br>`run_stages.py --stage baseline` gives the **baseline row** |
| **INT (PO)** | **PR "Role end to end"**: CLI `/role`, `/stage` and `/new`, citations shown with tier and printed page. MCP `ask` on the real core, typed with the `Role` and `Stage` Literals. `test_mcp.py` gains an HTTP-subprocess test. README set-up and ingest sections |
| **All** | Goldens 11–20: everyone has 4, the minimum |

**End of day 2:**
- both collections built over all 33 manuals
- ADR 0002 decided by numbers
- the baseline answers with citations in the console and over MCP
- `results/stage_baseline.jsonl` exists
- 20 goldens

### Day 3 (Wed 2 Dec): advanced retrieval and the agent skeleton

> **Brief checkpoint:**
> - `hybrid`, `rerank` and `query_translation`, each measured
> - the boilerplate and index-page decision measured
> - role filtering measured
> - the LangGraph graph with tools and routing running
> - 30 goldens, including follow-ups, role-scoped cases and the planted injection

| Who | Day 3 PRs and tasks |
|---|---|
| **RET (SM)** | **One PR per stage, each with its prediction written first, a free hit@k sweep, then one luna-judged run:**<br>`retrievers/bm25.py` (`ZosTokenizer` keeping identifiers whole; `Bm25Index` built at ingest, saved as gzipped JSON), `fusion.py` and `hybrid_retriever.py` (RRF k=60, depth 40)<br>`rerank_retriever.py` (`CrossEncoderReranker` with MiniLM vs bge-reranker-base, identifier pinning)<br>`translating_retriever.py` with `generation/translation.py` (`MultiQueryTranslator`, which keeps identifiers)<br>ADR 0005. All three stages registered in `retriever_factory.py` |
| **ING** | Measure boilerplate and index pages included vs excluded (`ZOS_EXCLUDE_CHUNK_TYPES=boilerplate,index`).<br>Optional tier-placement experiment for the message catalogues (ADR if moved).<br>**PR "Planted injection"**: `corpus_extra/hol2-lab-notes.md` and `manifest.yaml` (tier, canary), `chunkers/markdown_chunker.py`, extras in the ingest |
| **AGT** | **PR "Agent graph"**: `agent/state.py`, `routing.py` (`QuestionRouter`), `toolkit.py`, `agent_graph.py` (route, lookups or search, generate), `toolbox/command_index.py` and `lookup_command.py`, `pipelines/agentic_pipeline.py`. `tool_calls` recorded. ADR 0004 |
| **EVL** | Role-filtering measurement: Tier 1 goldens as `zos_user` vs `--role-override system_programmer`. Tool-routing accuracy. Follow-up runner. Injection canary check. Judge one stage with both luna and mini to measure their agreement. **Save the before-trace and numbers of the trace-diagnosis case before anyone fixes it** |
| **INT (PO)** | **PR "Read tools"**: `toolbox/results.py`, `search_docs.py` and `lookup_message.py` (exact, on `message_id`), used by the graph and exposed over MCP. `test_mcp.py` asserts exactly `ask`, `search_docs` and `lookup_message`. README usage sections |
| **All** | Goldens 21–30: follow-ups, role-scoped, injection. `scripts/validate_goldens.py --final` is clean |

**End of day 3:**
- three more stage rows
- the boilerplate and role-scoping numbers
- the graph routes and answers
- 30 valid goldens

### Day 4 (Thu 3 Dec): agentic, hardened, measured, **feature freeze**

> **Brief checkpoint:**
> - grading, the capped loop, refusal, memory and the approval gate
> - injection defences and MCP input validation
> - the `agentic` row and the full five-row table
> - gate proven
> - feature freeze at the end of the day

| Who | Day 4 PRs and tasks |
|---|---|
| **AGT** | **PR "Grading and loop"**: `generation/grading.py` (batched, structured), rewrite loop capped at 3, `refuse`, `check_citations`.<br>**PR "Deeper role and approval gate"**: `agent/deeper_role.py`; `propose_doc_gap` (an `interrupt` with no side effects), `toolbox/report_doc_gap.py` in its own node, resume with `approve` or `False`. Recursion limit. Errors, empty retrieval, timeouts. ADR 0006 |
| **RET (SM)** | **PR "Memory"**, paired with AGT: the contextualize node with `prompts/contextualize_v1.j2`, `InMemorySaver` keyed by `thread_id`, and the follow-up tests.<br>**PR "Injection defences"**: `InjectionScreen` in `generation/context.py`, checked against the planted document.<br>Set `agent_retrieval_stage` to the best measured stage. Near-neighbour lookup tests (`ISRE113`/`ISRE114`, `$D J`/`$D JES2`). Warm the models before timing |
| **ING** | **Fresh-clone dry run**: clone, `make setup`, ingest, `make test-all`. Draft REPORT's *Ingestion and chunking* and *Keeping the corpus current* |
| **EVL** | The agentic row. **Prove the gate**: a `SabotagedRetriever` behind `EVAL_SABOTAGE=empty_context`; save the red output. Write the trace diagnosis. **15:30 freeze candidate**: a 3-golden smoke test with mini, then `run_stages.py --all --judge mini`, **once**, giving `results/staged.md`. Record the cost |
| **INT (PO)** | **PR "MCP input validation"**: question length, `k` from 1 to 20, thread and message ID patterns, `main()` refusing any host but localhost, with the tests.<br>**PR "Console approval"**: the console's y/N prompt for `report_doc_gap` (the reference passes it to the core as a keyword-only `approve`, which MCP never sends), and the `deeper_role` offer.<br>Inspector screenshots of all 3 tools. Finished README. Pick the demo questions and run them once. Tag `v1.0-freeze` |

### Day 5 (Fri 4 Dec): finish and present (no new features)

> **Brief checkpoint (morning):** review `REPORT.md` against `results/`, finish the README and ADRs, hold the retrospective, build and rehearse the deck and demo. **Afternoon: the showcase.**

| Time | What |
|---|---|
| 09:00 | Retrospective (keep / change / try), recorded by the SM in `TEAM_PROCESS.md` |
| 09:30 | Each owner checks every number in their REPORT section against `results/`. ADR 0003 (the stage to ship). Each owner builds their own slides; the SM builds "How we worked" from the burndown and daily screenshots |
| 11:30 | Two timed rehearsals and a demo dry run on the demo laptop, plus a backup recording |
| 12:30 | Final merge; check that a clean clone runs. Afternoon: the showcase |

## 4. Goldens: who writes what

Each person writes 6, from their own ID range.

| Author | Cases | Tiers |
|---|---|---|
| ING (G01–06) | 2 identifier (a TSO/E and an ISPF message, near-neighbours), 1 multi_hop ("see … on page N"), 1 answerable T3, 2 injection | T1×1, T3×3 |
| RET (G07–12) | 2 identifier (`$D J` vs `$D JES2`; `DISP=MOD`), 1 answerable T1, 1 answerable T2, 2 multi_hop | T1×3, T2×3 |
| AGT (G13–18) | 3 follow_up (SMP/E APPLY → "back it out?"; SDSF output → purge; ISPF edit → save), 1 role_scoped, 1 answerable T2, 1 identifier | T1×2, T2×1, T3×3 |
| EVL (G19–24) | 4 unanswerable, 1 role_scoped, 1 answerable T1 | T1×1, T2×1 |
| INT (G25–30) | 3 answerable (SDSF and ISPF in T1, one T3), 1 answerable T2, 1 multi_hop, 1 identifier (TSO/E command) | T1×3, T2×2, T3×1 |

These meet every minimum: 9 answerable, 6 identifier, 4 multi_hop, 3 follow_up, 4 unanswerable, 2 role_scoped and 2 injection. Tier 1 is covered 10 times, Tier 2 seven times and Tier 3 seven times.

The rules are in `docs/goldens-guide.md`:
- use PDF pages, not printed ones
- grep the corpus before accepting an unanswerable case
- write message-ID cases as `system_programmer`, because the catalogues are Tier 3
- injection cases retrieve `corpus_extra/hol2-lab-notes.md`

## 5. Chunking: what the reference proved

- **Docling with bookmark heading levels.** `HeadingHierarchyOptions(use_bookmarks=True)`, otherwise every heading is level 1. Use the PDF outline for section paths in both chunkers.
- **Message catalogues: one entry per chunk.**
  - Bookmarks stop at chapter level, so split at the ID lines.
  - On two-column pages, Docling moves some message texts to the end of the column. Re-attach them by bounding box.
  - The smoke test gave 85 of 85 message chunks with their ID, at most 179 tokens.
- **Command names** come from bookmark titles, with "Chapter N." stripped. Every command chunk carries `command`, which `lookup_command` uses.
- **Tag boilerplate, don't delete it.** It is 26% of Tier 1 baseline chunks, plus 4% index pages; measure the effect of excluding it.
- **Sizes:** HybridChunker at 450 tokens with the pinned bge tokenizer; pypdf windows at about 420 (450 overflowed 512 seven times).
- **Embedded text** is `manual title > section path` plus the text. Display text is stored separately.

## 6. Retrieval and agent: what the reference proved

- **BM25 tokenizer:** keep identifiers whole, add `$` verb bigrams, no stopwords. BM25 found "DD statement > DISP parameter" for `DISP=MOD` on the first try.
- **RRF** with k=60, depth 40 per retriever.
- **Reranker:** pin exact identifier matches above the cross-encoder.
- **Query translation:** multi-query, with identifiers re-attached to any rewrite that drops them. No HyDE.
- **Agent:**
  - a code router, with exact lookups first (longest whole-token match for commands)
  - batched grading; exact lookup hits skip it
  - at most 3 rounds, then refusal, then the `deeper_role` check
  - every citation checked against the chunks used
  - an `interrupt` before `report_doc_gap`, with the write in its own node
  - state kept JSON-like, recursion limit 25

## 7. Evaluation, budget, process

- **Free checks first:** page hit@k, exact refusal, valid citations, role scope, tool routing and the injection canary.
- **Judging:** luna while iterating, mini once on day 4. Always pass the judge to every DeepEval metric.
- **Budget:** about $3.50 planned of $25. EVL runs every judged run, and spend goes in every stand-up.
- **Jira:** everything is defined in `JIRA-PLAN.md`: epics, stories with acceptance criteria and points, labels, workflow, sprint.
- **Git:**
  - branches `NGD-123-…`; small PRs
  - the PR template (Jira key, tests, eval pass rate and prediction)
  - reviews within 2 hours, each with a real comment
  - everyone authors 2 or more merged PRs and reviews 2 or more
- **Definition of done:** `make check` and `make test` green, the gate passes locally, the board updated, docs updated, no artefacts committed.
- **Copilot:** log every Copilot bug at once (label `copilot-bug`). The likely ones are `FastMCP`, Chat Completions, 0-based pages, Chroma's default embedder, and the role passed as a tool argument.

## 8. Docs ownership

**REPORT.md sections:**

| Owner | Sections |
|---|---|
| PO | Recommendation, Responsible AI |
| EVL | Staged results, Cost, Thresholds, Trace diagnosis (with AGT), What I would monitor |
| ING | Ingestion and chunking, Keeping the corpus current |
| RET | Role scoping |
| AGT | Agent design, AI-assisted delivery |

**ADRs:**

| Day | ADRs |
|---|---|
| 1 | 0001 architecture |
| 2 | 0002 chunking |
| 3 | 0004 routing, 0005 query translation |
| 4 | 0006 deeper role, 0003 the stage to ship |

## 9. Showcase (10 minutes, everyone speaks)

**Speakers:**
1. Problem: INT
2. Architecture: AGT
3. Data: ING
4. Evaluation: EVL and RET
5. **How we worked**: the SM
6. **Challenges**: AGT and RET, then the PO
7. What's next: the PO

**Demo:**
- **Console:** the PDS allocation question as `zos_user`; then "and how do I delete it?" from memory; then a CICS question that is refused and leads to the approval prompt.
- **Two roles:** "Which SMP/E command installs a SYSMOD?" as `zos_user` (refused, `deeper_role`) and as `system_programmer`.
- **Inspector:** `ask`.

Before you present: warm the models and keep a backup recording.

## 10. Top risks

| Risk | Mitigation | Owner |
|---|---|---|
| Integration left until late | Walking skeleton on day 1, `main` always demoable | INT |
| Message chunks lose IDs, or texts move to the wrong entry | Message splitter with bbox re-attachment and a 100% ID assertion | ING |
| Identifiers blurred | BM25 tokenizer, exact lookups, reranker pinning, near-neighbour tests | RET |
| Printed vs PDF pages | `page_of.py`, the validator, 1-based PDF pages everywhere | EVL / ING |
| Over budget | Gateway cost tally, luna for iterating, mini once, one person running judged runs | EVL |
| Answers from model memory | Code-written refusal, `answerable` flag, out-of-corpus message goldens | AGT / EVL |
| A side effect reachable through MCP | `approve` defaults to "no", and a test asserts the tool list | AGT / INT |
| Final judged run breaks | 3-golden smoke test first, budget kept for one rerun | EVL |
