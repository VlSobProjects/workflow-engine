# Session 2026-11-29-documentation-2

## Type
documentation

## Goal
Close the cycle of the documentation digest — implementation, live measurement, the CI showcase —
with its state recorded, and plan the session that follows it.

## Completion criteria
- Roadmap step 19 records the first runs published from CI.
- The session notes of the cycle carry their outcome; the registry of live measurements carries the
  runs from CI.
- The next session is planned: the showcase made presentable, and what the consumers of the engine are
  told, with the points every letter must carry.

## Scope boundaries
- No code, no workflow and no run.
- No letter is written on the exchange desk; the letters are the next session's work.

## Status
`completed`

## Result
- Roadmap step 19 is done: the `Documentation digest` workflow published its first three runs from CI
  on 2026-11-29, one per digest on the same two database pages and goal, beside the step 17 pages.
- The cycle is recorded in sessions `2026-11-29-architecture-1`, `-implementation-1` to `-5`,
  `-investigation-1`, `-documentation-1` and `-maintenance-1`; the registry of live measurements in
  `examples/README.md` holds the runs from CI.

## Decisions
1. **Live runs of this cycle are finished.** What the next session needs from the model server is a
   run started from the showcase workflow, not a measurement.

## Open questions
- The open questions of `2026-11-29-investigation-1` stay open: the q4 judge blind to the blog post
  on goal B, the claim check reading the page by paragraphs, the goal repeated by `FINAL` in a title.

## Next steps
1. **The showcase, made presentable** (a maintenance session): the root page and the gallery read as
   an introduction for a visitor — what the engine is, what each run shows, how a run was made — with
   the three digests on the same input side by side, the scenario explained in a line each, the
   models and the time of a run stated, and the page checked at phone width and in both colour
   schemes. The link from `README.md` names the digests.
2. **The consumers told what changed** (a documentation session on the exchange desk, every letter a
   `draft` the owner releases, one letter per addressee): first `llm-test-bench`, the project that will
   test and debug workflows, then every other consumer the desk lists. Every letter carries:
   - what changed in the engine: `init_deque_param` with `allow_overwrite`; the guard
     `is_text_length_at_most`; an overwrite taking the codec of its value (a session written before the
     fix with a value its codec cannot read stays unloadable); `body_fields` of `openai_compatible`;
   - what changed in the content package and the examples: `html_sections_to_params`,
     `drop_navigation`; the digests taking `goal` in place of `topic`; `documentation-digest-headings-first`
     removed; the judged and refined digests with the roles `judge` and `worker`;
   - what the testing taught: the processor-only hosts for functional runs with one small model, a
     GPU server in an agreed window for large models with nothing loaded locally; selection by a
     section's text rather than its heading; two phases so the models switch once a run; counting a
     judge's recall from the records; a model's check of the claims read by hand before it is
     trusted; the registry of live measurements as the reference of what was measured where;
   - for `llm-test-bench` in particular: the claim check and the recall count as candidates for its
     own checks, and the CI workflow as a way to run a shipped definition on given inputs.

## References
- Branch: `development` (documentation only)
- Related: ADR 022, ADR 023; sessions `2026-11-29-investigation-1`, `2026-11-29-maintenance-1`
- Changed: `docs/architecture/roadmap.md`, `docs/sessions/2026-11-29-maintenance-1_handoff.md`
