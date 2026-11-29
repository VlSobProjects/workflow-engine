"""Two core components a per-section loop of the documentation digest needs.

An inner loop that walks a fresh queue on every pass of an outer one must seed that queue again, and
a prompt must be bounded in the graph, since a model server may truncate an overlong prompt without
reporting an overflow. Session `2026-11-29-architecture-1`, decisions 1 and 2.
"""

import json
from pathlib import Path

import pytest

from tests.test_adr006_e2e_scan import create_engine
from workflow_engine.actions.modify_param_functions import init_deque_param
from workflow_engine.collection_param_handlers import WriteParamMode
from workflow_engine.exceptions import FunctionRuntimeError
from workflow_engine.validators.output_function_validators import is_text_length_at_most


@pytest.fixture(autouse=True, scope="module")
def _components_registered(tmp_path_factory):
    create_engine(tmp_path_factory.mktemp("registration"))


def _function_node(node_id: str, function_name: str, parameters: dict, transitions: list) -> dict:
    return {
        "id": node_id,
        "action_type": "function",
        "action_parameters": {"function_name": function_name, "function_parameters": parameters},
        "transitions": transitions,
    }


def _run(tmp_path: Path, workflow: dict):
    workflow_path = tmp_path / "workflow.json"
    workflow_path.write_text(json.dumps(workflow, indent=2))
    engine = create_engine(tmp_path)
    session_id = engine.init_new_session(workflow_path)
    _, state = engine.start_workflow(session_id)
    assert state is not None
    return state


class TestSeedingAQueueAgain:
    def test_the_queue_refuses_to_overwrite_by_default(self):
        assert init_deque_param("sections", [1, 2]).param_writes["sections"].allow_overwrite is False

    def test_a_loop_may_ask_for_a_fresh_queue(self):
        write = init_deque_param("sections", [1, 2], allow_overwrite=True).param_writes["sections"]

        assert (write.mode, list(write.value), write.allow_overwrite) == (WriteParamMode.SET, [1, 2], True)

    def test_an_inner_queue_is_walked_afresh_on_every_pass_of_the_outer_loop(self, tmp_path: Path):
        pop = {"on_empty": "empty", "on_set": "has_item"}
        workflow = {
            "schema_version": "1",
            "flow_id": "nested-queue",
            "start_node_id": "INIT_PAGES",
            "nodes": [
                _function_node(
                    "INIT_PAGES", "init_deque_param", {"param_name": "pages", "items": ["a", "b"]}, [{"next": "SEEN"}]
                ),
                _function_node("SEEN", "init_list_param", {"param_name": "seen"}, [{"next": "POP_PAGE"}]),
                _function_node(
                    "POP_PAGE",
                    "set_param_from_deque",
                    {"deque_param_name": "pages", "param_name": "page", **pop},
                    [{"validator": {"equals": "empty"}, "stop": True}, {"next": "INIT_SECTIONS"}],
                ),
                _function_node(
                    "INIT_SECTIONS",
                    "init_deque_param",
                    {"param_name": "sections", "items": [1, 2], "allow_overwrite": True},
                    [{"next": "POP_SECTION"}],
                ),
                _function_node(
                    "POP_SECTION",
                    "set_param_from_deque",
                    {"deque_param_name": "sections", "param_name": "section", **pop},
                    [{"validator": {"equals": "empty"}, "next": "POP_PAGE"}, {"next": "VISIT"}],
                ),
                _function_node(
                    "VISIT",
                    "append_to_param",
                    {"param_name": "seen", "value": "param.section"},
                    [{"next": "POP_SECTION"}],
                ),
            ],
        }

        state = _run(tmp_path, workflow)

        assert state.get_param("seen", list) == [1, 2, 1, 2]


