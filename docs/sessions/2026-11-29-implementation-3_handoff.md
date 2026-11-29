# Session 2026-11-29-implementation-3

## Type
implementation

## Goal
Ship the judged and the refined digest definitions with the goal input, and carry the goal, the
bound of a prompt and the navigation rule into the whole-page digest.

## Completion criteria
- `documentation-digest-judged.json` and `documentation-digest-refined.json` judge every section by
  its text on a `judge` provider, in a phase over all pages before any summary on a `worker`
  provider; `documentation-digest-headings-first.json` is removed.
- All three definitions take `pages` and `goal`, tell every node that writes a title to use its own
  words, state the entry length as a target, bound a text in the graph before a call and read pages
  without their navigation.
- A server's switch for reasoning is set in the configuration, not in a definition.
- The three definitions run end to end under pytest on the `fake` adapter.
- `uv run ruff check .` and `uv run pytest` pass.

## Scope boundaries
- `README.md`, the walkthrough and the overview follow in `2026-11-29-implementation-4`.
- No live run; it follows in an investigation session.

## Status
`completed`

## Result
- `documentation-digest-judged` (47 nodes): phase 1 fetches every page, writes its sections with
  `html_sections_to_params`, and asks the `judge` of each section whether it states something for the
  goal; a section over 20000 characters is split and judged part by part. A page keeps the text of
  its chosen sections, a marker when nothing was chosen, or a marker when it could not be read.
  Phase 2 walks the pages again in their order and summarizes each kept text in one `worker` call,
  split part by part when it is over 60000 characters or refused as an overflow.
- `documentation-digest-refined` (42 nodes): the same phase 1 keeps the chosen sections, or parts,
  one by one; phase 2 rewrites the collected text with every unit (`REFINE`), then turns it into the
  entry (`FINAL`).
- `documentation-digest` keeps one `local` provider and one call per page; it gained `goal`, the
  bound before the call and `drop_navigation`.
- `openai_compatible` gained the provider option `body_fields`, a mapping sent in the body of every
  call, which a node's own option of the same key overrides and which never replaces `model` or
  `messages`; a reasoning switch such as `reasoning_effort` is declared there.
- `tests/test_adr023_digest_example.py` covers the three definitions (16 tests): the judge phase
  before any summary, the section text in the judge's prompt, a long section judged in two parts, a
  judge that cannot answer failing the run, the rewrites carrying the collected text, a page over the
  bound split before any call, and the navigation left out. `tests/test_adr014_adapter_package.py`
  covers `body_fields`.
- Verified: `uv run ruff check .` clean, `uv run pytest` 1243 passed.

## Decisions
1. **Reasoning is switched off by the configuration**: the definitions name no server-specific field,
   so a provider that rejects `reasoning_effort` still runs them. Not taken: the option on every
   `llm` node, as the trial definitions did, which ties a shipped template to servers that accept it.
2. **A section over the judge's bound is judged part by part**, and the section is chosen when any
   part is. Not taken: choosing such a section unjudged, which hands the worker whole sections the
   goal may not touch.
3. **The bounds are characters fixed in the definition** — 20000 for a judged unit, 60000 for one
   summary — sized for a window of about 32k tokens; an operator with another window edits them.

## Open questions
- Whether the bounds should become inputs with defaults, so a run on a smaller window needs no copy
  of the definition.

## Next steps
1. Session `2026-11-29-implementation-4`: `README.md`, the walkthrough and the overview.
2. The live runs on the two local hosts.

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 014, ADR 023, ADR 024; session `2026-11-29-architecture-1`
- Added: `examples/documentation-digest-judged.json`, `examples/documentation-digest-refined.json`
- Removed: `examples/documentation-digest-headings-first.json`
- Changed: `examples/documentation-digest.json`, `src/workflow_engine_providers/openai_compatible.py`,
  `tests/test_adr023_digest_example.py`, `tests/test_adr014_adapter_package.py`
