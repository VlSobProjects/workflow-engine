# Session 2026-11-30-implementation-4

## Type
implementation

## Goal
Finish ADR 027: the adapters that look the facts of a model up — `lmstudio`, a new `ollama` adapter
and `ollama_systemone` — written against what each server was observed to answer, and the evidence
the freeze gate asks for.

## Completion criteria
- `lmstudio` reports the quantization and the context lengths of the model from the server's listing,
  cached per model for the process and asked again after a load the adapter performed.
- `ollama`, a subclass of `openai_compatible`, reports the digest, the quantization and the loaded
  context length from the list of running models, asked after the call.
- `ollama_systemone` reports what it sent, the time the call took and the same looked-up facts.
- A lookup that fails never fails a call; each shipped adapter is tested to report only what it
  declares.
- The scenario `model-call-reading` is read with facts scripted on `fake`, and once against a model
  server through an adapter that looks its facts up; ADR 027 records what was observed.
- The tests pass and ruff is clean; `README.md`, the overview and the scenario describe the result.

## Scope boundaries
- No management of what an Ollama server keeps resident in the `ollama` adapter: the note
  `2026-11-29-native-model-server-adapter` stays open.
- No digest for a server that has none.
- The report viewer of ADR 022 is not changed.

## Status
`completed`

## Result
- `lmstudio` reads the model listing after an answered call and reports the quantization, the loaded
  context and the largest context from the source `lookup`, cached per model for the process and
  dropped by a load the adapter performs.
- `ollama` is a new adapter in the adapter package, a subclass of `openai_compatible` that reads the
  list of running models after an answered call and reports the digest, the quantization and the
  loaded context length. `ollama_systemone` reports the options it sent, the time it measured and
  the same looked-up facts. The two share one lookup and one cache, `ollama_facts.py`.
- A lookup that fails leaves its facts absent and is asked again at the next call; a failed call is
  followed by no lookup. Every shipped adapter is tested to report only what it declares.
- The shipped example configuration seats the `ollama` adapter. `README.md`, the overview and the
  scenario `model-call-reading` describe the result; ADR 027 carries what the servers were observed
  to answer and the evidence of the freeze gate.
- The scenario was walked through the command line with a report scripted on `fake`, and once each
  through `ollama`, `ollama_systemone` and `lmstudio` against a model server; the records carried
  the looked-up facts. The run is kept in the live-runs folder outside the repository.
- Verified by `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`; the counts
  are in the commit message of the branch.

## Decisions
1. **`ollama_systemone` reports the time the adapter measured.** ADR 027 §4 expected timings in the
   reply of its server; one call showed the reply to carry the model, the answers and the token
   counts and nothing else. The ADR is amended in place: a refinement, not a reversal.
2. **One lookup for both adapters of an Ollama server**, in a module of its own: the server is the
   same, so a model looked up through one endpoint is known to the other.
3. **The lookup reads the list of running models, not the catalogue.** The catalogue carries the
   digest of the tag as it stands now, which is not what answered if the tag was pulled again while
   the old build stayed in memory.
4. **The loaded context of `lmstudio` is reported only while one instance of the model is
   resident.** With several, the listing does not say which answered, and nothing is inferred.
5. **A lookup is bounded by ten seconds**, never by the timeout of the call: it follows a call that
   already succeeded, and a listing that does not answer costs the facts, not the run.
6. **The questions of a decision call are not an option that is reported**: they are instructions to
   the model, and a record carries no prompt.

## Open questions
- The time of a load `lmstudio` performs is in no metric: `duration_total_s` is measured around the
  chat request, and the reserved `duration_load_s` is reported by no adapter. The load endpoint
  states the time in its answer.
- LM Studio states the name of the model as `system_fingerprint`; the adapter reports it as the
  reply gives it.
- The reserved metrics beside the total need an endpoint that states them; that is the note
  `2026-11-29-native-model-server-adapter`.
- The open questions of the earlier sessions of this day stay.

## Next steps
1. Merge `feature/adr_027-provider-call-report` and accept ADR 027 on `development`.
2. The answer letter to `llm-test-bench` for ADR 027 as a draft on the desk.
3. The `export-artifact --all` observation of session `2026-11-30-documentation-1`, still unchecked.

## References
- Branch: `feature/adr_027-provider-call-report`
- ADR 027; scenario `model-call-reading`; note `2026-11-29-native-model-server-adapter`; desk letters
  EX-38 (2026-11-19, the environment a model call ran in) and EX-50 (2026-11-27, the adapter looks up
  the facts of the model that answered)
- Added: `src/workflow_engine_providers/ollama.py`, `src/workflow_engine_providers/ollama_facts.py`,
  `tests/test_adr027_lookup.py`
- Changed: the `lmstudio`, `ollama_systemone` and `openai_compatible` adapters, the adapter package
  and its example configuration, `tests/test_adr027_call_report.py`,
  `tests/test_adr014_adapter_package.py`, `README.md`, `docs/architecture/overview.md`,
  `docs/architecture/scenarios/model-call-reading.md`, the note and its registry row,
  `docs/adr/adr-027-what-a-provider-reports-about-a-call.md`
