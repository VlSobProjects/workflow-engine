import dataclasses
import hashlib
import json
import os
import tempfile
import time
from collections import deque
from pathlib import Path
from typing import cast

from workflow_engine.exceptions import StateLoadError, WorkflowConfigurationError
from workflow_engine.models.entry_state import EntryState, entry_state_key
from workflow_engine.models.node import WorkflowNodeModel
from workflow_engine.models.node_record import NodeRecord, RecordPage
from workflow_engine.models.state import ActionParameter, ArtifactEvent, GuardRecord, SessionEvent, StateModel
from workflow_engine.models.workflow import InputDeclaration, WorkflowModel
from workflow_engine.output import WorkflowArtifact
from workflow_engine.storage.storage import Storage
from workflow_engine.tools import common_encoder

STATE_FILE = "state.json"
WORKFLOW_FILE = "workflow.json"
RECORDS_FILE = "records.jsonl"
ENTRY_STATES_DIR = "entry_states"
ENTRY_MANIFESTS_FILE = "manifests.jsonl"
ENTRY_VALUES_FILE = "values.jsonl"


def workflow_encoder(obj):
    if isinstance(obj, WorkflowNodeModel):
        return {**dataclasses.asdict(obj)}
    if isinstance(obj, InputDeclaration):
        return obj.to_dict()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def state_encoder(obj):

    obj_common = common_encoder(obj)

    if obj_common is not None:
        return obj_common

    if isinstance(obj, WorkflowArtifact):
        return obj.to_dict()

    if isinstance(obj, SessionEvent):
        return obj.to_dict()

    if isinstance(obj, ArtifactEvent):
        return obj.to_dict()

    if isinstance(obj, ActionParameter):
        return obj.to_dict()

    if isinstance(obj, GuardRecord):
        return obj.to_dict()

    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


REPLACE_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.4, 0.8)
"""Seconds to wait before each further attempt to replace the target, after a refused first one."""


def _replace_retrying(source: Path, target: Path) -> None:
    """Rename the source onto the target, waiting out a refusal that passes.

    On Windows a rename onto a file another program holds open for an instant - an indexer or a
    virus scanner reading the state just written - is refused with a ``PermissionError``, and the
    same rename a moment later goes through. A run rewrites its state on every turn, so a run of many
    nodes meets such an instant now and then, and failing the run on it would lose the run to someone
    else's read. A refusal that outlasts the delays is raised as it is.
    """
    for delay in REPLACE_RETRY_DELAYS:
        try:
            source.replace(target)
            return
        except PermissionError:
            time.sleep(delay)
    source.replace(target)


def write_json_atomically(target: Path, payload: object, encoder) -> None:
    """Write the payload beside the target and replace the target with it in one step.

    The state file is rewritten on every turn, and a write interrupted in place leaves a truncated
    file that no resume can read. The previous file therefore stays untouched until the new content
    is complete on disk: the temporary file lives in the target's own directory, so the replace is a
    rename within one filesystem, and a failed write takes the temporary file with it.
    """
    descriptor, temp_name = tempfile.mkstemp(dir=target.parent, prefix=f"{target.name}.", suffix=".tmp")
    temp_file = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, sort_keys=True, default=encoder)
            f.flush()
            os.fsync(f.fileno())
        _replace_retrying(temp_file, target)
    except BaseException:
        temp_file.unlink(missing_ok=True)
        raise


@dataclasses.dataclass(slots=True)
class _EntryIndex:
    """What the entry state store of one session holds: its manifests by key and the hashes of its values."""

    manifests: dict[str, dict[str, object]]
    hashes: set[str]


