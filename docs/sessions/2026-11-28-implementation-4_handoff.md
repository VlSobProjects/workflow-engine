# Session 2026-11-28-implementation-4

## Type
implementation

## Goal
Build decisions 2 and 5 of `2026-11-28-architecture-1`: the implied body in
`html_text_to_artifact` and the two functions that read a page by its sections, and rebuild the
headings-first variant of the documentation digest on them without `pre`.

## Completion criteria
- With `body` listed and no `body` tag in the page, `html_text_to_artifact` reads the visible text
  outside `head` and `title` and answers `body`; a list without `body` behaves as before.
- `html_outline_to_artifact` writes the numbered headings with the number of sections as output
  text, `0` for a page with no headings; `html_sections_to_artifact` writes the chosen sections in
  document order under their headings, repeats collapsed, with `html_sections_invalid`,
  `html_sections_out_of_range` and `html_sections_none_chosen`; both choose the container as the HTML
  text does, cut by `heading_tag` (default `h2`), take `allow_overwrite` and write through the shared
  artifact write, on the parser and the rendering of `html_text`, not a copy.
- A test covers every rule of the three components.
- The variant plans on the outline in `format: json` with a `list` answer, routes an empty choice to
  the off-topic skip, an invalid or out-of-range one and a page with no headings to reading it whole,
  keeps the split as the guard, and lists `main`, `article`, `body` only.
- `tests/test_adr023_digest_example.py`, the walkthrough, `examples/README.md` and the ADR 023
  implementation notes with a change-log line describe what was built.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- Decisions 1, 3, 4 and 6 of `2026-11-28-architecture-1` are not touched; the base definition is
  unchanged.
- No live run against a model; the registry row is added at the merge.

## Status
`completed`

## Result
- `html_text.py` collects the implied body in the same parse and marks where every heading starts
  and ends; the list check, the source read and the container choice moved into a shared
  `read_container`, which `html_text_to_artifact` and the section functions call. Its behaviour for
  a page with a `body` tag, and for a list without `body`, is unchanged. A `head` whose end tag is
  omitted ends at the first start tag or visible text that cannot sit in it, so a page that omits
  `</head>` as well as the `body` tags keeps its text (found in review).
- The module `html_sections.py` holds `html_outline_to_artifact` and `html_sections_to_artifact`,
  imported by the package. The outline reads `3. Request Methods`, section `0` as
  `0. (text before the first heading)` when it carries text; the sections are joined by an empty
  line, each starting with its heading, and the output text is the numbers written.
- The variant's nodes are `OUTLINE`, `READ_OUTLINE`, `PLAN` answering `{"sections": [...]}` and
  `SECTIONS`; `HEADINGS`, `READ_HEADINGS`, `NO_HEADINGS` and the `focus` parameter are gone, and the
  summary prompts are the base definition's, the text already being the chosen sections.
- Forty-two new unit tests cover the implied body, the outline and the sections; the variant's
  tests now assert that the summary prompt carries the chosen section and not the other, that a
  bare `pre` page is read whole from its implied body without a plan call, that a choice of `9`,
  `"2"` or `true` reads the page whole, and that chosen sections refused as too large are split.
- Ruff, the format check and the test suite pass (1063 tests).

## Decisions
1. **A heading of `heading_tag` or a higher level starts a section.** The decision says a section
   ends at the next heading of the same or a higher level but not where the text after a higher one
   belongs; giving it a section of its own loses no text, where the alternative leaves it in none.
   An `h1` page title is therefore section `1` on a typical page, not part of section `0`.
2. **The output text of `html_outline_to_artifact` counts the headed sections only**, so a page with
   no headings answers `0` even when its text is listed as section `0`.
3. **Section `0` is labelled `(text before the first heading)` and a heading with no text
   `(heading without text)`**, fixed labels, since the outline needs a line a model can choose and the
   page offers no words for either.
4. **The output text of `html_sections_to_artifact` is the numbers written, `2, 4`**, so the record
   of the visit shows the collapsed choice.
5. **A `heading_tag` other than `h1` to `h6` fails the run as a `FunctionRuntimeError`**, the
   convention for a misconfigured argument; the decision's closed set names no code for it.
6. **The section functions share the codes of the HTML text** for the list, the source, the
   container and the write (`html_text_write_error` included) instead of codes of their own, since
   the decision names only the three choice codes; a choice that is malformed or empty is refused
   before the page is read.
7. **In the variant, `html_text_empty` from `SECTIONS`** (chosen sections with no visible text) reads
   the page whole, as an invalid choice does.
8. **An unclosed heading's title ends at the next block, and a heading start inside an open, still
   empty title starts a section of its own**, as a browser closes the first heading; found in review.

## Open questions
None.

## Next steps
1. Implementation on this branch: the fallback and monospaced fonts, the missing glyphs in the
   record, the thematic break and inline code (decision 3).
2. A `fix/` branch from `development`: the `run` result carries the error fields only for a failed
   workflow (decision 6).
3. The main live run on the remote server, both definitions, the link keeping and the calls saved by
   the sections measured.
4. `README.md` and `docs/architecture/overview.md` describe the content package and the new core
   function before the branch merges.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `src/workflow_engine_content/html_sections.py`
- Changed: `src/workflow_engine_content/html_text.py`, `src/workflow_engine_content/__init__.py`,
  `examples/documentation-digest-headings-first.json`, `examples/documentation-digest.md`,
  `examples/README.md`, `docs/adr/adr-023-shipped-content-components.md`,
  `tests/test_adr023_content_package.py`, `tests/test_adr023_digest_example.py`,
  `tests/test_adr023_pdf.py`
- Related: ADR 023; sessions `2026-11-28-architecture-1`, `2026-11-28-implementation-3`
