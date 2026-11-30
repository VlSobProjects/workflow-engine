"""The `claude_cli` adapter: one headless turn of a command-line agent, with no tools. See ADR 028.

No test starts the command or needs a subscription. The adapter starts a process, so it is tested
against a process: a scripted one, put in the command's place through the `command` option of the
provider block, that writes down what it was started with and prints what the test scripted. The
documents it prints are in the shape the command was observed to print in session
`2026-11-30-architecture-2`.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest

from tests.test_adr014_llm_e2e import build_workspace, llm_records, parameters_of, run
from tests.test_adr021_record_writing import session_id_of
from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.help_contract.builder import build_component_payload
from workflow_engine.providers.base_provider import (
    AnswerConstraint,
    ConstraintLevel,
    FactSource,
    ProviderCall,
    ProviderErrorClass,
    ProviderSettings,
    ReportedFact,
    undeclared_facts,
)
from workflow_engine.registry.provider_registry import get_registered_provider
from workflow_engine_providers import claude_cli
from workflow_engine_providers.claude_cli import (
    ADAPTER_NAME,
    DEFAULT_SYSTEM_PROMPT,
    DEFAULT_TIMEOUT_SECONDS,
    ONE_TURN_ARGUMENTS,
    ClaudeCliProvider,
    classify_failure,
)

SCRIPTED_COMMAND = Path(__file__).parent / "fixtures" / "scripted_command.py"
MODEL = "a-model-alias"
ANSWERED_MODEL = "a-full-model-name"
VERSION = "9.9.9 (A Command)"


def answered(result: str = "an answer", **members: object) -> dict[str, object]:
    """The document of an answered call, in the shape the command was observed to print."""
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "api_error_status": None,
        "result": result,
        "num_turns": 1,
        "stop_reason": "end_turn",
        "duration_ms": 2142,
        "duration_api_ms": 1413,
        "ttft_ms": 2108,
        "total_cost_usd": 0.003144,
        "session_id": "a-session",
        "usage": {
            "input_tokens": 2,
            "cache_creation_input_tokens": 755,
            "cache_read_input_tokens": 100,
            "output_tokens": 12,
            "service_tier": "standard",
        },
        "modelUsage": {ANSWERED_MODEL: {"inputTokens": 2, "outputTokens": 12, "contextWindow": 1000000}},
        "permission_denials": [],
        **members,
    }


def failed(message: str, status: int | None = None, **members: object) -> dict[str, object]:
    """The document of a failed call: the command keeps the subtype of a success and sets the flag."""
    return answered(
        message, is_error=True, api_error_status=status, modelUsage={}, stop_reason="stop_sequence", **members
    )


class Scripted:
    """One scripted command: what it will do, and what it was started with."""

    def __init__(self, directory: Path) -> None:
        self.file = directory / "script.json"
        self.script(answered())

    def script(self, stdout: object = None, **behaviour: object) -> None:
        self.file.write_text(json.dumps({"stdout": stdout, "version": VERSION, **behaviour}), encoding="utf-8")

    @property
    def command(self) -> list[str]:
        return [sys.executable, str(SCRIPTED_COMMAND), str(self.file)]

    @property
    def calls(self) -> list[dict[str, object]]:
        calls_file = self.file.with_suffix(".calls.json")
        return json.loads(calls_file.read_text(encoding="utf-8")) if calls_file.exists() else []

    @property
    def last(self) -> dict[str, object]:
        assert self.calls, "the adapter started no command"
        return self.calls[-1]

    def adapter(self, api_key_env: str | None = None, **options: object) -> ClaudeCliProvider:
        return ClaudeCliProvider(
            ProviderSettings(
                name="subscription",
                adapter=ADAPTER_NAME,
                model=MODEL,
                api_key_env=api_key_env,
                options=MappingProxyType({"command": self.command, **options}),
            )
        )


@pytest.fixture(autouse=True)
def version_guard() -> Iterator[None]:
    """The version a command stated is module state; no test leaves it to the next."""
    claude_cli.reset_command_versions()
    yield
    claude_cli.reset_command_versions()


@pytest.fixture
def command(tmp_path: Path) -> Scripted:
    return Scripted(tmp_path)


def a_call(prompt: str = "Summarize it.", model: str = MODEL, **options: object) -> ProviderCall:
    return ProviderCall(prompt=prompt, model=model, options=MappingProxyType(dict(options)))


def arguments_of(command: Scripted) -> list[str]:
    return cast(list[str], command.last["arguments"])


def value_after(arguments: list[str], flag: str) -> str:
    return arguments[arguments.index(flag) + 1]


class TestItIsAnAdapterOfThePackage:
    def test_it_is_registered_under_its_name(self) -> None:
        assert get_registered_provider(ADAPTER_NAME) is ClaudeCliProvider

    def test_it_translates_no_constraint_level(self) -> None:
        assert not ClaudeCliProvider.CONSTRAINT_LEVELS

    def test_its_help_names_the_options_it_reads_and_no_other(self) -> None:
        payload = build_component_payload("providers", ADAPTER_NAME)

        component = cast(dict[str, object], payload["component"])
        assert set(cast(dict, component["parameters"])) == {"system", "effort", "timeout"}
        assert component["constraint_levels"] == []
        assert "command" in cast(list[str], component["configuration_keys"])

    def test_its_help_declares_the_facts_it_reports(self) -> None:
        payload = build_component_payload("providers", ADAPTER_NAME)

        facts = cast(dict[str, list[dict[str, object]]], cast(dict, payload["component"])["reported_facts"])
        assert [(fact["name"], fact["source"]) for fact in facts["request"]] == [
            ("options", "adapter"),
            ("credential", "adapter"),
            ("command_version", "lookup"),
        ]
        metrics = {fact["name"]: fact for fact in facts["metrics"]}
        assert metrics["duration_total_s"]["source"] == "reply"
        assert metrics["time_to_first_token_s"]["reserved"] is True
        assert metrics["cost_usd"]["unit"] == "USD"


class TestTheCommandItStarts:
    def test_a_command_that_is_not_found_is_a_configuration_error(self) -> None:
        settings = ProviderSettings(
            name="subscription",
            adapter=ADAPTER_NAME,
            model=MODEL,
            options=MappingProxyType({"command": "no-such-command-anywhere"}),
        )

        with pytest.raises(WorkflowConfigurationError, match="was not found"):
            ClaudeCliProvider(settings)

    @pytest.mark.parametrize("declared", ["", [], [""], 7, ["claude", 3]])
    def test_a_command_that_is_not_a_command_line_is_refused(self, declared: object) -> None:
        settings = ProviderSettings(
            name="subscription", adapter=ADAPTER_NAME, model=MODEL, options=MappingProxyType({"command": declared})
        )

        with pytest.raises(WorkflowConfigurationError, match="command"):
            ClaudeCliProvider(settings)

    def test_the_fixed_arguments_are_sent_whole_and_in_order(self, command: Scripted) -> None:
        command.adapter().complete(a_call())

        assert arguments_of(command)[: len(ONE_TURN_ARGUMENTS)] == list(ONE_TURN_ARGUMENTS)

    def test_the_fixed_arguments_take_the_tools_and_the_customizations_away(self) -> None:
        arguments = list(ONE_TURN_ARGUMENTS)

        assert value_after(arguments, "--tools") == ""
        assert value_after(arguments, "--disallowedTools") == "mcp__*"
        assert value_after(arguments, "--output-format") == "json"
        assert value_after(arguments, "--permission-prompts") == "none"
        for flag in ("--print", "--strict-mcp-config", "--safe-mode", "--disable-slash-commands"):
            assert flag in arguments
        assert "--no-session-persistence" in arguments
        assert "--json-schema" not in arguments

    def test_the_model_of_the_call_is_passed_as_it_is(self, command: Scripted) -> None:
        command.adapter().complete(a_call(model="another-alias"))

        assert value_after(arguments_of(command), "--model") == "another-alias"

    def test_the_effort_is_passed_when_the_node_or_the_block_names_one(self, command: Scripted) -> None:
        command.adapter(effort="low").complete(a_call())
        from_block = value_after(arguments_of(command), "--effort")
        command.adapter(effort="low").complete(a_call(effort="high"))

        assert from_block == "low"
        assert value_after(arguments_of(command), "--effort") == "high"

    def test_no_effort_is_passed_when_none_is_named(self, command: Scripted) -> None:
        command.adapter().complete(a_call())

        assert "--effort" not in arguments_of(command)

    def test_an_option_the_adapter_does_not_read_never_becomes_an_argument(self, command: Scripted) -> None:
        command.adapter().complete(
            a_call(temperature=0, tools="Bash", allowedTools="Bash", **{"add-dir": "/", "max_tokens": 9})
        )

        arguments = arguments_of(command)
        assert value_after(arguments, "--tools") == ""
        assert "Bash" not in arguments
        assert "--add-dir" not in arguments
        assert not any("temperature" in argument or "max_tokens" in argument for argument in arguments)

    def test_the_constraint_of_a_call_is_not_sent_and_reported_as_not_applied(self, command: Scripted) -> None:
        schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
        call = ProviderCall(
            prompt="Summarize it.",
            model=MODEL,
            options=MappingProxyType({}),
            constraint=AnswerConstraint(ConstraintLevel.SCHEMA, schema=schema),
        )

        reply = command.adapter().complete(call)

        assert "--json-schema" not in arguments_of(command)
        assert reply.constraint_applied.value == "none"

    @pytest.mark.parametrize("model", ["--tools", "a model", "x;rm", "-p", ""])
    def test_a_model_that_does_not_read_as_a_name_is_refused_before_the_command_starts(
        self, command: Scripted, model: str
    ) -> None:
        reply = command.adapter().complete(a_call(model=model))

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert command.calls == []

    def test_an_effort_that_does_not_read_as_a_name_is_refused(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call(effort="--dangerously-skip-permissions"))

        assert reply.error_class is ProviderErrorClass.INVALID_REQUEST
        assert command.calls == []


class TestWhatTheModelReceives:
    def test_the_prompt_goes_to_standard_input_and_not_to_the_arguments(self, command: Scripted) -> None:
        prompt = 'A prompt with "quotes", a %PATH% and\ntwo lines — and a ü.'

        command.adapter().complete(a_call(prompt=prompt))

        assert command.last["stdin"] == prompt
        assert not any("quotes" in argument for argument in arguments_of(command))

    def test_the_system_prompt_of_the_command_is_replaced_by_a_neutral_one(self, command: Scripted) -> None:
        command.adapter().complete(a_call())

        assert command.last["system_prompt"] == DEFAULT_SYSTEM_PROMPT

    def test_the_system_option_of_the_block_is_the_system_prompt_and_the_node_wins(self, command: Scripted) -> None:
        command.adapter(system="Answer as an editor.").complete(a_call())
        from_block = command.last["system_prompt"]
        command.adapter(system="Answer as an editor.").complete(a_call(system="Answer as a judge."))

        assert from_block == "Answer as an editor."
        assert command.last["system_prompt"] == "Answer as a judge."

    def test_the_system_prompt_is_never_an_argument(self, command: Scripted) -> None:
        command.adapter().complete(a_call(system="Answer as a judge."))

        assert not any("judge" in argument for argument in arguments_of(command))

    def test_the_command_runs_in_an_empty_directory_of_its_own(self, command: Scripted) -> None:
        command.adapter().complete(a_call())

        assert command.last["cwd_entries"] == []
        assert Path(cast(str, command.last["cwd"])) != Path.cwd()

    def test_nothing_of_the_call_is_left_on_disk(self, command: Scripted) -> None:
        command.adapter().complete(a_call())

        assert not Path(cast(str, command.last["cwd"])).exists()
        assert not Path(value_after(arguments_of(command), "--system-prompt-file")).exists()


class TestTheAuthority:
    def test_a_key_in_the_environment_is_not_given_to_the_command(self, command: Scripted, monkeypatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-of-the-operator")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "a-token-of-the-operator")

        reply = command.adapter().complete(a_call())

        assert command.last["environment"] == {}
        assert reply.report is not None
        assert reply.report.request["credential"] == ReportedFact("command_login", FactSource.ADAPTER)

    def test_a_credential_the_block_names_is_the_key_the_command_is_given(self, command: Scripted, monkeypatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-of-the-operator")
        monkeypatch.setenv("THE_NAMED_KEY", "the-key-that-was-asked-for")

        reply = command.adapter(api_key_env="THE_NAMED_KEY").complete(a_call())

        assert command.last["environment"] == {"ANTHROPIC_API_KEY": "the-key-that-was-asked-for"}
        assert reply.report is not None
        assert reply.report.request["credential"].value == "api_key"

    def test_a_named_credential_that_is_not_set_leaves_the_login(self, command: Scripted, monkeypatch) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-of-the-operator")
        monkeypatch.delenv("THE_NAMED_KEY", raising=False)

        reply = command.adapter(api_key_env="THE_NAMED_KEY").complete(a_call())

        assert command.last["environment"] == {}
        assert reply.report is not None
        assert reply.report.request["credential"].value == "command_login"

    def test_the_key_is_in_no_reply_and_no_report(self, command: Scripted, monkeypatch) -> None:
        monkeypatch.setenv("THE_NAMED_KEY", "the-key-that-was-asked-for")

        reply = command.adapter(api_key_env="THE_NAMED_KEY").complete(a_call())

        assert reply.report is not None
        assert "the-key-that-was-asked-for" not in str(reply.report.to_dict())
        assert "the-key-that-was-asked-for" not in repr(reply)


class TestTheReplyItReads:
    def test_the_result_of_the_document_is_the_reply(self, command: Scripted) -> None:
        command.script(answered("The capital of France is Paris."))

        reply = command.adapter().complete(a_call())

        assert not reply.failed, reply.message
        assert reply.text == "The capital of France is Paris."

    def test_the_one_model_the_document_names_is_the_model_that_answered(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call())

        assert reply.model == ANSWERED_MODEL

    @pytest.mark.parametrize("models", [{}, {"one": {}, "another": {}}, None])
    def test_no_model_or_several_leave_the_model_that_answered_unknown(self, command: Scripted, models: object) -> None:
        command.script(answered(modelUsage=models))

        reply = command.adapter().complete(a_call())

        assert not reply.failed, reply.message
        assert reply.model is None

    def test_the_prompt_tokens_count_what_was_written_to_and_read_from_the_cache(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call())

        assert reply.usage is not None
        assert reply.usage.prompt_tokens == 2 + 755 + 100
        assert reply.usage.completion_tokens == 12

    def test_a_document_with_no_counts_reports_no_usage(self, command: Scripted) -> None:
        command.script(answered(usage={"service_tier": "standard"}))

        assert command.adapter().complete(a_call()).usage is None

    def test_an_empty_result_is_an_answer(self, command: Scripted) -> None:
        command.script(answered(""))

        reply = command.adapter().complete(a_call())

        assert not reply.failed
        assert reply.text == ""


class TestTheReportOfACall:
    def test_the_timings_come_from_the_reply_in_seconds(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call())

        assert reply.report is not None
        metrics = reply.report.metrics
        assert metrics["duration_total_s"] == ReportedFact(2.142, FactSource.REPLY)
        assert metrics["duration_api_s"] == ReportedFact(1.413, FactSource.REPLY)
        assert metrics["time_to_first_token_s"] == ReportedFact(2.108, FactSource.REPLY)

    def test_the_cost_the_turns_and_the_cache_are_reported_as_the_document_states_them(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call())

        assert reply.report is not None
        metrics = {name: fact.value for name, fact in reply.report.metrics.items()}
        assert metrics["cost_usd"] == 0.003144
        assert metrics["num_turns"] == 1
        assert metrics["stop_reason"] == "end_turn"
        assert metrics["service_tier"] == "standard"
        assert metrics["cache_creation_input_tokens"] == 755
        assert metrics["cache_read_input_tokens"] == 100

    def test_the_largest_context_of_the_model_is_reported_from_the_reply(self, command: Scripted) -> None:
        reply = command.adapter().complete(a_call())

        assert reply.report is not None
        assert reply.report.model == {"context_length_max": ReportedFact(1000000, FactSource.REPLY)}

    def test_what_the_document_does_not_state_is_absent(self, command: Scripted) -> None:
        document = answered()
        for member in ("ttft_ms", "total_cost_usd", "duration_api_ms", "stop_reason"):
            del document[member]
        command.script(document)

        reply = command.adapter().complete(a_call())

        assert reply.report is not None
        assert set(reply.report.metrics) == {
            "duration_total_s",
            "num_turns",
            "service_tier",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        }

    def test_the_options_reported_are_the_effort_that_was_asked_for(self, command: Scripted) -> None:
        with_effort = command.adapter().complete(a_call(effort="low", temperature=0))
        without = command.adapter().complete(a_call(temperature=0))

        assert with_effort.report is not None and without.report is not None
        assert with_effort.report.request["options"] == ReportedFact({"effort": "low"}, FactSource.ADAPTER)
        assert without.report.request["options"].value == {}

    def test_the_version_of_the_command_is_looked_up_once_per_process(self, command: Scripted) -> None:
        adapter = command.adapter()
        first = adapter.complete(a_call())
        command.script(answered(), version="another version")

        second = adapter.complete(a_call())

        assert first.report is not None and second.report is not None
        assert first.report.request["command_version"] == ReportedFact(VERSION, FactSource.LOOKUP)
        assert second.report.request["command_version"].value == VERSION

    def test_a_version_the_command_does_not_state_is_absent_and_the_call_is_answered(self, command: Scripted) -> None:
        command.script(answered(), version=None)

        reply = command.adapter().complete(a_call())

        assert not reply.failed, reply.message
        assert reply.report is not None
        assert "command_version" not in reply.report.request

    def test_the_report_holds_neither_the_prompt_nor_the_reply_nor_the_system_prompt(self, command: Scripted) -> None:
        command.script(answered("the secret answer"))

        reply = command.adapter().complete(a_call(prompt="the secret prompt", system="the secret system text"))

        assert reply.report is not None
        published = str(reply.report.to_dict())
        for secret in ("the secret answer", "the secret prompt", "the secret system text"):
            assert secret not in published

    def test_it_reports_only_what_it_declares(self, command: Scripted) -> None:
        adapter = command.adapter()

        answered_reply = adapter.complete(a_call(effort="low"))
        command.script(failed("Invalid API key", 401), exit=1)
        failed_reply = adapter.complete(a_call())

        assert undeclared_facts(adapter.REPORTED_FACTS, answered_reply.report) == []
        assert undeclared_facts(adapter.REPORTED_FACTS, failed_reply.report) == []


class TestTheFailuresItClassifies:
    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            (429, ProviderErrorClass.RATE_LIMITED),
            (401, ProviderErrorClass.PERMANENT),
            (403, ProviderErrorClass.PERMANENT),
            (404, ProviderErrorClass.INVALID_REQUEST),
            (400, ProviderErrorClass.INVALID_REQUEST),
            (413, ProviderErrorClass.CONTEXT_OVERFLOW),
            (500, ProviderErrorClass.TRANSIENT),
            (529, ProviderErrorClass.TRANSIENT),
        ],
    )
    def test_a_status_the_document_names_is_classed_as_the_http_adapters_class_it(
        self, command: Scripted, status: int, expected: ProviderErrorClass
    ) -> None:
        command.script(failed("the server said no", status), exit=1)

        reply = command.adapter().complete(a_call())

        assert reply.error_class is expected
        assert f"status {status}" in cast(str, reply.message)
        assert "the server said no" in cast(str, reply.message)

    def test_a_bad_request_that_names_the_context_is_an_overflow(self, command: Scripted) -> None:
        command.script(failed("Prompt is too long: exceeds the maximum context length", 400), exit=1)

        assert command.adapter().complete(a_call()).error_class is ProviderErrorClass.CONTEXT_OVERFLOW

    @pytest.mark.parametrize(
        ("message", "expected"),
        [
            ("You've hit your session limit · resets 3am", ProviderErrorClass.RATE_LIMITED),
            ("You've hit your weekly limit", ProviderErrorClass.RATE_LIMITED),
            ("Claude usage limit reached", ProviderErrorClass.RATE_LIMITED),
            ("Prompt is too long", ProviderErrorClass.CONTEXT_OVERFLOW),
            ("Not logged in · Please run /login", ProviderErrorClass.PERMANENT),
            ("Something nobody has seen yet", ProviderErrorClass.PERMANENT),
        ],
    )
    def test_a_failure_with_no_status_is_read_from_its_message(
        self, command: Scripted, message: str, expected: ProviderErrorClass
    ) -> None:
        command.script(failed(message), exit=1)

        assert command.adapter().complete(a_call()).error_class is expected

    def test_an_unrecognized_failure_is_permanent_and_not_transient(self) -> None:
        assert classify_failure(None, "anything at all") is ProviderErrorClass.PERMANENT

    def test_the_flag_of_the_document_decides_and_not_its_subtype(self, command: Scripted) -> None:
        document = failed("Invalid API key · Fix external API key", 401)
        assert document["subtype"] == "success"
        command.script(document, exit=1)

        reply = command.adapter().complete(a_call())

        assert reply.failed
        assert reply.error_class is ProviderErrorClass.PERMANENT

    def test_a_non_zero_exit_with_an_unflagged_document_is_still_a_failure(self, command: Scripted) -> None:
        command.script(answered("half an answer"), exit=1)

        reply = command.adapter().complete(a_call())

        assert reply.error_class is ProviderErrorClass.PERMANENT

    def test_a_failure_with_no_message_falls_back_to_its_error_list(self, command: Scripted) -> None:
        command.script(failed("", errors=["the budget was reached"]), exit=1)

        reply = command.adapter().complete(a_call())

        assert reply.failed
        assert "the budget was reached" in cast(str, reply.message)

    def test_more_than_one_turn_is_a_failure_of_the_call(self, command: Scripted) -> None:
        command.script(answered(num_turns=3))

        reply = command.adapter().complete(a_call())

        assert reply.error_class is ProviderErrorClass.PERMANENT
        assert "3 turns" in cast(str, reply.message)

    @pytest.mark.parametrize("stdout", ["not json at all", "[1, 2]", '{"type": "something else"}', None])
    def test_output_that_is_not_the_result_document_is_permanent(self, command: Scripted, stdout: object) -> None:
        command.script(stdout, stderr="error: unknown option '--safe-mode'", exit=1)

        reply = command.adapter().complete(a_call())

        assert reply.error_class is ProviderErrorClass.PERMANENT
        assert "code 1" in cast(str, reply.message)

    def test_what_the_command_wrote_to_standard_error_is_in_the_message_when_it_printed_nothing(
        self, command: Scripted
    ) -> None:
        command.script(None, stderr="error: unknown option '--safe-mode'", exit=2)

        reply = command.adapter().complete(a_call())

        assert "unknown option" in cast(str, reply.message)

    def test_a_document_with_no_text_is_permanent(self, command: Scripted) -> None:
        command.script(answered(result=None))

        assert command.adapter().complete(a_call()).error_class is ProviderErrorClass.PERMANENT

    def test_a_command_that_does_not_end_in_time_is_stopped_and_is_a_timeout(self, command: Scripted) -> None:
        command.script(answered(), sleep=20)

        reply = command.adapter().complete(a_call(timeout=1))

        assert reply.error_class is ProviderErrorClass.TIMEOUT
        assert "1 seconds" in cast(str, reply.message)

    def test_a_failed_call_reports_what_was_sent_and_what_the_document_states(self, command: Scripted) -> None:
        command.script(failed("Invalid API key", 401), exit=1)

        reply = command.adapter().complete(a_call(effort="low"))

        assert reply.report is not None
        assert reply.report.request["options"].value == {"effort": "low"}
        assert reply.report.request["credential"].value == "command_login"
        assert "duration_total_s" in reply.report.metrics
        assert "command_version" not in reply.report.request

    def test_no_failure_leaves_the_adapter_as_an_exception(self, command: Scripted) -> None:
        for stdout, behaviour in (
            ("garbage", {"exit": 3}),
            (failed("no", 500), {"exit": 1}),
            (answered(num_turns=2), {}),
            (None, {}),
        ):
            command.script(stdout, **behaviour)

            assert command.adapter().complete(a_call()).failed


class TestItsConfiguration:
    def test_the_timeout_falls_back_from_the_call_to_the_block_to_the_default(self, command: Scripted) -> None:
        from_block = command.adapter(timeout=30)
        from_default = command.adapter()

        assert from_block._timeout(MappingProxyType({"timeout": 5})) == 5.0
        assert from_block._timeout(MappingProxyType({})) == 30.0
        assert from_default._timeout(MappingProxyType({})) == DEFAULT_TIMEOUT_SECONDS

    def test_the_block_needs_no_endpoint(self, command: Scripted) -> None:
        assert command.adapter().settings.base_url is None


SUMMARIZE_FLOW = {
    "schema_version": "1",
    "flow_id": "claude-cli-summarize",
    "start_node_id": "SUMMARIZE",
    "nodes": [
        {
            "id": "SUMMARIZE",
            "action_type": "llm",
            "action_parameters": {
                "provider": "local",
                "prompt": "Summarize the inventory of ${param.subject}.",
                "answer": [{"name": "summary"}, {"name": "files", "type": "int"}],
                "format": "json",
                "record": True,
                "save_call_as": "call",
            },
            "transitions": [
                {"next": "DONE", "guard": {"no_error": True}},
                {"errors": ["rate_limited"], "fail": "limit_reached"},
            ],
        },
        {
            "id": "DONE",
            "action_type": "stop",
            "action_parameters": {"function_name": "echo_value", "function_parameters": {"value": "finished"}},
        },
    ],
    "inputs": [{"name": "subject"}],
}


def workspace_for(tmp_path: Path, command: Scripted) -> dict[str, str]:
    """A workspace whose provider `local` is the adapter over the scripted command."""
    workspace = build_workspace(tmp_path, SUMMARIZE_FLOW, [])
    config_file = Path(workspace["config"])
    config = json.loads(config_file.read_text(encoding="utf-8"))
    config["external_modules"] = ["workflow_engine_providers"]
    config["providers"] = {"local": {"adapter": ADAPTER_NAME, "model": MODEL, "options": {"command": command.command}}}
    config_file.write_text(json.dumps(config), encoding="utf-8")
    return workspace


class TestAModelStepInARun:
    def test_a_json_reply_is_bound_from_the_text_with_no_constraint_applied(
        self, tmp_path, capsys, provider_seat_guard, command: Scripted
    ) -> None:
        command.script(answered('Here it is:\n```json\n{"summary": "three folders", "files": 42}\n```'))
        workspace = workspace_for(tmp_path, command)

        code, response = run(workspace, capsys, "subject=the archive")

        assert code == 0, response
        parameters = parameters_of(workspace, response)
        assert parameters["summary"] == "three folders"
        assert parameters["files"] == 42
        details = cast(dict, llm_records(workspace, session_id_of(response))[0]["details"])
        assert details["constraint_requested"] == "schema"
        assert details["constraint_applied"] == "none"
        assert details["model_requested"] == MODEL
        assert details["model_answered"] == ANSWERED_MODEL
        assert details["usage"] == {"prompt_tokens": 857, "completion_tokens": 12}
        assert details["report"]["metrics"]["cost_usd"] == {"value": 0.003144, "source": "reply"}
        assert details["report"]["request"]["command_version"] == {"value": VERSION, "source": "lookup"}

    def test_the_prompt_reaches_the_command_with_its_references_resolved(
        self, tmp_path, capsys, provider_seat_guard, command: Scripted
    ) -> None:
        command.script(answered('{"summary": "s", "files": 1}'))
        workspace = workspace_for(tmp_path, command)

        run(workspace, capsys, "subject=the archive")

        assert command.last["stdin"] == "Summarize the inventory of the archive."

    def test_a_limit_of_the_subscription_is_a_class_the_graph_routes(
        self, tmp_path, capsys, provider_seat_guard, command: Scripted
    ) -> None:
        command.script(failed("You've hit your session limit · resets 3am"), exit=1)
        workspace = workspace_for(tmp_path, command)

        code, response = run(workspace, capsys, "subject=the archive")

        assert code == 3, response
        record = llm_records(workspace, session_id_of(response))[0]
        assert cast(dict, record["details"])["error_class"] == "rate_limited"
        assert len(command.calls) == 1
