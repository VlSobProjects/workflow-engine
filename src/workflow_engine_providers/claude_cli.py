"""The `claude_cli` adapter: one headless turn of the `claude` command, with no tools. See ADR 028.

A model reached through a subscription has no key and no HTTP endpoint the engine may call; it
answers through a command-line coding agent. Started as it comes, that command is an agent: it has
tools, reads the instruction files of the directory it runs in, loads the operator's plugins and
servers and takes as many turns as it decides. A node holding that would hold a loop the engine does
not see, so this adapter starts the command for exactly one turn and takes everything else away. The
argument list is fixed here and nothing in a node or a provider block reaches it as an argument of
its own: there is no configuration that switches a tool on.

It is a sibling of the HTTP adapters, sharing only the rule that turns a status into an error class.
What is different is the transport - a process, its exit code and its standard streams in place of a
request - and the authority, which is the login of the operator who installed the command and is
nowhere in the engine's configuration.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.providers.base_provider import (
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
    ProviderUsage,
    ReportedFact,
    reserved_fact,
)
from workflow_engine.registry.provider_registry import (
    ProviderOperatorMetadata,
    ProviderOptionDoc,
    register_provider,
)
from workflow_engine_providers.openai_compatible import classify_status, text_of, with_report

ADAPTER_NAME = "claude_cli"

DEFAULT_COMMAND = "claude"
DEFAULT_TIMEOUT_SECONDS = 300.0
VERSION_TIMEOUT_SECONDS = 10.0
DEFAULT_SYSTEM_PROMPT = "Answer the request you are given. Reply with the answer only."
"""What replaces the command's own system prompt when a node names none. The command's default is
the instructions of a coding agent, which no subtask declared. See ADR 028 §3."""

COMMAND_OPTION = "command"
TIMEOUT_OPTION = "timeout"
SYSTEM_OPTION = "system"
EFFORT_OPTION = "effort"

ONE_TURN_ARGUMENTS: tuple[str, ...] = (
    "--print",
    "--output-format",
    "json",
    "--tools",
    "",
    "--disallowedTools",
    "mcp__*",
    "--strict-mcp-config",
    "--safe-mode",
    "--disable-slash-commands",
    "--no-session-persistence",
    "--permission-prompts",
    "none",
)
"""The arguments that make the command one model call. See ADR 028 §2.

Print mode and one JSON document; no built-in tool and no tool of a server; no server but the ones
named here, which is none; the operator's customizations off, which keeps the login; no command or
skill; no session written; nobody to answer a permission prompt. The list is fixed on purpose: it is
the whole of the boundary, and a release of the command that changes a flag is answered here.
"""

KEY_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
"""The environment variables the command would use in place of its login, and bill. See ADR 028 §4."""
KEY_VARIABLE = "ANTHROPIC_API_KEY"

CREDENTIAL_LOGIN = "command_login"
CREDENTIAL_KEY = "api_key"

_ARGUMENT_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/\[\]-]*")
"""What a model name or an effort level may look like. They are the only values of a node that become
arguments of the command, so they are held to a name: nothing that reads as another flag."""

_LIMIT_MARKERS = ("usage limit", "session limit", "weekly limit", "rate limit", "hit your limit", "limit reached")
"""Substrings by which a failure with no status is read as a limit of the subscription.

