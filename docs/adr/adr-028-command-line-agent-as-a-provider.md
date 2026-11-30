# ADR 028: A command-line agent run headless as a provider — one turn, no tools

## Status
Accepted

## Active branch
—

## Context

A model reached through a subscription has no key and no HTTP endpoint the engine may call. It
answers through a command-line coding agent run headless: one prompt in, one document out. An
adapter that starts that command lets such a model answer an `llm` node beside a local model and a
remote server, in one run (desk letter EX-46, 2026-11-23, a new consumer proposed: mailbox triage
with code, a local model and a subscription-backed model in one run; note
`2026-11-30-command-line-agent-as-a-provider`).

The command is an agent by default. It has tools, reads instruction files from the directory it
runs in, loads the operator's plugins and servers, and takes as many turns as it decides. A node
that held it as it comes would hold a loop the engine does not see, which is what ADR 014 rules out:
one request, one reply, and the graph decides what follows.

What the `claude` command does headless, read from its documentation and from its help in session
`2026-11-30-architecture-2` and observed in three calls there:

- `--print` with `--output-format json` prints one JSON document: the reply text in `result`, the
  token counts in `usage`, a cost, timings, the number of turns, and the models used as the keys of
  `modelUsage`.
- A failure inside the run exits with a non-zero code and still prints that document: `is_error` is
  true, the message is in `result`, and `api_error_status` carries the HTTP status of the API error
  that ended the run. Observed for an unknown model (404) and a rejected key (401); `subtype` was
  `success` in both, so it does not tell a failure from an answer.
- `--tools ""` removes the built-in tools; tools of configured servers need their own exclusion.
- `--safe-mode` switches the operator's customizations off — instruction files, hooks, plugins,
  servers, commands — and keeps the login. `--bare` does the same and does not read the login.
- `--json-schema` validates the reply and prompts the model again on a mismatch.
- A key in the environment variable `ANTHROPIC_API_KEY` is always used when present.
- No exit code is documented per failure, and the wording of an exhausted subscription limit is not
  documented in the part that was read.

Constraints:
- An adapter is a registered component of the adapter package, seated per provider name
  (ADR 005, ADR 014 §2).
- A failure is one of six classes, a value and never an exception (ADR 014 §5).
- A model step receives only what its subtask declares (`docs/architecture/purpose.md`).
- A record carries names and numbers, never the prompt or the reply (ADR 021 §1); what an adapter
  reports about a call is declared by it (ADR 027).

## Consumer

A human: the operator who runs a shipped example with a model reached through a subscription, in the
scenario `documentation-digest` (`examples/documentation-digest.md`). The operator names the adapter
in a provider block and changes nothing in the definition. The freeze-gate evidence is one run of
that scenario through the adapter against the command, on the owner's subscription.

## Decision

### 1. One adapter for one command

`claude_cli` is an adapter of `workflow_engine_providers` for the `claude` command. It is specific
to that command: the arguments that switch its tools off, the document it prints and the way it
fails are the command's own, and the adapter knows them.

### 2. One turn, no tools, enforced by the adapter

The adapter starts the command with a fixed argument list: print mode, the JSON output, no built-in
tool, no tool of a server, no server but none, the operator's customizations off, no saved session,
and nobody to answer a permission prompt. The list is not configurable. No option of a node or of a
provider block reaches the command line as an argument of its own, so no configuration switches a
tool on.

The boundary is checked as well as asked for: a reply whose document names more than one turn is a
failure of the call, `permanent`.

### 3. The model receives the prompt and nothing else

The prompt goes to the command on standard input. The system prompt of the command is always
replaced: by the `system` option of the node or of the provider block, else by one neutral sentence.
The command runs in an empty directory created for the call, so no file of a project is in its
reach and no instruction file is found.

### 4. The authority is the login of the command

