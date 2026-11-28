"""The PDF submodule of the content add-on of ADR 023: the Markdown subset, the layout and the load guard."""

from __future__ import annotations

import sys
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
    PDF_EMPTY,
    PDF_INVALID_FORMAT,
    Heading,
    ListItem,
    LiteralLines,
    TextParagraph,
    inline_markup,
    literal_markup,
    parse_markdown,
    parse_text,
    write_pdf_artifact,
)

PDF_MODULE = "workflow_engine_content.pdf"
PACKAGE_FUNCTIONS = (
    "fetch_url_to_artifact",
    "html_text_to_artifact",
    "html_outline_to_artifact",
    "html_sections_to_artifact",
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

    def test_a_fenced_block_and_a_table_keep_their_lines(self):
        text = "```python\ndef f():\n    return 1\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"

        assert parse_markdown(text) == [
            LiteralLines(("def f():", "    return 1")),
            LiteralLines(("| a | b |", "|---|---|", "| 1 | 2 |")),
        ]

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

    def test_the_font_ships_with_its_licence(self):
        assert sorted(path.name for path in FONT_DIR.iterdir()) == [
            "NotoSans-Bold.ttf",
            "NotoSans-BoldItalic.ttf",
            "NotoSans-Italic.ttf",
            "NotoSans-Regular.ttf",
            "OFL.txt",
        ]
        assert "SIL OPEN FONT LICENSE Version 1.1" in (FONT_DIR / "OFL.txt").read_text(encoding="utf-8")


class TestItLoadsOnlyWhenNamed:
    def test_the_package_alone_does_not_register_the_pdf_function(self) -> None:
        """The submodule is named separately: loading the package leaves the PDF component out. See ADR 023 §2."""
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
