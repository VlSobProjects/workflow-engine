# Session 2026-11-29-implementation-5

## Type
implementation

## Goal
Keep a session loadable when a parameter is written over with a value of another type.

## Completion criteria
- A parameter written over with a value its codec cannot hold takes the codec of the new value, and
  keeps its producer; a value of the same type keeps the codec.
- A run that walks a queue of numbers to its end leaves a session that a new engine loads.
- `uv run ruff check .` and `uv run pytest` pass.

## Scope boundaries
- No change to `set_param_from_deque` or to the definitions; the write of the state is fixed where
  every overwrite passes.

## Status
`completed`

## Result
- `StateModel._param_write` writes an overwrite through `_overwrite`: the value is set in place when
  the codec decodes it, otherwise the parameter is rebuilt under the codec `find_codec` gives the new
  value, its producer kept. A `None` value is set in place as before.
- Found by the report command of the CI demonstration under construction: the state of a judged
  digest held `cur_num` as `"empty"` under the `int` codec, written by `set_param_from_deque` over the
  last section number it popped, and loading the session failed with `Expected an int, got str`.
  The live runs completed because nothing read their state back; `status`, `report` and `resume` on
  any of them would have failed the same way.
- Two tests in `tests/test_loop_components.py`: a queue of numbers walked to its end reloads, its
  last value the `on_empty` text; a value of the same type keeps the `int` codec. The first fails
  without the change.
- Verified: `uv run ruff check .` and the format check clean, `uv run pytest` 1245 passed.

## Decisions
1. **An overwrite follows the type of the value it writes**, as a new parameter does. Not taken:
   refusing a value of another type, which would fail every loop whose `on_empty` text replaces a
   number or a path; or a text marker of `set_param_from_deque` typed like the popped items, which
   fixes one function and leaves every other overwrite open.

## Open questions
- Whether a declared input written over by a node with a value of another type should be refused
  instead, once a declaration of a parameter's type outlives its binding.

## Next steps
1. The CI pipeline of the documentation digest showcase (`chore/digest-pipeline`).

## References
- Branch: `fix/param-overwrite-codec`
- Related: ADR 012
- Changed: `src/workflow_engine/models/state.py`, `tests/test_loop_components.py`
