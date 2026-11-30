# Session 2026-11-30-investigation-1

## Type
investigation

## Goal
Measure the shipped refined documentation digest through the `claude_cli` adapter on a
subscription, beside the base digest already run, and write both measurements where a reader of the
examples finds them.

## Completion criteria
- `documentation-digest-refined` is run once through the command line with both roles seated on
  `claude_cli`, the model `sonnet`, over the pages and the goal of the base run.
- The records of the run are read: the calls per node, the turns, the tokens, the times.
- Both runs have a row in "Live measurements" of `examples/README.md` and a section in the
  walkthrough of the digest; `README.md` names what the measurement showed about a call.

## Scope boundaries
- No code and no change to a definition.
- The claims of the digests are not checked against their pages.
- ADR 028 is accepted and is not edited.

## Status
`completed`

## Result
- `documentation-digest-refined` ran through the command line with `judge` and `worker` seated on
  `claude_cli` and the model `sonnet`, over two public pages and one goal, the restart policies of
  two container systems: exit code `0` in 148 seconds, both deliverables, a digest of two entries
  and 1050 words.
- 149 records, 29 of them model calls: 15 `JUDGE`, 11 `REFINE`, 2 `FINAL`, 1 `COMPOSE`. Every call
  completed at its first attempt in one turn, answered by `claude-sonnet-5-5` under the login of the
  command. 65246 prompt tokens and 11350 reply tokens; 87 seconds inside the calls as the command
  states them.
- The base digest of session `2026-11-30-implementation-5`, for comparison: 3 calls, 23 seconds,
  19651 prompt tokens and 1305 reply tokens, 12 seconds inside the calls.
- `examples/README.md` carries a row for each run; `examples/documentation-digest.md` gains
  "Through a subscription" under "Measured"; `README.md` names what a call through the command
  carries.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
1. **Both roles on one model.** The owner asked for the model `sonnet`; the refined digest names two
   roles, and both blocks seat the same adapter and model.
2. **The row of the base run is written by this session.** Session `2026-11-30-implementation-5`
   measured it and recorded it in ADR 028 only; the measurements table is where a reader of the
   examples looks, and the row names the session that measured.

## Open questions
- The command wrote the whole prompt of every call to the cache and read none back in 32 calls over
  the two runs. Whether a setting of the command keeps a call from writing a cache it never reads is
  not known; it matters for the estimate of a cost, not for a charge under a subscription.
- A judge call carried about 1830 prompt tokens for a section of a few paragraphs. What the command
  adds around a prompt — about 750 tokens in the one-sentence call observed — is not stated by the
  reply.
- 61 of the 148 seconds lie outside the calls: the fetch, the steps in code and the start of 29
  processes. The share of the start of the command was not measured apart.
- The open questions of sessions `2026-11-30-architecture-2` and `2026-11-30-implementation-5` stay.

## Next steps
1. The owner releases EX-60 and EX-61.
2. Step 8 of the plan of session `2026-11-29-documentation-3`, with the owner.
3. If the estimate of a cost matters to a consumer: the cache behaviour of the command, read from
   its documentation and measured.

## References
- Branch: `docs/claude-cli-digest-measurements`
- ADR 028; scenario `documentation-digest`
- Changed: `examples/README.md`, `examples/documentation-digest.md`, `README.md`
