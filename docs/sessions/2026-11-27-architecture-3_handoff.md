# Session 2026-11-27-architecture-3

## Type
architecture

## Goal
Settle the four points of Draft ADR 023 that fix the components' contract and move it to Implementing.

## Completion criteria
- The four points — where a fetched body goes, which elements of an HTML page give its text, what the
  PDF component renders and with which font, the error codes of a fetch — are answered in the ADR body
  with the alternatives weighed, each change recorded in its change log.
- ADR 023 is `Implementing` with its active branch recorded, and its registry row says so.
- This note and its registry row are committed on `development`.

## Scope boundaries
- No code; the PDF library and the font file are chosen in the implementation session.
- The four untriaged notes left by `2026-11-27-architecture-1` are not triaged here.

## Status
`completed`

## Result
- ADR 023 §3 records the four answers, its alternatives the options rejected, its consequences the
  shipped font and the Markdown parser; the change log records the session.
- ADR 023 is `Implementing` with `feature/adr_023-shipped-content-components` as its active branch;
  its registry row says so.

## Decisions
1. **A fetched body goes to a text artifact only** — ADR 023 §3. Weighed against the body in a
   parameter and a configured choice of the two: a large page in `state.params` swells the state
   written every turn, the journal and the report.
2. **The text of a page comes from a configured ordered list of tag names**, defaulting to `main`,
   `article`, `body` — ADR 023 §3. The owner widened the proposed fixed chain to a list an author sets.
   The first tag that occurs gives every occurrence of itself; a list none of whose tags occurs is an
   error value; tag names only, selectors left open. Weighed against the whole body always.
3. **The PDF renders a declared Markdown subset in a Unicode font shipped in the package** — ADR 023
   §3. Weighed against plain text only and against Latin-1 with replaced characters.
4. **A failed fetch has a closed set of error codes**; a body over its bound fails, never truncated —
   ADR 023 §3. Weighed against one code with the cause in its message, and against truncation. The
   bound on the body, in bytes, is separate from the size of a piece given to a model, which stays
   the `chunk_size` of `split_text_to_deque`.

## Open questions
- The PDF library and the font file, with their licences — chosen and approved in the implementation
  session.
- The exact names of the error codes — fixed in the implementation session.
- Carried from `2026-11-27-architecture-2`: whether the report export puts the `llm` audit artifacts on
  the page; the four untriaged notes.

## Next steps
1. `feature/adr_023-shipped-content-components`: the package with fetch and HTML text, then the PDF
   submodule with its approved library and font.
2. The documentation-digest class 4 example with its walkthrough, listing ADR 023, and the model
   comparison on the owner's host.
3. The maintenance session adding the run and the endpoint guard to the `Demonstration` workflow.
4. A triage session for the four notes left, before the phase is closed.

## References
- Branch: `development`
- Changed: `docs/adr/adr-023-shipped-content-components.md`, `docs/adr/README.md`,
  `docs/sessions/README.md`
- Related: ADR 005, ADR 014, ADR 020; session `2026-11-27-architecture-2`
