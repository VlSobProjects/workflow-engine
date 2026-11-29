# Session 2026-11-29-architecture-1

## Type
architecture

## Goal
Turn the findings of session `2026-11-28-investigation-4` into decided work: what goes into the
engine core, into the shipped components, into the digest templates and into the test runs, and in
which order.

## Completion criteria
- Every next step of `2026-11-28-investigation-4` has an answer: taken into the implementation, moved
  to a note, or left to a later session.
- The changes to the core, to the components and to the templates are decided, each with the
  alternative not taken.
- The order of the implementation sessions and of the live test runs is recorded, with the model
  assignment of each host.
- What is not decided is captured as an architecture note.

## Scope boundaries
- No code and no template change; the implementation follows in its own sessions.
- No ADR: every change taken stays inside an accepted ADR; what would need one goes to a note.
- The split of `reorganize-folder` (session `2026-11-28-investigation-3`) stays a separate task.

## Status
`completed`

## Result
- Each next step of `2026-11-28-investigation-4` answered: 1, 2, 5 and 7 taken into the
  implementation below; 3 and 6 taken into the live runs; 4 split between a guard in the graph
  (implementation) and the adapter (note).
- Four architecture notes opened: iteration over a collection, an unguarded transition read after a
  refusal, a model named by a run input, a native adapter for the model server.
- Both local model hosts checked reachable with the models the runs below assign; nothing to
  download.

## Decisions
1. **`init_deque_param` takes `allow_overwrite`**, as `init_list_param` already does, so an inner loop
   seeds its queue again on every pass of the outer one. Not taken: a `for_each` construct, which is
   a second control-flow concept and goes to the note on iteration over a collection.
2. **A prompt is bounded in the graph by a new core guard** that holds when a text parameter is at
   most a configured number of characters, routing an overlong text to the split branch before the
   call. Not taken: a prompt limit inside the `llm` action, first proposed in this session — ADR 014
   §5 keeps the action from counting tokens and makes chunking a graph pattern (alternative F), so a
   limit there would need an ADR; characters counted by a guard claim nothing about tokens.
3. **A model role is a provider entry in the configuration** with its default model; the shipped
   configuration example names one entry per role. Not taken: a reference in `model`, recorded in the
   note on a model named by a run input.
4. **The content package reads a page by its sections in one parse**:
   - the outline function also writes the numbers of the sections to a list parameter;
   - a function writes the text of every section to its own artifact in one pass, so a per-section
     loop reads a file instead of parsing the page again;
   - the text functions take an option that leaves out navigation inside a section — a list whose
     items are only links or the names of subsections — off by default, on in the digest templates.
   Not taken: a prompt telling the model that such a list states nothing, which keeps the text and
   relies on the model.
5. **The digest examples become three**, each taking a collection goal `goal`:
   - `documentation-digest`: the whole page, one model, one call per page — the quick start, kept;
   - `documentation-digest-judged`: a judge decides on every section by its text, in a phase over all
     pages before any summary, then one summary call per page; it replaces
     `documentation-digest-headings-first`, whose single outline call can drop a whole page;
   - `documentation-digest-refined`: the same selection, then the chosen sections read one by one,
     each call rewriting the entry so far — the detailed digest, about twice the time of the judged
     one, its prompts small enough for a processor-only host.
   Every node that writes a title or an entry is told to use its own words, not the goal's; the
   entry length is stated as a target, not a hard word count.
6. **Autonomy for the implementation and the processor-only runs below**: the agent commits on the
   task branch without showing each message first, every message recorded in its session's commit;
   merges into `development` stay with the owner. This applies to this cycle only.
7. **Two hosts, two assignments, run in parallel**:
   - main host: judge `qwen/qwen3-4b-2507`, worker `google/gemma-4-12b-qat`;
   - second host: judge `qwen/qwen3-4b-2507`, worker `qwen/qwen3-8b`, call timeout 3600 s;
   - the remote GPU server later: workers of 26B, 27B and 31B, the refined digest on both goals, and
     a check of the claims of a report by a model.

## Open questions
- Whether the per-section artifacts of decision 4 should become the reference form of the note on
  the content of an artifact in template text, once that note is decided.
- What window the processor-only hosts load the worker with: the judged summary of a long page asked
  for about 30k tokens on the remote server.

## Next steps
1. Implementation on one branch `feature/digest-judged-and-refined`, one session each:
   1. decisions 1 and 2 in the core, with their tests;
   2. decision 4 in the content package, with its tests;
   3. decision 5: the judged and refined definitions, the goal input and the prompts, run end to end
      by the test suite on the `fake` adapter; the headings-first definition removed;
   4. `README.md`, the walkthrough in `examples/` and the overview carried to the result.
2. An investigation session runs both new definitions and the kept one on the four pages and the two
   goals of `2026-11-28-investigation-4` on both local hosts (decision 7), plus one run with a prompt
   bound below a page and one with an unreachable host; every report checked for its names, the goal
   markers, the goal's wording in titles and entry length.
3. An investigation session on the remote GPU server for the larger workers, the refined digest on
   both goals and the model check of claims; then the run from CI and the publication of roadmap
   step 19.
4. The split of `reorganize-folder`, separately.

## References
- Branch: `docs/digest-improvement-plan`
- Related: ADR 014, ADR 023, ADR 024; sessions `2026-11-28-investigation-3`,
  `2026-11-28-investigation-4`
- Added: `docs/architecture/notes/2026-11-29-iteration-over-a-collection.md`,
  `docs/architecture/notes/2026-11-29-unguarded-transition-after-a-refusal.md`,
  `docs/architecture/notes/2026-11-29-model-named-by-run-input.md`,
  `docs/architecture/notes/2026-11-29-native-model-server-adapter.md`
