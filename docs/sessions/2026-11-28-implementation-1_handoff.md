# Session 2026-11-28-implementation-1

## Type
implementation

## Goal
Rehearse the documentation-digest example of ADR 023 live on a local model server through the
`openai_compatible` adapter, and try workflow variants on it, ahead of the main live run on a remote
server with larger models and sites.

## Completion criteria
- Variant A, the shipped example unchanged, runs end to end on two small local models over public RFC
  and release-note pages, the split branch of a large page included.
- Variant B, the headings of a page first and then the text of the sections chosen from them, is
  assembled from shipped components and run.
- What breaks or is awkward in the engine and the content components is recorded.
- First answers to the two open questions of `2026-11-27-implementation-3` are recorded: whether the
  editor keeps the source links, and whether the page text on the bus swells the state, the journal
  and the report.

## Scope boundaries
- No model choice and no context window settled: the remote run settles them.
- No change to the code or the shipped examples unless the run shows it is needed and the owner
  approves it.
- The run's configuration, sessions and variant definitions stay outside the repository.

## Status
`completed`

## Result
- Variant A ran to a delivered PDF on `ministral-3-3b` and `qwen3-4b-2507`, both loaded with an 8k
  window, over RFC 8259, RFC 9457, the Python 3.13.0 release page and a missing RFC: about five
  minutes on the first model, three and a half on the second. The missing page was skipped under
  `fetch_http_status`; RFC 9457 took the split branch on the first model. A first attempt with
  RFC 9110 was stopped: its 454 KB of text made 76 sequential part calls at about 30 seconds each.
- Variant B, the `h2` headings read first and a model call choosing the sections to focus on or
  marking the page off the topic, was assembled from shipped components only and ran on both
  models. The choice of sections was sensible; it narrowed the summaries but saved no call, since the
  whole text still reaches the model.
- Findings on the engine and the content components:
  - An RFC page in the legacy format is a bare `pre` fragment with no `body`: the default tag list
    finds nothing and the page is skipped under `html_text_no_tag`. Adding `pre` to the list in the
    definition reads it.
  - No component cuts a page into the text under each heading, so a headings-first reading cannot
    send the model only the chosen sections.
  - With a large page the page text and the part deque sit on the bus: the state of the stopped
    RFC 9110 run reached 872 KB, written every turn. The journal and the report stay small.
  - The Markdown subset of the PDF writer prints a thematic break (`---`) and inline code backticks
    literally, and the shipped font has no glyph for `≥`; both models wrote such Markdown although
    the prompt names the subset.
  - The `run` result of a completed workflow carries the last routed error code of any node, here
    `fetch_http_status` of the skipped page, which reads as a failure.
- First answers to the open questions of `2026-11-27-implementation-3`:
  - The editor does not keep the source links reliably: one run dropped the entry of a skipped page,
    one left two entries without a source line and put the lines at the end, one rewrote the target
    of a link to another host while keeping its text.
  - The page text on the bus swells the state for a large page (see above), not the journal or the
    report.

## Decisions
1. **The local run is a rehearsal**: the model choice, the context window and the larger sites
   belong to the main live run on a remote server with larger models. Stated by the owner.
2. **No change to the code or the shipped example in this session**: the findings are recorded and
   each change is left to its own decision.

## Open questions
- Whether the source lines are written by the engine, a join function placing each address after
  the model's text, rather than by the editor model: the fallback named in decision 2 of
  `2026-11-27-implementation-3`, now backed by the measured link rewrite.
- Whether `html_text_to_artifact` treats a page with no `body` as its body, as a browser does, or
  the example lists `pre` among its tags.
- Whether a component splitting a page into its sections by heading is added, so a headings-first
  variant sends only the chosen sections; an addition to the content package under ADR 023.
- Whether the PDF writer's subset gains the thematic break and inline code, or the prompt and the
  font are tightened instead.
- Whether the page text stays on the bus or the split reads the text artifact directly.

## Next steps
1. The main live run on the remote server: larger models and sites, the model choice and the
   context window, the link keeping measured again.
2. Decide the open questions above before the branch merges; each accepted one is a change on this
   branch with its tests.
3. `README.md` and `docs/architecture/overview.md` describe the content package, its extra, its
   three components and the overwrite opt-in before the branch merges.
4. The maintenance session adding the run and the endpoint guard to the `Demonstration` workflow.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Related: ADR 023; session `2026-11-27-implementation-3`
