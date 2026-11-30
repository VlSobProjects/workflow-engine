# ADR 027: What a provider reports about a call

## Status
Accepted

## Active branch
—

## Context

The record of a model call names the provider, the model requested and the model that answered, the
status, the constraint and the token counts (ADR 014 §4, ADR 024 §5). A consumer that reads a call as
a measurement needs more, and what it needs differs by connection:

- which build of a model answered — its digest, its quantization, the context it was loaded with — on
  a local server, where a name is not an identifier: a tag pulled again points the same name at
  another model (desk letter EX-50, 2026-11-27);
- what the call was sent with and how long it took (desk letter EX-38, 2026-11-19, the environment a
  model call ran in);
- on a hosted model reached with a key, other facts again: the reasoning effort asked for, the
  service tier that served the call.

What the servers report, read from their documentation in session `2026-11-30-architecture-1`:

| Server | Digest | Quantization | Context length | Timings of a call |
| --- | --- | --- | --- | --- |
| Ollama, native API | by lookup only (`/api/tags`, `/api/ps`); not in a reply, not in `/api/show` | by lookup (`details.quantization_level`) | loaded: `/api/ps` `context_length`; trained: `/api/show` `model_info` under a key prefixed by the architecture | in the reply, nanoseconds |
| LM Studio, native API v1 | none anywhere | by lookup (`/api/v1/models` `quantization`) | loaded: `loaded_instances[].config.context_length`; maximum: `max_context_length` | in the reply, seconds |
| The OpenAI protocol | not in the protocol | not in the protocol | not in the protocol | none; `system_fingerprint` and `service_tier` in the reply |
| llama.cpp server | none; a model path and a size | none | `/props` `n_ctx`; `/v1/models` `n_ctx_train` | in the reply, milliseconds |

No server echoes the options it applied, except the native completion endpoint of llama.cpp. The body
of the protocol-compatible chat endpoint of Ollama and of LM Studio is not documented beyond the
request; one call against each, in session `2026-11-30-implementation-4`, showed neither to carry a
timing, and the decision endpoint of Ollama to carry none either.

So no fixed list of facts fits every connection, the same fact arrives in different units, and most
facts of a model need a request beside the call.

Constraints:
- A record carries names and numbers, never the prompt or the reply (ADR 021 §1).
- An adapter is a registered component described by the help surface (ADR 005, ADR 009).
- A failure of the adapter contract is a value, not an exception (ADR 014 §5).
- A member added to the reply leaves an adapter written before it unaffected (ADR 024 §2).

## Consumer

An external program: `llm-test-bench`, in the scenario `model-call-reading`
(`docs/architecture/scenarios/model-call-reading.md`, open decision 3). It reads the facts of every
call from `show-records --json`, learns which facts an adapter reports and in which unit from the
help of that adapter, and compares providers by the names of §3. The freeze-gate evidence is that
scenario's reading with facts scripted on the `fake` adapter, and one reading against a model server
through an adapter that looks its facts up.

## Decision

### 1. The reply carries a report in three groups

The reply of an adapter gains one optional member, the report of the call, with three groups:

- `model` — what is known of the model that answered;
- `request` — what the adapter sent: the options after its own merging, and whatever else it set;
- `metrics` — what the call took.

Each fact is a name with a value and its source: `reply`, the server stated it in the reply of this
call; `lookup`, the adapter asked the server in a request of its own; `adapter`, the adapter itself
knows it, as it knows what it sent and can measure the time the call took.

The options of `request` are what the adapter sent beyond the call itself: not the model, not the
prompt — a system message is prompt text, which a record never carries — and not the structured
output the adapter derived from the constraint of ADR 024, whose level the record already names and
whose schema is an artifact. A structured output the author set in the options of the node is an
option and is reported.

A fact the server does not give is absent. Nothing is inferred, and nothing is taken from the name of
a model. Token counts stay where ADR 014 put them.

### 2. An adapter declares the facts it reports

The set of facts is the adapter's, not the engine's. An adapter declares, per group, each fact it may
report: its name, what it means, its unit and its source. The declaration is published by the help of
the provider, so a reader learns what a connection reports before a run and a change of a name is
visible without one. An adapter that has a fact from one source on one call and from another on the
next declares the source as stated per call; `fake` does, since its script decides.

