# Session 2026-11-30-implementation-2

## Type
implementation

## Goal
Implement ADR 026: a session that asks for it keeps the state at the entry of every execution of an
action, read back by a command in the form another session binds.

## Completion criteria
- `--keep-entry-state` on `run` and `init-new-session` is written into the session record and holds
  for every later call; a session started without it keeps nothing.
- Before every execution of an action the parameters and node outputs are kept by value and the
  artifacts by name, under the node and the visit and attempt ordinals; a value is stored once.
- The record of a visit names its entry state; the state file does not grow.
- `show-entry-state` prints one entry state with the parameters in the codec envelope, and says
  which of the two ways of having nothing applies.
- An interactive node keeps its entry state when it first presents its question and not again.
- The tests pass and ruff is clean; `README.md`, the overview and the scenario describe the result.

## Scope boundaries
- ADR 027 is not touched.
- The content of an artifact is not kept.
- No backend other than `JsonStorage` is written.

## Status
`completed`

## Result
- `models/entry_state.py` holds the entry state and the two operations the persistence contract
  gains; `JsonStorage` implements them as two append-only files, values by hash and manifests.
- The engine keeps an entry state before an action runs, for a session whose record says so, and the
  record of the visit names it in `entry_state`.
- `--keep-entry-state` added to `run` and `init-new-session`, `show-entry-state` added as an info
  command; the results of `run`, `resume` and `init-new-session` name `keep_entry_state`.
- `README.md`, the overview and the scenario `model-call-reading` describe the switch, the command
  and the member of the record. ADR 026 amended in place with the delivered details.
- The scenario was walked through the command line with a node visited twice; the evidence is in the
  implementation notes of ADR 026.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`: the counts
  are in the commit message of the branch.

## Decisions
1. **Two append-only files instead of a file per value.** A file named by a 64-character hash under
   a deep session directory passed the path limit of one operating system; the walk of the scenario
   failed on it. One line per distinct value has no such limit and fewer files.
2. **The storage keeps the first entry state under a key.** A question presented again is the same
   execution; the rule sits in the contract, so the engine does not read the store to apply it.
3. **The command results name `keep_entry_state`**, so a caller does not open the session record to
   learn which kind of session it holds.
4. **No cache of value hashes between executions.** Every value is hashed at every execution; the
   cost was not measured as a problem and the ADR leaves the optimisation to a measurement.

## Open questions
- The cost of hashing a large state at every execution on a long loop is not measured.
- A session older than this change loads and keeps nothing; its records read back with a null
  `entry_state`.

## Next steps
1. Merge `feature/adr_026-entry-state-of-a-visit` and accept ADR 026 on `development`.
2. ADR 027 to Implementing; its freeze evidence needs a call against a model server.
3. The answer letters to `llm-test-bench` for ADR 025 and ADR 026 as drafts on the desk.

## References
- Branch: `feature/adr_026-entry-state-of-a-visit`
- ADR 026; scenario `model-call-reading`; desk letters EX-39 (2026-11-19, the value written at every
  visit of a node stays readable after the session) and EX-48 (2026-11-27, the state at the entry of
  a visit is what a step tested alone takes)
- Added: `src/workflow_engine/models/entry_state.py`, `tests/test_adr026_entry_state.py`
- Changed: the storage contract and `JsonStorage`, the node record, the session record, the engine,
  the command line, `README.md`, `docs/architecture/overview.md`,
  `docs/architecture/scenarios/model-call-reading.md`, `docs/adr/adr-026-entry-state-of-a-visit.md`
