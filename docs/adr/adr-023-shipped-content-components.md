# ADR 023: Shipped content components as a second add-on package

## Status
Accepted

## Active branch
—

## Context
A bare install of the engine can call a model (ADR 014) but cannot reach any input a model is useful
on beyond the local file system: no component fetches a page, none takes the text out of HTML, none
writes a document a reader opens outside a text editor. Every operator who wants a model to work on
documentation, release notes or any published text writes those components first, so the engine
offers nothing useful on its delivery.

Roadmap step 19, the documentation digest of the note `2026-11-25-documentation-digest-showcase`,
needs exactly these parts: fetch a list of public pages, keep their text, summarize it with an `llm`
node, deliver the summaries as one PDF. The note first answered that they live in a module of the
example, their dependencies the example's. Session `2026-11-27-architecture-2` revised that answer:
the parts are a capability of the delivery, not of one demonstration, so where they live and how
their dependencies are declared is a decision about what the engine ships.

Constraints:

- The core has two dependencies and prefers the standard library; a new dependency needs its
  justification and the owner's approval.
- The standard library fetches (`urllib`) and parses HTML (`html.parser`), but does not write a PDF.
- The extension point exists: ADR 005 loads configured external modules after the core, and ADR 014
  §2 already ships one officially supported add-on package, `workflow_engine_providers`, in the same
  wheel, loaded only when an installation names it.

## Consumer
The party that acts on this decision is an operator who installs the engine and runs a shipped
example against a local or a hosted model, naming the package in `external_modules` and nothing more;
and, at the end of that run, a human who reads the delivered document. The freeze-gate evidence is
class 4: the documentation-digest example of roadmap step 19, built in its implementation sessions,
whose walkthrough in `examples/` carries the scenario header, lists this ADR, and is registered in
the scenario registry when its branch merges. No scenario lists this ADR before that example exists.
The `payment-reconciliation` scenario reads text PDF files and declares its PDF library a dependency
of its own project, never of the core; this decision keeps that true and does not serve it yet.

## Decision

### 1. A second add-on package, not the core
The content components live in a package of their own beside `workflow_engine_providers`,
`workflow_engine_content`, shipped in the same wheel, imported by nothing in the core, and
loaded only through `external_modules` (ADR 005). The core gains no component, no dependency and no
network access. The provider package's place under ADR 014 §2 becomes the pattern for a shipped
add-on rather than a single exception.

### 2. Dependencies: the standard library, one optional extra for PDF
Everything that the standard library can do is written on it. Writing a PDF needs a third-party
library; it is declared as an optional extra of the distribution (`pdf`), never in the core
dependencies. The PDF components live in a submodule of their own that the configuration names
separately, so an installation without the extra that names it fails at load with a configuration
error (ADR 005), not in the middle of a run. The library is reportlab (BSD), approved by the owner
in the implementation session that wrote the component.

### 3. The first slice is the one the digest needs
- **Fetch a page** over `http` or `https` into a text artifact, with a timeout, a bound on the size
  of the body and a bound on redirects; the body never enters `state.params`, which is written every
  turn and carried by the journal and the report — a parameter holds a reference to the artifact
  (ADR 020). A failed fetch is an error value, never an exception, under one code of a closed set —
  a timeout, an HTTP status outside success, a body over its bound, a scheme refused or too many
  redirects — so the guards of the node route each apart: a timeout may be retried where a missing
  page is handed over. A body over its bound fails; it is never truncated, because a cut page loses
  content unseen. The bound is counted in bytes of the body and protects the process; the size of a
  piece given to a model is a separate budget (below).
- **The text of an HTML page**, on `html.parser`: the visible text with scripts, styles and markup
  dropped, taken from the elements a configured ordered list of tag names selects. The first tag of
  the list that occurs in the page gives the text — every occurrence of it, in document order, a
  nested occurrence counted once; the list defaults to `main`, `article`, `body`, so the fallback to
  the whole body is an entry of the default, not a hidden rule. `body` names the body of the document
  as HTML defines it: where the markup omits its tags, the visible text outside `head` and `title` is
  the body. A list none of whose tags occurs is an
  error value with its own code, never an empty text. Only tag names are accepted: no classes, no
  selectors, no per-site extraction rules.
- **The sections of an HTML page**, so a model is given only the sections a step chose: one function
  writes the numbered headings of a page, another the text of the sections named by their numbers.
  The container is chosen by the tag list above; a configured heading tag, `h2` by default, cuts the
  page, a section ending at the next heading of the same or a higher level; the text before the first
  heading is section `0`. A section is chosen by its number, never by its heading text, which a model
  may reword; a choice that is not a list of numbers of the outline, and an empty choice, are error
  values with codes of their own.
