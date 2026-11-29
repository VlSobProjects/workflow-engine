# Session 2026-11-29-documentation-1

## Type
documentation

## Goal
Give the shipped templates a registry of their live measurements in `examples/README.md` and a
"Measured" section in every walkthrough of a template that calls a model, and name the registry in
the document map.

## Completion criteria
- `docs/rules/documentation-rules.md` §1 names the registry of live measurements in the purpose of
  `examples/`.
- `examples/README.md` has a section "Live measurements": an intro and one row per measurement stated
  by a session note, newest first, the host named by its class, `—` for a field the note does not
  state.
- `examples/documentation-digest.md`, `examples/reorganize-folder.md` and
  `examples/folder-inventory-to-csv.md` each have a section "Measured" with the recommended model per
  role where a session made one, the host class, the headline figures, the date and links to the
  session notes and to the registry.
- No changed file holds a local path, a user name, a host name or an address.
- `uv run ruff check .` and the two example test files pass.

## Scope boundaries
- No change to code, to the definitions or to `src/workflow_engine_providers/example_config.json`.
- No new measurement: every row comes from a committed session note.
- `README.md`, `approve-and-copy.md` and `flatten-copy-tree.md` are not touched; the two walkthroughs
  have no model step.
- The template table of `examples/README.md` gains no "Last measured" column: the registry is the one
  place of the fact.

## Status
`completed`

## Result
- The map of `docs/rules/documentation-rules.md` names the registry of live measurements beside the
  registry of templates and the walkthroughs.
- `examples/README.md` gained "Live measurements" with 42 rows: 21 from session
  `2026-11-29-investigation-1`, 1 from `2026-11-28-documentation-1`, 5 from
  `2026-11-28-investigation-4`, 1 from `2026-11-28-investigation-3`, 5 from
  `2026-11-28-investigation-2`, 2 from `2026-11-28-investigation-1`, 1 from
  `2026-11-28-implementation-1`, 2 from `2026-08-25-implementation-8` and 4 from
  `2026-08-25-implementation-3`.
- `examples/documentation-digest.md` gained "Measured": the model of every role of the three
  definitions, the times and claim shares of the GPU server, reasoning off through `body_fields`, and
  the processor-only hosts for functional runs.
- `examples/reorganize-folder.md` and `examples/folder-inventory-to-csv.md` gained "Measured" with what
  their sessions measured and no recommendation.
- `uv run ruff check .` and `uv run pytest tests/test_adr023_digest_example.py
  tests/test_examples_templates.py -q` passed.

## Decisions
1. **The registry is a section of `examples/README.md`**, approved by the owner on 2026-11-29, with
   the host named by its class. It replaces the practice of decision 3 of session
   `2026-08-25-documentation-1`, which kept every measurement in the session notes alone. Not taken: a
   document of its own (a new kind of document in the closed map), the walkthroughs alone (no view
   over all templates).
2. **A walkthrough states the recommendation and the headline figures; the registry holds every row.**
   The template table carries no "Last measured" column, so a new measurement changes one row in one
   place.
3. **Rows keep the template names of their date**: `documentation-digest-headings-first`, replaced by
   `documentation-digest-judged`, and the trial variants built outside the repository keep their rows.

## Open questions
None. The rows of 2026-11-28 name the 36 GB GPU server, which their notes call the remote model
server; the first new-site run used the `qwen3.8:27b` worker, still the default then; both were
confirmed by the session that made the runs.

## Next steps
1. Merge `feature/digest-judged-and-refined` into `development`.
2. The run from CI and the publication of roadmap step 19.

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 014, ADR 023, ADR 024; sessions `2026-11-29-investigation-1`,
  `2026-08-25-documentation-1`
- Changed: `docs/rules/documentation-rules.md`, `examples/README.md`,
  `examples/documentation-digest.md`, `examples/reorganize-folder.md`,
  `examples/folder-inventory-to-csv.md`, this note
