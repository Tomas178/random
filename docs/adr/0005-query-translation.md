# ADR 0005: Query translation with multi-query

- Status: Proposed (day 3: confirm or reverse with the query_translation row)
- Deciders: RET

## Context

The brief asks for one query-translation method, chosen and justified: multi-query, decomposition, step-back or HyDE. The main failure for newcomers is vocabulary. People say "find my job's output" or "create a file"; the manuals say "SDSF ST panel" and "allocate a data set".

## Decision

- **Multi-query** (`generation/translation.py`, prompt `translate_v1`):
  - One structured `gpt-5-nano` call writes 2 rewrites in the manuals' vocabulary.
  - Each rewrite is retrieved with the hybrid retriever, and the rankings are fused with RRF together with the original question.
  - The reranker then scores the fused candidates against the original question.
- **Identifiers are always kept.** A rewrite that drops `ISRE113` or `DISP=MOD` gets it appended.
- **The agent's retry loop reuses the same translator**, one rewrite per retry, avoiding queries already tried.

## Alternatives

- **HyDE.** Rejected: the model "knows" z/OS, possibly a different release. A hypothetical passage would pull retrieval towards its memory and invent identifiers.
- **Decomposition.** Kept in mind for multi-hop cases. Add it as the agent's retry strategy if the multi_hop row shows misses.
- **Step-back.** Less useful for reference lookups.

## Consequences

- One extra small call per question; the brief's estimate is about $0.0005 a question.
- The prediction to test: gains on answerable questions phrased in a newcomer's words, no change on identifier cases.
