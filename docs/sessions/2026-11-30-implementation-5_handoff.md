# Session 2026-11-30-implementation-5

## Type
implementation

## Goal
Implement ADR 028: the `claude_cli` adapter, which starts the `claude` command headless for one turn
with no tools, tested on a scripted process, and the run of a shipped example through it.

## Completion criteria
- `claude_cli` is an adapter of the adapter package: a fixed argument list no option reaches, the
  prompt on standard input, the system prompt replaced, an empty directory, the keys of the
  environment removed unless the block names one.
- A failure of the command is one of the six classes, read from the document it prints; a command
  that is not found is a configuration error; more than one turn fails the call.
- The adapter reports the usage and the facts the command states, and only facts it declares.
- The tests start a scripted process and never the command.
- The scenario `documentation-digest` runs through the adapter on the owner's subscription.
- The tests pass and ruff is clean; `README.md`, the overview and the walkthrough describe the result.

## Scope boundaries
- No other command-line agent.
- No node that holds an agent.
- An exhausted limit of the subscription is not produced.

## Status
`completed`

## Result
- `src/workflow_engine_providers/claude_cli.py`: the adapter, registered by the package. It builds
  the command line from a fixed list, writes the prompt to standard input and the system prompt to a
  file beside an empty working directory, removes the two key variables from the environment of the
  process, and reads the one document the command prints into a reply or a classified failure.
- The usage counts the prompt tokens with those written to and read from the cache. The report of a
  call carries the timings, the cost, the turns, the stop reason, the service tier and the cache
  counts from the reply, the largest context of the model, the effort asked for, the credential that
  answered and the version of the command.
- `tests/test_adr028_claude_cli.py` with `tests/fixtures/scripted_command.py`: a process that writes
  down the arguments, the standard input, the directory and the environment it was started with and
  prints what a test scripted, in the shape the command was observed to print.
- `README.md` (Configuring a provider, What a call leaves behind), the overview and the walkthrough
  of the documentation digest describe the adapter; ADR 028 carries the delivered details.
- The scenario `documentation-digest` was run through the command line on the owner's subscription
  with the model `sonnet` over two public pages: exit code `0`, both deliverables, three `llm` calls
  of one turn each. The run is kept in the live-runs folder outside the repository.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`; the counts
  are in the commit message of the branch.

## Decisions
1. **The system prompt is passed as a file, never as an argument.** A text of the author's would
   otherwise cross the quoting of a command line; the file sits beside the empty directory, so the
   directory the command runs in holds nothing.
2. **The model and the effort are held to a name.** They are the only values of a node that become
   arguments; a value that reads as a flag fails the call as `invalid_request` before the command
   starts.
3. **A named credential that is not set leaves the login.** The keys of the environment are removed
   all the same, and the report says `command_login`: the operator sees which authority answered.
4. **The shipped example configuration seats no block of this adapter.** Its test seats every block,
   and the command is not installed where the tests run; `README.md` and the walkthrough show the
   block.
5. **The version of the command is a looked-up fact**, asked once per process after an answered
   call; a version the command does not state leaves the fact absent.

## Open questions
- The wording, the status and the exit code of an exhausted limit of the subscription: the markers
  that read it as `rate_limited` are unmeasured.
- The shipped digests route `rate_limited` back to the node under `max_attempts`, which a limit of
  hours exhausts at once. Whether they should route it to a pause is a question of the examples, not
  of the adapter.
- What the command adds around a prompt is in the prompt tokens of every call: 755 tokens beside a
  prompt of one sentence in the call observed. The reply does not say what they are.
- On a machine where the command resolves to a shell script and not a program, the quoting of the
  empty tool list is untested.

## Next steps
1. Merge `feature/adr_028-command-line-agent-provider` and accept ADR 028 on `development`.
2. A desk letter to the project that proposed the mailbox triage: the adapter exists, and what it
   refuses.
3. Step 8 of the plan of session `2026-11-29-documentation-3`: the orchestration notes and the
   mailbox triage scenario.

## References
- Branch: `feature/adr_028-command-line-agent-provider`
- ADR 028; scenario `documentation-digest`; note `2026-11-30-command-line-agent-as-a-provider`; desk
  letter EX-46 (2026-11-23, a new consumer proposed: mailbox triage into a task database with code,
  a local model and a subscription-backed model in one run)
- Added: `src/workflow_engine_providers/claude_cli.py`, `tests/test_adr028_claude_cli.py`,
  `tests/fixtures/scripted_command.py`
- Changed: the adapter package, `tests/test_adr014_adapter_package.py`, `README.md`,
  `docs/architecture/overview.md`, `examples/documentation-digest.md`,
  `docs/architecture/scenarios/README.md`, `docs/adr/adr-028-command-line-agent-as-a-provider.md`