The command uses the login of the operator who installed it; nothing about it is in the engine's
configuration. A key in the environment would be used in its place and billed, so the adapter
removes `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the environment of the process unless
the provider block names a credential in `api_key_env`, which is then the key the command is given.
The report of a call states which of the two answered, and never an account.

### 5. The reply is not constrained by the command

The adapter translates no constraint level (ADR 024 §2) and reports `none`. The command's own schema
validation prompts the model again on a mismatch: several calls inside one node, which is the loop
§2 excludes. A `format: json` reply is read from the text by the action, as it is for any server
that constrains nothing, and a reply the declaration refuses is routed by the graph.

### 6. Failures are read from the document, then from the process

| What happened | Class |
| --- | --- |
| The process did not end within the timeout and was killed | `timeout` |
| The document carries `api_error_status` | the class of that status, by the rule of the HTTP adapters: 429 `rate_limited`, 401 and 403 `permanent`, 413 or a refusal naming the context `context_overflow`, another 4xx `invalid_request`, a 5xx `transient` |
| The document reports an error with no status, and its message names a limit of the subscription | `rate_limited` |
| The document reports an error with no status, and its message names the length of the prompt | `context_overflow` |
| Any other error, a document that is not the command's, or no document | `permanent` |

An unrecognized failure is `permanent`, not `transient`: a retry against a subscription spends an
attempt and the limit with it. The markers grow by measurement, as the overflow markers of the
protocol adapter do.

A command that is not found is a configuration error of the provider, reported at the first call and
not routable.

### 7. A limit of the subscription is not retried by the adapter

A subscription is exhausted for hours, not for seconds. The adapter reports `rate_limited` and
retries nothing. A definition that routes the class back to the node with `attempts` spends them at
once; one that routes it to an `ask` node pauses the session until the operator resumes it.

### 8. Usage and the report of a call

`usage` carries the prompt tokens as the model read them — the input tokens with those written to
and read from the cache — and the output tokens. The model that answered is the one model the
document names; with none or several it is unknown.

The adapter declares and reports (ADR 027): from the reply, the reserved `duration_total_s`,
`time_to_first_token_s` and `context_length_max`, and its own `duration_api_s`, `cost_usd`,
`num_turns`, `stop_reason`, `service_tier`, `cache_creation_input_tokens` and
`cache_read_input_tokens`; from itself, the reserved `options` — the effort it asked for — and
`credential`, the login of the command or a key; by lookup, `command_version`, asked of the command
once per process.

### 9. The command line is replaceable for a test

The provider block may name the command to start. The tests start a scripted process in its place,
so the adapter is tested with no command installed and no subscription.

## Alternatives considered

### A. No ADR: the adapter stands on ADR 014 as written
The contract of an adapter does not change. Rejected: the boundary of §2 would be a sentence in a
note, and the next adapter for a command of this kind would decide it again.

### B. One adapter with a declared command line
Any command-line agent by configuration. Rejected: the adapter could not know which arguments switch
the tools of a command off, so the condition of §2 becomes a promise of the operator, and the
document and the failures of each command would be described in configuration.

### C. The command's schema validation as the constraint of ADR 024
A reply guaranteed to fit the declaration. Rejected in §5: the validation is a loop of calls the
record would show as one.

### D. Arguments passed through from the options
Every flag of the command available to an author. Rejected: a tool, a directory or a permission mode
would be one option away, and a refusal list would have to follow every release of the command.

### E. The command's default system prompt kept
Nothing to decide. Rejected: the node would send the instructions of a coding agent with every
subtask, against the purpose and at the cost of their tokens.

### F. An unrecognized failure as `transient`
The usual default for a server. Rejected in §6.

### G. A node that holds an agent
Not this decision. The note keeps its options; it is built when a scenario asks.

## Consequences

- Enables: a subscription-backed model answering an `llm` node with no change to a definition; a
  record that names the cost and the timings the command states; the first adapter whose metrics
  come from the reply.
- Costs: one adapter and its tests on a scripted process; a fixed argument list to keep in step with
  the command; markers of two failures that are read from text.
- Closes off: tools, files and servers in a call of this adapter; a constraint applied by the
  command.
- Leaves open: the wording and the status of an exhausted limit, not observed; other command-line
  agents; a node that holds an agent.

## Related ADRs
- Depends on: ADR 005 (component loading), ADR 014 (the adapter contract and the error classes),
  ADR 021 (the record of a call), ADR 024 (the constraint levels), ADR 027 (the report of a call).
- Touches: ADR 013 (a pause as the way to wait for a limit).
- Supersedes nothing.

## Implementation notes
- Implementation branch: `feature/adr_028-command-line-agent-provider`, merged into `development` on 2026-11-30.
- Built in session `2026-11-30-implementation-5` as `src/workflow_engine_providers/claude_cli.py`,
  with its tests on a scripted process (`tests/fixtures/scripted_command.py`); the tests never reach
  the command.
- The fixed argument list: `--print`, `--output-format json`, `--tools ""`,
  `--disallowedTools "mcp__*"`, `--strict-mcp-config`, `--safe-mode`, `--disable-slash-commands`,
  `--no-session-persistence`, `--permission-prompts none`; then `--system-prompt-file`, `--model`
  and, where one is named, `--effort`. The system prompt is passed as a file beside the empty
  directory, never as an argument.
- The model and the effort are the only values of a node that become arguments. Each is held to a
  name of letters, digits and `._:/[]-`; another value fails the call as `invalid_request` before
  the command starts.
- A credential the provider block names and the environment does not hold leaves the login: the
  keys are removed all the same, and the report states `command_login`.
- The shipped example configuration seats no `claude_cli` block: its test seats every block it
  holds, and the command is not installed where the tests run.
- Observed on version 2.1.329 of the command. An answered call of one sentence carried 755 prompt
  tokens written to the cache beside 2 input tokens: what the command adds around a prompt is in the
  prompt tokens of every call. The time to the first token was within 40 ms of the total in the
  calls observed: the document is printed whole.
- Freeze-gate evidence, session `2026-11-30-implementation-5`: the scenario `documentation-digest`
  run through the command line with the provider `local` seated on `claude_cli` and the model
  `sonnet`, on the owner's subscription, over two public pages. The run ended with exit code `0` and
  both deliverables in 23 seconds. Its three `llm` records each name one turn, the model that
  answered, `constraint_requested` `schema` beside `constraint_applied` `none`, the credential
  `command_login` and the version of the command; the replies of the `json` nodes were bound from
  the text at the first attempt.

## Change log
- 2026-11-30: Accepted on `development` at the merge, with the evidence of the Consumer section in the
  implementation notes.
- 2026-11-30: amended in session `2026-11-30-implementation-5` with what the build settled: the
  system prompt as a file, the model and the effort held to a name, a named credential that is not
  set, and the evidence of the freeze gate. Implementation notes rewritten to the delivered result.
- 2026-11-30: opened in session `2026-11-30-architecture-2` from the note
  `2026-11-30-command-line-agent-as-a-provider`, with the owner's decisions: an ADR of its own, one
  adapter for one command, no schema validation by the command, the key removed from the environment
  of the process, and the failure mapping of §6.
