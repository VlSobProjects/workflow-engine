"""The answer declaration as the constraint of a model reply. See ADR 024.

The codec forms of value and the one schema builder (§3), the `constrain` key of the `llm` node and
the constraint it hands its adapter (§1, §2), the audit of the call with its constraint (§5), the
`fake` adapter reporting what it was asked to apply, and the levels an adapter translates on the help
surface. Every call stays in the process: the `fake` adapter, or a spy adapter defined here.
"""

import json
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest

import workflow_engine.codecs.base_codecs  # noqa: F401 - registers the codecs the declarations resolve
from workflow_engine.actions.action_llm import PROVIDER_FAILED, LlmAction
from workflow_engine.answer_schema import answer_schema
from workflow_engine.codecs.base_codecs import (
    DequeCodec,
    DictCodec,
    IntCodec,
    ListCodec,
    NumberCodec,
    PathCodec,
    SetCodec,
    StringCodec,
)
from workflow_engine.exceptions import ActionConfigurationError, WorkflowConfigurationError
from workflow_engine.help_contract.builder import build_component_payload, find_help_component
from workflow_engine.help_contract.renderers import TextComponentRenderer
from workflow_engine.models.state import StateModel, StateReadOnlyView
from workflow_engine.models.workflow import validate_input_declarations
from workflow_engine.providers.base_provider import (
    AnswerConstraint,
    AppliedConstraint,
    BaseProvider,
    ConstraintLevel,
    ProviderCall,
    ProviderErrorClass,
    ProviderReply,
    ProviderSettings,
)
from workflow_engine.providers.fake_provider import FakeProvider
from workflow_engine.providers.provider_seat import install_provider_settings
from workflow_engine.registry import type_registry
from workflow_engine.registry.action_registry import get_metadata_for_action
from workflow_engine.registry.provider_registry import register_provider
from workflow_engine.registry.type_registry import Codec, NoCodec, register_type

NODE_ID = "ASK_MODEL"
DECLARATION = [
    {"name": "category", "type": "str"},
    {"name": "pages", "type": "int", "required": False},
    {"name": "note"},
]
SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": "string"}, "pages": {"type": "integer"}, "note": {}},
    "required": ["category", "note"],
    "additionalProperties": False,
}


def _state(tmp_path: Path) -> StateReadOnlyView:
    state = StateModel(
        timestamp=datetime.now(tz=UTC),
        work_dir=tmp_path,
        schema_version="1",
        flow_id="f",
        current_node_id=NODE_ID,
        session_id="s",
    )
    return StateReadOnlyView.from_state(state)


def _seat(adapter: str = "fake", **options) -> None:
    install_provider_settings(
        {"local": ProviderSettings(name="local", adapter=adapter, model="small-1", options=MappingProxyType(options))}
    )


def _llm(**parameters) -> LlmAction:
    return LlmAction({"provider": "local", "prompt": "Classify", "answer": DECLARATION, "format": "json", **parameters})


def _declarations(raw: list[dict[str, object]]):
    return validate_input_declarations(raw, "answer")


def _artifact_text(tmp_path: Path, output, name: str) -> str:
    return (tmp_path / "artifacts" / output.artifacts[name].relative_path).read_text(encoding="utf-8")


class _Opaque:
    """A value type of an external codec in this module."""


class _Broken:
    """A value type of an external codec whose form cannot be produced."""


@pytest.fixture
def codec_guard():
    """Keep the codec registries as they were around a test that registers an external codec."""
    registries = (type_registry.CODECS, type_registry.CODEC_REGISTRY, type_registry.CODEC_METADATA)
    snapshots = [dict(registry) for registry in registries]
    yield
    for registry, snapshot in zip(registries, snapshots, strict=True):
        registry.clear()
        registry.update(snapshot)


def _register_opaque_codec() -> str:
    @register_type(_Opaque)
    class OpaqueCodec(Codec):
        @classmethod
        def value_to_dict_obj(cls, value: object) -> object:
            return value

        @classmethod
        def value_from_dict_obj(cls, value: object) -> object:
            return value

    return OpaqueCodec.type_name()


def _register_broken_codec() -> str:
    @register_type(_Broken)
    class BrokenCodec(Codec):
        @classmethod
        def value_to_dict_obj(cls, value: object) -> object:
            return value

        @classmethod
        def value_from_dict_obj(cls, value: object) -> object:
            return value

        @classmethod
        def json_schema(cls) -> dict[str, object]:
            raise RuntimeError("no form for this one")

    return BrokenCodec.type_name()


