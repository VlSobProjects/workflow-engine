# Session 2026-11-28-investigation-2

## Type
investigation

## Goal
Bring ADR 024 into this branch and measure it live: both digest definitions on `ministral-3-3b` and
`qwen3-4b-2507`, no hint in the prompts.

## Completion criteria
- `development` is merged into this branch, the digest's answer declarations are typed `str`, and
  `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.
- Both digest definitions run live on both models over the pages of session
  `2026-11-28-investigation-1`, each run kept in the runs folder, and the record of every constrained
  call is read for its requested and applied level.
- The findings are recorded, each with its answer or its next step.

## Scope boundaries
- No change to the engine code unless a run shows a defect and the change is recorded here.
- The runs' configurations, sessions and results stay outside the repository.
- `reorganize-folder` and the remote run are not part of this session.

## Status

## Result

## Decisions

## Open questions

## Next steps

## References
- Branch: `feature/adr_023-shipped-content-components`
- Related: ADR 023, ADR 024; sessions `2026-11-28-investigation-1`, `2026-11-28-implementation-7`