The engine records what an adapter reports and filters nothing at run time. The shipped adapters are
tested to report only what they declare, and the check is given to an author of an external adapter.

### 3. A short list of reserved names

Where the meaning is the same on every connection, the engine reserves the name, the meaning and the
unit. An adapter uses a reserved name only for that meaning and that unit, converting what its server
gives; every other fact it names itself. An adapter that declares a reserved name with another unit is
refused when it registers.

- `model`: `digest`, `quantization`, `context_length` (the context the model is loaded with),
  `context_length_max`.
- `request`: `options`.
- `metrics`: `duration_total_s`, `duration_load_s`, `duration_prompt_s`, `duration_generation_s`,
  `time_to_first_token_s`, all in seconds.

The list grows only by a decision; a name is reserved once two adapters report the same fact.

### 4. A lookup is the adapter's, cached for the process

An adapter whose server answers a request for the facts of a model makes that request and caches the
answer per model for the life of the process. A resumed session asks again: between two processes the
model may have been replaced. A load the adapter itself performs drops what it cached for that model:
the adapter knows it replaced the instance, so a fact of the instance before is no longer a fact of
the model that answers. A lookup that fails never fails the call; its facts are absent.

A race remains inside one process: the model replaced between the lookup and the call. Only a server
that states a fact in the reply closes it, and the source of each fact shows which case a call is.

The shipped adapters:

- `openai_compatible` reports what the protocol's reply carries and what it sent, and looks nothing
  up.
- `lmstudio` looks up the quantization and the context lengths. Its server has no digest, and the
  loaded context is reported only while the server holds one instance of the model: with several,
  the listing does not say which answered.
- `ollama`, a new subclass of `openai_compatible` in the way `lmstudio` is one, calls through the
  protocol endpoint and looks up the digest, the quantization and the loaded context length from the
  native interface.
- `ollama_systemone` reports what it sent and the time the call took as it measured it, and looks up
  the same facts. Its server's reply states no timing.
- `fake` reports the facts its script gives it.

A lookup follows an answered call and none follows a failed one.

### 5. The report goes where the facts of a call go

The report is a member of the `llm` details of the record of the visit, present where the adapter gave
one, and of the parameter a node names in `save_call_as`, where the three groups are always present
so a function reads them without testing for keys. A failed call reports what is known: the request
it sent, what the call took, and no model that answered — the engine withholds the model group of a
failed call whatever the adapter reported beside its failure.

## Alternatives considered

### A. A closed set of facts defined by the engine
A strict, small contract. Rejected: the facts differ by connection — a local server, a hosted model
reached with a key — and every fact outside the set would be lost or be a change of the contract.

### B. The server's object passed through as it is
Nothing derived, nothing converted. Rejected: a reader has to know every server and its units, and
comparing two providers becomes the consumer's work.

### C. An open mapping with no declaration
The least work. Rejected: a reader learns the names only from a finished record, and a renamed fact
is visible nowhere before a run.

### D. A declaration with no reserved names
The engine knows no name at all. Rejected: two adapters free to call one fact two ways, and the
comparison left to the consumer.

### E. Every adapter looks up
One behaviour everywhere. Rejected in the note: the protocol has nothing to ask, so the protocol
adapter would carry requests that return nothing.

### F. A function called from a node
No change to the adapter contract. Withdrawn in `2026-11-29-documentation-3`: it matches the facts to
a call by the name of the model, and the definition under test would need a node added.

### G. The lookup of the native interface as a key of the protocol adapter
No new adapter. Rejected: the protocol adapter would know one particular server, which ADR 024
answered with a subclass.

### H. The cache kept in the session
One request per model for a whole session. Rejected: an adapter would own a place in the state, and a
fact looked up before a pause could be attached to a call made after the model was replaced.

### I. Two decisions: the facts of the model, then the options and the metrics
Each narrower. Rejected: the reply contract and every adapter would change twice for one member.

## Consequences

- Enables: a call attributed to a build of a model where the server tells it; a hosted connection
  reporting its own facts with no change to the engine; providers compared by the reserved names.
- Costs: a member of the reply, a declaration on the adapter contract and its place in the help
  payload, a member of the record details and of the call-facts parameter, the changes to four
  adapters, one new adapter, and a published list of reserved names to keep.
