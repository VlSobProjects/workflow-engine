"""The text artifact write of the content add-on, with the opt-in overwrite a loop needs. See ADR 023.

A component that runs once per page of a list writes the same working artifact on every pass. The
ADR 020 write refuses an existing name, and nothing in a definition gives a pass a name of its own,
so the components take ``allow_overwrite``: the pass rewrites the file of the artifact the name
already registers, and the state records the replacement as an ``overwritten`` artifact event. The
opt-in covers only that artifact: an existing name at another path, or a path that backs another
artifact, is refused as without it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from workflow_engine.actions.create_artifact_functions import _write_artifact_text
from workflow_engine.models.state import StateReadOnlyView
from workflow_engine.output import ActionNodeOutput, WorkflowArtifact


def write_text_artifact(
    *,
    artifact_name: str,
    artifact_path: str | Path | None,
    artifact_description: str,
    default_name: str,
    content: str,
    state: StateReadOnlyView,
    write_error_code: str,
    output_text: str,
    allow_overwrite: bool,
) -> ActionNodeOutput:
    """Write a text artifact through the ADR 020 write, or rewrite the one the name already registers."""
    relative_path = state.get_artifact_relative_path(artifact_path if artifact_path else default_name)
    if not allow_overwrite or state.get_artifacts().get(artifact_name) != relative_path.as_posix():
        return _write_artifact_text(
            artifact_name=artifact_name,
            artifact_path=artifact_path,
            artifact_description=artifact_description,
            default_name=default_name,
            content=content,
            state=state,
            write_error_code=write_error_code,
            output_text=output_text,
        )

    absolute_path = state.get_artifact_absolute_path(relative_path)
    try:
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        with absolute_path.open("w", encoding="utf-8", newline="\n") as file:
            file.write(content)
    except OSError as e:
        return ActionNodeOutput(output_text="", error_code=write_error_code, error_msg=str(e))

    return ActionNodeOutput(
        output_text=output_text,
        artifacts={
            artifact_name: WorkflowArtifact(relative_path, datetime.now(tz=UTC), description=artifact_description)
        },
    )
