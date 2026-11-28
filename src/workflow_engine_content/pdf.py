"""A text or Markdown artifact written as a PDF document. See ADR 023 §2 and §3.

This submodule is named in ``external_modules`` on its own, because its library is the optional
``pdf`` extra of the distribution: an installation that names it without the extra fails at load with
a configuration error (ADR 005), never in the middle of a run.

Markdown is read in a declared subset - ATX headings, paragraphs, bullet and numbered lists nested by
indentation, links, strong and emphasis, thematic breaks and inline code - by the parser below, and
laid onto the paragraph primitives of reportlab. Anything outside the subset is written as its text: a
fenced block and a table keep their lines, any other markup keeps its characters. The text is set in
Noto Sans, shipped beside this module with its licence, because the built-in fonts of PDF libraries
cover only Latin-1 and a model's text carries typographic quotes and dashes. Inline code, fenced
blocks and tables are set in Noto Sans Mono. Reportlab has no per-glyph fallback, so each character
the font of its run lacks is wrapped in the first shipped font that has it - Noto Sans Math, then Noto
Sans Symbols 2 - and a character no shipped font covers is written as it stands and counted for the
record of the visit.
"""

from __future__ import annotations

import io
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Annotated, Final
from xml.sax.saxutils import escape

from workflow_engine.exceptions import WorkflowConfigurationError

try:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Flowable, HRFlowable, Paragraph, SimpleDocTemplate, Spacer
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

MISSING_GLYPHS: Final[str] = "missing_glyphs"

SOURCE_FORMATS: Final[tuple[str, ...]] = ("markdown", "text")

FONT_DIR: Final[Path] = Path(__file__).resolve().parent / "fonts"
FONT_FAMILY: Final[str] = "WorkflowEngineNotoSans"
_FONT_FACES: Final[dict[str, str]] = {
    "normal": "NotoSans-Regular.ttf",
    "bold": "NotoSans-Bold.ttf",
    "italic": "NotoSans-Italic.ttf",
    "boldItalic": "NotoSans-BoldItalic.ttf",
}
MONO_FONT: Final[str] = "WorkflowEngineNotoSansMono"
MATH_FONT: Final[str] = "WorkflowEngineNotoSansMath"
SYMBOLS_FONT: Final[str] = "WorkflowEngineNotoSansSymbols2"
# One face each: a character of bold or italic text set in one of them is set in its regular face.
SINGLE_FACE_FONTS: Final[dict[str, str]] = {
    MONO_FONT: "NotoSansMono-Regular.ttf",
    MATH_FONT: "NotoSansMath-Regular.ttf",
    SYMBOLS_FONT: "NotoSansSymbols2-Regular.ttf",
}
# The font of a run first, then the fallbacks in the order they are tried.
MAIN_CHAIN: Final[tuple[str, ...]] = (FONT_FAMILY, MATH_FONT, SYMBOLS_FONT)
MONO_CHAIN: Final[tuple[str, ...]] = (MONO_FONT, FONT_FAMILY, MATH_FONT, SYMBOLS_FONT)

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
    """Lines whose breaks carry meaning: a fenced block or a table, set monospaced, or a plain text paragraph."""

    lines: tuple[str, ...]
    monospaced: bool = False


@dataclass(frozen=True, slots=True)
class ThematicBreak:
    """A line of only '---', '***' or '___' after an empty line."""


