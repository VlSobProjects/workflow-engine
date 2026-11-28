# ADR 024: The answer declaration as the constraint of a model reply

## Status
Accepted

## Active branch
—

## Context
An `llm` node with `format: json` asks the model for a JSON object whose members are the names of
its answer declaration (ADR 014 §1). A small model may fail that systematically: in session
`2026-11-28-investigation-1`, `ministral-3-3b` answered the merge of the documentation digest four
times as an object holding a bare string, not valid JSON. Every repeat sends the same prompt, so the
error repeats and `max_attempts` cannot help. `temperature` 0 changed nothing; an example answer in
the prompt passed, but leaks its values into the answer of a page that lacks them, past every guard.
A JSON schema of the declared members, set by hand as `response_format` in the node's options and
forwarded by `openai_compatible`, passed three times out of three, each at the first attempt: the
server constrained the generation to the schema.

Written by hand, the schema binds the definition to one protocol and repeats the declaration it must
agree with. The declaration already is a schema — the declared names, their codecs, which are
required — but the adapter contract of ADR 014 §2 carries only the prompt, the model, the opaque
call options and the provider configuration, so the declaration cannot reach the server.

Constraints:
- ADR 014 is accepted: its §2 signature is changed only by superseding that part.
- The engine reads nothing in a node's call options (ADR 014 §1).
- The check at the boundary is code (purpose): whatever the server guarantees, the reply is still
  read and bound by the declaration.
- No server capability is observed beyond the one measured; a mechanism designed for unseen servers
  would guess.

## Consumer
The model behind a provider adapter, whose generation the server constrains to the declaration; and
the author of a definition, who chooses the level of the constraint per node and types the
declaration. The scenario is `reorganize-folder` (class 4), whose plan node reads its moves
dictionary as `format: json` and is constrained by default; the documentation digest of ADR 023
joins it as a scenario when ADR 023 registers the digest. The freeze-gate evidence is the digest run
live on `ministral-3-3b` and `qwen3-4b-2507` without a hint in the prompts, and `reorganize-folder`
run on a local model.

## Decision

### 1. The engine derives the constraint, the adapter translates it
The `llm` action derives the constraint of a `format: json` reply from the answer declaration, and
the adapter translates it into the structured output of its own protocol, so a definition names a
provider and nothing of its protocol. A node chooses the level with `constrain`:

- `schema` (default): the declared names and the form of each declared type;
- `json`: any valid JSON object;
- `none`: no constraint, the behaviour before this decision.

The reply is always read and bound by the declaration as before (ADR 014 §1): the constraint narrows
what the server generates and replaces no check at the boundary. A structured output the author sets
explicitly in the node's options takes precedence over the derived one.

A `format: text` node is never constrained, and `constrain` on it is a configuration error at build
time: its reply is free text, read whole into at most one declared name and parsed by code
downstream. A `format: json` node declaring no name gets the schema of an empty object — exactly what
its binding accepts.

### 2. The constraint crosses the adapter contract
This supersedes the fixed signature of ADR 014 §2: the call gains an optional constraint — the level
and, for `schema`, the schema — and the reply reports what the adapter applied: `schema`, `json`,
`author` or `none`. The member defaults to none and the report to `none`, so an adapter written
against the former contract keeps working and is shown as applying nothing.

The core builds the neutral schema once, when the node is built, so a codec that cannot give its form
is a configuration error at build time, never a failure of the run. The adapter only translates it,
adapting it to its server's dialect where needed. Only the adapter recognizes its own
structured-output key among the node's options, so the precedence of the author's setting is the
adapter's duty, reported as `author`. Each adapter declares on its help surface which levels it
translates.

### 3. The schema never asks for another value than the binding produces
So the level and the machine change how reliable a reply is, never what it means. The schema may
exclude what a codec would only coerce — a fraction the `int` codec truncates — but never admits or
demands a value whose bound type differs from the binding's:

- Each codec declares the form of its value beside the rule that decodes it, defaulting to any
  value: `str` and `Path` a string, `int` an integer, `float` a number, `list`, `set` and `deque` an
  array without typed items, `dict` an object.
- A declaration without a type, and an external codec that declares no form, constrain nothing but
  the name, since the binding takes such a value as given.
- The neutral schema is standard JSON Schema: every declared name a property, the required ones
  listed as required, no undeclared names.
- It carries no description: whether a server shows the schema to the model differs by server, so
  the prompt stays the model's only instruction on every one.

The builder of the schema from the declaration and the codec forms is the one answer-shape generator
ADR 014 §7 requires; a prompt that ever needs the answer's shape consumes it.

### 4. A server short of the protocol is answered by a subclass
A server that speaks the protocol but refuses its structured output is answered by a subclass of the
shipped adapter, not by configuration. The shipped `openai_compatible` keeps the translation into the
request in one overridable place, so such a subclass changes that place and nothing else: it passes
the schema another way, falls back to the JSON-only level, or sends nothing and reports `none`. The
definition stays untouched in every case.

An adapter does not fail a call because it cannot constrain it. A server's refusal stays the
`invalid_request` it was, and its message names the level that was sent beside the server's own
words. `openai_compatible` sends the schema without the strict mode, which a server needing it gets
through such a subclass. A server with no structured output at all is answered as before:
`format: text` and a registered function that parses the reply.