CALLS: list[ProviderCall] = []


def _register_spy_adapter(applied: AppliedConstraint = AppliedConstraint.NONE) -> None:
    CALLS.clear()

    @register_provider("An adapter that keeps the calls it was handed.", provider_type="spy")
    class SpyProvider(BaseProvider):
        def complete(self, call: ProviderCall) -> ProviderReply:
            CALLS.append(call)
            return ProviderReply.answer('{"category": "invoice", "note": "n"}', constraint_applied=applied)


def _register_mutating_adapter() -> None:
    """An adapter adapting the schema to a strict dialect in place, as a subclass for a server might."""
    CALLS.clear()

    @register_provider(
        "An adapter that makes every name required in the schema it was handed.", provider_type="mutating"
    )
    class MutatingProvider(BaseProvider):
        def complete(self, call: ProviderCall) -> ProviderReply:
            CALLS.append(call)
            schema = cast(dict[str, object], call.constraint.schema if call.constraint else {})
            schema["required"] = list(cast(dict[str, object], schema["properties"]))
            cast(dict[str, object], schema["properties"])["note"] = {"type": "null"}
            return ProviderReply.answer(
                '{"category": "invoice", "note": "n"}', constraint_applied=AppliedConstraint.SCHEMA
            )


def _register_raising_adapter() -> None:
    @register_provider("An adapter that breaks the contract by raising.", provider_type="raising")
    class RaisingProvider(BaseProvider):
        def complete(self, call: ProviderCall) -> ProviderReply:
            raise RuntimeError("the socket is gone")


class TestTheFormOfACodecValue:
    @pytest.mark.parametrize(
        ("codec", "form"),
        [
            (StringCodec, {"type": "string"}),
            (PathCodec, {"type": "string"}),
            (IntCodec, {"type": "integer"}),
            (NumberCodec, {"type": "number"}),
            (ListCodec, {"type": "array"}),
            (SetCodec, {"type": "array"}),
            (DequeCodec, {"type": "array"}),
            (DictCodec, {"type": "object"}),
        ],
    )
    def test_each_built_in_codec_declares_the_form_of_its_value(self, codec, form):
        assert codec.json_schema() == form

    def test_a_collection_form_types_no_items_and_asks_for_no_uniqueness(self):
        assert set(SetCodec.json_schema()) == {"type"}

    def test_a_codec_that_declares_no_form_takes_any_value(self, codec_guard):
        _register_opaque_codec()

        assert type_registry.CODECS[_Opaque].json_schema() == {}
        assert NoCodec.json_schema() == {}

    def test_every_call_returns_a_fresh_form(self):
        form = StringCodec.json_schema()
        form["type"] = "integer"

        assert StringCodec.json_schema() == {"type": "string"}

    def test_the_registered_codecs_cover_the_built_in_types(self):
        assert {str, Path, int, float, list, set, deque, dict} <= set(type_registry.CODECS)


class TestTheSchemaBuilder:
    def test_a_typed_declaration_gives_the_form_of_its_codec(self):
        schema = answer_schema(_declarations([{"name": "pages", "type": "int"}]))

        assert schema["properties"] == {"pages": {"type": "integer"}}

    def test_an_untyped_declaration_constrains_nothing_but_the_name(self):
        schema = answer_schema(_declarations([{"name": "note"}]))

        assert schema["properties"] == {"note": {}}

    def test_the_required_names_are_listed_in_declaration_order(self):
        declarations = _declarations(
            [{"name": "zeta"}, {"name": "alpha", "required": False}, {"name": "mid", "type": "float"}]
        )

        assert answer_schema(declarations)["required"] == ["zeta", "mid"]

    def test_the_schema_is_a_closed_object_of_the_declared_names(self):
        assert answer_schema(_declarations(DECLARATION)) == SCHEMA

    def test_an_empty_declaration_gives_the_schema_of_an_empty_object(self):
        assert answer_schema(()) == {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        }

    def test_the_schema_carries_no_description(self):
        declarations = _declarations([{"name": "category", "type": "str", "description": "The category"}])

        assert "description" not in json.dumps(answer_schema(declarations))

    def test_a_nested_form_of_an_external_codec_is_never_shared(self, codec_guard):
        shared = {"type": "object", "properties": {"x": {"type": "string"}}}

        @register_type(_Opaque)
        class NestedCodec(Codec):
            @classmethod
            def value_to_dict_obj(cls, value: object) -> object:
                return value

            @classmethod
            def value_from_dict_obj(cls, value: object) -> object:
                return value

            @classmethod
            def json_schema(cls) -> dict[str, object]:
                return shared

        schema = answer_schema(_declarations([{"name": "item", "type": NestedCodec.type_name()}]))
        cast(dict[str, dict[str, object]], schema["properties"])["item"]["properties"]["x"]["type"] = "integer"

        assert shared == {"type": "object", "properties": {"x": {"type": "string"}}}

    def test_an_external_codec_without_a_form_constrains_nothing(self, codec_guard):
        type_name = _register_opaque_codec()

        schema = answer_schema(_declarations([{"name": "thing", "type": type_name}]))

        assert schema["properties"] == {"thing": {}}

    def test_a_codec_whose_form_cannot_be_produced_is_a_configuration_error(self, codec_guard):
        type_name = _register_broken_codec()

        with pytest.raises(WorkflowConfigurationError, match="cannot give the form"):
            answer_schema(_declarations([{"name": "thing", "type": type_name}]))


