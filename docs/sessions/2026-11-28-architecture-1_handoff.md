# Session 2026-11-28-architecture-1

## Type
architecture

## Goal
Decide the open questions of the live rehearsal of `2026-11-28-implementation-1` before the main
live run on the remote server.

## Completion criteria
- Each of the six questions below has a recorded decision — accepted, rejected or deferred — weighed
  against at least two alternatives:
  1. the source lines of the digest written by the engine rather than by the editor model;
  2. a page with no `body` in `html_text_to_artifact`;
  3. the Markdown subset and the glyph coverage of the PDF writer;
  4. the page text and the part deque on the bus;
  5. a component splitting a page into its sections by heading;
  6. the `error_code` of a completed workflow in the `run` result.
- An accepted decision under ADR 023 is written into the ADR with a change-log entry; a deferred one
  into its "Leaves open" or a note in `docs/architecture/notes/`.

## Scope boundaries
- No code: each accepted change is an implementation session of its own.
- The remote run's model choice and context window are not settled here.

## Status
`completed`

## Result
- All six questions are decided, each against at least two alternatives: five accepted as changes,
  one (the page text on the bus) accepted as it is with its bound recorded.
- ADR 023 is amended in place: the implied body, the sections of a page, the fallback and
  monospaced fonts with the missing glyphs in the record, the thematic break and inline code, the
  measured peak of the bus and the content reference left open.
- The note `2026-11-28-artifact-content-in-template-text` captures the reference to the content of an
  artifact in template text.

## Decisions
1. **The source lines of the digest are written by the engine, not by the editor model.** A new core
   output function `render_template_to_param` renders ADR 016 template text against the state into a
   string parameter; the digest appends one entry per page with it, and the editor model writes only
   the title and the opening paragraph. It enters the core under ADR 020, whose rule admits a new
   output function for a need a scenario names — here roadmap step 19; ADR 023 records only that the
   example uses it. The function, as agreed:
   - `param_name`; exactly one of `template_path` (the ADR 020 loader and path resolution) or
     `template_text` (the template inline in the definition, resolved by the function itself, no
     extension of ADR 016); `mode` `set` (default) or `append`; `separator`, default empty, inserted
     before appended text only when the existing string is not empty.
   - Substitution as ADR 016, collections as compact JSON, no iteration: a loop stays in the graph.
   - `append` never creates the parameter: a missing one is `param_not_found`, a non-string one
     `param_type_mismatch`, as `append_to_param`. The template codes are those of
     `render_template_to_artifact`, plus one for a source given not exactly once; an unresolved
     reference fails the run. The output text is the rendered text.
   - The entry heading is the model's judgment: the page summary node answers `page_title` and
     `page_summary` in `format: json`; the entry template is a file beside the example.
   Weighed and not taken: a guard checking every address in the editor's text (verification, not
   construction: it burns retries and drops entries it cannot restore), a digest-composing function
   in the content package (one example's shape in a shipped package), a tightened prompt (the
   rehearsal measured a rewritten link target despite "exactly as given").
2. **`body` in the tag list of `html_text_to_artifact` names the body of the document, implied when
   the markup omits its tags, as HTML defines it.** When `body` is listed and the page has no `body`
   tag, the visible text outside `head` and `title` is the body; the output text stays `body`, and a
   list without `body` behaves as today. An amendment of ADR 023 §3, written into the ADR with its
   implementation note and change-log entry. The headings-first variant then drops `pre` from its
   list, the workaround its decision 2 kept until this question was decided; the base definition is
   unchanged. Weighed and not taken: `pre` listed after `body` by the author (helps only a page whose
   text is in `pre`, and listed before `body` it reduces an ordinary page to its code samples), a
   pseudo-name for the whole document (breaks the rule of tag names only), the page skipped as today
   (loses the main class of sources of the digest).
3. **The PDF writer covers more glyphs and two more Markdown constructs.** An amendment of ADR 023 §3:
   - Glyphs: Noto Sans Math and Noto Sans Symbols 2 ship beside Noto Sans under the same OFL; the
     inline markup wraps each character the main font lacks and a fallback font has in that font,
     since reportlab has no per-glyph fallback. A character no shipped font covers is written as it
     stands and listed, as code points with their count, under `missing_glyphs` in the `details` of
     the visit (the open member of ADR 021 §1), absent when nothing is missing; not routable. The
     shipped font lacked `≥ ≤ ≠ ≈ ∞ √ ∑ ∆`, the arrows and `✓ ✗ ⚠`.
   - Markdown: the thematic break (a line of only `---`, `***` or `___` after an empty line) and
     inline code join the subset; Noto Sans Mono ships for inline code, and fenced blocks and
     tables, today written in the proportional font, move to it. Nothing else joins the subset: it
     grows by what runs measure.
   Weighed and not taken: DejaVu Sans as the main font (changes the look, still no emoji), a mapping
   such as `≥` to `>=` (the silent alteration ADR 023 rejected), an error code for a missing glyph
   (one emoji fails the document with nowhere to route), a parameter listing the missing glyphs
   (surface no scenario asks for; can be added over the record), inline code without a monospaced
   font, a tightened prompt (measured not to work on either model), a normalizing function before the
   PDF (erases the meaning of the markup).
