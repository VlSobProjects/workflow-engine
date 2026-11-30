"""The `fake` adapter: the null implementation of the provider contract. See ADR 014 §6.

Not a provider. It is what makes a bare install answer for a model step at all: the action's own
tests, the shipped example workflows and the help surface of an installation with no plugin stand
on it, and no test ever reaches a network. Its replies are scripted, so a run over it is exact.
"""

from __future__ import annotations

from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.providers.base_provider import (
    RESERVED_FACTS,
    AppliedConstraint,
    BaseProvider,
    CallReport,
    ConstraintLevel,
    FactGroup,
    FactSource,
    FinalizeReason,
    ProviderCall,
    ProviderErrorClass,
    ProviderReply,
    ProviderSettings,
    ReportedFact,
)
from workflow_engine.registry.provider_registry import (
    ProviderOperatorMetadata,
    ProviderOptionDoc,
    register_provider,
)

REPLIES_OPTION = "replies"
REPLY_OPTION = "reply"
ERROR_OPTION = "error"
MESSAGE_OPTION = "message"
REPORT_OPTION = "report"
TEXT_KEY = "text"


def _error_class(value: object, source: str) -> ProviderErrorClass:
    try:
        return ProviderErrorClass(value)
    except ValueError as ex:
        known = ", ".join(item.value for item in ProviderErrorClass)
        raise WorkflowConfigurationError(
            f"The fake provider was scripted with an unknown error class '{value}' in {source}. Known classes: {known}"
        ) from ex


