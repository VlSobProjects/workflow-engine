# Session 2026-11-28-investigation-2

## Type
investigation

## Goal
Bring ADR 024 into this branch and measure it live: both digest definitions on `ministral-3-3b` and
`qwen3-4b-2507`, no hint in the prompts.

## Completion criteria
- `development` is merged into this branch, the digest's answer declarations are typed `str`, and
  `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.
- Both digest definitions run live on both models over the pages of session
  `2026-11-28-investigation-1`, each run kept in the runs folder, and the record of every constrained
  call is read for its requested and applied level.
- The findings are recorded, each with its answer or its next step.

## Scope boundaries
- No change to the engine code unless a run shows a defect and the change is recorded here.
- The runs' configurations, sessions and results stay outside the repository.
- `reorganize-folder` and the remote run are not part of this session.

## Status
`completed`; the scope grew by the owner's request into a window matrix, a mixed-model variant and
two fixes of the digest's definitions that the runs called for.

## Result
- `development` merged into this branch with ADR 024; the digest's answer declarations typed `str`;
  ruff clean and `uv run pytest` 1214 passed.
- Every run below completed with every constrained call recorded as requested `schema`, applied
  `schema`, every `Source:` line exact and the missing page keeping its entry. No call failed on
  invalid JSON on either model: `SUMMARIZE_PARTS` on RFC 8259, which `ministral-3-3b` failed four
  times out of four in session `2026-11-28-investigation-1`, answered at the first attempt.
- `documentation-digest`, 8k: `ministral-3-3b` 367 s, `qwen3-4b-2507` 294 s, no retry.
- `documentation-digest-headings-first` (with RFC 9110), no retry unless named:

  | Model | Window | Seconds | Part calls |
  | --- | --- | --- | --- |
  | `ministral-3-3b` | 8k | 1789 | 51 |
  | `ministral-3-3b` | 16k | 868 | 16 |
  | `qwen3-4b-2507` | 8k | 1020 | 26 |
  | `qwen3-4b-2507` | 16k | 849 | 16 |
  | parts on `ministral-3-3b`, the rest on `qwen3-4b-2507`, through `lmstudio` | 16k | 941 | 16 |
  | `qwen3-4b-2507` on a second, CPU-only host | 8k | 3230 | 26, one call timeout passed on retry |
  | `qwen3-4b-2507` on a second, CPU-only host | 16k | 3743 | 29 |

  The part counts differ between runs of one window because the plan chooses the sections.
- Findings and their answers:
  - The merge of the parts wrote a JSON-shaped summary inside the string on every model and window —
    pseudo-JSON on `ministral-3-3b`, a list or quotes on `qwen3-4b-2507`: the parts reached the
    prompt as a JSON list. Answered by collecting them as plain paragraphs; measured on both models.
  - `qwen3-4b-2507` still wrapped the merged summary in escaped quotes: the prompts asked for "one
    JSON string". Answered by asking for plain prose; measured.
  - `ministral-3-3b` lets the topic leak into a summary ("Python users note HTTP libraries" on RFC
    9110): a content limit of the model, not of the definition.
  - 16k halves the time of the heavy definition against 8k on the main host for both models; on the
    CPU-only host the larger window is slower.
  - The mixed variant did not pay on this page set: at 16k there are few parts, the small model is
    not faster per part, and each swap costs a load.

## Decisions
1. **The part summaries reach the merge as plain paragraphs**, appended to a string by
   `render_template_to_param` as the entries are. Not taken: a guard refusing a JSON-shaped summary
   (a retry of a model shown JSON, answering in kind).
2. **The prompts ask for plain prose rather than a JSON string**: the schema of ADR 024 already makes
   each member a string. Not taken: keeping the wording and stripping quotes in a function (a repair
   of what the model wrote, which ADR 014 §1 refuses).
3. **The window matrix stops at 16k on the local hosts**; larger windows and larger models go to the
   remote server. The 32k run started before the stop and was ended by hand.
4. **The shipped digest keeps one model per provider**; the mixed variant stays a trial definition in
   the runs folder.

## Open questions
- Whether the shipped digest should name a window it expects, now that 16k measured twice as fast.

## Next steps
1. `reorganize-folder` run on a local model: the rest of the freeze-gate evidence of ADR 024.
2. The remote run, with larger windows and models, starting from these definitions.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Changed: `examples/documentation-digest.json`, `examples/documentation-digest-headings-first.json`,
  `examples/documentation-digest.md`
- Related: ADR 014, ADR 016, ADR 023, ADR 024; sessions `2026-11-28-investigation-1`,
  `2026-11-28-implementation-7`
