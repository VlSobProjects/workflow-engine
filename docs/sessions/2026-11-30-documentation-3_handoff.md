# Session 2026-11-30-documentation-3

## Type
documentation

## Goal
Tell `JobSearch` on the exchange desk that the command-line agent adapter of ADR 028 is built, as
one draft letter the owner releases, and record on the letter that asked where its change now is.

## Completion criteria
- One `draft` letter on the desk, addressed to `JobSearch`, naming the letter it follows, what the
  adapter does and refuses, what a definition has to know, how it was checked and the commits.
- `What it changed` of the letter that asked names ADR 028, its documents and its commits.
- The letter is not released by the session.
- This note records that the letter was written and what it says.

## Scope boundaries
- No change to code, to an ADR or to a scenario.
- The scenario document of the mailbox triage is not written.

## Status
`completed`

## Result
- EX-61, draft, to `JobSearch`, following EX-55 on questions 1 and 2 of EX-46: the `claude_cli`
  adapter is built and accepted. It gives the provider block, states the boundary — one turn, no
  tools, a fixed argument list no option reaches, the prompt and nothing else — and that a node
  holding an agent is still not built. It lists six things a triage definition has to know: the
  three options the adapter reads; no constraint applied; a limit of the subscription as
  `rate_limited`, routed to a pause and not back to the node; an unrecognized failure as
  `permanent`; a key of the environment not used; the tokens the command adds around a prompt. It
  states what was not measured: an exhausted limit, and whether a failed session resumes.
- `What it changed` of EX-46 now names ADR 028, the documents and the commits beside what the row
  already said.
- No letter released to this project was waiting to land. EX-60 is still a draft.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
1. **The letter follows EX-55 and names EX-46 as the letter it answers**: EX-55 is this project's own
   letter, and the questions are those of EX-46.
2. **The limits of the adapter are the body of the letter.** The consumer designs a definition
   around them: no constraint, no retry on a limit, no tool.

## Open questions
- The open questions of sessions `2026-11-30-architecture-2` and `2026-11-30-implementation-5` stay.

## Next steps
1. The owner releases EX-60 and EX-61.
2. Step 8 of the plan of session `2026-11-29-documentation-3`: the orchestration notes and the
   scenario document of the mailbox triage, with the owner.
3. The two unchecked facts: whether a failed session resumes at the failed node, and the
   `export-artifact --all` observation of session `2026-11-30-documentation-1`.

## References
- Branch: `docs/desk-letter-adr-028`
- Desk draft written: EX-61 (2026-11-30, the command-line agent adapter is built)
- Desk letters it follows: EX-46 (2026-11-23, a new consumer proposed: mailbox triage into a task
  database with code, a local model and a subscription-backed model in one run), EX-55 (2026-11-30,
  the mailbox triage fits as a consumer)
- Related: ADR 028; sessions `2026-11-30-architecture-2`, `2026-11-30-implementation-5`
