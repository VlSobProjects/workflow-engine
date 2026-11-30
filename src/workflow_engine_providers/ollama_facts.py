"""The facts of a model an Ollama server tells in a request beside the call. See ADR 027 §4.

Shared by the two adapters that speak to an Ollama server, `ollama` and `ollama_systemone`: neither
endpoint they call states which build of a model answered, and both servers are the same server, so
the lookup is one piece of code and one cache.

The lookup reads the list of running models after the call. That list is the nearest the native
interface comes to the model that answered: it carries the digest of what is in memory, its
quantization and the context it is loaded with. The catalogue of pulled models carries the digest
too, but of the tag as it stands now, which is not what answered if the tag was pulled again while
the old build stayed resident.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from workflow_engine.providers.base_provider import (
    CallReport,
    FactDeclaration,
    FactGroup,
    FactSource,
    ReportedFact,
    reserved_fact,
)

OPENAI_ROOT_SUFFIX = "/v1"
NATIVE_API_PATH = "api"
# Relative to the native API root, which already carries NATIVE_API_PATH.
RUNNING_PATH = "ps"

DEFAULT_TAG = "latest"
LOOKUP_TIMEOUT_SECONDS = 10.0
"""The longest a lookup may take. It follows a call that already succeeded, so it is never given the
call's own timeout: a listing that does not answer at once costs the facts, not the run."""

DIGEST_FACT = "digest"
QUANTIZATION_FACT = "quantization"
CONTEXT_LENGTH_FACT = "context_length"

LOOKED_UP_FACTS: tuple[FactDeclaration, ...] = (
    reserved_fact(FactGroup.MODEL, DIGEST_FACT).declared(FactSource.LOOKUP),
    reserved_fact(FactGroup.MODEL, QUANTIZATION_FACT).declared(FactSource.LOOKUP),
    reserved_fact(FactGroup.MODEL, CONTEXT_LENGTH_FACT).declared(FactSource.LOOKUP),
)
"""What an adapter over an Ollama server declares for the lookup."""

_FACTS: dict[tuple[str, str], CallReport] = {}
"""Per native API root and model, what the server told. Kept for the life of the process and no
longer: a resumed session is another process and asks again, because the model may have been
replaced in between. See ADR 027 §4."""


def reset_model_facts() -> None:
    """Forget what was looked up, so the next call of a model asks the server again."""
    _FACTS.clear()


def model_key(model: str) -> str:
    """One spelling for a model name, so a name without a tag matches what the server lists.

    The server resolves ``laya`` to ``laya:latest`` and lists the latter; comparing the two as given
    would miss the model the call just used.
    """
    return model if ":" in model.rsplit("/", 1)[-1] else f"{model}:{DEFAULT_TAG}"


def native_api_root(base_url: str | None, declared: object) -> str:
    """Where the server's own API lives, derived from the '/v1' root or declared."""
    if isinstance(declared, str) and declared:
        return declared.rstrip("/")
    root = (base_url or "").rstrip("/")
    if root.endswith(OPENAI_ROOT_SUFFIX):
        root = root[: -len(OPENAI_ROOT_SUFFIX)]
    return f"{root}/{NATIVE_API_PATH}"


def _running_models(api_base_url: str, credential: str | None, timeout: float) -> list[object] | None:
    """The list of running models, or None where the server could not be asked. Never raises."""
    request = urllib.request.Request(f"{api_base_url}/{RUNNING_PATH}", headers={"Accept": "application/json"})
    if credential is not None:
        request.add_header("Authorization", f"Bearer {credential}")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    entries = payload.get("models") if isinstance(payload, dict) else None
    return entries if isinstance(entries, list) else None


def facts_of_running_model(entries: list[object], model: str) -> CallReport | None:
    """The facts the list of running models states about one model, or None where it is not listed.

    A member the entry does not carry is a fact that is absent: nothing is taken from the name of the
    model, and a quantization is not read out of a tag.
    """
    key = model_key(model)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        names = {model_key(name) for name in (entry.get("name"), entry.get("model")) if isinstance(name, str) and name}
        if key not in names:
            continue
        facts: dict[str, ReportedFact] = {}
        digest = entry.get("digest")
        if isinstance(digest, str) and digest:
            facts[DIGEST_FACT] = ReportedFact(digest, FactSource.LOOKUP)
        details = entry.get("details")
        quantization = details.get("quantization_level") if isinstance(details, dict) else None
        if isinstance(quantization, str) and quantization:
            facts[QUANTIZATION_FACT] = ReportedFact(quantization, FactSource.LOOKUP)
        context_length = entry.get("context_length")
        if isinstance(context_length, int) and not isinstance(context_length, bool):
            facts[CONTEXT_LENGTH_FACT] = ReportedFact(context_length, FactSource.LOOKUP)
        return CallReport(model=facts)
    return None


def looked_up_model_facts(api_base_url: str, model: str, credential: str | None, timeout: float) -> CallReport | None:
    """The facts of the model a call just used, asked once per model and process. See ADR 027 §4.

    A lookup that fails, or a model the list does not carry, gives None and is not remembered, so the
    next call asks again; a failed lookup never fails the call it follows.
    """
    cache_key = (api_base_url, model_key(model))
    cached = _FACTS.get(cache_key)
    if cached is not None:
        return cached
    entries = _running_models(api_base_url, credential, min(timeout, LOOKUP_TIMEOUT_SECONDS))
    if entries is None:
        return None
    facts = facts_of_running_model(entries, model)
    if facts is not None:
        _FACTS[cache_key] = facts
    return facts
