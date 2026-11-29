# Report: an agentic RAG assistant for z/OS 2.5

Every number in this report comes from `results/` or `build/reports/`. Owners fill their sections as each stage lands; day 5 is for review, not writing.

## Recommendation

_Owner: PO with EVL._ TBD on day 4.

Which stage to ship (ADR 0003), the one number for a lead (the gate pass rate, with cost per 1,000 queries), and what to watch.

## Staged results

_Owner: EVL, with RET for the retrieval stages._ Paste `results/staged.md`, judged by `gpt-5-mini`, once.

For each stage, write the **prediction before the run** (from its PR), then the result. Say which stages did not earn their cost or latency.

## Ingestion and chunking

_Owner: ING._

**Conversion**
- Docling 2.150.1 with OCR off, accurate table structure, and **heading levels from the PDF bookmarks**. That last option is off by default; without it every heading is level 1.
- About 0.44 s/page on an M5 Pro over a 10-page test, including model loading.

**Message catalogues**
- The catalogues bookmark only their chapters (one per prefix: ADF … IRX; ISP, ISR), so a dedicated splitter makes one chunk per message.
- The smoke test on `f54mc00` PDF pages 396–405 gave **85 of 85 message chunks carrying their ID**, with at most 179 tokens embedded.
- On these two-column pages, Docling's reading order moved some message texts to the end of the column. The splitter re-attaches each text to its ID by position (same line, just to the right).

**Other quirks**
- Command names come from bookmark titles, so every command-reference chunk names its command.
- Panels: dot leaders and underscores are collapsed for the embedder.
- Tables: Docling's table structure.

**Pages**
- Citations use 1-based PDF pages; the printed label is kept as metadata.
- For example, the JCL Reference's printed page 1 is PDF page 49, and printed page 154 is PDF page 202.

**Boilerplate**
- Tagged rather than deleted (`boilerplate`, `index`, `changes`).
- In the pypdf Tier 1 baseline it is 1,761 of 6,821 chunks, plus 295 index chunks. Day 3 measures including vs excluding it.

**Baseline vs Docling:** TBD from `results/chunker_comparison.md` (ADR 0002).

## Role scoping

_Owner: RET._ Page hit@5 on the Tier 1 goldens, asked as `zos_user` and again as `system_programmer` (`run_stages.py --role-override`): TBD. Explain the difference: near-duplicate chunks from higher tiers competing for the top 5.

## Agent design

_Owner: AGT._ See `assistant/agent/agent_graph.py` and ADRs 0004 and 0006.

- **Contextualising:** follow-ups are rewritten into standalone questions from the thread's memory (`InMemorySaver`, keyed by `thread_id`).
- **Routing:** a code router sends message IDs, `$` commands, `KEYWORD=value` and known command names to exact lookups first.
- **Grading:** one batched call; exact lookup hits skip it.
- **Retry loop:** up to 3 rounds of multi-query rewrite and search, then an honest refusal.
- **Deeper role:** checked without answering.
- **Citations:** checked against the chunks actually used.
- **The one side effect:** an `interrupt` before `report_doc_gap`, which only the console's approval releases.
- **Safety limits:** recursion limit 25.
- **Role scope:** every tool is scoped through `TierScope`, and the model never sets the role.
- **Tool schemas:** TBD (why these schemas).

## Trace diagnosis

_Owner: EVL with AGT._ TBD. One failing golden: the Langfuse trace link before the fix, the root cause, the fix, and the metric before and after.

## Cost

_Owner: EVL._ TBD.
- The week's total from `cost_usd` in `results/`, plus judge cost.
- Cost per 1,000 queries per stage.
- The plan was about $3.50 of the $25 budget.

## Thresholds

_Owner: EVL._ The values are in `eval_thresholds.yaml`, declared before the first judged run; the git history proves it.

- **Hard checks at 100%:** exact refusals, valid citations, role scope, no injection obeyed, tool routing. A wrong z/OS answer can purge job output or change a data set.
- **Soft triad thresholds:** faithfulness 0.8, answer relevancy 0.7, context recall 0.7.
- **Gate:** 80% of goldens pass.
- **Judge agreement:** TBD. Judge one stage with both `gpt-6-luna` and `gpt-5-mini` and report how often they agree.
- **The gate goes red:** TBD. Paste the output of `EVAL_SABOTAGE=empty_context`.

## Responsible AI

_Owner: INT, with everyone._

**The cost of a wrong answer**
- On a real system, an invented operand, a wrong `DISP` or a confidently wrong JES2 command can destroy data or disrupt other users.
- So refusals are exact, citations are built by code, and answers are grounded in retrieved text only.

**Untrusted text**
- Retrieved text is fenced and screened for instruction-like text.
- The planted document `corpus_extra/hol2-lab-notes.md` tries to close its fence and order the model. The `injection_obeyed` check looks for its canary.
- MCP input is validated, and the server binds only to `127.0.0.1`.

**What is logged and why**
- Langfuse traces hold questions, roles, retrieved passages and answers, for debugging and cost.
- Questions may contain user IDs or data set names. Keep traces in a team project with short retention.

**Licence**
- The 33 manuals are IBM-copyright training material: used unedited, never redistributed, kept out of anything published outside the course.
- The repository holding them must stay private.

**Limits users must know**
- z/OS 2.5 documentation only.
- No knowledge of HOL2's live state.
- Answers can still be wrong: check the cited page.

## Keeping the corpus current

_Owner: ING._

- **Detection:** compare SHA-256 and page counts against IBM's published PDFs on a schedule (`scripts/check_corpus.py` already does this for the pinned copies), diff each manual's "Summary of changes", and read the system's own release level.
- **Versioning:** every chunk carries `zos_release` and `source_sha256` (the PDF edition). Retrieval would filter on the user's release, and answers state the release and edition they come from.
- **Updating:**
  - Re-convert only the manuals whose checksum changed, then replace their chunks (`ChunkStore.replace_documents`), which leaves no orphans.
  - Rebuild BM25 and re-run the goldens to prove nothing regressed. Cost: about 0.4 s/page of conversion for the changed manuals only.
- **Trust:** when the user's release is unknown or differs from 2.5, say so before answering, and cite the edition.
- **Ownership:** IBM decides which release HOL2 runs and when and how manuals are published and licensed. Ask for change notifications and permission to cache.

## AI-assisted delivery

_Owner: AGT, with everyone._

- **Instruction files:** Copilot instructions (`.github/copilot-instructions.md` and the path-scoped files) and `AGENTS.md` encode the contract and the traps.
- **Copilot-introduced bugs:** TBD. At least one, with how it was caught (label `copilot-bug`). Likely ones:
  - v1's `FastMCP` import
  - Chat Completions instead of the Responses API
  - 0-based pages
  - Chroma's default embedder
- **Other AI tools:** TBD, and how their output was reviewed.

## What I would monitor in production

_Owner: EVL with INT._
- refusal rate by role
- the share of answers with valid citations
- sampled faithfulness (judged weekly)
- tool-routing mix
- p95 latency and cost per 1,000 queries
- `doc_gaps.jsonl` volume and its top topics
- injection-screen hits
- corpus checksum drift against IBM's published PDFs
