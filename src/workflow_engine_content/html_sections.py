"""The sections of an HTML page: its numbered outline, and the text of the sections chosen from it.

See ADR 023 §3. The container is chosen by the tag list exactly as ``html_text_to_artifact`` chooses
it, from the pieces of the same parse, and the text of a section is rendered by the same code, so a
section reads as the corresponding part of the page's text.

A heading of the configured level or a higher one starts a section, so a section ends at the next
heading of the same or a higher level and its lower headings stay inside it. The text before the
first such heading is section ``0``, which exists only when it carries visible text. A section is
chosen by its number, never by its heading text, which a model may reword.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Final

from workflow_engine.collection_param_handlers import WriteParamMode
from workflow_engine.exceptions import FunctionRuntimeError
from workflow_engine.models.state import StateReadOnlyView
from workflow_engine.output import ActionNodeOutput, ParamWrite
from workflow_engine.registry.function_registry import register_function
from workflow_engine.validators.functions_validators import not_empty_str_arg_validator
from workflow_engine_content._artifact_write import write_text_artifact
from workflow_engine_content.html_text import (
    DROP_NAVIGATION_HELP,
    HEADING_END,
    HEADING_START,
    HEADINGS,
    HTML_TEXT_WRITE_ERROR,
    PARAGRAPH,
    Pieces,
    empty_container,
    read_container,
    render_pieces,
)

HTML_SECTIONS_INVALID = "html_sections_invalid"
HTML_SECTIONS_OUT_OF_RANGE = "html_sections_out_of_range"
HTML_SECTIONS_NONE_CHOSEN = "html_sections_none_chosen"

DEFAULT_HEADING_TAG: Final[str] = "h2"

LEADING_TEXT_LABEL: Final[str] = "(text before the first heading)"
UNTITLED_LABEL: Final[str] = "(heading without text)"


@dataclass(slots=True)
class _Section:
    pieces: Pieces = field(default_factory=list)
    title_pieces: Pieces = field(default_factory=list)

    @property
    def text(self) -> str:
        return render_pieces(self.pieces)

    @property
    def title(self) -> str:
        return " ".join(render_pieces(self.title_pieces).split())


def _heading_level(heading_tag: object, function_name: str) -> int:
    tag = heading_tag.lower() if isinstance(heading_tag, str) else None
    if tag not in HEADINGS:
        raise FunctionRuntimeError(
            function_name=function_name,
            message=f"'heading_tag' must be one of {', '.join(HEADINGS)}, got {heading_tag!r}",
        )
    return HEADINGS.index(tag) + 1


def _split(pieces: Pieces, level: int) -> list[_Section]:
    """Cut the pieces of a container into section 0 and one section per heading of the level or higher."""
    sections = [_Section()]
    in_title = False
    for kind, text in pieces:
        if kind == HEADING_START and HEADINGS.index(text) + 1 <= level:
            sections.append(_Section())
            in_title = True
        elif in_title and (kind == HEADING_END or (kind == PARAGRAPH and sections[-1].title)):
            # A paragraph break ends the title too, so a heading the markup never closes is not
            # read as the title of everything after it.
            in_title = False
        elif in_title and kind not in (HEADING_START, HEADING_END, PARAGRAPH):
            sections[-1].title_pieces.append((kind, text))
        sections[-1].pieces.append((kind, text))
    return sections


def _read_sections(
    function_name: str,
    source_artifact_name: str,
    tags: object,
    heading_tag: object,
    state: StateReadOnlyView,
    drop_navigation: bool = False,
) -> tuple[str, list[_Section]] | ActionNodeOutput:
    level = _heading_level(heading_tag, function_name)
    container = read_container(source_artifact_name, tags, state, drop_navigation)
    if isinstance(container, ActionNodeOutput):
        return container
    tag, pieces = container
    if not render_pieces(pieces):
        return empty_container(tag, source_artifact_name)
    return tag, _split(pieces, level)


def _numbers_of(sections: list[_Section]) -> list[int]:
    """The numbers an outline lists: section 0 only when it carries visible text."""
    return [number for number, section in enumerate(sections) if number or section.text]


@register_function(
    decorators=[not_empty_str_arg_validator({"source_artifact_name": 0, "artifact_name": 1})],
    summary="Write the numbered headings of an HTML artifact, the outline its sections are chosen from",
)
def html_outline_to_artifact(
    source_artifact_name: Annotated[str, "Name of the artifact holding the HTML page"],
    artifact_name: Annotated[str, "Name of the artifact the outline is written to"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    tags: Annotated[
        list[str] | None, "Ordered tag names; the first that occurs holds the sections. Default: main, article, body"
    ] = None,
    heading_tag: Annotated[str, "The heading tag that cuts the page into sections, h1 to h6. Default: h2"] = (
        DEFAULT_HEADING_TAG
    ),
    artifact_path: Annotated[str | Path | None, "Path to the artifact"] = None,
    artifact_description: Annotated[str | None, "Description of the artifact"] = None,
    allow_overwrite: Annotated[bool, "Rewrite the artifact this name already registers at the same path"] = False,
    drop_navigation: Annotated[bool, DROP_NAVIGATION_HELP] = False,
) -> ActionNodeOutput:
    """Write the outline of an HTML page: one line per section, its number and its heading.

    The container is chosen by 'tags' exactly as 'html_text_to_artifact' chooses it, the implied
    body included. A heading of 'heading_tag' or a higher level starts a section, so a section ends
    at the next heading of the same or a higher level and its lower headings stay inside it. The
    sections are numbered from 1 in document order, a line reading '3. Request Methods'; the text
    before the first heading is section 0, listed as '0. (text before the first heading)' only when
    it carries visible text, and a heading with no text reads '(heading without text)'.
    The output text is the number of sections, '0' for a page with no headings, so a guard can send
    such a page to be read whole. 'html_sections_to_artifact' writes the text of the sections a step
    chose from the outline by their numbers.
    The codes are those of 'html_text_to_artifact': 'artifact_not_found', 'html_text_read_error',
    'html_text_invalid_tags', 'html_text_no_tag', 'html_text_empty' for a container with no visible
    text, 'artifact_overwritten', 'artifact_path_conflict' and 'html_text_write_error'. A
    'heading_tag' other than h1 to h6 fails the run. 'allow_overwrite' works as on the sibling
    components: it rewrites only the artifact the name already registers at the same path, and
    'drop_navigation' leaves out navigation as 'html_text_to_artifact' does.
    """
    read = _read_sections("html_outline_to_artifact", source_artifact_name, tags, heading_tag, state, drop_navigation)
    if isinstance(read, ActionNodeOutput):
        return read
    tag, sections = read
    lines = [
        f"{number}. {LEADING_TEXT_LABEL if number == 0 else sections[number].title or UNTITLED_LABEL}"
        for number in _numbers_of(sections)
    ]
    return write_text_artifact(
        artifact_name=artifact_name,
        artifact_path=artifact_path,
        artifact_description=artifact_description
        if artifact_description
        else f"Outline of '{tag}' in artifact '{source_artifact_name}'",
        default_name=artifact_name + ".txt",
        content="\n".join(lines) + "\n",
        state=state,
        write_error_code=HTML_TEXT_WRITE_ERROR,
        output_text=str(len(sections) - 1),
        allow_overwrite=allow_overwrite,
    )


def _chosen_numbers(sections: object) -> list[int] | ActionNodeOutput:
    """The chosen numbers, collapsed and in document order, or the error value of a malformed choice."""
    if not isinstance(sections, list) or any(type(item) is not int for item in sections):
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_SECTIONS_INVALID,
            error_msg=f"'sections' must be a list of section numbers, got {sections!r}.",
        )
    if not sections:
        return ActionNodeOutput(
            output_text="", error_code=HTML_SECTIONS_NONE_CHOSEN, error_msg="'sections' chooses no section."
        )
    return sorted(set(sections))


@register_function(
    decorators=[not_empty_str_arg_validator({"source_artifact_name": 0, "artifact_name": 1})],
    summary="Write the text of the sections of an HTML artifact chosen by their numbers in its outline",
)
def html_sections_to_artifact(
    source_artifact_name: Annotated[str, "Name of the artifact holding the HTML page"],
    artifact_name: Annotated[str, "Name of the artifact the text is written to"],
    sections: Annotated[list[int], "Numbers of the chosen sections, as 'html_outline_to_artifact' lists them"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    tags: Annotated[
        list[str] | None, "Ordered tag names; the first that occurs holds the sections. Default: main, article, body"
    ] = None,
    heading_tag: Annotated[str, "The heading tag that cuts the page into sections, h1 to h6. Default: h2"] = (
        DEFAULT_HEADING_TAG
    ),
    artifact_path: Annotated[str | Path | None, "Path to the artifact"] = None,
    artifact_description: Annotated[str | None, "Description of the artifact"] = None,
    allow_overwrite: Annotated[bool, "Rewrite the artifact this name already registers at the same path"] = False,
    drop_navigation: Annotated[bool, DROP_NAVIGATION_HELP] = False,
) -> ActionNodeOutput:
    """Write the text of the sections of an HTML page named by their numbers in its outline.

    'tags' and 'heading_tag' cut the page as 'html_outline_to_artifact' does, so the numbers mean
    what its outline lists. The text of each chosen section is written in document order, whatever
    the order of the list, each under its heading, a number named twice written once; the text is
    rendered as 'html_text_to_artifact' renders it.
    'sections' must be a list of integers: anything else, a boolean or a string of digits included,
    returns 'html_sections_invalid'; a number the outline does not list, section 0 included when it
    carries no text, 'html_sections_out_of_range'; and an empty list 'html_sections_none_chosen', a
    step's way of choosing nothing on the page. The output text is the numbers written, separated by
    a comma and a space.
    The other codes are those of 'html_outline_to_artifact'. 'allow_overwrite' and
    'drop_navigation' work as on the sibling components; the numbers mean what an outline read with
    the same 'drop_navigation' lists.
    """
    chosen = _chosen_numbers(sections)
    if isinstance(chosen, ActionNodeOutput):
        return chosen
    read = _read_sections("html_sections_to_artifact", source_artifact_name, tags, heading_tag, state, drop_navigation)
    if isinstance(read, ActionNodeOutput):
        return read
    tag, page_sections = read
    listed = _numbers_of(page_sections)
    outside = [number for number in chosen if number not in listed]
    if outside:
        return ActionNodeOutput(
            output_text="",
            error_code=HTML_SECTIONS_OUT_OF_RANGE,
            error_msg=f"Sections {outside} are not in the outline of artifact '{source_artifact_name}', "
            f"which lists {listed}.",
        )
    texts = [text for text in (page_sections[number].text for number in chosen) if text]
    if not texts:
        return empty_container(tag, source_artifact_name)
    numbers = ", ".join(str(number) for number in chosen)
    return write_text_artifact(
        artifact_name=artifact_name,
        artifact_path=artifact_path,
        artifact_description=artifact_description
        if artifact_description
        else f"Sections {numbers} of '{tag}' in artifact '{source_artifact_name}'",
        default_name=artifact_name + ".txt",
        content="\n\n".join(texts) + "\n",
        state=state,
        write_error_code=HTML_TEXT_WRITE_ERROR,
        output_text=numbers,
        allow_overwrite=allow_overwrite,
    )


@register_function(
    decorators=[
        not_empty_str_arg_validator({"source_artifact_name": 0, "numbers_param_name": 1, "texts_param_name": 2})
    ],
    summary="Write the numbers and the texts of the sections of an HTML artifact to two deque parameters",
)
def html_sections_to_params(
    source_artifact_name: Annotated[str, "Name of the artifact holding the HTML page"],
    numbers_param_name: Annotated[str, "Name of the deque parameter the section numbers are written to"],
    texts_param_name: Annotated[str, "Name of the deque parameter the section texts are written to, in the same order"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    tags: Annotated[
        list[str] | None, "Ordered tag names; the first that occurs holds the sections. Default: main, article, body"
    ] = None,
    heading_tag: Annotated[str, "The heading tag that cuts the page into sections, h1 to h6. Default: h2"] = (
        DEFAULT_HEADING_TAG
    ),
    drop_navigation: Annotated[bool, DROP_NAVIGATION_HELP] = False,
) -> ActionNodeOutput:
    """Read a page once and write every section of its outline to two deques, for a loop over them.

    The page is cut as 'html_outline_to_artifact' cuts it, so the numbers are those its outline
    lists and 'html_sections_to_artifact' accepts. The first deque holds the numbers in document
    order, the second the text of each section in the same order, rendered as
    'html_text_to_artifact' renders it, its heading as its first line. A loop pops one item from
    each per pass and decides on the section by its text, with no parse of the page per section.
    A section whose text is empty is left out of both. Both parameters are written over on every
    call, since one pair of queues serves every page of an outer loop.
    The output text is the number of sections written; a page with no heading of the level has one,
    its whole text as section 0.
    The codes are those of 'html_outline_to_artifact' that do not concern writing an artifact:
    'artifact_not_found', 'html_text_read_error', 'html_text_invalid_tags', 'html_text_no_tag' and
    'html_text_empty'. A 'heading_tag' other than h1 to h6 fails the run.
    """
    read = _read_sections("html_sections_to_params", source_artifact_name, tags, heading_tag, state, drop_navigation)
    if isinstance(read, ActionNodeOutput):
        return read
    _, sections = read
    numbers = [number for number in _numbers_of(sections) if sections[number].text]
    return ActionNodeOutput(
        output_text=str(len(numbers)),
        param_writes={
            numbers_param_name: ParamWrite(mode=WriteParamMode.SET, value=deque(numbers), allow_overwrite=True),
            texts_param_name: ParamWrite(
                mode=WriteParamMode.SET, value=deque(sections[number].text for number in numbers), allow_overwrite=True
            ),
        },
    )
