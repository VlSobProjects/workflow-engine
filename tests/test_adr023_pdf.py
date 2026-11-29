"""The PDF submodule of the content add-on of ADR 023: the Markdown subset, the layout and the load guard."""

from __future__ import annotations

import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from workflow_engine.bootstrap.component_loader import ComponentLoader
from workflow_engine.bootstrap.config_loader import WorkflowEngineConfiguration
from workflow_engine.bootstrap.module_loader import load_modules
from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.models.state import ActionParameter, StateModel, StateReadOnlyView
from workflow_engine.output import WorkflowArtifact
from workflow_engine.registry.function_registry import FUNCTION_REGISTRY
from workflow_engine_content.pdf import (
    FONT_DIR,
    FONT_FAMILY,
    MAIN_CHAIN,
    MATH_FONT,
    MISSING_GLYPHS,
    MONO_CHAIN,
    MONO_FONT,
    PDF_EMPTY,
    PDF_INVALID_FORMAT,
    SINGLE_FACE_FONTS,
    SYMBOLS_FONT,
    Heading,
    ListItem,
    LiteralLines,
    TextParagraph,
    ThematicBreak,
    bullet_font,
    font_coverage,
    glyph_record,
    inline_markup,
    literal_markup,
    parse_markdown,
    parse_text,
    set_glyphs,
    write_pdf_artifact,
)

PDF_MODULE = "workflow_engine_content.pdf"
PACKAGE_FUNCTIONS = (
    "fetch_url_to_artifact",
    "html_text_to_artifact",
    "html_outline_to_artifact",
    "html_sections_to_artifact",
    "html_sections_to_params",
    "write_pdf_artifact",
)
DASH, LEFT_QUOTE, RIGHT_QUOTE = "\u2014", "\u201c", "\u201d"


@pytest.fixture
def build_state(tmp_path):
    def build(artifacts: dict[str, WorkflowArtifact] | None = None) -> StateReadOnlyView:
        state = StateModel(
            timestamp=datetime.now(tz=UTC),
            work_dir=tmp_path,
            schema_version="1",
            flow_id="test",
            session_id="test-session-id",
            params={"unused": ActionParameter.create(name="unused", value="", source_node_id="test_node_id")},
            artifacts=artifacts or {},
            current_node_id="test_node_id",
        )
        return StateReadOnlyView.from_state(state)

    return build


def source_artifact(tmp_path: Path, text: str, name: str = "digest", suffix: str = ".md"):
    relative = Path(name + suffix)
    target = tmp_path / "artifacts" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return {name: WorkflowArtifact(relative, datetime.now(tz=UTC), description="source")}


