# A view of the run report for a reader who has never seen the engine

- **Date:** 2026-11-29
- **Trigger:** the desk letter EX-52 (2026-11-27, showcase reports: proposals for a clearer
  demonstration page and a report for two audiences), read in session `2026-11-29-maintenance-2`,
  which built the visitor's layer in the site generator and left the engine's report as it is.
- **Status:** `open`
- **Affected:** ADR 022 (the run report: its fact model and its embedded viewer), ADR 011 (the
  definition format, if a description field is added), ADR 021 (the node records the timings come
  from), the note `2026-11-21-run-report-and-public-showcase`

## The observation

The report of ADR 022 serves the reader who runs or debugs a workflow. A reader who opens it from a
CV or a slide has thirty seconds and does not know the words session, node or resume. The letter
names two audiences and asks for one session record with two renderings.

Session `2026-11-29-maintenance-2` gave the second audience its pages outside the engine: the site
generator of the public showcase reads the fact model embedded in every published report and writes a
start page and a page per demonstration — a strip of the run's steps coloured by who did each step
(code, a model, a person), the time split between code and model, a playable walk through the steps,
the result shown in place. The texts a visitor needs and the report does not hold — one line of
purpose, the names of the stages, a plain sentence per node — are kept in a file beside the
generator.

That answers the showcase and nobody else. A consumer of the engine who publishes its own runs gets
the detailed report only.

## The idea

The engine's report gains a view for the first-time reader, from the same fact model:

- what the run did, in one or two plain sentences, and the outcome first: the deliverables with a
  preview in place;
- the steps marked by who did them — code, model, person — on the graph and on the path;
- the set-up steps folded into one block on the drawn graph;
- where the time went, one bar per step;
- a replay: the taken path stepped through with the arrow keys, one step shown large, for a screen
  share with no network and no model;
- a static export of the graph and of a one-page summary, for a slide or a post.

## Competing options

- **The layer stays outside the engine** (taken for now): no change to a frozen ADR, the showcase is
  served; every other publisher rebuilds it, and the visitor's texts live beside one site.
- **A summary layer on top of the current report**, scrolled past by the debugging reader: one
  document, one address; the viewer grows, and the two readers share one page that suits neither
  fully.
- **A second view of the same fact model** (`report --view story`, or a switch inside the viewer):
  each reader gets a page built for them; two viewers to keep in step with one model.

Either engine option supersedes or amends ADR 022 and is an ADR of its own.

## Open questions

- Where the plain-language texts come from. A `description` of the workflow and of a node in the
  definition makes them travel with the definition and reach every report, and is a change of the
  definition format; a file beside the publisher keeps the format closed and the texts out of the
  report.
- Whether the kind of a step — code, model, person — is already a fact of the model (the action type
  of a visit is) or needs a declared category once actions beyond `function`, `llm` and `ask` exist.
- Whether replay and export belong to the report at all, or to a presentation tool that reads the
  fact model.
- Which consumer besides the showcase asks for it.
