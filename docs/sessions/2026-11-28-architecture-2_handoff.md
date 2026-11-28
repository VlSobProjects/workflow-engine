# Session 2026-11-28-architecture-2

## Type
architecture

## Goal
Decide whether and how the answer declaration of an `llm` node becomes the structured output of the
model server, and capture the decision as a Draft ADR.

## Completion criteria
- Each open question of the note `2026-11-28-answer-declaration-as-structured-output` is settled
  with its alternatives and trade-offs, or recorded as open with its reason.
- A Draft ADR is opened on `development` with its registry row, naming its consumer and the part of
  ADR 014 it changes, or the session records why no ADR is opened.
- The note's `Status` and `Affected` reflect the outcome.

## Scope boundaries
- No code change: implementation belongs to its own session and branch.
- ADR 023 and its branch are not touched.
- The live run and the remote run are not repeated here.

## Status
`completed`

## Result
- The six open questions of the note were settled as decisions 1 to 6 below, each with its
  alternatives.
- ADR 024 was opened with its registry row and moved to Implementing on
  `feature/adr_024-answer-constraint`, since no question needs evidence from code; it supersedes the
  fixed adapter signature of ADR 014 §2.
- `reorganize-folder` lists ADR 024 in the scenario registry and in its walkthrough.
- The note is `promoted` → ADR 024.

## Decisions
1. **The engine derives the constraint of a `format: json` reply from the answer declaration, and the
   adapter translates it into the structured output of its protocol**, so a definition stays neutral
   to the adapter. Three conditions belong to the decision:
   - the reply is always parsed and bound by the declaration as today: the constraint narrows what
     the server generates and replaces no check at the boundary;
   - a structured output the author sets explicitly in the node's options takes precedence;
   - a node chooses the level with `constrain: schema | json | none`, default `schema`: the declared
     names and types, any valid JSON object, or no constraint. A `format: text` node is never
     constrained: its reply is free text, read whole into one declared name and parsed by code
     downstream.

   Not taken: the schema written by the author in the node's options (binds the definition to one
   protocol and duplicates the declaration), a retry telling the model why its answer was refused
   (calls added, nothing guaranteed; the retry policy's ground), one `format: text` call per name
   (an author's choice of template, not architecture), the answer's shape described in the prompt (a
   request, not a constraint), a boolean `constrain` (leaves the JSON-only level to the protocol's
   options).
2. **The constraint crosses the adapter contract as an optional member of the call**, and the reply
   reports what the adapter applied: `schema`, `json`, `author` or `none`. The core builds the
   neutral schema, a subset of JSON Schema, once when the node is built, so a codec that cannot give
   its form is a configuration error at build time; the adapter only translates it into its
   protocol, adapting it to the server's dialect where needed. Only the adapter recognizes its own
   structured-output key among the node's options, so the precedence of the author's setting is the
   adapter's duty, reported as `author`. The member defaults to none and the report to `none`, so an
   adapter written against the old contract keeps working and is shown as applying nothing.
   Not taken: a reserved key in the options (the engine would write where it reads nothing, and the
   key could collide with the author's), the declarations handed to the adapter (the codec mapping
   rewritten per adapter, and nothing for an external codec), a second adapter method (two entry
   points for one call).
3. **A server that accepts the protocol but not its structured output is answered by a subclass of the
   shipped adapter, not by configuration**: no case has been observed, and a parameter designed
   without one would guess at it. Two duties make the subclass simple:
   - the shipped `openai_compatible` adapter keeps the translation of the constraint into the request
     in one overridable place, so a subclass for such a server changes that place and nothing else —
     passes the schema another way, falls back to the JSON-only level, or sends nothing and reports
     `none`; the definition stays untouched in every case;
   - a refusal is diagnosable at once: the adapter does not fail a call because it cannot constrain
     it, a server's refusal stays the `invalid_request` it is today, and its message and the record
     of the call name the level that was sent, beside the server's own words.

   A server with no structured output at all is answered as today: `format: text` and a registered
   function that parses the reply. Each adapter declares on its help surface which levels it
   translates.
   Not taken: a ceiling of the server's level as a sixth key of the provider block (a contract change
   for a case never seen), the same ceiling inside the adapter's options (a parameter guessed without
   an example), a probe of the server at load (no such endpoint, and no network at load), an
   automatic retry without the constraint on a refusal (a hidden second call that can mask a real
   request error), a new error class for a refused constraint (the refusal cannot be told reliably
   from another bad request).
