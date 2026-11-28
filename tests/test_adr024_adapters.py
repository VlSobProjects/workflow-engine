"""The adapters' half of the answer constraint: translating it, reporting it, overriding it. See ADR 024 §2 and §4.

The servers are the loopback fakes of the adapters' own test modules, so what is measured is the
request body a server receives and the reply the adapter returns for it, on success and on every
failure path the adapter has.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Iterator
from types import MappingProxyType
from typing import Any

import pytest

from tests.test_adr014_adapter_package import ScriptedServer, closed_port_url, completion, settings_for
from tests.test_adr014_lmstudio_adapter import INSTALLED_MODEL, FakeLmStudio
from tests.test_adr014_lmstudio_adapter import settings_for as lmstudio_settings_for
from tests.test_adr014_ollama_systemone_adapter import MODEL as DECISION_MODEL
from tests.test_adr014_ollama_systemone_adapter import NOUL, FakeOllama
from tests.test_adr014_ollama_systemone_adapter import settings_for as ollama_settings_for
from workflow_engine.providers.base_provider import (
    AnswerConstraint,
    AppliedConstraint,
    ConstraintLevel,
    ProviderCall,
    ProviderErrorClass,
)
from workflow_engine.registry.provider_registry import get_notes_for_provider
from workflow_engine_providers import lmstudio, ollama_systemone
from workflow_engine_providers.lmstudio import RELEASE_OPTION, LmStudioProvider
from workflow_engine_providers.ollama_systemone import OllamaSystemOneProvider
from workflow_engine_providers.openai_compatible import ADAPTER_NAME, OpenAICompatibleProvider

SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"summary": {"type": "string"}, "count": {"type": "integer"}},
    "required": ["summary"],
    "additionalProperties": False,
}
SCHEMA_CONSTRAINT = AnswerConstraint(ConstraintLevel.SCHEMA, schema=SCHEMA)
JSON_CONSTRAINT = AnswerConstraint(ConstraintLevel.JSON)
AUTHOR_FORMAT = {"type": "json_schema", "json_schema": {"name": "mine", "schema": {"type": "object"}}}
LEVEL_SENTENCE = "The request asked for structured output at level '{}'."


def a_call(constraint: AnswerConstraint | None = None, model: str = "asked-model", **options: object) -> ProviderCall:
    return ProviderCall(
        prompt="Summarize it.", model=model, options=MappingProxyType(dict(options)), constraint=constraint
    )


def _serve(server: Any) -> Iterator[Any]:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture
def server() -> Iterator[ScriptedServer]:
    yield from _serve(ScriptedServer())


@pytest.fixture
def lms() -> Iterator[FakeLmStudio]:
    lmstudio.reset_residency()
    yield from _serve(FakeLmStudio())
    lmstudio.reset_residency()


@pytest.fixture
def ollama() -> Iterator[FakeOllama]:
    ollama_systemone.reset_residency()
    yield from _serve(FakeOllama())
    ollama_systemone.reset_residency()


class TestTheLevelsEachAdapterTranslates:
    def test_openai_compatible_translates_the_schema_and_the_json_level(self) -> None:
        levels = OpenAICompatibleProvider.CONSTRAINT_LEVELS

        assert levels == {ConstraintLevel.SCHEMA, ConstraintLevel.JSON}

    def test_lmstudio_inherits_the_translation(self) -> None:
        assert LmStudioProvider.CONSTRAINT_LEVELS == OpenAICompatibleProvider.CONSTRAINT_LEVELS

    def test_ollama_systemone_translates_nothing(self) -> None:
        assert not OllamaSystemOneProvider.CONSTRAINT_LEVELS

    def test_the_operator_help_of_openai_compatible_names_the_translation_and_its_override_point(self) -> None:
        notes = " ".join(get_notes_for_provider(ADAPTER_NAME) or [])

        assert "response_format" in notes
        assert "translate_constraint" in notes


class TestTheRequestOpenAICompatibleSends:
    def test_the_schema_level_sends_the_schema_as_a_json_schema_without_strict(self, server: ScriptedServer) -> None:
        OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert server.last.body["response_format"] == {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": SCHEMA},
        }
        assert "strict" not in server.last.body["response_format"]["json_schema"]

    def test_the_json_level_sends_a_json_object(self, server: ScriptedServer) -> None:
        OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(JSON_CONSTRAINT))

        assert server.last.body["response_format"] == {"type": "json_object"}

    def test_a_call_without_a_constraint_sends_no_structured_output(self, server: ScriptedServer) -> None:
        OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call())

        assert "response_format" not in server.last.body

    @pytest.mark.parametrize("constraint", [None, SCHEMA_CONSTRAINT, JSON_CONSTRAINT])
    def test_the_author_s_own_structured_output_wins_and_is_sent_as_written(
        self, server: ScriptedServer, constraint: AnswerConstraint | None
    ) -> None:
        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(
            a_call(constraint, response_format=AUTHOR_FORMAT)
        )

        assert server.last.body["response_format"] == AUTHOR_FORMAT
        assert reply.constraint_applied is AppliedConstraint.AUTHOR

    def test_a_schema_handed_over_as_read_only_mappings_is_sent_as_plain_json(self, server: ScriptedServer) -> None:
        frozen = MappingProxyType(
            {
                "type": "object",
                "properties": MappingProxyType({"tags": MappingProxyType({"type": "array"})}),
                "required": ("tags",),
            }
        )

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(
            a_call(AnswerConstraint(ConstraintLevel.SCHEMA, schema=frozen))
        )

        assert not reply.failed
        assert server.last.body["response_format"]["json_schema"]["schema"] == {
            "type": "object",
            "properties": {"tags": {"type": "array"}},
            "required": ["tags"],
        }

    def test_the_schema_of_the_call_is_never_changed(self, server: ScriptedServer) -> None:
        schema = copy.deepcopy(SCHEMA)
        call = a_call(AnswerConstraint(ConstraintLevel.SCHEMA, schema=schema))
        provider = OpenAICompatibleProvider(settings_for(server.base_url))

        fields, _ = provider.translate_constraint(call)
        assert fields is not None
        fields["response_format"]["json_schema"]["schema"]["properties"]["injected"] = {"type": "string"}
        provider.complete(call)

        assert schema == SCHEMA


class TestTheLevelOpenAICompatibleReports:
    @pytest.mark.parametrize(
        ("constraint", "expected"),
        [
            (SCHEMA_CONSTRAINT, AppliedConstraint.SCHEMA),
            (JSON_CONSTRAINT, AppliedConstraint.JSON),
            (None, AppliedConstraint.NONE),
        ],
    )
    def test_an_answer_reports_the_level_that_was_applied(
        self, server: ScriptedServer, constraint: AnswerConstraint | None, expected: AppliedConstraint
    ) -> None:
        server.answers(body=completion('{"summary": "ok"}'))

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(constraint))

        assert not reply.failed
        assert reply.text == '{"summary": "ok"}'
        assert reply.constraint_applied is expected
        assert reply.message is None

    def test_a_refused_constraint_stays_an_invalid_request_and_names_the_level(self, server: ScriptedServer) -> None:
        server.answers(status=400, body={"error": {"message": "'response_format.type' must be 'json_object'"}})

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert reply.constraint_applied is AppliedConstraint.SCHEMA
        assert "'response_format.type' must be 'json_object'" in (reply.message or "")
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("schema"))
        assert len(server.received) == 1, "a refused constraint is not retried without it"

    def test_the_classification_of_a_failure_does_not_change_under_a_constraint(self, server: ScriptedServer) -> None:
        provider = OpenAICompatibleProvider(settings_for(server.base_url))
        for status, expected in [
            (429, ProviderErrorClass.RATE_LIMITED),
            (401, ProviderErrorClass.PERMANENT),
            (422, ProviderErrorClass.INVALID_REQUEST),
            (503, ProviderErrorClass.TRANSIENT),
        ]:
            server.answers(status=status, body={"error": "scripted"})
            assert provider.complete(a_call(JSON_CONSTRAINT)).error_class is expected

    @pytest.mark.parametrize(
        ("constraint", "options", "level"),
        [
            (SCHEMA_CONSTRAINT, {}, "schema"),
            (JSON_CONSTRAINT, {}, "json"),
            (None, {"response_format": AUTHOR_FORMAT}, "author"),
        ],
    )
    def test_an_http_failure_carries_the_level_and_names_it(
        self, server: ScriptedServer, constraint: AnswerConstraint | None, options: dict[str, object], level: str
    ) -> None:
        server.answers(status=500, body={"error": "internal"})

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(constraint, **options))

        assert reply.failed
        assert reply.constraint_applied is AppliedConstraint(level)
        assert "HTTP 500" in (reply.message or "")
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format(level))

    def test_a_failure_of_an_unconstrained_call_names_no_level(self, server: ScriptedServer) -> None:
        server.answers(status=500, body={"error": "internal"})

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call())

        assert reply.constraint_applied is AppliedConstraint.NONE
        assert "structured output" not in (reply.message or "")

    def test_a_timeout_carries_the_level(self, server: ScriptedServer) -> None:
        server.answers(delay=1.0)

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(
            a_call(SCHEMA_CONSTRAINT, timeout=0.05)
        )

        assert reply.error_class is ProviderErrorClass.TIMEOUT
        assert reply.constraint_applied is AppliedConstraint.SCHEMA
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("schema"))

    def test_a_connection_failure_carries_the_level(self) -> None:
        reply = OpenAICompatibleProvider(settings_for(closed_port_url())).complete(a_call(JSON_CONSTRAINT))

        assert reply.error_class is ProviderErrorClass.TRANSIENT
        assert reply.constraint_applied is AppliedConstraint.JSON
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("json"))

    @pytest.mark.parametrize("body", ["not json at all", {"choices": []}, ["a list"]])
    def test_an_unreadable_reply_carries_the_level(self, server: ScriptedServer, body: object) -> None:
        server.answers(body=body)

        reply = OpenAICompatibleProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert reply.error_class is ProviderErrorClass.PERMANENT
        assert reply.constraint_applied is AppliedConstraint.SCHEMA
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("schema"))


class JsonOnlyProvider(OpenAICompatibleProvider):
    """A server that takes a JSON object but refuses a schema: the fallback of ADR 024 §4."""

    def translate_constraint(self, call: ProviderCall) -> tuple[dict[str, Any] | None, AppliedConstraint]:
        fields, applied = super().translate_constraint(call)
        if applied is AppliedConstraint.SCHEMA:
            return {"response_format": {"type": "json_object"}}, AppliedConstraint.JSON
        return fields, applied


class GuidedJsonProvider(OpenAICompatibleProvider):
    """A server that takes the schema under a field of its own: passing it another way."""

    def translate_constraint(self, call: ProviderCall) -> tuple[dict[str, Any] | None, AppliedConstraint]:
        if call.constraint is not None and call.constraint.schema is not None:
            return {"guided_json": dict(call.constraint.schema)}, AppliedConstraint.SCHEMA
        return None, AppliedConstraint.NONE


class NoStructuredOutputProvider(OpenAICompatibleProvider):
    """A server with no structured output at all: send nothing and say so."""

    def translate_constraint(self, call: ProviderCall) -> tuple[dict[str, Any] | None, AppliedConstraint]:
        return None, AppliedConstraint.NONE


class TestASubclassOverridesOnlyTheTranslation:
    def test_a_fallback_to_the_json_level_is_sent_and_reported(self, server: ScriptedServer) -> None:
        reply = JsonOnlyProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert server.last.body["response_format"] == {"type": "json_object"}
        assert reply.constraint_applied is AppliedConstraint.JSON

    def test_the_fallback_keeps_the_author_s_precedence_it_inherits(self, server: ScriptedServer) -> None:
        reply = JsonOnlyProvider(settings_for(server.base_url)).complete(
            a_call(SCHEMA_CONSTRAINT, response_format=AUTHOR_FORMAT)
        )

        assert server.last.body["response_format"] == AUTHOR_FORMAT
        assert reply.constraint_applied is AppliedConstraint.AUTHOR

    def test_a_failure_names_the_level_the_override_sent(self, server: ScriptedServer) -> None:
        server.answers(status=400, body={"error": "json_object is not supported either"})

        reply = JsonOnlyProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert reply.constraint_applied is AppliedConstraint.JSON
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("json"))

    def test_the_schema_can_be_passed_another_way(self, server: ScriptedServer) -> None:
        reply = GuidedJsonProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert server.last.body["guided_json"] == SCHEMA
        assert "response_format" not in server.last.body
        assert reply.constraint_applied is AppliedConstraint.SCHEMA

    def test_sending_nothing_reports_none_and_the_call_still_goes_through(self, server: ScriptedServer) -> None:
        server.answers(body=completion("free text"))

        reply = NoStructuredOutputProvider(settings_for(server.base_url)).complete(a_call(SCHEMA_CONSTRAINT))

        assert "response_format" not in server.last.body
        assert not reply.failed
        assert reply.text == "free text"
        assert reply.constraint_applied is AppliedConstraint.NONE

    def test_the_rest_of_the_request_is_the_parent_s(self, server: ScriptedServer) -> None:
        JsonOnlyProvider(settings_for(server.base_url)).complete(
            a_call(SCHEMA_CONSTRAINT, system="Be terse.", temperature=0, timeout=30)
        )

        body = server.last.body
        assert server.last.path == "/v1/chat/completions"
        assert body["messages"][0] == {"role": "system", "content": "Be terse."}
        assert body["temperature"] == 0
        assert "timeout" not in body


class TestLmStudioCarriesTheLevel:
    def chat_bodies(self, lms: FakeLmStudio) -> list[dict[str, object]]:
        return [body for _, path, body in lms.requests if path == "/v1/chat/completions"]

    def test_the_inherited_translation_reaches_the_chat_request(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(a_call(SCHEMA_CONSTRAINT, model=INSTALLED_MODEL))

        assert not reply.failed
        assert reply.constraint_applied is AppliedConstraint.SCHEMA
        assert self.chat_bodies(lms)[-1]["response_format"] == {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": SCHEMA},
        }

    def test_the_json_level_is_sent_as_an_any_object_schema(self, lms: FakeLmStudio) -> None:
        # LM Studio answers a 'json_object' response format with a 400, measured on a live server.
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(a_call(JSON_CONSTRAINT, model=INSTALLED_MODEL))

        assert not reply.failed
        assert reply.constraint_applied is AppliedConstraint.JSON
        assert self.chat_bodies(lms)[-1]["response_format"] == {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": {"type": "object"}},
        }

    def test_the_author_s_structured_output_wins_over_the_json_level(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(
            a_call(JSON_CONSTRAINT, model=INSTALLED_MODEL, response_format=AUTHOR_FORMAT)
        )

        assert reply.constraint_applied is AppliedConstraint.AUTHOR
        assert self.chat_bodies(lms)[-1]["response_format"] == AUTHOR_FORMAT

    def test_a_release_after_the_call_keeps_the_level_of_its_reply(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(
            a_call(JSON_CONSTRAINT, model=INSTALLED_MODEL, **{RELEASE_OPTION: True})
        )

        assert lms.loaded == {}
        assert reply.constraint_applied is AppliedConstraint.JSON
        assert "release" not in self.chat_bodies(lms)[-1]

    def test_a_chat_failure_after_the_load_carries_and_names_the_level(self, lms: FakeLmStudio) -> None:
        provider = LmStudioProvider(lmstudio_settings_for(lms))
        provider.endpoint = provider.endpoint.replace("/chat/completions", "/nowhere")

        reply = provider.complete(a_call(SCHEMA_CONSTRAINT, model=INSTALLED_MODEL, **{RELEASE_OPTION: True}))

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert reply.constraint_applied is AppliedConstraint.SCHEMA
        assert (reply.message or "").endswith(LEVEL_SENTENCE.format("schema"))

    def test_the_author_s_structured_output_is_reported_through_lmstudio(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(
            a_call(SCHEMA_CONSTRAINT, model=INSTALLED_MODEL, response_format=AUTHOR_FORMAT)
        )

        assert reply.constraint_applied is AppliedConstraint.AUTHOR
        assert self.chat_bodies(lms)[-1]["response_format"] == AUTHOR_FORMAT

    def test_a_load_failure_before_any_chat_request_reports_none(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms)).complete(
            a_call(SCHEMA_CONSTRAINT, model="a-publisher/not-downloaded")
        )

        assert reply.failed
        assert reply.constraint_applied is AppliedConstraint.NONE
        assert "structured output" not in (reply.message or "")
        assert self.chat_bodies(lms) == []

    def test_a_listing_failure_before_any_chat_request_reports_none(self, lms: FakeLmStudio) -> None:
        reply = LmStudioProvider(lmstudio_settings_for(lms, api_base_url=closed_port_url())).complete(
            a_call(JSON_CONSTRAINT, model=INSTALLED_MODEL)
        )

        assert reply.error_class is ProviderErrorClass.TRANSIENT
        assert reply.constraint_applied is AppliedConstraint.NONE
        assert self.chat_bodies(lms) == []


class TestOllamaSystemOneIgnoresTheConstraint:
    def test_a_constrained_call_goes_through_unchanged_and_reports_none(self, ollama: FakeOllama) -> None:
        provider = OllamaSystemOneProvider(ollama_settings_for(ollama.base_url))
        questions = {"is_trip": NOUL}

        plain = provider.complete(a_call(model=DECISION_MODEL, questions=questions))
        constrained = provider.complete(a_call(SCHEMA_CONSTRAINT, model=DECISION_MODEL, questions=questions))

        first, second = ollama.calls()
        assert second == first
        assert constrained.text == plain.text
        assert constrained.constraint_applied is AppliedConstraint.NONE

    def test_a_failure_of_a_constrained_call_reports_none(self, ollama: FakeOllama) -> None:
        ollama.refusal = (400, {"error": "scripted refusal"})

        reply = OllamaSystemOneProvider(ollama_settings_for(ollama.base_url)).complete(
            a_call(JSON_CONSTRAINT, model=DECISION_MODEL, questions={"is_trip": NOUL})
        )

        assert reply.failed
        assert reply.constraint_applied is AppliedConstraint.NONE
