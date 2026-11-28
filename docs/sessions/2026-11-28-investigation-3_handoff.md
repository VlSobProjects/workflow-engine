# Session 2026-11-28-investigation-3

## Type
investigation

## Goal
Run `reorganize-folder` live on a model server as the remaining freeze-gate evidence of ADR 024, with
its string answers typed so the server constrains them.

## Completion criteria
- `file_category`, `category_reason` and `plan_text` are declared `"type": "str"`, and the suite
  passes.
- `reorganize-folder` runs live over a real folder, and the record of every constrained call is read
  for its requested and applied level.
- The findings are recorded, each with its answer or its next step.

## Scope boundaries
- No change to the engine code.
- The template's structure is not changed: a finding about it becomes a next step.
- The run's configuration, session and results stay outside the repository.

## Status
`completed`

## Result
- The three string answers are typed `str`; `uv run ruff check .` clean, `uv run pytest` 1031
  passed.
- The run went to a remote model server over the OpenAI-compatible protocol, on a folder of 397
  files (6.4 GB, mostly archives, images, executables and documents), with `qwen3-4b-instruct-2507`
  for `CLASSIFY`:
  - `CLASSIFY`: 397 of 397 calls answered at the first attempt, every one recorded as requested
    `schema` and applied `schema`, about 0.6 s a call.
  - `DECIDE` on the same 4B model: three attempts each hit the 600 s call timeout. A streamed call
    of the same request showed its first token after 351 s: the prefill of a prompt of about 30k
    tokens, not a loop.
  - `DECIDE` on `gemma4-26b-a4b` (a trial variant of the definition outside the repository): three
    empty replies. The model reasons by default; reasoning took the whole 64k window, 45k of prompt
    and 20.6k of thinking, and left no content.
  - The same `DECIDE` request sent alone with reasoning off and the same schema: 287 s, 44.9k prompt
    tokens and 11.6k of output, which fits the 64k window, the reply valid JSON of the declared
    shape. Its numbers are wrong: `counts_by_category` sums to 258 against 397 classified files and
    `moves` names 360 of them; the keys guard passes, because the keys are right.
- Findings with no change in this session:
  - Every call by the server's name waited 21 s: the name resolves to IPv6 first, the port is closed
    there, and the adapter's `urllib` waits the connect timeout before falling back to IPv4, where
    curl does not. The run used the IPv4 address.
  - At the engine's default hard cap of 1000 visited nodes the template plans at most about 140
    files (about 7 nodes a file); the run was resumed with a raised cap.
  - The model server truncates an overlong prompt silently and never refuses it, so
    `context_overflow` cannot arrive from it.

## Decisions
1. **ADR 024's live evidence is complete**: every constrained call of both templates applied the
   schema, and a reply of 11.6k tokens with two dictionaries kept the declared shape. The wrong
   numbers of `DECIDE` are the model's and the template's, not the constraint's. Not taken: waiting
   for a correct plan before the freeze (the freeze gate asks that the consumer can act on the
   delivered surface, not that a model computes counts).
2. **Reasoning is switched off through the node's options** (`"reasoning_effort": "none"`), which the
   adapter forwards unread; the parameter `think` is not honoured on the OpenAI-compatible endpoint.
   Not taken: a larger window, which was never the cause.

## Open questions
- Whether the adapter should connect with both address families at once, as curl does, rather than
  wait an unreachable IPv6 out.

## Next steps
1. `reorganize-folder` split: `moves` and `counts_by_category` derived in code from the
   classification, the model writing only the plan over a short summary of counts and duplicate
   groups.
2. The walkthrough of `reorganize-folder` states the folder size the default node cap allows.
3. A note on the adapter's connection to a host with a closed IPv6 port.
4. A note on a native adapter for the model server's chat endpoint: a window, a schema and reasoning
   per call, and an overflow it can report.

## References
- Branch: `fix/reorganize-typed-answers`
- Changed: `examples/reorganize-folder.json`
- Related: ADR 010, ADR 014, ADR 024; session `2026-11-28-investigation-2`
