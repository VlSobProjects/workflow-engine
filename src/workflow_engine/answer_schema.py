"""The shape of an expected answer, built from its declaration. See ADR 024 §3 and ADR 014 §7.

The one answer-shape generator ADR 014 §7 requires: the ADR 013 declaration and the form of value
each codec declares go in, a neutral JSON Schema comes out. Its first consumer is the constraint an
``llm`` node passes to its adapter; a prompt that ever needs to state the answer's shape consumes this
module rather than a second assembly.

The schema never says more than the binding accepts, so the level of a constraint and the server
behind it change how reliable a reply is, never what it means. It carries no ``description``: whether
a server shows the schema to the model differs by server, so the prompt stays the model's only
instruction on every one.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Sequence

from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.models.workflow import InputDeclaration
from workflow_engine.registry.type_registry import resolve_codec_by_type_name


def _value_form(declaration: InputDeclaration) -> dict[str, object]:
    """The form of one declared value: any value when untyped, else the form its codec declares.

    A codec whose form cannot be produced - its method raises, or returns what is not a JSON object -
    is a configuration error, so it surfaces when the node is built and never fails a run.
    """
    if declaration.type is None:
        return {}
    codec = resolve_codec_by_type_name(declaration.type)
    try:
        form = codec.json_schema()
        if not isinstance(form, dict):
            raise TypeError(f"expected a dict, got {type(form).__name__}")
        json.dumps(form)
    except Exception as exc:  # a codec may be external code, and any failure of it is the same error
        raise WorkflowConfigurationError(
            f"Declared name '{declaration.name}': codec '{declaration.type}' cannot give the form of its value: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    return copy.deepcopy(form)


def answer_schema(declarations: Sequence[InputDeclaration]) -> dict[str, object]:
    """The neutral JSON Schema of an answer: one property per declared name, none undeclared.

    The required names are listed in declaration order. A declaration with no names gives the schema
    of an empty object, exactly what its binding accepts. See ADR 024 §1 and §3.
    """
    return {
        "type": "object",
        "properties": {declaration.name: _value_form(declaration) for declaration in declarations},
        "required": [declaration.name for declaration in declarations if declaration.required],
        "additionalProperties": False,
    }
