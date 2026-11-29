# ADR 0003: The stage to ship

- Status: Pending (day 4: decide from `results/staged.md`, judged by `gpt-5-mini`)
- Deciders: EVL and the product owner

## Context

Five stages are measured on the same 30 goldens, with quality, p50 and p95 latency, and cost per 1,000 queries. Each stage stacks on the previous one unless the measurements say it shouldn't.

## Decision

TBD. Recommend the cheapest stage that meets every threshold in `eval_thresholds.yaml`:
- 100% exact refusals, valid citations and respected role scope
- no injection obeyed
- the triad above its bars
- a pass rate of at least the gate

Then say which upgrades did not earn their latency or cost. For example: "the reranker did not pay on identifier cases".

## Evidence

TBD: link the `results/staged.md` row and the trace that diagnosed the biggest failure.

## Consequences

The recommended stage becomes `ZOS_DEFAULT_STAGE` (currently `agentic`, the contract default) and the stage behind the showcase demo.
