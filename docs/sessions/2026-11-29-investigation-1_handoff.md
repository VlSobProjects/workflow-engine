# Session 2026-11-29-investigation-1

## Type
investigation

## Goal
Measure the three shipped documentation digests live, choose the model of every role of each, and
run the chosen assignment on sites and goals the definitions were not tuned on.

## Completion criteria
- `documentation-digest`, `documentation-digest-judged` and `documentation-digest-refined` are run
  on the four pages and the two goals of session `2026-11-28-investigation-4`, with several judges and
  workers, and every report is checked for its names, the goal markers, the goal's wording and its
  length.
- The claims of the reports are checked by a model against the page and the flagged ones read by hand.
- A model is chosen for every role of every definition, with the reason.
- The chosen assignment runs on at least three new sites and goals, from one command naming the
  scenario, the server, the goal and the pages.

## Scope boundaries
- No change to the engine or to the definitions; the configuration example names the chosen models.
- Runs, configurations, run scripts and their results stay outside the repository.

## Status
`completed`

## Result
- Hosts: an Ollama server with a 36 GB GPU, reached over IPv4 through `openai_compatible`; two
  processor-only LM Studio hosts, one model each, ran the judged and refined digests overnight. Reasoning
  was off on every call through the provider option `body_fields`.
- 30 runs on the GPU server and 9 on the processor-only hosts, all `completed`, plus two fault runs:
  an unreachable server failed the run in 10 s under `max_attempts_exceeded`, and a summary bound of
  3000 characters sent the text to the split branch before any call.
- Time on the GPU server, four pages, goal A / B:

  | Worker (judge `qwen3:4b` q4) | judged | refined | whole page |
  | --- | --- | --- | --- |
  | `gemma4:26b` MoE q8 | 9.2 / 4.4 min | 10.1 / 7.2 min | 2.4 / 2.4 min |
  | `gemma4:31b` dense | 5.9 / 3.7 min | 11.4 / 8.2 min | 5.3 / 5.2 min |
  | `qwen3.8:27b` dense | 4.9 / 3.1 min | 10.4 / 7.3 min | 4.2 / 4.1 min |
  | `gemma4:12b` q8 | 5.3 / 2.3 min | 32 / 19 min | 4.4 / 4.0 min |

  The same two definitions on the processor-only hosts took 33 min to 4.6 h a run.
- Selection, goal A, the share of the 24 sections carrying change markers that the judge chose,
  counted from the records so that a section judged part by part counts: `qwen3:4b` q4 20, `qwen3:4b`
  q8 22, `gemma4:e4b` 20, `qwen3.5:9b` 20; on the processor-only hosts `qwen3-4b` 21 and `qwen3-8b` 22.
  On goal B the q4 judge and `gemma4:e4b` chose no section of the blog post, which the whole-page
  digest summarized in 142 words; the q8 judge and `qwen3.5:9b` kept it.
- Claims: every sentence of 12 reports (judged and refined, three workers, both goals), 541 in all,
  was put to `gemma4:31b` with the paragraphs of the page that share its names. Supported: `gemma4:26b`
  86 % / 83 %, `gemma4:31b` 88 % / 84 %, `qwen3.8:27b` 85 % / 83 % (judged / refined), the rest mostly
  partly supported. Read by hand, the unsupported ones were true on the page, empty phrases or the
  engine's "holds nothing" line, except two: `gemma4:26b` wrote that private `_PyTime_*` functions
  were renamed where the page says removed with alternatives, and `qwen3.8:27b` wrote `wait()` for
  `wait_for()`.
- Goal wording: no entry or digest title repeated the goal, except the `FINAL` title of the refined
  digest on `gemma4:26b` and `gemma4:12b` once each.
- Length: the judged entries ran 100 to 230 words against about 200; the refined ones 225 to 300 on
  `gemma4:31b` and up to 590 on `qwen3.8:27b` against about 300.
- On the GPU server the q4 judge with a 64k window held 12.7 GB, so with `gemma4:26b` (28 GB) the
  models switched at the phase boundary of every run; `qwen3.8:27b` stayed resident beside it.
- A run command outside the repository takes the scenario, the server's address, the goal and the
  pages, checks the server holds the models, writes the configuration and delivers the Markdown and
  the PDF. Four runs on new sites, each completed: errors and timeouts of HTTP requests over three
  client libraries (judged, 104 s, still with the `qwen3.8:27b` worker), breaking changes over three release announcements (refined,
  304 s), restart policies of two container systems (whole page, 50 s), limits of two databases
  (judged, 71 s). The figures checked by hand matched their pages.
- `src/workflow_engine_providers/example_config.json` names the roles `judge` and `worker` with the
  chosen models.

## Decisions
1. **Judge: `qwen3:4b-instruct-2507` q8** for the judged and the refined digest: the most change
   sections found and no page dropped on goal B. Not taken: the q4 build, cheaper but blind to the
   requirements of the blog post; `qwen3.5:9b`, which chose more for B without finding more for A.
2. **Worker of the judged digest: `gemma4:31b`**: the highest share of supported claims and no wrong
   statement. `qwen3.8:27b` is the faster alternative, resident beside the judge.
3. **Worker of the refined digest: `gemma4:31b`**: it keeps the entry near its length. Not taken:
   `qwen3.8:27b`, whose rewrites doubled the entry; `gemma4:12b`, three times slower.
4. **Model of the whole-page digest: `gemma4:26b`**, the fastest at 2.4 min for four pages.
5. **Large-model runs go to the GPU server**; the processor-only hosts serve functional runs with
   small models, and nothing stays loaded on them while the GPU server is in use.

## Open questions
- Why the q4 judge rejects every section of the blog post for goal B while the q8 build of the same
  model keeps them.
- A claim check that reads the page by paragraphs misses a statement drawn from two places; the
  check of the next campaign could read the text the worker was given instead.
- The `FINAL` node of the refined digest still repeats the goal in a title on two models.

## Next steps
1. A documentation session: the measurement registry in `examples/README.md` and a "Measured" section
   in every walkthrough, the map of `docs/rules/documentation-rules.md` naming the registry.
2. Merge `feature/digest-judged-and-refined` into `development`.
3. The run from CI and the publication of roadmap step 19.

## References
- Branch: `feature/digest-judged-and-refined`
- Related: ADR 014, ADR 023, ADR 024; sessions `2026-11-28-investigation-4`, `2026-11-29-architecture-1`
- Changed: `src/workflow_engine_providers/example_config.json`
