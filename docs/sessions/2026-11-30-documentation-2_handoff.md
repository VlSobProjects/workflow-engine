# Session 2026-11-30-documentation-2

## Type
documentation

## Goal
Tell `llm-test-bench` on the exchange desk what ADR 027 delivered, as one draft letter the owner
releases, and record on the two request letters where their change now is.

## Completion criteria
- One `draft` letter on the desk, addressed to `llm-test-bench`, naming the letters it answers, the
  surfaces delivered, where the result differs from what was asked, and the commits.
- `What it changed` of the two request letters names ADR 027, its documents and its commits.
- The letter is not released by the session.
- This note records that the letter was written and what it says.

## Scope boundaries
- No change to code, to an ADR or to a scenario.
- No letter to another project: the change is additive, and no other project is known to read the
  surfaces it adds to.

## Status
`completed`

## Result
- EX-60, draft, to `llm-test-bench`, in answer to EX-38 and EX-50: what a provider reports about a
  call is built — `report` in the details of an `llm` record and in the parameter of `save_call_as`,
  the form of a fact, `reported_facts` in the help of a provider, the ten reserved names, and what
  each of the five adapters reports. It names seven points where the result differs from the
  requests: no server states a timing, so the one metric is the time the adapter measured; the
  options are what was sent and not what was applied; a looked-up fact is not tied to the call; a
  digest exists on an Ollama server only; the loaded context of `lmstudio` may be absent; a failed
  call reports no model; a failed lookup never fails a call. It lists the additive changes a strict
  reader has to take and states what was not measured: a tag pulled again while the old build stays
  loaded.
- `What it changed` of EX-38 and of EX-50 now names ADR 027, the documents and the commits beside
  what each row already said.
- No letter released to this project was waiting to land.
- No file read by the linter or the tests was touched; neither was run.

## Decisions
1. **One letter for both requests.** EX-38 and EX-50 ask for parts of one member of the reply, and
   ADR 027 decided them together; the letter has one addressee (desk rule 8).
2. **The differences from the requests are the body of the letter**, as in EX-58 and EX-59: the
   bench parses every surface and would otherwise find them by a failed reading.
3. **The rows of the request letters are completed, not replaced.** What each said about the earlier
   landing stays; the row gains where the deferred part now is.

## Open questions
- Whether `payment-reconciliation` reads the dictionary of `save_call_as` or the help payload with a
  strict reader. If it does, the new members are a change for it and it is owed a letter.
- The open questions of the earlier sessions of this day stay.

## Next steps
1. The owner releases EX-60.
2. The `export-artifact --all` observation of session `2026-11-30-documentation-1`, still unchecked.
3. The plan of session `2026-11-29-documentation-3` continues: the `claude -p` provider adapter and
   the two orchestration notes.

## References
- Branch: `docs/desk-letter-adr-027`
- Desk draft written: EX-60 (2026-11-30, what a provider reports about a call is built)
- Desk letters answered: EX-38 (2026-11-19, the environment a model call ran in), EX-50 (2026-11-27,
  the adapter looks up the facts of the model that answered)
- Related: ADR 027; sessions `2026-11-30-implementation-3`, `2026-11-30-implementation-4`
