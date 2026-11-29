# ADR 0004: Route identifier questions with a rule in code, then exact lookups

- Status: Proposed (day 3)
- Deciders: AGT with RET

## Context

Identifiers differ by one character (`ISRE113`/`ISRE114`, `$D J`/`$D JES2`, `DISP=MOD`/`DISP=OLD`). Dense retrieval blurs them, so the brief wants identifier questions sent to exact lookups before semantic search. Tool-routing accuracy is measured.

## Decision

- **`QuestionRouter`** is a rule in code (`agent/routing.py`). These count as identifiers:
  - message-ID patterns
  - `$` JES2 commands
  - `KEYWORD=value`
  - UPPERCASE or backticked names that the `CommandIndex` knows

  Plain-English verbs ("allocate") go to `search_docs`, so a newcomer gets the User's Guide procedure instead of raw command syntax.
- **`lookup_message`** matches exactly on the `message_id` metadata, within the role's tiers. A missing TSO/E type letter is tolerated. There is never fuzzy matching.
- **`lookup_command`** uses `CommandIndex`, built from the command names that bookmark titles give each chunk. The longest whole-token match wins, so `$D JES2` never resolves to `$D J`. Long sections are ranked against the question.
- **Exact hits skip grading**; a lookup miss in the role's tiers falls through to search.

## Alternatives

- **An LLM router.** Rejected for now: it costs a call, isn't deterministic, and is harder to test.
- **Fuzzy ID matching.** Rejected: it would return the near neighbour, which is exactly the error to avoid.

## Consequences

- Routing is free, unit-tested and measurable: `tool_routing_correct` on the identifier goldens.
- A command whose bookmark title doesn't name it is found only by search. Measure that on the identifier goldens before changing the rule.