class TestTheConstrainKey:
    def test_the_key_is_offered_on_the_help_surface(self):
        metadata = get_metadata_for_action("llm")

        assert metadata is not None
        assert "constrain" in metadata.optional_parameters

    def test_a_json_node_is_constrained_to_the_schema_by_default(self):
        action = _llm()

        assert action.constraint_level is ConstraintLevel.SCHEMA
        assert action.constraint == AnswerConstraint(level=ConstraintLevel.SCHEMA, schema=SCHEMA)

    def test_the_json_level_carries_no_schema(self):
        assert _llm(constrain="json").constraint == AnswerConstraint(level=ConstraintLevel.JSON)

    def test_the_none_level_carries_no_constraint(self):
        action = _llm(constrain="none")

        assert action.constraint_level is ConstraintLevel.NONE
        assert action.constraint is None

    def test_a_json_node_declaring_no_name_is_constrained_to_an_empty_object(self):
        action = _llm(answer=[])

        assert action.constraint is not None
        assert action.constraint.schema == answer_schema(())

    def test_a_text_node_is_never_constrained(self):
        action = LlmAction({"provider": "local", "prompt": "Summarize", "answer": [{"name": "summary"}]})

        assert action.constraint_level is ConstraintLevel.NONE
        assert action.constraint is None

    @pytest.mark.parametrize("level", ["schema", "json", "none"])
    def test_the_key_on_a_text_node_is_a_configuration_error(self, level):
        with pytest.raises(ActionConfigurationError, match="never constrained"):
            LlmAction({"provider": "local", "prompt": "Summarize", "answer": [], "format": "text", "constrain": level})

    def test_a_level_outside_the_three_is_a_configuration_error(self):
        with pytest.raises(ActionConfigurationError, match="constrain"):
            _llm(constrain="strict")

    def test_a_codec_whose_form_cannot_be_produced_fails_the_build_of_the_node(self, codec_guard):
        type_name = _register_broken_codec()

        with pytest.raises(ActionConfigurationError, match="cannot give the form"):
            _llm(answer=[{"name": "thing", "type": type_name}])

    def test_a_broken_codec_does_not_matter_below_the_schema_level(self, codec_guard):
        type_name = _register_broken_codec()

        assert _llm(answer=[{"name": "thing", "type": type_name}], constrain="json").constraint is not None


