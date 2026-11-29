# The state at the entry of every visit, kept for a step tested alone

- **Date:** 2026-11-30
- **Trigger:** session `2026-11-29-documentation-3`, landing the desk letters EX-39 (2026-11-19, the
  value written at every visit of a node stays readable after the session) and EX-48 (2026-11-27,
  the state at the entry of a visit is what a step tested alone takes).
- **Status:** `promoted → ADR 026`
- **Affected:** ADR 021 (the record channel: names, never values), ADR 018 (session read surfaces),
  ADR 017 (the per-node visit cap), ADR 012 (the session record), ADR 011 (artifacts), ADR 007 (the
  command line), `docs/architecture/purpose.md` (a run can be explained and repeated), the scenario
  `model-call-reading` (open decision 4)

## The observation

The state keeps one slot per parameter and the next write replaces it. A record of a visit names the
parameters the visit wrote, never their values. For a node visited more than once — a loop, a retry —
only the last visit can be reconstructed, and a parameter another node wrote later is not what an
earlier visit read. `llm-test-bench` tests one step alone on what the step received in an earlier
session; today it refuses every node visited more than once.

The bench first asked for the values a visit wrote (EX-39). The engine's answer corrected it: a visit
tested alone needs what it read. The bench accepted (EX-48) and widened the request: every node, not
only `llm` nodes, because the engine's own purpose says a run is explained and repeated, and the
inputs of visit *n* of a function node are not journaled at all.

## The direction the owner chose

Alternative A below, with a switch for the session, off by default.

## Alternatives

- **A. A snapshot of the parameters at the entry of a visit, kept as artifacts of the session and
  named by the record of the visit.** The rule of ADR 021 holds: the record carries a name, the
  value lives elsewhere, in the codec form `set-input` accepts. Cost: disk, growing with the number
  of visits; a second place where values live.
- **B. A version of a parameter per write, inside the state.** The state itself answers "what was
  the value at visit *n*". Cost: `StateModel` and every storage backend change, and every reader of
  the state pays for the history.
- **C. Nothing.** The bench keeps refusing a node in a loop. Free, and against the purpose: a run is
  not repeatable step by step.

## The switch

- **Off by default.** A snapshot of the whole state at every visit grows as visits times the size of
  the state. A workflow that walks a queue of page texts would multiply them in every session, not
  only in a session somebody tests. Every kept value is also one more copy of data that must not
  leave its owner.
- **Set for the session, never in the definition.** The bench tests a definition as it runs in
  production and does not edit it. A key on a node would be a second definition.
- **Set at the start and written into the session record.** A resumed session must keep what the
  started one kept, or half of the visits have no snapshot.
- **Its cost.** A session started without it cannot be tested step by step afterwards, and the
  engine has two modes to cover with tests.

## Open questions

1. Whether a snapshot holds the whole state or only the values that changed since the last one,
   addressed by a hash of their content. The second grows with the writes, not with the visits, and
   may leave the switch needed for privacy alone.
2. The name of the switch and where it is given: a flag of `run`, a key of the configuration, or
   both; and how `show-records` shows that a visit has a snapshot.
3. The read surface: a command that prints the entry state of visit *n* of node *x* in the form
   `set-input` or `--input` accepts, or the artifact paths alone.
4. Whether a snapshot is taken at the entry of a visit that pauses and at the entry of its resume.
5. What a storage backend that is not files does with it; artifacts are files of the work directory
   on every backend (ADR 003).
6. Whether the snapshot is a new decision or a supersession of ADR 021.
