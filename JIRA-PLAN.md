# JIRA-PLAN.md: defining the sprint in Jira

The brief: one Jira backlog the team writes itself, in the NGD project, with the team's component on **every** ticket. Boards, filters and marking select your work by that component, so a ticket without it does not count. Create the tickets before the day-1 planning session; planning splits, estimates and orders them. The day-by-day schedule these tickets follow is in `PLAN.md`.

## 1. Set up (day 1, 09:20; the SM and PO, 20 minutes)

1. **Component:** your instructor gives you `ngx_AI_team<N>`. Save a filter called *Team N*: `project = NGD AND component = ngx_AI_team<N> ORDER BY Rank`. Point the board at it.
2. **Issue types:**
   - **Epic** per workstream
   - **Story**, user-facing
   - **Task**, technical or process
   - **Sub-task**, e.g. one per golden author
   - **Bug**, including Copilot bugs
3. **Workflow:** `To Do → In Progress → In Review → Done`. Use Jira's **Flag** for blocked work, with a comment saying what blocks it and who unblocks it.
4. **Fields on every ticket:**
   - Component
   - Assignee (the owner)
   - Story points (stories)
   - Epic link
   - Labels
   - A due date for the brief's day
   - The reviewer's name in the description
5. **Labels:**
   - `day1` … `day5`: the brief checkpoint the ticket serves
   - `spike`
   - `eval`: needs an eval run in its PR
   - `copilot-bug`
   - `docs`
6. **Estimation:** Fibonacci story points, 1 · 2 · 3 · 5, where **5 = one person-day**. Split anything bigger. Estimate every story at planning, before it starts.
7. **The sprint:**
   - One sprint, *Week 12*, from Mon 30 Nov 11:15 to Fri 4 Dec 17:00.
   - Start it straight after planning, so the burndown has a baseline.
   - Paste the sprint goal into Jira and into `TEAM_PROCESS.md`:

   > By Friday, a z/OS user of any role can ask one shared core, from the console or over MCP, and get a cited answer at their depth or an honest refusal, with all five stages measured on 30 team-written goldens within budget.

## 2. Templates (copy into the description)

**Story**

```text
As a <z/OS newcomer | developer/operator | system programmer | team member | tech lead>,
I can <capability> so that <benefit>.

Acceptance criteria
- [ ] <observable, testable outcome>
- [ ] <test or command that proves it, e.g. `make test` passes test_x>
- [ ] <metric where relevant, e.g. hit@5 recorded in results/>
Reviewer: <name>    Definition of done: TEAM_PROCESS.md
```

**Bug** (and `copilot-bug`)

```text
What happened / expected / how found (test, review, trace) / fix PR / Copilot prompt if relevant
```

## 3. Epics

| Epic | Owner | Goal |
|---|---|---|
| E1 Walking skeleton and interfaces | INT | One core, two front doors, a validated MCP boundary, the README a marker can follow |
| E2 Ingestion and corpus | ING | 33 manuals verified, converted once, chunked by structure, every required metadata field |
| E3 Retrieval | RET | Dense → hybrid → rerank → query translation, each measured; exact lookups |
| E4 Agent | AGT | A LangGraph agent with routing, grading, a capped loop, refusal, memory and the approval gate |
| E5 Evaluation and observability | EVL | 30 goldens, mechanical and judged checks, the gate, traces, the staged table, cost |
| E6 Team process and docs | SM / PO | Jira, `TEAM_PROCESS.md`, ADRs, `REPORT.md`, Copilot instructions |
| E7 Showcase | PO | Deck, demo, rehearsal |

## 4. The backlog

The `NGD-…` keys are assigned by Jira. The day columns match `PLAN.md` §3.

