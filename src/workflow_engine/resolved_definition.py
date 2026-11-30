"""The resolved definition of a process: what the engine runs, in a published, versioned form. See ADR 025.

A definition file is not the process. The engine fills what the file leaves out and expands the
``validators`` shorthand, so the same file can describe another process after the engine changed.
The form built here states the process as the engine built it, and its hash is the identity of that
process: two runs with one hash ran the same nodes with the same effective parameters, the same
transitions and the same files.

The form is built from the definition and from the built nodes, never from what a storage backend
keeps, so it is the same on every backend.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.metadata
import json
import sys
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit
from urllib.request import url2pathname

from workflow_engine.exceptions import WorkflowConfigurationError
from workflow_engine.models.workflow import WorkflowModel
from workflow_engine.registry.action_registry import ACTION_REGISTRY
from workflow_engine.registry.function_registry import (
    FUNCTION_NAME_KEY,
    FUNCTION_PARAMETERS_KEY,
    BaseRegisteredFunction,
    RegisteredFunctionExecutor,
)
from workflow_engine.registry.type_registry import find_codec_by_type_name
from workflow_engine.tools import render_value_as_text
from workflow_engine.transition.base import EndTarget, FailTarget, NodeTarget, Transition
from workflow_engine.transition.guards import BaseGuard, FunctionGuard, GroupGuard
from workflow_engine.workflow import WorkflowNode

FORM_VERSION: Final[str] = "1"

PARAMETERS_BUILT: Final[str] = "built"
PARAMETERS_WRITTEN: Final[str] = "written"

FILE_HASHED: Final[str] = "hashed"
FILE_REFERENCE: Final[str] = "reference"
FILE_MISSING: Final[str] = "missing"
FILE_UNRESOLVED: Final[str] = "unresolved"

COMPONENT_ACTION: Final[str] = "action"
COMPONENT_FUNCTION: Final[str] = "function"
COMPONENT_VALIDATOR: Final[str] = "validator"
COMPONENT_CODEC: Final[str] = "codec"

_CORE_PACKAGE: Final[str] = "workflow_engine"
_REFERENCE_PREFIXES: Final[tuple[str, ...]] = ("param.", "output.", "artifact.")


class DefinitionNotResolvedError(WorkflowConfigurationError):
    """A definition that does not build has no resolved definition. See ADR 025 §2.

    ``errors`` are the configuration errors a run of the definition would have reported.
    """

    def __init__(self, errors: Mapping[str, str]) -> None:
        self.errors = dict(errors)
        super().__init__(
            "The workflow definition does not build: " + "; ".join(f"{key}: {value}" for key, value in errors.items())
        )


def _json_form(value: object) -> object:
    """A value in the form the document carries: JSON as it is, anything else as the text of ADR 016.

    Parameters written in a definition are JSON already. A default of a function signature may be a
    path or another typed value, which the single rendering rule turns into text.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {str(key): _json_form(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_form(item) for item in value]
    return render_value_as_text(value)


def _function_configuration(executor: RegisteredFunctionExecutor) -> dict[str, object]:
    return {
        FUNCTION_NAME_KEY: executor.registered_function.name,
        FUNCTION_PARAMETERS_KEY: _json_form(executor.effective_parameters()),
    }


def _place(parameters: dict[str, object], path: str, configuration: dict[str, object]) -> None:
    """Put the configuration of a function where the parameters of the action select it."""
    target = parameters
    if path:
        for key in path.split("."):
            nested = target.get(key)
            if not isinstance(nested, dict):
                nested = {}
                target[key] = nested
            target = nested
    target.update(configuration)


def _parameters(node: WorkflowNode, written: Mapping[str, object]) -> tuple[dict[str, object], str]:
    """The effective parameters of a node and whether the built action stated them. See ADR 025 §2."""
    stated = node.action.effective_parameters()
    if stated is None:
        return _json_form(copy.deepcopy(dict(written))), PARAMETERS_WRITTEN
    parameters = _json_form(stated)
    for path, executor in node.action.function_executors().items():
        _place(parameters, path, _function_configuration(executor))
    return parameters, PARAMETERS_BUILT


def _target(transition: Transition) -> dict[str, object]:
    target = transition.target
    if isinstance(target, NodeTarget):
        return {"kind": "node", "target": target.node_id}
    if isinstance(target, FailTarget):
        return {"kind": "fail", "target": target.code}
    if isinstance(target, EndTarget):
        return {"kind": "end", "target": None}
    raise WorkflowConfigurationError(f"Unknown transition target: {target!r}")


def _transitions(node: WorkflowNode) -> list[dict[str, object]]:
    return [
        {
            "origin": transition.origin,
            "guard": None if transition.guard is None else _json_form(transition.guard.describe()),
            "attempts": transition.attempts,
            **_target(transition),
        }
        for transition in node.transitions
    ]


def _is_reference(value: str) -> bool:
    return value.startswith(_REFERENCE_PREFIXES) or "${" in value


def _file_entry(node_id: str, parameter: str, value: str, definition_dir: Path | None) -> dict[str, object]:
    """One file a parameter names, with the hash of its content where it can be read now."""
    entry: dict[str, object] = {"node_id": node_id, "parameter": parameter, "path": value, "sha256": None}
    if _is_reference(value):
        return {**entry, "status": FILE_REFERENCE}
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        if definition_dir is None:
            return {**entry, "status": FILE_UNRESOLVED}
        candidate = definition_dir / candidate
    try:
        content = candidate.read_bytes()
    except OSError:
        return {**entry, "status": FILE_MISSING}
    try:
        # The text as a function reads it, so one file has one hash whatever line ends its checkout has.
        content = candidate.read_text(encoding="utf-8-sig").encode("utf-8")
    except UnicodeDecodeError:
        # Not text: the bytes already read are what the file is.
        pass
    except OSError:
        return {**entry, "status": FILE_MISSING}
    return {**entry, "status": FILE_HASHED, "sha256": hashlib.sha256(content).hexdigest()}


def _files(node: WorkflowNode, definition_dir: Path | None) -> list[dict[str, object]]:
    entries: list[dict[str, object]] = []
    for path, executor in node.action.function_executors().items():
        effective = executor.effective_parameters()
        for name in executor.definition_file_parameters():
            value = effective.get(name)
            if isinstance(value, str) and value:
                prefix = f"{path}." if path else ""
                parameter = f"{prefix}{FUNCTION_PARAMETERS_KEY}.{name}"
                entries.append(_file_entry(node.id, parameter, value, definition_dir))
    return entries


def _node(node: WorkflowNode, written: Mapping[str, object]) -> dict[str, object]:
    parameters, source = _parameters(node, written)
    return {
        "id": node.id,
        "action": node.config.action_type,
        "parameters": parameters,
        "parameters_source": source,
        "save_as": node.config.save_as,
        "max_attempts": node.config.max_attempts,
        "max_visits": node.config.max_visits,
        "transitions": _transitions(node),
    }


def _direct_url(distribution: importlib.metadata.Distribution) -> dict[str, object]:
    """What an installer recorded about where a distribution was installed from, or nothing."""
    try:
        data = json.loads(distribution.read_text("direct_url.json") or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _revision(distribution: importlib.metadata.Distribution) -> str | None:
    """The revision an installer recorded for an installation from a version control address."""
    vcs_info = _direct_url(distribution).get("vcs_info")
    commit = vcs_info.get("commit_id") if isinstance(vcs_info, dict) else None
    return commit if isinstance(commit, str) else None


@cache
def _packages_distributions() -> Mapping[str, list[str]]:
    return importlib.metadata.packages_distributions()


@cache
def _editable_roots() -> tuple[tuple[Path, str], ...]:
    """The source directories of the distributions installed in place, each with its distribution.

    An installation in place lists no package of its own, so the package index does not know which
    distribution a module of it belongs to; the directory the installer recorded does.
    """
    roots: list[tuple[Path, str]] = []
    for distribution in importlib.metadata.distributions():
        direct_url = _direct_url(distribution)
        dir_info = direct_url.get("dir_info")
        url = direct_url.get("url")
        if isinstance(dir_info, dict) and dir_info.get("editable") and isinstance(url, str):
            root = Path(url2pathname(urlsplit(url).path)).resolve()
            roots.append((root, distribution.metadata["Name"]))
    return tuple(roots)


def _distribution_name(module: str) -> str | None:
    names = _packages_distributions().get(module.split(".")[0])
    if names:
        return names[0]
    module_file = getattr(sys.modules.get(module), "__file__", None)
    if module_file is None:
        return None
    location = Path(module_file).resolve()
    for root, name in _editable_roots():
        if location.is_relative_to(root):
            return name
    return None


def _distribution(module: str | None) -> dict[str, object] | None:
    """The distribution a module belongs to, or None for a module no installed distribution provides."""
    name = _distribution_name(module) if module else None
    if name is None:
        return None
    try:
        distribution = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return None
    return {"name": name, "version": distribution.version, "revision": _revision(distribution)}


def _component(kind: str, name: str, module: str | None) -> dict[str, object]:
    core = module is not None and (module == _CORE_PACKAGE or module.startswith(f"{_CORE_PACKAGE}."))
    return {
        "kind": kind,
        "name": name,
        "source": "core" if core else "external",
        "module": module,
        "distribution": _distribution(module),
    }


def _function_component(kind: str, function: BaseRegisteredFunction) -> dict[str, object]:
    return _component(kind, function.name, getattr(function.function, "__module__", None))


def _guard_components(guard: BaseGuard | None) -> list[dict[str, object]]:
    if isinstance(guard, FunctionGuard):
        return [_function_component(COMPONENT_VALIDATOR, guard.registered_validator.registered_function)]
    if isinstance(guard, GroupGuard):
        return [component for member in guard.guards for component in _guard_components(member)]
    return []


def _codec_component(type_name: str | None) -> list[dict[str, object]]:
    codec = find_codec_by_type_name(type_name) if type_name else None
    if codec is None:
        return []
    return [_component(COMPONENT_CODEC, codec.type_name(), getattr(codec, "__module__", None))]


def _components(workflow: WorkflowModel, nodes: Mapping[str, WorkflowNode]) -> list[dict[str, object]]:
    """Every registered component the definition names, once, in a stable order."""
    found: list[dict[str, object]] = []
    for declaration in workflow.inputs:
        found += _codec_component(declaration.type)
    for node in nodes.values():
        action_class = ACTION_REGISTRY.get(node.config.action_type)
        found.append(_component(COMPONENT_ACTION, node.config.action_type, getattr(action_class, "__module__", None)))
        for executor in node.action.function_executors().values():
            found.append(_function_component(COMPONENT_FUNCTION, executor.registered_function))
        # The answer declaration of an interactive or a model node names codecs the way inputs do.
        for declaration in getattr(node.action, "declarations", ()):
            found += _codec_component(declaration.type)
        for transition in node.transitions:
            found += _guard_components(transition.guard)
    unique = {(component["kind"], component["name"]): component for component in found}
    return [unique[key] for key in sorted(unique)]


def canonical_json(value: object) -> bytes:
    """The canonical JSON a hash is taken over: UTF-8, keys sorted, no insignificant whitespace."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def build_resolved_definition(
    workflow: WorkflowModel, nodes: Mapping[str, WorkflowNode], definition_dir: Path | None
) -> dict[str, object]:
    """The resolved definition of a built workflow. See ADR 025 §1.

    ``workflow`` is the definition as written: a build writes into the configuration it is handed,
    so the parameters reported as written are read from a copy no build has touched. ``nodes`` are
    the nodes the engine built from it, and ``definition_dir`` is where the files it names resolve.
    """
    written = {node.id: node.action_parameters for node in workflow.nodes}
    ordered = [nodes[node.id] for node in workflow.nodes if node.id in nodes]
    process: dict[str, object] = {
        "schema_version": workflow.schema_version,
        "flow_id": workflow.flow_id,
        "start_node_id": workflow.start_node_id,
        "inputs": [declaration.to_dict() for declaration in workflow.inputs],
        "deliverables": list(workflow.deliverables),
        "nodes": [_node(node, written[node.id]) for node in ordered],
        "files": [entry for node in ordered for entry in _files(node, definition_dir)],
    }
    return {
        "form_version": FORM_VERSION,
        "hash": hashlib.sha256(canonical_json(process)).hexdigest(),
        "process": process,
        "components": _components(workflow, nodes),
    }
