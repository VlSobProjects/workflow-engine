"""The resolved definition of a process and its hash, through the CLI. See ADR 025.

A definition file is not the process: the engine fills what the file leaves out and expands the
`validators` shorthand. These tests read the published form and check that its hash names the
process — the same for two spellings of one process, another when a parameter, a default or a file
the definition names changes.
"""

import copy
import json
from pathlib import Path
from typing import cast

import pytest

from tests.test_adr021_record_writing import (
    FAILING_FLOW,
    INTERACTIVE_FLOW,
    LINEAR_FLOW,
    answer,
    build_workspace,
    run_json_cli,
    session_id_of,
    start,
)
from workflow_engine.actions.base_actions import BaseAutomaticAction
from workflow_engine.cli.main import main
from workflow_engine.models.node import WorkflowNodeModel
from workflow_engine.models.workflow import WorkflowModel
from workflow_engine.output import ActionNodeOutput
from workflow_engine.resolved_definition import FORM_VERSION, build_resolved_definition
from workflow_engine.workflow import WorkflowNode

TEMPLATE_FLOW = {
    "schema_version": "1",
    "flow_id": "definition-template",
    "start_node_id": "RENDER",
    "nodes": [
        {
            "id": "RENDER",
            "action_type": "stop",
            "action_parameters": {
                "function_name": "render_template_to_artifact",
                "function_parameters": {"artifact_name": "page", "template_path": "page.tmpl"},
            },
        }
    ],
}

TYPED_INPUT_FLOW = {
    "schema_version": "1",
    "flow_id": "definition-typed-input",
    "start_node_id": "DONE",
    "inputs": [{"name": "source", "type": "Path"}],
    "nodes": [
        {
            "id": "DONE",
            "action_type": "stop",
            "action_parameters": {"function_name": "echo_value", "function_parameters": {"value": "param.source"}},
        }
    ],
}


def resolve_file(workspace: dict[str, str], capsys) -> tuple[int, dict[str, object]]:
    return run_json_cli(
        ["show-definition", "--workflow-file", workspace["workflow"], "--config", workspace["config"]], capsys
    )


def resolve_session(workspace: dict[str, str], session_id: str, capsys) -> tuple[int, dict[str, object]]:
    return run_json_cli(["show-definition", "--session-id", session_id, "--config", workspace["config"]], capsys)


def form_of(response: dict[str, object]) -> dict[str, object]:
    return cast(dict[str, object], response["data"])


def nodes_of(form: dict[str, object]) -> dict[str, dict[str, object]]:
    process = cast(dict[str, object], form["process"])
    return {cast(str, node["id"]): node for node in cast(list, process["nodes"])}


def hash_of(tmp_path: Path, workflow: dict[str, object], capsys) -> str:
    tmp_path.mkdir(parents=True, exist_ok=True)
    code, response = resolve_file(build_workspace(tmp_path, workflow), capsys)
    assert code == 0, response
    return cast(str, form_of(response)["hash"])


def session_record_path(workspace: dict[str, str], session_id: str) -> Path:
    return Path(workspace["runtime"]) / "sessions" / session_id / "session.json"


