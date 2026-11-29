# The engine as the layer an agent orchestrates its own work through

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-29-documentation-3`, the owner's reading of question 4 of the desk
  letter EX-46 (2026-11-23, a new consumer proposed: mailbox triage): the question is wider than one
  POC.
- **Status:** `open`
- **Affected:** `docs/architecture/purpose.md`, `docs/architecture/roadmap.md` (the order of phase 2
  step 14, phase 3 and the storage backends), ADR 003, ADR 007, ADR 014, ADR 019, the notes
  `2026-08-21-agent-instruction-and-skill`, `2026-08-19-engine-as-team-process-carrier`,
  `2026-11-21-storage-read-contract`, `2026-11-30-command-line-agent-as-a-provider`,
  `2026-08-25-role-separation-answerer-and-operator`, the scenario `workflow-authoring`

## The picture

An agent working with a person on a project — a coding agent in a terminal, a desktop assistant —
decides with the person what has to be done and, instead of doing all of it inside its own context,
puts the work into a workflow at once. The workflow uses whichever model fits each step: one loaded
locally, one on a neighbouring machine, one on a remote server, one behind a subscription through a
command-line agent. Code does what code can — prepares the data for a model, checks its answer,
routes to the next node by the result — so the load on a model is as small as the task allows.
Several workflows run at the same time, and one may depend on the result of another at a given step.
The agent starts them, answers their questions, reads their records and reports, and writes an
additional function when a task needs one.

The claim under it: the engine is a general means of orchestrating models and processes, with the
agent as its operator and author, not only the runner of a workflow somebody wrote beforehand.

## What exists and what is missing

| Needed | State |
| --- | --- |
| Models of several servers by role in one run | exists: a provider entry per role (ADR 014) |
| Code before and after a model, guards routing by the result | exists: the purpose of the engine |
| A model behind a subscription | missing: note `2026-11-30-command-line-agent-as-a-provider` |
| An instruction by which an agent drives any workflow | missing: note `2026-08-21-agent-instruction-and-skill`; the owner agrees its operating half may come before ADR 019 |
| An agent that writes the workflow | phase 3, the `workflow-authoring` scenario; the largest part |
| An agent that writes a function for the task | the note `2026-08-28-authoring-extends-to-components`, not triaged |
| Several sessions at once | exists on one machine: a session is a directory with a lock |
| Sessions seen and queried together, on more than one host | missing: a database backend and the read contract of the note `2026-11-21-storage-read-contract` |
| One workflow waiting for another at a step | missing: the engine has no concept of it |
| A second transport beside the command line, such as a tool server an agent connects to | missing, and undecided whether it belongs to the engine at all |

The owner named two as the main ones: the command-line agent as a provider, and a storage backend on
a database. This note adds that they are necessary and not sufficient: authoring is the larger part,
and the dependency between workflows has no concept yet.

## The dependency between workflows

Today an outer orchestrator does it: it exports the deliverable of one session and passes it to the
next as an input, or it answers an `ask` node of a waiting session when the other has finished.
Options if the engine is to know of it:

- **Nothing in the engine**: the agent is the orchestrator, the pause is the waiting. No new
  concept; the dependency is written nowhere and a run of two workflows is not explained by either
  journal.
- **A node that waits for a session**: an action that pauses until a named session reaches an end
  and binds its deliverables. The dependency is in the definition; the engine needs to see other
  sessions, which is the read contract.
- **A workflow as a node of another**: composition instead of dependency. One journal explains
  everything; the largest change, and parallel branches do not exist in the engine.

## Tensions

- **Purpose.** `purpose.md` excludes a user interface and names the engine's done condition by
  hand-written and assisted authoring. A tool server and a monitoring back end move that boundary;
  the session that takes this note revisits it before anything is built.
- **Order.** The picture pulls the provider adapter, the operator instruction and a database backend
  ahead of step 14 and part of phase 3 ahead of the phase 2 exit. Each move costs the phase its
  claim: phase 2 closes on a scenario built by hand from the operator documentation.
- **Who is measured.** An agent that authors and operates the same workflow is the answerer and the
  operator at once, the split the note `2026-08-25-role-separation-answerer-and-operator` keeps apart.
- **A database for what.** Parallel sessions do not need it. A query across sessions, a session
  resumed on another machine and a monitoring reader do; a session record that names absolute paths
  is the first thing in the way.

## Open questions

1. Whether this picture becomes a scenario document — a consumer whose operator and author is an
   agent — before any of it is built, so the engine is measured against it like the others.
2. Which of the rows above move ahead of step 14, and what that does to the exit of phase 2.
3. Whether a tool server is a part of the engine, a second add-on package, or a consumer.
4. Whether the dependency between workflows needs a concept, or the pause is enough.
