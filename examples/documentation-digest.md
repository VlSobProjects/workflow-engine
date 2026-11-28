# documentation-digest

- **Identifier:** `documentation-digest`
- **Class:** `4`
- **Answerers:** none — no step waits for an answer. The operator binds the inputs and starts the
  run; the judgment steps are `llm` nodes the engine calls itself through a configured provider
  adapter, one call per page (more for a page the model reads in parts) and one editor call over
  every entry. Under `pytest` the pages come from a loopback server and the `fake` adapter answers
  with scripted replies, so no test reaches a network.
- **Input data:** `pages` (`list`) — the addresses of the public pages the digest is made of, in the
  order the digest presents them; `topic` (`str`) — what the pages are about, named in every prompt,
  for example `"model release notes"`.
- **Expected paths:** the summary path — a page is fetched, its text taken from the first of
  `main`, `article`, `body` that occurs, and summarized by one call; the split path — the model
  refuses a page as `context_overflow`, the text is split into parts, each part summarized, and the
  part summaries merged into the page's summary; the skip path — a page whose address answers with
  an HTTP error, a body over its bound, a body that does not decode, a refused scheme, too many
  redirects, or HTML with no text in the tags, enters the digest under its address with the line
  "This page could not be read." and the run goes on; the retry path — a fetch timeout or a connection error is retried once, and a
  `transient`, `rate_limited`, `timeout` or `llm_answer_invalid` reply retries the calling node
  under its `max_attempts`.
- **Ends with:** end of workflow with the `digest_pdf` document and its source `digest_md`
  exported; failure under `max_attempts_exceeded` when a page still does not answer after its
  retry or a model call never succeeds; failure under `chunk_too_large`, `parts_too_large` or
  `sections_too_large` when the model refuses even the split text or the editor's input; failure
  under `summary_unavailable` or `digest_unavailable` when the model fails otherwise (verified by
  the test suite for `digest_unavailable`); failure under `page_not_fetched`,
  `page_text_not_written`, `page_text_not_read`, `page_text_not_split`, `parts_not_collected`,
  `entry_not_written`, `digest_not_written` or `digest_pdf_not_written` when the step each code names cannot do its work
  (not verified).
- **ADRs exercised:** ADR 002, ADR 005, ADR 006, ADR 011, ADR 012, ADR 014, ADR 016, ADR 020,
  ADR 021, ADR 023

Fetches a list of public pages, has a model summarize each and give it a heading, writes one entry
per page into a document whose title and opening the model writes last, and delivers that document
as a PDF a reader opens without a text editor. Code does what can be checked — the fetch with its
bounds, the text taken out of the HTML, the split of a page too large for the model, every entry and
its source line, the PDF — and the model does the reading and the writing.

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
    "options": {"timeout": 300}
  }
}
```

What the run fetches and what is done with the result is the operator's responsibility: the fetch
reads no `robots.txt`, knows nothing of a site's terms and refuses no address beyond its scheme.

## Step by step

```
workflow-engine run --workflow-file examples/documentation-digest.json --json \
  --input "pages:list=[\"https://example.org/notes/one\", \"https://example.org/notes/two\"]" \
  --input "topic:str=release notes"
