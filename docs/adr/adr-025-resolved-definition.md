# ADR 025: The resolved definition of a process

## Status
Accepted

## Active branch
—

## Context

A consumer that keeps evidence of what ran keeps the definition file it passed and its hash. That
identity holds for the file and not for the process the engine builds from it. The engine fills what
the file leaves out — a node's `max_attempts`, the `format` of an `llm` node, an argument a registered
function defaults — and it expands the `validators` shorthand into leading failure transitions. A
default that changes with the engine changes the process under the same file, and nothing published
shows it.

What exists today:

1. No command prints the definition a session runs (ADR 018 records the gap). `JsonStorage` keeps an
   internal serialization of the parsed definition; the scenario `model-call-reading` marks it an
   implementation detail, and a database backend keeps it elsewhere.
2. A default is not declared anywhere. It lives in the constructor of each action and in the signature
   of each registered function, so only a built node knows the value it will run with.
3. The run report (ADR 022) already shows a node as written and as built, with the effective
   transitions and their origin, but a guard is rendered there as text for a reader, not as a form a
   program compares.
4. A component carries no version. The version of the package is the same on every commit between two
   releases, and a consumer may pin the engine by a commit.

The desk letter EX-51 (2026-11-27, the engine reports the resolved definition of the process it runs)
asks for a resolved definition in a declared, versioned form, the same on every storage backend, given
by a command that starts no session and repeated in the result of a run. Session
`2026-11-29-documentation-3` decided to take it as a decision of its own, ahead of the read contract of
the note `2026-11-21-storage-read-contract`.

Constraints:
- The form is built by the engine from the definition and the registries, never from a backend's
  files (ADR 003, ADR 022).
- A session record is immutable (ADR 004).
- Phase 2 is additive: no member of a command result is removed or renamed (ADR 007).

## Consumer

An external program: `llm-test-bench`, in the scenario `model-call-reading`
(`docs/architecture/scenarios/model-call-reading.md`, open decision 1). It reads the form before a
reading to know what it is about to measure, keeps the hash beside every kept run, and tells a change
of the process from a change of the file by comparing the two hashes. The freeze-gate evidence is that
scenario's reading walked through the command line with the command of §3 and the member of §4.

## Decision

### 1. The engine publishes a resolved definition in a versioned form

The resolved definition is a document with a `form_version` of its own and three parts:

- `process` — the identity of the definition and what the engine will run: `schema_version`,
  `flow_id`, `start_node_id`, the `inputs` and the `deliverables` as declared, and every node with its
  action, its effective parameters, `save_as`, `max_attempts`, `max_visits` and its effective
  transitions in order. A transition names its origin (`validators[0]`, `transitions[1]`), its guard,
  its attempts and its target. A guard is given in parts: its kind, its negation, its configuration —
  for a guard function with the defaults of its signature — and for a group its members. The process
  also lists the files the definition names (§6).
- `components` — every registered component the definition names: its kind, its name, whether it is
  core or external, the module that registered it and the distribution that module belongs to, with
  the distribution's name, its version and, where the installer recorded one, the revision it was
  installed from.
- `hash` — the SHA-256 of the canonical JSON of `process`: UTF-8, keys sorted, no insignificant
  whitespace.

A reference (`param.`, `output.`, `artifact.`, `${...}`) stays as written: it is resolved at run time
from data, and the resolved definition describes the process, not a run.

### 2. Effective values come from the built node

The effective parameters of a node are reported by the action the engine built for it, not by a
declaration kept beside the code. An action states the parameters it holds after its constructor
applied the defaults; an action that runs a registered function adds the defaults of that function's
signature for every argument the node does not pass. A default with no JSON form is given in the text
rendering of ADR 016.

An external action that does not state its parameters is reported with its parameters as written, and
the node says so in a `parameters_source` member (`built` or `written`), so a reader never mistakes
the one for the other.

A definition that does not build has no resolved definition: the command answers with the
configuration errors the run would have reported.

### 3. A command of its own, with and without a session

`show-definition` prints the resolved definition:

- `show-definition --workflow-file <file>` resolves a definition file under the given configuration
  and starts no session;
- `show-definition --session-id <id>` resolves the definition a session runs, read through the
  storage contract, so the answer is the same on every backend.

It joins the info command set of ADR 018: exit `0` on success, `4` on a resolution or configuration
error, the form under `--json`, and an operator rendering that names the hash and one line per node.

### 4. A run reports the hash, not the form

The result of `run` and of `resume` gains a `definition` member: `form_version`, `hash` — resolved by
this call — `hash_at_start` and `form_version_at_start`. The full form is one command away and is not
repeated in every result.

The hash resolved when the session is created is written into the session record with its
`form_version`. A later call that resolves another hash continues: it reports both, and the session
journal gains an event naming the two hashes at every such call. Hashes taken over two versions of
the form are reported and not compared. A session created before this decision reports
`hash_at_start` as null.

### 5. The hash covers the process, not the components

The components stand beside the hash. A consumer that pins the engine by a commit would otherwise see
the identity move with every pin, and could again not tell a changed process from a changed build.
The two facts answer two questions and are published as two facts: the hash says whether the process
is the same, the components say which code runs it.

