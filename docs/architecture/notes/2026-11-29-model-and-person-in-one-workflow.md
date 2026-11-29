# A shipped example where a model and a person work in one run

- **Date:** 2026-11-29
- **Trigger:** planning the public showcase in session `2026-11-29-maintenance-2`: the strip of a
  run's steps is coloured by who did each step, and no shipped example has all three colours.
- **Status:** `open`
- **Affected:** ADR 013 (the `ask` node), ADR 014 (the `llm` node), ADR 015 and ADR 016 (what a
  question can compute and show), ADR 023 (the content components), `examples/`,
  `docs/architecture/scenarios/`, the note `2026-11-29-report-view-for-a-first-time-reader`

## The observation

The engine's claim is three kinds of step in one process: code does the work, a model is called where
judgment is needed, a person decides where a decision is theirs. The shipped examples show them in
pairs. `approve-and-copy` is code and a person, and its stake is small: whether one file may be
copied. The digests and `reorganize-folder` are code and a model, and no step waits for anyone. A
reader of the showcase sees the pause and the model on different pages and has to take their
combination on trust.

The owner's decision in the session: `approve-and-copy` stays on the showcase as it is, and the
scenario that joins a model and a person is thought through as a whole before anything is built.

## Competing options

- **`approve-and-copy` answered by a real person**: no new definition, one local run. The stake stays
  small and no model is in the run.
- **A digest with an editor**: the judged digest stops before the PDF is written and shows the
  person the title, the opening and the entries; the answer publishes, sends the draft back with a
  remark the model rewrites from, or rejects. A recognisable pattern — the model proposes, the person
  approves, code executes — and all three kinds of step in one strip. It costs a new definition with
  a bounded revision loop, its tests and walkthrough, and live runs only the owner can answer.
- **The pause and the answer in CI**: one started workflow stops on the question, a second one
  carries the answer and continues the same session. It needs the session kept between two workflow
  runs and the model server reachable at both moments.
- **A scenario designed from the decision backwards**: start from a decision a person would not
  delegate — what is published, what is deleted, what is sent — and choose the model's work to
  prepare exactly that decision, instead of adding a question to an example that exists.

## Open questions

- What the person decides, and why a reader believes a model should not decide it.
- How much a question can show: the presentation fields of `ask` interpolate parameters (ADR 016);
  whether a draft of several paragraphs reads well there, or the draft is an artifact the question
  points to.
- Whether a remark of the person feeding the next model call needs anything the components lack.
- How a run that waits for a person is published: it cannot run unattended in CI, so its pages come
  from a session carried in from outside, and the real waiting time — a run stopped in the evening and
  answered in the morning — is part of what the page shows.
- Whether the rejected and the revised paths are published as states of one story.
