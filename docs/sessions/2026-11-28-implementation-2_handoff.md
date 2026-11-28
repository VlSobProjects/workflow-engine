# Session 2026-11-28-implementation-2

## Type
implementation

## Goal
Ship the headings-first workflow of the live rehearsal of `2026-11-28-implementation-1` as a variant
of the documentation-digest example, described and run end to end by the test suite.

## Completion criteria
- `examples/documentation-digest-headings-first.json` ships beside the base definition with the same
  inputs and deliverables.
- The walkthrough of `documentation-digest` describes the variant, what it buys and what it does not,
  and `examples/README.md` lists it.
- A test runs the variant end to end on the `fake` adapter against a loopback server, covering a page
  read for its chosen section, a page with no headings read whole, a page left out as off the topic
  and a page skipped on an error.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- No change to the code or to the base definition.
- None of the open questions of `2026-11-28-implementation-1` is decided here.

## Status
`completed`

## Result
- `examples/documentation-digest-headings-first.json` reads the `h2` headings of each page, lets an
  `llm` node choose at most eight sections or answer `IRRELEVANT`, names the choice in the summary
  prompts, reads a page with no headings whole and lists `pre` among the tags of the page text.
- The walkthrough gained the section "Variant: the headings first" and the variant in what the tests
  cover; `examples/README.md` lists the variant and names it among the definitions that call a model.
- `tests/test_adr023_digest_example.py` runs the variant over four pages, one per path, asserting
  the entries the editor receives, the order of the model calls and what the plan and the summaries
  are given.
- Ruff, the format check and the test suite pass.

## Decisions
1. **The workflow ships as a variant of `documentation-digest`**, described in its walkthrough as the
   variants of `folder-inventory-to-csv` are, not as a template of its own. Asked by the owner.
2. **The variant keeps `pre` in its tag list**, the workaround found in the rehearsal; the base
   definition is left as it is until the open question on a page with no `body` is decided.

## Open questions
None beyond those of `2026-11-28-implementation-1`.

## Next steps
1. Decide the open questions of `2026-11-28-implementation-1` before the main live run.
2. The main live run on the remote server, both definitions on larger models and sites.
3. `README.md` and `docs/architecture/overview.md` describe the content package before the branch
   merges.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `examples/documentation-digest-headings-first.json`
- Changed: `examples/documentation-digest.md`, `examples/README.md`,
  `tests/test_adr023_digest_example.py`
- Related: ADR 023; session `2026-11-28-implementation-1`