- Closes off: facts inferred from a model's name; a fact with no declared source.
- Leaves open: a digest for a server that has none; the race of §4 on a server that states nothing in
  its reply; the reserved metrics beside the total, which no shipped adapter reports because no
  endpoint it calls states them — a native endpoint would.

## Related ADRs
- Depends on: ADR 009 (the help surface of a provider), ADR 014 (the adapter contract and the audit
  of a call), ADR 021 (the record details), ADR 024 (a subclass answers a server short of the
  protocol).
- Touches: ADR 005 (a new adapter in the adapter package).
- Supersedes nothing: the member is added to the reply and to the details.

## Implementation notes
- Implementation branch: `feature/adr_027-provider-call-report`, merged into `development` on 2026-11-30.
- Built in session `2026-11-30-implementation-3`: the report in the reply contract, the reserved names
  and the two checks in `providers/base_provider.py`, the declaration as the class attribute
  `REPORTED_FACTS` — a class attribute and not registry metadata, so `lmstudio` inherits what
  `openai_compatible` declares — `reported_facts` in the help payload and the help text, `report` in
  the details and in the call-facts parameter, the script of `fake`, and `openai_compatible`.
- `openai_compatible` reports `request.options` and `metrics.duration_total_s` from the source
  `adapter`, and `model.system_fingerprint` and `metrics.service_tier` from `reply`. The service tier
  fits no group exactly; it is with the metrics as a fact of how the call was served.
- The options reported are read off the request body the adapter builds, so they cannot drift from
  what was sent.
- Observed in session `2026-11-30-implementation-4`, one call each. The protocol endpoint of an
  Ollama server answers with `system_fingerprint` `fp_ollama` and token counts, no timing and no
  `service_tier`. That of LM Studio answers with a `system_fingerprint` equal to the name of the
  model and an empty `stats` object, no timing. The decision endpoint of Ollama answers with the
  model, the answers and the token counts. So `duration_total_s` comes from the source `adapter` on
  every shipped adapter, and the other reserved metrics are reported by none of them yet.
- The lookup of `ollama` and of `ollama_systemone` is one piece of code and one cache,
  `ollama_facts.py`, made after the call from the list of running models, which is the nearest the
  native interface comes to the model that answered: it carries the digest of what is in memory,
  where the catalogue of pulled models carries the digest of the tag as it stands now.
- The lookup of `lmstudio` reads the model listing after the call and before a release the node
  asked for. The time of a load the adapter performs is not part of `duration_total_s`, which is
  measured around the chat request.
- The options `ollama_systemone` reports leave out the state and the questions: the questions are
  instructions to the model, which a record does not carry.
- Freeze-gate evidence, walked through the command line in the same session: the reading of the
  scenario `model-call-reading` with a report scripted on `fake` — a failed attempt recorded with no
  model group, the answered one with all three, the same report read back by `show-parameter` from
  the parameter of `save_call_as` — and one reading each through `ollama`, `ollama_systemone` and
  `lmstudio` against a model server, whose records carried the looked-up facts from the source
  `lookup`. `help-component --json` named the facts of every adapter before the runs.
- The note `2026-11-29-native-model-server-adapter` stays open: the `ollama` adapter of §4 looks facts
  up and decides none of that note's questions.

## Change log
- 2026-11-30: Accepted on `development` at the merge, with the evidence of the Consumer section in the
  implementation notes.
- 2026-11-30: amended in session `2026-11-30-implementation-4` with what the servers were observed
  to answer: `ollama_systemone` reports the time it measured, since its server's reply states no
  timing (§4); the loaded context of `lmstudio` only while one instance is resident (§4); a lookup
  only after an answered call (§4). Implementation notes rewritten to the delivered result.
- 2026-11-30: amended in session `2026-11-30-implementation-3` with the owner's decisions and the
  details the build settled: the cache of a lookup is dropped by a load the adapter itself performs
  (§4); what the options of a request are (§1); a source stated per call (§2); a reserved name in
  another unit refused at registration (§3); the report in the details only where an adapter gave
  one, and the model group withheld on a failed call (§5).
- 2026-11-30: opened in session `2026-11-30-architecture-1` from the note
  `2026-11-30-facts-of-the-model-that-answered` and the deferred half of EX-38, with the owner's
  decisions: one decision for the three groups, facts declared by the adapter with a short list of
  reserved names, an `ollama` subclass that looks up, the cache in the process, and the report in the
  record and in the call-facts parameter.
