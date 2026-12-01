# Session 2026-12-01-documentation-1

## Type
documentation

## Goal
Check that what the sessions of 2026-11-30 and 2026-12-01 decided is written where a later session
finds it, correct what they left inaccurate, and gather in one place what is still owed.

## Completion criteria
- `README.md` names what the engine does today, the adapters included.
- Every decision of those sessions is in an ADR, a note, the roadmap or a session note; a decision
  found nowhere is written down here.
- Everything left undone by those sessions and by the plan they continued is listed under Next
  steps, so the next session starts from this note.
- What changed on the exchange desk is recorded.

## Scope boundaries
- No code, no ADR, no change to an accepted decision.
- Phase 2 is not closed here: roadmap step 22 is the next session.

## Status
`completed`

## Result
- `README.md` names the command-line agent among the adapters the `llm` node calls through.
- The sessions were read against the documents. Written where they belong: the exit of phase 2 and
  its reasons (`docs/architecture/roadmap.md`, session `2026-11-30-architecture-3`); ADR 027 and
  ADR 028 with their evidence; the shipped example of step 20 and its measurements
  (`examples/support-ticket-triage.md`); the triage of the notes with the three argued decisions in
  the notes themselves (session `2026-12-01-architecture-1`); the idea of an installed stack
  (note `2026-11-30-installed-stack-with-a-web-controller`).
- Found written nowhere and recorded under Decisions below: what the owner said about the showcase
  of the load-test project and its audience, and that the scenario document of the mailbox triage is
  set aside.
- The desk: EX-60 and EX-61 were released by the owner. EX-62 is a draft to `JobSearch`, a notice
  that corrects one sentence of EX-61: the scenario document of the mailbox triage is not the next
  step on the engine's side.
- No file read by the linter or the tests was touched; neither was run. The last full run is the one
  of session `2026-12-01-implementation-1`: 1540 passed.

## Decisions
Said by the owner in the sessions of 2026-11-30 and not written elsewhere:
1. **The scenario document of the mailbox triage is set aside** until phase 2 is closed. EX-55
   had promised it first; EX-62 tells the consumer.
2. **The showcase of the load-test project runs through the command-line agent first.** The
   integration people ask for on a project is a hosted model under a contract with its provider; a
   local model is shown beside it as the comparison of cost, not as the main way. That data stays on
   the machine is a weak argument for that audience.
3. **A demonstration from a command line is read as an unfinished product.** This is the reason
   behind the note on an installed stack; where a surface other than the command line belongs is
   decided in phase 3.
4. **Bringing a load script up to date from a recorded browser session is a scenario of its own**,
   after phase 2: the part of a scenario after the sign-in, inside a rig that keeps the session. The
   owner's measure without a model was about six in ten.

Made in this session:
5. A sentence of a released letter is corrected by a new letter, not by an edit. The session edited
   EX-61 in the belief that it was still a draft, found it released, and put the text back as it
   was; EX-62 carries the correction.

## Open questions
- How the command authenticates in a hosted runner under a subscription is read from its
  documentation and not run: a token of one year created by `claude setup-token`, given to the run
  in the environment variable `CLAUDE_CODE_OAUTH_TOKEN`. The adapter removes only the two key
  variables and leaves this one. The terms of such use were not read, and the token spends the
  owner's own limit.
- The open questions of the sessions named above stay where they are written.

## Next steps
In order; the first is the next session.

1. **Roadmap step 22: close phase 2.** The exit example passes, the notes are triaged. What is left
   is the merge of `development` into `main`, which a session does only on the owner's word, and
   the owner's decision on a tag. `README.md` then says the phase is closed.
2. **The owner releases EX-62.**
3. **Open phase 3** in an architecture session that writes its step list. Decided already: first a
   test that holds the shape of the surfaces the consumers read, then the ADR on an error value no
   transition names — the runtime default that fails the workflow, the consumers told by letter
   before it changes — then the `workflow-authoring` flow as a workflow the engine runs, on ADR 019.
   Where a surface other than the command line belongs is decided in that phase.
4. **The load-test project**, created by the owner outside this repository: the scenario
   `load-test-triage`, its showcase and pipelines, the measurement against a declared route and
   verdict. No fault of the system under test and no defect of the injector can be induced today;
   the project orders them. Its first letter on the desk names what it needs.

Owed from earlier sessions, none of them blocking step 22:

5. The tests that name the path class by its Python 3.13 name: three tests of
   `tests/test_help_contract.py` fail on Python 3.14 (plan of session `2026-11-29-documentation-3`,
   step 2). A `fix/` session.
6. Two facts never checked (the same plan, step 4): whether a session that ended in a failure
   resumes at the failed node, and whether a paused session copied to another path resumes.
7. `export-artifact --all` answered with exit code `4` on a definition with no `deliverables`
   (session `2026-11-30-documentation-1`); not investigated.
8. Not measured: an exhausted limit of a subscription through `claude_cli`; why the command writes
   every prompt to a cache it never reads; whether telling a model the bound of the loop it is in
   changes what it does (`support-ticket-triage`); a second run of any model on that example.

## References
- Branch: `docs/handoff-before-phase-close`
- Changed: `README.md`
- Desk: EX-62 (2026-12-01, the scenario document of the mailbox triage is set aside), a draft;
  EX-61 (2026-11-30, the command-line agent adapter is built) and EX-60 (2026-11-30, what a provider
  reports about a call is built), released
- Read: the session notes from `2026-11-30-architecture-1` to `2026-12-01-architecture-1`,
  `docs/architecture/roadmap.md`, the registries
