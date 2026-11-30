"""The state at the entry of one execution of an action, kept for a step tested alone. See ADR 026.

The state keeps one slot per parameter and the next write replaces it, so what an earlier visit of a
node received is gone once a later node has written. A session that asks for it keeps, before every
execution of an action, what that execution was about to read: the parameters and the node outputs
by value, the artifacts by name and path.

An entry state is evidence, not state: the engine writes it and never reads it back during a run.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime

from workflow_engine.tools import parameter_from_dict, parameter_from_dict_default


def entry_state_key(node_id: str, visit: int, attempt: int) -> str:
    """The key of an entry state: the node and the two ordinals a record of the visit carries."""
    return f"{node_id}.{visit}.{attempt}"


@dataclass(frozen=True, slots=True)
class EntryState:
    """What one execution of an action was about to read. See ADR 026 §2.

    ``parameters`` maps a name to the node that wrote it and the codec envelope of its value, the
    form the state persists and another session binds. ``outputs`` maps a node id to its output
    text. ``artifacts`` maps a logical name to the path under the artifacts root; the content of an
    artifact is not kept.
    """

    node_id: str
    visit: int
    attempt: int
    parameters: dict[str, dict[str, object]] = field(default_factory=dict)
    outputs: dict[str, str] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    @property
    def key(self) -> str:
        return entry_state_key(self.node_id, self.visit, self.attempt)

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "node_id": self.node_id,
            "visit": self.visit,
            "attempt": self.attempt,
            "timestamp": self.timestamp.isoformat(),
            "parameters": self.parameters,
            "outputs": self.outputs,
            "artifacts": self.artifacts,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> EntryState:
        return cls(
            node_id=parameter_from_dict(data, "node_id", str),
            visit=parameter_from_dict(data, "visit", int),
            attempt=parameter_from_dict(data, "attempt", int),
            timestamp=datetime.fromisoformat(parameter_from_dict(data, "timestamp", str)),
            parameters=parameter_from_dict_default(data, "parameters", dict, {}),
            outputs=parameter_from_dict_default(data, "outputs", dict, {}),
            artifacts=parameter_from_dict_default(data, "artifacts", dict, {}),
        )


class EntryStateSource(ABC):
    """The two operations the persistence contract gains for the entry states. See ADR 026 §4.

    An implementation stores a value once however many entry states name it, so the store grows with
    the writes of a run and not with its visits (§3). How it does so is its own concern.
    """

    @abstractmethod
    def keep_entry_state(self, session_id: str, entry_state: EntryState) -> None:
        """Keep the entry state of one execution. A key that already has one keeps the first.

        The first is the entry: a question presented again, with no answer in between, is the same
        execution of the same node and has received nothing new.
        """

    @abstractmethod
    def load_entry_state(self, session_id: str, node_id: str, visit: int, attempt: int) -> EntryState | None:
        """Read one entry state back with its values, or None when the execution has none."""