- **A document written as PDF** from a text or Markdown artifact the run already composed (ADR 020).
  Markdown is rendered in a declared subset — headings, paragraphs, lists, links, emphasis, thematic
  breaks, inline code — by the
  package's own parser onto the primitives of the PDF library; anything outside the subset is written
  as its text. The text is Unicode: a font covering it ships in the package with its licence, because
  the built-in fonts of PDF libraries cover only Latin-1, and a model's text carries typographic
  quotes and dashes. Fallback fonts for mathematical signs, arrows and symbols ship beside it, each
  character the main font lacks set in the fallback that has it, and a monospaced face sets code. A
  character no shipped font covers is written as it stands and listed in the record of the visit
  (ADR 021), never replaced and never a failure.

Splitting a text too large for the model stays the existing `split_text_to_deque` with a size the
workflow declares. Markdown output already exists through ADR 020 template rendering.

### 4. The fetch knows nothing of a site's terms
What may be fetched and published is the operator's responsibility, stated on the help surface of
the fetch component; the component neither reads `robots.txt` nor refuses an address.

## Alternatives considered
- **All in the core.** Available with no configuration line. Rejected: writing a PDF makes a
  third-party library a core dependency, and the core takes on the network and its failure modes
  for every installation, used or not.
- **Hybrid: the standard-library parts in the core, PDF in the add-on.** Rejected: one capability
  split over two places, and the network still enters the core.