class TestTheMarkdownSubset:
    def test_atx_headings_keep_their_level_and_drop_closing_hashes(self):
        assert parse_markdown("# One\n### Three ###\n###### Six") == [
            Heading(1, "One"),
            Heading(3, "Three"),
            Heading(6, "Six"),
        ]

    def test_a_paragraph_joins_its_lines_and_ends_at_an_empty_line(self):
        assert parse_markdown("first line\nsecond line\n\nnext") == [
            TextParagraph("first line second line"),
            TextParagraph("next"),
        ]

    def test_list_items_nest_by_indentation_and_keep_a_numbered_marker(self):
        text = "- top\n  - nested\n    - deeper\n- back\n\n1. first\n2. second"

        assert parse_markdown(text) == [
            ListItem(0, "-", "top"),
            ListItem(1, "-", "nested"),
            ListItem(2, "-", "deeper"),
            ListItem(0, "-", "back"),
            ListItem(0, "1.", "first"),
            ListItem(0, "2.", "second"),
        ]

    def test_a_line_right_below_an_item_continues_it(self):
        assert parse_markdown("- an item\nthat wraps") == [ListItem(0, "-", "an item that wraps")]

    def test_a_fenced_block_and_a_table_keep_their_lines_and_are_set_monospaced(self):
        text = "```python\ndef f():\n    return 1\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"

        assert parse_markdown(text) == [
            LiteralLines(("def f():", "    return 1"), monospaced=True),
            LiteralLines(("| a | b |", "|---|---|", "| 1 | 2 |"), monospaced=True),
        ]

    @pytest.mark.parametrize("line", ["---", "***", "___", "-----", "   ***", "___  "])
    def test_a_line_of_only_three_or_more_rule_characters_after_an_empty_line_is_a_thematic_break(self, line):
        assert parse_markdown(f"before\n\n{line}\n\nafter") == [
            TextParagraph("before"),
            ThematicBreak(),
            TextParagraph("after"),
        ]

    def test_a_thematic_break_may_open_the_document(self):
        assert parse_markdown("---\ntext") == [ThematicBreak(), TextParagraph("text")]

    def test_a_rule_line_right_below_a_text_stays_part_of_that_text(self):
        assert parse_markdown("text\n---") == [TextParagraph("text ---")]

    @pytest.mark.parametrize("line", ["--", "-*-", "- - -x", "---a"])
    def test_a_line_that_is_not_only_one_rule_character_three_times_or_more_is_no_break(self, line):
        assert ThematicBreak() not in parse_markdown(f"\n{line}")

    def test_a_thematic_break_ends_a_list(self):
        assert parse_markdown("- one\n\n***\n\n  - two") == [
            ListItem(0, "-", "one"),
            ThematicBreak(),
            ListItem(0, "-", "two"),
        ]

    def test_a_thematic_break_is_drawn_as_a_rule(self):
        from reportlab.platypus import HRFlowable

        from workflow_engine_content.pdf import _flowables

        drawn = _flowables([TextParagraph("above"), ThematicBreak(), TextParagraph("below")], Counter())

        assert [type(flowable) for flowable in drawn].count(HRFlowable) == 1
        assert isinstance(drawn[1], HRFlowable)

    def test_markup_outside_the_subset_is_written_as_its_text(self):
        assert parse_markdown("> quoted\n\nSetext\n===") == [TextParagraph("> quoted"), TextParagraph("Setext ===")]

    def test_plain_text_keeps_every_line_break_and_reads_no_markup(self):
        assert parse_text("# not a heading\nsecond\n\n- not an item") == [
            LiteralLines(("# not a heading", "second")),
            LiteralLines(("- not an item",)),
        ]


class TestInlineMarkup:
    def test_strong_and_emphasis_in_both_spellings(self):
        assert inline_markup("**a** __b__ *c* _d_") == "<b>a</b> <b>b</b> <i>c</i> <i>d</i>"

    def test_an_underscore_inside_a_word_is_not_emphasis(self):
        assert inline_markup("snake_case_name and 2*3*4") == "snake_case_name and 2*3*4"

    def test_the_text_is_escaped_before_it_is_read_as_markup(self):
        assert inline_markup("a <b> & c") == "a &lt;b&gt; &amp; c"

    def test_a_link_to_http_https_or_mailto_becomes_a_link(self):
        markup = inline_markup("[site](https://example.org/?a=1&b=2) [mail](mailto:x@example.org)")

        assert '<a href="https://example.org/?a=1&amp;b=2"' in markup
        assert '<a href="mailto:x@example.org"' in markup

    def test_a_link_to_any_other_scheme_stays_its_text(self):
        assert inline_markup("[run](javascript:alert)") == "[run](javascript:alert)"

    def test_a_run_of_spaces_in_a_literal_line_survives(self):
        assert literal_markup("  a  <b>") == "&nbsp;&nbsp;a&nbsp;&nbsp;&lt;b&gt;"

    def test_inline_code_is_set_in_the_monospaced_font_and_reads_no_markup(self):
        assert inline_markup("run `a **b** [l](https://e.org) <c>` now") == (
            f'run <font name="{MONO_FONT}">a **b** [l](https://e.org) &lt;c&gt;</font> now'
        )

    def test_inline_code_inside_strong_keeps_both(self):
        assert inline_markup("**see `x`**") == f'<b>see <font name="{MONO_FONT}">x</font></b>'

    def test_a_double_backtick_span_carries_a_backtick_and_one_padding_space_is_dropped(self):
        assert inline_markup("`` a`b ``") == f'<font name="{MONO_FONT}">a`b</font>'

    def test_an_unclosed_backtick_stays_its_text(self):
        assert inline_markup("a ` b") == "a ` b"