type Block = Heading | TextParagraph | ListItem | LiteralLines | ThematicBreak

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_EMPTY_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]*$")
_LIST_ITEM = re.compile(r"^([ \t]*)([-*+]|\d{1,9}[.)])[ \t]+(\S.*)$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_TABLE_ROW = re.compile(r"^[ \t]*\|")
_THEMATIC_BREAK = re.compile(r"^ {0,3}(?:-{3,}|\*{3,}|_{3,})[ \t]*$")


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

        # Only after an empty line or as the first line: right below a text, '---' is part of that text.
        if _THEMATIC_BREAK.match(line) and (index == 1 or not lines[index - 2].strip()):
            list_indents.clear()
            blocks.append(ThematicBreak())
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
                blocks.append(LiteralLines(tuple(literal), monospaced=True))
            continue

        if _TABLE_ROW.match(line):
            flush_paragraph()
            list_indents.clear()
            rows = [line.strip()]
            while index < len(lines) and _TABLE_ROW.match(lines[index]):
                rows.append(lines[index].strip())
                index += 1
            blocks.append(LiteralLines(tuple(rows), monospaced=True))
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
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
# A code span is held out of the inline markup under a placeholder that no text carries.
_HELD = "\x00"
_HELD_SPAN = re.compile(r"\x00(\d+)\x00")


def inline_markup(text: str, missing: Counter[str] | None = None) -> str:
    """Turn the inline subset - links, strong, emphasis, inline code - into reportlab paragraph markup.

    The text is escaped first, so a character of the page is never read as markup; a link whose
    address is not http, https or mailto stays its text. The text of an inline code span reads no
    markup and is set in the monospaced font. A character the font of its run lacks is set in the
    first fallback that has it; one that no shipped font covers is counted in ``missing``.
    """
    missing = Counter() if missing is None else missing
    spans: list[str] = []

    def hold(match: re.Match[str]) -> str:
        content = match.group(2)
        if content.startswith(" ") and content.endswith(" ") and content.strip():
            content = content[1:-1]
        spans.append(content)
        return f"{_HELD}{len(spans) - 1}{_HELD}"

    # A NUL of the text is read as U+FFFD, as CommonMark reads it, so it never meets a placeholder.
    escaped = escape(_CODE_SPAN.sub(hold, text.replace(_HELD, "\ufffd")))

    def link(match: re.Match[str]) -> str:
        label, address = match.group(1), match.group(2)
        if not address.startswith(LINK_SCHEMES) or _HELD in address:
            return match.group(0)
        return f'<a href="{address.replace(chr(34), "&quot;")}" color="#1a4f9c">{label}</a>'

    marked = _LINK.sub(link, escaped)
    marked = _STRONG.sub(lambda m: f"<b>{m.group(1) or m.group(2)}</b>", marked)
    marked = _EMPHASIS.sub(lambda m: f"<i>{m.group(1) or m.group(2)}</i>", marked)
    marked = set_glyphs(marked, MAIN_CHAIN, missing)

    def code(match: re.Match[str]) -> str:
        content = set_glyphs(escape(spans[int(match.group(1))]), MONO_CHAIN, missing)
        return f'<font name="{MONO_FONT}">{content}</font>'

    return _HELD_SPAN.sub(code, marked)


_SPACE_RUN = re.compile(r"^ +| {2,}")


def literal_markup(line: str, chain: tuple[str, ...] = MAIN_CHAIN, missing: Counter[str] | None = None) -> str:
    """Escape a line kept as written; a run of spaces survives, which a paragraph would collapse to one."""
    marked = _SPACE_RUN.sub(lambda m: "&nbsp;" * len(m.group(0)), escape(line))
    return set_glyphs(marked, chain, Counter() if missing is None else missing)


# --- Fonts and the glyph fallback ----------------------------------------------------------------


def _register_fonts() -> None:
    registered = pdfmetrics.getRegisteredFontNames()
    if FONT_FAMILY not in registered:
        names = {}
        for face, file_name in _FONT_FACES.items():
            name = FONT_FAMILY if face == "normal" else f"{FONT_FAMILY}-{face}"
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file_name)))
            names[face] = name
        # The family maps <b> and <i> inside a paragraph onto the faces; its normal face is the family name.
        pdfmetrics.registerFontFamily(FONT_FAMILY, **names)
    for name, file_name in SINGLE_FACE_FONTS.items():
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file_name)))
            # A font tag inside <b> or <i> asks the family for a face: each face is the one it has.
            pdfmetrics.registerFontFamily(name, normal=name, bold=name, italic=name, boldItalic=name)


@cache
def font_coverage() -> dict[str, frozenset[int]]:
    """The code points each shipped font maps to a glyph, read from its cmap, by registered name."""
    _register_fonts()
    names = (FONT_FAMILY, *SINGLE_FACE_FONTS)
    return {name: frozenset(pdfmetrics.getFont(name).face.charToGlyph) for name in names}


_TAG_OR_ENTITY = re.compile(r"(<[^>]*>|&#?\w+;)")


def set_glyphs(markup: str, chain: tuple[str, ...], missing: Counter[str]) -> str:
    """Wrap each character of the markup's text that the run's font lacks in the first fallback that has it.

    ``chain`` is the font of the run followed by its fallbacks. Tags and entities are kept as they
    are, and a control character is no glyph. A character that no font of the chain covers is written
    as it stands and counted in ``missing``.
    """
    coverage = font_coverage()
    parts: list[str] = []
    for position, piece in enumerate(_TAG_OR_ENTITY.split(markup)):
        if position % 2:
            parts.append(piece)
            continue
        run_font: str | None = None
        run: list[str] = []
        for char in piece:
            point = ord(char)
            font = None
            if point not in coverage[chain[0]] and unicodedata.category(char) != "Cc":
                font = next((name for name in chain[1:] if point in coverage[name]), None)
                if font is None:
                    missing[char] += 1
            if font != run_font and run:
                parts.append(_font_run(run_font, "".join(run)))
                run = []
            run_font = font
            run.append(char)
        if run:
            parts.append(_font_run(run_font, "".join(run)))
    return "".join(parts)