class TestAValueOfAnotherTypeOverAParameter:
    def test_a_queue_of_numbers_walked_to_its_end_leaves_a_session_that_loads(self, tmp_path: Path):
        """'set_param_from_deque' writes its 'on_empty' text over the last number it popped; the state must
        keep a codec that reads that text back, or every later command on the session fails to load it."""

        workflow = {
            "schema_version": "1",
            "flow_id": "numbers-to-the-end",
            "start_node_id": "INIT",
            "nodes": [
                _function_node(
                    "INIT", "init_deque_param", {"param_name": "numbers", "items": [1, 2]}, [{"next": "POP"}]
                ),
                _function_node(
                    "POP",
                    "set_param_from_deque",
                    {"deque_param_name": "numbers", "param_name": "number", "on_empty": "empty", "on_set": "has_item"},
                    [{"validator": {"equals": "empty"}, "stop": True}, {"next": "POP"}],
                ),
            ],
        }
        workflow_path = tmp_path / "workflow.json"
        workflow_path.write_text(json.dumps(workflow))
        engine = create_engine(tmp_path)
        session_id = engine.init_new_session(workflow_path)
        engine.start_workflow(session_id)

        reloaded = create_engine(tmp_path).get_status(session_id=session_id)

        assert reloaded.get_param("number", str) == "empty"

    def test_a_value_of_the_same_type_keeps_the_parameter_s_codec(self, tmp_path: Path):
        state = _run(
            tmp_path,
            {
                "schema_version": "1",
                "flow_id": "same-type",
                "start_node_id": "INIT",
                "nodes": [
                    _function_node(
                        "INIT", "init_deque_param", {"param_name": "numbers", "items": [1, 2]}, [{"next": "POP"}]
                    ),
                    _function_node(
                        "POP",
                        "set_param_from_deque",
                        {"deque_param_name": "numbers", "param_name": "number", "on_set": "has_item"},
                        [{"next": "POP_AGAIN"}],
                    ),
                    _function_node(
                        "POP_AGAIN",
                        "set_param_from_deque",
                        {"deque_param_name": "numbers", "param_name": "number", "on_set": "has_item"},
                        [{"stop": True}],
                    ),
                ],
            },
        )

        assert state.get_param("number", int) == 2
        assert state.params["number"].codec.python_type() is int


class TestBoundingATextByItsLength:
    def test_a_text_within_the_bound_holds(self):
        assert is_text_length_at_most("12345", 5) is True

    def test_a_text_over_the_bound_does_not_hold(self):
        assert is_text_length_at_most("123456", 5) is False

    def test_an_empty_text_holds_for_a_zero_bound(self):
        assert is_text_length_at_most("", 0) is True

    def test_a_value_that_is_not_a_string_is_measured_as_its_text(self):
        """The one rendering rule of ADR 008: a path is measured in its POSIX form."""

        assert is_text_length_at_most(Path("a") / "b", 3) is True
        assert is_text_length_at_most(Path("a") / "b", 2) is False

    @pytest.mark.parametrize("maximum", [-1, 2.5, "10", True])
    def test_a_bound_that_is_not_a_non_negative_integer_is_refused(self, maximum: object):
        with pytest.raises(FunctionRuntimeError, match="maximum"):
            is_text_length_at_most("text", maximum)  # type: ignore[arg-type]

    @pytest.mark.parametrize(("text", "route"), [("short", "whole"), ("a text over the bound", "split")])
    def test_a_workflow_routes_an_overlong_text_to_its_split_branch(self, tmp_path: Path, text: str, route: str):
        workflow = {
            "schema_version": "1",
            "flow_id": "bounded-prompt",
            "start_node_id": "TEXT",
            "nodes": [
                {**_function_node("TEXT", "echo_value", {"value": text}, [{"next": "CHECK"}]), "save_as": "text"},
                _function_node(
                    "CHECK",
                    "echo_value",
                    {"value": "param.text"},
                    [
                        {
                            "validator": {
                                "function_name": "is_text_length_at_most",
                                "function_parameters": {"text": "param.text", "maximum": 10},
                            },
                            "next": "WHOLE",
                        },
                        {"next": "SPLIT"},
                    ],
                ),
                {**_function_node("WHOLE", "echo_value", {"value": "whole"}, [{"stop": True}]), "save_as": "route"},
                {**_function_node("SPLIT", "echo_value", {"value": "split"}, [{"stop": True}]), "save_as": "route"},
            ],
        }

        state = _run(tmp_path, workflow)

        assert state.get_param("route", str) == route
