# documentation-digest

- **Identifier:** `documentation-digest`
- **Class:** `4`
- **Answerers:** none — no step waits for an answer. The operator binds the inputs and starts the
  run; the judgment steps are `llm` nodes the engine calls itself through a configured provider
  adapter, one call per page (more for a page read in parts) and one editor call over every entry.
  Under `pytest` the pages come from a loopback server and the `fake` adapter answers with scripted
  replies, so no test reaches a network.
- **Input data:** `pages` (`list`) — the addresses of the public pages the digest is made of, in the
  order the digest presents them; `goal` (`str`) — what the digest collects from the pages, named in
  every prompt as the measure of what is kept, for example `"API changes and incompatibilities"`.
- **Expected paths:** the summary path — a page is fetched, its text taken from the first of
  `main`, `article`, `body` that occurs without its navigation, and summarized by one call; the
  split path — a text over 60000 characters, or one the model refuses as `context_overflow`, is
  split into parts, each part summarized, and the part summaries merged into the page's entry; the
  skip path — a page whose address answers with an HTTP error, a body over its bound, a body that
  does not decode, a refused scheme, too many redirects, or HTML with no text in the tags, enters the
  digest under its address with the line "This page could not be read." and the run goes on; the
  retry path — a fetch timeout or a connection error is retried once, and a `transient`,
  `rate_limited`, `timeout` or `llm_answer_invalid` reply retries the calling node under its
  `max_attempts`.
- **Ends with:** end of workflow with the `digest_pdf` document and its source `digest_md`
  exported; failure under `max_attempts_exceeded` when a page still does not answer after its
  retry or a model call never succeeds; failure under `chunk_too_large`, `parts_too_large` or
  `entries_too_large` when the model refuses even the split text or the editor's input; failure
  under `summary_unavailable` or `digest_unavailable` when the model fails otherwise (verified by
  the test suite for `digest_unavailable`); failure under `page_not_fetched`,
  `page_text_not_written`, `page_text_not_read`, `page_text_not_split`, `parts_not_collected`,
  `entry_not_written`, `digest_not_written` or `digest_pdf_not_written` when the step each code
  names cannot do its work (not verified). The judged and refined variants end the same way at the
  nodes they share, and under the codes their sections list.
- **ADRs exercised:** ADR 002, ADR 005, ADR 006, ADR 011, ADR 012, ADR 014, ADR 016, ADR 020,
  ADR 021, ADR 023, ADR 024, ADR 028

Fetches a list of public pages, has a model collect from each what serves the goal and give it a
heading, writes one entry per page into a document whose title and opening the model writes last,
and delivers that document as a PDF a reader opens without a text editor. Code does what can be
checked — the fetch with its bounds, the text taken out of the HTML, the bound of a prompt, the
split of a page too large for one call, every entry and its source line, the PDF — and the model
does the reading and the writing.

