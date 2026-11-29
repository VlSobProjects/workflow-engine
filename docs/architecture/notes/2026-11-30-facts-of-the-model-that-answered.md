# The facts of the model that answered, returned by the adapter with the reply

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-29-documentation-3`, landing the desk letter EX-50 (2026-11-27, the
  adapter looks up the facts of the model that answered and returns them with the reply).
- **Status:** `promoted → ADR 027`
- **Affected:** ADR 014 (the provider contract and the reply), ADR 021 (the record of a model call),
  the adapters `openai_compatible`, `lmstudio` and `ollama_systemone`, the notes
  `2026-11-29-native-model-server-adapter` and `2026-11-29-model-named-by-run-input`, the scenario
  `model-call-reading` (open decision 3)

## The observation

A record of a model call names `model_requested` and `model_answered`. It does not say which build
of that model answered: its digest, its quantization, its context length. The engine's earlier
answer proposed a function of the adapter package, called from a node of the workflow, that reports
what the server holds. The bench objects: such a function reports the model the server holds under a
name, not the model that answered a given call, and a name is not an identifier — a tag pulled again
on the server points the same name at another model. Facts matched by name can be attached to the
wrong call, and nothing in the record would show it.

The owner's picture is the same mechanism placed in the adapter: the server is asked once which
models it has and what it knows of them, the answer is cached, and every call of a model carries the
cached facts as information about the model.

## The direction the owner chose

The contract is common to every adapter; the lookup is made by the adapters whose server has a
request for the facts of a model. `openai_compatible` returns only what came in the reply itself.

## What the contract would hold

- An open member of the reply (the member the ADR on what a provider reports is to define) with the
  digest, the quantization and the context length of the model that answered, as far as the server
  tells them.
- For each fact, its source: the reply itself, or a lookup by the adapter.
- The lookup cached per session and per model: one request per model, not one per call.
- A fact the server does not give stays absent. Nothing is inferred.

A race remains: the model is replaced between the lookup and the call. Only a server that reports
the digest in the reply closes it; the source mark of each fact shows which case a call is.

## Alternatives

- **A. Every adapter looks up.** One behaviour everywhere; the compatible endpoint has little to
  give, so the adapter would carry requests that return nothing.
- **B. The contract common, the lookup in the adapters that can** (chosen). Honest about what each
  server tells; a reader must accept absent facts.
- **C. A function called from a node** (the earlier proposal). No change to the adapter contract;
  the match is by name, which is the bench's objection, and the definition under test would need a
  node added.

## Open questions

1. What each server really reports — verified from its documentation when the ADR is written, not
   from memory: which request lists the models, which gives the digest, the quantization and the
   context length, and whether any of it comes in the reply of a call.
2. Where the cache lives for a session that is resumed in another process: looked up again, or kept
   in the session.
3. Whether this is one ADR with the options the adapter sent and the metrics a provider reports
   (EX-38, 2026-11-19, the environment a model call ran in), or a second one.
4. Whether the facts go into the record of the visit, into the parameters the `llm` node writes, or
   both.
