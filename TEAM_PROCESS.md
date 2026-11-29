# Team process

- **Jira board:** _URL_ · **Component:** `ngx_AI_team_N`. Every ticket carries it, or it doesn't count as the team's work.
- **Mentor:** _name_, contacted on day 1 at _time_. Agreed channel: _e.g. a Teams chat; daily 16:45 update; questions only when the team is genuinely stuck_.

## Team and roles

| Member | Workstream | Hat | Primary reviewer of |
|---|---|---|---|
| _name_ | Ingestion and corpus (ING) | | INT |
| _name_ | Retrieval (RET) | Scrum master | ING |
| _name_ | Agent (AGT) | | RET |
| _name_ | Evaluation and observability (EVL); runs every judged run | | AGT |
| _name_ | Interfaces and integration (INT) | Product owner | EVL |

Each stream reviews the stream it consumes. Each member's PR counts, kept up to date by the SM:

| Member | PRs authored and merged (≥2) | PRs reviewed (≥2) | Goldens written (≥4) |
|---|---|---|---|
| _name_ | | | |

## Jira

- **Stories** have a user-facing title and testable acceptance criteria. Estimates are Fibonacci points agreed at planning (5 = one day; split anything bigger).
- **The board reflects reality:** cards move when the work moves, and blocked work is flagged.
- **Labels:** `spike`, `copilot-bug` (every Copilot-introduced bug, with its PR link: REPORT.md needs one).
- **Branches and PR titles carry the key:** `NGD-123-hybrid-search`, "NGD-123 Add BM25 + RRF".
- **The SM** exports a board screenshot every day at 16:45 (for the showcase's "How we worked" slide), plus the burndown at the end.

## Sprint goal

By Friday, a z/OS user of any role can ask one shared core, from the console or over MCP, and get a cited answer at their depth or an honest refusal. All five stages are measured on 30 team-written goldens, within the $25 budget.

## Stand-ups

Every day at 09:00, 15 minutes. Three lines each, plus the spend to date and the latest pass rate.

### Day 1 (Mon 30 Nov)
- Done:
- Next:
- Blocked:
- Spend / pass rate:

### Day 2 (Tue 1 Dec)
- Done:
- Next:
- Blocked:
- Spend / pass rate:

### Day 3 (Wed 2 Dec)
- Done:
- Next:
- Blocked:
- Spend / pass rate:

### Day 4 (Thu 3 Dec)
- Done:
- Next:
- Blocked:
- Spend / pass rate:

### Day 5 (Fri 4 Dec)
- Done:
- Next:
- Blocked:
- Spend / pass rate:

## Definition of done

- Merged into `main` through a PR reviewed and approved by someone other than its author, with at least one substantive comment.
- `make check` passes (ruff lint and format, mypy, bandit, detect-secrets) and `make test` passes.
- The eval gate passes locally. For retrieval, prompt or graph changes, the pass rate and its cost are pasted into the PR.
- The Jira card is updated, and the ADR, README or REPORT is updated if a decision or behaviour changed.
- No `.env`, `chroma/`, `build/` or `*.docling.json` is committed.

## Retrospective

Day 5 morning, 30 minutes.

- **Keep:**
- **Change:**
- **Try:**
- **What we changed during the week because of a retro or stand-up finding:**
