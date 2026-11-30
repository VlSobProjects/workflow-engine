# Session 2026-11-30-documentation-1

## Type
documentation

## Goal
Tell `llm-test-bench` on the exchange desk what ADR 025 and ADR 026 delivered, as two draft letters
the owner releases.

## Completion criteria
- One `draft` letter per decision on the desk, addressed to `llm-test-bench`, each naming the letter
  it answers, the surfaces delivered, where the result differs from what was asked, and the commits.
- No letter is released by the session.
- This note records that the letters were written and what they say.

## Scope boundaries
- No change to code, to an ADR or to a scenario.
- `What it changed` of EX-39, EX-48 and EX-51 is not rewritten: those letters landed in session
  `2026-11-29-documentation-3`, and the rows name where.
- ADR 027 is a Draft and gets no letter yet.

## Status
`completed`

## Result
- EX-58, draft, to `llm-test-bench`, in answer to EX-51: the resolved definition is built —
  `show-definition` with and without a session, the form and its three parts, the hash of the
  process in the result of `run` and `resume`. It names the five points where the result differs
  from the request: the hash and not the whole form in the run result, the components outside the
  hash, the files a definition names inside it, the version of a component taken from its
  distribution, and a provider adapter left out of the form. It states that the revision of a
  distribution was not observed and asks for a request letter if it does not appear for a pinned
  commit.
- EX-59, draft, to `llm-test-bench`, in answer to EX-48 and EX-39: the state at the entry of every
  execution is kept for a session created with `--keep-entry-state` and read by `show-entry-state`.
  It names where the result differs from the direction EX-57 described: a store of its own instead
  of artifacts, an execution instead of a visit as the unit, a value stored once, the node outputs
  kept beside the parameters. It states what is not held — the content of an artifact, anything for
  a session started without the switch — and that the cost on a long loop is not measured.
- Both letters list the additive changes a strict reader of the surfaces has to take: the new
  commands, the members of the command results, of the record and of the session record, and the
  new journal event code.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
1. **One letter per decision**, as EX-57 promised, each with one addressee (desk rule 8).
2. **The differences from the request are the body of each letter.** The bench parses every surface
   and would otherwise find them by a failed reading.
3. **An observation of the scenario walk is left out of the letters**: `export-artifact --all`
   answered with exit code `4` on a definition that declares no `deliverables`. It was not
   investigated, so it is not stated to a consumer as a fact; it is listed below.

## Open questions
- Whether `export-artifact --all` copies the prompt and the reply of every attempt, as the scenario
  `model-call-reading` says, for a definition that declares no `deliverables`. In the walk of session
  `2026-11-30-implementation-1` it answered with exit code `4`.
- The open questions of sessions `2026-11-30-implementation-1` and `2026-11-30-implementation-2`
  stay.

## Next steps
1. The owner releases EX-58 and EX-59.
2. ADR 027 to Implementing; its letter follows when it is accepted.
3. The `export-artifact --all` observation checked against the scenario, in an investigation or with
   the next change to that document.

## References
- Branch: `docs/desk-letters-adr-025-026`
- Desk drafts written: EX-58 (2026-11-30, the resolved definition is built), EX-59 (2026-11-30, the
  state at the entry of every execution is kept for a session that asks)
- Desk letters answered: EX-39 (2026-11-19, the value written at every visit of a node stays
  readable after the session), EX-48 (2026-11-27, the state at the entry of a visit is what a step
  tested alone takes), EX-51 (2026-11-27, the engine reports the resolved definition of the process
  it runs); EX-57 (2026-11-30, deferred to an ADR of its own) is the letter both follow
- Related: ADR 025, ADR 026; sessions `2026-11-30-architecture-1`, `2026-11-30-implementation-1`,
  `2026-11-30-implementation-2`
