# A project developed through the engine

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-29-documentation-3`, the owner's scenario told after the note
  `2026-11-30-engine-as-orchestration-layer` was written: the way this repository is developed
  today, a person and a coding agent in sessions, done through the engine.
- **Status:** `open`
- **Affected:** `docs/architecture/purpose.md`, `docs/architecture/roadmap.md`, ADR 003, ADR 005,
  ADR 007, ADR 008, ADR 013, ADR 014, ADR 019, the notes `2026-11-30-engine-as-orchestration-layer`
  (this note is one concrete form of its picture and of its open question 1),
  `2026-11-30-command-line-agent-as-a-provider`, `2026-08-21-agent-instruction-and-skill`,
  `2026-08-19-engine-as-team-process-carrier`, `2026-08-19-installation-and-distribution`,
  `2026-08-19-entry-point-discovery`, `2026-08-28-authoring-extends-to-components`, the scenario
  `workflow-authoring`

## The scenario

The parts: a coding agent in a terminal that can work the engine — an instruction or a skill, and a
tool server it connects to; the engine; a command-line agent run headless as a provider; local
models and any other model through adapters; and a project template with rules, documentation and
sessions, its structure designed together with its standard processes.

**Setting up.** A person creates a project together with the coding agent. In the same step a
working folder of the engine is created inside the project: it obtains the engine, and it holds a
small project of its own for the modules written for this project — functions, adapters, codecs.
The folder is outside git in whole or in part; the storage of the sessions is the part that stays
out. Then every adapter and every connection that can be used is registered and checked.

**Working.** The person discusses the tasks with the coding agent. For the tasks the agent creates
workflows; each carries out its task on its own copy of the git tree. When the tasks have run, they
are reviewed and merged.

It is what a person and an agent do in this repository now — a session with a goal, a branch, a
review, a merge — with the engine carrying the steps: every step that code can check is checked by
code, and every step uses the model or the connection that fits it.

## What it asks of the engine, beyond the orchestration note

| Needed | State |
| --- | --- |
| A working folder that obtains the engine and scaffolds a project for own modules | missing: no delivery channel (note `2026-08-19-installation-and-distribution`) and no scaffold command |
| Own modules found without editing a configuration by hand | `external_modules` exists; discovery is the note `2026-08-19-entry-point-discovery` |
| Every adapter and connection registered and checked in one step | missing: components are listed by the help commands, nothing calls a provider to see that it answers |
| A workflow that works on its own copy of the tree | no engine concept; a copy of the tree is made by a function the project's own package brings, and the session's work directory is not that copy |
| Steps checked by code | exists: a function runs the tests and the linter, a guard routes by the result |
| A review and a merge that stay with a person | exists as an `ask` node; several sessions waiting for the same person have no common view |
| Workflows created for a task by the agent | phase 3 authoring |
| The project template with rules, documentation and sessions | not the engine's today; where it lives is open |

## The tension with a decision made the same day

The note `2026-11-30-command-line-agent-as-a-provider` records that the adapter runs the command for
one turn with no tools, and that a node holding an agent is not built. A task carried out on a copy
of the tree is exactly a model that reads files, edits them and runs commands. Two ways out, and the
scenario cannot be designed without choosing:

- **The workflow is the agent.** A model returns a change as data — a patch, a file — in one turn;
  code applies it to the copy, runs the checks, and a guard routes back with the failure text. Every
  step is in the journal. Cost: a model that may not look around needs everything it must know put
  into its prompt by code, and that preparation is the hard part of every task.
- **A node holds the agent, isolated to one copy of the tree.** The command runs with its tools
  inside the copy and nowhere else; the engine sees one step and checks its result by code
  afterwards. Close to how the work is done today. Cost: the boundary of ADR 014 moves, the step is
  not explained by the journal, and the isolation has to be real, not declared.

A mix is likely: the second for the writing of code, the first for everything around it — planning,
checking, review notes, the session note.

## Other tensions

- **Whose product the template is.** Rules, documentation map and session protocol are a method, not
  an engine. Shipped with the engine they make it a framework for projects; kept apart they are a
  consumer, and the engine is measured against it like against the bench.
- **Purpose.** The same boundary the orchestration note names: a tool server and a scaffold are
  surfaces `purpose.md` does not hold today.
- **The first project.** This repository is the obvious first consumer: its rules, sessions and
  processes exist and are written down. Using the engine to build the engine makes a failure of the
  engine a stop of its own development; a second repository is the safer first.
- **What is gained.** Today the agent already does the work in its own context. The claim to test is
  that carrying the steps through the engine makes a task cheaper, by code and small models doing
  what they can, or more reliable, by checks that cannot be skipped — and a scenario that states
  neither measure cannot fail.

## Open questions

1. Whether this becomes the scenario document the orchestration note asks about, and which
   repository is its first consumer.
2. Which way out of the tension above, per kind of step.
3. Whether the project template belongs to this repository, to a second package, or to a project of
   its own.
4. What "checked" means for an adapter and a connection, and whether it is a command of the engine.
5. Where the copies of the tree live and who removes them: the workflow, the agent, or the person.
6. How a person reviews several finished tasks: one `ask` per session, or a view over the sessions.
