"""The visible text of an HTML page, taken from the elements a list of tag names selects. See ADR 023 §3.

One pass of ``html.parser`` collects, for every tag of the list, the text of its outermost
occurrences; the first tag of the list that occurs gives the result. Collecting all candidates in the
same pass keeps the order of the list a choice made after reading, not a second parse per tag.

Block elements end a paragraph and ``br`` ends a line, so the text keeps the paragraph breaks that
``split_text_to_deque`` cuts on; whitespace inside a paragraph is collapsed as a browser collapses it,
except inside ``pre``, which is kept as written.

``body`` names the body of the document as HTML defines it: where the markup omits its tags, the
visible text outside ``head`` and ``title`` is the body, collected in the same pass. A ``head`` whose
end tag is omitted ends, as in HTML, at the first start tag or visible text that cannot sit in it. The
pass also marks where every heading starts and ends, which the section components of ``html_sections`` cut on;
the rendering reads past the marks.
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

DROP_NAVIGATION_HELP: Final[str] = "Leave out 'nav' elements and lists of nothing but in-page links. Default: false"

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
_LISTS: Final[frozenset[str]] = frozenset({"ul", "ol"})
_VOID: Final[frozenset[str]] = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
"""Elements with no end tag, never pushed on the stack of open elements."""
HEADINGS: Final[tuple[str, ...]] = ("h1", "h2", "h3", "h4", "h5", "h6")
_HEAD_CONTENT: Final[frozenset[str]] = frozenset(
    {"base", "link", "meta", "noscript", "script", "style", "template", "title"}
)
"""Elements that may sit in ``head``; any other start tag, or visible text, ends a head left unclosed."""

_TEXT, _PRE, _LINE = "text", "pre", "line"
PARAGRAPH = "paragraph"
HEADING_START, HEADING_END = "heading_start", "heading_end"
"""Marks carrying the heading tag as their text; ``render_pieces`` reads past them."""

Pieces = list[tuple[str, str]]


class _CandidateTextParser(HTMLParser):
    """Collect the text pieces of the outermost occurrences of every candidate tag."""

    def __init__(self, candidates: tuple[str, ...], drop_navigation: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self._drop_navigation = drop_navigation
        # A list is held back until its end, when it is known whether every item was only in-page links.
        self._list_depth = 0
        self._list_buffer: list[tuple[tuple[str, ...], bool, str, str]] = []
        self._list_items = 0
        self._list_has_plain_text = False
        self._in_page_link_depth = 0
        # The open elements, kept only to drop 'nav': an end tag closes every element opened after
        # its own start, as HTML does, so a 'nav' the markup never closes ends with its parent.
        self._open: list[str] = []
        self._depth = dict.fromkeys(candidates, 0)
        self.occurred = dict.fromkeys(candidates, False)
        self.pieces: dict[str, Pieces] = {tag: [] for tag in candidates}
        self.implied_body: Pieces = []
        self._collect_implied_body = "body" in candidates
        self._in_head = False
        self._title_depth = 0
        self._dropped_depth = 0
        self._pre_depth = 0

    def _emit(self, kind: str, text: str = "") -> None:
        targets = tuple(tag for tag, depth in self._depth.items() if depth > 0)
        implied = self._collect_implied_body and not self._in_head and not self._title_depth
        if self._list_depth:
            self._list_buffer.append((targets, implied, kind, text))
        else:
            self._write(targets, implied, kind, text)

    def _write(self, targets: tuple[str, ...], implied: bool, kind: str, text: str) -> None:
        for tag in targets:
            self.pieces[tag].append((kind, text))
        if implied:
            self.implied_body.append((kind, text))

    def _in_nav(self) -> bool:
        return "nav" in self._open

    def _close_open_element(self, tag: str) -> bool:
        """Pop the stack down to 'tag', returning whether the end tag still sits inside a 'nav'."""
        inside = self._in_nav()
        if tag in self._open:
            while self._open.pop() != tag:
                pass
        return tag == "nav" or (inside and self._in_nav())

    def _end_list(self) -> None:
        """Release a held-back list, or leave it out when its items held nothing but in-page links."""
        buffered, self._list_buffer = self._list_buffer, []
        if self._list_items and not self._list_has_plain_text:
            return
        for entry in buffered:
            self._write(*entry)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROPPED:
            self._dropped_depth += 1
            return
        if self._dropped_depth:
            return
        if self._drop_navigation:
            if tag not in _VOID:
                self._open.append(tag)
            if self._in_nav():
                return
        if tag == "head":
            self._in_head = True
        elif self._in_head and tag not in _HEAD_CONTENT:
            self._in_head = False
        if tag == "title":
            self._title_depth += 1
        if tag in _BLOCK:
            self._emit(PARAGRAPH)
        elif tag == "br":
            self._emit(_LINE)
        elif tag in _CELL:
            self._emit(_TEXT, " ")
        if tag in HEADINGS:
            self._emit(HEADING_START, tag)
        if tag == "pre":
            self._pre_depth += 1
        if tag in self._depth:
            self._depth[tag] += 1
            self.occurred[tag] = True
        if self._drop_navigation:
            self._track_navigation_start(tag, attrs)

    def _track_navigation_start(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _LISTS:
            if not self._list_depth:
                self._list_items = 0
                self._list_has_plain_text = False
            self._list_depth += 1
        elif tag == "li" and self._list_depth:
            self._list_items += 1
        elif tag == "a" and self._list_depth:
            href = dict(attrs).get("href") or ""
            if href.startswith("#") or self._in_page_link_depth:
                self._in_page_link_depth += 1

    def _track_navigation_end(self, tag: str) -> None:
        if tag == "a" and self._in_page_link_depth:
            self._in_page_link_depth -= 1
        elif tag in _LISTS and self._list_depth:
            self._list_depth -= 1
            if not self._list_depth:
                self._in_page_link_depth = 0
                self._end_list()

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROPPED:
            self._dropped_depth = max(0, self._dropped_depth - 1)
            return
        if self._dropped_depth:
            return
        if self._drop_navigation and self._close_open_element(tag):
            return
        if tag == "pre":
            self._pre_depth = max(0, self._pre_depth - 1)
        if tag in HEADINGS:
            self._emit(HEADING_END, tag)
        if tag in _BLOCK:
            self._emit(PARAGRAPH)
        if tag in self._depth and self._depth[tag] > 0:
            self._depth[tag] -= 1
        if tag == "head":
            self._in_head = False
        if tag == "title":
            self._title_depth = max(0, self._title_depth - 1)
        if self._drop_navigation:
            self._track_navigation_end(tag)

    def close(self) -> None:
        super().close()
        if self._list_depth:
            # A list the markup never closes is released as it is: nothing proved it navigation.
            self._list_depth = 0
            self._list_has_plain_text = True
            self._end_list()

    def handle_data(self, data: str) -> None:
        if self._dropped_depth or (self._drop_navigation and self._in_nav()):
            return
        if self._in_head and not self._title_depth and data.strip():
            self._in_head = False
        if self._list_depth and not self._in_page_link_depth and data.strip():
            self._list_has_plain_text = True
        self._emit(_PRE if self._pre_depth else _TEXT, data)


def render_pieces(pieces: Pieces) -> str:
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
        if kind == PARAGRAPH:
            end_paragraph()
        elif kind == _LINE:
            end_line()
        elif kind in (_TEXT, _PRE):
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


def select_container(html: str, tags: tuple[str, ...], drop_navigation: bool = False) -> tuple[str | None, Pieces]:
    """Return the first tag of the list that occurs, or None, and the pieces of its occurrences.

    A listed 'body' always occurs, as in HTML: without its tags it is the implied body. With
    'drop_navigation', 'nav' elements and the lists whose items hold nothing but in-page links are
    left out.
    """
    parser = _CandidateTextParser(tags, drop_navigation)
    parser.feed(html)
    parser.close()
    for tag in tags:
        if parser.occurred[tag]:
            return tag, parser.pieces[tag]
        if tag == "body":
            return tag, parser.implied_body
    return None, []


def extract_html_text(html: str, tags: tuple[str, ...], drop_navigation: bool = False) -> tuple[str | None, str]:
    """Return the first tag of the list that occurs, or None, and the text it gives."""
    tag, pieces = select_container(html, tags, drop_navigation)
    return tag, render_pieces(pieces)


def read_container(
    source_artifact_name: str, tags: object, state: StateReadOnlyView, drop_navigation: bool = False
) -> tuple[str, Pieces] | ActionNodeOutput:
    """Read an HTML artifact and choose its container by the tag list, or return the error value.

    The shared front of every component that reads a page by its tags: the list checked, the source
    read as UTF-8 and the container chosen, under the codes of 'html_text_to_artifact'.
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

    tag, pieces = select_container(html, candidates, drop_navigation)
    if tag is None:
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_TEXT_NO_TAG,
            error_msg=f"None of the tags {list(candidates)} occurs in artifact '{source_artifact_name}'.",
        )
    return tag, pieces