4. **The page text and the part deque stay on the bus.** The peak is about twice the largest page,
   bounded by the fetch's body bound, and does not accumulate: the deque drains and the next page
   overwrites the text; a resume needs the deque. The text is on the bus because a prompt can name a
   file only by its path (`${artifact.<name>}`), not by its content. ADR 023 records the measurement
   and the bound in its Consequences. The real lever, a reference to the content of an artifact in
   template text, is captured in the note `2026-11-28-artifact-content-in-template-text`. Weighed and
   not taken: the split reading the text artifact directly (removes only the split's input copy, the
   deque and the first prompt still hold the text), parts as artifacts with a content reference now (a
   change of the accepted ADR 016 for a bounded cost no scenario hits).
5. **The content package gains two functions that read a page by its sections**, so the
   headings-first variant sends the model only the sections it chose; an addition to the first slice
   of ADR 023 §3, made before the remote run, which otherwise measures a narrowing that saves no call.
   - `html_outline_to_artifact` writes the numbered headings of a page (`3. Request Methods`); its
     output text is the number of sections, `0` for a page with no headings.
     `html_sections_to_artifact` writes the text of the sections named by `sections`, a list of those
     numbers, in document order, each under its heading, repeats collapsed.
   - Shared rules: the container is chosen by `tags` as in `html_text_to_artifact`, the implied body of
     decision 2 included, and a missing one is `html_text_no_tag`; `heading_tag`, default `h2`, cuts the
     page, a section ending at the next heading of the same or a higher level, so its lower headings
     stay inside it; the text before the first heading is section `0`, listed only when it has visible
     text; the text is rendered by the code of `html_text_to_artifact`.
   - Selection is by number, never by heading text, which a model may reword. The items must be
     integers: anything else is `html_sections_invalid`, a number outside the outline
     `html_sections_out_of_range`, an empty list `html_sections_none_chosen`.
   - In the variant the plan node answers `{"sections": [...]}` in `format: json` with `type: list`, a
     reply that is not one being `llm_answer_invalid`; an empty list is the model's "off the topic",
     routed by `html_sections_none_chosen` to the skip, which replaces the `IRRELEVANT` marker; an
     invalid or out-of-range choice degrades to reading the page whole; a page with no headings is read
     whole as today, and the split stays the guard for chosen sections still over the window.
   Weighed and not taken: headings marked as Markdown by `html_text_to_artifact` and a core function
   selecting from the text (boundaries guessed from lines starting with `#`, which `pre` carries), a
   deque of sections judged one by one (more calls, the whole text on the bus), one function with an
   outline mode (two jobs behind one name), digit strings accepted as numbers (a silent
   normalization at a boundary checked by code), deferring (the remote run would not measure the
   variant's purpose).
6. **The `run` result carries `error_code` and `error_message` only for a failed workflow**, as the
   run report of ADR 022 already does. The state keeps the latest error of any node, as the overview
   states; a code a transition routed stays in `errors` and in the node records. No ADR: the result
   is aligned with the meaning the report and exit code `3` already give the code. The change is a
   `fix/` branch from `development`, outside ADR 023. Weighed and not taken: clearing the state's
   code after a node that ends without error (changes the meaning the state, the report and the
   consumer project rely on), renaming it to a last routed error (a contract change, and still shown
   for a completed run), documenting it as it is (the rehearsal read it as a failure).

## Open questions
- Those of the note `2026-11-28-artifact-content-in-template-text`.

## Next steps
1. Implementation on this branch: `render_template_to_param` in the core with its help and tests, and
   both digest definitions rebuilt on it — the summary nodes answering `page_title` and
   `page_summary`, the entries appended from a template file, the editor writing only the title and
   the opening paragraph (decision 1).
2. Implementation on this branch: the implied body in `html_text_to_artifact`, and the two section
   functions with the headings-first variant rebuilt on them and without `pre` (decisions 2 and 5).
3. Implementation on this branch: the fallback and monospaced fonts with their licence, the missing
   glyphs in the record, the thematic break and inline code (decision 3).
4. A `fix/` branch from `development`: the `run` result carries the error fields only for a failed
   workflow (decision 6).
5. The main live run on the remote server, both definitions, the link keeping and the calls saved by
   the sections measured.
6. `README.md` and `docs/architecture/overview.md` describe the content package and the new core
   function before the branch merges.
7. The maintenance session adding the run and the endpoint guard to the `Demonstration` workflow.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Changed: `docs/adr/adr-023-shipped-content-components.md`
- Added: `docs/architecture/notes/2026-11-28-artifact-content-in-template-text.md`
- Related: ADR 016, ADR 020, ADR 021, ADR 022, ADR 023; sessions `2026-11-28-implementation-1`,
  `2026-11-28-implementation-2`
