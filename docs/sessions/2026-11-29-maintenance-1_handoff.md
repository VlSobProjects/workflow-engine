# Session 2026-11-29-maintenance-1

## Type
maintenance

## Goal
Run a shipped documentation digest from CI with its scenario, pages and goal as inputs, and publish
every run as a page of its own beside the demonstration of roadmap step 17.

## Completion criteria
- A workflow started by hand takes the scenario, the pages, the goal, a label and optional models,
  reads the model server from a repository secret, and publishes the digest as PDF and Markdown and
  the run report of its session.
- Every run keeps its own page; the demonstration of step 17 stays published beside them.
- No input reaches a shell as text, and the server's address is searched for in a run's page before
  it is published.
- The run script and the index pages are checked locally against the model server; `uv run ruff
  check .` and `uv run pytest` pass.

## Scope boundaries
- No change to the engine or to the definitions.
- Setting the secret, pushing the branch and switching the Pages source are the owner's.

## Status
`completed`

## Result
- `.github/workflows/digest.yml` (`Documentation digest`): `workflow_dispatch` with `scenario`
  (`judged`, `refined`, `simple`), `pages`, `goal`, `label`, `judge_model`, `worker_model`. It checks
  out the `gh-pages` branch, or starts it, runs `.github/scripts/digest_run.py`, rewrites the index
  pages with `.github/scripts/pages_index.py` and pushes the branch.
- `digest_run.py` reads every input and the secret `DIGEST_BASE_URL` from the environment, writes the
  configuration with the measured models of session `2026-11-29-investigation-1` and `body_fields`
  switching reasoning off, runs the definition, writes the run report, and keeps
  `digest/<date>-<scenario>[-<label>]/` with `digest.pdf`, `digest.md`, `report.html` and a `run.json`
  of the parameters, the models and the time. A folder that holds the server's host or address is
  removed and the job fails before anything is pushed.
- `pages_index.py` writes the root page — the step 17 examples from `demo.json` and the latest digest
  runs — and `digest/index.html` with every run, newest first, every input escaped.
  Every run also gets `index.html`, its digest rendered from the Markdown subset the digest writes —
  headings, paragraphs, lists, code, emphasis, links — beside its parameters and its files; the
  gallery opens it, the PDF and the run report one link away.
- `.github/workflows/demo.yml` publishes to the same branch instead of deploying a Pages artifact:
  its pages stay at the root, at the addresses they had, and it records them in `demo.json`. Both
  workflows share one concurrency group, so two pushes never race.
- `.gitignore` excludes `.github/scripts/` from its `[Ss]cripts` rule, which is meant for virtual
  environments.
- Checked locally: the run script on one page against the model server, 59 s, its folder written and
  the address absent; the index pages over it. `tests/test_pages_index.py`: both kinds of page
  listed, the newest run first, a script tag in a goal escaped, an empty site.
- `README.md` names the workflow; the roadmap row of step 19 records it.
- The run script's first local check found a defect of the engine — a session whose queue of numbers
  was walked to its end did not load — fixed separately in `fix/param-overwrite-codec`.
- Verified: `uv run ruff check .` clean, `uv run pytest` 1248 passed.
- After the merge: the first runs from CI published the step 17 pages and one judged digest (68 s)
  on `gh-pages`; switching the Pages source started no build, and a push made with the workflow token
  may start none either, so both workflows ask Pages for a build after their push.
- From CI, on the same two database pages and goal: judged 68 s, refined 88 s, whole page 50 s, each
  published as a page of its own; the three rows are in the registry of live measurements.

## Decisions
1. **The site is the `gh-pages` branch, a folder per digest run.** Not taken: a Pages artifact rebuilt
   by every workflow, which keeps only the last digest; the run's files as a workflow artifact, which
   only signed-in readers see and which expires.
2. **The server is a secret, never an input**, so its address is in no run's parameters and no log
   line the workflow writes.

## Open questions
- Whether the first run from CI reaches the model server: the runner has no IPv6, so the secret names
  the server by its IPv4 address, which changes when the server's address does.

## Next steps
1. The owner sets the secret `DIGEST_BASE_URL` (`http://<IPv4>:<port>/v1`) and pushes `development`.
2. `gh workflow run demo.yml --ref development` creates the `gh-pages` branch with the step 17 pages;
   the owner then switches the Pages source to "Deploy from a branch", `gh-pages`, root.
3. `gh workflow run digest.yml --ref development -f scenario=judged -f pages=... -f goal=...` publishes
   the first digest run; its row goes into the registry of live measurements.

## References
- Branch: `chore/digest-pipeline`
- Related: ADR 022, ADR 023; sessions `2026-11-24-maintenance-1`, `2026-11-29-investigation-1`
- Added: `.github/workflows/digest.yml`, `.github/scripts/digest_run.py`,
  `.github/scripts/pages_index.py`, `tests/test_pages_index.py`
- Changed: `.github/workflows/demo.yml`, `.gitignore`, `README.md`, `docs/architecture/roadmap.md`
