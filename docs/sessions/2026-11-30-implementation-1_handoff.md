# Session 2026-11-30-implementation-1

## Type
implementation

## Goal
Implement ADR 025: the engine publishes the resolved definition of a process in a versioned form,
with the hash that identifies the process, by a command and in the result of a run.

## Completion criteria
- `show-definition --workflow-file` prints the resolved definition and starts no session;
  `show-definition --session-id` prints it for the process a session runs.
- A node reports its effective parameters from the built action, its expanded transitions with a
  guard in parts, and the files it names with the hash of their content.
- The hash is the same for two spellings of one process and changes with a parameter, a node-level
  setting and an edited file.
- `run` and `resume` report the hash resolved by the call and the hash the session started under; a
  resume under another resolution continues and journals both.
- A definition that does not build is a command error with the configuration errors.
- The tests pass and ruff is clean; `README.md`, the overview and the scenario `model-call-reading`
  describe the result.

## Scope boundaries
- ADR 026 and ADR 027 are not touched.
- No shipped definition changes.
- The run report of ADR 022 keeps its own rendering of a built node.
- The freeze of ADR 025 is not taken: it waits for the reading of the scenario and for the merge.

## Status
`completed`

## Result
- `resolved_definition.py` builds the form from the definition as written and the built nodes:
  `process` with the nodes, their effective parameters and transitions and the files, `hash` over the
  canonical JSON of `process`, and `components` with the distribution of each.
- The action contract gained `effective_parameters()` and `function_executors()`, implemented by the
  six core actions; a guard gained `describe()`; a registered function reports its effective
  arguments and the arguments marked `DefinitionFile()`, which the two template functions of ADR 020
  carry.
- `show-definition` added as an info command; `run` and `resume` carry `data.definition`; the session
  record keeps `definition_hash` and `definition_form_version`; the journal gained
  `definition_resolution_changed`.
- `README.md`, the overview and the scenario `model-call-reading` describe the command, the form and
  the member of the run result. ADR 025 amended in place with §6 and the delivered details.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`: the counts
  are in the commit message of the branch.

## Decisions
1. **The files a definition names enter the hash**, the owner's decision of 2026-11-30 (ADR 025 §6).
   The hash is taken over the text of a file as a function reads it, so a checkout with other line
   ends is not another process.
2. **Two methods on the action contract instead of one.** The functions an action runs are named
   once, in `function_executors()`, and the builder derives their arguments, files and components
   from it; an action does not repeat them in `effective_parameters()`.
3. **A provider adapter is not a component of the form.** A node names a provider; which adapter
   answers is the configuration's.
4. **A module of a distribution installed in place is matched by the source directory the installer
   recorded.** The package index does not list such a distribution's packages, and without the match
   every component of a development installation would have no distribution.
5. **Hashes of two form versions are reported and not compared**, so a later change of the form does
   not journal a changed resolution for every session started before it.
6. **The status of ADR 025 in the registry stays to be moved on `development`**: the status and the
   registry row are edited there, and that commit needs its message confirmed (general rule 12).

## Open questions
- The revision of a distribution installed from a version control address was not observed: the
  engine's own environment is installed in place. A consumer that pins the engine by a commit is
  where it shows.
- The freeze-gate evidence of ADR 025 — the reading of `model-call-reading` walked with the command —
  is not produced yet.
- A session of an engine older than this change that is resumed by a newer one loads; a session
  written by this engine that journaled `definition_resolution_changed` does not load in an older
  engine, which does not know the event code.

## Next steps
1. On `development`: the status of ADR 025 moved to Implementing with its active branch in the
   registry row.
2. Merge `feature/adr_025-resolved-definition`, then the answer letter to `llm-test-bench` as a draft
   on the desk, naming the commit.
3. The reading of the scenario with `show-definition`, then the freeze of ADR 025.
4. ADR 026 to Implementing, then ADR 027, as session `2026-11-30-architecture-1` planned.

## References
- Branch: `feature/adr_025-resolved-definition`
- ADR 025; scenario `model-call-reading`; desk letter EX-51 (2026-11-27, the engine reports the
  resolved definition of the process it runs)
- Added: `src/workflow_engine/resolved_definition.py`, `tests/test_adr025_resolved_definition.py`
- Changed: the actions, the guards, the function registry, the session record, the engine, the
  command line, `README.md`, `docs/architecture/overview.md`,
  `docs/architecture/scenarios/model-call-reading.md`, `docs/adr/adr-025-resolved-definition.md`