class JsonStorage(Storage):
    """JSON Storage class for states and workflows."""

    storage_dir: Path

    def _ensure_storage_directory(self) -> None:
        try:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            raise WorkflowConfigurationError(
                f"Failed to create storage directory: {self.storage_dir.resolve(strict=False)}"
            ) from ex

    def __init__(self, storage_dir: Path) -> None:
        path = storage_dir.expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        self.storage_dir = path.resolve(strict=False)
        self._entry_indexes: dict[str, _EntryIndex] = {}

    def load_workflow(self, session_id) -> WorkflowModel:
        return self.upload_workflow_from_file(self.storage_dir.joinpath(session_id).joinpath(WORKFLOW_FILE))

    def save_workflow(self, session_id: str, workflow: WorkflowModel) -> None:
        try:
            self._ensure_storage_directory()
            workflow_file = self.storage_dir / session_id / WORKFLOW_FILE
            workflow_file.parent.mkdir(parents=True, exist_ok=True)
            with workflow_file.open("w", encoding="utf-8") as f:
                json.dump(workflow.__dict__, f, indent=4, default=workflow_encoder)
        except WorkflowConfigurationError:
            raise
        except Exception as ex:
            raise WorkflowConfigurationError(
                f"Failed to save workflow to: {self.storage_dir.resolve(strict=False)}"
            ) from ex

    def load_state(self, session_id: str) -> StateModel:
        state_file = self.storage_dir / session_id / STATE_FILE
        try:
            if not state_file.is_file():
                raise StateLoadError("state_file", f"State file not found at path: {state_file.absolute()}")
            with state_file.open(encoding="utf-8-sig") as f:
                json_obj = json.load(f)
            return StateModel.from_dict(json_obj)
        except FileNotFoundError as ex:
            raise StateLoadError("state_file", f"State file not found at path: {state_file.absolute()}") from ex
        except json.JSONDecodeError as ex:
            raise StateLoadError(
                "state_file", f"Invalid JSON format in state file at path: {state_file.absolute()}"
            ) from ex

    def _records_file(self, session_id: str) -> Path:
        return self.storage_dir / session_id / RECORDS_FILE

    def append_record(self, session_id: str, record: NodeRecord) -> None:
        """Append one record as a line of its own, so the trail is only ever added to.

        One line is one record: a write that fails leaves the records before it intact, and no
        record already written is touched. That is what makes the stream evidence. See ADR 021 §2.
        """
        records_file = self._records_file(session_id)
        try:
            self._ensure_storage_directory()
            records_file.parent.mkdir(parents=True, exist_ok=True)
            line = json.dumps(record.to_dict(), sort_keys=True)
            with records_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except WorkflowConfigurationError:
            raise
        except Exception as ex:
            raise StateLoadError(
                "records_file", f"Failed to append a node record at path: {records_file.resolve(strict=False)}"
            ) from ex

    def load_records(self, session_id: str, node_id: str | None = None, tail: int | None = None) -> RecordPage:
        """Read the stream line by line, filtering by node first and keeping the last `tail` last.

        A session whose run has written nothing yet has no stream, which is an empty page and not an
        error. A line that does not parse is: the trail is append-only, so a broken line means a
        damaged file, and reporting it as a shorter history would hide the damage. See ADR 021 §4.
        """
        records_file = self._records_file(session_id)
        if not records_file.is_file():
            return RecordPage(records=[], total=0)
        selected: deque[NodeRecord] | list[NodeRecord] = deque(maxlen=tail) if tail is not None else []
        total = 0
        try:
            with records_file.open(encoding="utf-8-sig") as f:
                for number, line in enumerate(f, start=1):
                    if not line.strip():
                        continue
                    total += 1
                    try:
                        record = NodeRecord.from_dict(json.loads(line))
                    except json.JSONDecodeError as ex:
                        raise StateLoadError(
                            "records_file",
                            f"Invalid JSON format in node record file at line {number}: {records_file.absolute()}",
                        ) from ex
                    if node_id is not None and record.node_id != node_id:
                        continue
                    selected.append(record)
        except StateLoadError:
            raise
        except OSError as ex:
            raise StateLoadError(
                "records_file", f"Failed to read node records at path: {records_file.absolute()}"
            ) from ex
        return RecordPage(records=list(selected), total=total)

    def _entry_states_dir(self, session_id: str) -> Path:
        return self.storage_dir / session_id / ENTRY_STATES_DIR

    @staticmethod
    def _entry_lines(path: Path) -> list[dict[str, object]]:
        """The lines of one of the two entry state files, each a JSON object.

        A file that is not there is an empty store. A line that does not parse fails the read, as it
        does for the record stream: the file is only ever added to, so a broken line is a damaged
        file and not a shorter history.
        """
        if not path.is_file():
            return []
        lines: list[dict[str, object]] = []
        try:
            with path.open(encoding="utf-8-sig") as f:
                for number, line in enumerate(f, start=1):
                    if not line.strip():
                        continue
                    try:
                        lines.append(json.loads(line))
                    except json.JSONDecodeError as ex:
                        raise StateLoadError(
                            "entry_states",
                            f"Invalid JSON format in entry state file at line {number}: {path.absolute()}",
                        ) from ex
        except OSError as ex:
            raise StateLoadError("entry_states", f"Failed to read entry states at path: {path.absolute()}") from ex
        return lines

    def _entry_index(self, session_id: str) -> _EntryIndex:
        """What the store of a session already holds, read once per storage and kept beside what is added."""
        index = self._entry_indexes.get(session_id)
        if index is None:
            entry_dir = self._entry_states_dir(session_id)
            manifests: dict[str, dict[str, object]] = {}
            for manifest in self._entry_lines(entry_dir / ENTRY_MANIFESTS_FILE):
                manifests.setdefault(str(manifest["key"]), manifest)
            hashes = {str(line["hash"]) for line in self._entry_lines(entry_dir / ENTRY_VALUES_FILE)}
            index = _EntryIndex(manifests=manifests, hashes=hashes)
            self._entry_indexes[session_id] = index
        return index

    @staticmethod
    def _value_line(value: object) -> tuple[str, str]:
        """The hash of a value and the line that stores it. See ADR 026 §3.

        The hash is taken over the canonical JSON of the value: UTF-8, keys sorted, no insignificant
        whitespace, written with the encoder the state itself is written with.
        """
        content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=state_encoder)
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return digest, f'{{"hash":"{digest}","value":{content}}}'

    def keep_entry_state(self, session_id: str, entry_state: EntryState) -> None:
        """Append the manifest of one execution, storing each value it names once.

        The values are appended before the manifest that names them, so a manifest never names a
        value that is not there; a value without a manifest is an unused line and harms nothing.
        """
        index = self._entry_index(session_id)
        if entry_state.key in index.manifests:
            return
        entry_dir = self._entry_states_dir(session_id)
        new_lines: dict[str, str] = {}

        def kept(value: object) -> str:
            digest, line = self._value_line(value)
            if digest not in index.hashes:
                new_lines[digest] = line
            return digest

        manifest = {
            **entry_state.to_dict(),
            "parameters": {
                name: {"source_node": parameter["source_node"], "hash": kept(parameter["value"])}
                for name, parameter in entry_state.parameters.items()
            },
            "outputs": {node_id: kept(text) for node_id, text in entry_state.outputs.items()},
        }
        try:
            self._ensure_storage_directory()
            entry_dir.mkdir(parents=True, exist_ok=True)
            if new_lines:
                with (entry_dir / ENTRY_VALUES_FILE).open("a", encoding="utf-8") as f:
                    f.write("".join(line + "\n" for line in new_lines.values()))
            with (entry_dir / ENTRY_MANIFESTS_FILE).open("a", encoding="utf-8") as f:
                f.write(json.dumps(manifest, sort_keys=True) + "\n")
        except WorkflowConfigurationError:
            raise
        except Exception as ex:
            raise StateLoadError(
                "entry_states",
                f"Failed to keep an entry state at path: {entry_dir.resolve(strict=False)}: {type(ex).__name__}: {ex}",
            ) from ex
        index.hashes.update(new_lines)
        index.manifests[entry_state.key] = manifest

    def load_entry_state(self, session_id: str, node_id: str, visit: int, attempt: int) -> EntryState | None:
        manifest = self._entry_index(session_id).manifests.get(entry_state_key(node_id, visit, attempt))
        if manifest is None:
            return None
        values_file = self._entry_states_dir(session_id) / ENTRY_VALUES_FILE
        values = {str(line["hash"]): line["value"] for line in self._entry_lines(values_file)}

        def value_of(digest: object) -> object:
            if digest not in values:
                raise StateLoadError(
                    "entry_states", f"Entry state {manifest['key']} names a value that is not stored: {digest}"
                )
            return values[cast(str, digest)]

        parameters = cast(dict[str, dict[str, object]], manifest["parameters"])
        outputs = cast(dict[str, object], manifest["outputs"])
        return EntryState.from_dict(
            {
                **manifest,
                "parameters": {
                    name: {"source_node": parameter["source_node"], "value": value_of(parameter["hash"])}
                    for name, parameter in parameters.items()
                },
                "outputs": {node: value_of(digest) for node, digest in outputs.items()},
            }
        )

    def save_state(self, state: StateModel) -> None:
        """Save state to state file."""
        state_file = self.storage_dir / state.session_id / STATE_FILE
        try:
            self._ensure_storage_directory()
            state_file.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomically(state_file, state.__dict__, state_encoder)
        except WorkflowConfigurationError:
            raise
        except Exception as ex:
            # The cause is named beside the path: a chained exception does not reach the output of the
            # command, and a passing lock must be told apart from a real fault of the storage.
            raise StateLoadError(
                "state_file",
                f"Failed to save state at path: {state_file.resolve(strict=False)}: {type(ex).__name__}: {ex}",
            ) from ex