4. **The schema never says more than the binding accepts**, so the level of `constrain` and the
   machine change how reliable a reply is, never what it means:
   - each codec declares the form of its value beside the rule that decodes it, defaulting to any
     value: `str` and `Path` a string, `int` an integer, `float` a number, `list`, `set` and `deque`
     an array without typed items, `dict` an object; the builder of the schema from the declaration
     and these forms is the one answer-shape generator ADR 014 §7 requires;
   - a declaration without a type and an external codec without a declared form constrain nothing
     but the name, since the binding takes such a value as given; the digest gains `"type": "str"`
     on its answer declarations to keep the constraint measured in session
     `2026-11-28-investigation-1`;
   - the neutral schema is standard JSON Schema: every declared name a property, the required ones
     listed as required, no undeclared names; `openai_compatible` sends it without the strict mode,
     which a server needing it gets through a subclass under decision 3;
   - the schema carries no description: whether a server shows the schema to the model differs by
     server, so the prompt stays the model's only instruction on every one.

   Not taken: a table of forms in the `llm` action (closed to external codecs, a second assembly of
   the answer's shape), the form as registration metadata (help metadata would carry behaviour), an
   untyped declaration constrained to a string (the schema narrower than the binding, so a value's
   type would depend on the level and the machine), the same strictness in the shared binding (a
   change to ADR 013 and ADR 014 outside this decision), optional names as nullable with the nulls
   removed from the reply (the adapter would rewrite the raw reply), a null read as absent by the
   binding (deferred until an adapter needs the strict mode).
5. **A `format: text` node is never constrained, and `constrain` on it is a configuration error at
   build time**, as a second declared name on such a node already is: an author who writes it expects
   what will not happen. A `format: json` node declaring no name gets the schema of an empty object,
   exactly what its binding accepts; a raw JSON reply without a declaration is a `format: text` node.
   Not taken: the text wrapped in an object (changes what the model writes and what the reply
   artifact holds), `constrain: none` allowed on a text node (two ways to say nothing), the key
   ignored on a text node (a misunderstanding found only in the model's behaviour).
6. **The record of a call carries the requested and the applied level, and `record: true` writes the
   schema sent as an artifact**: the two levels are names, not values, and their difference is the
   diagnosis — an adapter written against the old contract reports `none`, which alone could not
   tell whether a constraint was asked for. The schema is written as `<node_id>.schema`, numbered by
   the visit and the attempt beside the prompt and the reply, whenever the engine passed one,
   including for a call that failed, where it is the evidence a refusal needs. No schema is written
   for the JSON-only level, and the author's own setting is already in the definition.
   Not taken: the schema left to be rebuilt from the definition (a codec's form is code, possibly
   external, and changes between versions), the schema in the node as built of the report (an
   extension of ADR 022 outside this decision, read from the state rather than from what was sent),
   the adapter's request body as an artifact (the protocol's payload belongs to the adapter).

7. **ADR 024 is a new decision that supersedes ADR 014 §2 in part and extends §1 and §4**, with
   `reorganize-folder` as its scenario now and the digest joining when ADR 023 registers it; it moves
   to Implementing in this session. Not taken: a full superseding of ADR 014 (the whole decision
   rewritten for one sentence), an edit of ADR 014 in place (frozen), waiting for the digest's
   registration (rule 11 asks for the scenario from Draft on).

## Open questions
- A null read as absent by the binding, for an optional name under a server's strict mode: left until
  an adapter needs the strict mode (ADR 024, Consequences).

## Next steps
1. The implementation of ADR 024 on `feature/adr_024-answer-constraint`, its merge into
   `development`, and `development` merged into `feature/adr_023-shipped-content-components` with
   `"type": "str"` on the digest's answer declarations.
2. The live run of both digest definitions repeated on `ministral-3-3b` and `qwen3-4b-2507`, no hint
   in the prompts, and `reorganize-folder` on a local model: the freeze-gate evidence of ADR 024.
3. The remote run, starting from the settled process.

## References
- Branch: `development`
- Note: `docs/architecture/notes/2026-11-28-answer-declaration-as-structured-output.md`, brought over
  from `feature/adr_023-shipped-content-components`, where session `2026-11-28-investigation-1`
  added it
- Added: `docs/adr/adr-024-answer-constraint-of-a-model-reply.md`
- Changed: `docs/adr/README.md`, `docs/architecture/scenarios/README.md`,
  `examples/reorganize-folder.md`, the note above
- Related: ADR 013, ADR 014, ADR 017, ADR 019, ADR 021, ADR 023; session
  `2026-11-28-investigation-1`