def _report(value: object, where: str) -> CallReport | None:
    """The report a script gives: per group, each fact a name with its 'value' and its 'source'.

    The form is the one a record carries, so a script is written by copying what a reader expects to
    find. A fact needs both members: a value alone would leave the source to a guess.
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise WorkflowConfigurationError(
            f"The fake provider was scripted with a report that is not an object in {where}."
        )
    known = [group.value for group in FactGroup]
    unknown = sorted(str(key) for key in value if key not in known)
    if unknown:
        raise WorkflowConfigurationError(
            f"The fake provider was scripted with unknown report groups {unknown} in {where}. "
            f"Known groups: {', '.join(known)}"
        )
    groups: dict[str, dict[str, ReportedFact]] = {}
    for group in known:
        facts = value.get(group, {})
        if not isinstance(facts, dict):
            raise WorkflowConfigurationError(
                f"The fake provider was scripted with a '{group}' group that is not an object in {where}."
            )
        groups[group] = {str(name): _fact(fact, f"'{group}.{name}' in {where}") for name, fact in facts.items()}
    return CallReport(**groups)


def _fact(value: object, where: str) -> ReportedFact:
    if not isinstance(value, dict) or set(value) != {"value", "source"}:
        raise WorkflowConfigurationError(
            f"The fake provider was scripted with the fact {where} in another form than an object of "
            "'value' and 'source'."
        )
    try:
        return ReportedFact(value["value"], FactSource(value["source"]))
    except ValueError as ex:
        known = ", ".join(item.value for item in FactSource)
        raise WorkflowConfigurationError(
            f"The fake provider was scripted with an unknown source for the fact {where}. Known sources: {known}"
        ) from ex


@register_provider(
    description="Scripted replies with no network, the null implementation of the provider contract.",
    provider_type="fake",
    notes=[
        "A call option wins over the scripted sequence, and the sequence is consumed one entry per call.",
        "With nothing scripted the reply is the prompt itself, so a test reads back what the node sent.",
        "A constraint of the call is reported as applied at the level it carries, and constrains nothing: "
        "the reply is what was scripted.",
        "A report is scripted in the form a record carries it: the groups 'model', 'request' and 'metrics', "
        "each fact a name with its 'value' and its 'source'. Nothing is reported where nothing is scripted.",
    ],
    metadata=ProviderOperatorMetadata(
        description=(
            "Answers a call without leaving the process. What it answers is scripted, in this order: "
            "the 'reply' or 'error' option of the call, then the next entry of the 'replies' sequence "
            "in the provider configuration, then the prompt itself. A scripted entry is either a "
            "string, an object with 'text', or an object with 'error' and an optional 'message'; an "
            "object may carry a 'report' beside either."
        ),
        call_options={
            REPLY_OPTION: ProviderOptionDoc(type="string", description="The exact text this one call returns."),
            ERROR_OPTION: ProviderOptionDoc(
                type="string",
                description=(
                    "Fail this one call with the named error class: "
                    + ", ".join(item.value for item in ProviderErrorClass)
                    + "."
                ),
            ),
            MESSAGE_OPTION: ProviderOptionDoc(
                type="string", description="The message carried by a scripted failure of this call."
            ),
            REPORT_OPTION: ProviderOptionDoc(
                type="object",
                description=(
                    "What this one call reports about itself: the groups 'model', 'request' and 'metrics', "
                    "each fact a name with its 'value' and its 'source' ('reply', 'lookup' or 'adapter'). "
                    "It wins over the 'report' of the scripted entry."
                ),
            ),
        },
        configuration_keys=("adapter", "model", REPLIES_OPTION),
    ),
)
class FakeProvider(BaseProvider):
    """A provider that answers from a script and remembers how far the script has been consumed."""

    CONSTRAINT_LEVELS = frozenset({ConstraintLevel.SCHEMA, ConstraintLevel.JSON})
    REPORTED_FACTS = tuple(fact.declared(None) for fact in RESERVED_FACTS)
    """Every reserved name, its source left to the script: what a reader of any adapter may meet."""

    def __init__(self, settings: ProviderSettings) -> None:
        super().__init__(settings)
        self.calls = 0
        self.last_finalize_reason: FinalizeReason | None = None

    def _scripted(self) -> object | None:
        replies = self.settings.options.get(REPLIES_OPTION)
        if not isinstance(replies, list) or self.calls >= len(replies):
            return None
        return replies[self.calls]

    @staticmethod
    def _applied(call: ProviderCall) -> AppliedConstraint:
        """The level of the call's constraint, reported as applied, or none without one. See ADR 024 §2.

        The script decides the reply, so nothing is constrained; reporting the level lets a test read
        the requested and the applied level of a call side by side.
        """
        if call.constraint is None:
            return AppliedConstraint.NONE
        return AppliedConstraint(call.constraint.level.value)

    def complete(self, call: ProviderCall) -> ProviderReply:
        model = self.resolve_model(call.model)
        applied = self._applied(call)
        try:
            entry = self._scripted()
            report = _report(entry.get(REPORT_OPTION), "the scripted sequence") if isinstance(entry, dict) else None
            if REPORT_OPTION in call.options:
                report = _report(call.options[REPORT_OPTION], "a call option")
            if ERROR_OPTION in call.options:
                error = _error_class(call.options[ERROR_OPTION], "a call option")
                message = str(call.options.get(MESSAGE_OPTION, "scripted failure"))
                return ProviderReply.failure(error, message, model=model, constraint_applied=applied, report=report)
            if REPLY_OPTION in call.options:
                text = str(call.options[REPLY_OPTION])
            elif isinstance(entry, str):
                text = entry
            elif isinstance(entry, dict):
                if ERROR_OPTION in entry:
                    error = _error_class(entry[ERROR_OPTION], "the scripted sequence")
                    message = str(entry.get(MESSAGE_OPTION, "scripted failure"))
                    return ProviderReply.failure(error, message, model=model, constraint_applied=applied, report=report)
                text = str(entry.get(TEXT_KEY, ""))
            else:
                text = call.prompt
            return ProviderReply.answer(text, model=model, constraint_applied=applied, report=report)
        finally:
            self.calls += 1

    def finalize(self, reason: FinalizeReason) -> None:
        """Hold nothing, and remember what the engine reported, so a test can read the reason back."""
        self.last_finalize_reason = reason