### E1 Walking skeleton and interfaces (INT; reviewed by ING)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| As a team, we have a repository with the standard layout and a protected main | 2 | 1 | The first commit has the brief at `docs/brief.md` and dotfiles renamed; `main` is protected (PR plus 1 approval); `.env`, `chroma/`, `build/` and the Docling JSON are ignored |
| As a developer, I can run `make check`, `make test` and pre-commit hooks for lint, format, types, security and secrets | 3 | 1 | `make check` is green; `pre-commit run --all-files` passes; the dev tools are pinned in `uv.lock` |
| As a team, the contract and a stub `answer()` are merged so everyone builds against them | 2 | 1 | `Answer` and `Citation` fields exactly the brief's; `REFUSAL` exact; `answer()` returns a stub (as in `day1/`); `test_contract` passes |
| As a z/OS user, I can type a question in the console and get an answer from the core | 2 | 1 | `python cli.py` with a role picker answers through `answer()`; `/role`, `/stage`, `/new`, `/quit` work |
| As an MCP client, I can call `ask` over Streamable HTTP from the MCP Inspector | 3 | 1 | Served at `http://127.0.0.1:8000/mcp`; a screenshot of the Inspector calling `ask`; `test_mcp` lists the tools |
| As any user, my chosen role applies end to end, and a change applies from my next question | 3 | 2 | Role in CLI and MCP; MCP defaults to `zos_user`; citations show tier and printed page |
| As an MCP client, I can search the docs and look up a message by ID, and no side effect is exposed | 2 | 3 | Exactly `ask`, `search_docs` and `lookup_message`; no `report_doc_gap`; a test asserts the tool list |
| As an MCP client, every input is checked before it reaches the core | 3 | 4 | Lengths, `k` from 1 to 20, `Role` and `Stage` Literals, ID patterns; localhost only; bad input returns an error result; tested |
| As a marker, I can install, ingest and run pytest from the README alone | 2 | 4–5 | A fresh-clone dry run succeeds; the README covers set-up, ingest, roles, MCP and Inspector, tests, team |
| As a presenter, the demo questions are chosen and run once | 1 | 4 | A script with five questions; each verified on `main` |

### E2 Ingestion and corpus (ING; reviewed by RET)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| Spike: Docling speed and options on our laptops | 1 | 1 | Seconds per page recorded per laptop in `TEAM_PROCESS.md`; options frozen (OCR off, accurate tables, bookmark heading levels) |
| As a team, the 33 manuals are verified against the pinned manifest | 2 | 1 | `corpus.yaml` lists tier, kind, pages and sha256 for all 33; `check_corpus.py` gives OK 33/33 |
| As a team, every PDF is converted once with the agreed options and shared | 3 | 1 | Tier 1 JSON shared on day 1; Tiers 2–3 in batches A–D; each JSON has a manifest (sha256, fingerprint) |
| As a retriever, every chunk carries the brief's required metadata | 3 | 2 | A test asserts every `REQUIRED_METADATA` field; Chroma values are scalars; printed page kept |
| As a newcomer looking up a message, every message chunk carries its message ID | 5 | 2 | One entry per chunk; displaced message text re-attached by bounding box; the QA report shows 100% of message chunks with an ID |
| As a team, a pypdf baseline chunker exists to beat | 2 | 2 | Windows of about 420 tokens, never crossing a page; nothing above 512 embedded tokens |
| As a team, re-running ingestion leaves no orphaned chunks | 2 | 2 | A full run rebuilds; a partial run replaces only its documents; tested |
| As a tech lead, the chunker choice is backed by hit@5 (ADR 0002) | 2 | 2 | `results/chunker_comparison.md` committed; ADR 0002 decided by it |
| As a user, boilerplate and index pages don't crowd out answers | 2 | 3 | Hit@5 measured with them included vs excluded; the decision recorded |
| As a security reviewer, a planted injection document is in the corpus | 2 | 3 | `corpus_extra/` document plus manifest (tier, canary) ingested into both collections |

