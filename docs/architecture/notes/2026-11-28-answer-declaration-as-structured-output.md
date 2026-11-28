# The answer declaration of an `llm` node as the server's structured output

- **Date:** 2026-11-28
- **Trigger:** session `2026-11-28-investigation-1`: a small model answered a `format: json` node with
  invalid JSON on every repeat, and a JSON schema in the request's `response_format` removed the
  failure.
- **Status:** `promoted` → ADR 024 (session `2026-11-28-architecture-2`)
- **Affected:** ADR 013 (the answer declaration), ADR 014 (the `llm` action and the provider adapter
  contract), the codecs, `openai_compatible`, `lmstudio`, `ollama_systemone`; ADR 024

## The observation

The documentation digest asks `ministral-3-3b` for a JSON object of two string members. On the merge of
the parts of RFC 8259 it answered four times as `"page_summary": { "..." }`, an object holding a bare
string: every repeat sends the same prompt, so a systematic error repeats, and the node fails under
`max_attempts_exceeded`. Measured on that page, 8k window:

- `temperature` 0 in the node's options: fails the same way.
- an example answer in the prompt: passes, but the example was written on the page under test, so the
  measurement cannot tell a copied example from a right answer; an example's values leak into the
  answer of a page that lacks them, silently, past every guard.
- a JSON schema of the two members in the node's `response_format`, forwarded by `openai_compatible`
  to the request body: passes three times out of three, each at the first attempt — the server
  constrains the generation to the schema.

The schema works today by configuration, but a definition carrying `response_format` is bound to the
OpenAI-compatible protocol: the node no longer names only a provider.

## The idea

The answer declaration already is a schema — the declared names, their codecs, which are required. The
`llm` action hands it to the adapter, and the adapter translates it into the structured output of its
own protocol: `response_format` with `json_schema` for an OpenAI-compatible server, `format` for
Ollama. The definition stays neutral and gains the reliability of the schema on every server that
constrains its output.

## Open questions

- A server without structured output: an adapter option that turns the translation off, a refusal at
  load, or the parse of today as the fallback?
- How a codec maps to JSON Schema — `str`, `int`, `float`, `list`, `dict`, `Path` — and what a
  declaration without a type becomes.
- Whether the translation applies to `format: json` only, or also to a `format: text` node with one
  declared name.
- Whether the audited call (ADR 014 §4) records the schema sent, so a run can be explained.
- A new ADR beside ADR 014, which is accepted, or a superseding of its adapter contract.