def _font_run(font: str | None, text: str) -> str:
    return text if font is None else f'<font name="{font}">{text}</font>'


def glyph_record(missing: Counter[str]) -> dict[str, int]:
    """The missing characters as code points, ``U+1F600``, each with its count, in code point order."""
    return {f"U+{ord(char):04X}": count for char, count in sorted(missing.items(), key=lambda item: ord(item[0]))}


def bullet_font(bullet: str) -> str:
    """The font a bullet is drawn in: the main font, or the first fallback that has all its characters."""
    coverage = font_coverage()
    points = {ord(char) for char in bullet}
    return next((name for name in MAIN_CHAIN if points <= coverage[name]), FONT_FAMILY)


# --- Layout --------------------------------------------------------------------------------------


_BODY = ParagraphStyle(
    "body",
    fontName=FONT_FAMILY,
    bulletFontName=FONT_FAMILY,
    fontSize=10.5,
    leading=15,
    spaceAfter=6,
)
_MONO = ParagraphStyle("mono", parent=_BODY, fontName=MONO_FONT, fontSize=9, leading=12.5)
_RULE_COLOR: Final[str] = "#9a9a9a"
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


def _item_style(depth: int, bullet: str) -> ParagraphStyle:
    indent = _LIST_INDENT * (depth + 1)
    return ParagraphStyle(
        f"item{depth}",
        parent=_BODY,
        bulletFontName=bullet_font(bullet),
        leftIndent=indent,
        bulletIndent=indent - 11,
        spaceAfter=2,
    )


def _paragraph(text: str, style: ParagraphStyle, missing: Counter[str], bullet: str | None = None) -> Paragraph:
    """A paragraph of the text's markup, or of its escaped plain text where the markup does not nest."""
    counted: Counter[str] = Counter()
    try:
        paragraph = Paragraph(inline_markup(text, counted), style, bulletText=bullet)
    except ValueError:
        counted = Counter()
        paragraph = Paragraph(set_glyphs(escape(text), MAIN_CHAIN, counted), style, bulletText=bullet)
    missing.update(counted)
    return paragraph


def _flowables(blocks: list[Block], missing: Counter[str]) -> list[Flowable]:
    flowables: list[Flowable] = []
    for block in blocks:
        match block:
            case Heading(level, text):
                flowables.append(_paragraph(text, _heading_style(level), missing))
            case TextParagraph(text):
                flowables.append(_paragraph(text, _BODY, missing))
            case ListItem(depth, marker, text):
                bullet = marker if marker[0].isdigit() else _BULLETS[depth % len(_BULLETS)]
                flowables.append(_paragraph(text, _item_style(depth, bullet), missing, bullet))
            case LiteralLines(lines, monospaced):
                style, chain = (_MONO, MONO_CHAIN) if monospaced else (_BODY, MAIN_CHAIN)
                flowables.append(Paragraph("<br/>".join(literal_markup(line, chain, missing) for line in lines), style))
            case ThematicBreak():
                rule = HRFlowable(
                    width="100%", thickness=0.6, color=HexColor(_RULE_COLOR), spaceBefore=4, spaceAfter=10
                )
                flowables.append(rule)
    flowables.append(Spacer(1, 0))
    return flowables


def render_pdf(blocks: list[Block], title: str, missing: Counter[str] | None = None) -> bytes:
    """Lay the blocks out on A4 pages and return the document; characters no font covers go to ``missing``."""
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
    document.build(_flowables(blocks, Counter() if missing is None else missing))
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
    and '*emphasis*', '`inline code`', and a line of only '---', '***' or '___' after an empty line
    as a thematic break. Anything outside the subset is written as its text: a fenced block and a
    table keep their lines, other markup keeps its characters. With 'text' every paragraph keeps its
    line breaks and nothing is read as markup. The text is set in the shipped Noto Sans, so
    typographic quotes, dashes, Greek and Cyrillic print as written; inline code, fenced blocks and
    tables are set in the shipped Noto Sans Mono. A character the font lacks is set in the shipped
    Noto Sans Math or Noto Sans Symbols 2 where one of them has it; a character no shipped font
    covers, such as an emoji, is written as it stands and listed under 'missing_glyphs' in the
    details of the visit, as code points with their count, the key absent when nothing is missing.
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
    missing: Counter[str] = Counter()
    try:
        document = render_pdf(blocks, title or first_heading or artifact_name, missing)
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
        details={MISSING_GLYPHS: glyph_record(missing)} if missing else {},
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
