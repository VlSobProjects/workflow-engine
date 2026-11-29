# Session 2026-11-29-documentation-3

## Type
documentation

## Goal
Land the seven released desk letters addressed to this project and turn what they ask into decided
next work: an architecture note where the engine is to change, a draft letter where the sender is
owed an answer, and a plan of the sessions that follow.

## Completion criteria
- Each of EX-39, EX-46, EX-47, EX-48, EX-49, EX-50 and EX-51 is read against this project, and the
  owner's decision on it is recorded in this note.
- Every decision to change the engine has an architecture note, new or amended, listed in the
  registry of notes.
- Every answer owed to a sender is a `draft` letter on the desk; no letter is released by the session.
- `Next steps` holds the plan of the sessions that implement the decisions, in order, with what each
  may do without the owner.

## Scope boundaries
- No change to code, to an ADR or to a shipped definition; an ADR is opened by the architecture
  session the plan names.
- The process by which `llm-test-bench` tests workflows and single steps is a later architecture
  session.
- The letter telling `llm-test-bench` what was tested and fixed, and the letters to the other
  consumers, are a later session.

## Status
`completed`

## Result
- The seven letters were read against the project and decided with the owner (Decisions below).
- Four notes written: `2026-11-30-inputs-of-every-visit` (EX-39, EX-48),
  `2026-11-30-facts-of-the-model-that-answered` (EX-50),
  `2026-11-30-command-line-agent-as-a-provider` (EX-46, questions 1 and 2) and
  `2026-11-30-engine-as-orchestration-layer` (the owner's wider reading of EX-46, question 4).
- A fifth note, `2026-11-30-a-project-developed-through-the-engine`, written after the merge and
  committed on `development`: the owner's scenario of a project developed by a person and a coding
  agent with the engine carrying the steps.
- The branch was merged and `What it changed` of the seven letters filled on 2026-11-30.
- The note `2026-11-21-storage-read-contract` amended with the resolved definition the bench asks for
  (EX-51) and with a finding made while answering EX-46: a session record keeps its work directory
  and its storage directory as absolute paths, so a session carried to another machine resumes only
  under the same path.
- The scenario `model-call-reading` brought up to the letters: ADR 002 and ADR 016 listed as
  exercised, the definition file passed to `--workflow-file` named as the surface with the identity
  the bench keeps (EX-49), and the open decisions 1, 3, 4, 5 and 6 pointing at the letters and notes.
- Three `draft` letters left on the desk for the owner to release: EX-55 to `JobSearch` (the answer
  to EX-46, question by question), EX-56 to `llm-test-bench` (the answer to EX-50) and EX-57 to
  `llm-test-bench` (the answer to EX-51, recording also how EX-48 and EX-49 landed).
- No code changed; nothing was run. The linter and the tests were not run, because no file they read
  was touched.

## Decisions
1. **EX-39 and EX-48, the inputs of a visit: a snapshot of the parameters at the entry of every
   visit, kept as artifacts the record names, with a switch.** The switch is for the session, set at
   its start, written into the session record and off by default: a snapshot of the whole state per
   visit grows as visits times the size of the state, and the bench does not edit the definition it
   tests. Not taken: a version of a parameter per write inside the state; nothing.
2. **EX-51, the resolved definition: an ADR of its own, now.** Not taken: waiting for the read
   contract of the database backends; a hash of the resolved process with no form.
3. **EX-50, the facts of the model that answered: a contract common to every adapter, the lookup in
   the adapters whose server tells the facts.** The function called from a node, proposed earlier, is
   withdrawn: it matches by name. Not taken: a lookup in every adapter.
4. **EX-46, the mailbox triage: fits as a consumer, a scenario document first.** The adapter for a
   command-line agent run headless is built in this repository, one turn and no tools. A node that
   holds an agent is not built. The operator instruction for an agent may come before ADR 019 reaches
   Implementing. The mail and task-database connectors are the consumer's. The observability domain
   is phase 2 step 14.
5. **The owner reads EX-46 as wider than one POC**: the engine as the layer an agent orchestrates
   models and processes through. Recorded as a note, not decided; it touches `purpose.md` and the
   order of the roadmap, and an architecture session takes it.
6. **EX-47 changes nothing**: a notice that `payment-reconciliation` joined the desk; its requests
   come as letters of their own.
7. **The order of the three ADRs, confirmed by the owner**: the resolved definition, the entry
   state of a visit, the member of the reply. A live call a step needs goes to the owner's second, processor-only model host.
8. **A project developed through the engine is recorded as a note, not as a scenario document yet.**
   It contradicts decision 4 at one point — a task carried out on a copy of the tree is a model with
   tools — and the note states the two ways out without choosing.
9. **No question letter was written.** The questions this session had for `JobSearch` were answered
   by the owner, and the answers are stated in EX-55 as what the engine takes as given.

## Open questions
- Whether a session that ended in a failure can be resumed at the failed node; it decides how a
  workflow waits for an exhausted subscription. Not checked.
- A session carried between ephemeral runners was reasoned from the session record, not tested.
- What each model server reports about a model was not verified; the note says so.
- The open questions of `2026-11-29-maintenance-2` stay: the three published digest reports keep the
  earlier viewer until they are run again, and whether a first-time reader answers the three
  questions of EX-52 is not measured.

## Next steps
The plan, in order. "Alone" means a session may run to its commit message without the owner; every
commit message is still shown first.

1. Done on 2026-11-30: the branch merged and `What it changed` of the seven letters filled. The
   owner releases EX-55, EX-56 and EX-57.
2. **The tests that name the path class by its 3.13 name** (`fix/`, implementation): three tests of
   `tests/test_help_contract.py` fail on Python 3.14; the name is derived from the class, and the
   same literal in `tests/test_codecs.py` and `tests/test_adr012_inputs_schema.py` is checked. Alone,
   if a 3.14 interpreter can be installed for the run; no engine code changes.
3. **`llm-test-bench` told what was tested and fixed**, then one letter per other consumer
   (documentation, drafts): the points session `2026-11-29-documentation-2` lists, and the facts
   every published report embeds. Alone up to the drafts.
4. **Two facts checked** (investigation, no code): whether a failed session resumes at the failed
   node, and a paused session copied to another path and resumed. Alone. The results go into the
   notes `2026-11-30-command-line-agent-as-a-provider` and `2026-11-21-storage-read-contract`.
5. **Three Draft ADRs written** (one architecture session with the owner, critical mode): the
   resolved definition (EX-51), the state at the entry of a visit (EX-39, EX-48), and what a provider
   reports about a call with the facts of the model that answered (EX-38, EX-50) — for the third, the
   servers' documentation is read first. Drafts may stand together; only one is in Implementing at a
   time (general rule 11). Not alone: every Draft is the owner's decision.
6. **The Drafts implemented one after another** (`feature/adr_<n>-…`, implementation), in the order
   decision 7 sets. Alone once a Draft is moved to
   Implementing: code, tests, `README.md`, the overview, and the answer letter as a draft. A live call to a model, where a step needs one, is
   made on the owner's second model host with a small model.
7. **The command-line agent adapter** (architecture, then implementation): whether it stands on
   ADR 014 as written, the error mapping and the usage read from the command's documentation; then
   the adapter with tests on a scripted process. Alone after the design is agreed; a live run on a
   subscription is the owner's.
8. **The orchestration notes and the mailbox triage scenario** (architecture, then documentation):
   the notes `2026-11-30-engine-as-orchestration-layer` and
   `2026-11-30-a-project-developed-through-the-engine` against `purpose.md` and the roadmap — what
   moves ahead of step 14, the operator instruction, a database backend, and whether a node may
   hold an agent isolated to a copy of the tree — and the scenario document of the mailbox triage.
   Not alone.
9. **The process by which `llm-test-bench` tests workflows and single steps** (architecture), as
   `2026-11-29-maintenance-2` planned it, after step 5 so it stands on the Drafts.

## References
- Branch: `docs/desk-letters-landing`
- Desk letters landed: EX-39 (2026-11-19, the value written at every visit of a node stays readable
  after the session), EX-46 (2026-11-23, a new consumer proposed: mailbox triage), EX-47 (2026-11-27,
  payment-reconciliation joins the desk), EX-48 (2026-11-27, the state at the entry of a visit),
  EX-49 (2026-11-27, both ADR 002 and ADR 016 are relied on), EX-50 (2026-11-27, the adapter looks up
  the facts of the model that answered), EX-51 (2026-11-27, the engine reports the resolved
  definition)
- Desk drafts written: EX-55, EX-56, EX-57
- Related: ADR 003, ADR 007, ADR 012, ADR 014, ADR 018, ADR 021; sessions `2026-11-29-maintenance-2`,
  `2026-11-29-documentation-2`
- Added: `docs/architecture/notes/2026-11-30-inputs-of-every-visit.md`,
  `docs/architecture/notes/2026-11-30-facts-of-the-model-that-answered.md`,
  `docs/architecture/notes/2026-11-30-command-line-agent-as-a-provider.md`,
  `docs/architecture/notes/2026-11-30-engine-as-orchestration-layer.md`,
  `docs/architecture/notes/2026-11-30-a-project-developed-through-the-engine.md`
- Changed: `docs/architecture/notes/2026-11-21-storage-read-contract.md`,
  `docs/architecture/notes/README.md`, `docs/architecture/scenarios/model-call-reading.md`
