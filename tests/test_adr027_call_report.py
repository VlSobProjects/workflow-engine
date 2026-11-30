"""What a provider reports about a call: the report, its declaration and where it goes. See ADR 027.

The part measured here needs no model server: the contract and its reserved names, the declaration
on the help surface, the report scripted on the `fake` adapter and read back from a record and from
the call-facts parameter, and the report of `openai_compatible` against a scripted loopback server.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from types import MappingProxyType
from typing import cast

import pytest

from tests.test_adr014_adapter_package import ScriptedServer, closed_port_url, completion, settings_for
from tests.test_adr014_llm_action import _llm, _seat, _state
from tests.test_adr014_llm_e2e import FACTS_FLOW, SUMMARIZE_FLOW, build_workspace, llm_records, parameters_of, run
from tests.test_adr014_lmstudio_adapter import INSTALLED_MODEL, FakeLmStudio
from tests.test_adr014_lmstudio_adapter import settings_for as lmstudio_settings_for
from tests.test_adr014_ollama_systemone_adapter import MODEL as DECISION_MODEL
from tests.test_adr014_ollama_systemone_adapter import NOUL, FakeOllama
from tests.test_adr014_ollama_systemone_adapter import settings_for as ollama_settings_for
from tests.test_adr021_record_writing import run_json_cli, session_id_of
from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.help_contract.builder import build_component_payload, find_help_component
from workflow_engine.help_contract.renderers import TextComponentRenderer
from workflow_engine.providers.base_provider import (
    RESERVED_FACTS,
    UNIT_SECONDS,
    AnswerConstraint,
    BaseProvider,
    CallReport,
    ConstraintLevel,
    FactDeclaration,
    FactGroup,
    FactSource,
    ProviderCall,
    ProviderErrorClass,
    ProviderReply,
    ProviderSettings,
    ReportedFact,
    misdeclared_facts,
    reserved_fact,
    undeclared_facts,
)
from workflow_engine.providers.fake_provider import FakeProvider
from workflow_engine.registry.provider_registry import register_provider
from workflow_engine_providers import lmstudio, ollama_systemone
from workflow_engine_providers.lmstudio import LmStudioProvider
from workflow_engine_providers.ollama_systemone import OllamaSystemOneProvider
from workflow_engine_providers.openai_compatible import OpenAICompatibleProvider

FACTS = "call"
EMPTY_REPORT = {"model": {}, "request": {}, "metrics": {}}
SCRIPTED_REPORT = {
    "model": {
        "digest": {"value": "sha256:0f1e", "source": "lookup"},
        "context_length": {"value": 8192, "source": "lookup"},
    },
    "request": {"options": {"value": {"temperature": 0}, "source": "adapter"}},
    "metrics": {"duration_total_s": {"value": 1.25, "source": "reply"}},
}
REPORT_WITHOUT_MODEL = {**SCRIPTED_REPORT, "model": {}}
SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}


def a_call(constraint: AnswerConstraint | None = None, **options: object) -> ProviderCall:
    return ProviderCall(
        prompt="Summarize it.", model="asked-model", options=MappingProxyType(dict(options)), constraint=constraint
    )


def _serve(server):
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


def fake(**options: object) -> FakeProvider:
    return FakeProvider(
        ProviderSettings(name="local", adapter="fake", model="small-1", options=MappingProxyType(options))
    )


class TestTheReportOfAReply:
    def test_a_reply_carries_no_report_unless_the_adapter_gives_one(self) -> None:
        assert ProviderReply.answer("text").report is None
        assert ProviderReply.failure(ProviderErrorClass.TIMEOUT, "no answer").report is None

    def test_the_three_groups_are_always_in_the_published_form(self) -> None:
        assert CallReport().to_dict() == EMPTY_REPORT

    def test_a_fact_is_published_as_its_value_and_its_source(self) -> None:
        report = CallReport(model={"digest": ReportedFact("sha256:0f1e", FactSource.LOOKUP)})

        assert report.to_dict()["model"] == {"digest": {"value": "sha256:0f1e", "source": "lookup"}}

    def test_merging_adds_the_facts_of_another_report_and_the_other_wins(self) -> None:
        first = CallReport(
            model={"digest": ReportedFact("a", FactSource.LOOKUP)},
            metrics={"duration_total_s": ReportedFact(1.0, FactSource.ADAPTER)},
        )
        second = CallReport(metrics={"duration_total_s": ReportedFact(2.0, FactSource.REPLY)})

        merged = first.merged(second)

        assert merged.model["digest"].value == "a"
        assert merged.metrics["duration_total_s"] == ReportedFact(2.0, FactSource.REPLY)

    def test_a_call_that_was_not_answered_keeps_everything_but_the_model(self) -> None:
        report = CallReport(
            model={"digest": ReportedFact("a", FactSource.LOOKUP)},
            request={"options": ReportedFact({}, FactSource.ADAPTER)},
            metrics={"duration_total_s": ReportedFact(1.0, FactSource.ADAPTER)},
        )

        kept = report.without_model()

        assert kept.model == {}
        assert kept.request == report.request
        assert kept.metrics == report.metrics


class TestTheReservedNames:
    def test_the_list_is_the_one_the_decision_names(self) -> None:
        assert [(fact.group.value, fact.name) for fact in RESERVED_FACTS] == [
            ("model", "digest"),
            ("model", "quantization"),
            ("model", "context_length"),
            ("model", "context_length_max"),
            ("request", "options"),
            ("metrics", "duration_total_s"),
            ("metrics", "duration_load_s"),
            ("metrics", "duration_prompt_s"),
            ("metrics", "duration_generation_s"),
            ("metrics", "time_to_first_token_s"),
        ]

    def test_every_metric_is_in_seconds(self) -> None:
        assert {fact.unit for fact in RESERVED_FACTS if fact.group is FactGroup.METRICS} == {UNIT_SECONDS}

    def test_an_adapter_declares_a_reserved_fact_with_its_meaning_and_unit(self) -> None:
        reserved = reserved_fact(FactGroup.METRICS, "duration_total_s")

        declaration = reserved.declared(FactSource.ADAPTER)

        assert declaration == FactDeclaration(
            FactGroup.METRICS, "duration_total_s", reserved.description, FactSource.ADAPTER, UNIT_SECONDS
        )

    def test_a_name_outside_the_list_is_not_reserved(self) -> None:
        with pytest.raises(WorkflowConfigurationError, match="not a reserved fact name"):
            reserved_fact(FactGroup.MODEL, "family")

    def test_a_reserved_name_in_another_unit_is_a_wrong_declaration(self) -> None:
        declarations = (FactDeclaration(FactGroup.METRICS, "duration_total_s", "ms", FactSource.REPLY, "ms"),)

        assert misdeclared_facts(declarations) == [
            "'metrics.duration_total_s' is a reserved name with the unit 's', declared with 'ms'"
        ]

    def test_a_fact_declared_twice_is_a_wrong_declaration(self) -> None:
        declaration = FactDeclaration(FactGroup.MODEL, "family", "The family.", FactSource.LOOKUP)

        assert misdeclared_facts((declaration, declaration)) == ["'model.family' is declared twice"]

    def test_an_adapter_s_own_name_takes_any_unit(self) -> None:
        assert misdeclared_facts((FactDeclaration(FactGroup.METRICS, "queue_ms", "Q.", FactSource.REPLY, "ms"),)) == []

    def test_registration_refuses_an_adapter_that_declares_a_reserved_name_wrongly(self, provider_seat_guard) -> None:
        with pytest.raises(WorkflowConfigurationError, match="declares the facts it reports wrongly"):

            @register_provider(description="", provider_type="wrong_unit")
            class WrongUnit(BaseProvider):
                REPORTED_FACTS = (FactDeclaration(FactGroup.MODEL, "context_length", "C.", FactSource.LOOKUP, "kb"),)

                def complete(self, call: ProviderCall) -> ProviderReply:
                    return ProviderReply.answer("")


class TestTheCheckOfADeclaration:
    DECLARED = (
        reserved_fact(FactGroup.MODEL, "digest").declared(FactSource.LOOKUP),
        reserved_fact(FactGroup.METRICS, "duration_total_s").declared(None),
    )

    def test_a_reply_without_a_report_has_nothing_undeclared(self) -> None:
        assert undeclared_facts(self.DECLARED, None) == []

    def test_a_declared_fact_from_its_declared_source_passes(self) -> None:
        report = CallReport(model={"digest": ReportedFact("a", FactSource.LOOKUP)})

        assert undeclared_facts(self.DECLARED, report) == []

    def test_a_fact_that_is_not_declared_is_named(self) -> None:
        report = CallReport(model={"family": ReportedFact("q", FactSource.LOOKUP)})

        assert undeclared_facts(self.DECLARED, report) == ["'model.family' is reported and not declared"]

    def test_a_name_declared_in_another_group_is_not_declared(self) -> None:
        report = CallReport(metrics={"digest": ReportedFact("a", FactSource.LOOKUP)})

        assert undeclared_facts(self.DECLARED, report) == ["'metrics.digest' is reported and not declared"]

    def test_a_fact_from_another_source_than_declared_is_named(self) -> None:
        report = CallReport(model={"digest": ReportedFact("a", FactSource.REPLY)})

        assert undeclared_facts(self.DECLARED, report) == [
            "'model.digest' is reported from 'reply' and declared from 'lookup'"
        ]

    def test_a_declaration_that_leaves_the_source_to_the_call_takes_any(self) -> None:
        report = CallReport(metrics={"duration_total_s": ReportedFact(1.0, FactSource.REPLY)})

        assert undeclared_facts(self.DECLARED, report) == []


class TestTheDeclarationOnTheHelpSurface:
    def test_the_payload_lists_the_facts_of_an_adapter_by_group(self) -> None:
        payload = build_component_payload("providers", "openai_compatible")

        facts = cast(dict[str, list[dict[str, object]]], cast(dict, payload["component"])["reported_facts"])
        assert list(facts) == ["model", "request", "metrics"]
        assert [fact["name"] for fact in facts["model"]] == ["system_fingerprint"]
        assert [fact["name"] for fact in facts["request"]] == ["options"]
        assert [fact["name"] for fact in facts["metrics"]] == ["duration_total_s", "service_tier"]

    def test_a_fact_is_published_with_its_meaning_unit_source_and_reservation(self) -> None:
        payload = build_component_payload("providers", "openai_compatible")

        facts = cast(dict[str, list[dict[str, object]]], cast(dict, payload["component"])["reported_facts"])
        assert facts["metrics"][0] == {
            "name": "duration_total_s",
            "description": "The time the whole call took.",
            "unit": "s",
            "source": "adapter",
            "reserved": True,
        }
        assert facts["metrics"][1]["reserved"] is False
        assert facts["metrics"][1]["unit"] is None

    def test_an_adapter_that_reports_nothing_publishes_three_empty_groups(self) -> None:
        payload = build_component_payload("providers", "ollama_systemone")

        assert cast(dict, payload["component"])["reported_facts"] == {"model": [], "request": [], "metrics": []}

    def test_the_fake_adapter_declares_every_reserved_name_with_the_source_left_to_the_script(self) -> None:
        payload = build_component_payload("providers", "fake")

        facts = cast(dict[str, list[dict[str, object]]], cast(dict, payload["component"])["reported_facts"])
        published = [(group, fact["name"]) for group, entries in facts.items() for fact in entries]
        assert published == [(fact.group.value, fact.name) for fact in RESERVED_FACTS]
        assert {fact["source"] for entries in facts.values() for fact in entries} == {None}

    def test_a_subclass_inherits_the_declaration_of_its_parent(self) -> None:
        assert LmStudioProvider.REPORTED_FACTS == OpenAICompatibleProvider.REPORTED_FACTS

    def test_the_text_form_names_each_fact_with_its_source_and_unit(self) -> None:
        text = TextComponentRenderer(find_help_component("providers", "openai_compatible")).render()

        assert "Facts reported about a call:" in text
        assert (
            "- metrics.duration_total_s (source: adapter, in s, reserved name): The time the whole call took." in text
        )
        assert "- model.system_fingerprint (source: reply):" in text

    def test_the_text_form_says_so_where_an_adapter_reports_nothing(self) -> None:
        text = TextComponentRenderer(find_help_component("providers", "ollama_systemone")).render()

        assert "Facts reported about a call: (none)" in text

    def test_the_text_form_of_the_fake_adapter_says_the_source_is_stated_per_call(self) -> None:
        text = TextComponentRenderer(find_help_component("providers", "fake")).render()

        assert "- model.digest (source: stated per call, reserved name):" in text


class TestTheFakeAdapterReportsWhatItsScriptGives:
    def test_nothing_scripted_reports_nothing(self) -> None:
        assert fake(replies=["text"]).complete(a_call()).report is None

    def test_a_scripted_entry_carries_its_report(self) -> None:
        reply = fake(replies=[{"text": "ok", "report": SCRIPTED_REPORT}]).complete(a_call())

        assert reply.text == "ok"
        assert reply.report is not None
        assert reply.report.to_dict() == SCRIPTED_REPORT

    def test_a_scripted_failure_carries_its_report(self) -> None:
        reply = fake(replies=[{"error": "timeout", "report": SCRIPTED_REPORT}]).complete(a_call())

        assert reply.failed
        assert reply.report is not None
        assert reply.report.to_dict() == SCRIPTED_REPORT

    def test_the_call_option_wins_over_the_scripted_entry(self) -> None:
        option = {"metrics": {"duration_total_s": {"value": 9.0, "source": "adapter"}}}

        reply = fake(replies=[{"text": "ok", "report": SCRIPTED_REPORT}]).complete(a_call(report=option))

        assert reply.report is not None
        assert reply.report.to_dict() == {**EMPTY_REPORT, **option}

    def test_a_group_left_out_of_the_script_is_empty(self) -> None:
        reply = fake().complete(a_call(report={"model": {"digest": {"value": "a", "source": "reply"}}}))

        assert reply.report is not None
        assert reply.report.request == {}
        assert reply.report.metrics == {}

    def test_what_a_script_within_the_reserved_names_reports_is_declared(self) -> None:
        reply = fake().complete(a_call(report=SCRIPTED_REPORT))

        assert undeclared_facts(FakeProvider.REPORTED_FACTS, reply.report) == []

    @pytest.mark.parametrize(
        "report",
        [
            "digest",
            {"timings": {}},
            {"model": "digest"},
            {"model": {"digest": "sha256:0f1e"}},
            {"model": {"digest": {"value": "sha256:0f1e"}}},
            {"model": {"digest": {"value": "sha256:0f1e", "source": "guess"}}},
        ],
    )
    def test_a_report_in_another_form_is_a_wrong_script(self, report: object) -> None:
        with pytest.raises(WorkflowConfigurationError, match="The fake provider was scripted"):
            fake().complete(a_call(report=report))


class TestTheReportInTheFactsOfACall:
    def test_the_details_of_a_call_carry_no_report_where_the_adapter_gave_none(self, tmp_path, provider_seat_guard):
        _seat(replies=["a short summary"])

        output = _llm().execute(_state(tmp_path), None)

        assert "report" not in output.details

    def test_the_details_of_an_answered_call_carry_the_report_as_it_came(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"text": "a short summary", "report": SCRIPTED_REPORT}])

        output = _llm().execute(_state(tmp_path), None)

        assert output.details["report"] == SCRIPTED_REPORT

    def test_a_failed_call_reports_no_model_that_answered(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"error": "timeout", "report": SCRIPTED_REPORT}])

        output = _llm(save_call_as=FACTS).execute(_state(tmp_path), None)

        assert output.error_code == "timeout"
        assert output.details["report"] == REPORT_WITHOUT_MODEL
        assert output.get_param(FACTS)["report"] == REPORT_WITHOUT_MODEL

    def test_a_reply_the_declaration_refuses_is_an_answered_call_and_keeps_its_model(
        self, tmp_path, provider_seat_guard
    ):
        _seat(replies=[{"text": "not json", "report": SCRIPTED_REPORT}])

        output = _llm(format="json", answer=[{"name": "summary"}]).execute(_state(tmp_path), None)

        assert output.error_code == "llm_answer_invalid"
        assert output.details["report"] == SCRIPTED_REPORT

    def test_the_parameter_carries_the_three_groups_where_nothing_was_reported(self, tmp_path, provider_seat_guard):
        _seat(replies=["a short summary"])

        facts = _llm(save_call_as=FACTS).execute(_state(tmp_path), None).get_param(FACTS)

        assert facts["report"] == EMPTY_REPORT

    def test_the_parameter_carries_the_report_of_an_answered_call(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"text": "a short summary", "report": SCRIPTED_REPORT}])

        facts = _llm(save_call_as=FACTS).execute(_state(tmp_path), None).get_param(FACTS)

        assert facts["report"] == SCRIPTED_REPORT

    def test_the_token_counts_stay_where_they_were(self, tmp_path, provider_seat_guard):
        _seat(replies=[{"text": "a short summary", "report": SCRIPTED_REPORT}])

        facts = _llm(save_call_as=FACTS).execute(_state(tmp_path), None).get_param(FACTS)

        assert facts["usage"] == {"prompt_tokens": None, "completion_tokens": None}
        assert "usage" not in facts["report"]["metrics"]


class TestTheReportIsReadFromARun:
    def test_show_records_publishes_the_report_of_every_call(self, tmp_path, capsys, provider_seat_guard):
        workspace = build_workspace(
            tmp_path,
            FACTS_FLOW,
            [
                {"error": "transient", "report": SCRIPTED_REPORT},
                {"text": '{"category": "a"}', "report": SCRIPTED_REPORT},
            ],
        )
        _, response = run(workspace, capsys)

        code, published = run_json_cli(
            [
                "show-records",
                "--session-id",
                session_id_of(response),
                "--node",
                "CLASSIFY",
                "--config",
                workspace["config"],
            ],
            capsys,
        )

        assert code == 0
        records = cast(list[dict], cast(dict, published["data"])["records"])
        assert [record["details"]["report"] for record in records] == [REPORT_WITHOUT_MODEL, SCRIPTED_REPORT]

    def test_the_record_of_a_call_that_reported_nothing_has_no_report(self, tmp_path, capsys, provider_seat_guard):
        workspace = build_workspace(tmp_path, SUMMARIZE_FLOW, ["three folders, 42 files"])

        _, response = run(workspace, capsys, "subject=the archive")

        assert "report" not in cast(dict, llm_records(workspace, session_id_of(response))[0]["details"])

    def test_the_next_node_reads_the_report_through_the_parameter(self, tmp_path, capsys, provider_seat_guard):
        workspace = build_workspace(tmp_path, FACTS_FLOW, [{"text": '{"category": "a"}', "report": SCRIPTED_REPORT}])

        code, response = run(workspace, capsys)

        assert code == 0, response
        assert cast(dict, parameters_of(workspace, response)[FACTS])["report"] == SCRIPTED_REPORT


class TestWhatOpenAICompatibleReports:
    def adapter(self, server: ScriptedServer, **overrides: object) -> OpenAICompatibleProvider:
        return OpenAICompatibleProvider(settings_for(server.base_url, **overrides))

    def test_the_options_reported_are_the_fields_that_were_sent(self, server: ScriptedServer) -> None:
        adapter = self.adapter(server, options={"body_fields": {"reasoning": False, "temperature": 1}})

        reply = adapter.complete(a_call(temperature=0, max_tokens=64))

        assert reply.report is not None
        options = reply.report.request["options"]
        assert options == ReportedFact({"reasoning": False, "temperature": 0, "max_tokens": 64}, FactSource.ADAPTER)
        sent = {key: value for key, value in server.last.body.items() if key not in ("model", "messages")}
        assert options.value == sent

    def test_the_options_the_adapter_consumes_itself_are_not_reported(self, server: ScriptedServer) -> None:
        reply = self.adapter(server).complete(a_call(timeout=5, system="Answer briefly.", temperature=0))

        assert reply.report is not None
        assert reply.report.request["options"].value == {"temperature": 0}

    def test_a_call_with_no_options_reports_an_empty_mapping(self, server: ScriptedServer) -> None:
        reply = self.adapter(server).complete(a_call())

        assert reply.report is not None
        assert reply.report.request["options"].value == {}

    def test_the_derived_structured_output_is_not_an_option(self, server: ScriptedServer) -> None:
        constraint = AnswerConstraint(ConstraintLevel.SCHEMA, schema=SCHEMA)

        reply = self.adapter(server).complete(a_call(constraint, temperature=0))

        assert "response_format" in server.last.body
        assert reply.report is not None
        assert reply.report.request["options"].value == {"temperature": 0}

    def test_a_structured_output_the_author_set_is_an_option(self, server: ScriptedServer) -> None:
        author_format = {"type": "json_schema", "json_schema": {"name": "mine", "schema": {"type": "object"}}}

        reply = self.adapter(server).complete(
            a_call(AnswerConstraint(ConstraintLevel.JSON), response_format=author_format)
        )

        assert reply.report is not None
        assert reply.report.request["options"].value == {"response_format": author_format}

    def test_the_time_the_call_took_is_measured_by_the_adapter_in_seconds(self, server: ScriptedServer) -> None:
        server.answers(delay=0.2)

        reply = self.adapter(server).complete(a_call())

        assert reply.report is not None
        duration = reply.report.metrics["duration_total_s"]
        assert duration.source is FactSource.ADAPTER
        assert isinstance(duration.value, float)
        assert 0.2 <= duration.value < 5

    def test_what_the_reply_states_is_reported_from_the_reply(self, server: ScriptedServer) -> None:
        server.answers(body={**completion("ok"), "system_fingerprint": "fp_44709d6fcb", "service_tier": "default"})

        reply = self.adapter(server).complete(a_call())

        assert reply.report is not None
        assert reply.report.model == {"system_fingerprint": ReportedFact("fp_44709d6fcb", FactSource.REPLY)}
        assert reply.report.metrics["service_tier"] == ReportedFact("default", FactSource.REPLY)

    def test_what_the_reply_does_not_state_is_absent(self, server: ScriptedServer) -> None:
        server.answers(body={**completion("ok"), "system_fingerprint": None, "service_tier": ""})

        reply = self.adapter(server).complete(a_call())

        assert reply.report is not None
        assert reply.report.model == {}
        assert set(reply.report.metrics) == {"duration_total_s"}

    def test_a_refused_call_reports_what_was_sent_and_the_time_it_took(self, server: ScriptedServer) -> None:
        server.answers(status=500, body={"error": "boom"})

        reply = self.adapter(server).complete(a_call(temperature=0))

        assert reply.failed
        assert reply.report is not None
        assert reply.report.model == {}
        assert reply.report.request["options"].value == {"temperature": 0}
        assert set(reply.report.metrics) == {"duration_total_s"}

    def test_a_server_that_cannot_be_reached_still_leaves_the_report(self) -> None:
        adapter = OpenAICompatibleProvider(settings_for(closed_port_url()))

        reply = adapter.complete(a_call(temperature=0))

        assert reply.failed
        assert reply.report is not None
        assert reply.report.request["options"].value == {"temperature": 0}

    def test_the_reported_options_share_nothing_with_the_call(self, server: ScriptedServer) -> None:
        stop = ["END"]

        reply = self.adapter(server).complete(a_call(stop=stop))

        assert reply.report is not None
        reported = cast(dict, reply.report.request["options"].value)
        assert reported["stop"] == ["END"]
        assert reported["stop"] is not stop

    def test_the_report_holds_neither_the_prompt_nor_the_reply(self, server: ScriptedServer) -> None:
        server.answers(body=completion("the secret answer"))

        reply = self.adapter(server).complete(a_call(system="the secret system text"))

        assert reply.report is not None
        published = str(reply.report.to_dict())
        assert "Summarize it." not in published
        assert "the secret answer" not in published
        assert "the secret system text" not in published


class TestTheShippedAdaptersReportOnlyWhatTheyDeclare:
    def test_openai_compatible_on_an_answered_call(self, server: ScriptedServer) -> None:
        server.answers(body={**completion("ok"), "system_fingerprint": "fp_1", "service_tier": "default"})
        adapter = OpenAICompatibleProvider(settings_for(server.base_url))

        reply = adapter.complete(a_call(temperature=0))

        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []

    def test_openai_compatible_on_a_failed_call(self, server: ScriptedServer) -> None:
        server.answers(status=429, body={"error": "slow down"})
        adapter = OpenAICompatibleProvider(settings_for(server.base_url))

        reply = adapter.complete(a_call())

        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []

    def test_lmstudio_reports_what_its_parent_reports(self, lms: FakeLmStudio) -> None:
        adapter = LmStudioProvider(lmstudio_settings_for(lms))

        reply = adapter.complete(
            ProviderCall(prompt="Summarize it.", model=INSTALLED_MODEL, options=MappingProxyType({"temperature": 0}))
        )

        assert not reply.failed, reply.message
        assert reply.report is not None
        assert reply.report.request["options"].value == {"temperature": 0}
        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []

    def test_ollama_systemone_reports_nothing_yet(self, ollama: FakeOllama) -> None:
        adapter = OllamaSystemOneProvider(ollama_settings_for(ollama.base_url))

        reply = adapter.complete(
            ProviderCall(prompt="state", model=DECISION_MODEL, options=MappingProxyType({"questions": {"q": NOUL}}))
        )

        assert not reply.failed, reply.message
        assert undeclared_facts(adapter.REPORTED_FACTS, reply.report) == []
