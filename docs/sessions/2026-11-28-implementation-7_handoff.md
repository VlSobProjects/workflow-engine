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
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass on the branch and
  after its merge into `development`.

## Scope boundaries
- No live run against a model server: the freeze-gate evidence is the next step.
- ADR 024 stays Implementing; no change to ADR 014's text.
- No strict mode, no ceiling of a server's level, no change to the shared binding.

## Status
`completed`; the merge into the ADR 023 branch, the digest's typed declarations and the live runs
moved to a session of their own on that branch (next steps).

## Result
- The provider contract carries the constraint and reports the applied level; the core builds the
  schema from the declaration and the codec forms, the `llm` action reads `constrain`, records both
  levels and writes `.schema`; `openai_compatible` translates both levels in one overridable method;
  `fake`, `lmstudio` and `ollama_systemone` report what they apply; the help surfaces show
  `constrain` and the levels. `README.md` and `docs/architecture/overview.md` describe it.
- The core and the adapters were built in parallel against the contract committed first, then an
  independent review of the branch found no defect against ADR 024 and four points, all answered:
  `lmstudio` advertised a `json` level LM Studio refuses (measured on the live server), the schema
  was one dict shared by every call and the audit, the documentation overstated when the schema
  artifact is written, and the help named an adapter translating nothing as translating `none`.
  Not taken from the review: `constrain: null` read as the default on a `json` node, as `format` and
  `record` read a null; a load failure of `lmstudio` before any chat request reporting `none`, which
  is what was applied.
- Verified on the branch: `uv run ruff check .` clean, `uv run ruff format --check .` clean,
  `uv run pytest` 1031 passed (918 before the branch).

## Decisions
1. **The contract was committed alone before the work split**, so the core and the adapters could be
   built in parallel against one shape. Not taken: one sequential implementation (twice the time for
   two halves that share only the contract).
2. **`lmstudio` sends the `json` level as a `json_schema` of any object**, overriding only the
   translation ADR 024 §4 designates: LM Studio answers `json_object` with a 400 and accepts that
   schema. Not taken: dropping the `json` level from `lmstudio` (a definition at `constrain: json`
   would lose the constraint on the one server measured), leaving it (every such call refused).
3. **ADR 024 is amended in place**: §3 states its rule as no other value than the binding produces,
   since the `int` form excludes a fraction its codec would only truncate; §5 writes the schema
   wherever the prompt is written; the implementation notes record the LM Studio refusal.
4. **The schema of a node is copied into each call**, so an adapter adapting it in place reaches
   neither the next call nor the audit. Not taken: a deeply frozen schema (the audit and every
   adapter would have to thaw it before encoding).

## Open questions
- None new; ADR 024 keeps the strict mode open.

## Next steps
1. A session on `feature/adr_023-shipped-content-components`: `development` merged into it,
   `"type": "str"` on the digest's answer declarations, the suite run, and both digest definitions run
   live on `ministral-3-3b` and `qwen3-4b-2507`, recorded in the runs folder.
2. `reorganize-folder` run on a local model, the rest of the freeze-gate evidence of ADR 024.
3. The remote run.

## References
- Branch: `feature/adr_024-answer-constraint`
- ADR 024; session `2026-11-28-architecture-2`
- Changed: `README.md`, `docs/architecture/overview.md`, ADR 024 (amendments)
