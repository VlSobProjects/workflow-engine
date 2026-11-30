# ADR 026: The state at the entry of a visit

## Status
Accepted

## Active branch
—

## Context

The state keeps one slot per parameter and the next write replaces it. The record of a visit
(ADR 021) names the parameters the visit wrote and never their values. For a node visited more than
once — a loop, a retry — only the last visit can be reconstructed, and a parameter another node wrote
later is not what an earlier visit read.

The purpose document says a run can be explained and repeated. Step by step it cannot: what visit *n*
of a node received is kept nowhere. `llm-test-bench` tests one step alone on what the step received
in an earlier session and today refuses every node visited more than once (desk letters EX-39,
2026-11-19, and EX-48, 2026-11-27, the state at the entry of a visit is what a step tested alone
takes).

Session `2026-11-29-documentation-3` chose the direction: a snapshot at the entry of a visit, values
outside the record, switched on for a session and off by default. The note
`2026-11-30-inputs-of-every-visit` left six questions; this decision answers them.

Two facts found while answering:

1. The note says "kept as artifacts". The registry of artifacts lives in the state, so an artifact
   per visit brings back the growth of the state file for which ADR 021 rejected artifacts as the
   record channel, and every snapshot would leave with the deliverables on `export-artifact --all`.
2. The writes of a failed attempt are applied to the state, so a second attempt of one visit does not
   read what the first read. The unit is an execution of the action, the pair of visit and attempt a
   record already carries.

Constraints:
- A record carries names, never values (ADR 021 §1); the record trail stays unconditional.
- The state holds what a resume needs and nothing else (ADR 021 §2).
- A value is persisted in its codec form, the form `--input` and `set-input` accept (ADR 012,
  ADR 018).
- A session record is immutable (ADR 004).

## Consumer

An external program: `llm-test-bench`, in the scenario `model-call-reading`
(`docs/architecture/scenarios/model-call-reading.md`, open decision 4). It starts a session with the
switch, reads the entry state of a chosen visit, and binds those values to a definition of the one
step under test. The freeze-gate evidence is that scenario with a node visited more than once, the
entry state of an earlier visit read through the command of §5 and bound to a second session.

## Decision

### 1. An entry state is kept for every execution of an action, when the session asks for it

Before an action runs, the engine keeps the entry state of that execution under the key of node,
visit and attempt — the ordinals of ADR 017 as a record computes them. An interactive node keeps it
once, when the visit first presents its question; presenting the question again and accepting the
answer keep nothing more. A visit refused on entry by a cap runs no action and keeps nothing.

The entry state is written before the action runs, so it exists for a visit that never concluded: a
pending question, a crash. A record that exists names it; an entry state without a record is the
account of what an unfinished visit received.

### 2. What an entry state holds

- every parameter by value, in its codec envelope;
- the output text of every node that has one, by value;
- the artifacts by name and path, without their content.

A node reads all three through `param.`, `output.` and `artifact.` references. The content of an
artifact is not kept: its size is unbounded and it is the data of the workflow's owner. An artifact
overwritten later is therefore not restored, and the entry state says which artifacts existed and
where, nothing more.

### 3. Values are stored once, by the hash of their content

The entry state of an execution is a manifest: each name with the SHA-256 of the canonical JSON of
its value. A value is stored once under its hash, however many entry states name it. The store grows
with the writes of a run, not with its visits: a queue of page texts walked through a loop is kept
once per distinct content, and a visit that changed nothing costs a manifest.

### 4. A store of its own, under the storage contract

The entry states are not artifacts and not part of the state. The persistence contract (ADR 003)
gains two operations — keep the entry state of an execution, and read one back by node, visit and
attempt — so a backend that is not files keeps them itself. The store is written by the engine only,
never rewritten, and no engine logic reads it during a run.

The record of a visit gains one member, `entry_state`: the key of the kept entry state, or null. Name
and value stay apart, as ADR 021 §1 requires.

### 5. A switch of the session, given once

`--keep-entry-state` on `init-new-session`, and on a `run` that creates its session, switches the
store on. The choice is written into the session record and holds for every later call of that
session; the flag on a call that creates no session is a command error. There is no configuration
key and no key in the definition. A session started without the switch keeps no entry state and
cannot be given one afterwards.

`show-entry-state --session-id <id> --node <node_id> --visit <n> [--attempt <m>]` prints one entry
state: every parameter in the envelope `show-parameter --json` prints, so a value is bound to another
session unchanged; the outputs; the artifact names and paths. It joins the info command set of
ADR 018. Asked of a session without the switch, or for an execution that has no entry state, it is a
command error that says which.

