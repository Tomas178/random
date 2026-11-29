# ADR 0006: Tell a refused user which deeper role could answer

- Status: Proposed (day 4)
- Deciders: AGT with the product owner

## Context

When the answer exists only in a tier above the user's role, the assistant must refuse, and must not answer from or cite that tier. The brief allows setting `deeper_role` so a front door can offer to switch, and asks for this to be justified.

## Decision

Do it, cheaply.
- After a refusal, `DeeperRoleFinder` retrieves with the widest scope.
- It keeps only chunks above the user's tiers and grades them in one call.
- It returns the narrowest role that can read a relevant one.

Those chunks are never shown to the generator and never cited. The only output is a role name.

## Alternatives

- **Never set `deeper_role`.** Simpler, but newcomers get no way forward.
- **Answer from the higher tier with a warning.** Forbidden by the brief.

## Consequences

- One extra retrieval and one small grading call, only on refusals.
- It reveals that a deeper manual covers the topic, but nothing of its content. That is acceptable for public documentation.
- The role_scoped goldens can assert `deeper_role`, and the demo shows a `zos_user` being offered `system_programmer`.