- **A module of the example, its library in a dependency group** (the note's first answer). Keeps
  the delivery untouched. Rejected by the owner: the engine is to run something useful on its
  delivery, and a dependency group is not installed by an operator who takes the wheel.
- **A separate project in `examples/` as a workspace member.** The cleanest boundary. Rejected: a
  second project and lock for what is still one package of the same repository.
- **A fetched body into a parameter, or a configured choice of parameter or artifact.** Rejected: a
  page of hundreds of kilobytes in `state.params` swells the state written every turn, the journal and
  the report; a choice doubles the test and help surface for a case the artifact reference covers.
- **One error code for every failed fetch, the cause in its message.** Rejected: guards route on the
  code, so a retryable timeout and a missing page would take one path. Truncating a body over its
  bound instead of failing was weighed and rejected for the content it loses unseen.
- **The text of the whole body, always.** Rejected: navigation, footers and link lists reach the
  model, take its context and degrade the summary. A fixed `main`/`article`/`body` chain was weighed
  and widened to a configured list with that chain as its default, so an author can name the elements
  a page keeps its content in.
- **PDF from plain text only.** Rejected: the composed Markdown loses its headings and lists, and the
  delivered document reads as a dump.
- **Latin-1 with replaced characters instead of a shipped font.** Rejected: it alters the model's text
  silently; the shipped font costs the size of the wheel and a licence carried in the delivery.

## Consequences
- Costs: a second supported package with its help entries and tests, the tests never reaching the
  network; one optional extra and its library; the shipped font files — main, fallback and monospaced —
  and their licence; a small Markdown parser and a per-character font fallback the project owns; the
  project owns the failure modes of a fetch.
- A text a workflow reads onto the bus for a prompt stays in the state while its page is worked on:
  a prompt names an artifact only by its path. The rehearsal of session `2026-11-28-implementation-1`
  measured 872 KB of state for a page of 454 KB of text, the text and its part deque; the peak is
  about twice the largest page, bounded by the fetch's body bound, and does not accumulate. Accepted
  in session `2026-11-28-architecture-1`.
- Enables: the documentation digest of step 19 and any workflow over published text from a bare
  install plus one configuration line.
- Closes off: content components entering the core without superseding this decision.
- Leaves open: reading text out of a PDF; a report written as HTML; splitting by the context window
  a provider declares rather than by a declared size, which needs the provider configuration visible
  to a function and a size counted in tokens; per-site extraction rules — classes or selectors beyond
  tag names; Markdown beyond the declared subset; a reference to the content of an artifact in
  template text, so a prompt names a text without reading it onto the bus (note
  `2026-11-28-artifact-content-in-template-text`).

## Related ADRs
- ADR 005 — the external-module loading this package relies on.
- ADR 014 — the first shipped add-on package, whose place this decision repeats; the `llm` node the
  components feed.
- ADR 020 — the composed text or Markdown artifact a PDF is written from.
- ADR 022 — the report published beside the deliverable of the demonstration.
- ADR 024 — the constraint the digest's `json` replies carry, its answers typed `str`.

## Implementation notes

- The package is `workflow_engine_content`. Naming it registers `fetch_url_to_artifact`,
  `html_text_to_artifact`, `html_outline_to_artifact` and `html_sections_to_artifact`; the PDF
  component `write_pdf_artifact` lives in `workflow_engine_content.pdf`, named in
  `external_modules` on its own. Naming only the submodule also imports the package, so the
  standard-library components register with it.
- Fetch: a GET with its own redirect loop instead of the `urllib` handler, which accepts a
  redirect to `ftp` and counts against fixed limits of its own. The closed set is
  `fetch_timeout`, `fetch_connection_error`, `fetch_http_status`, `fetch_body_too_large`,
  `fetch_body_not_text`, `fetch_scheme_refused`, `fetch_too_many_redirects`. The session added two
  codes to the five of §3 with the owner's approval: a host that cannot be reached, and a body that
  does not decode in its declared charset. The body is decoded with the charset the response
  declares, UTF-8 where it declares none, and written as UTF-8. The output text is the address the
  body finally came from. Defaults: 30 seconds, 5 MiB, 5 redirects. A bound that is not positive is
  a configuration fault (`FunctionRuntimeError`), not a code of the set.
- HTML text: one `html.parser` pass collects every candidate tag; block elements end a paragraph,
  `br` a line, `pre` keeps its whitespace, and `script`, `style`, `noscript`, `template` are
  dropped with their content. The codes are `html_text_no_tag`, `html_text_empty` (a tag that
  occurs with no visible text), `html_text_invalid_tags`, `html_text_read_error`,
  `html_text_write_error`. The output text is the tag that gave the text. The implied body is
  collected in the same pass: where `body` is listed and the markup has no `body` tag, the text
  outside `head` and `title` is the body, so a listed `body` always occurs, the output text stays
  `body` and a tag after it in the list is never reached; a list without `body` behaves as before.
  A `head` whose end tag is omitted ends, as in HTML, at the first start tag or visible text that
  cannot sit in it (anything but `base`, `link`, `meta`, `noscript`, `script`, `style`, `template`,
  `title`).
- Sections: `html_outline_to_artifact` and `html_sections_to_artifact` live in the module
  `html_sections`, on the parse, the container choice and the rendering of the HTML text, which
  marks where every heading starts and ends. A heading of `heading_tag` (default `h2`) or a higher
  level starts a section, so an `h1` between two `h2` starts a section of its own rather than leaving
  its text in none. The outline is one line per section, `3. Request Methods`, section `0` listed as
  `0. (text before the first heading)` only when it carries text and a heading with none as
  `(heading without text)`, an empty heading the markup never closes being one of its own; its
  output text is the number of headed sections, `0` for a page with no headings. `sections` must be a list of integers, a boolean or a string of digits being
  `html_sections_invalid`; a number the outline does not list is `html_sections_out_of_range`, an
  empty list `html_sections_none_chosen`, checked before the page is read. The chosen sections are
  written in document order, a repeated number once, joined by an empty line, and the output text is
  the numbers written, `2, 4`. Both share the codes of the HTML text for the list, the source, the
  container and the write, and `allow_overwrite`; a `heading_tag` other than `h1` to `h6` is a
  configuration fault (`FunctionRuntimeError`).
- The standard-library components write through the ADR 020 artifact write, so a name or path
  conflict reads `artifact_overwritten` or `artifact_path_conflict` as for every composed artifact.
- They take an opt-in `allow_overwrite`, added in session `2026-11-27-implementation-3` with the
  owner's approval, because a node that runs once per page of a list writes the same name on every
  pass and nothing in a definition gives a pass a name of its own. It rewrites only the artifact the
  name already registers at the same path, recorded as an `overwritten` artifact event; an existing
  name at another path, or a path backing another artifact, is refused as without it. Weighed and
  not taken: template text in the components' address and name, which ties the pages to one address
  scheme, and template text in every function argument of the core, an ADR 016 extension.
- PDF: the library is reportlab (BSD), the `pdf` extra pinned to `>=5.1,<6`, approved by the owner;
  the development group installs the extra so the tests run in CI. The font is Noto Sans in four
  faces under the SIL Open Font License 1.1, shipped with `OFL.txt` in `workflow_engine_content/fonts`.
  The document is laid out in memory and written only once complete. The subset maps onto reportlab
  paragraphs: list nesting is the indentation of a paragraph with a bullet, a numbered item keeps
  the number written, and inline markup that does not nest falls back to the escaped text of its
  paragraph. The codes are `pdf_invalid_format`, `pdf_read_error`, `pdf_empty`,
  `pdf_layout_error`, `pdf_write_error`. A `source_format` of `text` keeps every line break and
  reads no markup.
- PDF glyphs: Noto Sans Math, Noto Sans Symbols 2 and Noto Sans Mono ship beside Noto Sans, the
  regular face of each, taken unhinted from the releases of the `notofonts` project, under the same
  SIL Open Font License 1.1; `OFL.txt` carries the copyright line of each source repository and
  the notice Noto Sans Math states in its own name table. The wheel takes them with the package directory, no packaging change. Coverage is read from each
  font's cmap: a character the font of its run lacks is wrapped in the first font of its chain that
  has it — Noto Sans, then Math, then Symbols 2; for code Mono, then Noto Sans, Math, Symbols 2 —
  judged on the regular face, and a fallback character in bold or italic text is set in the regular
  face of its font. A bullet the main font lacks is drawn in the fallback that has it. A control
  character is no glyph. A character no shipped font covers is written as it stands and listed under
  `missing_glyphs` in the `details` of the visit, a map of code points to their count in code point
  order, `{"U+1F600": 2}`, the key absent when nothing is missing; a paragraph whose markup does not
  nest counts its characters once.
- PDF subset: a thematic break is a line of only `-`, `*` or `_`, three or more, up to three spaces
  before it, after an empty line or as the first line, drawn as a rule; right below a text it stays
  that text's. Inline code is a backtick span, a longer run of backticks carrying a shorter one and
  one padding space on each side dropped; its text reads no markup. Inline code, fenced blocks and
  tables are set in Noto Sans Mono; a plain text source stays in Noto Sans.
- Without the extra, importing the submodule raises `WorkflowConfigurationError` naming
  `workflow-engine[pdf]`.
- The documentation-digest example and its headings-first variant write the entries of the digest
  with the core function `render_template_to_param`, which belongs to ADR 020, not to this package:
  a summary node answers `page_title` and `page_summary` in `format: json`, every page — summarized,
  skipped or left out — appends one entry rendered from `documentation-digest-entry.tmpl` beside the
  definitions, its source line carrying the address the run fetched, and the editor model answers
  only the title and the opening paragraph, assembled with the entries by
  `render_template_to_artifact` from `documentation-digest.tmpl`.
- The headings-first variant reads a page by its sections: its plan node answers `sections` typed
  `list` from the outline; `html_sections_none_chosen` routes an off-topic page to the skip,
  `html_sections_invalid` and `html_sections_out_of_range` and an outline of `0` sections to reading
  the page whole, and its tag list is `main`, `article`, `body` without `pre`.
- Test surface: the fetch against a loopback server only (every code, both size checks, the
  redirect bound, the user agent); the HTML text and the implied body per rule; the outline and
  the sections per rule; the Markdown subset and inline markup per rule; the glyph fallback and the
  missing glyphs on the cmaps of the shipped fonts; the PDF as written bytes with the fonts embedded;
  the load of the package, of the submodule and of the submodule without its library.

## Change log
- 2026-11-27: opened as Draft in session `2026-11-27-architecture-2`.
- 2026-11-27: session `2026-11-27-architecture-3` fixed in §3 that a fetched body goes to an artifact
  only, that the text of a page comes from a configured ordered list of tag names defaulting to
  `main`, `article`, `body`, that the PDF renders a declared Markdown subset in a shipped Unicode
  font, and that a failed fetch has a closed set of codes with a body over its bound failing, never
  truncated; moved to Implementing.
- 2026-11-27: session `2026-11-27-implementation-1` built the package and recorded the
  implementation notes: the two fetch codes added to the closed set, the PDF library reportlab
  and the font Noto Sans with their licences.
- 2026-11-28: session `2026-11-27-implementation-3` added the `allow_overwrite` opt-in of the two
  standard-library components and the documentation-digest example, the class 4 evidence named in
  the Consumer.
- 2026-11-28: session `2026-11-28-architecture-1`, on the findings of the live rehearsal, amended §3:
  `body` names the implied body of the document, the sections of a page are read by number, the PDF
  subset gains the thematic break and inline code, and fallback and monospaced fonts ship with the
  missing glyphs listed in the record; the Consequences record the measured peak of the bus and leave
  open a reference to the content of an artifact. The source lines of the digest move to the new core
  function `render_template_to_param`, which enters the core under ADR 020, not this decision.
- 2026-11-28: session `2026-11-28-implementation-3` rebuilt both digest definitions on
  `render_template_to_param` and recorded in the implementation notes how the example uses it.
- 2026-11-28: session `2026-11-28-implementation-4` built the implied body and the two section
  functions, rebuilt the headings-first variant on them without `pre`, and recorded their codes and
  defaults in the implementation notes.
- 2026-11-28: session `2026-11-28-implementation-5` shipped the fallback and monospaced fonts with
  their licence, the per-character fallback with `missing_glyphs` in the record, the thematic break
  and inline code, and recorded them in the implementation notes.
- 2026-11-28: session `2026-11-28-documentation-1` aligned §1 and §2 with the delivered package name
  and library, listed ADR 024 among the related decisions, and carried the package into `README.md`
  and the overview; frozen at the merge of the branch.
- 2026-11-28: Accepted at the merge of its branch into `development`.