Unmeasured: the wording of an exhausted limit was not observed when this was written. A marker that
is missed costs the run a routable `rate_limited`, not a wrong answer: the call fails as `permanent`.
"""
_OVERFLOW_MARKERS = ("prompt is too long", "context limit", "context length", "context window")

RESULT_TYPE = "result"

OPTIONS_FACT = "options"
CREDENTIAL_FACT = "credential"
COMMAND_VERSION_FACT = "command_version"
DURATION_TOTAL_FACT = "duration_total_s"
DURATION_API_FACT = "duration_api_s"
TIME_TO_FIRST_TOKEN_FACT = "time_to_first_token_s"
COST_FACT = "cost_usd"
NUM_TURNS_FACT = "num_turns"
STOP_REASON_FACT = "stop_reason"
SERVICE_TIER_FACT = "service_tier"
CACHE_CREATION_FACT = "cache_creation_input_tokens"
CACHE_READ_FACT = "cache_read_input_tokens"
CONTEXT_LENGTH_MAX_FACT = "context_length_max"

_VERSIONS: dict[tuple[str, ...], str] = {}
"""Per command line, the version the command stated. Asked once per process. See ADR 027 §4."""


def reset_command_versions() -> None:
    """Forget what the command stated about itself, so the next answered call asks again."""
    _VERSIONS.clear()


def _as_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _as_number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def classify_failure(status: int | None, message: str) -> ProviderErrorClass:
    """Map a failure the command reported onto the fixed classes. See ADR 028 §6.

    A status the command names is classed by the rule of the HTTP adapters, so one status never has
    two classes in this package. Without one, the message is read for the two failures a graph
    routes differently - a limit of the subscription and a prompt too long - and everything else is
    `permanent`: a retry against a subscription spends an attempt and the limit with it, so an
    unrecognized failure must not be retried by default.
    """
    if status is not None:
        return classify_status(status, message)
    lowered = message.lower()
    if any(marker in lowered for marker in _LIMIT_MARKERS):
        return ProviderErrorClass.RATE_LIMITED
    if any(marker in lowered for marker in _OVERFLOW_MARKERS):
        return ProviderErrorClass.CONTEXT_OVERFLOW
    return ProviderErrorClass.PERMANENT


@register_provider(
    description="Asks a model through the 'claude' command run headless for one turn with no tools.",
    provider_type=ADAPTER_NAME,
    notes=[
        "The command answers with the login of the operator who installed it, typically a subscription: "
        "the provider block names no endpoint and needs no credential.",
        "One turn and no tools, enforced: the command is started with a fixed argument list - print mode, "
        "no built-in tool, no tool of a server, no server, the operator's customizations off, no saved "
        "session, nobody to answer a permission prompt - and no option of a node or of the provider block "
        "becomes an argument of its own. A reply that names more than one turn fails the call as 'permanent'.",
        "The model receives the prompt on standard input and nothing else: the system prompt of the command "
        f"is always replaced, by '{SYSTEM_OPTION}' or by one neutral sentence, and the command runs in an "
        "empty directory created for the call.",
        "A key in the environment variable 'ANTHROPIC_API_KEY' or 'ANTHROPIC_AUTH_TOKEN' would be used in "
        "place of the login and billed, so both are removed from the environment of the command unless the "
        "provider block names a credential in 'api_key_env', which is then the key the command is given. "
        f"The report of a call states which answered, under 'request.{CREDENTIAL_FACT}'.",
        "No constraint of a 'format: json' node is applied: the command's own schema validation prompts the "
        "model again on a mismatch, which is several calls inside one node. The reply is read from the text.",
        "A failure is read from the document the command prints: the status it names is classed as the HTTP "
        "adapters class it; with no status, a message naming a limit of the subscription is 'rate_limited', "
        "one naming the length of the prompt is 'context_overflow', and anything else is 'permanent'.",
        "A limit of a subscription lasts hours. The adapter retries nothing: route 'rate_limited' to an 'ask' "
        "node, so the session pauses until the operator resumes it, and not back to the node with 'attempts'.",
        "A command that is not found is a configuration error of the provider, reported at the first call.",
    ],
    metadata=ProviderOperatorMetadata(
        description=(
            "Starts the 'claude' command once per call, writes the prompt to its standard input and reads the "
            "one JSON document it prints: the reply text, the token counts, and the cost and the timings the "
            "command states, which go into the report of the call. The model of the node, or of the provider "
            "block, is passed to the command as it is: an alias such as 'sonnet' or a full model name."
        ),
        call_options={
            SYSTEM_OPTION: ProviderOptionDoc(
                type="string",
                description=(
                    "The system prompt of the call, replacing the command's own. Declare it in the provider "
                    "block's 'options' to apply it to every call, or on the node to apply it to one."
                ),
            ),
            EFFORT_OPTION: ProviderOptionDoc(
                type="string",
                description="The effort level the command is asked for, as the command names its levels.",
            ),
            TIMEOUT_OPTION: ProviderOptionDoc(
                type="number",
                description=(
                    "Seconds to wait for the command before it is killed and the call fails as 'timeout'. "
                    f"Defaults to the provider block's '{TIMEOUT_OPTION}' option, then to "
                    f"{DEFAULT_TIMEOUT_SECONDS:g}."
                ),
            ),
        },
        configuration_keys=("adapter", "model", "api_key_env", "options", COMMAND_OPTION),
    ),
)
class ClaudeCliProvider(BaseProvider):
    """An adapter that starts the `claude` command for one model call and reads the document it prints."""

    CONSTRAINT_LEVELS: ClassVar[frozenset[ConstraintLevel]] = frozenset()

    REPORTED_FACTS: ClassVar[tuple[FactDeclaration, ...]] = (
        reserved_fact(FactGroup.MODEL, CONTEXT_LENGTH_MAX_FACT).declared(FactSource.REPLY),
        reserved_fact(FactGroup.REQUEST, OPTIONS_FACT).declared(FactSource.ADAPTER),
        FactDeclaration(
            FactGroup.REQUEST,
            CREDENTIAL_FACT,
            f"The authority the command answered with: '{CREDENTIAL_LOGIN}', the login of the operator who "
            f"installed it, or '{CREDENTIAL_KEY}', a key the provider block named. Never an account.",
            FactSource.ADAPTER,
        ),
        FactDeclaration(
            FactGroup.REQUEST,
            COMMAND_VERSION_FACT,
            "The version the command states about itself, asked once per process.",
            FactSource.LOOKUP,
        ),
        reserved_fact(FactGroup.METRICS, DURATION_TOTAL_FACT).declared(FactSource.REPLY),
        reserved_fact(FactGroup.METRICS, TIME_TO_FIRST_TOKEN_FACT).declared(FactSource.REPLY),
        FactDeclaration(
            FactGroup.METRICS, DURATION_API_FACT, "The time spent in the requests to the model.", FactSource.REPLY, "s"
        ),
        FactDeclaration(
            FactGroup.METRICS,
            COST_FACT,
            "The cost of the call as the command estimates it at list prices; under a subscription it is not billed.",
            FactSource.REPLY,
            "USD",
        ),
        FactDeclaration(
            FactGroup.METRICS, NUM_TURNS_FACT, "The number of turns the command took; one.", FactSource.REPLY
        ),
        FactDeclaration(
            FactGroup.METRICS, STOP_REASON_FACT, "Why the model stopped, as the command states it.", FactSource.REPLY
        ),
        FactDeclaration(
            FactGroup.METRICS, SERVICE_TIER_FACT, "The service tier that served the call.", FactSource.REPLY
        ),
        FactDeclaration(
            FactGroup.METRICS,
            CACHE_CREATION_FACT,
            "The prompt tokens written to the cache, counted in the prompt tokens of the call.",
            FactSource.REPLY,
            "tokens",
        ),
        FactDeclaration(
            FactGroup.METRICS,
            CACHE_READ_FACT,
            "The prompt tokens read from the cache, counted in the prompt tokens of the call.",
            FactSource.REPLY,
            "tokens",
        ),
    )

    def __init__(self, settings: ProviderSettings) -> None:
        super().__init__(settings)
        self.command = self._resolve_command()

    def _resolve_command(self) -> tuple[str, ...]:
        """The command line that starts the command, its program found on the path. See ADR 028 §9.

        A provider block may name another command line, which is how the tests put a scripted process
        in the command's place. A program that is not found is a configuration error: it is wrong
        before the run, and a transition must not be able to paper over it.
        """
        declared = self.settings.options.get(COMMAND_OPTION, DEFAULT_COMMAND)
        parts = [declared] if isinstance(declared, str) else declared
        if not isinstance(parts, list | tuple) or not parts or not all(isinstance(p, str) and p for p in parts):
            raise WorkflowConfigurationError(
                f"Provider '{self.settings.name}' declares '{COMMAND_OPTION}' as {declared!r}: it must be the "
                "name of the command, or a list of the command and its leading arguments."
            )
        program = shutil.which(parts[0])
        if program is None:
            raise WorkflowConfigurationError(
                f"Provider '{self.settings.name}' uses the '{ADAPTER_NAME}' adapter and the command "
                f"'{parts[0]}' was not found: install it, or name it in the provider block's "
                f"'{COMMAND_OPTION}' option."
            )
        return (program, *parts[1:])

    def _option(self, options: Mapping[str, object], key: str) -> object | None:
        """One option as the call asks for it, else as the provider block asks for it. See ADR 014 §3."""
        if key in options:
            return options[key]
        return self.settings.options.get(key)

    def _timeout(self, options: Mapping[str, object]) -> float:
        value = self._option(options, TIMEOUT_OPTION)
        if isinstance(value, bool) or not isinstance(value, int | float):
            return DEFAULT_TIMEOUT_SECONDS
        return float(value)

    def _system_prompt(self, options: Mapping[str, object]) -> str:
        system = self._option(options, SYSTEM_OPTION)
        return system if isinstance(system, str) and system else DEFAULT_SYSTEM_PROMPT

    def _environment(self) -> tuple[dict[str, str], str]:
        """The environment of the command and the authority it leaves the command with. See ADR 028 §4.

        The keys the command would prefer to its login are removed, so a key that happens to be in
        the operator's environment is never spent by a call the operator configured as a login. A
        credential the provider block names is the exception: it was asked for, and it is passed on.
        """
        environment = {key: value for key, value in os.environ.items() if key not in KEY_VARIABLES}
        credential = self.settings.credential()
        if credential is None:
            return environment, CREDENTIAL_LOGIN
        environment[KEY_VARIABLE] = credential
        return environment, CREDENTIAL_KEY

    def _arguments(self, call: ProviderCall, system_file: Path, effort: str | None) -> list[str]:
        arguments = [*self.command, *ONE_TURN_ARGUMENTS, "--system-prompt-file", str(system_file)]
        arguments += ["--model", call.model]
        if effort is not None:
            arguments += ["--effort", effort]
        return arguments

    def complete(self, call: ProviderCall) -> ProviderReply:
        """Start the command for one turn and return its reply or its classified failure.

        Nothing leaves this method as an exception: a command that cannot be started, one that does
        not end in time and one that prints something else than its document are all values the node
        routes on. See ADR 028 §6.
        """
        model = call.model
        effort = self._option(call.options, EFFORT_OPTION)
        for name, value in (("model", model), (EFFORT_OPTION, effort)):
            if value is not None and (not isinstance(value, str) or not _ARGUMENT_VALUE.fullmatch(value)):
                return ProviderReply.failure(
                    ProviderErrorClass.INVALID_REQUEST,
                    f"The '{ADAPTER_NAME}' adapter passes '{name}' to the command as an argument and refuses "
                    f"{value!r}: it must be a name of letters, digits and '._:/[]-'.",
                    model=model,
                )
        environment, credential = self._environment()
        sent = CallReport(
            request={
                OPTIONS_FACT: ReportedFact({EFFORT_OPTION: effort} if effort is not None else {}, FactSource.ADAPTER),
                CREDENTIAL_FACT: ReportedFact(credential, FactSource.ADAPTER),
            }
        )
        timeout = self._timeout(call.options)
        with tempfile.TemporaryDirectory(prefix="workflow-engine-claude-") as scratch:
            # The command runs in a directory of its own that holds nothing, so no file of a project
            # is in its reach; the system prompt sits beside that directory, not inside it.
            working_directory = Path(scratch) / "empty"
            working_directory.mkdir()
            system_file = Path(scratch) / "system.txt"
            system_file.write_text(self._system_prompt(call.options), encoding="utf-8")
            try:
                completed = subprocess.run(
                    self._arguments(call, system_file, effort if isinstance(effort, str) else None),
                    input=call.prompt.encode("utf-8"),
                    capture_output=True,
                    timeout=timeout,
                    cwd=working_directory,
                    env=environment,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return ProviderReply.failure(
                    ProviderErrorClass.TIMEOUT,
                    f"The command '{self.command[0]}' did not end within {timeout:g} seconds and was stopped.",
                    model=model,
                    report=sent,
                )
            except OSError as e:
                return ProviderReply.failure(
                    ProviderErrorClass.PERMANENT,
                    f"The command '{self.command[0]}' could not be started: {type(e).__name__}: {e}",
                    model=model,
                    report=sent,
                )
        reply = self._reply_from(completed, model, sent)
        if reply.failed:
            return reply
        return self._with_command_version(reply)

    def _reply_from(self, completed: subprocess.CompletedProcess[bytes], model: str, sent: CallReport) -> ProviderReply:
        """Read the document the command printed into a reply, or into a classified failure."""
        output = completed.stdout.decode("utf-8", errors="replace")
        try:
            document = json.loads(output)
        except json.JSONDecodeError:
            document = None
        if not isinstance(document, dict) or document.get("type") != RESULT_TYPE:
            said = output.strip() or completed.stderr.decode("utf-8", errors="replace").strip()
            return ProviderReply.failure(
                ProviderErrorClass.PERMANENT,
                f"The command '{self.command[0]}' ended with code {completed.returncode} and printed no result "
                f"document: {text_of(said) or 'nothing'}",
                model=model,
                report=sent,
            )
        report = sent.merged(self._facts_of(document))
        usage = self._usage_from(document.get("usage"))
        result = document.get("result")
        if document.get("is_error") or completed.returncode != 0:
            errors = document.get("errors")
            message = result if isinstance(result, str) and result else text_of(errors or "no message")
            status = _as_int(document.get("api_error_status"))
            named = f" (status {status})" if status is not None else ""
            return ProviderReply.failure(
                classify_failure(status, message),
                f"The command '{self.command[0]}' reported a failure{named}: {text_of(message)}",
                model=model,
                usage=usage,
                report=report,
            )
        turns = _as_int(document.get("num_turns"))
        if turns is not None and turns != 1:
            # Asked for one turn and checked for one: more than one is a loop inside the node.
            return ProviderReply.failure(
                ProviderErrorClass.PERMANENT,
                f"The command '{self.command[0]}' took {turns} turns where the adapter allows one.",
                model=model,
                usage=usage,
                report=report,
            )
        if not isinstance(result, str):
            return ProviderReply.failure(
                ProviderErrorClass.PERMANENT,
                f"The command '{self.command[0]}' printed a result document with no text: {text_of(document)}",
                model=model,
                usage=usage,
                report=report,
            )
        return ProviderReply.answer(result, model=self._model_answered(document), usage=usage, report=report)

    @staticmethod
    def _model_answered(document: Mapping[str, object]) -> str | None:
        """The one model the document names, or None where it names none or several. See ADR 028 §8."""
        models = document.get("modelUsage")
        if isinstance(models, dict) and len(models) == 1:
            name = next(iter(models))
            return name if isinstance(name, str) and name else None
        return None

    @staticmethod
    def _usage_from(usage: object) -> ProviderUsage | None:
        """The prompt tokens as the model read them, and the output tokens. See ADR 028 §8.

        The command counts apart what it wrote to and read from the cache; they are prompt tokens of
        this call all the same, so they are summed, and reported apart in the metrics.
        """
        if not isinstance(usage, dict):
            return None
        prompt_parts = [_as_int(usage.get(key)) for key in ("input_tokens", CACHE_CREATION_FACT, CACHE_READ_FACT)]
        known = [part for part in prompt_parts if part is not None]
        completion_tokens = _as_int(usage.get("output_tokens"))
        if not known and completion_tokens is None:
            return None
        return ProviderUsage(prompt_tokens=sum(known) if known else None, completion_tokens=completion_tokens)

    def _facts_of(self, document: Mapping[str, object]) -> CallReport:
        """What the document states about the call; a member it does not carry is a fact that is absent."""
        model: dict[str, ReportedFact] = {}
        metrics: dict[str, ReportedFact] = {}

        def state(name: str, value: object) -> None:
            if value is not None and value != "":
                metrics[name] = ReportedFact(value, FactSource.REPLY)

        for name, key in (
            (DURATION_TOTAL_FACT, "duration_ms"),
            (DURATION_API_FACT, "duration_api_ms"),
            (TIME_TO_FIRST_TOKEN_FACT, "ttft_ms"),
        ):
            milliseconds = _as_number(document.get(key))
            state(name, round(milliseconds / 1000, 6) if milliseconds is not None else None)
        state(COST_FACT, _as_number(document.get("total_cost_usd")))
        state(NUM_TURNS_FACT, _as_int(document.get("num_turns")))
        stop_reason = document.get("stop_reason")
        state(STOP_REASON_FACT, stop_reason if isinstance(stop_reason, str) else None)
        usage = document.get("usage")
        if isinstance(usage, dict):
            tier = usage.get(SERVICE_TIER_FACT)
            state(SERVICE_TIER_FACT, tier if isinstance(tier, str) else None)
            state(CACHE_CREATION_FACT, _as_int(usage.get(CACHE_CREATION_FACT)))
            state(CACHE_READ_FACT, _as_int(usage.get(CACHE_READ_FACT)))
        models = document.get("modelUsage")
        if isinstance(models, dict) and len(models) == 1:
            entry = next(iter(models.values()))
            window = _as_int(entry.get("contextWindow")) if isinstance(entry, dict) else None
            if window is not None:
                model[CONTEXT_LENGTH_MAX_FACT] = ReportedFact(window, FactSource.REPLY)
        return CallReport(model=model, metrics=metrics)

    def _with_command_version(self, reply: ProviderReply) -> ProviderReply:
        """Add the version the command states about itself, asked once per process. See ADR 027 §4.

        A lookup: a request of the adapter's own beside the call. One that fails never fails the call
        it follows; the fact is absent and the next answered call asks again.
        """
        version = _VERSIONS.get(self.command)
        if version is None:
            try:
                completed = subprocess.run(
                    [*self.command, "--version"],
                    capture_output=True,
                    timeout=VERSION_TIMEOUT_SECONDS,
                    check=False,
                )
            except (subprocess.TimeoutExpired, OSError):
                return reply
            version = completed.stdout.decode("utf-8", errors="replace").strip()
            if completed.returncode != 0 or not version:
                return reply
            version = text_of(version.splitlines()[0], 100)
            _VERSIONS[self.command] = version
        return with_report(reply, CallReport(request={COMMAND_VERSION_FACT: ReportedFact(version, FactSource.LOOKUP)}))
