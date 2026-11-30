import json
from typing import cast

from workflow_engine.cli.contract import CommandResult
from workflow_engine.tools import common_encoder, render_value_as_text


def command_result_encoder(obj):
    obj_common = common_encoder(obj)

    if obj_common is not None:
        return obj_common

    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def render_text(response: CommandResult) -> str:
    command = response.command.value if response.command is not None else "unknown"
    resp_list = [f"Command: {command}", f"Status: {response.command_status.value}"]
    if response.workflow_status:
        resp_list.append(f"Workflow Status: {response.workflow_status.value}")
    if response.errors:
        resp_list.append(f"Errors: {response.errors}")
    if response.message:
        resp_list.append(f"Message: {response.message}")
    if response.data:
        resp_list.append(f"Data: {response.data}")
    return "\n".join(resp_list)


def render_json(response: CommandResult) -> str:
    return json.dumps(response.__dict__, indent=2, sort_keys=True, default=command_result_encoder)


def render_parameters_list_text(session_id: str, parameters: list[dict[str, str]]) -> str:
    """The operator form of `list-parameters`: one line per parameter, values never among them."""
    if not parameters:
        return f"No parameters in session {session_id}"
    lines = [f"Parameters of session {session_id} ({len(parameters)}):"]
    lines.extend(
        f"- {parameter['name']}: {parameter['type']} (written by {parameter['source_node']})"
        for parameter in parameters
    )
    return "\n".join(lines)


def render_journal_text(session_id: str, events: list[dict[str, object]], total: int) -> str:
    """The operator form of `show-journal`: one line per event, details in the state's own JSON form.

    The header names how many events the answer carries out of the whole journal, so a `--tail` or
    `--node` reader sees that the answer is bounded rather than mistaking it for the full record.
    """
    if not events:
        return f"No events to show in session {session_id} (journal holds {total})"
    lines = [f"Journal of session {session_id} ({len(events)} of {total} events):"]
    lines.extend(
        f"{event['timestamp']}  {event['actor']}  {event['code']}  {render_value_as_text(event['details'])}"
        for event in events
    )
    return "\n".join(lines)


def _record_transition_text(transition: dict[str, object]) -> str:
    target = transition.get("target")
    kind = str(transition.get("kind"))
    return kind if target is None else f"{kind} {target}"


def _record_line(record: dict[str, object]) -> str:
    action = str(record["action"])
    function = record.get("function")
    status = str(record["status"])
    error_code = record.get("error_code")
    parts = [
        str(record["timestamp"]),
        f"{record['node_id']} visit {record['visit']} attempt {record['attempt']}",
        action if function is None else f"{action}:{function}",
        status if error_code is None else f"{status} ({error_code})",
        f"-> {_record_transition_text(cast(dict, record['transition']))}",
    ]
    guards = cast(list, record.get("guards") or [])
    if guards:
        rendered = ", ".join(f"{guard['name']}={'pass' if guard['passed'] else 'fail'}" for guard in guards)
        parts.append(f"guards: {rendered}")
    writes = cast(list, record.get("writes") or [])
    if writes:
        rendered = ", ".join(f"{write['name']} ({write['codec']}, {write['mode']})" for write in writes)
        parts.append(f"writes: {rendered}")
    artifacts = cast(list, record.get("artifacts") or [])
    if artifacts:
        parts.append("artifacts: " + ", ".join(str(name) for name in artifacts))
    details = cast(dict, record.get("details") or {})
    if details:
        parts.append(f"details: {render_value_as_text(details)}")
    if record.get("entry_state"):
        parts.append("entry state kept")
    return "  ".join(parts)


def render_records_text(session_id: str, records: list[dict[str, object]], total: int) -> str:
    """The operator form of `show-records`: one line per concluded visit, names and never values.

    The header names how many records the answer carries out of the whole stream, so a `--tail` or
    `--node` reader sees that the answer is bounded rather than mistaking it for the full trail.
    """
    if not records:
        return f"No records to show in session {session_id} (stream holds {total})"
    lines = [f"Records of session {session_id} ({len(records)} of {total} records):"]
    lines.extend(_record_line(record) for record in records)
    return "\n".join(lines)


def _definition_node_line(node: dict[str, object]) -> str:
    parameters = cast(dict, node.get("parameters") or {})
    function = parameters.get("function_name")
    action = str(node["action"]) if function is None else f"{node['action']}:{function}"
    targets = [
        _record_transition_text(cast(dict, transition)) for transition in cast(list, node.get("transitions") or [])
    ]
    parts = [str(node["id"]), action, f"parameters {node['parameters_source']}"]
    if targets:
        parts.append("-> " + ", ".join(targets))
    return "  ".join(parts)


def render_definition_text(definition: dict[str, object]) -> str:
    """The operator form of `show-definition`: the identity of the process and one line per node.

    The whole form is the `--json` answer; this rendering is for the reader who wants to see which
    process a hash names. A file the definition names is listed with what became of its hash. See
    ADR 025 §3.
    """
    process = cast(dict, definition["process"])
    nodes = cast(list, process["nodes"])
    components = cast(list, definition["components"])
    lines = [
        f"Resolved definition of {process['flow_id']} (form {definition['form_version']})",
        f"hash: {definition['hash']}",
        f"start: {process['start_node_id']}  nodes: {len(nodes)}  components: {len(components)}",
    ]
    lines.extend(_definition_node_line(cast(dict, node)) for node in nodes)
    for entry in cast(list, process["files"]):
        lines.append(f"file {entry['path']} ({entry['node_id']} {entry['parameter']}): {entry['status']}")
    return "\n".join(lines)


def render_entry_state_text(session_id: str, entry_state: dict[str, object]) -> str:
    """The operator form of `show-entry-state`: what the execution received, one line per name.

    A parameter shows its codec and the node that wrote it before its value, an output its node. The
    values are whole: the reader asked for one execution of one node. See ADR 026 §5.
    """
    parameters = cast(dict, entry_state["parameters"])
    outputs = cast(dict, entry_state["outputs"])
    artifacts = cast(dict, entry_state["artifacts"])
    lines = [
        f"Entry state of {entry_state['node_id']} visit {entry_state['visit']} attempt {entry_state['attempt']} "
        f"in session {session_id} ({entry_state['timestamp']}):",
        f"Parameters ({len(parameters)}):",
    ]
    for name, parameter in parameters.items():
        value = cast(dict, parameter["value"])
        lines.append(
            f"- {name}: {value.get('object_type')} (written by {parameter['source_node']}) = "
            f"{render_value_as_text(value.get('object'))}"
        )
    lines.append(f"Outputs ({len(outputs)}):")
    lines.extend(f"- {node_id} = {text}" for node_id, text in outputs.items())
    lines.append(f"Artifacts ({len(artifacts)}):")
    lines.extend(f"- {name}: {path}" for name, path in artifacts.items())
    return "\n".join(lines)