class TestTheForm:
    def test_a_definition_file_is_resolved_without_a_session(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)

        code, response = resolve_file(workspace, capsys)

        assert code == 0, response
        assert response["command_status"] == "completed"
        assert response["session_id"] is None
        form = form_of(response)
        assert form["form_version"] == FORM_VERSION
        assert len(cast(str, form["hash"])) == 64
        assert list(nodes_of(form)) == ["INIT", "GREET", "WRITE", "DONE"]
        assert not (Path(workspace["runtime"]) / "sessions").exists()

    def test_a_node_reports_the_defaults_the_engine_applies(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, LINEAR_FLOW), capsys)

        write = nodes_of(form_of(response))["WRITE"]

        assert write["max_attempts"] == 3
        assert write["max_visits"] is None
        assert write["parameters_source"] == "built"
        parameters = cast(dict, cast(dict, write["parameters"])["function_parameters"])
        assert parameters["artifact_name"] == "greeting_file"
        # Arguments the node does not pass are reported with the default of the function signature.
        assert "artifact_path" in parameters
        assert parameters["artifact_path"] is None

    def test_a_reference_stays_as_written_and_engine_arguments_are_left_out(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, LINEAR_FLOW), capsys)

        parameters = cast(dict, cast(dict, nodes_of(form_of(response))["WRITE"]["parameters"])["function_parameters"])

        assert parameters["text"] == "param.greeting"
        assert "state" not in parameters
        assert "output" not in parameters

    def test_an_interactive_node_reports_its_defaulted_presentation(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, INTERACTIVE_FLOW), capsys)

        ask = nodes_of(form_of(response))["ASK"]
        parameters = cast(dict, ask["parameters"])

        assert ask["max_attempts"] == 5
        assert parameters["description"] == parameters["instruction"]
        assert parameters["answer"] == []
        assert parameters["goal"] is None

    def test_validators_are_expanded_into_leading_failure_transitions(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, FAILING_FLOW), capsys)

        transitions = cast(list, nodes_of(form_of(response))["CHECK"]["transitions"])

        assert [transition["origin"] for transition in transitions] == ["validators[0]", "transitions[0]"]
        post_condition = transitions[0]
        assert post_condition["kind"] == "fail"
        assert post_condition["target"] == "is_output_exist_file"
        guard = post_condition["guard"]
        assert guard["guard"] == "all_of"
        no_error, check = guard["guards"]
        assert no_error == {"guard": "no_error", "negated": False}
        assert check["guard"] == "function_name"
        assert check["function_name"] == "is_output_exist_file"
        assert check["negated"] is True

    def test_the_components_the_definition_names_are_listed_once(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, FAILING_FLOW), capsys)

        components = cast(list, form_of(response)["components"])
        named = {(component["kind"], component["name"]) for component in components}

        assert ("action", "function") in named
        assert ("action", "stop") in named
        assert ("function", "echo_value") in named
        assert ("validator", "is_output_exist_file") in named
        assert len(named) == len(components)
        assert all(component["source"] == "core" for component in components)
        assert all(component["distribution"]["name"] == "workflow-engine" for component in components)

    def test_a_codec_an_input_names_is_a_component(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, TYPED_INPUT_FLOW), capsys)

        kinds = {component["kind"] for component in cast(list, form_of(response)["components"])}

        assert "codec" in kinds

    def test_the_operator_form_names_the_hash_and_every_node(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        with pytest.raises(SystemExit) as exc_info:
            main(["show-definition", "--workflow-file", workspace["workflow"], "--config", workspace["config"]])

        text = capsys.readouterr().out

        assert exc_info.value.code == 0
        assert "hash: " in text
        for node_id in ("INIT", "GREET", "WRITE", "DONE"):
            assert node_id in text

    def test_the_command_needs_a_file_or_a_session(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)

        code, response = run_json_cli(["show-definition", "--config", workspace["config"]], capsys)

        assert code == 4
        assert response["command_status"] == "error"


class TestTheHash:
    def test_the_hash_is_the_same_for_two_spellings_of_one_process(self, tmp_path, capsys):
        spelled = copy.deepcopy(LINEAR_FLOW)
        nodes = cast(list, spelled["nodes"])
        # A default written out and the keys of a node in another order describe the same process.
        nodes[1] = {"max_attempts": 3, **dict(reversed(list(nodes[1].items())))}

        first = hash_of(tmp_path / "a", LINEAR_FLOW, capsys)
        second = hash_of(tmp_path / "b", spelled, capsys)

        assert first == second

    def test_the_hash_changes_with_a_parameter(self, tmp_path, capsys):
        changed = copy.deepcopy(LINEAR_FLOW)
        cast(list, changed["nodes"])[1]["action_parameters"]["function_parameters"]["value"] = "good day"

        assert hash_of(tmp_path / "a", LINEAR_FLOW, capsys) != hash_of(tmp_path / "b", changed, capsys)

    def test_the_hash_changes_with_a_node_level_setting(self, tmp_path, capsys):
        changed = copy.deepcopy(LINEAR_FLOW)
        cast(list, changed["nodes"])[1]["max_attempts"] = 4

        assert hash_of(tmp_path / "a", LINEAR_FLOW, capsys) != hash_of(tmp_path / "b", changed, capsys)

    def test_the_components_are_not_part_of_the_hash(self, tmp_path, capsys):
        _, response = resolve_file(build_workspace(tmp_path, LINEAR_FLOW), capsys)

        process = cast(dict, form_of(response)["process"])

        assert "components" not in process


class TestFilesOfTheDefinition:
    def resolve(self, tmp_path: Path, capsys, template: bytes | None) -> dict[str, object]:
        tmp_path.mkdir(parents=True, exist_ok=True)
        if template is not None:
            (tmp_path / "page.tmpl").write_bytes(template)
        code, response = resolve_file(build_workspace(tmp_path, TEMPLATE_FLOW), capsys)
        assert code == 0, response
        return form_of(response)

    def files(self, form: dict[str, object]) -> list[dict[str, object]]:
        return cast(list, cast(dict, form["process"])["files"])

    def test_a_template_file_is_listed_with_the_hash_of_its_content(self, tmp_path, capsys):
        form = self.resolve(tmp_path, capsys, b"Hello\n")

        (entry,) = self.files(form)

        assert entry["node_id"] == "RENDER"
        assert entry["parameter"] == "function_parameters.template_path"
        assert entry["path"] == "page.tmpl"
        assert entry["status"] == "hashed"
        assert len(cast(str, entry["sha256"])) == 64

    def test_editing_the_file_changes_the_hash_of_the_process(self, tmp_path, capsys):
        first = self.resolve(tmp_path / "a", capsys, b"Hello\n")
        second = self.resolve(tmp_path / "b", capsys, b"Good day\n")

        assert first["hash"] != second["hash"]

    def test_line_ends_of_a_checkout_do_not_change_the_hash(self, tmp_path, capsys):
        first = self.resolve(tmp_path / "a", capsys, b"Hello\nworld\n")
        second = self.resolve(tmp_path / "b", capsys, b"Hello\r\nworld\r\n")

        assert first["hash"] == second["hash"]

    def test_a_missing_file_is_listed_as_missing(self, tmp_path, capsys):
        (entry,) = self.files(self.resolve(tmp_path, capsys, None))

        assert entry["status"] == "missing"
        assert entry["sha256"] is None

    def test_a_file_named_by_a_reference_is_listed_as_a_reference(self, tmp_path, capsys):
        by_reference = copy.deepcopy(TEMPLATE_FLOW)
        parameters = cast(list, by_reference["nodes"])[0]["action_parameters"]["function_parameters"]
        parameters["template_path"] = "param.template"

        _, response = resolve_file(build_workspace(tmp_path, by_reference), capsys)
        (entry,) = self.files(form_of(response))

        assert entry["status"] == "reference"
        assert entry["sha256"] is None


class TestADefinitionThatDoesNotBuild:
    def test_an_unregistered_function_is_a_command_error_naming_the_node(self, tmp_path, capsys):
        broken = copy.deepcopy(LINEAR_FLOW)
        cast(list, broken["nodes"])[1]["action_parameters"]["function_name"] = "no_such_function"

        code, response = resolve_file(build_workspace(tmp_path, broken), capsys)

        assert code == 4
        assert response["command_status"] == "error"
        assert "GREET" in cast(dict, response["errors"])

    def test_a_transition_to_a_missing_node_is_a_command_error(self, tmp_path, capsys):
        broken = copy.deepcopy(LINEAR_FLOW)
        cast(list, broken["nodes"])[0]["transitions"] = [{"next": "NOWHERE"}]

        code, response = resolve_file(build_workspace(tmp_path, broken), capsys)

        assert code == 4
        assert any("NOWHERE" in message for message in cast(dict, response["errors"]).values())


class TestASession:
    def test_a_run_reports_the_hash_it_resolved_and_the_one_it_started_under(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, resolved = resolve_file(workspace, capsys)

        code, response = start(workspace, capsys)

        assert code == 0, response
        definition = cast(dict, cast(dict, response["data"])["definition"])
        assert definition["form_version"] == FORM_VERSION
        assert definition["hash"] == form_of(resolved)["hash"]
        assert definition["hash_at_start"] == definition["hash"]

    def test_the_session_record_keeps_the_hash_it_started_under(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start(workspace, capsys)

        record = json.loads(session_record_path(workspace, session_id_of(response)).read_text(encoding="utf-8"))

        definition = cast(dict, cast(dict, response["data"])["definition"])
        assert record["definition_hash"] == definition["hash"]
        assert record["definition_form_version"] == FORM_VERSION

    def test_the_definition_of_a_session_resolves_to_the_same_form_as_its_file(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, FAILING_FLOW)
        _, from_file = resolve_file(workspace, capsys)
        _, response = start(workspace, capsys)

        code, from_session = resolve_session(workspace, session_id_of(response), capsys)

        assert code == 0, from_session
        assert from_session["session_id"] == session_id_of(response)
        assert form_of(from_session) == form_of(from_file)

    def test_a_resume_under_another_resolution_continues_and_journals_both_hashes(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start(workspace, capsys)
        session_id = session_id_of(paused)
        # The record of a session an earlier engine started: the process it resolved had another hash.
        path = session_record_path(workspace, session_id)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["definition_hash"] = "0" * 64
        path.write_text(json.dumps(record), encoding="utf-8")

        code, response = run_json_cli(
            ["resume", "--session-id", session_id, "--config", workspace["config"], "--answer", answer("ok")], capsys
        )

        assert code == 0, response
        definition = cast(dict, cast(dict, response["data"])["definition"])
        assert definition["hash_at_start"] == "0" * 64
        assert definition["hash"] != definition["hash_at_start"]
        _, journal = run_json_cli(["show-journal", "--session-id", session_id, "--config", workspace["config"]], capsys)
        changed = [
            event
            for event in cast(list, cast(dict, journal["data"])["events"])
            if event["code"] == "definition_resolution_changed"
        ]
        assert len(changed) == 1
        assert changed[0]["details"]["hash_at_start"] == "0" * 64
        assert changed[0]["details"]["hash"] == definition["hash"]

    def test_a_resume_under_the_same_resolution_journals_nothing(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start(workspace, capsys)
        session_id = session_id_of(paused)

        run_json_cli(
            ["resume", "--session-id", session_id, "--config", workspace["config"], "--answer", answer("ok")], capsys
        )

        _, journal = run_json_cli(["show-journal", "--session-id", session_id, "--config", workspace["config"]], capsys)
        codes = [event["code"] for event in cast(list, cast(dict, journal["data"])["events"])]
        assert "definition_resolution_changed" not in codes

    def test_a_session_older_than_the_record_reports_no_starting_hash(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start(workspace, capsys)
        session_id = session_id_of(paused)
        path = session_record_path(workspace, session_id)
        record = json.loads(path.read_text(encoding="utf-8"))
        del record["definition_hash"]
        del record["definition_form_version"]
        path.write_text(json.dumps(record), encoding="utf-8")

        code, response = run_json_cli(
            ["resume", "--session-id", session_id, "--config", workspace["config"], "--answer", answer("ok")], capsys
        )

        assert code == 0, response
        definition = cast(dict, cast(dict, response["data"])["definition"])
        assert definition["hash_at_start"] is None
        assert definition["hash"] is not None


class _SilentAction(BaseAutomaticAction):
    """An action that does not state its parameters, as an external one written before ADR 025."""

    ACTION_TYPE = "silent"

    def _execute(self, state, prev_output):
        return ActionNodeOutput(output_text="")


class TestAnActionThatDoesNotStateItsParameters:
    def test_its_parameters_are_reported_as_written_and_marked_so(self):
        model = WorkflowNodeModel(id="ONLY", action_type="silent", action_parameters={"depth": 2})
        workflow = WorkflowModel(schema_version="1", flow_id="silent", start_node_id="ONLY", nodes=[model])
        built = {"ONLY": WorkflowNode(id="ONLY", config=model, action=_SilentAction(), transitions=[])}

        form = build_resolved_definition(workflow, built, None)

        node = nodes_of(form)["ONLY"]
        assert node["parameters"] == {"depth": 2}
        assert node["parameters_source"] == "written"
