# A native adapter for the model server

- **Date:** 2026-11-29
- **Trigger:** session `2026-11-28-investigation-3`, next steps 3 and 4, and session
  `2026-11-28-investigation-4`, next step 4: what the OpenAI-compatible endpoint of the model server
  does not carry.
- **Status:** `open`
- **Affected:** ADR 014 (the provider contract, `context_overflow`), ADR 024 (the answer constraint),
  ADR 027 (its `ollama` adapter is a subclass of `openai_compatible` that looks the facts of a model
  up on the native interface and decides none of the questions here), `openai_compatible`, `lmstudio`

## The observation

Every live run of the digest went through `openai_compatible` to the `/v1` endpoint of the model
server. Three things were missing there:

- **Overflow**: an overlong prompt is truncated by the server and answered; `context_overflow`, the
  one honest overflow signal of ADR 014, never arrives. The digest now bounds its prompts in the
  graph (session `2026-11-29-architecture-1`), which guards the template but not the call.
- **Per-call settings**: the window of a model is set when it is loaded, reasoning is switched off
  per model, and a schema is sent in the OpenAI form only.
- **Connection**: on a host whose IPv6 port is closed every call waited about 21 s for the IPv6
  connect to time out before IPv4 was tried; the runs gave the IPv4 address instead of the name.

## Competing options

- **A native adapter** on the server's own REST API: window, reasoning and schema per call, an
  overflow it can classify; a second adapter to keep beside the compatible one.
- **Options on `openai_compatible`**: an address-family preference and server-specific fields in the
  request body; one adapter, but its contract grows with one server's quirks.
- **Nothing in the adapter**: the operator configures an IPv4 address and loads the model with its
  window, as the runs did; the graph bound covers the template.

## Open questions

- Whether the server reports truncation anywhere in its reply (usage counts) that the compatible
  adapter could read as `context_overflow`.
- Which adapter the shipped digest's configuration example names.
