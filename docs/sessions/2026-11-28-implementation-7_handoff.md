# Session 2026-11-28-implementation-7

## Type
implementation

## Goal
Implement ADR 024 — the answer declaration as the constraint of a model reply — merge it into
`development`, and bring it into `feature/adr_023-shipped-content-components` with the digest's
declarations typed.

## Completion criteria
- The provider contract carries the constraint and the applied level (ADR 024 §2).
- Each built-in codec declares the form of its value, and one builder turns a declaration into the
  neutral schema (§3).
- The `llm` action reads `constrain`, refuses it on a `format: text` node, builds the schema at build
  time, passes the constraint, records the requested and the applied level and writes `.schema` under
  `record: true` (§1, §5).
- `openai_compatible` translates `schema` and `json` in one overridable place, yields to the author's
  `response_format`, and names the level sent in a refusal; `fake` and `ollama_systemone` report
  what they apply (§2, §4).
- Help surfaces show `constrain` and the levels each adapter translates.
- `README.md`, `docs/architecture/overview.md` and the walkthroughs in `examples/` are accurate.
- An independent review of the branch is done and its findings are answered.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass on the branch, after
  its merge into `development`, and on `feature/adr_023-shipped-content-components` after
  `development` is merged into it.

## Scope boundaries
- No live run against a model server: the freeze-gate evidence is the next step.
- ADR 024 stays Implementing; no change to ADR 014's text.
- No strict mode, no ceiling of a server's level, no change to the shared binding.

## Status

## Result

## Decisions

## Open questions

## Next steps

## References
- Branch: `feature/adr_024-answer-constraint`
- ADR 024; session `2026-11-28-architecture-2`
