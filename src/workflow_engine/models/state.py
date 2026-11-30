from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal, final

from workflow_engine.exceptions import (
    ArtifactNotFoundError,
    ArtifactPathError,
    StateLoadError,
    StateLoadParameterError,
    WorkflowParameterError,
    WorkflowRuntimeError,
)
from workflow_engine.output import ActionNodeOutput, ParamWrite, WorkflowArtifact, WriteParamMode
from workflow_engine.registry.type_registry import (
    Codec,
    convert_from_dict,
    find_codec,
)
from workflow_engine.tools import (
    check_param_type,
    parameter_from_dict,
    parameter_from_dict_default,
    parameter_from_dict_optional,
)

PARAM_OVERWRITE_FORBIDDEN = "param_overwrite_forbidden"
ARTIFACT_OVERWRITE = "artifact_overwritten"
ARTIFACT_PATH_CONFLICT = "artifact_path_conflict"
ARTIFACT_NOT_FOUND = "artifact_not_found"
INVALID_WRITE_MODE = "invalid_write_mode"
PARAM_TYPE_MISMATCH = "param_type_mismatch"

ARTIFACTS_DIR = "artifacts"


class WorkflowStatusCode(Enum):
    COMPLETED = "completed"
    PAUSED = "paused"
    FAILED = "failed"


class SessionEventCode(Enum):
    SESSION_CREATED = "session_created"
    WORKFLOW_STARTED = "workflow_started"
    OPERATOR_LIMIT_UPDATED = "operator_limit_updated"
    INPUTS_SET = "inputs_set"
    INTERACTIVE_ANSWERED = "interactive_answered"
    WORKFLOW_RESUMED = "workflow_resumed"
    WORKFLOW_SETUP_FAILED = "workflow_setup_failed"
    DEFINITION_RESOLUTION_CHANGED = "definition_resolution_changed"
    WORKFLOW_PAUSED_LIMIT = "workflow_paused_limit"
    WORKFLOW_PAUSED_INTERACTIVE = "workflow_paused_interactive"
    WORKFLOW_PAUSED_SAFETY_LIMIT = "workflow_paused_safety_limit"
    WORKFLOW_COMPLETED = "workflow_completed"
    WORKFLOW_FAILED = "workflow_failed"
    DELIVERABLE_MISSING = "deliverable_missing"
    ARTIFACT_EXPORT_FAILED = "artifact_export_failed"
    ARTIFACTS_EXPORTED = "artifacts_exported"


OPERATOR_CODES = (
    SessionEventCode.SESSION_CREATED,
    SessionEventCode.OPERATOR_LIMIT_UPDATED,
    SessionEventCode.INPUTS_SET,
    SessionEventCode.INTERACTIVE_ANSWERED,
    SessionEventCode.WORKFLOW_RESUMED,
    SessionEventCode.WORKFLOW_STARTED,
)

ENGINE_CODES = (
    SessionEventCode.WORKFLOW_SETUP_FAILED,
    SessionEventCode.DEFINITION_RESOLUTION_CHANGED,
    SessionEventCode.WORKFLOW_PAUSED_LIMIT,
    SessionEventCode.WORKFLOW_PAUSED_SAFETY_LIMIT,
    SessionEventCode.WORKFLOW_PAUSED_INTERACTIVE,
    SessionEventCode.WORKFLOW_COMPLETED,
    SessionEventCode.WORKFLOW_FAILED,
    SessionEventCode.DELIVERABLE_MISSING,
    SessionEventCode.ARTIFACT_EXPORT_FAILED,
    SessionEventCode.ARTIFACTS_EXPORTED,
)


@dataclass(frozen=True, slots=True)
class SessionEvent:
    timestamp: datetime
    code: SessionEventCode
    actor: Literal["engine", "operator"]
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    details: dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> SessionEvent:
        event_id = parameter_from_dict(data, "event_id", str)
        actor = "engine" if parameter_from_dict(data, "actor", str) == "engine" else None
        if actor is None:
            actor = "operator" if parameter_from_dict(data, "actor", str) == "operator" else None
        if actor is None:
            raise StateLoadParameterError(
                current_node="ANY",
                parameter_name="SessionEvent.actor",
                message=f"Session Event: {event_id} Invalid actor value: {parameter_from_dict(data, 'actor', str)}, "
                f"allowed values: ('engine', 'operator')",
            )
        return cls(
            timestamp=datetime.fromisoformat(parameter_from_dict(data, "timestamp", str)),
            code=SessionEventCode(parameter_from_dict(data, "code", str)),
            actor=actor,
            event_id=event_id,
            details=parameter_from_dict_optional(data, "details", dict) or {},
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "code": self.code.value,
            "actor": self.actor,
            "event_id": self.event_id,
            "details": self.details,
        }

    @classmethod
    def operator_event(cls, code: SessionEventCode, details: dict[str, object] | None = None) -> SessionEvent:
        if code not in OPERATOR_CODES:
            raise WorkflowRuntimeError(
                f"{code} is not a valid session event code for operator. valid codes: {OPERATOR_CODES} "
            )
        return cls(timestamp=datetime.now(tz=UTC), code=code, actor="operator", details=details or {})

    @classmethod
    def engine_event(cls, code: SessionEventCode, details: dict[str, object] | None = None) -> SessionEvent:
        if code not in ENGINE_CODES:
            raise WorkflowRuntimeError(
                f"{code} is not a valid session event code for engine. valid codes: {ENGINE_CODES} "
            )
        return cls(timestamp=datetime.now(tz=UTC), code=code, actor="engine", details=details or {})