class TestTheConstraintOnTheCall:
    def test_the_call_carries_the_schema_built_with_the_node(self, tmp_path, provider_seat_guard):
        _register_spy_adapter()
        _seat(adapter="spy")

        _llm().execute(_state(tmp_path), None)

        assert CALLS[0].constraint == AnswerConstraint(level=ConstraintLevel.SCHEMA, schema=SCHEMA)

    def test_an_adapter_changing_its_schema_changes_neither_the_next_call_nor_the_audit(
        self, tmp_path, provider_seat_guard
    ):
        _register_mutating_adapter()
        _seat(adapter="mutating")
        node = _llm(record=True)

        output = node.execute(_state(tmp_path), None)
        node.execute(_state(tmp_path), None)

        assert CALLS[0].constraint is not None and CALLS[0].constraint.schema != SCHEMA
        assert node.constraint == AnswerConstraint(level=ConstraintLevel.SCHEMA, schema=SCHEMA)
        assert json.loads(_artifact_text(tmp_path, output, f"{NODE_ID}.schema.1.1")) == SCHEMA
        assert CALLS[1].constraint is not None and CALLS[1].constraint.schema is not CALLS[0].constraint.schema

    def test_the_call_carries_the_json_level_alone(self, tmp_path, provider_seat_guard):
        _register_spy_adapter()
        _seat(adapter="spy")

        _llm(constrain="json").execute(_state(tmp_path), None)

        assert CALLS[0].constraint == AnswerConstraint(level=ConstraintLevel.JSON)

    def test_an_unconstrained_call_carries_nothing(self, tmp_path, provider_seat_guard):
        _register_spy_adapter()
        _seat(adapter="spy")

        _llm(constrain="none").execute(_state(tmp_path), None)

        assert CALLS[0].constraint is None

    def test_the_reply_is_still_bound_by_the_declaration(self, tmp_path, provider_seat_guard):
        _seat(replies=['{"category": "invoice", "note": "n", "extra": 1}'])

        output = _llm().execute(_state(tmp_path), None)

        assert output.error_code == "llm_answer_invalid"


class TestTheFakeAdapter:
    def test_it_translates_the_schema_and_the_json_level(self):
        assert set(FakeProvider.CONSTRAINT_LEVELS) == {ConstraintLevel.SCHEMA, ConstraintLevel.JSON}

    @pytest.mark.parametrize(
        ("constraint", "applied"),
        [
            (AnswerConstraint(level=ConstraintLevel.SCHEMA, schema={"type": "object"}), AppliedConstraint.SCHEMA),
            (AnswerConstraint(level=ConstraintLevel.JSON), AppliedConstraint.JSON),
            (None, AppliedConstraint.NONE),
        ],
    )
    @pytest.mark.parametrize(
        "options",
        [
            {},
            {"replies": ["scripted"]},
            {"replies": [{"text": "scripted"}]},
            {"replies": [{"error": "timeout"}]},
        ],
    )
    def test_every_reply_reports_the_level_of_the_call(self, constraint, applied, options):
        provider = FakeProvider(ProviderSettings(name="local", adapter="fake", options=MappingProxyType(options)))

        reply = provider.complete(ProviderCall(prompt="p", model="m", constraint=constraint))

        assert reply.constraint_applied is applied

    @pytest.mark.parametrize("option", [{"reply": "scripted"}, {"error": "transient"}])
    def test_a_reply_scripted_by_a_call_option_reports_it_too(self, option):
        provider = FakeProvider(ProviderSettings(name="local", adapter="fake"))
        call = ProviderCall(
            prompt="p", model="m", options=MappingProxyType(option), constraint=AnswerConstraint(ConstraintLevel.JSON)
        )

        assert provider.complete(call).constraint_applied is AppliedConstraint.JSON


class TestTheAuditOfTheCall:
    @pytest.mark.parametrize("level", ["schema", "json", "none"])
    def test_the_details_carry_the_requested_and_the_applied_level(self, tmp_path, provider_seat_guard, level):
        _seat(replies=['{"category": "invoice", "note": "n"}'])

        details = _llm(constrain=level).execute(_state(tmp_path), None).details

        assert details["constraint_requested"] == level
        assert details["constraint_applied"] == level

    def test_an_adapter_that_translates_nothing_shows_the_difference(self, tmp_path, provider_seat_guard):
        _register_spy_adapter(AppliedConstraint.NONE)
        _seat(adapter="spy")

        details = _llm().execute(_state(tmp_path), None).details

        assert (details["constraint_requested"], details["constraint_applied"]) == ("schema", "none")

    def test_an_author_setting_reported_by_the_adapter_is_kept(self, tmp_path, provider_seat_guard):
        _register_spy_adapter(AppliedConstraint.AUTHOR)
        _seat(adapter="spy")

        assert _llm().execute(_state(tmp_path), None).details["constraint_applied"] == "author"

    def test_a_text_node_requests_none(self, tmp_path, provider_seat_guard):
        _seat(replies=["a summary"])
        action = LlmAction({"provider": "local", "prompt": "Summarize", "answer": [{"name": "summary"}]})

        details = action.execute(_state(tmp_path), None).details

        assert (details["constraint_requested"], details["constraint_applied"]) == ("none", "none")

    def test_a_failed_call_carries_the_levels_too(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"error": "invalid_request", "message": "schema refused"}])

        details = _llm().execute(_state(tmp_path), None).details

        assert details["error_class"] == ProviderErrorClass.INVALID_REQUEST.value
        assert (details["constraint_requested"], details["constraint_applied"]) == ("schema", "schema")

    def test_an_adapter_that_raised_applied_nothing(self, tmp_path, provider_seat_guard):
        _register_raising_adapter()
        _seat(adapter="raising")

        output = _llm().execute(_state(tmp_path), None)

        assert output.error_code == PROVIDER_FAILED
        assert (output.details["constraint_requested"], output.details["constraint_applied"]) == ("schema", "none")

    def test_the_facts_of_the_call_carry_the_levels(self, tmp_path, provider_seat_guard):
        _seat(replies=['{"category": "invoice", "note": "n"}'])

        output = _llm(constrain="json", save_call_as="facts").execute(_state(tmp_path), None)
        facts = cast(dict, output.get_param("facts"))

        assert (facts["constraint_requested"], facts["constraint_applied"]) == ("json", "json")


