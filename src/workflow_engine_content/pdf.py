"""A text or Markdown artifact written as a PDF document. See ADR 023 §2 and §3.

This submodule is named in ``external_modules`` on its own, because its library is the optional
``pdf`` extra of the distribution: an installation that names it without the extra fails at load with
a configuration error (ADR 005), never in the middle of a run.

Markdown is read in a declared subset - ATX headings, paragraphs, bullet and numbered lists nested by
indentation, links, strong and emphasis - by the parser below, and laid onto the paragraph primitives
of reportlab. Anything outside the subset is written as its text: a fenced block and a table keep
their lines, any other markup keeps its characters. The text is set in Noto Sans, shipped beside this
module with its licence, because the built-in fonts of PDF libraries cover only Latin-1 and a model's
text carries typographic quotes and dashes.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Final
from xml.sax.saxutils import escape

from workflow_engine.exceptions import WorkflowConfigurationError

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer
    from reportlab.platypus.doctemplate import LayoutError
except ImportError as import_error:
    raise WorkflowConfigurationError(
        "Module 'workflow_engine_content.pdf' needs the optional 'pdf' extra of the distribution: "
        f"install 'workflow-engine[pdf]'. Import failed: {import_error}"
    ) from import_error

from workflow_engine.actions.create_artifact_functions import check_artifact
from workflow_engine.models.state import ARTIFACT_NOT_FOUND, StateReadOnlyView
from workflow_engine.output import ActionNodeOutput, WorkflowArtifact
from workflow_engine.registry.function_registry import register_function
from workflow_engine.validators.functions_validators import not_empty_str_arg_validator

PDF_INVALID_FORMAT = "pdf_invalid_format"
PDF_READ_ERROR = "pdf_read_error"
PDF_EMPTY = "pdf_empty"
PDF_LAYOUT_ERROR = "pdf_layout_error"
PDF_WRITE_ERROR = "pdf_write_error"

SOURCE_FORMATS: Final[tuple[str, ...]] = ("markdown", "text")

FONT_DIR: Final[Path] = Path(__file__).resolve().parent / "fonts"
FONT_FAMILY: Final[str] = "WorkflowEngineNotoSans"
_FONT_FACES: Final[dict[str, str]] = {
    "normal": "NotoSans-Regular.ttf",
    "bold": "NotoSans-Bold.ttf",
    "italic": "NotoSans-Italic.ttf",
    "boldItalic": "NotoSans-BoldItalic.ttf",
}

LINK_SCHEMES: Final[tuple[str, ...]] = ("http://", "https://", "mailto:")


# --- The Markdown subset -------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Heading:
    level: int
    text: str


@dataclass(frozen=True, slots=True)
class TextParagraph:
    text: str


@dataclass(frozen=True, slots=True)
class ListItem:
    depth: int
    marker: str
    text: str


@dataclass(frozen=True, slots=True)
class LiteralLines:
    """Lines outside the subset whose breaks carry meaning: a fenced block or a table."""

    lines: tuple[str, ...]


type Block = Heading | TextParagraph | ListItem | LiteralLines

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_EMPTY_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]*$")
_LIST_ITEM = re.compile(r"^([ \t]*)([-*+]|\d{1,9}[.)])[ \t]+(\S.*)$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_TABLE_ROW = re.compile(r"^[ \t]*\|")


def parse_markdown(text: str) -> list[Block]:
    """Read a text into the blocks of the declared subset; everything else becomes a paragraph."""
    blocks: list[Block] = []
    paragraph: list[str] = []
    list_indents: list[int] = []
    lines = text.splitlines()
    index = 0

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append(TextParagraph(" ".join(part.strip() for part in paragraph)))
            paragraph.clear()

    while index < len(lines):
        line = lines[index]
        index += 1

        if not line.strip():
            flush_paragraph()
            continue

        fence = _FENCE.match(line)
        if fence:
            flush_paragraph()
            list_indents.clear()
            literal: list[str] = []
            while index < len(lines) and not lines[index].strip().startswith(fence.group(1)):
                literal.append(lines[index])
                index += 1
            index += 1
            if literal:
                blocks.append(LiteralLines(tuple(literal)))
            continue

        if _TABLE_ROW.match(line):
            flush_paragraph()
            list_indents.clear()
            rows = [line.strip()]
            while index < len(lines) and _TABLE_ROW.match(lines[index]):
                rows.append(lines[index].strip())
                index += 1
            blocks.append(LiteralLines(tuple(rows)))
            continue

        heading = _HEADING.match(line)
        if heading or _EMPTY_HEADING.match(line):
            flush_paragraph()
            list_indents.clear()
            if heading and heading.group(2):
                blocks.append(Heading(len(heading.group(1)), heading.group(2)))
            continue

        item = _LIST_ITEM.match(line)
        if item:
            flush_paragraph()
            indent = len(item.group(1).expandtabs(4))
            while list_indents and indent < list_indents[-1]:
                list_indents.pop()
            if not list_indents or indent > list_indents[-1]:
                list_indents.append(indent)
            blocks.append(ListItem(len(list_indents) - 1, item.group(2), item.group(3).strip()))
            continue

        last = blocks[-1] if blocks else None
        if not paragraph and isinstance(last, ListItem) and _continues_item(lines, index - 1):
            blocks[-1] = ListItem(last.depth, last.marker, f"{last.text} {line.strip()}")
            continue

        list_indents.clear()
        paragraph.append(line)

    flush_paragraph()
    return blocks


def _continues_item(lines: list[str], index: int) -> bool:
    """A line right below a list item, or indented below it after an empty line, belongs to the item."""
    previous = lines[index - 1] if index > 0 else ""
    return bool(previous.strip()) or lines[index].startswith(("  ", "\t"))


def parse_text(text: str) -> list[Block]:
    """Read a plain text: paragraphs are separated by empty lines and keep their line breaks."""
    blocks: list[Block] = []
    current: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line.strip():
            current.append(line.rstrip())
        elif current:
            blocks.append(LiteralLines(tuple(current)))
            current = []
    return blocks


# noinspection RegExpRedundantEscape
_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_STRONG = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)")
_EMPHASIS = re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![*\w])|(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)")


def inline_markup(text: str) -> str:
    """Turn the inline subset - links, strong, emphasis - into reportlab paragraph markup.

    The text is escaped first, so a character of the page is never read as markup; a link whose
    address is not http, https or mailto stays its text.
    """
    escaped = escape(text)

    def link(match: re.Match[str]) -> str:
        label, address = match.group(1), match.group(2)
        if not address.startswith(LINK_SCHEMES):
            return match.group(0)
        return f'<a href="{address.replace(chr(34), "&quot;")}" color="#1a4f9c">{label}</a>'

    marked = _LINK.sub(link, escaped)
    marked = _STRONG.sub(lambda m: f"<b>{m.group(1) or m.group(2)}</b>", marked)
    return _EMPHASIS.sub(lambda m: f"<i>{m.group(1) or m.group(2)}</i>", marked)


_SPACE_RUN = re.compile(r"^ +| {2,}")


def literal_markup(line: str) -> str:
    """Escape a line kept as written; a run of spaces survives, which a paragraph would collapse to one."""
    return _SPACE_RUN.sub(lambda m: "&nbsp;" * len(m.group(0)), escape(line))


# --- Layout --------------------------------------------------------------------------------------


def _register_fonts() -> None:
    if FONT_FAMILY in pdfmetrics.getRegisteredFontNames():
        return
    names = {}
    for face, file_name in _FONT_FACES.items():
        name = FONT_FAMILY if face == "normal" else f"{FONT_FAMILY}-{face}"
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file_name)))
        names[face] = name
    # The family maps <b> and <i> inside a paragraph onto the faces; its normal face is the family name.
    pdfmetrics.registerFontFamily(FONT_FAMILY, **names)


_BODY = ParagraphStyle(
    "body",
    fontName=FONT_FAMILY,
    bulletFontName=FONT_FAMILY,
    fontSize=10.5,
    leading=15,
    spaceAfter=6,
)
_HEADING_SIZES: Final[dict[int, float]] = {1: 20, 2: 16, 3: 13.5, 4: 12, 5: 11, 6: 10.5}
_LIST_INDENT: Final[float] = 14
_BULLETS: Final[tuple[str, ...]] = ("\u2022", "\u2013", "\u25e6")


def _heading_style(level: int) -> ParagraphStyle:
    size = _HEADING_SIZES[level]
    return ParagraphStyle(
        f"heading{level}",
        parent=_BODY,
        fontName=f"{FONT_FAMILY}-bold",
        fontSize=size,
        leading=size * 1.3,
        spaceBefore=size * 0.6,
        spaceAfter=size * 0.4,
    )


def _item_style(depth: int) -> ParagraphStyle:
    indent = _LIST_INDENT * (depth + 1)
    return ParagraphStyle(f"item{depth}", parent=_BODY, leftIndent=indent, bulletIndent=indent - 11, spaceAfter=2)


def _paragraph(markup: str, plain: str, style: ParagraphStyle, bullet: str | None = None) -> Paragraph:
    """A paragraph of the markup, or of the escaped plain text where the markup does not nest."""
    try:
        return Paragraph(markup, style, bulletText=bullet)
    except ValueError:
        return Paragraph(escape(plain), style, bulletText=bullet)


def _flowables(blocks: list[Block]) -> list[Flowable]:
    flowables: list[Flowable] = []
    for block in blocks:
        match block:
            case Heading(level, text):
                flowables.append(_paragraph(inline_markup(text), text, _heading_style(level)))
            case TextParagraph(text):
                flowables.append(_paragraph(inline_markup(text), text, _BODY))
            case ListItem(depth, marker, text):
                bullet = marker if marker[0].isdigit() else _BULLETS[depth % len(_BULLETS)]
                flowables.append(_paragraph(inline_markup(text), text, _item_style(depth), bullet))
            case LiteralLines(lines):
                flowables.append(Paragraph("<br/>".join(literal_markup(line) for line in lines), _BODY))
    flowables.append(Spacer(1, 0))
    return flowables


def render_pdf(blocks: list[Block], title: str) -> bytes:
    """Lay the blocks out on A4 pages and return the document."""
    _register_fonts()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=title,
        creator="workflow-engine",
    )
    document.build(_flowables(blocks))
    return buffer.getvalue()


# --- The registered function ---------------------------------------------------------------------


@register_function(
    decorators=[not_empty_str_arg_validator({"source_artifact_name": 0, "artifact_name": 1})],
    summary="Write a Markdown or text artifact as a PDF document",
)
def write_pdf_artifact(
    source_artifact_name: Annotated[str, "Name of the Markdown or text artifact the document is written from"],
    artifact_name: Annotated[str, "Name of the PDF artifact to create"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    source_format: Annotated[str, "How the source is read: 'markdown' (default) or 'text'"] = "markdown",
    title: Annotated[str | None, "Title in the document's properties; defaults to its first heading"] = None,
    artifact_path: Annotated[str | Path | None, "Path to the artifact"] = None,
    artifact_description: Annotated[str | None, "Description of the artifact"] = None,
) -> ActionNodeOutput:
    """Write a composed text or Markdown artifact as a PDF document a reader opens outside an editor.

    Markdown is rendered in a declared subset: '#' headings, paragraphs, '-', '*', '+' and numbered
    list items nested by indentation, '[text](address)' links to http, https or mailto, '**strong**'
    and '*emphasis*'. Anything outside the subset is written as its text: a fenced block and a table
    keep their lines, other markup keeps its characters. With 'text' every paragraph keeps its line
    breaks and nothing is read as markup. The text is set in the shipped Noto Sans, so typographic
    quotes, dashes, Greek and Cyrillic print as written.
    The output text is 'pdf_written'.
    An unknown source name returns 'artifact_not_found', a source that cannot be read as UTF-8
    'pdf_read_error', a format other than 'markdown' or 'text' 'pdf_invalid_format', and a source
    with no text in it 'pdf_empty'. A layout the library cannot place returns 'pdf_layout_error'.
    An existing artifact name returns 'artifact_overwritten', a path already backing another
    artifact 'artifact_path_conflict', and an OS error while writing 'pdf_write_error'. Nothing is
    written to disk before the whole document is laid out.
    """
    if source_format not in SOURCE_FORMATS:
        return ActionNodeOutput(
            output_text="",
            error_code=PDF_INVALID_FORMAT,
            error_msg=f"'source_format' must be one of {list(SOURCE_FORMATS)}, got {source_format!r}.",
        )
    if not state.is_artifact_exist_by_name(source_artifact_name):
        return ActionNodeOutput(
            output_text="",
            error_code=ARTIFACT_NOT_FOUND,
            error_msg=f"Source artifact '{source_artifact_name}' is not registered.",
        )
    source = state.get_artifact_absolute_path(state.get_artifacts()[source_artifact_name])
    try:
        text = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        return ActionNodeOutput(output_text="", error_code=PDF_READ_ERROR, error_msg=str(e))

    blocks = parse_markdown(text) if source_format == "markdown" else parse_text(text)
    if not blocks:
        return ActionNodeOutput(
            output_text="",
            error_code=PDF_EMPTY,
            error_msg=f"Artifact '{source_artifact_name}' carries no text to write.",
        )

    relative_path = state.get_artifact_relative_path(artifact_path if artifact_path else artifact_name + ".pdf")
    conflict = check_artifact(artifact_name, relative_path, state)
    if conflict is not None:
        return conflict

    first_heading = next((block.text for block in blocks if isinstance(block, Heading)), None)
    try:
        document = render_pdf(blocks, title or first_heading or artifact_name)
    except LayoutError as e:
        return ActionNodeOutput(output_text="", error_code=PDF_LAYOUT_ERROR, error_msg=str(e))

    absolute_path = state.get_artifact_absolute_path(relative_path)
    try:
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        absolute_path.write_bytes(document)
    except OSError as e:
        return ActionNodeOutput(output_text="", error_code=PDF_WRITE_ERROR, error_msg=str(e))

    return ActionNodeOutput(
        output_text="pdf_written",
        artifacts={
            artifact_name: WorkflowArtifact(
                relative_path,
                datetime.now(tz=UTC),
                description=artifact_description
                if artifact_description
                else f"PDF of artifact '{source_artifact_name}'",
            )
        },
    )