### 5. The call is audited with its constraint
The record of the call (ADR 014 §4, ADR 021) carries the requested and the applied level in its
`details`: names, not values, and their difference is the diagnosis. With `record: true` the schema
sent is written as the artifact `<node_id>.schema`, numbered by the visit and the attempt beside the
prompt and the reply, whenever the engine passed one and the prompt is written — including for a call
that failed, where it is the evidence a refusal needs. An adapter that raised instead of answering
leaves neither.

## Alternatives considered

### A. The schema in the node's options, written by the author
Works today with no core change. Rejected: the definition is bound to the OpenAI-compatible protocol,
the schema repeats the declaration and drifts from it, and every shipped definition is edited by hand.

### B. A retry that tells the model why its answer was refused
Works on any server. Rejected here: every refusal costs a call and nothing guarantees the next one,
and it changes the retry loop, the ground of the retry policy of the recovery note.

### C. The answer's shape described in the prompt
Neutral, and the generator exists anyway. Rejected as the answer: it is a request to the model, not a
constraint, and the failure measured is syntactic.

### D. A boolean `constrain`
Simpler. Rejected: the JSON-only level would stay reachable only through the protocol's options,
binding the definition again.

### E. A reserved key in the call options, or the declarations handed to the adapter
The first keeps the signature but has the engine write where it reads nothing, and can collide with
the author's key. The second lets each adapter build its own schema, so the codec mapping is written
again per adapter and an external codec has none. Rejected both, with a second adapter method that
would be two entry points for one call.

### F. A ceiling of the server's level in the provider block
A sixth provider key, or an adapter option, capping the level a machine's server accepts, with the
engine lowering a node's level to it. Rejected: no such server has been observed, and the parameter
would be designed without an example. A probe of the server at load (no such endpoint, no network at
load) and an automatic retry without the constraint on a refusal (a hidden second call that can mask
a real request error) were rejected with it, as was a new error class for a refused constraint, which
cannot be told reliably from another bad request.

### G. An untyped declaration constrained to a string
Fixes the digest with no edit. Rejected: the schema would be narrower than the binding, so the type
of a value would depend on the level and the machine with no trace saying why. The digest declares
`"type": "str"` instead.

### H. The schema left out of the audit
It can be rebuilt from the definition. Rejected: a codec's form is code, possibly external, and
changes between versions. The schema in the report's node as built (an extension of ADR 022, read
from the state rather than from what was sent) and the adapter's request body as an artifact (the
protocol's payload belongs to the adapter) were rejected with it.

## Consequences
- Every `format: json` node on an adapter that translates is constrained by default, with no edit to
  its definition; `constrain: none` restores the former behaviour.
- The codec contract gains a form of value; an external codec without one still works, unconstrained.
- The adapter contract gains a member in each direction; an adapter written against the former one
  is unaffected and reports `none`.
- An optional declared name under a server's strict mode is not expressible as the strict dialect
  asks; reading a null as absent in the binding is left open until an adapter needs the strict mode.
- A refused constraint is an `invalid_request` the operator answers with a subclass of the adapter.

## Related ADRs
- Supersedes: ADR 014 §2, the fixed signature of the adapter call.
- Depends on: ADR 013 (the answer declaration), ADR 014 (the `llm` action and the adapter contract),
  ADR 017 (the visit and attempt ordinals of the artifact name), ADR 021 (the record of the call).
- Touches: ADR 019 (Draft; the value form each codec declares, which this decision delivers first),
  ADR 023 (the digest, whose declarations gain their type).

## Implementation notes
- Implementation branch: `feature/adr_024-answer-constraint`, merged into `development` on 2026-11-28.
- The live evidence of the Consumer section: the digest on `ministral-3-3b` and `qwen3-4b-2507`
  (sessions `2026-11-28-investigation-2` and `2026-11-28-documentation-1`, the latter on a remote
  model server with a second model), no call failing on invalid JSON where `ministral-3-3b` had failed
  every time; `reorganize-folder` on a remote model server (session `2026-11-28-investigation-3`), 397
  of 397 classifications and a decision of 11.6k tokens keeping the declared shape.
- At the freeze ADR 014 gained the link to this decision in its Related ADRs.
- The first server short of the protocol was found during the implementation: LM Studio answers a
  `json_object` response format with a 400 (`'response_format.type' must be 'json_schema' or
  'text'`) and accepts a `json_schema` of any object. `lmstudio` overrides the one translation of §4
  for the `json` level and nothing else, which is the recipe the decision names, measured.
- The schema a call carries is a copy of the node's own, so an adapter adapting it in place reaches
  neither the next call nor the audit.

## Change log
- 2026-11-28: opened in session `2026-11-28-architecture-2` from the note
  `2026-11-28-answer-declaration-as-structured-output`, with its six decisions, and moved to
  Implementing.
- 2026-11-28: amended in session `2026-11-28-implementation-7`: §3 states the rule as no other value
  than the binding produces, since the `int` form excludes a fraction its codec would truncate; §5
  writes the schema wherever the prompt is written, so an adapter that raised leaves neither.
- 2026-11-28: Accepted on `development` once the live evidence of the Consumer section was in.