def first_point(points: frozenset[int] | set[int]) -> str:
    """The first printable character of a set of code points taken from the cmaps."""
    printable = sorted(point for point in points if chr(point).isprintable() and not chr(point).isspace())
    assert printable, "the shipped fonts no longer have a character for this case"
    return chr(printable[0])


class TestGlyphFallback:
    """Cases are chosen from the cmaps of the shipped fonts, so a font update cannot make a test vacuous."""

    def test_the_main_font_lacks_the_signs_the_fallbacks_were_shipped_for(self):
        coverage = font_coverage()
        uncovered = "\u2265\u2264\u2260\u2248\u221e\u221a\u2211\u2206\u2192\u2713\u2717\u26a0"

        assert all(ord(char) not in coverage[FONT_FAMILY] for char in uncovered)
        assert all(any(ord(char) in coverage[font] for font in MAIN_CHAIN[1:]) for char in uncovered)

    def test_a_character_the_main_font_lacks_is_set_in_the_math_fallback(self):
        coverage = font_coverage()
        sign = first_point(coverage[MATH_FONT] - coverage[FONT_FAMILY] - set(range(0x80)))

        assert set_glyphs(f"a{sign}b", MAIN_CHAIN, Counter()) == f'a<font name="{MATH_FONT}">{sign}</font>b'

    def test_a_character_only_the_symbols_font_has_is_set_in_it(self):
        coverage = font_coverage()
        symbol = first_point(coverage[SYMBOLS_FONT] - coverage[MATH_FONT] - coverage[FONT_FAMILY])

        assert set_glyphs(symbol, MAIN_CHAIN, Counter()) == f'<font name="{SYMBOLS_FONT}">{symbol}</font>'

    def test_consecutive_characters_of_one_fallback_share_one_wrap(self):
        coverage = font_coverage()
        sign = first_point(coverage[MATH_FONT] - coverage[FONT_FAMILY] - set(range(0x80)))

        assert set_glyphs(sign * 3, MAIN_CHAIN, Counter()) == f'<font name="{MATH_FONT}">{sign * 3}</font>'

    def test_a_control_character_is_no_glyph_and_neither_wrapped_nor_counted(self):
        missing: Counter[str] = Counter()

        assert set_glyphs("a\x7fb\x01", MAIN_CHAIN, missing) == "a\x7fb\x01"
        assert not missing

    def test_tags_and_entities_are_never_wrapped(self):
        markup = '<a href="https://e.org/\u2265">x</a>&amp;&#8805;'

        assert set_glyphs(markup, MAIN_CHAIN, Counter()) == markup

    def test_a_character_no_shipped_font_covers_is_written_as_it_stands_and_counted(self):
        coverage = font_coverage()
        emoji = "\U0001f600"
        assert all(ord(emoji) not in points for points in coverage.values())
        missing: Counter[str] = Counter()

        assert set_glyphs(f"a{emoji}b{emoji}", MAIN_CHAIN, missing) == f"a{emoji}b{emoji}"
        assert missing == Counter({emoji: 2})

    def test_a_monospaced_run_falls_back_to_the_main_font_first(self):
        coverage = font_coverage()
        char = first_point(coverage[FONT_FAMILY] - coverage[MONO_FONT])

        assert literal_markup(char, MONO_CHAIN) == f'<font name="{FONT_FAMILY}">{char}</font>'

    def test_a_character_of_inline_code_the_monospaced_font_lacks_is_set_in_a_fallback(self):
        coverage = font_coverage()
        sign = first_point(coverage[MATH_FONT] - coverage[MONO_FONT] - coverage[FONT_FAMILY])

        assert inline_markup(f"`{sign}`") == f'<font name="{MONO_FONT}"><font name="{MATH_FONT}">{sign}</font></font>'

    def test_a_bullet_the_main_font_lacks_is_drawn_in_the_fallback_that_has_it(self):
        coverage = font_coverage()
        expected = next(font for font in MAIN_CHAIN if 0x25E6 in coverage[font])

        assert bullet_font("\u25e6") == expected
        assert bullet_font("\u2022") == FONT_FAMILY

    def test_the_record_lists_code_points_with_their_count_in_code_point_order(self):
        assert glyph_record(Counter({"\U0001f600": 2, "\u0378": 1})) == {"U+0378": 1, "U+1F600": 2}