@dataclass(frozen=True)
class ArtifactEvent:
    code: str  # "artifact_overwritten"
    node_id: str
    logical_name: str
    relative_path: Path
    timestamp: datetime
    message: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ArtifactEvent:
        return cls(
            code=parameter_from_dict(data, "code", str),
            node_id=parameter_from_dict(data, "node_id", str),
            logical_name=parameter_from_dict(data, "logical_name", str),
            relative_path=Path(parameter_from_dict(data, "relative_path", str)),
            timestamp=datetime.fromisoformat(parameter_from_dict(data, "timestamp", str)),
            message=parameter_from_dict_optional(data, "message", str),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "node_id": self.node_id,
            "logical_name": self.logical_name,
            "relative_path": self.relative_path.as_posix(),
            "timestamp": self.timestamp.isoformat(),
            "message": self.message,
        }

    @classmethod
    def overwritten(cls, node_id, name: str, old: WorkflowArtifact, new: WorkflowArtifact) -> ArtifactEvent:
        return cls(
            code=ARTIFACT_OVERWRITE,
            node_id=node_id,
            logical_name=name,
            relative_path=new.relative_path,
            timestamp=new.created_at,
            message=f"Artifact '{name}' overwritten. "
            f"Old: {old.description if old.description else 'N/A'}, "
            f"New: {new.description if new.description else 'N/A'}",
        )

    @classmethod
    def path_conflict(
        cls, node_id, new_name: str, old_name: str, old: WorkflowArtifact, new: WorkflowArtifact
    ) -> ArtifactEvent:
        return cls(
            code=ARTIFACT_PATH_CONFLICT,
            node_id=node_id,
            logical_name=new_name,
            relative_path=new.relative_path,
            timestamp=new.created_at,
            message=f"Artifact 'path conflict with. "
            f"Old - '{old_name}': {old.description if old.description else 'N/A'}, "
            f"New - '{new_name}': {new.description if new.description else 'N/A'}",
        )


@dataclass(frozen=True, slots=True)
class GuardRecord:
    """One answer of one guard, as recorded in the state. See ADR 002."""

    name: str
    passed: bool

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "passed": self.passed}

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> GuardRecord:
        name = parameter_from_dict(data, "name", str)
        passed = parameter_from_dict(data, "passed", bool)
        return cls(name=name, passed=passed)

    @classmethod
    def from_list(cls, data: list) -> list[GuardRecord]:
        return [cls.from_dict(check_param_type("item", dict, item)) for item in data if item is not None]


class StateSource(ABC):
    @abstractmethod
    def load_state(self, session_id: str) -> StateModel:
        pass

    @abstractmethod
    def save_state(self, state: StateModel) -> None:
        pass


