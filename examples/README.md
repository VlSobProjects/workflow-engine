# Example workflows

The workflow templates shipped with the engine. Each is a definition the test suite runs end to end,
and each has its own walkthrough beside it.

| Template | What it does | Waits for an answer | Walkthrough |
| --- | --- | --- | --- |
| `folder-inventory-to-csv.json` | Walks a folder tree and writes a CSV inventory of the files it finds | no | [folder-inventory-to-csv.md](folder-inventory-to-csv.md) |
| `flatten-copy-tree.json` | Copies every file of a tree into one flat directory and reports what it copied | no | [flatten-copy-tree.md](flatten-copy-tree.md) |
| `approve-and-copy.json` | Asks for a decision, and copies the file only if the answer approves it | yes | [approve-and-copy.md](approve-and-copy.md) |
| `reorganize-folder.json` | Audits a folder tree — hashes, duplicate groups, a category per file — and delivers a reorganization plan as prose and as a moves dictionary | no | [reorganize-folder.md](reorganize-folder.md) |
| `documentation-digest.json` | Fetches a list of public pages, has a model collect from each what serves a goal, and delivers one PDF of an entry per page under a title and an opening the model writes | no | [documentation-digest.md](documentation-digest.md) |
| `support-ticket-triage.json` | Reads requests to a support desk and names the ticket each is about: a model reads, code confirms the identifier it named against the messages and the list of known tickets, a model that asks for more is given the next earlier message, and a request left undecided is handed to a person with the reason | no | [support-ticket-triage.md](support-ticket-triage.md) |

`folder-inventory-to-csv` ships in three named variants beside the base definition. A variant is a
run of its own, not a mode of one file, and the three are covered by the one walkthrough of the
template they vary — the "Variants" section of
[folder-inventory-to-csv.md](folder-inventory-to-csv.md):

| Variant | What it adds |
| --- | --- |
| `folder-inventory-to-csv-described.json` | A `Description` column a model writes for the file formats the input lists |
| `folder-inventory-to-csv-tiered.json` | The same, and a second model composing an optimization proposal over the finished table |
| `folder-inventory-to-csv-chunked.json` | The same, and the split-and-accumulate branch for a file the model refuses as too large |

`documentation-digest` ships two variants, covered by "The two-phase variants" section of
[documentation-digest.md](documentation-digest.md):

| Variant | What it adds |
| --- | --- |
| `documentation-digest-judged.json` | A judge model deciding on every section of every page by its text before any summary, then one summary call per page over the chosen sections, a page that holds nothing for the goal left out |
| `documentation-digest-refined.json` | The same selection, then the chosen sections read one by one, each call rewriting the entry so far — the detailed digest, at about twice the time of the judged one |

## What holds for all of them

- Each declares its `inputs`, so a run binds them before it starts: `run --input`, or `set-input`
  followed by `resume`.
- Each runs from any working directory the `workflow-engine` command is reachable from.
- Session data lands under `<cwd>/.workflow-engine/` unless the configuration file or `--work-dir`
  says otherwise.
- None of them reports success without its result: a node that cannot produce what the run declares
  fails under its own error code, and the run ends as a failed workflow.

The three variants of `folder-inventory-to-csv`, `reorganize-folder`, `documentation-digest`
with its two variants, and `support-ticket-triage` add one condition the others do not have: they call a model, so the engine configuration file has to name a provider before any of
them runs. What that takes is in "Calling a model" in the root [`README.md`](../README.md), and
what these definitions expect of it is in the walkthrough. Under `pytest` they run on the `fake`
adapter and reach no network. `documentation-digest` and its variants also need the content add-on
named in the configuration and the `pdf` extra installed, as the walkthrough states.

The mechanics these walkthroughs use are defined once in the root [`README.md`](../README.md):
binding inputs, answering an interactive workflow, retrieving the result, and reading a session.

## Live measurements

One row per live measurement of a template against a real model: the date, the template or variant,
the class of the host, the model of every role, the number of runs, the time of one run, the outcome
and the session that measured it. The session note holds the findings in full; the log of each run
stays outside the repository. A row is added by the session that measured it, newest first.

- A host is named by its class, never by its name or address.
- Model names are written as the session note gives them; a window is the context length the model
  was loaded with.