Three definitions ship with the same inputs and deliverables: the whole page read by one model
(this one), the [judged](#variant-judged) digest and the [refined](#variant-refined) digest. Which
to choose is [below](#which-to-choose).

## Before the first run

The run needs three things a bare install does not have.

- **The `pdf` extra.** The PDF writer's library is an optional extra of the distribution:
  `pip install "workflow-engine[pdf]"`, or `uv sync --extra pdf` in a checkout.
- **The content add-on, named in the configuration.** Its components are loaded only when the
  engine configuration file names them (ADR 023). The PDF writer is a submodule named on its own.
- **A provider named `local`**, as for every example that calls a model — see "Calling a model" in
  the root [`README.md`](../README.md).

```json
"external_modules": ["workflow_engine_content", "workflow_engine_content.pdf", "workflow_engine_providers"],
"providers": {
  "local": {
    "adapter": "openai_compatible",
    "base_url": "http://127.0.0.1:1234/v1",
    "model": "<the model your server holds>",
    "options": {"timeout": 300, "body_fields": {"reasoning_effort": "none"}}
  }
}
```

The definitions name no server-specific field. A server's switch for reasoning is set in the
provider block: `body_fields` is a mapping `openai_compatible` sends in the body of every call, so
`{"reasoning_effort": "none"}` turns reasoning off for every node that names the provider. A server
that rejects the field is given a block without it, and the definitions run unchanged.

A model answered through the `claude` command under a subscription takes the same place, with no
change to a definition:

```json
"providers": {
  "local": {"adapter": "claude_cli", "model": "sonnet", "options": {"timeout": 300}}
}
```

The adapter starts the command for one turn with no tools, applies no constraint — the replies of
the `json` nodes are read from the text — and ignores a server's field such as `body_fields`. A
limit of the subscription arrives as `rate_limited`, which these definitions send back to the node
under `max_attempts`; against a limit that lasts hours the run then fails under
`max_attempts_exceeded`. See "Configuring a provider" in the root [`README.md`](../README.md).

What the run fetches and what is done with the result is the operator's responsibility: the fetch
reads no `robots.txt`, knows nothing of a site's terms and refuses no address beyond its scheme.

## Step by step

```
workflow-engine run --workflow-file examples/documentation-digest.json --json \
  --input "pages:list=[\"https://example.org/notes/one\", \"https://example.org/notes/two\"]" \
  --input "goal:str=API changes and incompatibilities"
```

The addresses go on a deque (`INIT_QUEUE`), `INIT_ENTRIES` starts the parameter `digest_entries`
as an empty string, and per address:

1. `FETCH` — `fetch_url_to_artifact` writes the body to the working artifact `page_html`, under the
   fetch's bounds of 30 seconds, 5 MiB and 5 redirects. A timeout or a connection error is tried
   once more; any other failed fetch sends the page to `SKIP_PAGE`.
2. `EXTRACT` — `html_text_to_artifact` writes the visible text of the first of `main`, `article`,
   `body` that occurs to the working artifact `page_text`: every script, style and tag is gone, and
   with `drop_navigation` so are the `nav` elements and every list whose items are nothing but links
   to a place on the same page, such as a table of contents. `body` is the body of the document as
   HTML defines it, so a page whose markup omits the `body` tags — a bare fragment such as the older
   RFC pages — is read from the text outside `head` and `title` rather than skipped. A page with no
   text in the tag found goes to `SKIP_PAGE`.
3. `READ_TEXT` puts the text on the bus, and `FITS` bounds it: the guard `is_text_length_at_most`
   sends a text of at most 60000 characters to `SUMMARIZE` and a longer one to the split of step 5
   before any call, since a model server may truncate an overlong prompt and answer it without
   reporting an overflow. Characters are counted, not tokens; the bound is sized for a window of
   about 32k tokens, and an operator with another window edits it in the definition.
4. `SUMMARIZE` names the goal and asks, in `format: json`, for `page_title`, a heading of at most
   ten words, and `page_summary`, what the text states for the goal in about 200 words. The length
   is a target, not a hard count. The prompt tells the model to state only what the text says, with
   its own names and values, to write the heading in its own words and not in the goal's, never to
   repeat the goal's wording as if it were the page's content, and to say in one sentence when the
   text holds nothing for the goal. Both answers are declared `"type": "str"`, so the server
   constrains the reply to an object of those two strings and a small model cannot answer with
   broken JSON; the reply is still bound by the declaration.
5. On `context_overflow`, or past the bound of `FITS`, the text is split into parts of at most 6000
   characters (`split_text_to_deque`), each part read for the goal in about 80 words
   (`SUMMARIZE_CHUNK`, an empty line for a part that holds nothing), and the part summaries merged
   into the title and the summary of the page (`SUMMARIZE_PARTS`, the same two answers and rules).
   The part summaries are collected as plain paragraphs by `render_template_to_param`, not as a
   list: a list reaches the prompt as JSON, and models answered in its shape inside the summary.
6. `APPEND_ENTRY` — `render_template_to_param` renders `documentation-digest-entry.tmpl`, the
   template beside the definition, and appends it to `digest_entries` after an empty line: a
   level-two heading of `page_title`, the summary, and the line `Source: [address](address)` with
   the address the run fetched. A skipped page reaches it through `SKIP_PAGE` and `SKIP_TITLE`,
   with its address as the heading and "This page could not be read." as the summary.

When the deque is empty, `COMPOSE` gives the model the entries as they will be printed and asks, in
`format: json`, for `digest_title`, at most ten words in the model's own words, and `digest_intro`,
a paragraph of about 60 words on what the entries report. `WRITE_MARKDOWN` assembles the document
with `render_template_to_artifact` from `documentation-digest.tmpl` — the title as a level-one
heading, the opening, then the entries — and `WRITE_PDF` renders it in the shipped Noto Sans, so
typographic quotes, dashes and non-Latin text print as written. Mathematical signs, arrows and
symbols the font lacks, such as `≥`, `→` or `✓`, are set in the shipped Noto Sans Math or Noto Sans
Symbols 2, and code in Noto Sans Mono. A character no shipped font covers, such as an emoji, is
written as it stands and listed by its code point and count under `missing_glyphs` in the details of
the `WRITE_PDF` visit, which `show-records` reads back.

The deliverables:

- `digest_pdf` (`digest/digest.pdf`) — the digest a reader opens.
- `digest_md` (`digest/digest.md`) — the same text as Markdown: the model's title and opening, and
  the entries as the engine wrote them.

## One working artifact per page

`page_html` and `page_text` are written by every pass with `allow_overwrite`, so a run of twenty
pages registers two working artifacts, not forty, and every pass after the first leaves the state
an `overwritten` artifact event. After the run they hold the last page that was read. What every page
gave the model is kept anyway: each `llm` call records its prompt and its reply as artifacts
(`SUMMARIZE.prompt.<visit>.<attempt>` and the matching `reply`), and the record stream carries the
facts of every call — `show-records` reads them back.

## What the model is trusted with, and what it is not

The model writes words, never the structure that carries them. Each summary node answers the
heading and the summary of its page; the engine places them under the heading levels, in the order
of the input, and writes every source line from the address it fetched, so no reply can drop an
entry or rewrite a link target. The editor step writes only the title and the opening paragraph.
Code does not check the Markdown inside the words: the PDF renders a declared Markdown subset —
headings, paragraphs, lists, links, bold and italics, thematic breaks and inline code — and writes
anything else as its text, so a reply outside the subset degrades to plain text rather than failing.
A page that could not be read enters the digest as "This page could not be read.", never by the
reason it failed: the reason stays in the journal and the records, where an error message may name
a host the published document should not.

## The two-phase variants

`documentation-digest-judged.json` and `documentation-digest-refined.json` ship beside the base
definition, each a run of its own with the same inputs, the same deliverables and the same two
templates. Both read a page by its sections and let a model decide on every section by its text
before anything is summarized, so a section the goal does not touch never reaches the summary call.
They run in two phases:

1. **Selection**, over all pages: every page is fetched and cut into sections, and a `judge`
   provider answers yes or no for each section.
2. **Summary**, over the pages again in their order: a `worker` provider writes each entry from what
   the judge kept, and the editor's title and opening.

A server that holds one model at a time switches models once per run, not once per page.

### Providers: `judge` and `worker`

The variants name two providers, one per role; the base definition's `local` is not used. The judge
answers one word over one section, so a small model serves it; the worker writes the entries and the
opening.

```json
"providers": {
  "judge": {
    "adapter": "openai_compatible",
    "base_url": "http://127.0.0.1:1234/v1",
    "model": "<a small model for the yes-or-no answers>",
    "options": {"timeout": 300, "body_fields": {"reasoning_effort": "none"}}
  },
  "worker": {
    "adapter": "openai_compatible",
    "base_url": "http://127.0.0.1:1234/v1",
    "model": "<a larger model for the entries>",
    "options": {"timeout": 900, "body_fields": {"reasoning_effort": "none"}}
  }
}
```

The two blocks may name the same server or two servers; a role is a provider entry with its default
model, so another assignment is a change of the configuration, not of the definition.

### The selection phase

The nodes of the selection phase are shared by both variants:

| Node | What it does |
| --- | --- |
| `FETCH` | The base definition's fetch, with the same bounds and retry |
| `READ_SECTIONS` | `html_sections_to_params` reads the page once, without its navigation, and writes the numbers of its `h2` sections to the deque `sec_numbers` and the text of each, under its heading, to `sec_texts` in the same order; a page with no `h2` is one section, `0`, its whole text |
| `POP_NUM`, `POP_SEC` | Take the next number and its text from the two deques |
| `SEC_FITS` | `is_text_length_at_most` sends a section of at most 20000 characters to `JUDGE`, a longer one to `SPLIT_SEC` |
| `JUDGE` | A `judge` call over the section's text asks whether it states information that serves the goal, navigation, link lists and other subjects excluded; a reply starting with `yes`, `Yes` or `YES` chooses the section, any other reply passes it over |
| `ADD_NUM`, `ADD_TEXT` | Append the chosen number to `chosen` and its text to `chosen_texts` |
| `SPLIT_SEC`, `POP_PART`, `JUDGE_PART` | A section over the bound, or one `JUDGE` refuses as too large, is split into parts of at most 20000 characters and judged part by part; the section is chosen when any part is, and a part refused as too large passes over |
| `END_PAGE` | A page with nothing chosen is kept as holding nothing for the goal |
| `STASH_UNREAD` | A page that could not be fetched, or whose HTML holds no text in the tags, is kept as not read |

`init_deque_param` and `init_list_param` seed the per-page queues and lists again on every page
(`allow_overwrite`), so one inner loop serves every pass of the outer one. What each page kept goes
on the list `page_items`, its address on `page_urls`, in the order of the input. The summary phase
turns the two marks into the lines "This page could not be read." and "This page holds nothing for
the goal.", each under the page's address as its heading, and makes no call for such a page.

Each variant adds these codes to the ways the base definition ends: failure under
`judge_unavailable` when the judge fails other than by a retryable class or an overflow (verified by
the test suite); under `sections_not_read`, `section_not_split`, `choice_not_collected` or
`stash_not_written` when the step each code names cannot do its work (not verified).

The 20000-character bound of a judged unit and the 60000-character bound of one summary are sized
for a window of about 32k tokens, fixed in the definition; an operator with another window edits
them.

### Variant: judged

`documentation-digest-judged` keeps, per page, the text of its chosen sections as one text and
writes the entry with one `worker` call:

| Node | What it does |
| --- | --- |
| `SECTIONS` | `html_sections_to_artifact` writes the whole text of the chosen sections, in document order and each under its heading, to `page_text`, without navigation; a section chosen by one part is read whole |
| `READ_TEXT`, `STASH_TEXT` | Read it and keep it on `page_items` |
| `CHECK_ITEM` | In the summary phase, routes a page marked not read or holding nothing to its line, and any other to `FITS` |
| `FITS`, `SUMMARIZE` | The base definition's bound of 60000 characters and its summary call, on the `worker` |
| `SPLIT_TEXT` … `SUMMARIZE_PARTS` | The base definition's split, for a kept text over the bound or refused as too large |

The rest — `APPEND_ENTRY`, `COMPOSE`, `WRITE_MARKDOWN`, `WRITE_PDF` — is the base definition's, on
the `worker`. It also ends under `sections_not_written` and `page_text_not_read` when the step each
code names cannot do its work (not verified).

### Variant: refined

`documentation-digest-refined` keeps, per page, the chosen sections one by one — the chosen part
alone for a section judged part by part — and builds the entry from them in small calls:

| Node | What it does |
| --- | --- |
| `STASH_TEXTS` | Keeps the list `chosen_texts` of the page on `page_items` |
| `CHECK_ITEM` | In the summary phase, routes a page marked not read or holding nothing to its line, and any other to `INIT_UNITS` |
| `INIT_UNITS`, `INIT_NOTES` | Put the kept texts on the deque `work_units` and start the collected text `notes` as "(nothing yet)" |
| `REFINE` | One `worker` call per unit: given the text collected so far and the next section, it rewrites the collected text to hold what the section adds for the goal, as one text of about 300 words, shortening what matters least rather than dropping what the section adds, and returns it unchanged when the section adds nothing |
| `FINAL` | One `worker` call turns the collected text into `page_title` and `page_summary`, about 300 words, adding nothing |

No call is given more than the collected text and one unit of at most 20000 characters, so the
refined variant needs no summary bound and no split of its own. It ends under `notes_too_large`
when the model refuses `REFINE` or `FINAL` as too large, under `refine_unavailable` or
`entry_unavailable` when either fails otherwise (not verified).

### Which to choose

| Definition | Calls per page | Fits |
| --- | --- | --- |
| `documentation-digest` | One summary call over the whole page, more when it is split | The quick start: one provider, one model, pages mostly about the goal |
| `documentation-digest-judged` | One judge call per section, then one summary call over the chosen sections | Pages that mix the goal with much else: the summary reads only what the judge kept |
| `documentation-digest-refined` | One judge call per section, then one rewrite per chosen section and one final call | The detailed digest: every chosen section gets a call of its own, at about twice the time of the judged one; its prompts are small enough for a processor-only host |

## Measured

Measured on 2026-11-29 on a server with a 36 GB GPU (Ollama, through `openai_compatible`), over four
pages and two collection goals: A, API changes and incompatibilities; B, requirements, limits and
error conditions. Every row of the measurement is in "Live measurements" in
[`README.md`](README.md#live-measurements); the findings are in session
[`2026-11-29-investigation-1`](../docs/sessions/2026-11-29-investigation-1_handoff.md).

The recommended model of every role:

| Definition | Role | Model | Class |
| --- | --- | --- | --- |
| `documentation-digest` | `local` | `gemma4:26b` | 26B mixture of experts, q8 |
| `documentation-digest-judged` | `judge` | `qwen3:4b-instruct-2507` | 4B, q8 |
| `documentation-digest-judged` | `worker` | `gemma4:31b`; `qwen3.8:27b` the faster alternative | 31B dense; 27B dense |
| `documentation-digest-refined` | `judge` | `qwen3:4b-instruct-2507` | 4B, q8 |
| `documentation-digest-refined` | `worker` | `gemma4:31b` | 31B dense |

The headline figures, goal A / goal B:

| Definition | Worker | Time for four pages | Claims supported |
| --- | --- | --- | --- |
| `documentation-digest` | `gemma4:26b` | 2.4 / 2.4 min | — |
| `documentation-digest-judged` | `gemma4:31b` | 5.9 / 3.7 min | 88 % |
| `documentation-digest-judged` | `qwen3.8:27b` | 4.9 / 3.1 min | 85 % |
| `documentation-digest-refined` | `gemma4:31b` | 11.4 / 8.2 min | 84 % |

- The times of the judged and refined rows were taken with the `qwen3:4b` q4 judge. The q8 judge
  chose 22 of the 24 sections carrying change markers on goal A and kept the blog post on goal B,
  which the q4 build dropped.
- A claim counts as supported when a model check against the page's paragraphs confirmed it. No
  report of `gemma4:31b` held a wrong statement.
- The refined entries of `gemma4:31b` ran 225 to 300 words against about 300; those of
  `qwen3.8:27b` up to 590.
- `qwen3.8:27b` stays resident beside the judge; `gemma4:26b` and the judge switch at the phase
  boundary.
- Reasoning was off on every call through `body_fields` (`"reasoning_effort": "none"`) in the provider
  options, as `src/workflow_engine_providers/example_config.json` shows; no definition names it.
- Processor-only hosts (LM Studio) serve functional runs with one small model, `qwen3-4b` or
  `qwen3-8b`: the judged and refined digests took 33 min to 4.6 h a run there.

### Through a subscription

Measured on 2026-11-30 through the `claude_cli` adapter with the model `sonnet`, over two pages and
one goal, the restart policies of two container systems; session
[`2026-11-30-investigation-1`](../docs/sessions/2026-11-30-investigation-1_handoff.md). The
definitions ran unchanged, the judge and the worker seated on the same block.

| Definition | Model calls | Time for two pages | Prompt / reply tokens | Time inside the calls |
| --- | --- | --- | --- | --- |
| `documentation-digest` | 3 | 23 s | 19651 / 1305 | 12 s |
| `documentation-digest-refined` | 29: 15 judge, 11 rewrite, 2 final, 1 editor | 148 s | 65246 / 11350 | 87 s |

- Every call was one turn and none was retried. The replies of the `json` nodes — `SUMMARIZE`,
  `FINAL`, `COMPOSE` — were bound from the text with no constraint applied.
- The rest of a run is the fetch, the steps done in code and the start of the command for every
  call: 61 of the 148 seconds of the refined digest, over 29 processes.
- The command writes the prompt of every call to the cache and read none of it back in either run:
  each call is a process of its own. The cost it estimates at list prices was 0.09 USD for the base
  run and 0.37 USD for the refined one; under a subscription neither is a charge.
- A judge call of the refined digest carried about 1830 prompt tokens for a section of a few
  paragraphs: what the command adds around a prompt weighs most where the prompts are small.
- The claims of these two digests were not checked against their pages.

## What the tests cover

`tests/test_adr023_digest_example.py` runs the three shipped definitions end to end on the `fake`
adapter against a loopback server. The base definition: one page summarized at once, one refused as
too large and summarized in two parts, and one answering 404 and marked as not read, all three
entries reaching the editor in order; the Markdown assembled exactly from the model's title, opening,
headings and summaries and the engine's source lines, and the PDF delivered; a source line the
editor's answer cannot change; the model given the text of `main` without the navigation or the
markup; the two working artifacts serving every page; a page over the bound of one call split before
any call; and the run failing under `digest_unavailable` with no document when the editor call
fails. The judged variant over four pages — a sectioned page with one section chosen, a bare `pre`
page with no headings judged whole, one holding nothing for the goal and one answering 404: every
section judged before any summary, the judge given a section's text alone and the summary only the
chosen section, all four entries reaching the editor in order, the Markdown assembled exactly and the
PDF delivered; a section over the judge's bound judged in two parts; and a judge that cannot answer
failing the run under `judge_unavailable`. The refined variant over the same four pages: the chosen
sections read one by one after every page is judged, the same document delivered, and every rewrite
carrying the text collected so far. The section functions and the navigation rule are covered rule
by rule in `tests/test_adr023_content_package.py`, `is_text_length_at_most` in
`tests/test_loop_components.py`, `body_fields` in `tests/test_adr014_adapter_package.py`, and
`render_template_to_param` in `tests/test_adr020_output_functions.py`. A live run against a real
model and real pages is not part of the suite.
