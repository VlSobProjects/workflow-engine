"""The output composition functions of ADR 020: grouped tables, a text write, a rendered template or parameter."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.test_adr006_e2e_scan import create_engine
from workflow_engine.actions.action_present import PresentResponse
from workflow_engine.actions.create_artifact_functions import (
    dict_list_to_grouped_tables,
    render_template_to_artifact,
    render_template_to_param,
    write_text_artifact,
)
from workflow_engine.collection_param_handlers import WriteParamMode
from workflow_engine.exceptions import FunctionRuntimeError, StateLoadParameterError
from workflow_engine.models.state import ActionParameter, StateModel, StateReadOnlyView
from workflow_engine.output import WorkflowArtifact

ROWS = [
    {"Folder": Path("root/b"), "Name": "second.txt", "Size": "2 KB"},
    {"Folder": Path("root/a"), "Name": "first.txt", "Size": "1 KB"},
    {"Folder": Path("root/a"), "Name": "also-first.txt", "Size": "3 KB"},
]


@pytest.fixture
def build_state(tmp_path):
    def build(params=None, artifacts=None, workflow_dir=None):
        state = StateModel(
            timestamp=datetime.now(tz=UTC),
            work_dir=tmp_path,
            schema_version="1",
            flow_id="test",
            session_id="test-session-id",
            params={
                name: ActionParameter.create(name=name, value=value, source_node_id="test_node_id")
                for name, value in (params or {}).items()
            },
            artifacts=artifacts or {},
            current_node_id="test_node_id",
            workflow_dir=workflow_dir,
        )
        return StateReadOnlyView.from_state(state)

    return build


def artifact_text(tmp_path: Path, relative: str) -> str:
    return (tmp_path / "artifacts" / relative).read_text(encoding="utf-8")


def test_grouped_tables_write_one_section_per_group(build_state, tmp_path):
    state = build_state({"rows": ROWS})

    result = dict_list_to_grouped_tables(
        artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state
    )

    assert result.error_code is None
    assert result.output_text == "grouped_tables_created"
    text = artifact_text(tmp_path, "inventory.txt")
    assert text.index("root/a") < text.index("root/b")
    assert "first.txt" in text
    assert "second.txt" in text


def test_grouped_tables_drop_the_grouping_key_from_the_rows(build_state, tmp_path):
    state = build_state({"rows": ROWS})

    dict_list_to_grouped_tables(artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state)

    text = artifact_text(tmp_path, "inventory.txt")
    heading, _, body = text.partition("\n")
    assert heading == "root/a"
    assert "Folder" not in body
    assert "Name" in body
    assert "Size" in body


def test_grouped_tables_keep_the_requested_table_syntax_inside_a_section(build_state, tmp_path):
    state = build_state({"rows": ROWS})

    dict_list_to_grouped_tables(
        artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state, table_format="csv"
    )

    text = artifact_text(tmp_path, "inventory.txt")
    assert "Name,Size" in text


def test_grouped_tables_report_no_data_for_an_empty_list(build_state, tmp_path):
    state = build_state({"rows": []})

    result = dict_list_to_grouped_tables(
        artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state
    )

    assert result.error_code == "grouped_tables_no_data"
    assert not (tmp_path / "artifacts").exists()


def test_grouped_tables_refuse_a_row_without_the_grouping_key(build_state, tmp_path):
    state = build_state({"rows": [{"Name": "orphan.txt"}]})

    result = dict_list_to_grouped_tables(
        artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state
    )

    assert result.error_code == "grouped_tables_key_missing"
    assert not (tmp_path / "artifacts").exists()


def test_grouped_tables_refuse_an_existing_artifact_name(build_state):
    state = build_state(
        {"rows": ROWS},
        artifacts={"inventory": WorkflowArtifact(Path("inventory.txt"), datetime.now(tz=UTC))},
    )

    result = dict_list_to_grouped_tables(
        artifact_name="inventory", dict_param_name="rows", group_by="Folder", state=state
    )

    assert result.error_code == "artifact_overwritten"


def test_write_text_artifact_writes_the_value_as_it_stands(build_state, tmp_path):
    state = build_state()

    result = write_text_artifact(artifact_name="report", text="# Verdict\n\nThe test was miscalibrated.\n", state=state)

    assert result.error_code is None
    assert result.output_text == "text_artifact_created"
    assert result.artifacts["report"].relative_path == Path("report.txt")
    assert artifact_text(tmp_path, "report.txt") == "# Verdict\n\nThe test was miscalibrated.\n"


def test_write_text_artifact_refuses_a_value_that_is_not_text(build_state, tmp_path):
    state = build_state()

    result = write_text_artifact(artifact_name="report", text=["a", "b"], state=state)

    assert result.error_code == "text_artifact_not_text"
    assert not (tmp_path / "artifacts").exists()


def test_render_template_resolves_references_against_the_state(build_state, tmp_path):
    template = tmp_path / "definition" / "report.md"
    template.parent.mkdir()
    template.write_text("# Report for ${param.service}\n\nRate: ${param.rate}\n", encoding="utf-8")
    state = build_state({"service": "orders", "rate": 42}, workflow_dir=template.parent)

    result = render_template_to_artifact(artifact_name="report", template_path="report.md", state=state)

    assert result.error_code is None
    assert result.output_text == "template_rendered"
    assert result.artifacts["report"].relative_path == Path("report.md")
    assert artifact_text(tmp_path, "report.md") == "# Report for orders\n\nRate: 42\n"


def test_render_template_accepts_an_absolute_path_without_a_recorded_definition_directory(build_state, tmp_path):
    template = tmp_path / "elsewhere" / "prompt.txt"
    template.parent.mkdir()
    template.write_text("Summarize ${param.subject}.", encoding="utf-8")
    state = build_state({"subject": "the queue metrics"})

    result = render_template_to_artifact(artifact_name="prompt", template_path=str(template.absolute()), state=state)

    assert result.error_code is None
    assert artifact_text(tmp_path, "prompt.txt") == "Summarize the queue metrics."


def test_render_template_reports_an_unresolvable_relative_path(build_state):
    state = build_state()

    result = render_template_to_artifact(artifact_name="report", template_path="report.md", state=state)

    assert result.error_code == "template_path_unresolved"


def test_render_template_reports_a_missing_file(build_state, tmp_path):
    state = build_state(workflow_dir=tmp_path)

    result = render_template_to_artifact(artifact_name="report", template_path="absent.md", state=state)

    assert result.error_code == "template_not_found"


def test_render_template_reports_a_malformed_placeholder(build_state, tmp_path):
    template = tmp_path / "broken.md"
    template.write_text("Cost: $5 per run\n", encoding="utf-8")
    state = build_state(workflow_dir=tmp_path)

    result = render_template_to_artifact(artifact_name="report", template_path="broken.md", state=state)

    assert result.error_code == "template_malformed"
    assert not (tmp_path / "artifacts").exists()


def test_render_template_writes_a_file_without_references_as_it_stands(build_state, tmp_path):
    template = tmp_path / "static.md"
    template.write_text("param.service is not a reference here.\n", encoding="utf-8")
    state = build_state({"service": "orders"}, workflow_dir=tmp_path)

    result = render_template_to_artifact(artifact_name="static", template_path="static.md", state=state)

    assert result.error_code is None
    assert artifact_text(tmp_path, "static.md") == "param.service is not a reference here.\n"


def written_value(result, param_name: str) -> object:
    write = result.param_writes[param_name]
    assert write.mode == WriteParamMode.SET
    assert write.allow_overwrite is True
    return write.value


def test_render_to_param_sets_the_rendered_inline_text(build_state):
    state = build_state({"title": "Release one", "url": "https://example.org/one"})

    result = render_template_to_param(
        param_name="entry", template_text="## ${param.title}\n\nSource: [${param.url}](${param.url})", state=state
    )

    assert result.error_code is None
    expected = "## Release one\n\nSource: [https://example.org/one](https://example.org/one)"
    assert result.output_text == expected
    assert written_value(result, "entry") == expected


def test_render_to_param_set_replaces_a_value_of_any_type(build_state):
    state = build_state({"entry": ["an", "old", "list"], "title": "New"})

    result = render_template_to_param(param_name="entry", template_text="${param.title}", state=state)

    assert written_value(result, "entry") == "New"


def test_render_to_param_renders_a_template_file_beside_the_definition(build_state, tmp_path):
    (tmp_path / "entry.tmpl").write_text("## ${param.title}\n", encoding="utf-8")
    state = build_state({"title": "Release one"}, workflow_dir=tmp_path)

    result = render_template_to_param(param_name="entry", template_path="entry.tmpl", state=state)

    assert result.error_code is None
    assert written_value(result, "entry") == "## Release one\n"


def test_render_to_param_writes_text_without_references_as_it_stands(build_state):
    state = build_state({"title": "Release one"})

    result = render_template_to_param(param_name="entry", template_text="Read param.title literally", state=state)

    assert written_value(result, "entry") == "Read param.title literally"


def test_render_to_param_renders_a_collection_as_compact_json(build_state):
    state = build_state({"items": ["a", "b"]})

    result = render_template_to_param(param_name="entry", template_text="Items: ${param.items}, $$5", state=state)

    assert written_value(result, "entry") == 'Items: ["a","b"], $5'


def test_render_to_param_appends_after_the_separator(build_state):
    state = build_state({"digest": "First entry", "title": "Second entry"})

    result = render_template_to_param(
        param_name="digest", template_text="${param.title}", mode="append", separator="\n\n", state=state
    )

    assert result.error_code is None
    assert result.output_text == "Second entry"
    assert written_value(result, "digest") == "First entry\n\nSecond entry"


def test_render_to_param_appends_to_an_empty_string_without_the_separator(build_state):
    state = build_state({"digest": "", "title": "First entry"})

    result = render_template_to_param(
        param_name="digest", template_text="${param.title}", mode="append", separator="\n\n", state=state
    )

    assert written_value(result, "digest") == "First entry"


def test_render_to_param_appends_with_no_separator_by_default(build_state):
    state = build_state({"digest": "ab", "title": "cd"})

    result = render_template_to_param(param_name="digest", template_text="${param.title}", mode="append", state=state)

    assert written_value(result, "digest") == "abcd"


def test_render_to_param_append_never_creates_the_parameter(build_state):
    state = build_state({"title": "First entry"})

    result = render_template_to_param(param_name="digest", template_text="${param.title}", mode="append", state=state)

    assert result.error_code == "param_not_found"
    assert result.param_writes == {}


def test_render_to_param_append_refuses_a_parameter_that_is_not_a_string(build_state):
    state = build_state({"digest": ["an entry"], "title": "First entry"})

    result = render_template_to_param(param_name="digest", template_text="${param.title}", mode="append", state=state)

    assert result.error_code == "param_type_mismatch"
    assert result.param_writes == {}


@pytest.mark.parametrize(
    "sources",
    [{}, {"template_text": "x", "template_path": "entry.tmpl"}],
    ids=["neither", "both"],
)
def test_render_to_param_requires_exactly_one_source(build_state, tmp_path, sources):
    (tmp_path / "entry.tmpl").write_text("x", encoding="utf-8")
    state = build_state(workflow_dir=tmp_path)

    result = render_template_to_param(param_name="entry", state=state, **sources)

    assert result.error_code == "template_source_invalid"
    assert result.param_writes == {}


def test_render_to_param_counts_an_empty_inline_template_as_a_source(build_state):
    state = build_state()

    result = render_template_to_param(param_name="digest", template_text="", state=state)

    assert result.error_code is None
    assert written_value(result, "digest") == ""


def test_render_to_param_reports_an_unresolvable_relative_path(build_state):
    state = build_state()

    result = render_template_to_param(param_name="entry", template_path="entry.tmpl", state=state)

    assert result.error_code == "template_path_unresolved"


def test_render_to_param_reports_a_missing_file(build_state, tmp_path):
    state = build_state(workflow_dir=tmp_path)

    result = render_template_to_param(param_name="entry", template_path="absent.tmpl", state=state)

    assert result.error_code == "template_not_found"


def test_render_to_param_reports_an_unreadable_file(build_state, tmp_path, monkeypatch):
    template = tmp_path / "entry.tmpl"
    template.write_text("x", encoding="utf-8")
    state = build_state(workflow_dir=tmp_path)

    def refuse(self, *args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_text", refuse)
    result = render_template_to_param(param_name="entry", template_path="entry.tmpl", state=state)

    assert result.error_code == "template_read_error"


def test_render_to_param_reports_a_malformed_inline_placeholder(build_state):
    state = build_state({"digest": ""})

    result = render_template_to_param(param_name="digest", template_text="Cost: $5", mode="append", state=state)

    assert result.error_code == "template_malformed"
    assert result.param_writes == {}


def test_render_to_param_reports_a_malformed_placeholder_in_a_file(build_state, tmp_path):
    (tmp_path / "broken.tmpl").write_text("${HOME}", encoding="utf-8")
    state = build_state(workflow_dir=tmp_path)

    result = render_template_to_param(param_name="entry", template_path="broken.tmpl", state=state)

    assert result.error_code == "template_malformed"


def test_render_to_param_fails_the_run_on_an_unresolved_reference(build_state):
    state = build_state()

    with pytest.raises(StateLoadParameterError):
        render_template_to_param(param_name="entry", template_text="${param.absent}", state=state)


def test_render_to_param_fails_the_run_on_an_unknown_mode(build_state):
    state = build_state({"digest": ""})

    with pytest.raises(FunctionRuntimeError, match="mode"):
        render_template_to_param(param_name="digest", template_text="x", mode="prepend", state=state)


def run_definition(tmp_path: Path, nodes: list[dict]) -> tuple[PresentResponse, StateModel, str]:
    """Run a definition through the engine, so node parameters pass whole-value resolution first."""
    workflow = {"schema_version": "1", "flow_id": "f", "start_node_id": nodes[0]["id"], "nodes": nodes}
    workflow_path = tmp_path / "workflow.json"
    workflow_path.write_text(json.dumps(workflow), encoding="utf-8")
    engine = create_engine(tmp_path)
    session_id = engine.init_new_session(workflow_path=workflow_path)
    response, state = engine.start_workflow(session_id=session_id)
    return response, state, session_id


def echo_node(node_id: str, value: object, save_as: str, next_id: str) -> dict:
    return {
        "id": node_id,
        "action_type": "function",
        "action_parameters": {"function_name": "echo_value", "function_parameters": {"value": value}},
        "save_as": save_as,
        "transitions": [{"next": next_id}],
    }


def render_node(node_id: str, **function_parameters: object) -> dict:
    return {
        "id": node_id,
        "action_type": "function",
        "action_parameters": {"function_name": "render_template_to_param", "function_parameters": function_parameters},
        "transitions": [{"stop": True}],
    }


def test_render_to_param_inline_text_that_is_a_whole_reference_is_resolved_by_the_engine_first(tmp_path):
    response, state, _ = run_definition(
        tmp_path,
        [
            echo_node("TITLE", "Release one", "title", "RENDER"),
            render_node("RENDER", param_name="entry", template_text="param.title"),
        ],
    )

    assert response.errors is None
    assert state.params["entry"].value == "Release one"


def test_render_to_param_inline_text_starting_with_an_unresolved_reference_fails_the_run(tmp_path):
    response, state, _ = run_definition(
        tmp_path, [render_node("RENDER", param_name="entry", template_text="param.title stays literal")]
    )

    assert response.errors == {
        "Exception: StateLoadParameterError": (
            "State load parameter error in node 'RENDER' for parameter 'title stays literal': "
            "Parameter not found in params: {}"
        )
    }
    assert "entry" not in state.params


def test_render_to_param_set_replaces_a_list_with_a_string_that_survives_a_reload(tmp_path):
    response, state, session_id = run_definition(
        tmp_path,
        [
            echo_node("LIST", ["an", "old", "list"], "entry", "RENDER"),
            render_node("RENDER", param_name="entry", template_text="${output.LIST} is gone"),
        ],
    )

    assert response.errors is None
    assert state.params["entry"].value == '["an","old","list"] is gone'
    reloaded = create_engine(tmp_path)
    reloaded.get_status(session_id=session_id)
    assert reloaded.runtime.state.params["entry"].value == '["an","old","list"] is gone'
