# Session 2026-11-29-implementation-2

## Type
implementation

## Goal
Let the content package read a page by its sections in one parse for a loop over them, and leave
in-page navigation out of what a model reads.

## Completion criteria
- One function writes the numbers and the texts of the sections of a page to parameters in one
  parse, the numbers being those `html_sections_to_artifact` accepts.
- `html_text_to_artifact`, `html_outline_to_artifact` and `html_sections_to_artifact` take
  `drop_navigation`, off by default, leaving out `nav` and lists of nothing but in-page links.
- The option leaves the content of the four pages of `2026-11-28-investigation-4` intact and removes
  the table of contents the false fact of that session came from.
- `uv run ruff check .` and `uv run pytest` pass.

## Scope boundaries
- No change to the examples; they follow in `2026-11-29-implementation-3`.

## Status
`completed`

## Result
- New `html_sections_to_params(source_artifact_name, numbers_param_name, texts_param_name, ...)`: two
  deques in the same order, the numbers of the outline and the text of each section under its
  heading, a section with no text left out of both, both parameters written over on every call.
- `drop_navigation` on the three text functions and the new one. `nav` is dropped by a stack of open
  elements, so a `nav` the markup never closes ends with its parent, as in HTML; a `ul` or `ol` is
  held back to its end and left out when its items carry no text outside links whose `href` starts
  with `#`; a list the markup never closes is kept.
- Measured on the four saved pages of the tuning session: the text of the What's New page loses its
  table of contents (120102 to 116541 characters, `optparse` gone from its head), the asyncio
  reference about 1k characters of menu, the blog post and the manual page are unchanged.
- Tests in `tests/test_adr023_content_package.py` (navigation dropped and kept, an unclosed `nav`
  and an unclosed list, the option on every function, the two deques and their errors); the package
  function lists of the registration tests carry the new function.
- Verified: `uv run ruff check .` clean, `uv run pytest` 1238 passed after the registration list of
  `tests/test_adr023_pdf.py` was extended (its first run failed on the missing name).

## Decisions
1. **One function writes the numbers and the texts together**, instead of decision 4 of
   `2026-11-29-architecture-1` as two pieces — numbers from the outline function and one artifact
   per section. A per-section artifact could not be named by a loop, since a reference cannot be
   built from a parameter, and a pair of deques popped together serves the loop with the existing
   `set_param_from_deque`. The text enters the bus, bounded by the page, as the note on the content
   of an artifact in template text already accepts.
2. **A counter of `nav` depth was not enough**: the blog post opens five `nav` elements and closes
   two, which a counter read as the whole `main` being navigation, its text lost.

## Open questions
- Whether a list of in-page links should also be dropped when it sits inside a section a model is
  asked about, as an index of that section; the rule drops it wherever it is.

## Next steps
1. Session `2026-11-29-implementation-3`: the judged and refined digest definitions.

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 023, sessions `2026-11-28-investigation-4`, `2026-11-29-architecture-1`
- Changed: `src/workflow_engine_content/html_text.py`, `src/workflow_engine_content/html_sections.py`,
  `tests/test_adr023_content_package.py`, `tests/test_adr023_pdf.py`
