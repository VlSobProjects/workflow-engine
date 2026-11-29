# Session 2026-11-29-maintenance-2

## Type
maintenance

## Goal
Make the published showcase read as an introduction for a visitor who has never seen the engine: what
it is, how a run went, what it delivered, with the details one link away.

## Completion criteria
- The start page says what the engine is in plain words and shows a real run step by step.
- Every demonstration has a page of its own with the process, the result and the links to the full
  record; the three digests on the same input stand side by side.
- The pages work at phone width and in both colour schemes, and hold nothing loaded from elsewhere.
- Every address published before keeps working.
- `uv run ruff check .` and `uv run pytest` pass; the pages are checked in a browser.

## Scope boundaries
- No change to the engine or to a shipped definition; the readability fixes of the run report are
  session `2026-11-29-implementation-6`.
- No new example joining a model and a person; `approve-and-copy` stays as it is.
- Pushing the branch and running the two publishing workflows are the owner's.

## Status
`completed`

## Result
- `.github/scripts/pages_index.py` is rewritten. It reads the fact model embedded in every published
  run report and computes the visitor's layer from it: the steps of a run in order, each marked as
  done by code, a model or a person, the time each took, the models and the token counts. The engine
  is unchanged.
- The start page: one paragraph and four points in plain words, a run of the judged digest that can
  be played step by step with a dialog per step, a tile per demonstration that opens a preview, the
  latest digest runs, the command that runs an example locally, and the commit in one footer line.
- After the owner's review of the live pages: every page plays its runs, not the start page alone.
  The start page switches between one run of every demonstration; `digest/` between the three ways;
  `approve-and-copy/` between the approved and the rejected run; the page of one digest run plays
  that run. One dialog of a step serves every run of a page and links to that run's report.
- The published digest runs, on the start page and on `digest/`, are listed as cards of the same
  make as the ways compared above them: the way, the day, the title, the goal, the steps, the
  numbers, the pages and the addresses.
- A page per demonstration: `digest/` shows the stages, the three ways on the same pages and goal
  side by side with their steps, model calls and time, the opening of the result, then every run;
  `folder-inventory-to-csv/` and `approve-and-copy/` are new. `digest/<run>/` stays the page of one
  run. No earlier address moved, and no report, deliverable or record of a run is rewritten.
- `approve-and-copy` is one story with its states. The question shown is the one the paused run
  published; the visitor's answer shows the path a real run took. `demo.yml` gains a third run
  answered `rejected`, so the rejection shown is a run as well; without it the page offers no
  rejection.
- The texts a report does not hold — a line of purpose, the stages, a sentence per node — are in
  `.github/scripts/showcase_texts.json`, keyed by flow and node. A flow or node without a text shows
  its identifier.
- The pages load nothing from another host, follow the colour scheme of the reader, and read
  complete with scripts off.
- `tests/test_pages_index.py` covers the metrics read from a report, the grouping of the three ways,
  the fallback without texts, the pages written and the addresses left alone;
  `tests/browser/test_showcase_site.py` checks the start page at phone width in the opt-in browser
  suite.
- `README.md` names the demonstrations and the digests page.
- Verified on the integration branch: `uv run ruff check .` clean on the committed tree,
  `uv run pytest` 1257 passed, `uv run --group browser pytest -m browser` 45 passed; the site built
  locally from the published branch and checked in Chromium at 1280 and 400 px, light and dark.
- The desk letter EX-52 (2026-11-27, showcase reports: proposals for a clearer demonstration page and
  a report for two audiences) is answered by a draft on the desk.

## Decisions
1. **The visitor's layer is built by the site generator, not by the engine's report.** Not taken: a
   summary layer or a second view inside the report, which changes frozen ADR 022; kept as the note
   `2026-11-29-report-view-for-a-first-time-reader`.
2. **The visitor's texts live beside the generator.** Not taken: a description field in the workflow
   definition, a change of the definition format.
3. **A preview dialog and a page for every demonstration.** A dialog has no address and reads badly
   on a phone; the page is what a link points to.
