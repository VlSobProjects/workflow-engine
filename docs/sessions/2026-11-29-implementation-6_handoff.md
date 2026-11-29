# Session 2026-11-29-implementation-6

## Type
implementation

## Goal
Remove what a reader who did not write the engine takes the wrong way in the run report, as the desk
letter EX-52 (2026-11-27, showcase reports) lists it in its section 3.

## Completion criteria
- A type reads by a short name; a function name is not cut in a node box; an error route that was
  declared and not taken carries another mark than a failure; the header names the duration; the
  session identifier leaves the title row; a deliverable in the header is a link; the page reads at
  phone width.
- The fact model and ADR 022 are unchanged.
- `uv run ruff check .`, `uv run pytest` and the browser suite pass.

## Scope boundaries
- The viewer only: no change to the fact model, its schema version or the `report` command.
- No view for a first-time reader inside the report; see session `2026-11-29-maintenance-2`.

## Status
`completed`

## Result
- A type shows its last component (`Path`, `str`, `deque`) with the full name in a tooltip: in the
  codec column, the input labels and the answer fields.
- The function of a node has a line of its own in the box, which is taller; the layout is as it was.
- An error route no visit took is a dashed grey terminal marked `○`; the route a run failed through
  keeps the red `✕`. The list view and the node dialog make the same difference, and the legend names
  both.
- The header says `Duration`, in the unit of its length, where it said `Last event` with an offset in
  milliseconds.
- The session identifier is a fact in the details line; the title row holds the flow and the status.
- A deliverable the run registered links to its row under Artifacts.
- At phone width: a long input path wraps instead of widening the page, the transitions of a node
  stack, the copy button stands beside the command, the checkbox of the path filter stands by its
  label. The last two show at desktop width as well.
- `tests/browser/test_adr022_viewer.py` gains fifteen tests.
- No statement of `README.md`, the overview or a walkthrough was made untrue.
- Verified on Python 3.13: `uv run ruff check .` clean, `uv run pytest` 1249 passed,
  `uv run --group browser pytest -m browser` 44 passed; fresh reports of `folder-inventory-to-csv`,
  of one failed run and of `approve-and-copy` compared before and after at 1280 and 400 px. The new
  tests were not run against the earlier viewer.

## Decisions
1. **A taller node box, not a wider one**, which would shrink the drawing on a narrow screen.
2. **A deliverable links to its row in the report, not to its file.** The model holds the path
   inside the session and not where the document or the export was written, so a link to the file
   would break in every report written elsewhere.

## Open questions
- A link to the deliverable itself needs the model to know where the export stands relative to the
  document: a change of the schema version, and of ADR 022.
- The `end` terminal is drawn as reached in a run that failed before it, the same doubt the error
  routes had.
- The drawn graph is small at phone width; the list view is what reads there.

## Next steps
1. Decide whether the two open points above become a fix or an amendment of ADR 022.

## References
- Branch: `fix/report-viewer-readability`, merged into `chore/showcase-presentable`
- Related: ADR 022; EX-52; session `2026-11-29-maintenance-2`
- Changed: `src/workflow_engine/report/viewer/report.js`,
  `src/workflow_engine/report/viewer/report.css`, `tests/browser/test_adr022_viewer.py`
