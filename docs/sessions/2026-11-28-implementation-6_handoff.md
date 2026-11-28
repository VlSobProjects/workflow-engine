# Session 2026-11-28-implementation-6

## Type
implementation

## Goal
Implement decision 6 of `2026-11-28-architecture-1`: the command result names `error_code` and
`error_message` only for a failed workflow, as the run report of ADR 022 already does.

## Completion criteria
- `src/workflow_engine/cli/contract.py` puts `error_code` and `error_message` in the result data only
  when the workflow status is `failed`; the state is unchanged.
- Tests: a completed run after a routed error carries no `error_code` in its result; a paused run after
  a routed error carries none; a failed run carries its code.
- Existing assertions that relied on the old behaviour are adapted only where they asserted the stale
  code.
- `README.md` and `docs/architecture/overview.md` state when the result carries the two fields.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- The state, the run report, the node records and the `errors` field of the result are not touched:
  a routed code stays in the state, in `errors` and in the records, as the decision states.
- No ADR: the decision places the change outside ADR 023 and outside any ADR.
- The sentence of the overview that a completed run reports no `errors` is not taken up (see Open
  questions).

## Status
`completed`

## Result
- `CommandResult.get_data_from_state` gates `error_code` and `error_message` on
  `WorkflowStatusCode.FAILED`. The gate sits in the one function every envelope built from the state
  goes through, so `run`, `resume`, `set-input`, `set-limit` and `show-state` answer alike.
- `tests/test_cli_contract.py`: `TestRunResultErrorCode` — a copy failing under
  `target_folder_not_found`, routed by its transition to a `stop` node (completed, exit `0`) or to an
  `ask` node (paused, exit `2`): the result data carries neither field, while the state and `errors`
  keep the routed code; the failing one-node workflow (exit `3`) carries its code and message.
- No existing test asserted the stale code: the whole suite passed unchanged with the gate in place
  (915 passed) before the new tests were added.
- `README.md`: the exit-code paragraph states that `data` carries the two fields only for a failed
  workflow and that a routed error stays in `errors` and in `show-records`.
- `docs/architecture/overview.md`: the paragraph on normalized command results states the same gate
  and that the state keeps the latest error of any node.
- Run: `uv run ruff check .` all checks passed; `uv run ruff format --check .` 406 files already
  formatted; `uv run pytest` 918 passed.

## Decisions
- The gate applies to `show-state` too, not only to `run` and `resume`: the task names the result data
  of `contract.py`, which all these envelopes share, and the reason of decision 6 — the code means what
  exit code `3` and the report give it — holds for any envelope. `show-state` still lists the routed
  error in `errors`. Decision 6 of `2026-11-28-architecture-1`; no ADR.

## Open questions
1. `docs/architecture/overview.md` says the `errors` field of a response "carries only what actually
   failed, so a caller may read a non-empty map as a failure and a completed run reports none". A
   completed run after a routed error reports that node's error in `errors` (the new test asserts it,
   as decision 6 keeps it there). The sentence predates this change and was left as it is.

## Next steps
1. Merge `fix/run-result-error-code` into `development` and add the registry row there.
2. Decide whether the overview sentence on `errors` of a completed run is corrected or the field is
   narrowed.

## References
- Branch: `fix/run-result-error-code`
- Decision 6 of `2026-11-28-architecture-1`; ADR 022 (run report gating)
- Changed: `src/workflow_engine/cli/contract.py`, `tests/test_cli_contract.py`, `README.md`,
  `docs/architecture/overview.md`