### 6. The files a definition names are part of the process

A template file named by a parameter is part of what runs: editing it changes the process under an
unchanged definition file. A component declares which of its parameters name a file of the
definition, and the process lists each such file — the node, the parameter, the path as written —
with the hash of its text, so the hash of the process moves when the file does. The hash is taken
over the text as a function reads it, not over the bytes, so the line ends of a checkout do not make
two processes of one.

A path that is not known before a run is listed without a hash and says why: it is a reference, the
file is missing, or the path is relative and the session records no definition directory.

## Alternatives considered

### H. The files outside the hash
The process would be the definition alone, and the form smaller. Rejected by the owner: a template
edited under an unchanged definition file would keep the hash, the very case the hash exists to
show.

### A. Defaults declared in the help metadata
The parameter documentation of ADR 009 gains a default, and the form is the definition as written
plus the declared defaults. No action changes. Rejected: a second statement of a default beside the
code that applies it, free to drift, and the drift is exactly the change this decision exists to
show.

### B. No defaults: the parsed definition with the expanded transitions
The least work. Rejected: the consumer's own example — a new field filled with a default after the
pin moved — stays invisible.

### C. A hash alone in the result of a run
Gives the identity and explains nothing about what changed. Rejected as the whole answer; kept as §4,
beside the command that prints the form.

### D. With the whole read contract, when the database backends come
Cheaper now. Rejected by the owner in `2026-11-29-documentation-3`: the consumer cannot tell a change
of the engine from a change of the definition until then.

### E. The full form in every run result
What EX-51 asks literally. Rejected: every result grows by the size of the definition, dozens of nodes
for a shipped digest, to carry a fact the hash carries.

### F. One hash over the process and the components, or two hashes
One hash moves with every commit a consumer pins; two hashes are two identities to version and
explain. Rejected for §5: the components are facts to read, not an identity.

### G. A resume that refuses a changed resolution
Strict repeatability. Rejected: an upgrade of the engine would end every session paused at a
question, and a flag to pass the refusal would be needed at once.

## Consequences

- Enables: a consumer tells a change of the process from a change of the file; a definition is checked
  for building without a session; the definition a session runs has a read surface on every backend.
- Costs: two methods on the action contract and their implementation in the six core actions; a
  structured form of a guard; a marker for an argument that names a file; one info command; one member
  of two command results; two members of the session record; one journal event; a published form the
  engine versions from then on.
- Closes off: reading a backend's serialization of the definition as evidence.
- Does not show: a change in the code of a function whose parameters stayed the same. The revision of
  the distribution is the only trace of it, and only where the installer recorded one.

## Related ADRs
- Depends on: ADR 002 (transitions and the `validators` expansion), ADR 004 (the session record),
  ADR 005 (registration, the source of a component), ADR 007 (the command result), ADR 018 (the info
  command set).
- Touches: ADR 009 (the help surface, which stays the description of a component, not of a process),
  ADR 012 (`inputs`), ADR 022 (the report builds its own rendering of a built node and is not
  changed).

## Implementation notes
- Implementation branch: `feature/adr_025-resolved-definition`, merged into `development` on 2026-11-30.
- The action contract gained two methods rather than one: `effective_parameters()` for what the
  action holds, and `function_executors()` for the registered functions it runs, from which the
  builder reads the effective arguments, the files and the components of each function alike.
- An argument names a file by a `DefinitionFile()` marker in its `Annotated` hint. The two template
  functions of ADR 020 carry it; no other core or shipped component reads a file of the definition.
- The revision of a distribution is read from the `direct_url.json` an installer leaves. An
  installation in place lists no package of its own in the package index, so a module of it is
  matched to its distribution by the source directory that file records; such an installation has no
  revision. A revision for an installation from a version control address was not observed in this
  session: the engine's own environment is installed in place.
- The evidence of the Consumer section: the reading of `model-call-reading` walked through the
  command line in session `2026-11-30-implementation-1`, on a definition of one `llm` node under the
  `fake` adapter. `show-definition --workflow-file` answered with no session created and reported
  the defaults the file leaves out (`constrain: schema`); the hash of the process differed from the
  hash of the file, `run` reported the same hash as resolved before it and as the session started
  under, `show-definition --session-id` returned the same form, and a definition with an unknown
  `format` was refused with exit code `4` naming its node.
- A provider adapter is not a component of the form: a node names a provider, and which adapter
  answers for the name is the configuration's, not the definition's.

## Change log
- 2026-11-30: Accepted on `development` at the merge, with the evidence of the Consumer section in the
  implementation notes.
- 2026-11-30: amended in session `2026-11-30-implementation-1`. §6 added on the owner's decision that
  the files a definition names enter the hash, with alternative H; §1 states the guard form as built;
  §4 adds `form_version_at_start` and says hashes of two form versions are not compared, and that the
  event is journaled at every call that resolves another hash; the costs name the second method of
  the action contract and the marker.
- 2026-11-30: opened in session `2026-11-30-architecture-1` from the resolved-definition section of
  the note `2026-11-21-storage-read-contract`, with the owner's four decisions: effective values from
  the built node, the hash over the process alone, the hash in the run result, and a resume that
  reports both hashes.
