# A model named by a run input

- **Date:** 2026-11-29
- **Trigger:** session `2026-11-28-investigation-4`, next step 1: the digest assigns a model to each
  role (selector, worker), and the best assignment depends on the model server the run goes to.
- **Status:** `dropped (a provider entry per role in the configuration does it, and no caller beside the digest's operator asked)`
- **Affected:** ADR 014 (the `llm` node and its `provider` and `model` keys), ADR 016 (references in
  template text), ADR 012 (the session record)

## The observation

The `model` key of an `llm` node is a fixed string. Session `2026-11-29-architecture-1` decided that
a role is named by a provider entry in the configuration, each entry with its own default model, so
the operator moves a role to another model by editing the configuration, with no engine change.
A caller that wants to pick the models per run, not per configuration, cannot.

## The idea

`model` (and possibly `provider`) accepts a reference, `${param.worker_model}`, resolved when the
node runs, the input given at the start with a default in the definition.

## Competing options

- **Provider entries per role** (taken for now): no engine change; the model of a run is recorded in
  the session through the configuration it was built from.
- **A reference in `model`**: one definition serves every server, but the audited call must record
  the resolved model, and a resumed session must resolve to the same one.
- **A run-level override of a provider's default model** on the command line: no definition change,
  but a second source of configuration beside the file.

## Open questions

- Whether the session record (ADR 012) must keep the resolved models for a resume to be faithful.
- Which caller asks for it beyond the digest's operator.
