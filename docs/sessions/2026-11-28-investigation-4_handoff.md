# Session 2026-11-28-investigation-4

## Type
investigation

## Goal
Tune the nodes of the documentation digest live on pages of different structure and for different
collection goals, with different models on its nodes, and check the texts of the reports.

## Completion criteria
- Four pages of different structure are digested live, each for one or two collection goals.
- A variant that decides on every section separately is compared with the current single-call
  `PLAN` of the headings-first digest, in quality and in time.
- At least one assignment of models to nodes is found and measured, the cost of a model swap
  included.
- Every report is checked against three rules: it states only what the page states, it covers the
  goal, and it does not mix the goal's wording into the page's content.
- The findings are recorded, each with its answer or its next step.

## Scope boundaries
- No change to the engine code or to the shipped templates.
- Trial variants of the definitions, their configuration, sessions and results stay outside the
  repository.
- What proves better goes into the shipped templates in a separate implementation session.

## Status
`completed`

## Result
- Four pages of different structure (a long library reference, release notes, an engineering blog
  post, a manual page whose sections are preformatted text) were digested live for two collection
  goals: API changes and incompatibilities (A), and requirements, limits and error conditions (B).
  The input `topic` became `goal` and every prompt was rewritten around it. Every run went to the
  remote model server over its IPv4 address, with reasoning switched off on every node.
- Variants, all built from existing components with the engine unchanged:
  - `plan`: the shipped single-call `PLAN` over the outline.
  - `judge`: one yes/no call per section, given the section's text, the chosen sections then
    summarized in one call.
  - `2p`: either of the two in two phases, selection over all pages first and summaries after, so
    the models switch once per run.
  - `refine`: the chosen sections read one by one, each call rewriting the text collected so far.
- Selection, measured for goal A as the share of the sections carrying change markers that the step
  chose, over the four pages (8, 10, 3 and 3 such sections):
  - `PLAN` chose 0 of 8 on the library reference with the 26B model and reported the page as holding
    nothing for the goal, the worst outcome measured; with the 4B model 2 to 5 of 8. Headings do not
    reveal the change notes inside the sections.
  - `JUDGE` chose 8 of 8, 8 to 9 of 10, 2 to 3 of 3 and 2 to 3 of 3 on every model; the 4B model as
    judge was the best of all assignments.
  - The shipped template, its prompts naming the goal as `topic`, chose 5 of 8, 6 of 10, 2 of 3
    and 3 of 3.
  - `PLAN` is asked for at most eight sections and the judge has no cap; it chose up to 15 sections
    of a page.
  - Goal B has no such marker, so its coverage was judged by reading the reports only.
- Time, four pages:
  - On one 26B model: `plan` 55 to 70 s, `judge` 220 s.
  - 4B selector and 26B worker per page: `plan` 165 s and `judge` 307 s, the cost of swapping the
    models twice a page (seven swaps a run, about 8 s to load the 4B model and 20 to 30 s to load
    the 26B one).
  - The same pair in two phases: one swap a run, `plan` 78 s, `judge` 217 s.
  - On the 4B model alone: `plan` 41 s, `judge` 144 s, its summary calls with prompts up to 25.8k
    tokens faster than the 26B model's.
  - A 4B q4 selector with a 12B worker, and a 4B q4 selector with a 27B worker, stay resident
    together, with no swap.
  - About 65 s of each `judge` run went to function nodes: the per-section loop walks a fixed
    queue of 81 slots per page and parses the page again for every slot.
- Faithfulness: the technical tokens of every report (constants, dotted names, calls, version
  numbers) were matched against the page text; the few unmatched ones, read by hand, were on the
  page in another form. No invented flag, version or error code was found.
- Coverage limit: `judge` hands the worker up to 30k tokens for one page, half of the 64k window,
  and the 200-word entry holds a small part of what the release notes list.
- Goal wording: the 26B model copied the goal word for word into the digest title in every run,
  the 12B model did not; an entry sometimes opened with the goal's wording. A prompt asking for a
  title in the model's own words, tried in the `refine` runs, gave a title of its own.
- `refine` on the 26B model, goal A: 514 s against 220 s for one summary call, 28 rewriting calls,
  the largest prompt 7.9k tokens against 30k. Its entries carry more of the page's names (22, 25,
  5 and 34 technical tokens against 20, 13, 4 and 24), every one on the page. Each rewrite adds and
  none shortens: entries ran to about 330 words against the 300 asked for. The title prompt was
  changed in `COMPOSE` only, so entry titles written by `FINAL` still repeat the goal's wording.
- `refine` with a 4B q4 judge and the dense 27B worker, goal A, both resident: 659 s, its rewriting
  calls 481 s against 322 s on the 26B mixture-of-experts model. Its entries carry the most names
  (24, 44, 5 and 37), but its release-notes entry is one undivided list, its blog entry retells the
  post's motivation, and it states one falsehood: it names `optparse` and `webbrowser` as removed
  modules, read from the list of subsection names inside the section on removals. The token match
  passed it, since every name is on the page.
- Three trial definitions had to be repeated: a deque cannot be created again inside the page loop,
  and their unguarded transitions read the refusal as an empty choice.

## Decisions
1. **A section is chosen by its text, not by its heading**: the per-section judge replaces the
   single outline call, and a small model is enough for it. Not taken: `PLAN` over the outline,
   which misses sections whose headings do not name what they hold and can drop a whole page.
2. **With two models, the digest selects over all pages before it summarizes any**, so the models
   switch once per run. Not taken: a pair that fits the server's memory as the only remedy, which
   ties the template to one server.
3. **The input is a collection goal**, and the prompts name it as the measure; the report is
   checked against the three rules of this session.

## Open questions
- Why the 4B model needed 351 s of prefill for a 30k prompt in session
  `2026-11-28-investigation-3`, while here it read 25.8k tokens in seconds; a model spilled to the
  processor when two did not fit is the likely cause, not measured.
- Whether `refine` is worth more than twice the time: its entries are denser and its prompt stays
  small, but it was measured on one goal and one model only.

## Next steps
1. An implementation session moves the per-section judge, the goal input, the two-phase order and
   the title prompt into a shipped digest template: pages and a goal in, a report and its PDF out,
   a model for every role with a default. The `model` key of an `llm` node is a fixed string, so a
   role is named by a provider entry in the configuration, each with its default model, with no
   engine change; a model given as a run input would need references in `model`, under an ADR.
2. A note on what the judge loop needed and the components lack: a step that writes the section
   numbers of an outline into a parameter, and a deque that can be created again in a loop
   (`init_deque_param` refuses an existing parameter with `param_overwrite_forbidden`; a trial
   definition that left its transition unguarded read the empty queue as a page with no section
   chosen, and three runs had to be repeated).
3. `refine` measured on both goals and with the dense 31B worker, against the single summary call.
4. The silent truncation of an overlong prompt by the model server guarded in the template, since
   `context_overflow` never arrives from it.
5. In-page navigation inside a section (lists of subsection names or links) kept out of what the
   worker reads, or named in its prompt as no statement, since it produced the one false fact.
6. A check of the claims of a report, not only of its names, for the rule that a report states only
   what its page states.
7. The rule against the goal's wording carried into every node that writes a title or an entry, not
   only `COMPOSE`, and a length the refining summary keeps, or an entry without a word limit.

## References
- Branch: `docs/digest-node-tuning`
- Related: ADR 014, ADR 023, ADR 024; session `2026-11-28-investigation-3`
