# The content of an artifact as a reference in template text

- **Date:** 2026-11-28
- **Trigger:** session `2026-11-28-architecture-1`, question 4: in the live rehearsal of the
  documentation digest the page text and its part deque sat on the bus, the state of a stopped
  RFC 9110 run reaching 872 KB, written every turn.
- **Status:** `open`
- **Affected:** ADR 016 (the references of template text), ADR 014 (the prompt of the `llm` node),
  ADR 023 (the text artifact of a page, the split of a large page), `split_text_to_deque`

## The observation

A model can be given the text of a file only through a parameter. `${artifact.<name>}` resolves to
the path of the artifact, not to its content, so a workflow that summarizes a fetched page reads the
text artifact into `state.params` (`read_text_file`) before the prompt can name it, and the split
branch then holds the same text again as a deque of parts. The peak is about twice the largest page,
bounded by the fetch's body bound; it does not accumulate, since the deque drains and the next page
overwrites the text. Session `2026-11-28-architecture-1` accepted that bound for now (decision 4).

## The idea

A reference form in template text that resolves to the content of a text artifact — working form
`${artifact_text.<name>}` — so a prompt names the file and the text never enters the bus. With it:

- `read_text_file` before a prompt disappears from every workflow;
- the split of a large text can write its parts as artifacts and keep only their names in the deque,
  so the state carries references, not text;
- the prompt artifacts of an audited call (ADR 014) still record what the model was given.

## Open questions

- A new reference form in an accepted ADR 016: an ADR of its own, or a superseding of ADR 016?
- What bounds the content a reference may pull into a prompt, and what a binary or non-UTF-8 artifact
  resolves to — an error value or a run failure, as an unresolved reference is today?
- Is a reference whose value is read from disk at presentation still the same mechanism, given that
  the artifact may change between turns while a parameter does not?
- Which scenario names the need: the digest's peak is bounded today, so the trigger is a workflow
  whose text has no bound of its own.

## A related limit: inline template text and whole-value references

Session `2026-11-28-implementation-3` found that the engine resolves every function argument as a
whole-value reference before the function runs, so the inline `template_text` of
`render_template_to_param` that is nothing but a `param.`, `output.` or `artifact.` reference is
replaced by that value, and one that starts with such a prefix fails the run. Session
`2026-11-28-investigation-1` accepted the limit as documented in the function's help: the shipped
templates are files. Exempting the arguments a function declares as template text from that
resolution belongs to the same question of what template text in function arguments means.
