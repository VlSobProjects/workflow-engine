# Session 2026-11-28-implementation-5

## Type
implementation

## Goal
Build decision 3 of `2026-11-28-architecture-1`: the fallback and monospaced fonts of the PDF writer
with their licence, the missing glyphs in the record of the visit, and the thematic break and inline
code in the Markdown subset.

## Completion criteria
- Noto Sans Math, Noto Sans Symbols 2 and Noto Sans Mono ship in `workflow_engine_content/fonts`
  under the SIL Open Font License 1.1, taken from the official `notofonts` releases, with `OFL.txt`
  valid for all of them, and the wheel carries them.
- The inline markup wraps each character the font of its run lacks in the first fallback that has
  it; a character no shipped font covers is written as it stands and listed as code points with their
  count under `missing_glyphs` in the `details` of the visit, absent when nothing is missing.
- A line of only `---`, `***` or `___` after an empty line is a thematic break; a backtick span is
  inline code; inline code, fenced blocks and tables are set in Noto Sans Mono.
- A test covers every rule, the fallback cases chosen from the cmaps of the shipped fonts.
- The walkthrough, the help of `write_pdf_artifact` and the ADR 023 implementation notes with a
  change-log line describe what was built.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest` pass.

## Scope boundaries
- Decisions 1, 2, 4, 5 and 6 of `2026-11-28-architecture-1` are not touched; no other Markdown
  construct joins the subset.
- No new Python dependency; no live run against a model; the registry row is added at the merge.
- `README.md` and `docs/architecture/overview.md` do not describe the PDF writer yet, so they are not
  changed here; that is a next step of `2026-11-28-architecture-1`.

## Status
`completed`

## Result
- The three fonts ship as their regular face, unhinted, from the releases `NotoSansMath-v3.000`,
  `NotoSansSymbols2-v2.008` and `NotoSansMono-v2.014`; each release carries the same OFL 1.1 text,
  so `OFL.txt` gains the copyright lines of the `math` and `symbols` repositories beside the
  existing `latin-greek-cyrillic` one, which Mono shares. Noto Sans Math states
  `Copyright 2022 Google LLC. All Rights Reserved.` in its own name table, so `OFL.txt` carries that
  notice as well (found in review). A wheel built from the branch lists all
  eight files of `fonts/`; the hatchling package list already takes the directory whole.
- `pdf.py` reads each font's cmap once (`font_coverage`) and wraps characters in `set_glyphs` after
  the inline markup is built, skipping tags and entities, so no link address or attribute is
  touched. Code spans are held out of the markup under placeholders and set in Mono with their own
  chain. A paragraph whose markup does not nest counts its missing characters once.
- `write_pdf_artifact` returns `details={"missing_glyphs": {"U+1F600": 2}}` when a character is
  covered by no shipped font, nothing otherwise; the engine carries `details` into the node record,
  which `show-records` prints.
- `ThematicBreak` is drawn as a thin rule; `LiteralLines` gains `monospaced`, set for fenced blocks
  and tables, not for a plain text source.
- Thirty-five new tests, parametrized cases counted; the PDF suite has 58, the thematic break
  checked as a drawn rule (added in review). Ruff, the format check and the test suite pass
  (1098 tests).

## Decisions
1. **The fallback order is Noto Sans, Math, Symbols 2, and code runs Mono, Noto Sans, Math,
   Symbols 2.** The decision names the fallbacks of the main font but not those of Mono; Mono lacks
   a few characters Noto Sans has and the same signs, so code takes the main font first and then
   the same fallbacks.
2. **Coverage is judged on the regular face, and a fallback character in bold or italic text is set
   in the regular face of its font.** The fallbacks ship one face each, as the task allows; the four
   Noto Sans faces differ in three rarely used code points, which do not justify a per-face check.
3. **`missing_glyphs` is a map of code points, `U+1F600`, to their count, in code point order.** The
   decision says "code points with their count"; a map is the smallest form of that.
4. **A control character is no glyph**: never wrapped and never listed, since it is not drawn.
5. **A thematic break may also open the document**, there being no text above it to belong to, and
   allows up to three leading spaces, as a heading does; a rule line right below a text stays that
   text's, as the decision's "after an empty line" requires.
6. **A bullet the main font lacks (`◦`, the third-level bullet) is drawn in the fallback that has
   it.** The bullet was printed as a missing glyph before; it is the same per-character rule applied
   to the one glyph the writer chooses itself.
7. **The fonts are the unhinted builds**: a PDF does not use hinting, and they are the smaller files.

## Open questions
None.

## Next steps
1. A `fix/` branch from `development`: the `run` result carries the error fields only for a failed
   workflow (decision 6 of `2026-11-28-architecture-1`).
2. The main live run on the remote server, both definitions, the link keeping, the calls saved by
   the sections and the `missing_glyphs` of the digest measured.
3. `README.md` and `docs/architecture/overview.md` describe the content package and the new core
   function before the branch merges.

## References
- Branch: `feature/adr_023-shipped-content-components`
- Added: `src/workflow_engine_content/fonts/NotoSansMath-Regular.ttf`,
  `src/workflow_engine_content/fonts/NotoSansSymbols2-Regular.ttf`,
  `src/workflow_engine_content/fonts/NotoSansMono-Regular.ttf`
- Changed: `src/workflow_engine_content/pdf.py`, `src/workflow_engine_content/fonts/OFL.txt`,
  `tests/test_adr023_pdf.py`, `examples/documentation-digest.md`,
  `docs/adr/adr-023-shipped-content-components.md`
- Related: ADR 021, ADR 023; session `2026-11-28-architecture-1`
