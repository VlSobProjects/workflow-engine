# Session 2026-11-28-implementation-3

## Type
implementation

## Goal
Add the core output function `render_template_to_param` of decision 1 of
`2026-11-28-architecture-1` and rebuild both documentation-digest definitions on it, so the engine,
not the editor model, writes every entry of the digest and its source line.

## Completion criteria
- `render_template_to_param` is registered in the core with its help: `param_name`, exactly one of
  `template_path` and `template_text`, `mode` `set` or `append`, `separator`; append never creates the
  parameter; the template codes of `render_template_to_artifact` plus one for a source given not
  exactly once; the rendered text as output text.
- A test covers every rule of the function.
- Both digest definitions answer `page_title` and `page_summary` in `format: json`, append one entry
  per page from a template file beside the examples, let the editor write only the title and the
  opening paragraph, and assemble the Markdown with `render_template_to_artifact`.
- `tests/test_adr023_digest_example.py`, the walkthrough, `examples/README.md`,
  `docs/architecture/overview.md` and the ADR 023 implementation notes describe what was built.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- Decisions 2 to 6 of `2026-11-28-architecture-1` are not touched: the headings-first variant keeps
  `pre` in its tag list and its `IRRELEVANT` plan.
- No change to ADR 020, which is accepted; the function enters the core under its admission rule.
- No live run against a model.

## Status
`completed`

## Result
- `render_template_to_param` lives in `create_artifact_functions.py` beside
  `render_template_to_artifact`. The file read and the ADR 016 rendering of that function moved into
  two private helpers both functions call, so the template file is resolved, read and rendered by
  one code path under the same codes.
- `set` writes the rendered text over any value; `append` adds it to an existing string, the
  separator first only when that string is not empty, and answers `param_not_found` or
  `param_type_mismatch` otherwise. Both write a `SET` with overwrite allowed, computed from the value
  read through the state view.
- Both definitions start `digest_entries` with `render_template_to_param` and an empty inline
  template, append each entry from `documentation-digest-entry.tmpl` after an empty line, and write
  `digest_md` from `documentation-digest.tmpl`. A skipped page, and in the variant an off-topic one,
  enters under its address as heading with a fixed line in place of the summary (`SKIP_TITLE`). The
  list `sections`, the `COLLECT` node and the editor's whole-document reply are gone.
- Twenty unit tests cover the function, and three engine-level tests run it from a definition: an
  inline template that is a whole `param.` reference is resolved before rendering, one that starts
  with an unresolved reference fails the run, and a list replaced by a string survives a reload. The
  digest tests assert the assembled Markdown exactly, the entries the editor receives, and a source
  line the editor's answer cannot change.
- Review: inline `template_text` and `separator` pass the engine's whole-value resolution like every
  function parameter, so the help now states that a whole value starting `param.`, `output.` or
  `artifact.` is a reference and literal text of that shape belongs in a template file.
- Ruff, the format check and the test suite pass (1017 tests).

## Decisions
1. **The function lives in `create_artifact_functions.py`**, where the template-file loader and the
   ADR 016 rendering already were; they were extracted into shared helpers rather than duplicated.
2. **`set` overwrites whatever the parameter holds**, as `read_text_file` and `split_text_to_deque`
   do: the decision names no overwrite option, and a node that renders lives inside a loop.
3. **The code for a source given not exactly once is `template_source_invalid`**; an empty
   `template_text` counts as given, which is how the definitions start the empty string.
4. **A `mode` other than `set` or `append` fails the run** as a `FunctionRuntimeError`, the
   convention for a misconfigured argument (as the fetch treats a bound that is not positive), not
   a routable code: the decision's closed set of codes names none for it.
5. **The editor answers in `format: json` too** (`digest_title`, `digest_intro`), so the level-one
   heading is placed by the template, as the entry headings are, rather than parsed out of prose.
6. **A skipped or off-topic page is headed by its address** and carries "This page could not be
   read." or "This page was left out as not relevant to the topic.", since no model read it; the
   markers are reader text now, because they are printed as they stand.

## Open questions
None.

## Next steps
1. Implementation on this branch: the implied body in `html_text_to_artifact`, and the two section
   functions with the headings-first variant rebuilt on them and without `pre` (decisions 2 and 5).
2. Implementation on this branch: the fallback and monospaced fonts, the missing glyphs in the
   record, the thematic break and inline code (decision 3).
3. A `fix/` branch from `development`: the `run` result carries the error fields only for a failed
   workflow (decision 6).
4. The main live run on the remote server, both definitions, the link keeping measured.
5. `README.md` describes the content package and the new core function before the branch merges.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `examples/documentation-digest-entry.tmpl`, `examples/documentation-digest.tmpl`
- Changed: `src/workflow_engine/actions/create_artifact_functions.py`,
  `examples/documentation-digest.json`, `examples/documentation-digest-headings-first.json`,
  `examples/documentation-digest.md`, `examples/README.md`, `docs/architecture/overview.md`,
  `docs/adr/adr-023-shipped-content-components.md`, `tests/test_adr020_output_functions.py`,
  `tests/test_adr023_digest_example.py`
- Related: ADR 016, ADR 020, ADR 023; session `2026-11-28-architecture-1`
