# The engine installed as a stack, and the command line read as an unfinished product

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-30-architecture-3`, the owner's remark while the exit of phase 2 was
  rewritten: a product shown from a command line is taken for one nobody finished, whatever it does.
- **Status:** `open`
- **Affected:** `docs/architecture/purpose.md` (the boundary "no user interface"), ADR 003 (the
  persistence contract), ADR 007 (the command-line contract), ADR 019 (the question document), the
  notes `2026-11-30-engine-as-orchestration-layer`, `2026-11-21-storage-read-contract`,
  `2026-08-19-installation-and-distribution`, the scenario `workflow-authoring`

## The observation

The engine is driven from a command line and reads back as JSON. To an audience used to assistants
in a window that is not a design decision but a missing part: a demonstration from a terminal is
read as a product somebody did not care to make convenient. The showcase site answers this for a
finished run — a report a reader opens — and answers nothing for the run in progress: starting it,
watching it, answering its question.

## The idea

As a finishing of the product, one installation that brings everything up, in containers:

- a database under the storage of sessions;
- a file store for the artifacts;
- a runner that executes workflows, apart from whatever starts them;
- a web controller: workflows are started and watched there, a question of a paused session is
  answered there, and a new workflow is authored there, through the `workflow-authoring` flow.

## Tensions

- **The boundary.** `purpose.md` says: no chat or agent framework, no scheduler, no user interface.
  A controller that starts and watches is a scheduler and an interface at once. Either the boundary
  moves, or the stack is a product built on the engine and the engine stays what it is.
- **What the engine owes a client either way.** A client that is not the command line needs the
  question as a document with the form of its answer (ADR 019, a Draft), the facts of a session
  read without reaching into its files (the storage read contract), and a session that is not tied
  to one path. Those are the engine's whichever way the first tension is settled.
- **A database for what.** A controller that lists sessions and a runner in another container are
  the first consumers that need a storage other than a directory; no scenario needed one before.
- **Order.** The authoring flow is phase 3 and stands on ADR 019. A web client is easier to build
  than the flow it would show, and worth nothing before it.

## Options

- **In the engine**: a second transport and a web surface shipped with it. One thing to install;
  the purpose changes, and the engine's release carries a web application.
- **A module beside the engine**, as the adapters and the content components are: loaded when asked
  for, released with the engine, outside its core.
- **A project of its own**, a consumer over the published surfaces. The engine is measured by it
  as by the bench; two things to install.

## Open questions

1. Which of the three, decided in phase 3 against the purpose.
2. Whether the runner is the same process as today's command, started by the controller, or a
   service with a queue — the second is a scheduler by any name.
3. What the first screen has to do to change how a demonstration is read: watch a run, or answer it.
