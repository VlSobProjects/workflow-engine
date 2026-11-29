# Session 2026-11-29-implementation-1

## Type
implementation

## Goal
Give the core the two components a per-section loop of the digest needs: a deque that may be seeded
again inside a loop, and a guard that bounds a text by its length.

## Completion criteria
- `init_deque_param` takes `allow_overwrite`, off by default, with the refusal kept otherwise.
- A registered guard holds when a text is at most a configured number of characters, and refuses a
  bound that is not a non-negative integer.
- An inner queue walked afresh on every pass of an outer loop, and a text routed by its length, are
  run end to end through the engine by tests.
- `uv run ruff check .` and `uv run pytest` pass.

## Scope boundaries
- No change to the `llm` action, the content package or the examples.

## Status
`completed`

## Result
- `init_deque_param` gained `allow_overwrite`, mirroring `init_list_param`.
- New guard `is_text_length_at_most(text, maximum)`: counts characters, measures a non-string value as
  its text by the rendering rule of ADR 008, raises `FunctionRuntimeError` for a bound that is a
  boolean, a non-integer or negative.
- `tests/test_loop_components.py`: the default refusal and the opt-in of the deque, a nested loop
  visiting `[1, 2, 1, 2]`, the guard at and over its bound, a path value, refused bounds, and a
  workflow routing a short and a long text to different branches.
- Verified: `uv run ruff check .` clean, `uv run pytest` 1227 passed.

## Decisions
1. A guard reading the text it measures takes it from a parameter: a guard runs before the writes of
   its own node land, so `output.<own node>` is not yet resolvable there.

## Open questions
None.

## Next steps
1. Session `2026-11-29-implementation-2`: the content package reads a page by its sections in one
   parse, with navigation left out (session `2026-11-29-architecture-1`, decision 4).

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 014, session `2026-11-29-architecture-1`
- Changed: `src/workflow_engine/actions/modify_param_functions.py`,
  `src/workflow_engine/validators/output_function_validators.py`, `tests/test_loop_components.py`