def empty_container(tag: str, source_artifact_name: str) -> ActionNodeOutput:
    """The error value of a container that occurs with no visible text in it."""
    return ActionNodeOutput(
        output_text="",
        error_code=HTML_TEXT_EMPTY,
        error_msg=f"Tag '{tag}' of artifact '{source_artifact_name}' carries no visible text.",
    )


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
    drop_navigation: Annotated[bool, DROP_NAVIGATION_HELP] = False,
) -> ActionNodeOutput:
    """Take the visible text out of an HTML page and write it as a text artifact.

    The first tag of the list that occurs in the page gives the text: every occurrence of it, in
    document order, a nested occurrence counted once. The list defaults to 'main', 'article',
    'body', so the whole body is the last entry of the default rather than a hidden fallback. 'body'
    names the body of the document as HTML defines it: a page whose markup omits the 'body' tags
    still has one, the visible text outside 'head' and 'title', so a listed 'body' always occurs and
    a tag listed after it is never reached. Only tag names are accepted - no classes, no selectors.
    Scripts, styles, 'noscript' and 'template' are dropped with their content, and markup is dropped
    around its text. Block elements separate paragraphs with an empty line, 'br' ends a line, and
    'pre' keeps its whitespace.
    With 'drop_navigation', 'nav' elements are dropped with their content, and so is every list
    ('ul', 'ol') whose items carry no text outside links to a place on the same page ('href'
    starting with '#'): a table of contents names the parts of a page and states nothing a model
    should read as content. It is off by default, so a page reads as it always did.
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
    container = read_container(source_artifact_name, tags, state, drop_navigation)
    if isinstance(container, ActionNodeOutput):
        return container
    tag, pieces = container
    text = render_pieces(pieces)
    if not text:
        return empty_container(tag, source_artifact_name)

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
