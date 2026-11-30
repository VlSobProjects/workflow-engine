from dataclasses import dataclass, field
from enum import Enum

from workflow_engine.models.state import SessionEventCode, StateReadOnlyView, WorkflowStatusCode


class CommandName(Enum):
    INIT_NEW_SESSION = "init-new-session"
    RUN = "run"
    RESUME = "resume"
    SET_INPUT = "set-input"
    SET_LIMIT = "set-limit"
    SHOW_STATE = "show-state"
    LIST_PARAMETERS = "list-parameters"
    SHOW_PARAMETER = "show-parameter"
    SHOW_JOURNAL = "show-journal"
    SHOW_RECORDS = "show-records"
    SHOW_DEFINITION = "show-definition"
    SHOW_ENTRY_STATE = "show-entry-state"
    REPORT = "report"
    LIST_SESSIONS = "list-sessions"
    HELP_COMPONENTS = "help-components"
    HELP_COMPONENT = "help-component"
    EXPORT_ARTIFACT = "export-artifact"


class CommandStatus(Enum):
    COMPLETED = "completed"
    ERROR = "error"


INFO_COMMANDS = (
    CommandName.LIST_SESSIONS,
    CommandName.HELP_COMPONENTS,
    CommandName.HELP_COMPONENT,
    CommandName.SHOW_STATE,
    CommandName.LIST_PARAMETERS,
    CommandName.SHOW_PARAMETER,
    CommandName.SHOW_JOURNAL,
    CommandName.SHOW_RECORDS,
    CommandName.SHOW_DEFINITION,
    CommandName.SHOW_ENTRY_STATE,
    CommandName.REPORT,
    CommandName.SET_INPUT,
    CommandName.SET_LIMIT,
    CommandName.EXPORT_ARTIFACT,
)

# fields: command, session_id, command_status, workflow_status, event_code, message, errors, data;


@dataclass
class CommandResult:
    # `command` is None only when the command line was too malformed to name a known command.
    command: CommandName | None
    command_status: CommandStatus
    session_id: str | None = field(default=None)
    workflow_status: WorkflowStatusCode | None = field(default=None)
    event_code: SessionEventCode | None = field(default=None)
    message: str | None = field(default=None)
    errors: dict[str, str] | None = field(default=None)
    data: dict[str, object] | None = field(default_factory=dict)

    @classmethod
    def from_state(
        cls,
        command: CommandName,
        command_status: CommandStatus,
        state: StateReadOnlyView,
        message: str | None = None,
        full: bool = False,
    ) -> "CommandResult":
        """The envelope of a command that moves or reports the run. `full` is the ADR 018 `show-state` data."""
        return cls(
            command=command,
            command_status=command_status,
            workflow_status=state.get_workflow_status_code(),
            event_code=state.get_last_event_code(),
            session_id=state.session_id,
            message=message,
            errors=state.get_errors(),
            data=cls.get_data_from_state(state, full=full),
        )

    @staticmethod
    def get_data_from_state(state: StateReadOnlyView, full: bool) -> dict[str, object]:
        data: dict[str, object] = {
            "timestamp": state.timestamp.isoformat(),
            "flow_id": state.flow_id,
            "schema_version": state.schema_version,
            "work_dir": state.get_work_dir().as_posix(),
            "current_node": state.current_node_id,
            "max_nodes_visited": state.max_nodes_visited,
            "nodes_visited": state.nodes_visited,
        }
        # The state keeps the latest error of any node, a routed one included; the result names it only
        # for a failed workflow, the meaning the run report and exit code 3 give it.
        if state.get_workflow_status_code() is WorkflowStatusCode.FAILED:
            if state.error_code is not None:
                data["error_code"] = state.error_code
            if state.error_msg is not None:
                data["error_message"] = state.error_msg

        if full:
            # show-state is the state of the run and nothing else (ADR 018): the artifacts are bounded
            # by the workflow's declaration and the guard traces by construction, while the parameters,
            # the outputs and the declared inputs left for their own read surfaces. The artifacts keep
            # the stable artifacts_path and relative-path map next to the absolute path per artifact,
            # as ADR 011 shaped them.
            data.update(
                {
                    "guard_results": state.get_guard_results(),
                    "artifacts_path": state.get_artifacts_path(),
                    "artifacts": state.get_artifacts(),
                    "artifacts_absolute": state.get_artifacts_detail(),
                }
            )
        else:
            # Terminal run/resume additively surface each artifact by absolute path plus description.
            data["artifacts"] = state.get_artifacts_detail()
        return data
