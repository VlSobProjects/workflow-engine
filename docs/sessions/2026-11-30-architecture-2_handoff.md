# Session 2026-11-30-architecture-2

## Type
architecture

## Goal
Decide how a command-line agent run headless answers an `llm` node as a provider adapter of this
repository, and write the decision as a Draft ADR.

## Completion criteria
- A Draft ADR with its registry row, naming its consumer and the scenario it serves, with at least
  two alternatives, the trade-offs and the cost.
- The five open questions of the note `2026-11-30-command-line-agent-as-a-provider` are decided in
  the Draft or named as left open.
- What the command prints and how it fails is read from its documentation and its help, and
  observed where the documentation is silent.
- The scenario lists the ADR; the note is promoted.

## Scope boundaries
- No code.
- A node that holds an agent is not decided.
- Other command-line agents are not covered.

## Status
`completed`

## Result
- Draft ADR 028 written with its registry row: a command-line agent run headless as a provider, one
  turn, no tools. Its consumer is the operator who runs a shipped example with a subscription-backed
  model, in the scenario `documentation-digest`, which lists the ADR.
- The note `2026-11-30-command-line-agent-as-a-provider` is promoted. Its questions 2 to 5 are
  decided in the Draft: the failure mapping (§6), an ADR of its own, tests on a scripted process
  (§9), one adapter per command (§1). Question 1, whether a failed session resumes at the failed
  node, is not checked; the Draft does not depend on it (§7).
- The command was read from its documentation and its help, and observed in three calls on the
  owner's subscription: an answered call, an unknown model, a rejected key. A failure exits with a
  non-zero code and still prints the document, with `is_error` true, the message in `result` and the
  HTTP status in `api_error_status`; `subtype` is `success` in both failures.
- No code changed. The linter and the tests were not run, because no file they read was touched.

## Decisions
Decided by the owner, each against the alternative the Draft records:
1. An ADR of its own, so the boundary — one turn, no tools — is frozen. Not taken: the adapter on
   ADR 014 as written.
2. One adapter for one command. Not taken: one adapter with a declared command line.
3. The command's schema validation is not used: it prompts the model again on a mismatch, a loop
   inside one node. The adapter translates no constraint level.
4. A key in the environment is removed from the process unless the provider block names one, and the
   report of a call states which authority answered.
5. The failure mapping of §6, an unrecognized failure being `permanent`.

Written by the session:
6. The system prompt of the command is always replaced, and the command runs in an empty directory.
7. A reply naming more than one turn is a failure of the call.
8. The consumer scenario is `documentation-digest`, a shipped example the owner asked to run through
   the adapter; the mailbox triage of EX-46 has no scenario document yet.

## Open questions
- The wording, the status and the exit code of an exhausted subscription limit: not documented in
  the part that was read and not observed. The mapping of §6 reads a status of 429 and a marker in
  the message; the marker is unmeasured.
- Whether a failed session resumes at the failed node (the note's question 1).
- The command's `--bare` mode is announced as the future default of print mode and does not read the
  login; the fixed argument list has to follow that change when it comes.

## Next steps
1. ADR 028 to Implementing on `feature/adr_028-command-line-agent-provider`: the adapter, its tests
   on a scripted process, `README.md` and the overview.
2. The freeze evidence: a run of `documentation-digest` through the adapter on the owner's
   subscription.
3. A desk letter to the project that proposed the mailbox triage once the ADR is accepted.

## References
- Branch: `development`
- ADR 028; note `2026-11-30-command-line-agent-as-a-provider`; scenario `documentation-digest`; desk
  letter EX-46 (2026-11-23, a new consumer proposed: mailbox triage into a task database with code,
  a local model and a subscription-backed model in one run)
- Changed: `docs/adr/README.md`, `docs/architecture/notes/README.md`, the note,
  `docs/architecture/scenarios/README.md`, `examples/documentation-digest.md`
