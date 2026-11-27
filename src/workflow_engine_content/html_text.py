"""The visible text of an HTML page, taken from the elements a list of tag names selects. See ADR 023 §3.

One pass of ``html.parser`` collects, for every tag of the list, the text of its outermost
occurrences; the first tag of the list that occurs gives the result. Collecting all candidates in the
same pass keeps the order of the list a choice made after reading, not a second parse per tag.

Block elements end a paragraph and ``br`` ends a line, so the text keeps the paragraph breaks that
``split_text_to_deque`` cuts on; whitespace inside a paragraph is collapsed as a browser collapses it,
except inside ``pre``, which is kept as written.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Final

from workflow_engine.models.state import ARTIFACT_NOT_FOUND, StateReadOnlyView
from workflow_engine.output import ActionNodeOutput
from workflow_engine.registry.function_registry import register_function
from workflow_engine.validators.functions_validators import not_empty_str_arg_validator
from workflow_engine_content._artifact_write import write_text_artifact

HTML_TEXT_NO_TAG = "html_text_no_tag"
HTML_TEXT_EMPTY = "html_text_empty"
HTML_TEXT_INVALID_TAGS = "html_text_invalid_tags"
HTML_TEXT_READ_ERROR = "html_text_read_error"
HTML_TEXT_WRITE_ERROR = "html_text_write_error"

DEFAULT_TAGS: Final[tuple[str, ...]] = ("main", "article", "body")

_TAG_NAME = re.compile(r"[a-z][a-z0-9-]*")

_DROPPED: Final[frozenset[str]] = frozenset({"script", "style", "noscript", "template"})
_BLOCK: Final[frozenset[str]] = frozenset(
    {
        "address", "article", "aside", "blockquote", "body", "caption", "dd", "details", "dialog", "div",
        "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
        "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tr",
        "ul",
    }
)  # fmt: skip
_CELL: Final[frozenset[str]] = frozenset({"td", "th"})

_TEXT, _PRE, _LINE, _PARAGRAPH = "text", "pre", "line", "paragraph"


class _CandidateTextParser(HTMLParser):
    """Collect the text pieces of the outermost occurrences of every candidate tag."""

    def __init__(self, candidates: tuple[str, ...]) -> None:
        super().__init__(convert_charrefs=True)
        self._depth = dict.fromkeys(candidates, 0)
        self.occurred = dict.fromkeys(candidates, False)
        self.pieces: dict[str, list[tuple[str, str]]] = {tag: [] for tag in candidates}
        self._dropped_depth = 0
        self._pre_depth = 0

    def _emit(self, kind: str, text: str = "") -> None:
        for tag, depth in self._depth.items():
            if depth > 0:
                self.pieces[tag].append((kind, text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROPPED:
            self._dropped_depth += 1
            return
        if self._dropped_depth:
            return
        if tag in _BLOCK:
            self._emit(_PARAGRAPH)
        elif tag == "br":
            self._emit(_LINE)
        elif tag in _CELL:
            self._emit(_TEXT, " ")
        if tag == "pre":
            self._pre_depth += 1
        if tag in self._depth:
            self._depth[tag] += 1
            self.occurred[tag] = True

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROPPED:
            self._dropped_depth = max(0, self._dropped_depth - 1)
            return
        if self._dropped_depth:
            return
        if tag == "pre":
            self._pre_depth = max(0, self._pre_depth - 1)
        if tag in _BLOCK:
            self._emit(_PARAGRAPH)
        if tag in self._depth and self._depth[tag] > 0:
            self._depth[tag] -= 1

    def handle_data(self, data: str) -> None:
        if not self._dropped_depth:
            self._emit(_PRE if self._pre_depth else _TEXT, data)


def _render(pieces: list[tuple[str, str]]) -> str:
    """Join the collected pieces into paragraphs separated by an empty line."""
    paragraphs: list[str] = []
    lines: list[str] = []
    current: list[str] = []
    verbatim = False

    def end_line() -> None:
        nonlocal verbatim
        joined = "".join(current)
        line = joined.strip("\n").rstrip() if verbatim else " ".join(joined.split())
        if line:
            lines.append(line)
        current.clear()
        verbatim = False

    def end_paragraph() -> None:
        end_line()
        if lines:
            paragraphs.append("\n".join(lines))
        lines.clear()

    for kind, text in pieces:
        if kind == _PARAGRAPH:
            end_paragraph()
        elif kind == _LINE:
            end_line()
        else:
            if kind == _PRE:
                verbatim = True
            current.append(text)
    end_paragraph()
    return "\n\n".join(paragraphs)


def _normalized_tags(tags: object) -> tuple[str, ...] | None:
    # A tuple of types, not 'list | tuple': the IDE narrows 'object' only on the tuple form.
    if not isinstance(tags, (list, tuple)) or not tags:
        return None
    normalized = []
    for tag in tags:
        if not isinstance(tag, str) or _TAG_NAME.fullmatch(tag.lower()) is None:
            return None
        normalized.append(tag.lower())
    return tuple(dict.fromkeys(normalized))


def extract_html_text(html: str, tags: tuple[str, ...]) -> tuple[str | None, str]:
    """Return the first tag of the list that occurs, or None, and the text it gives."""
    parser = _CandidateTextParser(tags)
    parser.feed(html)
    parser.close()
    for tag in tags:
        if parser.occurred[tag]:
            return tag, _render(parser.pieces[tag])
    return None, ""


@register_function(
    decorators=[not_empty_str_arg_validator({"source_artifact_name": 0, "artifact_name": 1})],
    summary="Write the visible text of an HTML artifact, taken from the first listed tag that occurs",
)
def html_text_to_artifact(
    source_artifact_name: Annotated[str, "Name of the artifact holding the HTML page"],
    artifact_name: Annotated[str, "Name of the artifact the text is written to"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    tags: Annotated[
        list[str] | None, "Ordered tag names; the first that occurs gives the text. Default: main, article, body"
    ] = None,
    artifact_path: Annotated[str | Path | None, "Path to the artifact"] = None,
    artifact_description: Annotated[str | None, "Description of the artifact"] = None,
    allow_overwrite: Annotated[bool, "Rewrite the artifact this name already registers at the same path"] = False,
) -> ActionNodeOutput:
    """Take the visible text out of an HTML page and write it as a text artifact.

    The first tag of the list that occurs in the page gives the text: every occurrence of it, in
    document order, a nested occurrence counted once. The list defaults to 'main', 'article',
    'body', so the whole body is the last entry of the default rather than a hidden fallback. Only
    tag names are accepted - no classes, no selectors. Scripts, styles, 'noscript' and 'template'
    are dropped with their content, and markup is dropped around its text. Block elements separate
    paragraphs with an empty line, 'br' ends a line, and 'pre' keeps its whitespace.
    The output text is the tag that gave the text, so a guard can tell a page read from its 'main'
    from one that fell back to its 'body'.
    An unknown source name returns 'artifact_not_found', and a source that cannot be read as UTF-8
    'html_text_read_error'. A list that is empty or carries something other than a tag name returns
    'html_text_invalid_tags'. A list none of whose tags occurs returns 'html_text_no_tag', and a tag
    that occurs with no visible text in it 'html_text_empty': an empty text is never written.
    An existing artifact name returns 'artifact_overwritten', a path already backing another
    artifact 'artifact_path_conflict', and an OS error while writing 'html_text_write_error'.
    With 'allow_overwrite' a node inside a loop rewrites the artifact its name already registers at
    the same path, one working artifact for every page; an existing name at another path is still
    refused.
    """
    candidates = DEFAULT_TAGS if tags is None else _normalized_tags(tags)
    if candidates is None:
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_TEXT_INVALID_TAGS,
            error_msg=f"'tags' must be a non-empty list of tag names, got {tags!r}.",
        )
    if not state.is_artifact_exist_by_name(source_artifact_name):
        return ActionNodeOutput(
            output_text="",
            error_code=ARTIFACT_NOT_FOUND,
            error_msg=f"Source artifact '{source_artifact_name}' is not registered.",
        )
    source = state.get_artifact_absolute_path(state.get_artifacts()[source_artifact_name])
    try:
        html = source.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        return ActionNodeOutput(output_text="", error_code=HTML_TEXT_READ_ERROR, error_msg=str(e))

    tag, text = extract_html_text(html, candidates)
    if tag is None:
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_TEXT_NO_TAG,
            error_msg=f"None of the tags {list(candidates)} occurs in artifact '{source_artifact_name}'.",
        )
    if not text:
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_TEXT_EMPTY,
            error_msg=f"Tag '{tag}' of artifact '{source_artifact_name}' carries no visible text.",
        )

    return write_text_artifact(
        artifact_name=artifact_name,
        artifact_path=artifact_path,
        artifact_description=artifact_description
        if artifact_description
        else f"Text of '{tag}' in artifact '{source_artifact_name}'",
        default_name=artifact_name + ".txt",
        content=text + "\n",
        state=state,
        write_error_code=HTML_TEXT_WRITE_ERROR,
        output_text=tag,
        allow_overwrite=allow_overwrite,
    )
