# A command-line agent run headless as a provider, and where a node stops being one call

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-29-documentation-3`, landing the desk letter EX-46 (2026-11-23, a new
  consumer proposed: mailbox triage into a task database with code, a local model and a
  subscription-backed model in one run), questions 1 and 2.
- **Status:** `promoted → ADR 028` — the adapter; a node that holds an agent stays undecided, below
- **Affected:** ADR 028, ADR 014 (the `llm` node, the provider adapter, the six error classes), ADR 021 (the
  record of a model call), ADR 024 (the answer constraint), ADR 013 (a pause), ADR 005 (component
  loading), `workflow_engine_providers`, the note `2026-11-30-engine-as-orchestration-layer`

## The idea

A model reached through a subscription has no key and no HTTP endpoint the engine may call; it
answers through a command-line coding agent run headless, one prompt in and one document out. An
adapter that starts that command lets such a model answer an `llm` node beside local models and a
remote server, in one run.

## The decision of the owner

The adapter is built in this repository, in `workflow_engine_providers`. It is not left to a
consumer.

## The condition

One turn, no tools, no access to files. With tools the command is an agent, and the node holds a
loop the engine does not see: the boundary of ADR 014 — one request, one reply, the graph decides
what follows — no longer holds. The adapter therefore starts the command with its tools switched
off, and a configuration that switches them on is refused, not passed through.

## What is new against the HTTP adapters

- **A process, not a request.** A command found on the path, its version, its exit code and its
  standard error in place of a status code; a timeout that kills a process.
- **Authority.** The command uses the login of the operator who installed it. Nothing about it is
  in the configuration of the engine, and the record cannot name an account.
- **Limits.** A subscription is exhausted for hours, not for seconds. `rate_limited` routed back to
  the node with `attempts` burns the attempts at once. What works today is a definition that routes
  the class to an `ask` node, so the session pauses and `resume` repeats the call after the operator
  dealt with the limit.
- **Usage.** The command reports its own counts and a cost; which of them enter `usage` of the
  record, and under which names, is undecided.
- **The answer constraint.** Whether the command accepts a schema for its reply, so ADR 024 applies,
  or `format: json` is bound from free text.

## A node that holds an agent

Asked by the letter so that the boundary is decided before somebody needs it. Not built. The reason
is the engine's purpose: the loop of an agent is the graph — code prepares, a model answers, a guard
checks, a transition routes — and a loop inside a node is the part of a run that cannot be explained
from the journal. Options when a scenario asks:

- **An action of its own**, with a declared, isolated set of tools and every tool call a record;
  an ADR of the weight of ADR 014.
- **Nothing in the engine**: the agent is a consumer's function, and the engine sees one call.
- **A command from an allow-list run as a function** is the same question in a smaller form and is
  possible today as a consumer's function loaded through `external_modules`.

## Open questions

1. Whether a session that ended in a failure can be resumed at the failed node, or a pause is the
   only way to wait for a limit; not checked in this session.
2. The mapping of the command's failures onto the six error classes, read from its documentation.
3. Whether the adapter needs an ADR or stands on ADR 014 as written, since the contract of an
   adapter does not change.
4. How it is tested without the command installed and without a subscription in CI.
5. Which command-line agents are covered: one adapter per command, or one adapter with a declared
   command line.
