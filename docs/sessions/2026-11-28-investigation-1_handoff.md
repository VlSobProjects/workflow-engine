# Session 2026-11-28-investigation-1

## Type
investigation

## Goal
Measure the decisions of `2026-11-28-architecture-1`, as implemented in sessions
`2026-11-28-implementation-3` to `-6`, in a live run on a local model server, and settle what the
remote run starts from.

## Completion criteria
- Both digest definitions run live on `ministral-3-3b` and `qwen3-4b-2507`, both loaded with an 8k
  window, and the link keeping and the calls saved by the sections are measured.
- The findings of the run are recorded, each with its answer or its next step.
- Whether the invalid JSON answer of a small model is answered by configuration alone — node
  options, prompts, adapter settings — is tested on one page and recorded, or recorded as a limit of
  this task.

## Scope boundaries
- No change to the engine code unless the run shows a defect or a clear improvement and the owner
  approves it.
- The run's configurations, sessions and results stay outside the repository.

## Status
`completed`; the repeat of the live run moved to the next steps, after the decision on structured
output (decision 6).

## Result
- The implementation chain committed four tasks, each verified by ruff, the format check and the
  test suite before its commit; an independent review of tasks 1 to 3 found one should-fix each,
  all applied: the limit of inline `template_text` (below), a page omitting both `</head>` and the
  `body` tags losing its text, and the copyright notice of Noto Sans Math in `OFL.txt`.
- Live run over RFC 8259, RFC 9457, the Python 3.13.0 release page and a missing RFC; the
  headings-first variant adds RFC 9110:
  - `qwen3-4b-2507`: both definitions completed with a PDF, in about 5 and 16 minutes. Every
    `Source:` line matches its address exactly and the skipped page keeps its entry. RFC 9110 took
    26 part calls, against 76 in the rehearsal of `2026-11-28-implementation-1`, the plan choosing 8
    of about 30 sections, sensibly.
  - `ministral-3-3b`: both definitions failed at `SUMMARIZE_PARTS` on RFC 8259 under
    `max_attempts_exceeded`.
- Findings:
  - The JSON answer introduced by decision 1 of `2026-11-28-architecture-1` breaks the small model:
    `ministral-3-3b` answered the merge of the parts four times as an object holding a bare string
    (`"page_summary": { "..." }`), not valid JSON. Every repeat sends the same prompt, so a
    systematic error repeats. Under `format: text` this point of failure did not exist.
  - The RFC pages of rfc-editor.org in the legacy format mark their headings as `span` elements
    with a class, not as `h2`: the outline holds only section `0` and the page is read whole. A
    consequence of the rule of tag names only, not a defect; the headings-first variant buys nothing
    on such pages.
  - The outline lists the `h1` title lines of a page as sections: the implemented rule, a heading of
    the cut level or higher starting a section.
  - `qwen3-4b-2507` wrapped one summary in literal quotes.
  - The engine resolves every function argument as a whole-value reference before the function
    runs, so an inline `template_text` that is nothing but a `param.`, `output.` or `artifact.`
    reference is resolved to that value, and one that starts with such a prefix fails the run. The
    limit is documented in the help of `render_template_to_param`.
  - The completed runs still carried `error_code` in their result: the fix of
    `2026-11-28-implementation-6` is on its own branch, not yet on this one.
- `fix/run-result-error-code` was merged into `development`, its session registered, and
  `development` merged into this branch; the test suite and ruff pass after the merge.
- The runs of this session were moved to the runs folder of decision 2, with a run script and an
  index of every run.
- The invalid JSON answer, tested on RFC 8259 with `ministral-3-3b`, which fails there every time:
  - `temperature` 0 in the node's options: failed the same way.
  - an example answer in the prompt: passed three times, once after a repeat; withdrawn, because the
    example was written on the page under test, so a copied example cannot be told from a right
    answer, and an example's values leak silently into the answer of a page that lacks them.
  - a JSON schema of the declared members in the node's `response_format`: passed three times out of
    three, each at the first attempt.

## Decisions
1. **The fix branch reaches this branch through `development`**: `fix/run-result-error-code` is
   merged into `development`, and `development` into this branch, as the git workflow merges a task
   branch. Not taken: merging the fix into this branch directly (ties a core fix to the merge of
   ADR 023), a cherry-pick (the same change twice in the history).
2. **The runs live in a folder of their own outside the repository**, one folder per run with its
   configuration, inputs, result, session and notes, and an index of all runs, so no run is lost to a
   scratch directory. Not taken: an ignored folder inside the repository (removed by a clean or a
   fresh clone, and the remote server and CI live outside the repository anyway).
3. **The invalid JSON answer is tested on one page by configuration first**, RFC 8259 on
   `ministral-3-3b`, where it fails every time. In order: a JSON schema in the `response_format` of
   the node's options, which the `openai_compatible` adapter forwards to the request body and a
   server with structured output enforces while generating; an example answer in the prompt;
   `temperature` 0. Splitting the title into a call of its own is weighed only if these fail, for the
   call it adds per page. A retry that tells the model why its answer was refused is an engine
   change near ADR 014, captured as a note only if configuration does not answer.
4. **The limit of inline `template_text` is accepted as documented**: the shipped templates are files,
   and no scenario needs a literal reference-shaped inline template. Recorded in the note
   `2026-11-28-artifact-content-in-template-text`, the same circle of ADR 016.
5. **The remote run picks pages with real heading tags** for the headings-first variant.
6. **The answer declaration of an `llm` node becomes the server's structured output, before the
   remote run**: the action hands the declaration to the adapter, which translates it into the
   structured output of its protocol, so the definitions stay neutral to the adapter and gain the
   reliability the schema measured. Captured in the note
   `2026-11-28-answer-declaration-as-structured-output`, to be decided in an architecture session.
   Not taken: the schema in the nodes of the shipped definitions (binds them to the OpenAI-compatible
   protocol), an example answer in the prompt (a silent leak of the example past every guard), a
   placeholder example with a guard refusing its echo (a workaround a small model may echo every
   time, unmeasured), the shipped definitions unchanged with the limit recorded (the remote run would
   start from a process known to fail on a small model).

## Open questions
- Those of the note `2026-11-28-answer-declaration-as-structured-output`.

## Next steps
1. An architecture session on the note `2026-11-28-answer-declaration-as-structured-output`: a Draft
   ADR beside ADR 014, the server without structured output, the mapping of codecs to JSON Schema.
2. Its implementation session.
3. The live run repeated on both models, no hint in the prompts, in the runs folder.
4. The remote run, starting from the settled process.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `docs/architecture/notes/2026-11-28-answer-declaration-as-structured-output.md`
- Related: ADR 013, ADR 014, ADR 016, ADR 023; sessions `2026-11-28-architecture-1`,
  `2026-11-28-implementation-3` to `2026-11-28-implementation-6`