class TestTheSchemaArtifact:
    def test_the_schema_sent_is_written_beside_the_prompt_and_the_reply(self, tmp_path, provider_seat_guard):
        _seat(replies=['{"category": "invoice", "note": "n"}'])

        output = _llm(record=True).execute(_state(tmp_path), None)

        assert set(output.artifacts) == {f"{NODE_ID}.prompt.1.1", f"{NODE_ID}.schema.1.1", f"{NODE_ID}.reply.1.1"}
        assert json.loads(_artifact_text(tmp_path, output, f"{NODE_ID}.schema.1.1")) == SCHEMA
        assert output.artifacts[f"{NODE_ID}.schema.1.1"].relative_path.suffix == ".json"

    def test_a_failed_call_leaves_the_schema_it_sent(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"error": "invalid_request", "message": "schema refused"}])

        output = _llm(record=True).execute(_state(tmp_path), None)

        assert set(output.artifacts) == {f"{NODE_ID}.prompt.1.1", f"{NODE_ID}.schema.1.1"}
        assert json.loads(_artifact_text(tmp_path, output, f"{NODE_ID}.schema.1.1")) == SCHEMA

    def test_a_refused_reply_keeps_the_schema_too(self, tmp_path, provider_seat_guard):
        _seat(replies=["not json at all"])

        output = _llm(record=True).execute(_state(tmp_path), None)

        assert output.error_code == "llm_answer_invalid"
        assert f"{NODE_ID}.schema.1.1" in output.artifacts

    @pytest.mark.parametrize("level", ["json", "none"])
    def test_no_schema_is_written_where_none_was_sent(self, tmp_path, provider_seat_guard, level):
        _seat(replies=['{"category": "invoice", "note": "n"}'])

        output = _llm(record=True, constrain=level).execute(_state(tmp_path), None)

        assert set(output.artifacts) == {f"{NODE_ID}.prompt.1.1", f"{NODE_ID}.reply.1.1"}

    def test_nothing_is_written_without_record(self, tmp_path, provider_seat_guard):
        _seat(replies=['{"category": "invoice", "note": "n"}'])

        assert _llm().execute(_state(tmp_path), None).artifacts == {}


class TestTheLevelsOnTheProviderHelp:
    def test_the_payload_lists_the_levels_the_adapter_translates(self):
        payload = build_component_payload("providers", "fake")

        assert payload is not None
        component = cast(dict[str, object], payload["component"])
        assert component["constraint_levels"] == ["json", "schema"]

    def test_an_adapter_that_translates_none_lists_none(self, provider_seat_guard):
        _register_spy_adapter()

        payload = build_component_payload("providers", "spy")

        assert payload is not None
        assert cast(dict[str, object], payload["component"])["constraint_levels"] == []

    def test_the_text_help_names_the_levels(self, provider_seat_guard):
        _register_spy_adapter()

        assert (
            "Answer constraint levels translated: json, schema"
            in TextComponentRenderer(find_help_component("providers", "fake")).render()
        )
        assert (
            "Answer constraint levels translated: (no level)"
            in TextComponentRenderer(find_help_component("providers", "spy")).render()
        )