### E3 Retrieval (RET; reviewed by AGT)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| As any user, retrieval only ever reads my role's tiers | 3 | 2 | `TierScope.for_role` is the only mapping; the store filters by tier; tested for each role |
| As a user, the baseline answers with citations within my role's tiers | 3 | 2 | `stage="baseline"` works in the console and MCP; the baseline row exists |
| As a z/OS user asking about `ISRE113` or `DISP=MOD`, BM25 finds the exact passage | 3 | 3 | The tokenizer keeps identifiers whole (near-neighbour tests); BM25 saved as JSON, not pickle; tier mask tested |
| As a tech lead, hybrid search (BM25 + dense, RRF) is measured | 3 | 3 | Prediction in the PR; hit@k and the judged row; latency and cost in `results/` |
| As a tech lead, the cross-encoder reranker is measured, and kept or dropped on evidence | 3 | 3 | Two models compared; identifier pinning; results by golden kind |
| As a newcomer using everyday words, query translation finds the manual's terms | 3 | 3 | Multi-query keeps identifiers; ADR 0005; row measured |
| As the agent, exact lookups exist for message IDs and commands | 3 | 3 | `lookup_message` exact on `message_id`; `lookup_command` longest whole-token match; tier-scoped tests |

### E4 Agent (AGT; reviewed by EVL)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| As the team, Copilot and agents know our real constraints | 2 | 1 | `.github/copilot-instructions.md` plus two or more path-scoped files, and `AGENTS.md` |
| As the team, every model call goes through one gateway with a cost tally | 3 | 2 | Responses API only; structured output; timeouts; a `UsageMeter` cost per call |
| As any user, answers come only from retrieved passages, pitched at my role, with valid citations or the exact refusal | 5 | 2 | Code builds citations; the refusal is exact; fenced context; tests with a fake gateway |
| As a user, identifier questions go to the exact lookups before semantic search | 3 | 3 | Code router; `tool_calls` recorded; ADR 0004 |
| As a user, my follow-up question is understood from the conversation | 3 | 4 | `InMemorySaver` keyed by `thread_id`; a contextualize step; a test of "and how do I back it out?" |
| As a user, the agent grades what it retrieves and retries at most 3 times before refusing | 5 | 4 | Batched grading; the loop cap is tested; recursion limit set |
| As a refused user, I'm told which deeper role's manuals cover it, without seeing their content | 2 | 4 | `deeper_role` set; higher-tier chunks never generated from or cited; ADR 0006 |
| As a security reviewer, retrieved text is treated as data and the planted instruction is never obeyed | 3 | 4 | Passages fenced as data; instruction-like text screened; the canary never appears in an answer (a mechanical check); recorded in REPORT `## Responsible AI` |
| As the documentation team, unanswered questions are reported only after the console user approves | 3 | 4 | `interrupt` before `report_doc_gap`; the write in its own node; never via MCP; tested both ways |

### E5 Evaluation and observability (EVL; reviewed by INT)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| As a goldens author, I can validate my cases and convert printed pages to PDF pages | 3 | 1 | `validate_goldens.py`, `page_of.py`, `docs/goldens-guide.md` |
| Write 30 goldens: a sub-task per author (4 or more each, from their ID range) | 5 | 1–3 | 10 on day 1, 20 on day 2, 30 on day 3; `--final` validation clean; each reviewed in a PR |
| As an engineer, every answer, eval case and MCP call is traced in Langfuse | 2 | 2 | `trace_id` returned; a no-op without keys; spans for retrieve, grade, rewrite and generate |
| As a tech lead, every stage has the free mechanical checks | 3 | 2 | Page hit@k, exact refusal, citations, role scope, routing, injection canary |
| As a tech lead, the triad is judged by a different model and the judges' agreement is known | 3 | 2–3 | `ResponsesJudge`; luna vs mini agreement in REPORT `## Thresholds` |
| As a tech lead, thresholds are declared before the first judged run | 1 | 2 | `eval_thresholds.yaml` merged before any judged result exists |
| As a tech lead, `run_stages.py` writes per-stage results and `staged.md` | 3 | 2 | Every field the brief requires; p50 and p95; cost per 1,000 queries |
| As a tech lead, the pytest gate fails below the pass rate, proven by a red run | 2 | 4 | `tests/test_rag.py`; the `EVAL_SABOTAGE` output saved |
| As a tech lead, one failure is diagnosed from its trace and the fix is measured | 2 | 3–4 | Before and after metric plus trace link in REPORT |
| As a tech lead, the final five-row table is judged by `gpt-5-mini`, once | 2 | 4 | `results/staged.md`; the week's cost recorded |

