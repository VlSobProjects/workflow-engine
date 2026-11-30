"""The state at the entry of an execution, kept by a session that asks for it. See ADR 026.

The state keeps one slot per parameter and per node output, and the next write replaces it. These
runs start a session with `--keep-entry-state` and read back what each execution of a node received,
through `show-entry-state` and from the store itself.
"""

import json
from pathlib import Path
from typing import cast

import pytest

from tests.test_adr021_record_writing import (
    CAPPED_LOOP,
    INTERACTIVE_FLOW,
    LINEAR_FLOW,
    answer,
    build_workspace,
    records_of,
    run_json_cli,
    session_dir,
    session_id_of,
    start,
)
from workflow_engine.cli.main import main

TYPED_INPUT_FLOW = {
    "schema_version": "1",
    "flow_id": "entry-typed-input",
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


def start_keeping(workspace: dict[str, str], capsys, *extra: str) -> tuple[int, dict[str, object]]:
    return run_json_cli(
        [
            "run",
            "--workflow-file",
            workspace["workflow"],
            "--config",
            workspace["config"],
            "--keep-entry-state",
            *extra,
        ],
        capsys,
    )


def entry_state(
    workspace: dict[str, str], session_id: str, capsys, node: str, visit: int, *extra: str
) -> tuple[int, dict[str, object]]:
    return run_json_cli(
        [
            "show-entry-state",
            "--session-id",
            session_id,
            "--node",
            node,
            "--visit",
            str(visit),
            "--config",
            workspace["config"],
            *extra,
        ],
        capsys,
    )


def data_of(response: dict[str, object]) -> dict[str, object]:
    return cast(dict[str, object], response["data"])


def store_dir(workspace: dict[str, str], session_id: str) -> Path:
    return session_dir(workspace, session_id) / "entry_states"


def manifests_of(workspace: dict[str, str], session_id: str) -> list[dict[str, object]]:
    path = store_dir(workspace, session_id) / "manifests.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def resume(workspace: dict[str, str], session_id: str, capsys, *extra: str) -> tuple[int, dict[str, object]]:
    return run_json_cli(["resume", "--session-id", session_id, "--config", workspace["config"], *extra], capsys)


class TestTheSwitch:
    def test_a_session_started_without_it_keeps_nothing(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        code, response = start(workspace, capsys)
        session_id = session_id_of(response)

        assert code == 0, response
        assert data_of(response)["keep_entry_state"] is False
        assert not store_dir(workspace, session_id).exists()
        assert all(record["entry_state"] is None for record in records_of(workspace, session_id))

    def test_a_session_started_with_it_says_so_in_its_record_and_its_result(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        code, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)

        record = json.loads(
            (Path(workspace["runtime"]) / "sessions" / session_id / "session.json").read_text(encoding="utf-8")
        )

        assert code == 0, response
        assert record["keep_entry_state"] is True
        assert data_of(response)["keep_entry_state"] is True

    def test_the_switch_is_given_when_the_session_is_created_and_holds_for_a_resume(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, created = run_json_cli(
            [
                "init-new-session",
                "--workflow-file",
                workspace["workflow"],
                "--config",
                workspace["config"],
                "--keep-entry-state",
            ],
            capsys,
        )
        session_id = session_id_of(created)

        resume(workspace, session_id, capsys)
        code, response = resume(workspace, session_id, capsys, "--answer", answer("ok"))

        assert code == 0, response
        assert data_of(created)["keep_entry_state"] is True
        assert [manifest["key"] for manifest in manifests_of(workspace, session_id)] == ["ASK.1.1", "DONE.1.1"]

    def test_a_call_that_creates_no_session_does_not_take_the_switch(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start(workspace, capsys)

        code, response = resume(workspace, session_id_of(paused), capsys, "--keep-entry-state")

        assert code == 4
        assert response["command_status"] == "error"


class TestWhatAnEntryStateHolds:
    def test_every_execution_has_one_and_its_record_names_it(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)

        keys = [record["entry_state"] for record in records_of(workspace, session_id)]

        assert keys == ["INIT.1.1", "GREET.1.1", "WRITE.1.1", "DONE.1.1"]
        assert [manifest["key"] for manifest in manifests_of(workspace, session_id)] == keys

    def test_it_holds_what_the_node_was_about_to_read_and_nothing_written_later(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)

        _, first = entry_state(workspace, session_id, capsys, "INIT", 1)
        _, write = entry_state(workspace, session_id, capsys, "WRITE", 1)
        _, done = entry_state(workspace, session_id, capsys, "DONE", 1)

        assert data_of(first)["parameters"] == {}
        assert data_of(first)["outputs"] == {}
        assert set(cast(dict, data_of(write)["parameters"])) == {"rows", "greeting"}
        assert cast(dict, data_of(write)["outputs"])["GREET"] == "hello"
        assert data_of(write)["artifacts"] == {}
        assert "greeting_file" in cast(dict, data_of(done)["artifacts"])

    def test_a_parameter_is_given_in_the_envelope_show_parameter_prints(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)
        _, shown = run_json_cli(
            ["show-parameter", "--session-id", session_id, "--name", "greeting", "--config", workspace["config"]],
            capsys,
        )

        _, write = entry_state(workspace, session_id, capsys, "WRITE", 1)

        greeting = cast(dict, data_of(write)["parameters"])["greeting"]
        assert greeting["value"] == data_of(shown)["value"]
        assert greeting["source_node"] == data_of(shown)["source_node"]

    def test_a_typed_value_keeps_its_codec(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, TYPED_INPUT_FLOW)
        _, response = start_keeping(workspace, capsys, "--input", f"source:Path={tmp_path.as_posix()}")

        _, done = entry_state(workspace, session_id_of(response), capsys, "DONE", 1)

        value = cast(dict, data_of(done)["parameters"])["source"]["value"]
        assert value["object_type"].endswith("Path")
        assert value["object"] == tmp_path.as_posix()

    def test_the_visits_of_a_loop_are_told_apart(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, CAPPED_LOOP)
        _, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)

        _, first = entry_state(workspace, session_id, capsys, "LOOP", 1)
        _, second = entry_state(workspace, session_id, capsys, "LOOP", 2)

        assert data_of(first)["outputs"] == {}
        assert data_of(second)["outputs"] == {"LOOP": "tick", "TURN": "turn"}
        assert data_of(second)["visit"] == 2

    def test_the_operator_form_names_the_values(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)
        with pytest.raises(SystemExit) as exc_info:
            main(
                [
                    "show-entry-state",
                    "--session-id",
                    session_id_of(response),
                    "--node",
                    "WRITE",
                    "--visit",
                    "1",
                    "--config",
                    workspace["config"],
                ]
            )

        text = capsys.readouterr().out

        assert exc_info.value.code == 0
        assert "Entry state of WRITE visit 1 attempt 1" in text
        assert "greeting" in text
        assert "hello" in text


class TestTheStore:
    def test_a_value_is_stored_once_however_many_entry_states_name_it(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, CAPPED_LOOP)
        _, response = start_keeping(workspace, capsys)
        session_id = session_id_of(response)

        values = (store_dir(workspace, session_id) / "values.jsonl").read_text(encoding="utf-8").splitlines()

        assert len(manifests_of(workspace, session_id)) == 6
        # Two distinct values pass through the loop, however often it turns.
        assert len(values) == 2

    def test_a_manifest_names_a_value_by_its_hash_and_never_carries_it(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)

        write = manifests_of(workspace, session_id_of(response))[2]

        greeting = cast(dict, write["parameters"])["greeting"]
        assert set(greeting) == {"source_node", "hash"}
        assert len(greeting["hash"]) == 64
        assert "hello" not in json.dumps(write)

    def test_the_state_file_does_not_grow_with_the_entry_states(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)

        state_text = (session_dir(workspace, session_id_of(response)) / "state.json").read_text(encoding="utf-8")

        assert "entry_state" not in state_text


class TestAnInteractiveNode:
    def test_a_pending_question_has_an_entry_state_before_it_has_a_record(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        code, paused = start_keeping(workspace, capsys)
        session_id = session_id_of(paused)

        shown_code, shown = entry_state(workspace, session_id, capsys, "ASK", 1)

        assert code == 2
        assert records_of(workspace, session_id) == []
        assert shown_code == 0, shown
        assert data_of(shown)["node_id"] == "ASK"

    def test_presenting_the_question_again_keeps_nothing_more(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start_keeping(workspace, capsys)
        session_id = session_id_of(paused)

        resume(workspace, session_id, capsys)
        resume(workspace, session_id, capsys)

        assert [manifest["key"] for manifest in manifests_of(workspace, session_id)] == ["ASK.1.1"]

    def test_a_second_attempt_of_the_visit_has_an_entry_state_of_its_own(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, INTERACTIVE_FLOW)
        _, paused = start_keeping(workspace, capsys)
        session_id = session_id_of(paused)

        resume(workspace, session_id, capsys, "--answer", answer("not yet"))
        code, shown = entry_state(workspace, session_id, capsys, "ASK", 1, "--attempt", "2")

        assert code == 0, shown
        assert data_of(shown)["attempt"] == 2
        assert [manifest["key"] for manifest in manifests_of(workspace, session_id)] == ["ASK.1.1", "ASK.1.2"]


class TestHavingNothing:
    def test_a_session_that_keeps_none_says_it_was_not_asked_to(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start(workspace, capsys)

        code, shown = entry_state(workspace, session_id_of(response), capsys, "WRITE", 1)

        assert code == 4
        assert shown["command_status"] == "error"
        assert "--keep-entry-state" in cast(str, shown["message"])

    def test_an_execution_that_never_ran_has_none(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)

        code, shown = entry_state(workspace, session_id_of(response), capsys, "WRITE", 2)

        assert code == 4
        assert "no entry state" in cast(str, shown["message"])

    def test_ordinals_are_counted_from_one(self, tmp_path, capsys):
        workspace = build_workspace(tmp_path, LINEAR_FLOW)
        _, response = start_keeping(workspace, capsys)

        code, shown = entry_state(workspace, session_id_of(response), capsys, "WRITE", 0)

        assert code == 4
        assert shown["command_status"] == "error"