class TestWritePdfArtifact:
    MARKDOWN = (
        f"# Digest {DASH} {LEFT_QUOTE}release notes{RIGHT_QUOTE}\n\n"
        "A paragraph with **strong**, *emphasis* and [a link](https://example.org).\n\n"
        "- one\n  - nested\n- two\n\n"
        "1. first\n2. second\n\n"
        "```\nkept  as written\n```\n\n"
        "**an *overlap** that does not nest*\n"
    )

    def test_a_markdown_artifact_becomes_a_registered_pdf(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, self.MARKDOWN))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert result.error_code is None
        assert result.output_text == "pdf_written"
        assert result.artifacts["report"].relative_path == Path("report.pdf")
        document = (tmp_path / "artifacts" / "report.pdf").read_bytes()
        assert document.startswith(b"%PDF-")
        assert document.rstrip().endswith(b"%%EOF")

    def test_the_shipped_font_is_embedded(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, self.MARKDOWN))

        write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        document = (tmp_path / "artifacts" / "report.pdf").read_bytes()
        assert b"/FontFile2" in document

    def test_code_is_set_in_the_shipped_monospaced_font(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "```\ncode\n```\n"))

        write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert b"NotoSansMono-Regular" in (tmp_path / "artifacts" / "report.pdf").read_bytes()

    def test_a_plain_text_is_not_set_in_the_monospaced_font(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "code\n", suffix=".txt"))

        write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state, source_format="text")

        assert b"NotoSansMono" not in (tmp_path / "artifacts" / "report.pdf").read_bytes()

    def test_signs_the_main_font_lacks_embed_the_fallback_fonts(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "a \u2265 b, done \u2717\n\n---\n\nnext"))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        document = (tmp_path / "artifacts" / "report.pdf").read_bytes()
        assert result.error_code is None
        assert b"NotoSansMath-Regular" in document
        assert b"NotoSansSymbols2-Regular" in document

    def test_characters_no_shipped_font_covers_are_listed_in_the_details(self, build_state, tmp_path):
        state = build_state(
            source_artifact(tmp_path, "# Done \U0001f600\n\n- item \U0001f600\n\n```\n\U0001f680\n```\n")
        )

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert result.error_code is None
        assert result.details == {MISSING_GLYPHS: {"U+1F600": 2, "U+1F680": 1}}

    def test_the_details_carry_no_missing_glyphs_key_when_every_character_is_covered(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, self.MARKDOWN))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert MISSING_GLYPHS not in result.details

    def test_markup_that_does_not_nest_counts_its_missing_characters_once(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "**an *overlap** \U0001f600 that does not nest*\n"))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert result.details == {MISSING_GLYPHS: {"U+1F600": 1}}

    def test_a_text_artifact_is_written_in_the_text_format(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "line one\nline two\n", suffix=".txt"))

        result = write_pdf_artifact(
            source_artifact_name="digest", artifact_name="report", state=state, source_format="text"
        )

        assert result.error_code is None

    def test_an_unknown_format_is_refused(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "text"))

        result = write_pdf_artifact(
            source_artifact_name="digest", artifact_name="report", state=state, source_format="html"
        )

        assert result.error_code == PDF_INVALID_FORMAT

    def test_a_source_with_no_text_writes_nothing(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "\n   \n"))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="report", state=state)

        assert result.error_code == PDF_EMPTY
        assert not (tmp_path / "artifacts" / "report.pdf").exists()

    def test_an_unknown_source_artifact_is_refused(self, build_state):
        result = write_pdf_artifact(source_artifact_name="absent", artifact_name="report", state=build_state())

        assert result.error_code == "artifact_not_found"

    def test_an_existing_artifact_name_is_refused(self, build_state, tmp_path):
        state = build_state(source_artifact(tmp_path, "text"))

        result = write_pdf_artifact(source_artifact_name="digest", artifact_name="digest", state=state)

        assert result.error_code == "artifact_overwritten"

    def test_the_fonts_ship_with_their_licence(self):
        assert sorted(path.name for path in FONT_DIR.iterdir()) == [
            "NotoSans-Bold.ttf",
            "NotoSans-BoldItalic.ttf",
            "NotoSans-Italic.ttf",
            "NotoSans-Regular.ttf",
            "NotoSansMath-Regular.ttf",
            "NotoSansMono-Regular.ttf",
            "NotoSansSymbols2-Regular.ttf",
            "OFL.txt",
        ]
        licence = (FONT_DIR / "OFL.txt").read_text(encoding="utf-8")
        assert "SIL OPEN FONT LICENSE Version 1.1" in licence
        for repository in ("latin-greek-cyrillic", "math", "symbols"):
            assert f"Copyright 2022 The Noto Project Authors (https://github.com/notofonts/{repository})" in licence
        assert "Copyright 2022 Google LLC. All Rights Reserved." in licence
        assert set(SINGLE_FACE_FONTS.values()) <= {path.name for path in FONT_DIR.iterdir()}


