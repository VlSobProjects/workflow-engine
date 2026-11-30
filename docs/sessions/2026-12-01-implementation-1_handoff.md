# Session 2026-12-01-implementation-1

## Type
implementation

## Goal
Build the shipped example that closes phase 2 (roadmap step 20): requests to a support desk, in which
a model names the ticket a request is about, code confirms it, a bounded loop gives the model more of
the correspondence, and a request the flow cannot decide is handed over.

## Completion criteria
- A definition `support-ticket-triage` ships in `examples/` with its walkthrough, its data generated
  and kept in the repository, and the generator beside the tests.
- Three paths are in it and tested on the `fake` adapter: code confirms the identifier a model named
  against the text it was shown and the list of known tickets; a model that asks for more, or whose
  claim is refused, is given the next earlier message until none is left; a request that stays
  undecided is in the handover section of the report with what was read and why it stopped.
- A failed model call hands the request over and does not fail the run; an unreadable list of known
  tickets ends the run before any model is called.
- The core gains only generic components, each tested on its own.
- The example runs on a local model and through `claude_cli`; the runs are in the measurements table.
- The tests pass and ruff is clean; `README.md`, the examples index and the scenarios registry
  describe the result.

## Scope boundaries
- The model is not told the bound of the loop; that comparison is a later measurement.
- No ADR unless the core needs more than a generic function or validator.
- The open notes are not triaged and the phase is not closed here.

## Status
`completed`

## Result
- `examples/support-ticket-triage.json` with its walkthrough and three templates: 38 nodes, one of
  them an `llm` node. Per request it queues the request and its earlier messages, reads one message
  more at a pass, asks the model for a decision and an identifier, routes on the decision by a
  guard, confirms an identifier by two checks in code, and hands over what stays undecided.
- The data: twelve generated requests, six of them with earlier messages, the list of known tickets
  and the planted outcomes, under `examples/data/support-requests/`, written by
  `tests/fixtures/support_requests.py`. A test holds the kept files to what the generator writes.
- Two generic components in the core: the function `read_lines_to_list` and the validator
  `is_output_in_text`, which finds a value in a text as a whole word.
- The tests run the definition through the command line on the `fake` adapter: the reference run,
  the failures of a model, and the run that cannot be analyzed.
- Measured once each on four models over the kept data: `sonnet` through `claude_cli` 12 of 12 as
  planted, `haiku` 10, `ministral-3:3b` through `ollama` 9, `qwen2.5:1.5b` 7. The rows are in the
  measurements of the examples and the reading of them in the walkthrough.
- `README.md`, the examples index, the scenarios registry and roadmap step 20 describe the result.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`; the counts
  are in the commit message of the branch.

## Decisions
Decided by the owner before the build:
1. The two missing components go into the core as generic ones, not into a module beside the
   example: neither knows what a ticket is.
2. The handover is a section of the report, a request at a time, and the run goes on; the run as a
   whole ends without analysis only when the list of known tickets cannot be used.

Made in the build:
3. **The bound of the loop is the data**: a queue of the request and its earlier messages, a
   message a pass. `max_visits` counts the entries of a node over a whole run and cannot bound a
   loop inside one item of many; the queue can.
4. **The prompt carries what the checks said after the previous reading.** The first live run had
   no such line, and `sonnet` ended the request with a mistyped identifier as `unclear`: it was
   shown a second identifier and not told the first had been refused. With the line it ended as
   planted. This is the refusal fed back, not the bound: the model is still not told how many
   messages are left.
5. **The prompt names no real ticket.** The first prompt gave an identifier as the example of the
   form, and it was a known ticket of the data; the smallest model answered with it three times.
   The form is now described in words.
6. **An unreadable reply is treated as a refused claim**, a provider failure as a handover. A retry
   bounded by `max_attempts` fails the run when it is exhausted, and one request must not end the
   run.
7. **One file per request and a folder of earlier messages under its name**, not a folder per
   request: `file_name` takes a file, and the name of the request is what the report prints.
8. **Nothing was taken from the consumer project's code.** Its checks stand on its store and its
   versioned rules; the example takes the pattern — a model names, code confirms — and nothing else.

## Open questions
- A `none` is not checked by code. Two models called requests new that refer to a case, and the
  flow believed them. A check would have to read an earlier message before a `none` is accepted, or
  count the known tickets in the correspondence.
- Two real identifiers in one correspondence: both checks hold for either. The request about two
  tickets was wrongly confirmed by both local models.
- Whether the model should be told how many messages are left: not measured. It needs the count in
  the template text, which the engine does not give a node today.
- Every bookkeeping node carries its own failure transition: 31 of the 38 nodes name the same
  `triage_step_failed`. A default failure route of a workflow is the open decision the load-test
  scenario already names.
- Each model was run once; nothing here says how a second run of the same model differs.
- The two runs made before the prompt was changed are kept beside the others outside the
  repository and are not in the measurements table.

## Next steps
1. Merge `feature/support-ticket-triage` into `development`.
2. Roadmap step 21: the triage of the open architecture notes.
3. Roadmap step 22: close the phase.

## References
- Branch: `feature/support-ticket-triage`
- Roadmap step 20; session `2026-11-30-architecture-3`; scenario `support-ticket-triage`
- Added: `examples/support-ticket-triage.json`, `examples/support-ticket-triage.md`, the templates
  `examples/support-ticket-triage.tmpl`, `examples/support-ticket-triage-handover.tmpl` and
  `examples/support-ticket-triage-stopped.tmpl`, `examples/data/support-requests/`,
  `tests/fixtures/support_requests.py`, `tests/test_support_ticket_triage.py`,
  `tests/test_confirmation_components.py`
- Changed: `src/workflow_engine/actions/modify_param_functions.py`,
  `src/workflow_engine/validators/output_function_validators.py`, `README.md`, `examples/README.md`,
  `docs/architecture/scenarios/README.md`, `docs/architecture/roadmap.md`