```

The addresses go on a deque (`INIT_QUEUE`), `INIT_ENTRIES` starts the parameter `digest_entries`
as an empty string, and per address:

1. `FETCH` — `fetch_url_to_artifact` writes the body to the working artifact `page_html`, under the
   fetch's bounds of 30 seconds, 5 MiB and 5 redirects. A timeout or a connection error is tried
   once more; any other failed fetch sends the page to `SKIP_PAGE`.
2. `EXTRACT` — `html_text_to_artifact` writes the visible text of the first of `main`, `article`,
   `body` that occurs to the working artifact `page_text`: navigation outside `main` and every
   script, style and tag are gone. A page with none of the tags, or with no text in the one found,
   goes to `SKIP_PAGE`.
3. `READ_TEXT` puts the text on the bus, and `SUMMARIZE` asks, in `format: json`, for
   `page_title`, a heading of at most ten words, and `page_summary`, a summary of at most 150 words.
4. On `context_overflow` the text is split into parts of at most 6000 characters
   (`split_text_to_deque`), each part summarized (`SUMMARIZE_CHUNK`), and the part summaries merged
   into the title and the summary of the page (`SUMMARIZE_PARTS`, the same two answers).
5. `APPEND_ENTRY` — `render_template_to_param` renders `documentation-digest-entry.tmpl`, the
   template beside the definition, and appends it to `digest_entries` after an empty line: a
   level-two heading of `page_title`, the summary, and the line `Source: [address](address)` with
   the address the run fetched. A skipped page reaches it through `SKIP_PAGE` and `SKIP_TITLE`,
   with its address as the heading and "This page could not be read." as the summary.

When the deque is empty, `COMPOSE` gives the model the entries as they will be printed and asks, in
`format: json`, for `digest_title` and `digest_intro`, a paragraph of at most 60 words on what the
pages share. `WRITE_MARKDOWN` assembles the document with `render_template_to_artifact` from
`documentation-digest.tmpl` — the title as a level-one heading, the opening, then the entries — and
`WRITE_PDF` renders it in the shipped Noto Sans, so typographic quotes, dashes and non-Latin text
print as written.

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
headings, paragraphs, lists, links, bold and italics — and writes anything else as its text, so a
reply outside the subset degrades to plain text rather than failing. A page that could not be read
enters the digest as "This page could not be read.", never by the reason it failed: the reason
stays in the journal and the records, where an error message may name a host the published
document should not.

## Variant: the headings first

`documentation-digest-headings-first.json` ships beside the base definition, a run of its own with
the same inputs and deliverables. Before a page's text is taken, it reads the page's `h2` headings
and lets the model choose what to read the page for:

| Node | What it does |
| --- | --- |
| `HEADINGS` | `html_text_to_artifact` with `tags: ["h2"]` writes the headings of the page, one per paragraph, to the working artifact `page_headings` |
| `READ_HEADINGS` | Reads them onto the bus |
| `PLAN` | An `llm` call answers with the headings of at most eight sections that matter to `topic`, or `IRRELEVANT` when none does |
| `SKIP_IRRELEVANT` | A page answered `IRRELEVANT` enters the digest under its address with the line "This page was left out as not relevant to the topic.", and its text is never taken |
| `NO_HEADINGS` | A page with no `h2`, or headings the model refuses as too large, is read for "the whole page" |

The chosen headings are named in the prompts of `SUMMARIZE` and `SUMMARIZE_CHUNK`, which leave out
the rest of the page, and a part that holds none of them is summarized as "nothing relevant" and
ignored by `SUMMARIZE_PARTS`. `EXTRACT` lists `pre` after `main`, `article` and `body`, so a legacy
page that is a bare `pre` fragment with no `body` — the older RFC pages — is read rather than
skipped. The entries, the editor's two answers and the assembled document are those of the base
definition, from the same two templates.

What the variant buys and what it does not:

- It narrows the summaries to what the topic asks for and leaves an off-topic page out with one
  call, but it saves no call on a page it reads: the whole text still reaches the model, and a large
  page is still split part by part. Sending only the chosen sections would take a component that
  cuts a page into the text under each heading, which the content add-on does not have.
- `PLAN` reads its answer only as text named in the next prompts; a model that numbers the headings
  or adds a bullet costs nothing here, but no step relies on the headings being copied exactly.
- A page whose headings are `h3` or deeper, or sit in other tags, has no `h2` and is read whole.

## What the tests cover

`tests/test_adr023_digest_example.py` runs the shipped definition end to end on the `fake` adapter
against a loopback server: one page summarized at once, one refused as too large and summarized in
two parts, and one answering 404 and marked as not read, all three entries reaching the editor in
order; the Markdown assembled exactly from the model's title, opening, headings and summaries and the
engine's source lines, and the PDF delivered; a source line the editor's answer cannot change; the
model given the text of `main` without the navigation or the markup; the two working artifacts
serving every page; and the run failing under `digest_unavailable` with no document when the editor
call fails. The headings-first variant runs the same way over four pages: one read for the section
the plan chose, its prompt carrying the headings and not the text; a bare `pre` page with no headings
read whole; one answered `IRRELEVANT` and left out without a summary call; and one answering 404 —
all four entries reaching the editor in order, with the Markdown assembled exactly and the PDF
delivered. The function `render_template_to_param` itself is covered rule by rule in
`tests/test_adr020_output_functions.py`. A live run against a real model and real pages is not part
of the suite.