- The digest rows of 2026-11-29 cover four pages; a time `x / y` reads goal A / goal B, the two
  collection goals of session `2026-11-28-investigation-4`.
- A template that no longer ships keeps its rows under its own name; a trial variant was built
  outside the repository for the measurement.
- `—` marks a field the session note does not state.
- The `claude_cli` rows of 2026-11-30 cover two pages and one collection goal, the restart policies
  of two container systems.
- The `support-ticket-triage` rows cover the twelve requests kept in `examples/data/support-requests/`;
  the outcome counts the requests that ended as the data plants them.

| Date | Template | Host class | Models (role: model) | Runs | Time per run | Outcome | Session |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-01 | `support-ticket-triage` | a model behind a subscription, through the `claude` command (`claude_cli`) | all nodes: `sonnet`, answered by `claude-sonnet-5-5` | 1 | 128 s | completed; 12 of 12 requests as planted, none wrongly confirmed; 18 calls | [2026-12-01-implementation-1](../docs/sessions/2026-12-01-implementation-1_handoff.md) |
| 2026-12-01 | `support-ticket-triage` | a model behind a subscription, through the `claude` command (`claude_cli`) | all nodes: `haiku`, answered by `claude-haiku-5-5` | 1 | 144 s | completed; 10 of 12 as planted, none wrongly confirmed; one request that refers to a case called new; 17 calls | [2026-12-01-implementation-1](../docs/sessions/2026-12-01-implementation-1_handoff.md) |
| 2026-12-01 | `support-ticket-triage` | processor-only host (Ollama, through `ollama`) | all nodes: `ministral-3:3b` | 1 | 203 s | completed; 9 of 12 as planted, one wrongly confirmed — the request about two tickets; two requests that refer to a case called new; 15 calls | [2026-12-01-implementation-1](../docs/sessions/2026-12-01-implementation-1_handoff.md) |
| 2026-12-01 | `support-ticket-triage` | processor-only host (Ollama, through `ollama`) | all nodes: `qwen2.5:1.5b` | 1 | 29 s | completed; 7 of 12 as planted, one wrongly confirmed; four misses ended in the handover, code refusing identifiers that were not in the text; 18 calls | [2026-12-01-implementation-1](../docs/sessions/2026-12-01-implementation-1_handoff.md) |
| 2026-11-30 | `documentation-digest-refined`: restart policies of two container systems | a model behind a subscription, through the `claude` command (`claude_cli`) | judge and worker: `sonnet`, answered by `claude-sonnet-5-5` | 1 | 148 s | completed; 29 calls of one turn each, none retried — 15 judge, 11 rewrite, 2 final, 1 editor; two entries, 1050 words | [2026-11-30-investigation-1](../docs/sessions/2026-11-30-investigation-1_handoff.md) |
| 2026-11-30 | `documentation-digest`: restart policies of two container systems | a model behind a subscription, through the `claude` command (`claude_cli`) | all nodes: `sonnet`, answered by `claude-sonnet-5-5` | 1 | 23 s | completed; 3 calls of one turn each, none retried; the `json` replies bound from the text with no constraint applied | [2026-11-30-implementation-5](../docs/sessions/2026-11-30-implementation-5_handoff.md) |
| 2026-11-29 | `documentation-digest`, new site from CI: limits of two databases, the same pages and goal for all three | 36 GB GPU server (Ollama), called from a GitHub-hosted runner | all nodes: `gemma4:26b` MoE q8 | 1 | 50 s | completed; published on the demonstration site | [2026-11-29-maintenance-1](../docs/sessions/2026-11-29-maintenance-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined`, new site from CI: limits of two databases, the same pages and goal for all three | 36 GB GPU server (Ollama), called from a GitHub-hosted runner | judge: `qwen3:4b-instruct-2507` q8; worker: `gemma4:31b` | 1 | 88 s | completed; published on the demonstration site | [2026-11-29-maintenance-1](../docs/sessions/2026-11-29-maintenance-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged`, new site from CI: limits of two databases, the same pages and goal for all three | 36 GB GPU server (Ollama), called from a GitHub-hosted runner | judge: `qwen3:4b-instruct-2507` q8; worker: `gemma4:31b` | 1 | 68 s | completed; published on the demonstration site | [2026-11-29-maintenance-1](../docs/sessions/2026-11-29-maintenance-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:26b` MoE q8 | 2 | 9.2 / 4.4 min | completed; 86 % of claims supported; the judge chose 20 of the 24 marked sections on goal A and no section of the blog post on goal B; the models switched at the phase boundary | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:26b` MoE q8 | 2 | 10.1 / 7.2 min | completed; 83 % of claims supported; the `FINAL` title repeated the goal once | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest` | 36 GB GPU server (Ollama) | all nodes: `gemma4:26b` MoE q8 | 2 | 2.4 / 2.4 min | completed; the fastest whole-page digest | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:31b` dense | 2 | 5.9 / 3.7 min | completed; 88 % of claims supported | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:31b` dense | 2 | 11.4 / 8.2 min | completed; 84 % of claims supported; entries of 225 to 300 words against about 300 | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest` | 36 GB GPU server (Ollama) | all nodes: `gemma4:31b` dense | 2 | 5.3 / 5.2 min | completed | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `qwen3.8:27b` dense | 2 | 4.9 / 3.1 min | completed; 85 % of claims supported; the worker stayed resident beside the judge | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `qwen3.8:27b` dense | 2 | 10.4 / 7.3 min | completed; 83 % of claims supported; entries of up to 590 words against about 300 | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest` | 36 GB GPU server (Ollama) | all nodes: `qwen3.8:27b` dense | 2 | 4.2 / 4.1 min | completed | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:12b` q8 | 2 | 5.3 / 2.3 min | completed | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q4; worker: `gemma4:12b` q8 | 2 | 32 / 19 min | completed; the `FINAL` title repeated the goal once | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest` | 36 GB GPU server (Ollama) | all nodes: `gemma4:12b` q8 | 2 | 4.4 / 4.0 min | completed | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3:4b` q8; worker: `gemma4:26b` MoE q8 | 2 | — | completed; the judge chose 22 of the 24 marked sections on goal A and kept the blog post on goal B | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `gemma4:e4b`; worker: `gemma4:26b` MoE q8 | 2 | — | completed; the judge chose 20 of the 24 marked sections on goal A and no section of the blog post on goal B | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged` | 36 GB GPU server (Ollama) | judge: `qwen3.5:9b`; worker: `gemma4:26b` MoE q8 | 2 | — | completed; the judge chose 20 of the 24 marked sections on goal A and kept the blog post on goal B | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged`, `documentation-digest-refined` | two processor-only hosts (LM Studio) | one model per host: `qwen3-4b` on one, `qwen3-8b` on the other | 9 | 33 min to 4.6 h | completed; as judges `qwen3-4b` chose 21 and `qwen3-8b` 22 of the 24 marked sections on goal A | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged`, new site: errors and timeouts of HTTP requests over three client libraries | 36 GB GPU server (Ollama) | judge: `qwen3:4b-instruct-2507` q8; worker: `qwen3.8:27b` | 1 | 104 s | completed; the figures checked by hand matched their pages | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-refined`, new site: breaking changes over three release announcements | 36 GB GPU server (Ollama) | judge: `qwen3:4b-instruct-2507` q8; worker: `gemma4:31b` | 1 | 304 s | completed; the figures checked by hand matched their pages | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest`, new site: restart policies of two container systems | 36 GB GPU server (Ollama) | all nodes: `gemma4:26b` | 1 | 50 s | completed; the figures checked by hand matched their pages | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged`, new site: limits of two databases | 36 GB GPU server (Ollama) | judge: `qwen3:4b-instruct-2507` q8; worker: `gemma4:31b` | 1 | 71 s | completed; the figures checked by hand matched their pages | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-29 | `documentation-digest-judged`, two fault runs | an unreachable address; a processor-only host (LM Studio) | all nodes: `qwen3-4b` for the bound run | 2 | 10 s for the unreachable server | an unreachable server failed the run under `max_attempts_exceeded`; a summary bound of 3000 characters sent the text to the split branch before any call | [2026-11-29-investigation-1](../docs/sessions/2026-11-29-investigation-1_handoff.md) |
| 2026-11-28 | `documentation-digest`, `documentation-digest-headings-first` | 36 GB GPU server (Ollama) | all nodes: `qwen3-4b-instruct-2507`, or all nodes: `gemma4-26b-a4b` with reasoning off; 64k window | 4 | 30 to 66 s | completed; every constrained call applied the schema, no retry, every `Source:` line exact | [2026-11-28-documentation-1](../docs/sessions/2026-11-28-documentation-1_handoff.md) |
| 2026-11-28 | headings-first digest, trial variants `plan` and `judge` | 36 GB GPU server (Ollama) | all nodes: the 26B model | — | `plan` 55 to 70 s, `judge` 220 s | `plan` chose 0 of the 8 marked sections of the library reference and dropped the page; `judge` chose 8 of 8; the goal copied into the digest title in every run | [2026-11-28-investigation-4](../docs/sessions/2026-11-28-investigation-4_handoff.md) |
| 2026-11-28 | headings-first digest, trial variants `plan` and `judge` | 36 GB GPU server (Ollama) | selector: the 4B model; worker: the 26B model | — | per page: `plan` 165 s, `judge` 307 s; in two phases: `plan` 78 s, `judge` 217 s | seven model swaps a run when switching per page, one in two phases | [2026-11-28-investigation-4](../docs/sessions/2026-11-28-investigation-4_handoff.md) |
| 2026-11-28 | headings-first digest, trial variants `plan` and `judge` | 36 GB GPU server (Ollama) | all nodes: the 4B model | — | `plan` 41 s, `judge` 144 s | the 4B model as judge was the best of all assignments | [2026-11-28-investigation-4](../docs/sessions/2026-11-28-investigation-4_handoff.md) |
| 2026-11-28 | headings-first digest, trial variant `refine` | 36 GB GPU server (Ollama) | all nodes: the 26B model | — | 514 s (goal A) | 28 rewriting calls; entries of about 330 words against 300 | [2026-11-28-investigation-4](../docs/sessions/2026-11-28-investigation-4_handoff.md) |
| 2026-11-28 | headings-first digest, trial variant `refine` | 36 GB GPU server (Ollama) | judge: the 4B q4 model; worker: the dense 27B model | — | 659 s (goal A) | the most names carried; one false statement, two module names read from a list of subsection names | [2026-11-28-investigation-4](../docs/sessions/2026-11-28-investigation-4_handoff.md) |
| 2026-11-28 | `reorganize-folder` | 36 GB GPU server (Ollama) | `CLASSIFY`: `qwen3-4b-instruct-2507`; `DECIDE`: the same model, then `gemma4-26b-a4b` in a trial variant | — | `CLASSIFY` about 0.6 s a call over 397 files | `CLASSIFY` answered 397 of 397 at the first attempt with the schema applied; `DECIDE` hit the 600 s call timeout three times on the 4B model and gave three empty replies on the 26B one, its reasoning filling the 64k window | [2026-11-28-investigation-3](../docs/sessions/2026-11-28-investigation-3_handoff.md) |
| 2026-11-28 | `documentation-digest` | local workstation (LM Studio) | all nodes: `ministral-3-3b` or `qwen3-4b-2507`; 8k window | 2 | 367 s / 294 s | completed, no retry | [2026-11-28-investigation-2](../docs/sessions/2026-11-28-investigation-2_handoff.md) |
| 2026-11-28 | `documentation-digest-headings-first` | local workstation (LM Studio) | all nodes: `ministral-3-3b`; 8k / 16k window | 2 | 1789 s / 868 s | completed; 51 / 16 part calls | [2026-11-28-investigation-2](../docs/sessions/2026-11-28-investigation-2_handoff.md) |
| 2026-11-28 | `documentation-digest-headings-first` | local workstation (LM Studio) | all nodes: `qwen3-4b-2507`; 8k / 16k window | 2 | 1020 s / 849 s | completed; 26 / 16 part calls | [2026-11-28-investigation-2](../docs/sessions/2026-11-28-investigation-2_handoff.md) |
| 2026-11-28 | `documentation-digest-headings-first`, trial mixed variant | local workstation (LM Studio) | parts: `ministral-3-3b`; the rest: `qwen3-4b-2507`; 16k window | 1 | 941 s | completed; 16 part calls; did not pay against one model | [2026-11-28-investigation-2](../docs/sessions/2026-11-28-investigation-2_handoff.md) |
| 2026-11-28 | `documentation-digest-headings-first` | processor-only host (LM Studio) | all nodes: `qwen3-4b-2507`; 8k / 16k window | 2 | 3230 s / 3743 s | completed; 26 / 29 part calls, one call timeout passed on retry at 8k | [2026-11-28-investigation-2](../docs/sessions/2026-11-28-investigation-2_handoff.md) |
| 2026-11-28 | `documentation-digest`, `documentation-digest-headings-first` | local workstation (LM Studio) | all nodes: `qwen3-4b-2507`; 8k window | 2 | about 5 min / 16 min | completed with a PDF; every `Source:` line exact | [2026-11-28-investigation-1](../docs/sessions/2026-11-28-investigation-1_handoff.md) |
| 2026-11-28 | `documentation-digest`, `documentation-digest-headings-first` | local workstation (LM Studio) | all nodes: `ministral-3-3b`; 8k window | 2 | — | failed at `SUMMARIZE_PARTS` under `max_attempts_exceeded` on invalid JSON | [2026-11-28-investigation-1](../docs/sessions/2026-11-28-investigation-1_handoff.md) |
| 2026-11-28 | `documentation-digest` | local workstation (LM Studio) | all nodes: `ministral-3-3b` or `qwen3-4b-2507`; 8k window | 2 | about 5 min / 3.5 min | completed with a PDF; the editor did not keep the source links reliably | [2026-11-28-implementation-1](../docs/sessions/2026-11-28-implementation-1_handoff.md) |
| 2026-08-25 | `reorganize-folder` | local workstation (LM Studio) | all nodes: `qwen/qwen3-4b-2507`; 8k to 32k window | 2 | about 80 s for 14 classifications, about 6 min for the decision | completed with a correct plan; the only one of four models to complete | [2026-08-25-implementation-8](../docs/sessions/2026-08-25-implementation-8_handoff.md) |
| 2026-08-25 | `reorganize-folder` | local workstation (LM Studio) | all nodes: `mistralai/ministral-3-3b`, `liquid/lfm2.5-1.2b` or `qwen/qwen3-4b-thinking-2507`; 8k to 32k window | — | — | not completed: `ministral-3-3b` could not answer the decision, `lfm2.5-1.2b` gave no valid JSON, `qwen3-4b-thinking-2507` hit repeated 600 s timeouts | [2026-08-25-implementation-8](../docs/sessions/2026-08-25-implementation-8_handoff.md) |
| 2026-08-25 | `folder-inventory-to-csv-described` | local workstation (LM Studio) | `DESCRIBE`: `liquid/lfm2.5-1.2b`; 8k window | 1 | 12.4 s | completed; three calls, nothing left resident | [2026-08-25-implementation-3](../docs/sessions/2026-08-25-implementation-3_handoff.md) |
| 2026-08-25 | `folder-inventory-to-csv-tiered` | local workstation (LM Studio) | `DESCRIBE`: `liquid/lfm2.5-1.2b`; `PROPOSE`: `mistralai/ministral-3-3b`; 8k window | 2 | 68.5 s / 80.2 s | completed; a proposal a person can act on; the two models never resident at once | [2026-08-25-implementation-3](../docs/sessions/2026-08-25-implementation-3_handoff.md) |
| 2026-08-25 | `folder-inventory-to-csv-tiered` | local workstation (LM Studio) | `DESCRIBE`: `liquid/lfm2.5-1.2b`; `PROPOSE`: `google/gemma-4-12b-qat` | 1 | over 600 s | not finished: both models resident at once | [2026-08-25-implementation-3](../docs/sessions/2026-08-25-implementation-3_handoff.md) |
| 2026-08-25 | `folder-inventory-to-csv-chunked` | local workstation (LM Studio) | all nodes: `liquid/lfm2.5-1.2b`; 4k window | 1 | 22.3 s | completed; a 24000-character file refused under `context_overflow` and described in 13 parts, 16 calls | [2026-08-25-implementation-3](../docs/sessions/2026-08-25-implementation-3_handoff.md) |
