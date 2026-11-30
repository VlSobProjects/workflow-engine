"""The provider adapter contract: one call, one reply, one finalization. See ADR 014 §2 and §5.

The core fixes three things and nothing else: what crosses the call, which failure classes a
reply may carry, and when an adapter is told the run is over. Everything a provider does behind
that — the protocol it speaks, which model it keeps resident, how it authenticates — is the
adapter's own business, so a vendor's semantics never enter the engine's release cadence.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import ClassVar

from workflow_engine.exceptions import WorkflowConfigurationError

ADAPTER_KEY = "adapter"
BASE_URL_KEY = "base_url"
MODEL_KEY = "model"
API_KEY_ENV_KEY = "api_key_env"
OPTIONS_KEY = "options"
PROVIDER_KEYS = (ADAPTER_KEY, BASE_URL_KEY, MODEL_KEY, API_KEY_ENV_KEY, OPTIONS_KEY)


class ProviderErrorClass(Enum):
    """The fixed failure classes an adapter reports, surfaced by the node as its error code.

    ``CONTEXT_OVERFLOW`` is deliberately not a case of ``INVALID_REQUEST``: the engine carries no
    tokenizer, so the provider's refusal is the only honest overflow signal, and a guard that sees
    the class can route the run into a branch that splits the data. See ADR 014 §5.
    """

    TRANSIENT = "transient"
    RATE_LIMITED = "rate_limited"
    PERMANENT = "permanent"
    INVALID_REQUEST = "invalid_request"
    TIMEOUT = "timeout"
    CONTEXT_OVERFLOW = "context_overflow"


class FinalizeReason(Enum):
    """Why the engine is finalizing the seated providers, so the adapter can decide what to release.

    The engine reports the fact and holds no policy: a local adapter may unload a resident model on
    ``COMPLETED`` and keep it on ``PAUSED``, where the answer to a question is expected shortly,
    while an adapter that holds nothing ignores all of them.

    Four of the five are outcomes of a run. ``RECONFIGURED`` is not: it says the seat itself is
    being rebuilt - the configuration changed under it, or the process is disposing of it - so an
    adapter that reads the reason is never told a run ended when none did.
    """

    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"
    ABORTED = "aborted"
    RECONFIGURED = "reconfigured"


@dataclass(frozen=True, slots=True)
class ProviderUsage:
    """What a call cost, as far as the adapter is told by the provider. See ADR 014 §4."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {"prompt_tokens": self.prompt_tokens, "completion_tokens": self.completion_tokens}


class ConstraintLevel(Enum):
    """How far a node asks the server to constrain a ``format: json`` reply. See ADR 024 §1.

    ``SCHEMA`` asks for the declared names and the form of each declared type, ``JSON`` for any
    valid JSON object, ``NONE`` for nothing. A call carries a constraint only for the first two.
    """

    SCHEMA = "schema"
    JSON = "json"
    NONE = "none"


class AppliedConstraint(Enum):
    """What an adapter reports it actually applied to a call. See ADR 024 §2 and §5.

    ``AUTHOR`` is a structured output the author set in the node's own options, which only the
    adapter recognizes and which takes precedence over the derived one. ``NONE`` is the default, so an
    adapter written before ADR 024 is shown as applying nothing rather than as applying something.
    """

    SCHEMA = "schema"
    JSON = "json"
    AUTHOR = "author"
    NONE = "none"


class FactGroup(Enum):
    """The three groups of the report of a call. See ADR 027 §1."""

    MODEL = "model"
    REQUEST = "request"
    METRICS = "metrics"


class FactSource(Enum):
    """Where a reported fact comes from. See ADR 027 §1.

    ``REPLY`` is stated by the server in the reply of this very call, ``LOOKUP`` was asked of the
    server in a request of the adapter's own, ``ADAPTER`` is what the adapter itself knows: what it
    sent, the time it measured. The difference is the evidence: only a fact of the reply is tied to
    the call it is reported for.
    """

    REPLY = "reply"
    LOOKUP = "lookup"
    ADAPTER = "adapter"


@dataclass(frozen=True, slots=True)
class ReportedFact:
    """One fact of a call: its value and where the adapter has it from. See ADR 027 §1."""

    value: object
    source: FactSource

    def to_dict(self) -> dict[str, object]:
        return {"value": self.value, "source": self.source.value}


@dataclass(frozen=True, slots=True)
class CallReport:
    """What an adapter reports about one call, in three groups of named facts. See ADR 027 §1.

    A fact the server does not give is absent, never a null: an adapter infers nothing and takes
    nothing from the name of a model. Token counts are not here; they stay in ``ProviderUsage``.
    """

    model: Mapping[str, ReportedFact] = field(default_factory=dict)
    request: Mapping[str, ReportedFact] = field(default_factory=dict)
    metrics: Mapping[str, ReportedFact] = field(default_factory=dict)

    def group(self, group: FactGroup) -> Mapping[str, ReportedFact]:
        return getattr(self, group.value)

    def merged(self, other: CallReport) -> CallReport:
        """This report with the facts of another added, the other's winning where both name one."""
        return CallReport(
            model={**self.model, **other.model},
            request={**self.request, **other.request},
            metrics={**self.metrics, **other.metrics},
        )

    def without_model(self) -> CallReport:
        """The report of a call that was not answered: no model answered it. See ADR 027 §5."""
        return CallReport(request=self.request, metrics=self.metrics)

    def to_dict(self) -> dict[str, dict[str, dict[str, object]]]:
        """The three groups, each present whether or not it carries a fact."""
        return {group.value: {name: fact.to_dict() for name, fact in self.group(group).items()} for group in FactGroup}


@dataclass(frozen=True, slots=True)
class FactDeclaration:
    """One fact an adapter may report: its group, name, meaning, unit and source. See ADR 027 §2.

    ``source`` is None for an adapter that states the source per call rather than once, which is
    what the ``fake`` adapter does: its script decides.
    """

    group: FactGroup
    name: str
    description: str
    source: FactSource | None
    unit: str | None = None

    @property
    def key(self) -> tuple[FactGroup, str]:
        return (self.group, self.name)


@dataclass(frozen=True, slots=True)
class ReservedFact:
    """A name the engine reserves: one meaning and one unit on every connection. See ADR 027 §3."""

    group: FactGroup
    name: str
    description: str
    unit: str | None = None

    def declared(self, source: FactSource | None) -> FactDeclaration:
        """The declaration of this fact by an adapter that has it from the given source."""
        return FactDeclaration(self.group, self.name, self.description, source, self.unit)


UNIT_SECONDS = "s"
UNIT_TOKENS = "tokens"

RESERVED_FACTS: tuple[ReservedFact, ...] = (
    ReservedFact(FactGroup.MODEL, "digest", "The digest that identifies the build of the model."),
    ReservedFact(FactGroup.MODEL, "quantization", "The quantization of the model, as the server names it."),
    ReservedFact(FactGroup.MODEL, "context_length", "The context the model is loaded with.", UNIT_TOKENS),
    ReservedFact(FactGroup.MODEL, "context_length_max", "The largest context the model supports.", UNIT_TOKENS),
    ReservedFact(
        FactGroup.REQUEST,
        "options",
        "The options the adapter sent with the call, after merging the node's with the provider block's.",
    ),
    ReservedFact(FactGroup.METRICS, "duration_total_s", "The time the whole call took.", UNIT_SECONDS),
    ReservedFact(FactGroup.METRICS, "duration_load_s", "The time spent loading the model.", UNIT_SECONDS),
    ReservedFact(FactGroup.METRICS, "duration_prompt_s", "The time spent reading the prompt.", UNIT_SECONDS),
    ReservedFact(FactGroup.METRICS, "duration_generation_s", "The time spent generating the reply.", UNIT_SECONDS),
    ReservedFact(FactGroup.METRICS, "time_to_first_token_s", "The time until the first token arrived.", UNIT_SECONDS),
)
"""The reserved names. The list grows only by a decision, once two adapters report the same fact."""

_RESERVED_BY_KEY = {(fact.group, fact.name): fact for fact in RESERVED_FACTS}


def reserved_fact(group: FactGroup, name: str) -> ReservedFact:
    """The reserved fact of a group and a name, for an adapter declaring it."""
    try:
        return _RESERVED_BY_KEY[(group, name)]
    except KeyError as ex:
        raise WorkflowConfigurationError(f"'{group.value}.{name}' is not a reserved fact name.") from ex


def is_reserved_fact(group: FactGroup, name: str) -> bool:
    return (group, name) in _RESERVED_BY_KEY


def misdeclared_facts(declarations: tuple[FactDeclaration, ...]) -> list[str]:
    """What a set of declarations gets wrong, as sentences; empty when it is sound. See ADR 027 §3.

    A reserved name is declared only with its reserved unit, and a fact is declared once.
    """
    problems: list[str] = []
    seen: set[tuple[FactGroup, str]] = set()
    for declaration in declarations:
        label = f"{declaration.group.value}.{declaration.name}"
        if declaration.key in seen:
            problems.append(f"'{label}' is declared twice")
        seen.add(declaration.key)
        reserved = _RESERVED_BY_KEY.get(declaration.key)
        if reserved is not None and declaration.unit != reserved.unit:
            problems.append(
                f"'{label}' is a reserved name with the unit {reserved.unit!r}, declared with {declaration.unit!r}"
            )
    return problems


def undeclared_facts(
    declarations: tuple[FactDeclaration, ...], report: CallReport | None, check_source: bool = True
) -> list[str]:
    """The facts of a report its adapter did not declare, as sentences; empty when there are none.

    The engine records what an adapter reports and filters nothing at run time, so this is a check
    for the tests of an adapter, the shipped ones and an external author's alike. A fact reported
    from another source than the declared one is named too, unless the declaration leaves the source
    to the call. See ADR 027 §2.
    """
    if report is None:
        return []
    declared = {declaration.key: declaration for declaration in declarations}
    problems: list[str] = []
    for group in FactGroup:
        for name, fact in report.group(group).items():
            label = f"{group.value}.{name}"
            declaration = declared.get((group, name))
            if declaration is None:
                problems.append(f"'{label}' is reported and not declared")
            elif check_source and declaration.source is not None and fact.source is not declaration.source:
                problems.append(
                    f"'{label}' is reported from '{fact.source.value}' and declared from '{declaration.source.value}'"
                )
    return problems


@dataclass(frozen=True, slots=True)
class AnswerConstraint:
    """The constraint of one call: its level and, for ``SCHEMA``, the neutral JSON Schema. See ADR 024 §2.

    The schema is standard JSON Schema built by the core from the answer declaration; an adapter
    translates it into its protocol and never changes it in place.
    """

    level: ConstraintLevel
    schema: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        if self.level is ConstraintLevel.NONE:
            raise ValueError("A call that is not constrained carries no constraint, not one of level 'none'.")
        if (self.level is ConstraintLevel.SCHEMA) != (self.schema is not None):
            raise ValueError("A constraint carries a schema exactly when its level is 'schema'.")


@dataclass(frozen=True, slots=True)
class ProviderCall:
    """One model call as it crosses the adapter contract.

    ``options`` is opaque to the engine on purpose: temperature, token limits and anything else a
    provider understands travel through it unread, so a node stays universal and an adapter that
    does not know an option ignores it. See ADR 014 §1.

    ``constraint`` is what the server is asked to constrain the reply to, or None; an adapter that
    cannot translate it still performs the call and reports ``AppliedConstraint.NONE``. See ADR 024 §2.
    """

    prompt: str
    model: str
    options: MappingProxyType[str, object] = field(default_factory=lambda: MappingProxyType({}))
    constraint: AnswerConstraint | None = None


@dataclass(frozen=True, slots=True)
class ProviderReply:
    """What an adapter returns: the reply text, or a failure carrying one of the fixed classes.

    A failure is a value, not an exception, because the node that made the call routes on it like
    on any other node error. See ADR 001 and ADR 014 §5. ``constraint_applied`` reports what the
    adapter applied to the call, for a failure as for an answer. See ADR 024 §2. ``report`` is what
    the adapter reports about the call beyond that, None from an adapter that reports nothing. See
    ADR 027 §1.
    """

    text: str | None = None
    model: str | None = None
    usage: ProviderUsage | None = None
    error_class: ProviderErrorClass | None = None
    message: str | None = None
    constraint_applied: AppliedConstraint = AppliedConstraint.NONE
    report: CallReport | None = None

    @classmethod
    def answer(
        cls,
        text: str,
        model: str | None = None,
        usage: ProviderUsage | None = None,
        constraint_applied: AppliedConstraint = AppliedConstraint.NONE,
        report: CallReport | None = None,
    ) -> ProviderReply:
        return cls(text=text, model=model, usage=usage, constraint_applied=constraint_applied, report=report)

    @classmethod
    def failure(
        cls,
        error_class: ProviderErrorClass,
        message: str,
        model: str | None = None,
        usage: ProviderUsage | None = None,
        constraint_applied: AppliedConstraint = AppliedConstraint.NONE,
        report: CallReport | None = None,
    ) -> ProviderReply:
        return cls(
            model=model,
            usage=usage,
            error_class=error_class,
            message=message,
            constraint_applied=constraint_applied,
            report=report,
        )

    @property
    def failed(self) -> bool:
        return self.error_class is not None


def _optional_text(name: str, data: Mapping[str, object], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise WorkflowConfigurationError(f"Provider '{name}': '{key}' must be a string.")
    return value


@dataclass(frozen=True, slots=True)
class ProviderSettings:
    """The configured seat of one provider name: which adapter answers for it and how. See ADR 014 §3.

    The credential is present as the *name* of an environment variable and is read at call time, so
    no secret is held in the configuration, in this object or in its repr. ``options`` carries what
    only the named adapter understands - a request timeout, a keep-alive - by the same rule that
    keeps call options opaque.
    """

    name: str
    adapter: str
    base_url: str | None = None
    model: str | None = None
    api_key_env: str | None = None
    options: MappingProxyType[str, object] = field(default_factory=lambda: MappingProxyType({}))

    def credential(self) -> str | None:
        """The credential as the environment holds it now, or None when unset or not declared."""
        if self.api_key_env is None:
            return None
        return os.environ.get(self.api_key_env) or None

    @classmethod
    def from_dict(cls, name: str, data: Mapping[str, object]) -> ProviderSettings:
        """Read one block of the ``providers`` section, refusing anything it does not define.

        An unknown key is refused rather than ignored: adapter-specific settings have their own
        place under ``options``, so a key beside the five is a typo, and a silently ignored typo in
        a provider block is found at the first model call instead of at load.
        """
        unknown = sorted(key for key in data if key not in PROVIDER_KEYS)
        if unknown:
            raise WorkflowConfigurationError(
                f"Provider '{name}' declares unknown keys: {', '.join(unknown)}. "
                f"Known keys: {', '.join(PROVIDER_KEYS)}; adapter-specific settings go under '{OPTIONS_KEY}'."
            )
        adapter = data.get(ADAPTER_KEY)
        if not isinstance(adapter, str) or not adapter:
            raise WorkflowConfigurationError(f"Provider '{name}' must declare '{ADAPTER_KEY}' as a non-empty string.")
        options = data.get(OPTIONS_KEY, {})
        if not isinstance(options, dict):
            raise WorkflowConfigurationError(f"Provider '{name}': '{OPTIONS_KEY}' must be an object.")
        return cls(
            name=name,
            adapter=adapter,
            base_url=_optional_text(name, data, BASE_URL_KEY),
            model=_optional_text(name, data, MODEL_KEY),
            api_key_env=_optional_text(name, data, API_KEY_ENV_KEY),
            options=MappingProxyType(dict(options)),
        )

    def to_dict(self) -> dict[str, object]:
        """The block as the configuration file holds it - the credential by name, never by value."""
        return {
            ADAPTER_KEY: self.adapter,
            BASE_URL_KEY: self.base_url,
            MODEL_KEY: self.model,
            API_KEY_ENV_KEY: self.api_key_env,
            OPTIONS_KEY: dict(self.options),
        }


class BaseProvider(ABC):
    """A registered provider adapter, seated once per configured provider name in a process.

    An adapter is a class rather than a plain callable because it is allowed to remember what a
    provider is holding for it - which model a local server currently has resident - and to decide
    from that whether the next call needs a load, a swap or nothing. That memory is a cache of a
    fact that lives outside the process: a fresh process knows nothing, so an adapter must work
    when its state is empty and must never treat it as the truth.
    """

    PROVIDER_TYPE: ClassVar[str]
    CONSTRAINT_LEVELS: ClassVar[frozenset[ConstraintLevel]] = frozenset()
    """The levels this adapter translates into its protocol, shown on its help surface. See ADR 024 §2."""
    REPORTED_FACTS: ClassVar[tuple[FactDeclaration, ...]] = ()
    """The facts this adapter may report about a call, shown on its help surface. A subclass that
    reports more extends its parent's. See ADR 027 §2."""

    def __init__(self, settings: ProviderSettings) -> None:
        self.settings = settings

    @property
    def name(self) -> str:
        """The configured provider name this instance answers for, not the adapter's own name."""
        return self.settings.name

    def resolve_model(self, model: str | None) -> str | None:
        """The model of a call: what the node asked for, or the configured default. See ADR 014 §1."""
        return model or self.settings.model

    @abstractmethod
    def complete(self, call: ProviderCall) -> ProviderReply:
        """Perform one call and return its reply or its classified failure."""

    def finalize(self, reason: FinalizeReason) -> None:
        """Release what this adapter holds, after a run reached the given outcome.

        The default does nothing: an adapter that holds nothing needs no code, and one that does
        overrides this. It is called for every outcome of every run, so it must not fail a run.
        """
        return None
