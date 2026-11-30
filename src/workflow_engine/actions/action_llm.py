"""The core automatic action: a node that calls a model and binds its reply. See ADR 014 §1.

The counterpart of the interactive ``ask``: the two share the answer declaration of ADR 013 and sit
on opposite sides of one boundary. ``ask`` binds an answer produced outside the engine and pauses
until it arrives; ``llm`` performs the call itself inside the run, parses the reply, decodes the
declared values through their codecs and audits what it did. No provider semantics live here: the
action knows a prompt, a model name, opaque call options and the fixed error classes, and nothing
about the protocol behind them.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar

from workflow_engine.actions.base_actions import BaseAutomaticAction
from workflow_engine.answer_schema import answer_schema
from workflow_engine.declared_values import bind_declared_values
from workflow_engine.exceptions import ActionConfigurationError, WorkflowConfigurationError, WorkflowInputError
from workflow_engine.models.state import StateReadOnlyView
from workflow_engine.models.workflow import validate_input_declarations
from workflow_engine.output import ActionNodeOutput, WorkflowArtifact
from workflow_engine.providers.base_provider import (
    AnswerConstraint,
    AppliedConstraint,
    CallReport,
    ConstraintLevel,
    ProviderCall,
    ProviderErrorClass,
    ProviderReply,
)
from workflow_engine.providers.provider_seat import resolve_provider
from workflow_engine.registry.action_registry import (
    ActionExample,
    ActionOperatorMetadata,
    ActionParameterDoc,
    register_action,
)
from workflow_engine.text_interpolation import resolve_template_text, validate_template_text
from workflow_engine.tools import (
    parameter_from_dict,
    parameter_from_dict_default,
    parameter_from_dict_optional,
)

LLM_ANSWER_INVALID = "llm_answer_invalid"
"""The reply did not fit the answer declaration: unreadable, or missing or unknown names."""

PROVIDER_FAILED = "provider_failed"
"""The adapter raised instead of returning a classified failure, so it broke the contract itself."""

LLM_RECORD_FAILED = "llm_record_failed"
"""The call succeeded but its audit artifacts could not be written, and 'record' asked for them."""

FORMAT_TEXT = "text"
FORMAT_JSON = "json"
FORMATS = (FORMAT_TEXT, FORMAT_JSON)

ANSWER_KEY = "answer"
FORMAT_KEY = "format"
CONSTRAIN_KEY = "constrain"
OPTIONS_KEY = "options"
RECORD_KEY = "record"
SAVE_CALL_AS_KEY = "save_call_as"
REPORT_KEY = "report"

CALL_STATUS_ANSWERED = "answered"
CALL_STATUS_FAILED = "failed"

AUDIT_DIR = "llm"

_CONSTRAINT_LEVELS = tuple(item.value for item in ConstraintLevel)

_ERROR_CLASS_CODES = tuple(item.value for item in ProviderErrorClass)

_NOTES = (
    "The prompt is template text: '${param.<name>}', '${output.<node_id>}' and "
    "'${artifact.<logical_name>}' are replaced by the referenced value when the node runs, '$$' "
    "writes a literal '$', and an inserted value is never re-scanned, so a value full of '$' needs "
    "no escaping and cannot smuggle a reference in.",
    "A malformed template is a configuration error of the node, reported when the workflow is "
    "loaded; a reference that does not resolve fails the run at the call. Neither is routable.",
    "The node error codes are the six provider error classes as they are - "
    + ", ".join(_ERROR_CLASS_CODES)
    + f" - plus '{LLM_ANSWER_INVALID}' for a reply that does not fit the answer declaration, "
    f"'{PROVIDER_FAILED}' for an adapter that raised instead of classifying its failure, and "
    f"'{LLM_RECORD_FAILED}' when 'record' is set and the audit artifacts cannot be written.",
    "A provider the configuration does not declare, an adapter no loaded module registered and a "
    "call with no model resolved are configuration errors, not routable node errors.",
    "Every call is accounted for in the record of the visit: the provider, the model, the status of "
    "the call, the error class, the token counts the adapter reported, and the constraint level the "
    "node requested ('constraint_requested') beside the one the adapter applied "
    "('constraint_applied'). Read them with 'show-records'.",
    f"What the adapter reports about the call beyond that is the '{REPORT_KEY}' of the record, in three "
    "groups - 'model', 'request', 'metrics' - each fact a name with its 'value' and its 'source': 'reply' "
    "where the server stated it in the reply of this call, 'lookup' where the adapter asked the server in a "
    "request of its own, 'adapter' where the adapter itself knows it. A fact the server does not give is "
    "absent, and the record of an adapter that reports nothing carries no report. Ask 'help-component "
    "--component-type providers --component-name <adapter>' which facts an adapter reports and in which unit.",
    "'save_as' stores the output text of the node, which is the raw reply exactly as the model "
    "produced it, before any parsing.",
    f"'{SAVE_CALL_AS_KEY}' writes the facts of the call into a dictionary parameter of that name on every "
    "way out of the node, a failed call included, so the next node - the one a failure transition leads "
    "to as well - reads them by a 'param.' reference: 'provider', 'model_requested', 'model_answered', "
    "'status', 'error_class', 'constraint_requested', 'constraint_applied', 'usage' with 'prompt_tokens' "
    f"and 'completion_tokens', an unknown fact as null, and '{REPORT_KEY}' with its three groups always "
    "present, each empty where the adapter reported nothing in it. The next call of the node overwrites "
    "them; the records keep every call.",
    f"Under '{FORMAT_KEY}: {FORMAT_JSON}' the reply is read as JSON as it stands; where it is not, "
    "the first JSON object it carries is taken, ignoring '//' and '/* */' notes between its "
    "members, so a model that fences its object, writes a sentence around it or annotates a value "
    "is still understood. What is not repaired is the object itself: a trailing comma, a "
    "single-quoted key or a Python literal is a reply the declaration refuses. The raw reply is "
    "kept either way.",
    f"Under '{FORMAT_KEY}: {FORMAT_JSON}' the node asks the server to constrain the reply, by "
    f"'{CONSTRAIN_KEY}': the schema of the declaration by default, any JSON object, or nothing. The "
    "adapter translates it into its own protocol, or applies nothing where it cannot, and a structured "
    "output set in 'options' wins over it; ask 'help-component --component-type providers' which levels "
    "an adapter translates. The schema is built when the workflow is loaded, so a codec that cannot give "
    "the form of its value is a configuration error of the node.",
)


def _audit_name(node_id: str, kind: str, visit: int, attempt: int) -> str:
    return f"{node_id}.{kind}.{visit}.{attempt}"


def _first_json_object(text: str) -> dict[str, object] | None:
    """The first position at which a JSON object parses, or None where none does.

    One scan rather than a list of known wrappers: it knows nothing about markdown, so it holds for
    a wrapper nobody has seen yet, and a brace inside a string cannot mislead it.
    """
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _without_json_comments(text: str) -> str:
    """The text with ``//`` and ``/* */`` comments removed, leaving everything inside strings alone.

    The scan tracks strings rather than matching on the marker, because a value is very often a URL:
    stripping from the ``//`` of ``"https://..."`` would silently truncate the answer instead of
    repairing it. A line comment keeps its newline and a block comment leaves a space, so removing
    one never joins two tokens that were apart.
    """
    kept: list[str] = []
    inside_string = False
    escaped = False
    index = 0
    while index < len(text):
        character = text[index]
        if inside_string:
            kept.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                inside_string = False
            index += 1
            continue
        if character == '"':
            inside_string = True
            kept.append(character)
            index += 1
            continue
        if character == "/" and index + 1 < len(text):
            if text[index + 1] == "/":
                while index < len(text) and text[index] != "\n":
                    index += 1
                continue
            if text[index + 1] == "*":
                end = text.find("*/", index + 2)
                index = len(text) if end == -1 else end + 2
                kept.append(" ")
                continue
        kept.append(character)
        index += 1
    return "".join(kept)


def _json_object_in(reply_text: str) -> dict[str, object] | None:
    """The JSON object a reply carries, whether it is the whole reply or sits inside it.

    A compliant reply is parsed as it stands, so a model that answers with nothing but the object
    reaches exactly the value it sent. What follows is the tolerance the by-hand runs of session
    ``2026-08-24-implementation-5`` made necessary. Asked for a JSON object, local models wrap it:
    across nine replies sampled from two model servers, six arrived inside a fenced code block or
    surrounded by prose - two of them despite a prompt that forbade the fence - and one of those
    also carried a ``//`` note against one of its members. Refusing those would make ``format: json``
    unusable against exactly the models the decision was written for.

    Where the tolerance stops is the point of it. It removes what *surrounds or annotates* the
    object - a fence, a sentence, a comment - and it does not repair the object's own syntax: a
    trailing comma, a single-quoted key or a Python literal stays a reply the declaration refuses.
    The first reading is of the reply exactly as it came, so a comment marker that is really part of
    a string value is never treated as a comment. Nothing is hidden by any of it - the raw reply
    remains the output text of the node and the reply artifact of the call. See ADR 014 §1.
    """
    found = _first_json_object(reply_text)
    if found is not None:
        return found
    return _first_json_object(_without_json_comments(reply_text))


@register_action(
    "Calls a model through a registered provider adapter and binds its reply.",
    notes=list(_NOTES),
    metadata=ActionOperatorMetadata(
        description=(
            "Resolves the prompt against the state, calls the model of a configured provider, and "
            "turns the reply into the output of the node: the raw reply is the output text, and the "
            "values the reply carries are decoded through their codecs into the declared parameters. "
            "The run does not pause - this is the automatic counterpart of 'ask', and it shares the "
            "'answer' declaration with it. Every failure of the call is a node error code a "
            "transition can route, so a retry, a smaller chunk or a different branch stays a "
            "decision of the graph rather than a hidden behaviour of the action."
        ),
        required_parameters={
            "provider": ActionParameterDoc(
                "str",
                "Name of a provider declared in the 'providers' section of the engine configuration "
                "file, not the name of the adapter it uses.",
            ),
            "prompt": ActionParameterDoc("str", "The prompt sent to the model.", template=True),
            ANSWER_KEY: ActionParameterDoc(
                "list",
                "Declaration of what the reply must yield, in the shape of the workflow 'inputs' "
                "block: each entry has a 'name', an optional codec 'type', a 'required' flag "
                "(default true) and an optional 'description'. Declare [] for a call whose reply is "
                "only the output text.",
            ),
        },
        optional_parameters={
            "model": ActionParameterDoc(
                "str", "Model identifier passed to the adapter; defaults to the model of the provider block."
            ),
            FORMAT_KEY: ActionParameterDoc(
                "str",
                f"How the reply is read: '{FORMAT_TEXT}' (default) binds the whole reply to the one "
                f"declared name, '{FORMAT_JSON}' reads a JSON object whose keys are the declared "
                f"names, taking the first object the reply carries when the model wraps it in a code "
                f"fence, surrounds it with prose or annotates a member with a comment. Under "
                f"'{FORMAT_TEXT}' the declaration holds at most one entry.",
            ),
            OPTIONS_KEY: ActionParameterDoc(
                "dict",
                "Call options passed to the adapter unread - temperature, token limits, and anything "
                "else the named adapter understands, including an instruction about its own "
                "resources such as releasing the model after this call. Ask 'help-component "
                "--component-type providers --component-name <adapter>' which options an adapter "
                "acts on.",
            ),
            CONSTRAIN_KEY: ActionParameterDoc(
                "str",
                f"How far the server is asked to constrain a '{FORMAT_KEY}: {FORMAT_JSON}' reply: "
                f"'{ConstraintLevel.SCHEMA.value}' (default) the declared names and the form of each "
                f"declared type, '{ConstraintLevel.JSON.value}' any valid JSON object, "
                f"'{ConstraintLevel.NONE.value}' nothing. The reply is read and bound by the declaration "
                f"whatever the level. Not allowed under '{FORMAT_KEY}: {FORMAT_TEXT}', whose reply is "
                "never constrained.",
            ),
            RECORD_KEY: ActionParameterDoc(
                "bool",
                "Write the prompt and the reply as artifacts of the run, named after the node and "
                "numbered by the visit and the attempt, so a call can be read back or declared a "
                f"deliverable; under '{CONSTRAIN_KEY}: {ConstraintLevel.SCHEMA.value}' the schema handed to the "
                "adapter is written beside them as JSON, a classified failure included. Default false.",
            ),
            SAVE_CALL_AS_KEY: ActionParameterDoc(
                "str",
                "Name of a parameter the facts of the call are written to as a dictionary, whether the "
                "call answered or failed: 'provider', 'model_requested' (the model that went into the "
                "request), 'model_answered' (the model the adapter reported for the answer, null on a "
                "failed call), 'status' ('answered' or 'failed'), 'error_class' (null on an answered "
                "call), 'constraint_requested' (the level of 'constrain', 'none' under 'format: text'), "
                "'constraint_applied' (the level the adapter reported, 'none' when it reported none), "
                "'usage' with 'prompt_tokens' and 'completion_tokens' (null where the adapter "
                f"reported none) and '{REPORT_KEY}', what the adapter reported about the call: the groups "
                "'model', 'request' and 'metrics', always present, each fact a name with its 'value' and "
                "its 'source'. Must not name a parameter of the 'answer' declaration.",
            ),
        },
        node_template={
            "id": "<node-id>",
            "action_type": "llm",
            "action_parameters": {
                "provider": "<configured-provider>",
                "prompt": "<the prompt>",
                ANSWER_KEY: [{"name": "<parameter>", "type": "<codec>", "required": True}],
                FORMAT_KEY: FORMAT_JSON,
            },
            "transitions": [{"next": "<next-node-id>"}],
        },
        transition_hints=(
            "A successful call produces no error code, so a 'no_error' guard routes the normal path.",
            "Route the failures with an 'errors' transition on the classes the branch handles: "
            "'transient' and 'rate_limited' back to the node itself with 'attempts', bounded by the "
            "node's 'max_attempts', which counts the retries after the first call, not the calls: the "
            "default 3 allows four calls in one visit; 'context_overflow' into a branch that splits the "
            "data and calls the model per chunk.",
            f"'{LLM_ANSWER_INVALID}' is the reply the declaration refused; a transition back to the "
            "node asks the model again, bounded by the same 'max_attempts' retries.",
            "Value guards compare the raw reply, which is the output text of the node.",
        ),
        examples=(
            ActionExample(
                title="Classify a file and write the verdict into two typed parameters",
                node={
                    "id": "CLASSIFY_FILE",
                    "action_type": "llm",
                    "action_parameters": {
                        "provider": "local",
                        "prompt": (
                            "Classify the file ${param.current_file}. Answer with a JSON object "
                            'holding "category" and "confidence".'
                        ),
                        ANSWER_KEY: [
                            {"name": "category", "description": "The category of the file"},
                            {"name": "confidence", "type": "float", "required": False},
                        ],
                        FORMAT_KEY: FORMAT_JSON,
                        OPTIONS_KEY: {"temperature": 0},
                        RECORD_KEY: True,
                    },
                    "max_attempts": 3,
                    "transitions": [
                        {"next": "NEXT_FILE", "guard": {"no_error": True}},
                        {"errors": ["transient", "rate_limited"], "next": "CLASSIFY_FILE", "attempts": True},
                        {"errors": ["context_overflow"], "next": "SPLIT_FILE"},
                        {"errors": ["llm_answer_invalid"], "fail": "classification_unusable"},
                    ],
                },
            ),
        ),
    ),
)
class LlmAction(BaseAutomaticAction):
    """Calls a model through a registered provider adapter and binds its reply. See ADR 014 §1.

    The action owns three things and delegates everything else: how the reply is read into raw
    values ('format'), what a reply that does not fit the declaration becomes (a routable error
    value), and what the call leaves behind for the audit. Decoding those raw values into typed
    parameters is the one code path it shares with the answer binding of ADR 013, so the two
    declarations cannot drift apart; reaching the provider is the adapter's business alone.
    """

    ACTION_TYPE: ClassVar[str] = "llm"

    def __init__(self, data: dict[str, object]) -> None:
        if ANSWER_KEY not in data:
            raise ActionConfigurationError(
                self.ACTION_TYPE,
                f"the '{ANSWER_KEY}' declaration is required; declare [] for a call that binds no parameter",
            )
        self.provider = parameter_from_dict(data, "provider", str)
        self.model = parameter_from_dict_optional(data, "model", str)
        self.prompt = parameter_from_dict(data, "prompt", str)
        self.declarations = validate_input_declarations(data.get(ANSWER_KEY), ANSWER_KEY)
        self.format = parameter_from_dict_default(data, FORMAT_KEY, str, FORMAT_TEXT)
        self.options = dict(parameter_from_dict_optional(data, OPTIONS_KEY, dict) or {})
        self.record = parameter_from_dict_default(data, RECORD_KEY, bool, False)
        self.save_call_as = parameter_from_dict_optional(data, SAVE_CALL_AS_KEY, str)
        if self.save_call_as is not None:
            self._validate_save_call_as(self.save_call_as)
        if self.format not in FORMATS:
            raise ActionConfigurationError(
                self.ACTION_TYPE, f"'{FORMAT_KEY}' must be one of {list(FORMATS)}, got '{self.format}'"
            )
        if self.format == FORMAT_TEXT and len(self.declarations) > 1:
            # A text reply is one value, so a second declared name could only be filled by guessing
            # where the reply divides. An author who needs two names asks for 'json'. See ADR 014 §1.
            raise ActionConfigurationError(
                self.ACTION_TYPE,
                f"'{FORMAT_KEY}: {FORMAT_TEXT}' reads the whole reply as one value, so it binds at most one "
                f"declared name; this node declares {[item.name for item in self.declarations]}. "
                f"Use '{FORMAT_KEY}: {FORMAT_JSON}' for a reply carrying several names.",
            )
        self.constraint_level = self._constraint_level(data)
        self.constraint = self._constraint()
        validate_template_text(self.ACTION_TYPE, "prompt", self.prompt)

    def effective_parameters(self) -> dict[str, object] | None:
        return {
            "provider": self.provider,
            "model": self.model,
            "prompt": self.prompt,
            ANSWER_KEY: [declaration.to_dict() for declaration in self.declarations],
            FORMAT_KEY: self.format,
            CONSTRAIN_KEY: self.constraint_level.value,
            OPTIONS_KEY: dict(self.options),
            RECORD_KEY: self.record,
            SAVE_CALL_AS_KEY: self.save_call_as,
        }

    def _call_constraint(self) -> AnswerConstraint | None:
        """The node's constraint as one call carries it, its schema a copy of the node's own.

        An adapter adapting the schema to its server's dialect may change what it was handed; the copy
        keeps that from reaching the next call of the node and the schema the audit writes, which is
        the one the core built. See ADR 024 §2 and §5.
        """
        if self.constraint is None or self.constraint.schema is None:
            return self.constraint
        return AnswerConstraint(self.constraint.level, copy.deepcopy(self.constraint.schema))

    def _constraint_level(self, data: dict[str, object]) -> ConstraintLevel:
        """The level the node requests, refusing one a text reply cannot carry. See ADR 024 §1."""
        if self.format == FORMAT_TEXT:
            if CONSTRAIN_KEY in data:
                # A text reply is free text read whole into at most one name, so there is nothing to
                # constrain it to, and a key that cannot act is refused rather than ignored.
                raise ActionConfigurationError(
                    self.ACTION_TYPE,
                    f"'{CONSTRAIN_KEY}' applies to '{FORMAT_KEY}: {FORMAT_JSON}' only; a "
                    f"'{FORMAT_KEY}: {FORMAT_TEXT}' reply is never constrained",
                )
            return ConstraintLevel.NONE
        value = parameter_from_dict_default(data, CONSTRAIN_KEY, str, ConstraintLevel.SCHEMA.value)
        if value not in _CONSTRAINT_LEVELS:
            raise ActionConfigurationError(
                self.ACTION_TYPE, f"'{CONSTRAIN_KEY}' must be one of {list(_CONSTRAINT_LEVELS)}, got '{value}'"
            )
        return ConstraintLevel(value)

    def _constraint(self) -> AnswerConstraint | None:
        """The constraint every call of the node carries, built once with the node. See ADR 024 §2.

        Building it here makes a codec that cannot give its form a configuration error of the node,
        reported when the workflow is loaded, never a failure of the run.
        """
        if self.constraint_level is ConstraintLevel.NONE:
            return None
        if self.constraint_level is ConstraintLevel.JSON:
            return AnswerConstraint(level=ConstraintLevel.JSON)
        try:
            schema = answer_schema(self.declarations)
        except WorkflowConfigurationError as e:
            raise ActionConfigurationError(
                self.ACTION_TYPE, f"the schema of the '{ANSWER_KEY}' declaration cannot be built: {e}"
            ) from e
        return AnswerConstraint(level=ConstraintLevel.SCHEMA, schema=schema)

    def _validate_save_call_as(self, name: str) -> None:
        if not name.strip():
            raise ActionConfigurationError(self.ACTION_TYPE, f"'{SAVE_CALL_AS_KEY}' must name a parameter")
        if name in {item.name for item in self.declarations}:
            # The answer and the facts would race for one name, and the codec of the first write
            # would stay with a value of another type.
            raise ActionConfigurationError(
                self.ACTION_TYPE,
                f"'{SAVE_CALL_AS_KEY}' names '{name}', which the '{ANSWER_KEY}' declaration also binds; "
                f"the facts of the call need a parameter of their own",
            )

    def _raw_values(self, reply_text: str) -> dict[str, object]:
        """Read the raw values out of the reply, by the declared format. See ADR 014 §1.

        Extraction is the action's own concern, unlike the decoding that follows it: what a reply
        looks like is a property of the call, while what a declared name means is a property of the
        declaration and is therefore shared with the answer binding of ADR 013.
        """
        if self.format == FORMAT_TEXT:
            if not self.declarations:
                return {}
            return {self.declarations[0].name: reply_text}
        parsed = _json_object_in(reply_text)
        if parsed is None:
            raise WorkflowInputError("the reply carries no JSON object of declared name to value")
        return parsed

    def _details(self, model: str, reply: ProviderReply | None, error_class: str | None) -> dict[str, object]:
        """The account of one call, for the record of the visit. See ADR 014 §4 and ADR 021 §1.

        Names and numbers, never values: what the model was asked and what it answered are the
        prompt and the reply, which live in the output text and, when the node opts in, in artifacts.
        """
        details: dict[str, object] = {
            "provider": self.provider,
            "model": (reply.model if reply is not None and reply.model else model),
            "model_requested": model,
            "model_answered": self._model_answered(reply, error_class),
            "status": CALL_STATUS_FAILED if error_class is not None else CALL_STATUS_ANSWERED,
            "constraint_requested": self.constraint_level.value,
            "constraint_applied": self._constraint_applied(reply),
        }
        if error_class is not None:
            details["error_class"] = error_class
        if reply is not None and reply.usage is not None:
            details["usage"] = reply.usage.to_dict()
        report = self._report(reply, error_class)
        if report is not None:
            details[REPORT_KEY] = report.to_dict()
        return details

    @staticmethod
    def _report(reply: ProviderReply | None, error_class: str | None) -> CallReport | None:
        """What the adapter reported about the call, or None where it reported nothing. See ADR 027 §5.

        Recorded as it came: the engine filters nothing. The one thing it withholds is the model of a
        failed call, which has no model that answered whatever the adapter reported beside its failure.
        """
        if reply is None or reply.report is None:
            return None
        return reply.report.without_model() if error_class is not None else reply.report

    @staticmethod
    def _constraint_applied(reply: ProviderReply | None) -> str:
        """The level the adapter reported it applied, 'none' with no reply to report it. See ADR 024 §5.

        Requested and applied are names, not values, and their difference is the diagnosis: a node
        that asked for a schema of an adapter that translates none shows 'schema' beside 'none'.
        """
        if reply is None:
            return AppliedConstraint.NONE.value
        return reply.constraint_applied.value

    @staticmethod
    def _model_answered(reply: ProviderReply | None, error_class: str | None) -> str | None:
        """The model the adapter reported as the one that answered, never the one requested in its place.

        Unknown where the adapter reported none, and on a failed call, which has no model that answered
        whatever the adapter reported beside its failure. The record's ``model`` keeps its fallback to
        the model requested; this fact is what tells the two apart.
        """
        if error_class is not None or reply is None or not reply.model:
            return None
        return reply.model

    def _call_facts(self, model: str, reply: ProviderReply | None, error_class: str | None) -> dict[str, object]:
        """The facts of one call, for the node that follows it in the run.

        The same facts as the details of the record, in a fixed shape a function can read without
        testing for keys: every fact is present, an unknown one as None. A failed call has no model
        that answered, whatever the adapter reported beside its failure.
        """
        usage = reply.usage if reply is not None else None
        return {
            "provider": self.provider,
            "model_requested": model,
            "model_answered": self._model_answered(reply, error_class),
            "status": CALL_STATUS_FAILED if error_class is not None else CALL_STATUS_ANSWERED,
            "error_class": error_class,
            "constraint_requested": self.constraint_level.value,
            "constraint_applied": self._constraint_applied(reply),
            "usage": {
                "prompt_tokens": usage.prompt_tokens if usage is not None else None,
                "completion_tokens": usage.completion_tokens if usage is not None else None,
            },
            REPORT_KEY: (self._report(reply, error_class) or CallReport()).to_dict(),
        }

    def _with_call_facts(
        self, output: ActionNodeOutput, model: str, reply: ProviderReply | None, error_class: str | None
    ) -> ActionNodeOutput:
        """Add the facts of the call to the writes of the node, where the node names a parameter for them.

        The writes of a node are applied whether it failed or not, so the facts of a failed call reach
        the node a failure transition leads to as well.
        """
        if self.save_call_as is not None:
            output.set_param(self.save_call_as, self._call_facts(model, reply, error_class))
        return output

    def _audit_artifacts(
        self, state: StateReadOnlyView, prompt: str, reply_text: str | None
    ) -> dict[str, WorkflowArtifact]:
        """Write the prompt and the reply of this call as artifacts of the run. See ADR 014 §4.

        They are numbered by the visit and the attempt the node is in, the ordinals the record of the
        visit carries, so the artifacts of one call and its record are found by the same two numbers.
        A failed call has no reply to write; its classified failure is in the record. The schema the
        call carried is written beside the prompt whenever there is one, a failed call included, where
        it is the evidence a refusal needs. See ADR 024 §5.
        """
        node_id = state.current_node_id
        visit, attempt = state.visit_ordinals(node_id)
        written: dict[str, WorkflowArtifact] = {}
        contents = [("prompt", prompt, ".txt")]
        if self.constraint is not None and self.constraint.schema is not None:
            contents.append(("schema", json.dumps(self.constraint.schema, indent=2, ensure_ascii=False), ".json"))
        if reply_text is not None:
            contents.append(("reply", reply_text, ".txt"))
        for kind, content, suffix in contents:
            name = _audit_name(node_id, kind, visit, attempt)
            relative_path = state.get_artifact_relative_path(Path(AUDIT_DIR) / f"{name}{suffix}")
            absolute_path = state.get_artifact_absolute_path(relative_path)
            absolute_path.parent.mkdir(parents=True, exist_ok=True)
            with absolute_path.open("w", encoding="utf-8", newline="\n") as file:
                file.write(content)
            written[name] = WorkflowArtifact(
                relative_path, datetime.now(tz=UTC), description=f"The {kind} of the model call in node {node_id}"
            )
        return written

    def _failed_call_artifacts(self, state: StateReadOnlyView, prompt: str) -> dict[str, WorkflowArtifact]:
        """The prompt of a failed call, where the node opted in, and nothing where it cannot be written.

        A failed call carries its classification already, so a file that could not be written must
        not turn one failure into a different one.
        """
        if not self.record:
            return {}
        try:
            return self._audit_artifacts(state, prompt, None)
        except OSError:
            return {}

    def _execute(self, state: StateReadOnlyView, prev_output: ActionNodeOutput | None) -> ActionNodeOutput:
        """Resolve the prompt, call the provider, and turn the reply into the output of the node.

        Three failures are configuration errors and none of them is routable: a provider the
        installation does not configure, an adapter no loaded module registered, and a call for which
        neither the node nor the provider block names a model. They are wrong before the run rather
        than during it, so a transition must not be able to paper over them. See ADR 014 §3.
        """
        prompt = resolve_template_text(state, self.prompt)
        provider = resolve_provider(self.provider)
        model = provider.resolve_model(self.model)
        if model is None:
            raise WorkflowConfigurationError(
                f"Node '{state.current_node_id}' calls provider '{self.provider}' without a model: "
                f"the node declares none and the provider block has no default 'model'."
            )

        call = ProviderCall(
            prompt=prompt, model=model, options=MappingProxyType(dict(self.options)), constraint=self._call_constraint()
        )
        try:
            reply = provider.complete(call)
        except Exception as e:  # noqa: BLE001 - an adapter that raises broke the contract, and the node routes it
            output = ActionNodeOutput(
                output_text="",
                error_code=PROVIDER_FAILED,
                error_msg=f"Provider '{self.provider}' raised instead of returning a reply: {type(e).__name__}: {e}",
                details=self._details(model, None, PROVIDER_FAILED),
            )
            return self._with_call_facts(output, model, None, PROVIDER_FAILED)

        if reply.failed:
            error_class = reply.error_class.value if reply.error_class is not None else PROVIDER_FAILED
            output = ActionNodeOutput(
                output_text="",
                error_code=error_class,
                error_msg=reply.message,
                details=self._details(model, reply, error_class),
                artifacts=self._failed_call_artifacts(state, prompt),
            )
            return self._with_call_facts(output, model, reply, error_class)

        reply_text = reply.text or ""
        details = self._details(model, reply, None)
        try:
            artifacts = self._audit_artifacts(state, prompt, reply_text) if self.record else {}
        except OSError as e:
            output = ActionNodeOutput(
                output_text=reply_text,
                error_code=LLM_RECORD_FAILED,
                error_msg=f"The call was answered but its audit artifacts could not be written: {e}",
                details=details,
            )
            return self._with_call_facts(output, model, reply, None)

        try:
            bound = bind_declared_values(self._raw_values(reply_text), self.declarations, subject="reply")
        except WorkflowInputError as e:
            # The reply stays the output text: what the model actually said is the evidence an author
            # needs to see, and a guard may route on it. See ADR 014 §1.
            output = ActionNodeOutput(
                output_text=reply_text,
                error_code=LLM_ANSWER_INVALID,
                error_msg=str(e),
                details=details,
                artifacts=artifacts,
            )
            return self._with_call_facts(output, model, reply, None)
        output = ActionNodeOutput(
            output_text=reply_text, param_writes=dict(bound.param_writes), details=details, artifacts=artifacts
        )
        return self._with_call_facts(output, model, reply, None)