## Alternatives considered

### A. Registered artifacts, as the note worded it
No new command: `export-artifact --all` already copies artifacts out. Rejected: an artifact per
execution is registered in the state, which then grows with the run and is rewritten whole at every
step; the deliverables of a workflow are mixed with snapshots; and on a database backend artifacts
stay files of the work directory.

### B. Files of the session directory outside the storage contract
The cheapest store. Rejected: the reader would depend on the layout of one backend, the kind of
surface the scenario marks as implementation.

### C. A whole copy of the state per execution
One self-contained document per entry, the simplest to write and read. Rejected: it grows as the
visits times the size of the state.

### D. The difference from the previous entry state
The smallest store. Rejected: the entry state of visit *n* is read only by replaying a chain, and one
damaged link loses every later entry.

### E. A version of a parameter per write, inside the state
The state itself answers what a value was at visit *n*. Rejected in the note: the state model and
every backend change, and every reader of the state pays for the history.

### F. A configuration key, or a key in the definition
A configuration key makes the evidence an installation's habit, the flaw for which ADR 021 rejected
its alternative E. A key on a node would be a second definition: the consumer tests a definition as
it runs in production and does not edit it. Both rejected for the flag of §5.

### G. Parameters only, or the content of artifacts too
Parameters alone leave a node that reads `output.` unrepeatable. The content of artifacts makes the
store unbounded and copies data that must not leave its owner. Both rejected for §2.

### H. Nothing
Free, and against the purpose: a run is not repeatable step by step.

## Consequences

- Enables: any execution of any node tested alone on what it received; the inputs of a function node,
  journaled nowhere today, read back after the session.
- Costs: two operations on the persistence contract and their `JsonStorage` implementation, a member
  of the record, a member of the session record, a flag on two commands, one info command, and two
  modes of a session to cover with tests. A second place where values live, and for a session with
  the switch every value hashed at every execution.
- Departs from: the reasoning of ADR 021 alternative E. Two sessions of one definition may leave
  different evidence. It is accepted here because the record trail itself stays unconditional, and
  the session record states which kind of session it is.
- Closes off: values in records; entry states as artifacts; switching the store on after the start.
- Does not restore: the content of an artifact overwritten after the visit.

## Related ADRs
- Depends on: ADR 003 (the persistence contract), ADR 004 (the session record), ADR 006 (the
  parameter bus), ADR 007 (the commands), ADR 012 (the codec envelope a value is bound in), ADR 017
  (the visit and attempt ordinals), ADR 018 (the info command set), ADR 021 (the record that names an
  entry state).
- Touches: ADR 010 (the hard node cap bounds the number of entry states), ADR 011 (artifacts, named
  and not copied), ADR 022 (the report is not changed).
- Supersedes nothing: ADR 021 holds as written.

## Implementation notes
- Implementation branch: `feature/adr_026-entry-state-of-a-visit`, merged into `development` on 2026-11-30.
- `JsonStorage` keeps a directory `entry_states` beside the record stream with two append-only files:
  `values.jsonl`, one line per distinct value under its hash, and `manifests.jsonl`, one line per
  execution. A file per value was built first and dropped: a file named by a 64-character hash under
  a deep session directory passed the path limit of one operating system, found by the walk below.
- The storage keeps the first entry state under a key, which is how a question presented again keeps
  nothing more; the engine does not read the store to decide it.
- The result of `run` and `resume`, and of `init-new-session`, names `keep_entry_state`, so a caller
  sees which kind of session it holds without opening the session record.
- Every value is hashed at every execution. Remembering the hash of a value until it is written
  again was not built: it was not measured as needed.
- The evidence of the Consumer section: a definition in which one `llm` node is visited twice under
  the `fake` adapter, a parameter rewritten between the visits, run with `--keep-entry-state` in
  session `2026-11-30-implementation-2`. The state held the second value; `show-entry-state` of the
  first visit returned the first; a definition of that one node, bound with it, wrote the same prompt
  as the first visit had.

## Change log
- 2026-11-30: Accepted on `development` at the merge, with the evidence of the Consumer section in the
  implementation notes.
- 2026-11-30: amended in session `2026-11-30-implementation-2` with what the implementation revealed;
  the decision is unchanged.
- 2026-11-30: opened in session `2026-11-30-architecture-1` from the note
  `2026-11-30-inputs-of-every-visit`, with the owner's four decisions: a store of its own under the
  storage contract instead of artifacts, values by the hash of their content, a flag and no
  configuration key, parameters and node outputs by value with artifacts by name.
