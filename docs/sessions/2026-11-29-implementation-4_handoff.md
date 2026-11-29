# Session 2026-11-29-implementation-4

## Type
implementation

## Goal
Carry `README.md`, the digest walkthrough, the examples index and the overview to the result of
sessions `2026-11-29-implementation-1` to `-3`.

## Completion criteria
- The walkthrough `examples/documentation-digest.md` describes the three shipped digest definitions
  as they are: the `goal` input, the bound before a summary, the navigation left out, the prompt
  rules, the end codes taken from the definitions, the `judge` and `worker` providers, and when to
  choose which; the headings-first variant is gone from it.
- `examples/README.md`, `README.md` and `docs/architecture/overview.md` name the two new variants,
  `html_sections_to_params`, `drop_navigation`, `is_text_length_at_most` and `body_fields` where they
  describe the digest, the content components, the bound of a prompt or the adapter options.
- No mention of the headings-first variant, of a `topic` input or of `sections_too_large` is left in
  those four files.
- `uv run pytest` on the digest example and `uv run ruff check .` pass.

## Scope boundaries
- No code, definition or test change.
- Documents outside the four named above and the scenario registry are not edited.

## Status
`completed`

## Result
- `examples/documentation-digest.md`: the header carries `goal`, the bound of 60000 characters on
  the split path and `entries_too_large` in place of `sections_too_large`; the step by step gained
  the `FITS` bound, `drop_navigation` and the prompt rules (own-words headings, the length as a
  target of about N words); the provider example shows `body_fields` with `reasoning_effort`. "The
  two-phase variants" replaces the headings-first section: the `judge` and `worker` roles with a
  configuration example, the node table of the shared selection phase (the 20000-character judge
  bound, part-by-part judging, the marks for a page not read and a page holding nothing), one table
  per variant with its own end codes, and a table of which to choose. "What the tests cover" lists
  the tests of all three definitions.
- `examples/README.md`: the digest row names the goal; the variants paragraph and table list
  `judged` and `refined`.
- `README.md`: the digest row names the goal; a paragraph names the two variants and their
  providers; the content functions list `html_sections_to_params` and `drop_navigation`; the
  adapters paragraph states `body_fields`; the overflow section states `is_text_length_at_most`.
- `docs/architecture/scenarios/README.md`: the row of `documentation-digest` describes the
  sections judged by their text and the three ways an entry is written.
- `docs/architecture/overview.md`: the content components carry `html_sections_to_params` and
  `drop_navigation`, the digest sentence names the three definitions, the failure paragraph the
  character guard, the adapters paragraph `body_fields`.
- Verified: `uv run pytest tests/test_adr023_digest_example.py` 16 passed; no test reads the changed
  documents; `uv run ruff check .` clean. The full suite was not run, since no code changed.

## Decisions
None.

## Open questions
None.

## Next steps
1. The live runs on the two local hosts (session `2026-11-29-architecture-1`, next step 2): the three
   definitions on the four pages and two goals, a run with a prompt bound below a page and one with
   an unreachable host, every report checked for its names, the goal markers, the goal's wording in
   titles and the entry length.
2. The live runs on the remote GPU server (next step 3), then the run from CI and the publication of
   roadmap step 19.

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 014, ADR 023; sessions `2026-11-29-architecture-1`, `2026-11-29-implementation-1`,
  `2026-11-29-implementation-2`, `2026-11-29-implementation-3`
- Changed: `examples/documentation-digest.md`, `examples/README.md`, `README.md`,
  `docs/architecture/overview.md`, `docs/architecture/scenarios/README.md`
