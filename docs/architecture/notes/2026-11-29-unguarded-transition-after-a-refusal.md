# An unguarded transition read after a refusal

- **Date:** 2026-11-29
- **Trigger:** session `2026-11-28-investigation-4`: three trial definitions of the digest had to be
  repeated because a node refused and its only, unguarded transition carried the run on as if the
  node had produced an empty result.
- **Status:** `open`
- **Affected:** ADR 006 (transitions and their guards), ADR 002 (errors as values), the `check`
  surface of a definition

## The observation

An action reports a failure as a value inside its result. The first transition whose guard holds is
taken, and a transition without a guard always holds, so a node whose action can fail and whose
transitions start with an unguarded one carries the failure on silently. In the trial runs
`init_deque_param` refused an existing parameter with `param_overwrite_forbidden`, the next node read
an empty queue, and the digest reported a page with no section chosen. Nothing in the run said so
except the node record.

## Competing options

- **A definition check**: the build, or a `check` command, warns about a node whose first matching
  transition holds unconditionally while its action can return an error. Cheap, no runtime change,
  but every action would have to declare whether it can fail.
- **A runtime default**: an error value that no transition names fails the workflow under its code.
  Strict and simple to explain, but it changes the meaning of every shipped definition that relies on
  an unguarded fallthrough, so it needs an ADR and a migration of the examples.
- **Authoring only**: the authoring skill of phase 3 writes a failure transition first by rule.

## Open questions

- How many shipped definitions rely on a fallthrough after an error today.
- Whether the warning belongs to the help contract of an action, which already lists its error codes.

## Triage, 2026-12-01-architecture-1

Phase 3, as its first ADR. The direction the owner took is the runtime default: an error value no
transition names fails the workflow under its code. The reasons: the authoring flow of phase 3
writes transitions and has to stand on a decided behaviour, and the shipped definitions show both
sides of the gap — of their 228 nodes with transitions, 64 begin with an unguarded one, and 103
carry a failure transition written by hand against it, 33 of them in `support-ticket-triage` alone.
A definition check was weighed and not taken: every action and function would have to declare
whether it can fail, and a warning that fires on 64 nodes of the shipped examples is not read. The
consumers are told by letter before the behaviour changes.
