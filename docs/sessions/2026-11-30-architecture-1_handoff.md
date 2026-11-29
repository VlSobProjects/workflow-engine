# Session 2026-11-30-architecture-1

## Type
architecture

## Goal
Write the three Draft ADRs that step 5 of the plan of session `2026-11-29-documentation-3` names —
the resolved definition (EX-51), the state at the entry of a visit (EX-39, EX-48), and what a
provider reports about a call with the facts of the model that answered (EX-38, EX-50) — each decided
with the owner in critical mode.

## Completion criteria
- Three Draft ADRs exist, each with its registry row, its `Consumer` section naming the scenario
  `model-call-reading`, at least two alternatives with their trade-offs, and the cost of the change.
- Every open question of the notes `2026-11-30-inputs-of-every-visit`,
  `2026-11-30-facts-of-the-model-that-answered` and the resolved-definition section of
  `2026-11-21-storage-read-contract` is either decided in its Draft or listed there as open.
- The third Draft states what each model server reports from its documentation read in this session,
  not from memory.
- The scenario `model-call-reading` lists the three ADRs, and the three notes carry their new
  `Affected` link or `Status`.
- `Next steps` names the order in which the Drafts move to Implementing.

## Scope boundaries
- No code changes; no Draft moves to Implementing inside this session.
- The command-line agent adapter, the orchestration notes and the bench's testing process are the
  later sessions the plan names.
- Steps 2, 3 and 4 of the plan (the 3.14 test names, the letters to the consumers, the two facts
  checked) are not taken here.

## Status
`completed`

## Result
- Three Draft ADRs written with their registry rows: ADR 025 (the resolved definition of a process),
  ADR 026 (the state at the entry of a visit) and ADR 027 (what a provider reports about a call).
  Each names `llm-test-bench` and the scenario `model-call-reading` as its consumer.
- The open questions of the three notes are decided in the Drafts, except the one ADR 025 lists as
  open before Implementing (Open questions below).
- ADR 027 states what Ollama, LM Studio, the OpenAI protocol and the llama.cpp server report, read
  from their documentation in this session.
- The scenario `model-call-reading` lists the three Drafts and points its open decisions 1, 3 and 4
  at them; the notes `2026-11-30-inputs-of-every-visit` and
  `2026-11-30-facts-of-the-model-that-answered` are promoted, and `2026-11-21-storage-read-contract`
  stays open with ADR 025 among its affected decisions.
- No code changed. The linter and the tests were not run, because no file they read was touched.

## Decisions
ADR 025, decided by the owner:
1. Effective values come from the built node: an action states the parameters it holds, and the
   defaults of a function are read from its signature. Not taken: defaults declared in the help
   metadata; no defaults.
2. The hash covers the process alone; the components stand beside it. Not taken: one hash over both;
   two hashes.
3. The result of a run carries the hash and the form version; the full form is `show-definition`. Not
   taken: the full form in every result; the full form by a flag.
4. A resume under a changed resolution continues and reports both hashes. Not taken: a refusal; the
   current hash alone.

ADR 026, decided by the owner:
5. The entry states live in a store of their own under the storage contract, not as artifacts as the
   note worded it: an artifact per execution would grow the state file, the regime ADR 021 rejected.
6. A value is stored once by the hash of its content, an entry state being a manifest. Not taken: a
   whole copy per execution; a chain of differences.
7. The switch is a flag given when the session is created, with no configuration key.
8. An entry state holds the parameters and the node outputs by value and the artifacts by name. Not
   taken: parameters alone; the content of artifacts.
9. The unit is an execution of an action — visit and attempt — because the writes of a failed attempt
   are applied. Written by the session, from the code.

ADR 027, decided by the owner:
10. One decision for the three groups of a report: the model, the request, the metrics.
11. The set of facts is the adapter's: each adapter declares what it reports, published in its help,
    and the engine reserves a short list of names with one meaning and unit. The reason the owner
    gave: a hosted model reached with a key reports other facts than a local server. Not taken: a
    closed set; the object of the server passed through; a mapping with no declaration.
12. An `ollama` adapter, a subclass of `openai_compatible`, looks up the digest: the native interface
    is the only place a digest exists, and a server reached through the protocol adapter gets none.
13. The lookup is cached for the process, and the report goes into the record details and into the
    parameter named by `save_call_as`.

## Open questions
- ADR 025: whether the files a definition names — a template file — enter the process and its hash,
  and how a component declares which of its parameters name a file. Proposed in the Draft, not
  decided; it is settled before the Draft moves to Implementing.
- ADR 025: whether every installer in use records the revision a distribution was installed from.
- ADR 027: what the protocol-compatible chat endpoints of Ollama and of LM Studio carry in their
  reply is undocumented and is established by observation during the implementation.
- The open questions of `2026-11-29-documentation-3` stay.

## Next steps
1. The owner settles the open point of ADR 025 and moves it to Implementing; the implementation runs
   alone on `feature/adr_025-resolved-definition`: code, tests, `README.md`, the overview and the
   answer letter as a draft.
2. ADR 026, then ADR 027, the same way, one in Implementing at a time (general rule 11). ADR 027
   needs a live call on a model server for its freeze evidence.
3. Steps 2, 3 and 4 of the plan of `2026-11-29-documentation-3` stay as planned, then its steps 7
   to 9.

## References
- Branch: `development`
- Added: `docs/adr/adr-025-resolved-definition.md`, `docs/adr/adr-026-entry-state-of-a-visit.md`,
  `docs/adr/adr-027-what-a-provider-reports-about-a-call.md`
- Changed: `docs/adr/README.md`, `docs/architecture/notes/README.md`,
  `docs/architecture/notes/2026-11-21-storage-read-contract.md`,
  `docs/architecture/notes/2026-11-30-inputs-of-every-visit.md`,
  `docs/architecture/notes/2026-11-30-facts-of-the-model-that-answered.md`,
  `docs/architecture/scenarios/model-call-reading.md`, `docs/architecture/scenarios/README.md`,
  `docs/sessions/README.md`
- Desk letters behind the Drafts: EX-38, EX-39, EX-48, EX-50, EX-51
- Related: ADR 002, ADR 003, ADR 004, ADR 009, ADR 014, ADR 018, ADR 021, ADR 024; session
  `2026-11-29-documentation-3`
