# Session 2026-12-01-architecture-1

## Type
architecture

## Goal
Triage every `open` architecture note (roadmap step 21): its phase, a promotion or a drop, so the
closing rule of a phase holds for phase 2.

## Completion criteria
- No `open` note is left under "Not triaged" or under "Current phase" of the registry.
- Every note that changes status says so in its own header, and its registry row is in the section
  the status puts it in.
- A decision the triage made about a note is written into that note.
- Roadmap step 21 states the result.

## Scope boundaries
- No code and no ADR.
- The thirteen notes already assigned to a later phase are not reopened, except where the decisions
  of the last sessions made a row or a note inaccurate.
- The phase is not closed here.

## Status
`completed`

## Result
- Fifteen notes were decided: the two listed under the current phase and the thirteen not triaged.
  Two are promoted — the run report and the public showcase, to ADR 022 and the roadmap; the two
  drifts, to the roadmap. One is dropped — the model of a node named by a run input. Twelve are
  assigned to a later phase: nine to phase 3, two to the publication phase, one to after phase 3.
- The three notes that became ADR 026, ADR 027 and ADR 028 moved from "Not triaged" to "Closed".
- The registry holds 25 open notes, all under "Later phases", and 14 closed ones; "Current phase"
  and "Not triaged" are empty.
- Three notes carry the decision the triage made about them: the unguarded transition, the published
  contract, the home directory in the journal details. The orchestration note no longer lists a
  model behind a subscription as missing.
- `README.md` says what the replacement of the home directory in a report covers and what it does
  not.
- The roadmap states step 21 as done and names the two things that come first in phase 3.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
Decided by the owner, the three that were argued:
1. **An error value no transition names: phase 3, its first ADR, as a runtime default that fails the
   workflow under its code.** Of the 228 nodes with transitions in the shipped definitions, 64 begin
   with an unguarded one and 103 carry a failure transition written by hand against it. Not taken: a
   definition check now, which needs every action and function to declare whether it can fail and
   would warn on 64 nodes of the shipped examples; an authoring rule alone, which leaves an author
   who writes by hand where they are. Not taken either: the change inside phase 2, which would break
   the consumers while the phase is being closed. The consumers are told by letter before the
   behaviour changes.
2. **The home directory in the journal details stays for a later phase; the documentation is
   corrected now.** The session's first reading — a leak on the public showcase — was wrong: the
   showcase reports are written on a hosted runner, whose home directory names no one. What remains
   is an operator who exports under a home directory and publishes the report, and a document that
   said more than it does. Widening the replacement supersedes ADR 022.
3. **The published contract stays in the publication phase; a test of the shape of the surfaces the
   consumers read comes at the start of phase 3.** A version range needs a version and a delivery
   channel, and phase 3 changes the surfaces a contract would fix. The test needs no ADR and holds
   what the scenario `model-call-reading` lists and nothing checks as a set.

Decided by the owner with the table of the fifteen:
4. The model of a node named by a run input is dropped: a provider entry per role in the
   configuration does it.
5. A project developed through the engine comes after phase 3: it stands on authoring and on the
   decision about a node that holds an agent.

## Open questions
- The registry puts every assigned note under one heading, "Later phases", and the phase is in the
  sentence of the row. With 25 rows there, a section per phase would read better; the format of the
  registry was not changed here.
- Several notes under "Later phases" were assigned before the exit of phase 2 was rewritten. They
  were read by their rows only, not reopened.

## Next steps
1. Roadmap step 22: close phase 2 — the exit example passes, the notes are triaged, `development` is
   merged into `main`.
2. Phase 3 opens in an architecture session that writes its step list; first the test of the
   surfaces and the ADR on an error value no transition names.

## References
- Branch: `docs/notes-triage`
- `docs/architecture/notes/README.md` and the notes
  `2026-11-21-run-report-and-public-showcase`, `2026-08-25-two-drifts-and-their-measurement`,
  `2026-11-29-model-named-by-run-input` (status changed),
  `2026-11-29-unguarded-transition-after-a-refusal`,
  `2026-11-21-published-contract-and-consumer-requests`,
  `2026-11-25-report-home-in-journal-details`, `2026-11-30-engine-as-orchestration-layer` (amended)
- `docs/architecture/roadmap.md`, `README.md`
