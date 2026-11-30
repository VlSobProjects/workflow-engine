# Session 2026-11-30-architecture-3

## Type
architecture

## Goal
Decide what closes phase 2, measured against what the engine already shows, and rewrite the roadmap
to it.

## Completion criteria
- Every part of the phase 2 exit, as `purpose.md` and the roadmap stated it, is set against what
  exists.
- The exit of the phase and its remaining steps are decided by the owner and written into the
  roadmap, with the reason for every part that leaves the phase.
- The scenario that was the exit says what it is now.
- An idea raised on the way that is not decided is captured as a note.

## Scope boundaries
- No code and no ADR.
- The example that closes the phase is named, not designed.
- The open notes are not triaged here.
- `purpose.md` is not edited.

## Status
`completed`

## Result
- The exit of phase 2 was set against the shipped examples and the consumers. Present: a run of the
  shape fetch, aggregate, decide, branch, in parts over three examples; a path chosen by the data;
  a journal that explains it; a local model. Absent from every shipped example: a handover that says
  why the flow stopped, code confirming what a model claimed against the data, and a loop in which a
  model asks for more data. Not measured: an author who knows the domain and not the engine; a
  workflow against numbers declared beforehand. Not done: the triage of the open notes, 27 of 38.
- The roadmap is rewritten. Phase 2 closes on one shipped example that shows the three absent paths
  on generated data kept in the repository (step 20), the triage of the notes (step 21) and the
  merge (step 22). Steps 14 and 15 leave the phase. The publication row names `load-test-triage`
  built in a consumer project, with the declared route and verdict.
- The scenario `load-test-triage` and its registry row say that it was the exit of the phase and is
  now a consumer project's scenario; the note on the two drifts records where drift B went.
- A note is opened: the engine installed as a stack with a web controller.
- `purpose.md` needed no edit: its done condition already gives the run to the earlier phase and the
  authoring to the later, and names the shape, not the load test.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
Decided by the owner, each against the alternatives discussed:
1. **Phase 2 closes on the engine, not on the load-test triage.** The triage was the gate so that
   real work would force the missing parts of the engine; three consumers outside the repository do
   that now. Not taken: keeping the gate, which needs seven captures nobody can induce yet; closing
   on the shipped examples as they are, which leaves the handover of the purpose with no example.
2. **The exit is one small shipped example with the three absent paths**, on requests to a support
   desk: a model finds the ticket identifier, code confirms it, a loop bounded by the engine gives
   the model more of the correspondence, and an undecided request is handed over. It is built in
   the engine, on the pattern of the consumer project that extracts and confirms an identifier, and
   may take tested functions from it.
3. **The load-test triage is built in a project of its own**, with a showcase and pipelines of its
   own. Its showcase runs through the command-line agent adapter first, a local model beside it as
   the comparison of cost; which model takes which node is decided there, on the work.
4. **The hand-build claim leaves phase 2.** An author who knows the domain and not the engine is
   phase 3's claim, whole; phase 3 opens with the `workflow-authoring` flow as a workflow the
   engine runs.
5. **The measurement of a workflow against a declared route and verdict goes to the load-test
   project.** `llm-test-bench` measures a model through the engine, not a workflow.
6. **Whether a surface other than the command line belongs to the engine is decided in phase 3.**
7. **The open notes are triaged in a session of their own.**

Left to the build of step 20:
8. Whether the model is told the bound of the loop it is in. The base form tells it nothing and
   the engine holds the bound; telling it is a measurement across models, and needs the bound in
   the template text.

## Open questions
- The scenario from a recorded browser session to a load script — the part of a scenario after the
  sign-in, brought up to date inside a rig that keeps the session — was raised and set aside: a
  scenario of its own, after phase 2. The owner's measure without a model was about six in ten
  brought up to date; what counts as brought up to date is to be written down before it is built.
- How the command authenticates in a hosted runner under a subscription was read from its
  documentation — a long-lived token created by the command and passed in an environment variable —
  and not run. The terms of such use were not read.
- No fault of the system under test and no defect of the injector can be induced today; the
  consumer project orders them.
- The requests of the example must need a model: an identifier a pattern finds is no evidence. The
  generator plants what people do — a mistyped identifier, two in one request, one inside a quoted
  reply.

## Next steps
1. Step 20: the shipped example, on a `feature/` branch; an ADR only if the core needs a component
   it does not have.
2. Step 21: the triage of the open notes.
3. The project of the load-test triage: created by the owner; its first letter on the desk names
   what it needs from the rig and from the system under test.

## References
- Branch: `docs/phase-2-exit`
- `docs/architecture/roadmap.md`, `docs/architecture/scenarios/load-test-triage.md`,
  `docs/architecture/scenarios/README.md`, the notes
  `2026-11-30-installed-stack-with-a-web-controller` (opened) and
  `2026-08-25-two-drifts-and-their-measurement` (amended), `docs/architecture/notes/README.md`
- Read and not changed: `docs/architecture/purpose.md`, the notes
  `2026-11-30-engine-as-orchestration-layer` and `2026-11-30-a-project-developed-through-the-engine`,
  the scenario `workflow-authoring`