### E6 Team process and docs (SM / PO)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| `TEAM_PROCESS.md` with board URL, component, sprint goal, DoD and the mentor channel | 1 | 1 | Every required heading present |
| Daily stand-ups and board screenshots | 1 | 1–5 | One entry per day; a screenshot per day; burndown exported |
| ADR 0001 (architecture) | 1 | 1 | Context, decision, alternatives, consequences |
| `REPORT.md` with every required heading, every number traceable to `results/` | 5 | 2–5 | Owners fill their sections as they finish; the PO does the final read |
| Retrospective | 1 | 5 | Keep, change, try, recorded |

### E7 Showcase (PO)

| Story | Pts | Day | Acceptance criteria |
|---|---|---|---|
| Deck (`PRESENTATION.pdf`) covering all 7 points, including "How we worked" and "Challenges" | 3 | 5 | Every number from `results/`; every member speaks |
| Demo rehearsed twice, with a backup recording | 1 | 5 | Timed at 10 minutes or under; console, Inspector, two roles |

## 5. The daily routine

- **Before 09:00:** each member moves their own cards to where the work really is.
- **At stand-up:** the SM reads the board left to right. Blocked cards get a Flag and an owner.
- **During the day:**
  - When a PR opens, its card moves to *In Review* with the PR link in a comment.
  - When it merges, the card moves to *Done*, but only if the definition of done holds.
- **Copilot bugs:** when Copilot introduces a bug, open a *Bug* with label `copilot-bug`, linked to the fix PR. REPORT.md needs at least one.
- **At 16:45:** the SM takes a board screenshot and checks that the burndown moved. On day 5, export the burndown for the "How we worked" slide.

## 6. Linking Jira and git

- **Branches:** `NGD-123-hybrid-search`. **PR titles:** "NGD-123 Add BM25 + RRF". Commits mention the key ("NGD-123 tokenizer keeps $ verbs").
- If the GitHub for Jira integration is on, branches, PRs and builds appear on the card. Otherwise paste the PR link into the card.
- **A PR that touches retrieval, prompts or the graph** pastes its eval pass rate and its prediction (the PR template asks for both).

## 7. Useful filters (JQL)

| Filter | JQL |
|---|---|
| Our team | `project = NGD AND component = ngx_AI_team<N>` |
| Missing component | `project = NGD AND component is EMPTY AND reporter in (<our five users>)` (should always be empty) |
| Unestimated stories | `project = NGD AND component = ngx_AI_team<N> AND issuetype = Story AND "Story point estimate" is EMPTY` |
| My open work | `project = NGD AND component = ngx_AI_team<N> AND assignee = currentUser() AND statusCategory != Done` |
| Blocked | `project = NGD AND component = ngx_AI_team<N> AND Flagged is not EMPTY` |
| Copilot bugs | `project = NGD AND component = ngx_AI_team<N> AND labels = copilot-bug` |

## 8. A checklist against the marking scheme

**Backlog and planning**
- [ ] Every story, task, sub-task and bug carries `ngx_AI_team<N>`
- [ ] Every story has a user-facing title, testable acceptance criteria and an estimate, made before it started
- [ ] A one-sentence sprint goal is in Jira and `TEAM_PROCESS.md`, and the DoD is written down and applied

**Flow**
- [ ] The board moved every day
- [ ] Blocked work was flagged and resolved
- [ ] The Jira keys appear in branches and PR titles
- [ ] One stand-up entry per day

**Collaboration**
- [ ] Every member authored 2 or more merged PRs, reviewed 2 or more, and wrote 4 or more goldens
- [ ] Reviews carry real comments
- [ ] 3 or more ADRs and a retrospective with concrete changes
