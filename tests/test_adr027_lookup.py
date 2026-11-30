"""The adapters that look the facts of a model up: `lmstudio`, `ollama`, `ollama_systemone`. See ADR 027 §4.

Each is measured against a loopback server that lists its models in the form the real server was
observed to answer in session `2026-11-30-implementation-4`: the listing of LM Studio with a
quantization, a largest context and the configuration of every loaded instance, and the list of
running models of Ollama with a digest, a quantization level and a loaded context length.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from types import MappingProxyType
from typing import cast

import pytest

from tests import test_adr014_lmstudio_adapter as lms_fixture
from tests import test_adr014_ollama_systemone_adapter as ollama_fixture
from tests.test_adr014_adapter_package import completion
from tests.test_adr014_lmstudio_adapter import INSTALLED_MODEL, FakeLmStudio
from tests.test_adr014_ollama_systemone_adapter import MODEL as DECISION_MODEL
from tests.test_adr014_ollama_systemone_adapter import NOUL, FakeOllama
from workflow_engine.help_contract.builder import build_component_payload
from workflow_engine.providers.base_provider import (
    FactSource,
    ProviderCall,
    ProviderErrorClass,
    ProviderSettings,
    ReportedFact,
    undeclared_facts,
)
from workflow_engine.registry.provider_registry import get_registered_provider
from workflow_engine_providers import lmstudio, ollama_facts, ollama_systemone
from workflow_engine_providers.lmstudio import LOAD_CONFIG_OPTION, RELEASE_OPTION, LmStudioProvider
from workflow_engine_providers.ollama import ADAPTER_NAME as OLLAMA_ADAPTER_NAME
from workflow_engine_providers.ollama import OllamaProvider
from workflow_engine_providers.ollama_systemone import OllamaSystemOneProvider
from workflow_engine_providers.openai_compatible import OpenAICompatibleProvider

LISTING_PATH = "/api/v1/models"
RUNNING_PATH = "/api/ps"
CHAT_PATH = "/v1/chat/completions"

QUANTIZATION = "Q4_K_M"
LARGEST_CONTEXT = 131072
DEFAULT_WINDOW = 4096

CHAT_MODEL = "a-chat-model:3b"
CHAT_DIGEST = "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b"
DECISION_DIGEST = "c1242e4a83f0e1cb58f0f191a65bbc5d3306fae274d152b8229ec574999d465d"


def lookup(value: object) -> ReportedFact:
    return ReportedFact(value, FactSource.LOOKUP)


class _ListingHandler(lms_fixture._Handler):
    """The handler of the fake LM Studio, listing what the real server lists about a model."""

    def do_GET(self) -> None:
        self.server.requests.append(("GET", self.path, {}))
        if self.path != LISTING_PATH:
            self._respond(404, {"error": {"message": "no such path"}})
            return
        if self.server.fail_listing_after_chat and self.server.chats:
            self._respond(500, {"error": {"message": "scripted refusal"}})
            return
        self._respond(
            200,
            {
                "models": [
                    {
                        "key": key,
                        "quantization": {"name": QUANTIZATION, "bits_per_weight": 4},
                        "max_context_length": LARGEST_CONTEXT,
                        "loaded_instances": [
                            {
                                "id": instance,
                                "config": {"context_length": self.server.windows.get(instance, DEFAULT_WINDOW)},
                            }
                            for instance, model in self.server.loaded.items()
                            if model == key
                        ],
                    }
                    for key in self.server.installed
                    if key not in self.server.unlisted
                ]
            },
        )

    def do_POST(self) -> None:
        if self.path == CHAT_PATH:
            self.server.chats += 1
            if self.server.fail_chat is not None:
                self.server.requests.append(("POST", self.path, self._body()))
                self._respond(self.server.fail_chat, {"error": {"message": "scripted refusal"}})
                return
        super().do_POST()

    def _load(self, body: dict[str, object]) -> None:
        window = body.get("context_length")
        if isinstance(window, int):
            self.server.windows[str(body.get("model"))] = window
        super()._load(body)


class ListingLmStudio(FakeLmStudio):
    """A fake LM Studio whose listing carries the facts of a model, and that can fail on demand."""

    def __init__(self) -> None:
        super().__init__()
        self.RequestHandlerClass = _ListingHandler
        self.windows: dict[str, int] = {}
        self.unlisted: set[str] = set()
        self.chats = 0
        self.fail_chat: int | None = None
        self.fail_listing_after_chat = False

    def listings(self) -> int:
        return self.paths.count(LISTING_PATH)


class _RunningHandler(ollama_fixture._Handler):
    """The handler of the fake Ollama, with the chat endpoint and a list of running models in full."""

    def do_GET(self) -> None:
        if self.path != RUNNING_PATH or self.server.fail_listing is not None:
            super().do_GET()
            return
        self.server.requests.append(("GET", self.path, {}, dict(self.headers)))
        self._respond(200, {"models": [self.server.running_entry(name) for name in sorted(self.server.loaded)]})

    def do_POST(self) -> None:
        if self.path != CHAT_PATH:
            super().do_POST()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = cast(dict[str, object], json.loads(self.rfile.read(length).decode("utf-8")))
        self.server.requests.append(("POST", self.path, body, dict(self.headers)))
        if self.server.refusal is not None:
            self._respond(*self.server.refusal)
            return
        served = self.server.resolve(str(body["model"]))
        if not self.server.chat_leaves_nothing_running:
            self.server.loaded.add(served)
        self._respond(200, {**completion("an answer", model=served), "system_fingerprint": "fp_ollama"})


class RunningOllama(FakeOllama):
    """A fake Ollama that answers chat calls and lists the build of every running model."""

    def __init__(self) -> None:
        super().__init__()
        self.RequestHandlerClass = _RunningHandler
        self.digests: dict[str, str] = {CHAT_MODEL: CHAT_DIGEST, DECISION_MODEL: DECISION_DIGEST}
        self.bare_entries: set[str] = set()
        self.chat_leaves_nothing_running = False

    @staticmethod
    def resolve(model: str) -> str:
        return model if ":" in model else f"{model}:latest"

    def running_entry(self, name: str) -> dict[str, object]:
        if name in self.bare_entries:
            return {"name": name, "model": name}
        return {
            "name": name,
            "model": name,
            "digest": self.digests.get(name, "0" * 64),
            "details": {"family": "a-family", "parameter_size": "1.5B", "quantization_level": QUANTIZATION},
            "context_length": 32768,
            "runner": "llamacpp",
        }

    def listings(self) -> int:
        return [path for _, path, _, _ in self.requests].count(RUNNING_PATH)


def _serve(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture(autouse=True)
def lookup_guard() -> Iterator[None]:
    """What was looked up and what a run holds are module state; no test leaves either to the next."""

    def reset() -> None:
        lmstudio.reset_residency()
        lmstudio.reset_model_facts()
        ollama_systemone.reset_residency()
        ollama_facts.reset_model_facts()

    reset()
    yield
    reset()


@pytest.fixture
def lms() -> Iterator[ListingLmStudio]:
    yield from _serve(ListingLmStudio())


@pytest.fixture
def ollama() -> Iterator[RunningOllama]:
    yield from _serve(RunningOllama())


def lms_adapter(server: ListingLmStudio, name: str = "local", **options: object) -> LmStudioProvider:
    return LmStudioProvider(lms_fixture.settings_for(server, name=name, **options))


def lms_call(**options: object) -> ProviderCall:
    return ProviderCall(prompt="Classify it.", model=INSTALLED_MODEL, options=MappingProxyType(dict(options)))


def ollama_adapter(server: RunningOllama, **options: object) -> OllamaProvider:
    return OllamaProvider(
        ProviderSettings(
            name="local",
            adapter=OLLAMA_ADAPTER_NAME,
            base_url=server.base_url,
            model=CHAT_MODEL,
            options=MappingProxyType(dict(options)),
        )
    )


def chat_call(model: str = CHAT_MODEL, **options: object) -> ProviderCall:
    return ProviderCall(prompt="Summarize it.", model=model, options=MappingProxyType(dict(options)))


def decision_adapter(server: RunningOllama, **options: object) -> OllamaSystemOneProvider:
    return OllamaSystemOneProvider(ollama_fixture.settings_for(server.base_url, **options))


def decision_call(**options: object) -> ProviderCall:
    options.setdefault("questions", {"is_trip": NOUL})
    return ProviderCall(prompt="Please pay trip 12345.", model=DECISION_MODEL, options=MappingProxyType(dict(options)))


class TestLmStudioLooksTheModelUp:
    def test_an_answered_call_reports_the_quantization_and_the_two_context_lengths(self, lms: ListingLmStudio) -> None:
        adapter = lms_adapter(lms, **{LOAD_CONFIG_OPTION: {"context_length": 8192}})

        reply = adapter.complete(lms_call())

        assert not reply.failed, reply.message
        assert reply.report is not None
        assert reply.report.model == {
            "quantization": lookup(QUANTIZATION),
            "context_length": lookup(8192),
            "context_length_max": lookup(LARGEST_CONTEXT),
        }

    def test_the_facts_of_the_parent_are_reported_beside_them(self, lms: ListingLmStudio) -> None:
        reply = lms_adapter(lms).complete(lms_call(temperature=0))

        assert reply.report is not None
        assert reply.report.request["options"].value == {"temperature": 0}
        assert "duration_total_s" in reply.report.metrics

    def test_the_server_has_no_digest_and_none_is_reported(self, lms: ListingLmStudio) -> None:
        reply = lms_adapter(lms).complete(lms_call())

        assert reply.report is not None
        assert "digest" not in reply.report.model

    def test_the_listing_is_asked_once_per_model(self, lms: ListingLmStudio) -> None:
        adapter = lms_adapter(lms)
        adapter.complete(lms_call())
        after_first = lms.listings()

        second = adapter.complete(lms_call())

        # The residency check reads the listing before every call; the lookup adds none to it.
        assert lms.listings() == after_first + 1
        assert second.report is not None
        assert second.report.model["context_length"] == lookup(DEFAULT_WINDOW)

    def test_a_load_the_adapter_performs_drops_what_was_looked_up(self, lms: ListingLmStudio) -> None:
        small = lms_adapter(lms, name="small", **{LOAD_CONFIG_OPTION: {"context_length": 4096}})
        large = lms_adapter(lms, name="large", **{LOAD_CONFIG_OPTION: {"context_length": 16384}})

        first = small.complete(lms_call())
        second = large.complete(lms_call())

        assert first.report is not None and second.report is not None
        assert first.report.model["context_length"] == lookup(4096)
        assert second.report.model["context_length"] == lookup(16384)

    def test_a_model_the_server_already_held_is_reported_with_the_window_it_carries(self, lms: ListingLmStudio) -> None:
        lms.load_from_elsewhere(INSTALLED_MODEL)
        lms.windows[INSTALLED_MODEL] = 2048

        reply = lms_adapter(lms, **{LOAD_CONFIG_OPTION: {"context_length": 8192}}).complete(lms_call())

        assert reply.report is not None
        assert reply.report.model["context_length"] == lookup(2048)

    def test_several_instances_of_the_model_leave_the_loaded_context_absent(self, lms: ListingLmStudio) -> None:
        lms.load_from_elsewhere(INSTALLED_MODEL, "first")
        lms.load_from_elsewhere(INSTALLED_MODEL, "second")

        reply = lms_adapter(lms).complete(lms_call())

        assert reply.report is not None
        assert set(reply.report.model) == {"quantization", "context_length_max"}

    def test_a_lookup_that_fails_never_fails_the_call(self, lms: ListingLmStudio) -> None:
        lms.fail_listing_after_chat = True

        reply = lms_adapter(lms).complete(lms_call())

        assert not reply.failed, reply.message
        assert reply.text == "an answer"
        assert reply.report is not None
        assert reply.report.model == {}

    def test_a_failed_lookup_is_not_remembered(self, lms: ListingLmStudio) -> None:
        adapter = lms_adapter(lms)
        lms.fail_listing_after_chat = True
        adapter.complete(lms_call())
        lms.fail_listing_after_chat = False

        reply = adapter.complete(lms_call())

        assert reply.report is not None
        assert reply.report.model["quantization"] == lookup(QUANTIZATION)

    def test_a_model_the_listing_does_not_carry_reports_nothing_of_it(self, lms: ListingLmStudio) -> None:
        lms.load_from_elsewhere(INSTALLED_MODEL)
        adapter = lms_adapter(lms)
        adapter.complete(lms_call())
        lmstudio.reset_model_facts()
        lms.unlisted.add(INSTALLED_MODEL)

        # The residency check now finds no instance and loads; the model stays out of the listing.
        reply = adapter.complete(lms_call())

        assert reply.report is not None
        assert reply.report.model == {}

    def test_a_failed_call_is_followed_by_no_lookup(self, lms: ListingLmStudio) -> None:
        lms.fail_chat = 500
        adapter = lms_adapter(lms)

        reply = adapter.complete(lms_call())

        assert reply.error_class is ProviderErrorClass.TRANSIENT
        assert lms.paths[-1] == CHAT_PATH
        assert reply.report is not None
        assert reply.report.model == {}

    def test_a_release_after_the_call_keeps_the_facts_of_the_instance_that_answered(self, lms: ListingLmStudio) -> None:
        adapter = lms_adapter(lms, **{LOAD_CONFIG_OPTION: {"context_length": 8192}})

        reply = adapter.complete(lms_call(**{RELEASE_OPTION: True}))

        assert lms.loaded == {}
        assert reply.report is not None
        assert reply.report.model["context_length"] == lookup(8192)

    def test_it_reports_only_what_it_declares(self, lms: ListingLmStudio) -> None:
        adapter = lms_adapter(lms)

        reply = adapter.complete(lms_call(temperature=0))

        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []

    def test_its_declaration_extends_the_one_it_inherits(self) -> None:
        inherited = OpenAICompatibleProvider.REPORTED_FACTS

        assert LmStudioProvider.REPORTED_FACTS[: len(inherited)] == inherited
        assert [
            (fact.group.value, fact.name, fact.source) for fact in LmStudioProvider.REPORTED_FACTS[len(inherited) :]
        ] == [
            ("model", "quantization", FactSource.LOOKUP),
            ("model", "context_length", FactSource.LOOKUP),
            ("model", "context_length_max", FactSource.LOOKUP),
        ]


class TestTheOllamaAdapter:
    def test_it_is_registered_by_the_adapter_package_as_a_subclass_of_the_protocol_adapter(self) -> None:
        registered = get_registered_provider(OLLAMA_ADAPTER_NAME)

        assert registered is OllamaProvider
        assert issubclass(registered, OpenAICompatibleProvider)

    def test_its_help_declares_the_looked_up_facts_beside_the_inherited_ones(self) -> None:
        payload = build_component_payload("providers", OLLAMA_ADAPTER_NAME)

        facts = cast(dict[str, list[dict[str, object]]], cast(dict, payload["component"])["reported_facts"])
        assert [(fact["name"], fact["source"]) for fact in facts["model"]] == [
            ("system_fingerprint", "reply"),
            ("digest", "lookup"),
            ("quantization", "lookup"),
            ("context_length", "lookup"),
        ]
        assert [fact["name"] for fact in facts["request"]] == ["options"]

    def test_the_native_interface_is_derived_from_the_protocol_root(self, ollama: RunningOllama) -> None:
        assert ollama_adapter(ollama).api_base_url == ollama.base_url[: -len("/v1")] + "/api"

    def test_a_declared_native_interface_wins_over_the_derived_one(self, ollama: RunningOllama) -> None:
        adapter = ollama_adapter(ollama, api_base_url="http://elsewhere:1/api/")

        assert adapter.api_base_url == "http://elsewhere:1/api"

    def test_the_call_goes_through_the_protocol_endpoint(self, ollama: RunningOllama) -> None:
        reply = ollama_adapter(ollama).complete(chat_call(temperature=0))

        assert not reply.failed, reply.message
        assert reply.text == "an answer"
        chat = [body for _, path, body, _ in ollama.requests if path == CHAT_PATH]
        assert chat[0]["temperature"] == 0
        assert "api_base_url" not in chat[0]

    def test_an_answered_call_reports_the_build_of_the_model_from_the_running_list(self, ollama: RunningOllama) -> None:
        reply = ollama_adapter(ollama).complete(chat_call())

        assert reply.report is not None
        assert reply.report.model == {
            "system_fingerprint": ReportedFact("fp_ollama", FactSource.REPLY),
            "digest": lookup(CHAT_DIGEST),
            "quantization": lookup(QUANTIZATION),
            "context_length": lookup(32768),
        }

    def test_the_lookup_follows_the_call(self, ollama: RunningOllama) -> None:
        ollama_adapter(ollama).complete(chat_call())

        assert [path for _, path, _, _ in ollama.requests] == [CHAT_PATH, RUNNING_PATH]

    def test_the_running_list_is_asked_once_per_model_and_process(self, ollama: RunningOllama) -> None:
        adapter = ollama_adapter(ollama)
        adapter.complete(chat_call())

        second = adapter.complete(chat_call())

        assert ollama.listings() == 1
        assert second.report is not None
        assert second.report.model["digest"] == lookup(CHAT_DIGEST)

    def test_another_process_asks_again_and_sees_a_replaced_build(self, ollama: RunningOllama) -> None:
        adapter = ollama_adapter(ollama)
        adapter.complete(chat_call())
        ollama.digests[CHAT_MODEL] = "f" * 64
        # What a process looked up dies with it; a resumed session starts with nothing remembered.
        ollama_facts.reset_model_facts()

        reply = adapter.complete(chat_call())

        assert ollama.listings() == 2
        assert reply.report is not None
        assert reply.report.model["digest"] == lookup("f" * 64)

    def test_a_name_without_a_tag_matches_what_the_server_lists(self, ollama: RunningOllama) -> None:
        ollama.digests["untagged:latest"] = "a" * 64

        reply = ollama_adapter(ollama).complete(chat_call(model="untagged"))

        assert reply.report is not None
        assert reply.report.model["digest"] == lookup("a" * 64)

    def test_a_lookup_that_fails_never_fails_the_call(self, ollama: RunningOllama) -> None:
        ollama.fail_listing = 500

        reply = ollama_adapter(ollama).complete(chat_call())

        assert not reply.failed, reply.message
        assert reply.report is not None
        assert set(reply.report.model) == {"system_fingerprint"}

    def test_a_failed_lookup_is_asked_again_at_the_next_call(self, ollama: RunningOllama) -> None:
        adapter = ollama_adapter(ollama)
        ollama.fail_listing = 500
        adapter.complete(chat_call())
        ollama.fail_listing = None

        reply = adapter.complete(chat_call())

        assert reply.report is not None
        assert reply.report.model["digest"] == lookup(CHAT_DIGEST)

    def test_a_model_the_running_list_does_not_carry_reports_no_build(self, ollama: RunningOllama) -> None:
        ollama.chat_leaves_nothing_running = True

        reply = ollama_adapter(ollama).complete(chat_call())

        assert reply.report is not None
        assert set(reply.report.model) == {"system_fingerprint"}

    def test_a_member_the_entry_does_not_carry_is_a_fact_that_is_absent(self, ollama: RunningOllama) -> None:
        ollama.bare_entries.add(CHAT_MODEL)

        reply = ollama_adapter(ollama).complete(chat_call())

        assert reply.report is not None
        assert set(reply.report.model) == {"system_fingerprint"}

    def test_a_failed_call_is_followed_by_no_lookup(self, ollama: RunningOllama) -> None:
        ollama.refusal = (500, {"error": "boom"})

        reply = ollama_adapter(ollama).complete(chat_call())

        assert reply.failed
        assert ollama.listings() == 0
        assert reply.report is not None
        assert reply.report.model == {}

    def test_it_reports_only_what_it_declares(self, ollama: RunningOllama) -> None:
        adapter = ollama_adapter(ollama)

        reply = adapter.complete(chat_call(temperature=0))

        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []


class TestWhatOllamaSystemOneReports:
    def test_the_options_reported_leave_out_the_state_and_the_questions(self, ollama: RunningOllama) -> None:
        reply = decision_adapter(ollama).complete(decision_call(keep_alive="5m", num_thread=2))

        assert reply.report is not None
        assert reply.report.request["options"] == ReportedFact(
            {"num_thread": 2, "keep_alive": "5m"}, FactSource.ADAPTER
        )

    def test_a_keep_alive_of_the_provider_block_is_an_option_that_was_sent(self, ollama: RunningOllama) -> None:
        reply = decision_adapter(ollama, keep_alive="10m").complete(decision_call())

        assert reply.report is not None
        assert reply.report.request["options"].value == {"keep_alive": "10m"}

    def test_the_time_the_call_took_is_measured_by_the_adapter(self, ollama: RunningOllama) -> None:
        ollama.delay = 0.2

        reply = decision_adapter(ollama).complete(decision_call())

        assert reply.report is not None
        duration = reply.report.metrics["duration_total_s"]
        assert duration.source is FactSource.ADAPTER
        assert 0.2 <= cast(float, duration.value) < 5

    def test_an_answered_call_reports_the_build_of_the_model_from_the_running_list(self, ollama: RunningOllama) -> None:
        reply = decision_adapter(ollama).complete(decision_call())

        assert reply.report is not None
        assert reply.report.model == {
            "digest": lookup(DECISION_DIGEST),
            "quantization": lookup(QUANTIZATION),
            "context_length": lookup(32768),
        }

    def test_the_running_list_is_not_asked_again_for_a_model_already_looked_up(self, ollama: RunningOllama) -> None:
        decision_adapter(ollama).complete(decision_call())
        listings = ollama.listings()

        reply = decision_adapter(ollama).complete(decision_call())

        # The ownership check of the first call asked the list once, the lookup once; the second
        # call knows the model as the run's and has its facts.
        assert ollama.listings() == listings
        assert reply.report is not None
        assert reply.report.model["digest"] == lookup(DECISION_DIGEST)

    def test_a_refused_call_reports_what_was_sent_and_no_model(self, ollama: RunningOllama) -> None:
        ollama.refusal = (400, {"error": "scripted refusal"})

        reply = decision_adapter(ollama).complete(decision_call(keep_alive=0))

        assert reply.failed
        assert reply.report is not None
        assert reply.report.model == {}
        assert reply.report.request["options"].value == {"keep_alive": 0}
        assert set(reply.report.metrics) == {"duration_total_s"}

    def test_a_call_that_was_never_sent_reports_nothing(self, ollama: RunningOllama) -> None:
        reply = decision_adapter(ollama).complete(
            ProviderCall(prompt="state", model=DECISION_MODEL, options=MappingProxyType({}))
        )

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert reply.report is None

    def test_a_lookup_that_fails_never_fails_the_call(self, ollama: RunningOllama) -> None:
        ollama.fail_listing = 500

        reply = decision_adapter(ollama).complete(decision_call())

        assert not reply.failed, reply.message
        assert reply.report is not None
        assert reply.report.model == {}

    def test_the_report_holds_neither_the_state_nor_a_question(self, ollama: RunningOllama) -> None:
        reply = decision_adapter(ollama).complete(decision_call())

        assert reply.report is not None
        published = str(reply.report.to_dict())
        assert "Please pay trip 12345." not in published
        assert cast(str, NOUL["instructions"]) not in published

    def test_it_reports_only_what_it_declares(self, ollama: RunningOllama) -> None:
        adapter = decision_adapter(ollama)

        reply = adapter.complete(decision_call(keep_alive="5m"))

        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []
