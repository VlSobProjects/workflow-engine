"""The `ollama` adapter: the chat call of the protocol, plus the facts of the model that answered.

A subclass of `openai_compatible` in the way `lmstudio` is one, and for the same reason: the parent
is named after a protocol no vendor owns, and the protocol has nothing to ask about a model. An
Ollama server answers that question on its own interface, so the adapter that knows the server is
the one that asks. See ADR 027 §4, and ADR 024 §4 for a subclass as the answer to one server.

It adds the lookup and nothing else. The call itself, its structured output and its failures are the
parent's; the server loads a model on the first call that names it and releases it by its own
keep-alive, and this adapter manages neither.
"""

from __future__ import annotations

from typing import ClassVar

from workflow_engine.providers.base_provider import FactDeclaration, ProviderCall, ProviderReply, ProviderSettings
from workflow_engine.registry.provider_registry import ProviderOperatorMetadata, register_provider
from workflow_engine_providers.ollama_facts import LOOKED_UP_FACTS, looked_up_model_facts, native_api_root
from workflow_engine_providers.openai_compatible import OpenAICompatibleProvider, with_report

ADAPTER_NAME = "ollama"

API_BASE_URL_OPTION = "api_base_url"


@register_provider(
    description="Calls the chat endpoint of an Ollama server and looks up the build of the model that answered.",
    provider_type=ADAPTER_NAME,
    notes=[
        "Everything about the call itself - the request and its structured output, the reply, the six "
        "error classes, the options and the time it reports - is the 'openai_compatible' adapter's; this "
        "one adds the facts of the model, which the protocol does not carry.",
        "'base_url' is required and is the '/v1' root of the server. The server's own interface is "
        f"derived from it, or declared as '{API_BASE_URL_OPTION}' in the provider block's 'options'.",
        "After an answered call the adapter asks the server for its running models and reports the "
        "digest, the quantization and the loaded context length of the one the call used, from the "
        "source 'lookup'. The answer is kept per model for the life of the process; a resumed session "
        "asks again.",
        "The lookup follows the call, so a model replaced between the two is reported in place of the one "
        "that answered: the source 'lookup' is what tells a reader the fact is not tied to the call.",
        "A lookup that fails never fails the call: its facts are absent from the report.",
    ],
    metadata=ProviderOperatorMetadata(
        description=(
            "Speaks the OpenAI-compatible chat protocol of an Ollama server and, beside it, reads the "
            "server's list of running models to tell which build of a model answered: a tag pulled "
            "again points the same name at another model, and only the digest tells the two apart."
        ),
        configuration_keys=("adapter", "base_url", "model", "api_key_env", "options", API_BASE_URL_OPTION),
    ),
)
class OllamaProvider(OpenAICompatibleProvider):
    """The protocol adapter for an Ollama server, reporting the build of the model that answered."""

    REPORTED_FACTS: ClassVar[tuple[FactDeclaration, ...]] = (*OpenAICompatibleProvider.REPORTED_FACTS, *LOOKED_UP_FACTS)

    def __init__(self, settings: ProviderSettings) -> None:
        super().__init__(settings)
        self.api_base_url = native_api_root(settings.base_url, settings.options.get(API_BASE_URL_OPTION))

    def complete(self, call: ProviderCall) -> ProviderReply:
        """Perform the inherited call, then look up the model it used. See ADR 027 §4.

        Only an answered call is followed by a lookup: a failed call has no model that answered. The
        model asked about is the one the server named in its reply, which is the name it lists.
        """
        reply = super().complete(call)
        if reply.failed:
            return reply
        facts = looked_up_model_facts(
            self.api_base_url, reply.model or call.model, self.settings.credential(), self._timeout(call.options)
        )
        return with_report(reply, facts)
