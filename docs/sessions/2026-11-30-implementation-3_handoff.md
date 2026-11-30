# Session 2026-11-30-implementation-3

## Type
implementation

## Goal
Implement the part of ADR 027 that needs no model server: the report of a call in the reply contract,
its declaration and reserved names, its place in the help, the record and the call-facts parameter,
and the reports of the `fake` and `openai_compatible` adapters.

## Completion criteria
- The reply of an adapter carries an optional report in three groups, each fact a value with its
  source; an adapter written before it is unaffected.
- An adapter declares the facts it may report; the declaration is in the help payload and the help
  text of a provider; a reserved name declared with another unit is refused at registration.
- A check that a reply reports only what its adapter declares exists in the core and is used by the
  tests of the shipped adapters.
- The record of an `llm` visit carries the report where the adapter gave one; the parameter named by
  `save_call_as` carries the three groups always.
- `fake` reports the facts its script gives it; `openai_compatible` reports what the protocol's reply
  carries, the options it sent and the time the call took.
- The tests pass and ruff is clean; `README.md`, the overview and the scenario describe the result.

## Scope boundaries
- No lookup: `lmstudio`, `ollama_systemone` and the new `ollama` adapter are the next session, with
  the observation against a model server and the freeze evidence.
- The branch is not merged and ADR 027 is not accepted in this session.
- The report viewer of ADR 022 is not changed.

## Status
`completed`

## Result
- `providers/base_provider.py` holds the report of a call — three groups, each fact a value with its
  source — as an optional member of the reply, the declaration of a fact, the reserved names, and two
  checks: a set of declarations against the reserved units, and a report against a declaration.
- An adapter declares its facts in the class attribute `REPORTED_FACTS`; registration refuses a
  reserved name declared in another unit; the help of a provider publishes the declaration as
  `reported_facts` in the payload and as lines of the text form.
- The `llm` action writes `report` into the details of the record where the adapter gave one, and
  into the parameter of `save_call_as` with the three groups always present; the model group of a
  failed call is withheld.
- `fake` reports the report of a scripted entry or of the call option `report`, in the form a record
  carries. `openai_compatible` reports the options it sent, the time the call took, and the
  `system_fingerprint` and `service_tier` of a reply; `lmstudio` inherits all of it.
- `README.md`, the overview and the scenario `model-call-reading` describe the result; ADR 027 is
  amended in place with the decisions below.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`; the counts
  are in the commit message of the branch.

## Decisions
1. **The cache of a lookup is dropped by a load the adapter itself performs** (the owner's decision,
   ADR 027 §4). `lmstudio` reloads a model under another load configuration when two provider blocks
   name it with different windows; a cache kept for the process would report the window of the
   instance before, from the source `lookup`.
2. **The options of a request leave out the model, the messages and the derived structured output**
   (the owner's decision, ADR 027 §1). They are read off the request body the adapter builds.
3. **The declaration is a class attribute, not registry metadata**, so a subclass inherits it the way
   it inherits `CONSTRAINT_LEVELS`.
4. **A declaration may leave the source to the call.** `fake` declares every reserved name that way,
   so a reader meets all three sources with no server; the check of a report then tests the names.
5. **The record carries `report` only where an adapter gave one**, as it carries `usage`; the
   parameter always carries the three groups, as it carries every other fact.
6. **`service_tier` is a metric.** It fits no group exactly; it says how the call was served.

## Open questions
- The body of the protocol endpoint of an Ollama server carries no timings and that of the decision
  endpoint none either, as one call against each showed; ADR 027 §4 says `ollama_systemone` reports
  the timings of its server's reply. The next session settles what it reports instead.
- The open questions of sessions `2026-11-30-implementation-1`, `2026-11-30-implementation-2` and
  `2026-11-30-documentation-1` stay.

## Next steps
1. The lookup of `lmstudio`, the new `ollama` adapter and the report of `ollama_systemone`, on the
   same branch, with what each server's reply was observed to carry.
2. The freeze evidence: the scenario's reading with facts scripted on `fake`, and one reading against
   a model server through an adapter that looks its facts up.
3. Merge the branch, accept ADR 027, and the answer letter to `llm-test-bench` as a draft on the desk.

## References
- Branch: `feature/adr_027-provider-call-report`
- ADR 027; scenario `model-call-reading`; desk letters EX-38 (2026-11-19, the environment a model
  call ran in) and EX-50 (2026-11-27, the adapter looks up the facts of the model that answered)
- Added: `tests/test_adr027_call_report.py`
- Changed: the provider contract, the provider registry, the help models, adapter and renderer, the
  `llm` action, the `fake` and `openai_compatible` adapters, `README.md`,
  `docs/architecture/overview.md`, `docs/architecture/scenarios/model-call-reading.md`,
  `docs/adr/adr-027-what-a-provider-reports-about-a-call.md`