class TestItLoadsOnlyWhenNamed:
    def test_the_package_alone_does_not_register_the_pdf_function(self) -> None:
        """The submodule is named separately: loading the package leaves the PDF component out. See ADR 023 \u00a72."""
        saved = {name: FUNCTION_REGISTRY.pop(name) for name in PACKAGE_FUNCTIONS if name in FUNCTION_REGISTRY}
        cached = {name: module for name, module in sys.modules.items() if name.startswith("workflow_engine_content")}
        for name in cached:
            del sys.modules[name]
        try:
            package_only = ComponentLoader(
                WorkflowEngineConfiguration(external_modules=("workflow_engine_content",))
            ).load_all()
            assert "write_pdf_artifact" not in package_only["External components"]["Functions"]

            with_pdf = ComponentLoader(WorkflowEngineConfiguration(external_modules=(PDF_MODULE,))).load_all()
            assert "write_pdf_artifact" in with_pdf["External components"]["Functions"]
        finally:
            FUNCTION_REGISTRY.update(saved)
            sys.modules.update(cached)

    def test_without_the_extra_the_submodule_fails_at_load_with_a_configuration_error(self, monkeypatch) -> None:
        """A missing library is found when the configuration is loaded, never in the middle of a run."""
        # A submodule already imported would be served from the cache past its missing parent, so every
        # cached module of the library is hidden, not only the top one.
        for name in [name for name in sys.modules if name == "reportlab" or name.startswith("reportlab.")]:
            monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.setitem(sys.modules, "reportlab", None)
        monkeypatch.delitem(sys.modules, PDF_MODULE)

        with pytest.raises(WorkflowConfigurationError, match=r"workflow-engine\[pdf\]"):
            load_modules((PDF_MODULE,), source="External components")
