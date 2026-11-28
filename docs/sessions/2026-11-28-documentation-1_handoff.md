# Session 2026-11-28-documentation-1

## Type
documentation

## Goal
Bring the documentation of ADR 023 to the delivered result, merge its branch into `development` and
freeze it.

## Completion criteria
- `docs/architecture/overview.md` describes the content package as delivered.
- `README.md` tells an operator how to load the package and its PDF extra, and lists the digest.
- ADR 023's Context, Decision and Consequences describe the delivered result.
- The branch passes `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`, is
  merged into `development`, the digest is registered as a scenario listing ADR 023 and ADR 024, and
  ADR 023 is Accepted in the registry.

## Scope boundaries
- No change to the code of the package.
- ADR 024 is not frozen here: its freeze follows on `development`.
- The remote runs use trial copies of the definitions outside the repository; the shipped ones are
  unchanged by them.

## Status
`completed`

## Result
- The overview gained a section on the content components: the package and its loading, each
  component with its defaults and codes, the PDF submodule and its extra, the shipped fonts, the
  opt-in overwrite.
- `README.md` lists both add-on packages in the layout, the digest among the templates, and how to
  name the package and its PDF submodule, how the extra is installed, and the operator's
  responsibility for what is fetched.
- ADR 023 §1 names the package as delivered, §2 names reportlab, ADR 024 joined its related
  decisions; the change log records the session.
- The freeze gate: the branch is merged into `development`; the tests pass; the text, the overview
  and `README.md` describe the delivered result; the consumer acted from the delivered surface in the
  live runs of sessions `2026-11-28-investigation-1` and `2026-11-28-investigation-2`, the digest
  delivered as a PDF on two models; no POC code was written.
- At the owner's request both digest definitions ran once more on the remote model server before the
  merge, over the same pages, on `qwen3-4b-instruct-2507` and on `gemma4-26b-a4b` with its reasoning
  switched off through the nodes' options: four runs completed in 30 to 66 s, every constrained call
  recorded as requested and applied `schema`, no retry, every `Source:` line exact, the RFC 9110
  summary plain prose. With a 64k window no page reached the part loop, and the largest prompt, 27.6k
  tokens, stayed far from the window, so the server's silent truncation of an overlong prompt did not
  arise.

## Decisions
1. **The package is documented in `README.md` beside the templates**, where an operator choosing the
   digest meets it, not in a section of its own. Not taken: a separate operator section (the package
   has one use the operator sees today, the digest).

## Open questions
- None.

## Next steps
1. ADR 024 frozen on `development`, its link added to ADR 014.
2. The split of `reorganize-folder` (session `2026-11-28-investigation-3`).
3. The remote run of the digest.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Changed: `README.md`, `docs/architecture/overview.md`, ADR 023
- Related: ADR 023, ADR 024