@dataclass
class ActionParameter:
    source_node_id: str
    name: str
    value: object
    codec: type[Codec]

    def __init__(self, source_node_id: str, name: str, value: object, codec: type[Codec]) -> None:
        if value is None:
            raise StateLoadParameterError(
                current_node=source_node_id, parameter_name=name, message="Value can't be None"
            )

        if not codec.can_decode(value):
            raise StateLoadParameterError(
                current_node=source_node_id,
                parameter_name=name,
                message=f"Value type {type(value).__name__} does not match codec {codec.python_type().__name__}",
            )
        self.source_node_id = source_node_id
        self.name = name
        self.value = value
        self.codec = codec

    @classmethod
    def create(cls, source_node_id: str, name: str, value: object) -> ActionParameter:
        return cls(source_node_id=source_node_id, name=name, value=value, codec=find_codec(value))

    def to_dict(self) -> dict[str, object]:
        return {
            "source_node_id": self.source_node_id,
            "name": self.name,
            "value": self.codec.convert_to_dict(self.value),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ActionParameter:
        source_node_id = parameter_from_dict(data, "source_node_id", str)
        name = parameter_from_dict(data, "name", str)
        value = parameter_from_dict(data, "value", object)
        value, codec = convert_from_dict(value)
        return cls(source_node_id=source_node_id, name=name, value=value, codec=codec)


@final
@dataclass(frozen=True, slots=True)
class StateReadOnlyView:
    _get_param_fn: Final[Callable[[str, object], object | None]]
    _get_output_fn: Final[Callable[[str], str | None]]
    _outputs_fn: Final[Callable[[], MappingProxyType[str, str]]]
    _set_parameters: Final[Callable[[dict[str, object], dict[str, object] | None], dict[str, object]]]
    _is_artifact_exist_by_name: Final[Callable[[str], bool]]
    _is_artifact_exist_by_path: Final[Callable[[Path], bool]]
    _get_status_code: Final[Callable[[], WorkflowStatusCode]]
    _get_last_event_code: Final[Callable[[], SessionEventCode]]
    _get_errors: Final[Callable[[], MappingProxyType[str, str]]]
    _get_parameters: Final[Callable[[], MappingProxyType[str, object]]]
    _get_artifacts: Final[Callable[[], dict[str, str]]]
    _get_artifacts_detail: Final[Callable[[], dict[str, dict[str, str]]]]
    _get_guard_results: Final[Callable[[], dict[str, list[dict[str, object]]]]]
    _list_parameters: Final[Callable[[], list[dict[str, str]]]]
    _get_parameter_envelope: Final[Callable[[str], dict[str, object] | None]]
    _get_session_events: Final[Callable[[], list[dict[str, object]]]]
    _visit_ordinals: Final[Callable[[str], tuple[int, int]]]

    timestamp: datetime
    work_dir: Path
    schema_version: str
    flow_id: str
    current_node_id: str
    session_id: str
    max_nodes_visited: int
    nodes_visited: int
    workflow_dir: Path | None

    error_code: str | None
    error_msg: str | None

    @classmethod
    def from_state(cls, state: StateModel) -> StateReadOnlyView:
        def get_param(name: str, default: object = None) -> object | None:
            value = state.get_param(name)
            if value is None:
                return default
            return deepcopy(value)

        def get_output(node_id: str) -> str | None:
            return state.outputs.get(node_id)

        def outputs() -> MappingProxyType[str, str]:
            return MappingProxyType(dict(state.outputs))

        def set_parameters(params: dict[str, object], options: dict[str, object] | None = None) -> dict[str, object]:
            return state.set_parameters(params, options)

        def is_artifact_exist_by_name(name: str) -> bool:
            return name in state.artifacts

        def is_artifact_exist_by_path(relative_path: Path) -> bool:
            return any(artifact.relative_path == relative_path for artifact in state.artifacts.values())

        def get_status_code() -> WorkflowStatusCode:
            return state.get_workflow_status_code()

        def get_last_event_code() -> SessionEventCode:
            return state.get_last_event_code()

        def get_errors() -> MappingProxyType[str, str]:
            return MappingProxyType(dict(state.errors))

        def get_parameters() -> MappingProxyType[str, object]:
            return MappingProxyType({param_name: deepcopy(param.value) for param_name, param in state.params.items()})

        def get_artifacts() -> dict[str, str]:
            return {name: artifact.relative_path.as_posix() for name, artifact in state.artifacts.items()}

        def get_artifacts_detail() -> dict[str, dict[str, str]]:
            root = state.work_dir / ARTIFACTS_DIR
            return {
                name: {
                    "path": (root / artifact.relative_path).resolve().as_posix(),
                    "description": artifact.description or "",
                }
                for name, artifact in state.artifacts.items()
            }

        def get_guard_results() -> dict[str, list[dict[str, object]]]:
            return {
                node_id: [record.to_dict() for record in records] for node_id, records in state.guard_results.items()
            }

        def list_parameters() -> list[dict[str, str]]:
            return [
                {"name": name, "type": param.codec.type_name(), "source_node": param.source_node_id}
                for name, param in state.params.items()
            ]

        def get_parameter_envelope(name: str) -> dict[str, object] | None:
            param = state.params.get(name)
            if param is None:
                return None
            return {
                "name": param.name,
                "source_node": param.source_node_id,
                "value": param.codec.convert_to_dict(param.value),
            }

        def get_session_events() -> list[dict[str, object]]:
            return [event.to_dict() for event in state.session_events]

        def visit_ordinals(node_id: str) -> tuple[int, int]:
            return state.visit_ordinals(node_id)

        return cls(
            get_param,
            get_output,
            outputs,
            set_parameters,
            is_artifact_exist_by_name,
            is_artifact_exist_by_path,
            get_status_code,
            get_last_event_code,
            get_errors,
            get_parameters,
            get_artifacts,
            get_artifacts_detail,
            get_guard_results,
            list_parameters,
            get_parameter_envelope,
            get_session_events,
            visit_ordinals,
            work_dir=state.work_dir,
            timestamp=state.timestamp,
            schema_version=state.schema_version,
            flow_id=state.flow_id,
            current_node_id=state.current_node_id,
            session_id=state.session_id,
            error_code=state.error_code,
            error_msg=state.error_msg,
            max_nodes_visited=state.max_nodes_visited,
            nodes_visited=state.nodes_visited,
            workflow_dir=state.workflow_dir,
        )

    def resolve_authored_path(self, path: str | Path) -> Path | None:
        """Resolve the path of an authored file, such as a template. See ADR 020 §3.

        An absolute path is used as written. A relative one resolves against the directory of the
        workflow definition file, so an author keeps a template beside the definition and the
        operator computes nothing; the directory is recorded in the state when the session is
        created. A session created before that record exists cannot resolve a relative path, and
        the caller reports it as its own error rather than guessing a base directory.
        """
        candidate = Path(path).expanduser()
        if candidate.is_absolute():
            return candidate
        if self.workflow_dir is None:
            return None
        return self.workflow_dir / candidate

    def get_param(self, name: str, default: object = None) -> object | None:
        return self._get_param_fn(name, default)

    def get_output(self, node_id: str) -> str | None:
        return self._get_output_fn(node_id)

    def outputs(self) -> dict[str, str]:
        return dict(self._outputs_fn())

    def set_parameters(self, params: dict[str, object], options: dict[str, object] | None = None) -> dict[str, object]:
        return self._set_parameters(params, options)

    def set_parameters_with_updater(
        self, updater: dict[str, object]
    ) -> Callable[[dict[str, object]], dict[str, object]]:
        return lambda parameters: self.set_parameters(parameters, updater)

    def get_work_dir(self) -> Path:
        return self.work_dir

    def is_artifact_exist_by_name(self, name: str) -> bool:
        return self._is_artifact_exist_by_name(name)

    def is_artifact_exist_by_path(self, relative_path: Path) -> bool:
        return self._is_artifact_exist_by_path(relative_path)

    def _resolve_artifact_path(self, path: str | Path) -> tuple[Path, Path]:
        artifacts_root = (self.work_dir / "artifacts").resolve()
        target = Path(path)
        absolute_path = target.resolve() if target.is_absolute() else (artifacts_root / target).resolve()
        try:
            relative_path = absolute_path.relative_to(artifacts_root)
        except ValueError as ex:
            raise ArtifactPathError(
                path=target.as_posix(),
                artifacts_root=artifacts_root.as_posix(),
                message="Artifact path must resolve inside work_dir/artifacts",
            ) from ex
        if relative_path == Path():
            raise ArtifactPathError(
                path=target.as_posix(),
                artifacts_root=artifacts_root.as_posix(),
                message="Artifact path points to artifacts root; file path expected",
            )
        return absolute_path, relative_path

    def get_artifacts_path(self) -> str:
        return (self.work_dir / "artifacts").resolve().absolute().as_posix()

    def get_artifact_absolute_path(self, path: str | Path) -> Path:
        absolute_path, _ = self._resolve_artifact_path(path)
        return absolute_path

    def get_artifact_relative_path(self, path: str | Path) -> Path:
        _, relative_path = self._resolve_artifact_path(path)
        return relative_path

    def get_workflow_status_code(self) -> WorkflowStatusCode:
        return self._get_status_code()

    def get_last_event_code(self) -> SessionEventCode:
        return self._get_last_event_code()

    def get_errors(self) -> dict[str, str]:
        return dict(self._get_errors())

    def get_parameters(self) -> dict[str, object]:
        return dict(self._get_parameters())

    def get_artifacts(self) -> dict[str, str]:
        return self._get_artifacts()

    def get_artifacts_detail(self) -> dict[str, dict[str, str]]:
        return self._get_artifacts_detail()

    def get_guard_results(self) -> dict[str, list[dict[str, object]]]:
        """The guard traces as persisted, the latest attempt per node. See ADR 018."""
        return self._get_guard_results()

    def list_parameters(self) -> list[dict[str, str]]:
        """The parameters of the run as name, codec type and writing node, without their values."""
        return self._list_parameters()

    def get_parameter_envelope(self, name: str) -> dict[str, object] | None:
        """One parameter as the state persists it: the codec envelope of the value, or None if unset."""
        return self._get_parameter_envelope(name)

    def get_session_events(self) -> list[dict[str, object]]:
        """The session event journal as persisted, in the order it was recorded."""
        return self._get_session_events()

    def visit_ordinals(self, node_id: str) -> tuple[int, int]:
        """The visit and the attempt the node is in, for an action that numbers what it produces."""
        return self._visit_ordinals(node_id)


@dataclass
class StateModel:
    """State model for a v2 questionnaire flow."""

    timestamp: datetime
    work_dir: Path
    schema_version: str
    flow_id: str
    current_node_id: str
    session_id: str
    error_code: str | None = field(default=None)
    error_msg: str | None = field(default=None)
    attempt_counters: dict[str, int] = field(default_factory=dict)  # validation retries
    visit_counters: dict[str, int] = field(default_factory=dict)  # loop safety
    outputs: dict[str, str] = field(default_factory=dict)  # normalized values
    errors: dict[str, str] = field(default_factory=dict)  # error messages
    params: dict[str, ActionParameter] = field(default_factory=dict)  # save_as results
    guard_results: dict[str, list[GuardRecord]] = field(default_factory=dict)  # latest attempt per node
    artifacts: dict[str, WorkflowArtifact] = field(default_factory=dict)
    artifact_events: list[ArtifactEvent] = field(default_factory=list)  # folder in workdir with files
    session_events: list[SessionEvent] = field(default_factory=list)
    max_nodes_visited: int = field(default=0)  # engine-managed params: _flow_budget (int)
    nodes_visited: int = field(default=0)  # engine-managed params: _nodes_visited (int)
    workflow_dir: Path | None = field(default=None)  # directory of the definition file, ADR 020

    def session_view(self) -> dict[str, object]:
        return {
            "work_dir": self.work_dir.as_posix(),
            "schema_version": self.schema_version,
            "flow_id": self.flow_id,
            "session_id": self.session_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> StateModel:
        params: dict[str, object] = {}
        try:
            params["timestamp"] = datetime.fromisoformat(parameter_from_dict(data, "timestamp", str))
            work_dir = Path(parameter_from_dict(data, "work_dir", str))
            if work_dir.is_dir():
                params["work_dir"] = work_dir.absolute()
            else:
                raise StateLoadError(parameter_name="work_dir", message=f"Invalid work_dir path: '{work_dir}'")

            params["schema_version"] = parameter_from_dict(data, "schema_version", str)
            params["session_id"] = parameter_from_dict(data, "session_id", str)
            params["flow_id"] = parameter_from_dict(data, "flow_id", str)
            params["current_node_id"] = parameter_from_dict(data, "current_node_id", str)
            params["error_code"] = parameter_from_dict_optional(data, "error_code", str)
            params["error_msg"] = parameter_from_dict_optional(data, "error_msg", str)
            params["attempt_counters"] = parameter_from_dict_default(data, "attempt_counters", dict, {})
            params["visit_counters"] = parameter_from_dict_default(data, "visit_counters", dict, {})
            params["outputs"] = parameter_from_dict_default(data, "outputs", dict, {})
            params["errors"] = parameter_from_dict_default(data, "errors", dict, {})
            params["params"] = {
                k: ActionParameter.from_dict(v)
                for k, v in parameter_from_dict_default(data, "params", dict, {}).items()
                if v is not None
            }
            params["artifact_events"] = [
                ArtifactEvent.from_dict(v)
                for v in parameter_from_dict_default(data, "artifact_events", list, [])
                if v is not None
            ]
            params["session_events"] = [
                SessionEvent.from_dict(v)
                for v in parameter_from_dict_default(data, "session_events", list, [])
                if v is not None
            ]
            guard_results = parameter_from_dict_default(data, "guard_results", dict, {})
            params["guard_results"] = {
                k: GuardRecord.from_list(parameter_from_dict_default(guard_results, str(k), list, []))
                for k in guard_results
            }
            params["artifacts"] = {
                k: WorkflowArtifact.from_dict(v)
                for k, v in parameter_from_dict_default(data, "artifacts", dict, {}).items()
                if v is not None
            }
            params["max_nodes_visited"] = parameter_from_dict_default(data, "max_nodes_visited", int, 0)
            params["nodes_visited"] = parameter_from_dict_default(data, "nodes_visited", int, 0)
            workflow_dir = parameter_from_dict_optional(data, "workflow_dir", str)
            params["workflow_dir"] = Path(workflow_dir) if workflow_dir else None
        except (ValueError, WorkflowParameterError) as e:
            raise StateLoadError(parameter_name="state", message=e.__repr__()) from e

        return cls(**params)

    def __post_init__(self):
        self.work_dir = self.work_dir.absolute()

    def set_parameters(
        self, parameters: dict[str, object], updater: dict[str, object] | None = None
    ) -> dict[str, object]:
        new_params = {name: self._resolve_reference(value) for name, value in parameters.items()}
        new_params.update(updater or {})
        return new_params

    def _resolve_reference(self, value: object) -> object:
        """Resolve a ``param.``/``output.``/``artifact.`` reference to its value.

        A non-string, or a string without one of the known prefixes, is returned unchanged. The
        three reference kinds share one prefix dispatch so a new kind is added in one place rather
        than by extending an if/elif chain. See ADR 011.
        """
        if not isinstance(value, str):
            return value
        parts = value.split(".")
        if len(parts) < 2:
            return value
        prefix, name = parts[0], parts[1]
        match prefix:
            case "param":
                if name in self.params:
                    return self.params[name].value
                raise StateLoadParameterError(
                    self.current_node_id, name, f"Parameter not found in params: {self.params}"
                )
            case "output":
                if name in self.outputs:
                    return self.outputs[name]
                raise StateLoadParameterError(
                    self.current_node_id, name, f"Parameter not found in output: {self.outputs}"
                )
            case "artifact":
                return self._resolve_artifact_reference(name)
            case _:
                return value

    def _resolve_artifact_reference(self, name: str) -> str:
        """Resolve ``artifact.<name>`` to the absolute POSIX path of the registered artifact.

        ``state.artifacts`` is the single source of truth: the path is rebuilt on every execution
        and never written into ``state.params``. An unregistered name is the node contract error
        ``artifact_not_found``. See ADR 011.
        """
        artifact = self.artifacts.get(name)
        if artifact is None:
            raise ArtifactNotFoundError(
                name=name,
                message=f"known artifacts: {sorted(self.artifacts)}",
            )
        return (self.work_dir / ARTIFACTS_DIR / artifact.relative_path).resolve().as_posix()

    def get_workflow_status_code(self):
        if len(self.session_events) == 0:
            raise WorkflowRuntimeError("Unexpected - No session events recorded, cannot determine workflow status code")
        last_event = self.session_events[-1]
        match last_event.code:
            case (
                SessionEventCode.WORKFLOW_COMPLETED
                # Export events are appended after workflow_completed, so a completed-and-exported
                # session must still derive COMPLETED from its last event. See ADR 011.
                | SessionEventCode.DELIVERABLE_MISSING
                | SessionEventCode.ARTIFACT_EXPORT_FAILED
                | SessionEventCode.ARTIFACTS_EXPORTED
            ):
                return WorkflowStatusCode.COMPLETED
            case (
                SessionEventCode.WORKFLOW_PAUSED_LIMIT
                | SessionEventCode.WORKFLOW_PAUSED_SAFETY_LIMIT
                | SessionEventCode.WORKFLOW_PAUSED_INTERACTIVE
                | SessionEventCode.INTERACTIVE_ANSWERED
                | SessionEventCode.WORKFLOW_STARTED
                | SessionEventCode.WORKFLOW_RESUMED
                | SessionEventCode.OPERATOR_LIMIT_UPDATED
                | SessionEventCode.INPUTS_SET
                | SessionEventCode.SESSION_CREATED
            ):
                return WorkflowStatusCode.PAUSED
            case SessionEventCode.WORKFLOW_FAILED | SessionEventCode.WORKFLOW_SETUP_FAILED:
                return WorkflowStatusCode.FAILED
            case _:
                raise WorkflowRuntimeError(
                    f"Unexpected session event code: {last_event.code}, cannot determine workflow status code"
                )

    def get_last_event_code(self) -> SessionEventCode:
        if len(self.session_events) == 0:
            raise WorkflowRuntimeError("Unexpected - No session events recorded, cannot determine last event code")
        return self.session_events[-1].code

    def is_max_node_exceeded(self) -> bool:
        return self.max_nodes_visited != 0 and self.nodes_visited >= self.max_nodes_visited

    def has_session_event(self, code: SessionEventCode) -> bool:
        return any(event.code == code for event in self.session_events)

    def record_session_event(self, event: SessionEvent) -> None:
        self.session_events.append(event)

    def set_parameters_with_updater(
        self, updater: dict[str, object]
    ) -> Callable[[dict[str, object]], dict[str, object]]:
        return lambda parameters: self.set_parameters(parameters, updater)

    def get_param[T](self, param_name: str, param_type: type[T] = object) -> T | None:
        if param_name in self.params:
            value = self.params[param_name].value
            if isinstance(value, param_type):
                return value
        return None

    def record_node_error(self, node_id: str, error_code: str, error_msg: str | None) -> None:
        """Record a node failure in the state without an action result behind it.

        A node that never ran has no ``ActionNodeOutput`` to carry its error, and the engine's entry
        checks produce exactly that kind of failure. Routing it through the normal write path would
        also count a visit the node never made, so the error is recorded on its own here and the
        counters stay untouched. See ADR 017 §1.
        """
        self.errors[node_id] = f"[{datetime.now(tz=UTC)}]({error_code}) {error_msg}"
        self.error_code = error_code
        self.error_msg = error_msg

    def _update_cur_node(self, curr_node_id: str, output: ActionNodeOutput | None, save_as: str | None) -> str | None:
        """Apply the output text of a finished node, returning the parameter name it was saved under.

        The name is returned because ``save_as`` writes a parameter without going through
        ``param_writes``, and a trail that did not name it would leave out the most common way a node
        produces a value. See ADR 021 §1.
        """
        if output:
            if output.output_text:
                self.outputs[curr_node_id] = output.output_text
            if output.error_code:
                self.record_node_error(curr_node_id, output.error_code, output.error_msg)
            else:
                self.outputs[curr_node_id] = output.output_text
                if save_as:
                    self.params[save_as] = ActionParameter.create(
                        source_node_id=curr_node_id, name=save_as, value=output.output_text
                    )
                    return save_as
        return None

    def visit_ordinals(self, node_id: str) -> tuple[int, int]:
        """Where the run stands in a node it has not left yet: the visit and the attempt in flight.

        The two ordinals of ADR 017 §4, read before the counters move. ``visit_counters`` count
        departures, so the visit in flight is the next one; attempts reset on departure, so the
        attempt in flight is the next one too. Everything that accounts for one visit — the journal
        event of an answer, the record of ADR 021, an audit artifact of the call — numbers it here,
        so the accounts of one visit can be laid side by side.
        """
        return self.visit_counters.get(node_id, 0) + 1, self.attempt_counters.get(node_id, 0) + 1

    def _update_stats(self, next_node_id: str | None, curr_node_id: str) -> None:
        if next_node_id and next_node_id == curr_node_id:
            # update attempt_counters
            self.attempt_counters[curr_node_id] = self.attempt_counters.get(curr_node_id, 0) + 1
        else:
            # reset attempt_counters and update visit_counters
            self.visit_counters[curr_node_id] = self.visit_counters.get(curr_node_id, 0) + 1
            self.attempt_counters[curr_node_id] = 0
            self.nodes_visited += 1
            if next_node_id:
                self.current_node_id = next_node_id

    def info(self) -> list[str]:
        info = [
            f"last node id: {self.current_node_id}, total visits: {self.nodes_visited}, "
            f"flow_budget: {self.max_nodes_visited}"
        ]
        info += [
            f"Stat: Total errors: {len(self.errors)}, "
            f"Total outputs: {len(self.outputs)}, "
            f"Total params: {len(self.params)}"
        ]
        if self.error_code or self.error_msg:
            info.append(
                f"Last error: {self.error_code if self.error_code else 'N/A'}"
                f"{f'- {self.error_msg}' if self.error_msg else ''}"
            )
        info.append("Attempts:")
        info += [f"{k}: {v}" for k, v in self.attempt_counters.items()]
        info.append("Visits:")
        info += [f"{k}: {v}" for k, v in self.visit_counters.items()]
        return info

    def info_errors(self) -> list[str]:
        if len(self.errors) == 0:
            return []
        errors = ["All errors in current workflow:"]
        return errors + [f"{k}: {v}" for k, v in self.errors.items()]

    def info_params(self) -> list[str]:
        if len(self.params) == 0:
            return []
        params = ["All parameters in current workflow:"]
        return params + [f"{k}: {v}" for k, v in self.params.items()]

    def info_outputs(self) -> list[str]:
        if len(self.outputs) == 0:
            return []
        outputs = ["All outputs in current workflow:"]
        return outputs + [f"{k}: {v}" for k, v in self.outputs.items()]

    def info_guards(self) -> list[str]:
        if len(self.guard_results) == 0:
            return []
        guards = ["Guard results of the last attempt of each node:"]
        for node_id, records in self.guard_results.items():
            guards += [f"{node_id}: {record.name} -> {record.passed}" for record in records]
        return guards

    def record_guards(self, node_id: str, records: list[GuardRecord]) -> None:
        """Keep the guard answers of the latest attempt of a node."""
        self.guard_results[node_id] = records

    def update(
        self, curr_node_id: str, save_as: str | None, output: ActionNodeOutput | None, next_node_id: str | None
    ) -> list[str]:
        """Apply everything one finished node produced, then move the position.

        The parameter writes are applied before ``_update_stats``, because that is what moves
        ``current_node_id`` to the next node: a value written afterwards would be recorded as
        produced by the node that has not run yet.

        The names of the writes that took hold are returned, in the order they were applied. A write
        refused mid-list stops the ones behind it, so the caller that records the visit can name what
        was applied instead of what was declared. See ADR 021 §1.
        """
        saved_as = self._update_cur_node(curr_node_id, output, save_as)
        applied: list[str] = [saved_as] if saved_as is not None else []
        if output is not None and len(output.param_writes) > 0:
            for param_name, param_write in output.param_writes.items():
                error = self._param_write(param_name, param_write, curr_node_id)
                if error is not None:
                    self.error_code, self.error_msg = error
                    output.error_code, output.error_msg = error
                    self.errors[curr_node_id] = f"[{self.error_code}] {self.error_msg}"
                    break
                applied.append(param_name)

        self._update_stats(next_node_id, curr_node_id)
        self._set_artifacts(output, curr_node_id)
        return applied

    def add_parameter(self, param_name: str, param_value: object):
        self.params[param_name] = ActionParameter.create(self.current_node_id, param_name, param_value)

    def _overwrite(self, param_name: str, value: object) -> None:
        """Give an existing parameter a new value, and the codec of that value when the old one cannot hold it.

        A parameter keeps its producer, and its codec while the new value is of the codec's type. A value
        of another type takes the codec a new parameter would get: kept under the old one, the state
        would be written with a value its codec cannot read back, and the session would fail to load —
        the case of 'set_param_from_deque' writing its 'on_empty' text over the last number it popped.
        """
        param = self.params[param_name]
        if value is None or param.codec.can_decode(value):
            param.value = value
        else:
            self.params[param_name] = ActionParameter(
                source_node_id=param.source_node_id, name=param_name, value=value, codec=find_codec(value)
            )

    def _param_write(self, param_name: str, param_write: ParamWrite, source_node_id: str) -> tuple[str, str] | None:
        """Apply one typed write to the bus, recording ``source_node_id`` as the producer of a new value.

        The producer is passed in rather than read from ``current_node_id``: a write is applied while the
        run is between two nodes, and an operator binding an input is not at a node at all. An existing
        parameter keeps the producer it was created with; only its value changes.
        """
        from workflow_engine.collection_param_handlers import MODIFY_GROUP, modify_param_object

        if param_name in self.params:
            if param_write.mode in MODIFY_GROUP:
                result = modify_param_object(
                    self.params[param_name].value, param_name, param_write.mode, param_write.value
                )
                if result.error_code is not None and result.error_msg is not None:
                    return result.error_code, result.error_msg
                else:
                    self.params[param_name].value = result.collection
            elif param_write.allow_overwrite or param_write.mode == WriteParamMode.REPLACE:
                self._overwrite(param_name, param_write.value)
            else:
                return (
                    PARAM_OVERWRITE_FORBIDDEN,
                    f"Cannot set parameter '{param_name}' with mode '{param_write.mode}' "
                    f"allow_overwrite={param_write.allow_overwrite}",
                )
        elif param_write.mode == WriteParamMode.SET:
            self.params[param_name] = ActionParameter.create(source_node_id, param_name, param_write.value)
        elif param_write.mode == WriteParamMode.REPLACE:
            return (
                INVALID_WRITE_MODE,
                f"Cannot replace parameter '{param_name}' parameter is not exist in workflow params' ",
            )
        else:
            return (
                INVALID_WRITE_MODE,
                f"Cannot modify '{param_name}' parameter mode: {param_write.mode} "
                "as it does not exist in workflow params' ",
            )

        return None

    def _get_artifact_by_path(self, relative_path: Path) -> tuple[str, WorkflowArtifact] | None:
        for artifact_name, artifact in self.artifacts.items():
            if artifact.relative_path.absolute() == relative_path.absolute():
                return artifact_name, artifact
        return None

    def _set_artifacts(self, output: ActionNodeOutput | None, source_node_id: str):
        """Register the artifacts of a finished node, attributing its events to that node.

        Like a parameter write, this runs after the position has moved, so the producing node is
        passed in rather than read from ``current_node_id``.
        """
        if output is not None and len(output.artifacts) > 0:
            for artifact_name, artifact in output.artifacts.items():
                if artifact_name in self.artifacts:
                    old_artifact = self.artifacts[artifact_name]
                    self.artifact_events.append(
                        ArtifactEvent.overwritten(source_node_id, artifact_name, old_artifact, artifact)
                    )
                else:
                    path_conflict_artifact = self._get_artifact_by_path(artifact.relative_path)

                    if path_conflict_artifact is not None:
                        self.artifacts.pop(path_conflict_artifact[0])
                        self.artifact_events.append(
                            ArtifactEvent.path_conflict(
                                source_node_id,
                                artifact_name,
                                path_conflict_artifact[0],
                                path_conflict_artifact[1],
                                artifact,
                            )
                        )
                self.artifacts[artifact_name] = artifact
