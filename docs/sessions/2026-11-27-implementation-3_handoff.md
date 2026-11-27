# Session 2026-11-27-implementation-3

## Type
implementation

## Goal
Ship the documentation-digest class 4 example of ADR 023: a list of public pages fetched, their text
summarized by an `llm` node and composed by a model into one Markdown document delivered as a PDF,
run end to end under pytest on the `fake` adapter and loopback pages.

## Completion criteria
- `examples/documentation-digest.json` takes the list of page addresses as an input, never as a
  constant of the definition, and delivers the PDF as its deliverable.
- `fetch_url_to_artifact` and `html_text_to_artifact` accept an opt-in `allow_overwrite`, so a loop
  reuses one working artifact per page; without it both still refuse an existing name or path.
- A failed fetch is routed by its code: a timeout or a connection error retried within a bound, any
  other failure recorded for that page while the run goes on; a page text the model refuses as too
  large goes through the split-and-accumulate branch of `split_text_to_deque`.
- The summaries are composed into the document by a last `llm` node, written as a Markdown artifact
  and then as the PDF.
- A test runs the example end to end on the `fake` adapter against a loopback server, reaching no
  network, and covers a skipped page beside the summarized ones.
- `examples/documentation-digest.md` carries the scenario header listing ADR 023, and
  `examples/README.md` lists the template.
- ADR 023 records the overwrite opt-in in its implementation notes.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- No live run on the owner's model host, no choice of the pages and no model comparison: that is the
  next session.
- No change to the core; the overwrite opt-in is the add-on's.
- No `Demonstration` workflow and no endpoint guard.
- `README.md` and `docs/architecture/overview.md` are not changed in this session.

## Status
`completed`

## Result
- `examples/documentation-digest.json` takes `pages` and `topic` as inputs and delivers `digest_pdf`
  and its source `digest_md`; per page it fetches, takes the text, summarizes, splits on
  `context_overflow`, or skips a page marked `not available`, and a last `llm` node edits the
  sections into the Markdown the PDF is written from.
- `fetch_url_to_artifact` and `html_text_to_artifact` take `allow_overwrite`, written once in the
  add-on's own write helper; without it both refuse as before, and with it neither moves a name to
  another path nor takes the path of another artifact.
- `tests/test_adr023_digest_example.py` runs the example end to end on the `fake` adapter against a
  loopback server, a summarized, a split and a skipped page in one run, and the failed editor call;
  the add-on tests cover the opt-in.
- The walkthrough carries the scenario header listing ADR 023; `examples/README.md` lists the
  template; ADR 023 records the opt-in in its implementation notes and change log.
- Ruff, the format check and the 989 tests pass.

## Decisions
1. **A loop reuses one working artifact per page through an opt-in overwrite** of the two
   components, not template text in their address and name (which ties the pages to one address
   scheme) and not template text in every core function argument (an ADR 016 extension). Approved
   by the owner. Recorded in ADR 023.
2. **The digest is composed by a last `llm` node** from the sections as JSON, not by a new function
   joining texts in the add-on or the core. Approved by the owner. Whether models keep the source
   links is measured by the live run; a join function is the fallback.
3. **A page that cannot be read does not fail the run**: it reaches the editor as `not available`,
   without the reason, which stays in the journal and the records because an error message may name
   a host.
4. **A fetch timeout or connection error is retried once, and an exhausted retry fails the run**
   under `max_attempts_exceeded`: the engine routes no transition after the repeats run out, and a
   network down twice in a row leaves no digest worth delivering.
5. **The add-on's write helper writes the overwrite itself** and delegates every other case to the
   ADR 020 write, so the core is not changed; the price is the file write written twice.

## Open questions
- Whether the editor model keeps every source link as given; measured in the live run.
- Whether the page text on the bus (`READ_TEXT`) swells the state, the journal and the report on
  real pages; measured in the live run.

## Next steps
1. The live run on the owner's model host: the pages chosen with the site's terms checked, the model
   comparison and its choice, the context window found by trying settings.
2. `README.md` and `docs/architecture/overview.md` describe the content package, its extra, its
   three components and the overwrite opt-in before the branch merges.
3. The maintenance session adding the run and the endpoint guard to the `Demonstration` workflow.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `examples/documentation-digest.json`, `examples/documentation-digest.md`,
  `src/workflow_engine_content/_artifact_write.py`, `tests/test_adr023_digest_example.py`
- Changed: `src/workflow_engine_content/fetch.py`, `src/workflow_engine_content/html_text.py`,
  `tests/test_adr023_content_package.py`, `examples/README.md`,
  `docs/adr/adr-023-shipped-content-components.md`
- Related: ADR 014, ADR 020, ADR 023; sessions `2026-11-27-implementation-1`,
  `2026-11-27-implementation-2`