4. **The scenario joining a model and a person is not built now**; the owner wants it designed as a
   whole. Kept as the note `2026-11-29-model-and-person-in-one-workflow`.
5. **Stages name the role of a model, judge or writer, not its size**, because a run may name other
   models.

## Open questions
- The reports of the three published digest runs keep the earlier viewer, wider than a phone: a
  digest run is not reproduced, so its report changes only with a new run. The reports of the
  examples without a model were rewritten by the `Demonstration` run.
- Three tests of `tests/test_help_contract.py` fail on Python 3.14, where the path class has another
  full name; found in a fresh environment, not part of this work.
- Whether a reader new to the engine answers the three questions of EX-52 after thirty seconds on
  the start page is not measured.

## Next steps
1. Done on 2026-11-29: `development` pushed and `Demonstration` run twice; the showcase, the rejected
   run, the playable runs on every page and the cards of the digest runs are live, and the owner's
   review is closed.
2. **The letters of `llm-test-bench`, landed** (a documentation session on the exchange desk). Five
   released letters addressed to this project have not landed: EX-39 (2026-11-19, the value written
   at every visit of a node stays readable after the session), EX-48 (2026-11-27, the state at the
   entry of a visit is what a step tested alone takes), EX-49 (2026-11-27, ADR 002 and ADR 016 are
   relied on, the definition kept, the pin at a commit), EX-50 (2026-11-27, the adapter returns the
   facts of the model that answered) and EX-51 (2026-11-27, the engine reports the resolved
   definition of the process it runs). Each is read against this project and its `What it changed`
   filled; what a letter asks of the engine becomes a note, a scenario or an ADR under the usual
   rules. The same session lands the two other released letters that wait: EX-46 (2026-11-23, from
   `JobSearch`: a new consumer proposed, mailbox triage into a task database with code, a local
   model and a subscription-backed model in one run) and EX-47 (2026-11-27, from
   `payment-reconciliation`: it joins the desk, the eight rules in force).
3. **`llm-test-bench` told what was tested and what was fixed** (the same session, a `draft` the
   owner releases): the points session `2026-11-29-documentation-2` lists for every letter — what
   changed in the engine, in the content package and in the examples, and what the testing taught —
   and what this session adds: the facts every published report embeds, from which the steps, the
   time and the model calls of a run are computed without the engine.
4. **The process by which `llm-test-bench` tests workflows and single steps, designed** (an
   architecture session, after the letters). `llm-test-bench` takes over the testing of workflows
   and of single steps; the process is thought through from the live tests of the digest cycle
   (sessions `2026-11-28-investigation-1` to `-4`, `2026-11-29-investigation-1`): who runs what and
   on which host, what a test of one step takes from the engine and what it reads back, how a judge
   or a claim check is trusted, where a measurement is recorded, and what of it the engine owes as a
   published surface. Its inputs are the landed letters and the registry of live measurements in
   `examples/README.md`.
5. The other consumers the desk lists told what changed, one letter per addressee.

## References
- Branch: `chore/showcase-presentable` (with `chore/showcase-site` merged into it); after the
  owner's review `chore/showcase-player-everywhere` and `chore/showcase-run-cards`
- Related: ADR 022, ADR 023; EX-52; sessions `2026-11-29-maintenance-1`,
  `2026-11-29-documentation-2`, `2026-11-29-implementation-6`
- Added: `.github/scripts/showcase_texts.json`, `.github/scripts/showcase.css`,
  `.github/scripts/showcase.js`, `.github/scripts/showcase_icons.svg`,
  `tests/browser/test_showcase_site.py`,
  `docs/architecture/notes/2026-11-29-report-view-for-a-first-time-reader.md`,
  `docs/architecture/notes/2026-11-29-model-and-person-in-one-workflow.md`
- Changed: `.github/scripts/pages_index.py`, `.github/workflows/demo.yml`, `README.md`,
  `tests/test_pages_index.py`, `docs/architecture/notes/README.md`
