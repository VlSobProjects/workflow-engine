"""The shipped `support-ticket-triage` example, end to end on the `fake` adapter. Roadmap step 20.

The example closes phase 2 with the three paths of the purpose no other shipped example shows: code
confirms what a model claimed before the report states it, a model that asked for more - or whose
claim was refused - is given the next earlier message until none is left, and a request the flow
does not decide is handed over with the reason and what was read. The runs here go through the
installed command line over the data kept in `examples/data/support-requests/`, the `fake` adapter
answering in the order the requests are read.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import cast

import pytest

import workflow_engine.providers.fake_provider  # noqa: F401 - registers the `fake` adapter before any test runs
from tests.fixtures.support_requests import (
    CONFIRMED,
    DATA_DIR,
    EARLIER_DIR_NAME,
    EXPECTED_FILE_NAME,
    HANDED_OVER,
    KNOWN_TICKETS,
    NEW_REQUEST,
    REQUESTS,
    REQUESTS_DIR_NAME,
    TICKETS_FILE_NAME,
    dataset,
)
from tests.test_adr021_record_writing import records_of, run_json_cli, session_id_of

DEFINITION = Path(__file__).resolve().parents[1] / "examples" / "support-ticket-triage.json"


def found(ticket: str) -> str:
    return json.dumps({"decision": "found", "ticket": ticket})


def decided(decision: str) -> str:
    return json.dumps({"decision": decision, "ticket": ""})


NEED_MORE = decided("need_more")
NONE = decided("none")
UNCLEAR = decided("unclear")

REPLIES: dict[str, list[object]] = {
    "R-01": [found("TCK-48213")],
    "R-02": [found("TCK-51790")],
    "R-03": [found("TCK-50177")],
    "R-04": [NEED_MORE, found("TCK-49921")],
    "R-05": [NEED_MORE, NEED_MORE, found("TCK-47650")],
    # The mistyped identifier is named as it is written, refused as unknown, and corrected from the
    # desk's own earlier message.
    "R-06": [found("TCK-52046"), found("TCK-52064")],
    "R-07": [found("TCK-49912")],
    "R-08": [NONE],
    "R-09": [NONE],
    "R-10": [NEED_MORE, NEED_MORE],
    # The model completes '50433' to the full identifier, which the request does not carry; the
    # earlier message does.
    "R-11": [found("TCK-50433"), found("TCK-50433")],
    "R-12": [UNCLEAR],
}
"""What a model that reads well answers, call by call, in the order the requests are read."""


def scripted(**overrides: list[object]) -> list[object]:
    replies: list[object] = []
    for request in REQUESTS:
        replies.extend(overrides.get(request.name.replace("-", "_"), REPLIES[request.name]))
    return replies


def workspace(tmp_path: Path, replies: list[object], data_dir: Path = DATA_DIR) -> dict[str, str]:
    config = tmp_path / "workflow_engine_config.json"
    config.write_text(
        json.dumps(
            {
                "work_dir": (tmp_path / "runtime").as_posix(),
                "external_modules": [],
                "storage": {},
                "providers": {"local": {"adapter": "fake", "model": "small-1", "options": {"replies": replies}}},
            }
        ),
        encoding="utf-8",
    )
    return {
        "config": config.as_posix(),
        "runtime": (tmp_path / "runtime").as_posix(),
        "requests": (data_dir / REQUESTS_DIR_NAME).as_posix(),
        "earlier": (data_dir / EARLIER_DIR_NAME).as_posix(),
        "tickets": (data_dir / TICKETS_FILE_NAME).as_posix(),
    }


def run(ws: dict[str, str], capsys) -> tuple[int, dict[str, object]]:
    return run_json_cli(
        [
            "run",
            "--workflow-file",
            DEFINITION.as_posix(),
            "--config",
            ws["config"],
            "--input",
            f"requests_dir:Path={ws['requests']}",
            "--input",
            f"earlier_dir:Path={ws['earlier']}",
            "--input",
            f"tickets_file:Path={ws['tickets']}",
        ],
        capsys,
    )


def report_of(response: dict[str, object]) -> str:
    artifacts = cast(dict[str, dict[str, str]], cast(dict[str, object], response["data"])["artifacts"])
    return Path(artifacts["triage_report"]["path"]).read_text(encoding="utf-8")


def section(report: str, heading: str) -> str:
    """The text of one second-level section of the report, without its heading."""
    start = report.index(f"## {heading}\n") + len(f"## {heading}\n")
    end = report.find("\n## ", start)
    return report[start:] if end == -1 else report[start:end]


def confirmed_in(report: str) -> dict[str, str]:
    rows = [
        line.strip("| ").split(" | ") for line in section(report, "Confirmed").splitlines() if line.startswith("| R-")
    ]
    return dict(rows)


def new_in(report: str) -> list[str]:
    return [line[2:] for line in section(report, "New requests").splitlines() if line.startswith("- ")]


def handed_over_in(report: str) -> dict[str, str]:
    """Each request handed over, with the line that says why it stopped."""
    reasons: dict[str, str] = {}
    current = ""
    for line in section(report, "Handed over to a person").splitlines():
        if line.startswith("### "):
            current = line[4:]
        elif line.startswith("Why it stopped: "):
            reasons[current] = line[len("Why it stopped: ") :]
    return reasons


def nodes_of(ws: dict[str, str], response: dict[str, object]) -> list[str]:
    return [cast(str, record["node_id"]) for record in records_of(ws, session_id_of(response))]


def prompts_of(response: dict[str, object]) -> list[str]:
    """The prompt of every call of the run, in the order the calls were made."""
    artifacts = cast(dict[str, dict[str, str]], cast(dict[str, object], response["data"])["artifacts"])
    names = sorted(
        (name for name in artifacts if name.startswith("FIND.prompt.")),
        key=lambda name: [int(part) for part in name.split(".")[2:]],
    )
    return [Path(artifacts[name]["path"]).read_text(encoding="utf-8") for name in names]


class TestTheDataIsWhatTheGeneratorWrites:
    def test_every_kept_file_matches_the_generator(self) -> None:
        for relative, content in dataset().items():
            kept = (DATA_DIR / relative).read_text(encoding="utf-8")

            assert kept == content, relative

    def test_nothing_is_kept_that_the_generator_does_not_write(self) -> None:
        kept = {path.relative_to(DATA_DIR).as_posix() for path in DATA_DIR.rglob("*") if path.is_file()}

        assert kept == set(dataset())

    def test_every_planted_outcome_is_one_of_the_three(self) -> None:
        assert {request.outcome for request in REQUESTS} == {CONFIRMED, NEW_REQUEST, HANDED_OVER}

    def test_a_confirmed_request_names_a_known_ticket_and_no_other_request_names_one(self) -> None:
        for request in REQUESTS:
            if request.outcome == CONFIRMED:
                assert request.ticket in KNOWN_TICKETS, request.name
            else:
                assert request.ticket is None, request.name

    def test_the_script_of_the_reference_run_covers_every_request(self) -> None:
        assert set(REPLIES) == {request.name for request in REQUESTS}


class TestTheReferenceRun:
    """One run over the kept data with a model that reads well: every request ends as planted."""

    @pytest.fixture
    def outcome(self, tmp_path, capsys, provider_seat_guard) -> tuple[dict[str, str], int, dict[str, object]]:
        ws = workspace(tmp_path, scripted())
        code, response = run(ws, capsys)
        return ws, code, response

    def test_the_run_ends_with_the_report_as_its_deliverable(self, outcome) -> None:
        _, code, response = outcome

        assert code == 0, response
        assert "triage_report" in cast(dict, cast(dict, response["data"])["artifacts"])

    def test_every_request_ends_as_the_data_plants_it(self, outcome) -> None:
        _, _, response = outcome
        report = report_of(response)
        expected = json.loads((DATA_DIR / EXPECTED_FILE_NAME).read_text(encoding="utf-8"))

        confirmed = {name: case["ticket"] for name, case in expected.items() if case["outcome"] == CONFIRMED}
        assert confirmed_in(report) == confirmed
        assert new_in(report) == [name for name, case in expected.items() if case["outcome"] == NEW_REQUEST]
        assert list(handed_over_in(report)) == [
            name for name, case in expected.items() if case["outcome"] == HANDED_OVER
        ]

    def test_a_model_is_called_once_per_message_read_and_never_more(self, outcome) -> None:
        ws, _, response = outcome

        assert nodes_of(ws, response).count("FIND") == sum(len(replies) for replies in REPLIES.values())

    def test_code_confirms_every_identifier_before_it_is_reported(self, outcome) -> None:
        ws, _, response = outcome
        nodes = nodes_of(ws, response)

        confirmed = sum(request.outcome == CONFIRMED for request in REQUESTS)
        assert nodes.count("RECORD_CONFIRMED") == confirmed
        for index, node in enumerate(nodes):
            if node == "RECORD_CONFIRMED":
                assert nodes[index - 2 : index] == ["CONFIRM_IN_TEXT", "CONFIRM_KNOWN"]

    def test_an_identifier_that_is_not_a_known_ticket_is_refused_and_more_is_read(self, outcome) -> None:
        ws, _, response = outcome
        nodes = nodes_of(ws, response)

        at = nodes.index("NOTE_NOT_KNOWN")
        assert nodes[at - 2 : at + 3] == ["CONFIRM_IN_TEXT", "CONFIRM_KNOWN", "NOTE_NOT_KNOWN", "MORE", "READ_MESSAGE"]
        assert confirmed_in(report_of(response))["R-06"] == "TCK-52064"

    def test_an_identifier_the_model_composed_is_refused_against_the_text(self, outcome) -> None:
        ws, _, response = outcome
        nodes = nodes_of(ws, response)

        at = nodes.index("NOTE_NOT_IN_TEXT")
        assert nodes[at - 1 : at + 2] == ["CONFIRM_IN_TEXT", "NOTE_NOT_IN_TEXT", "MORE"]
        assert confirmed_in(report_of(response))["R-11"] == "TCK-50433"

    def test_a_request_handed_over_states_why_and_carries_what_was_read(self, outcome) -> None:
        _, _, response = outcome
        report = report_of(response)
        reasons = handed_over_in(report)

        assert reasons["R-07"] == (
            "The model named 'TCK-49912', which stands in the messages and is not a known ticket. "
            "No earlier message is left to read."
        )
        assert reasons["R-10"] == (
            "The model asked for more of the correspondence. No earlier message is left to read."
        )
        assert reasons["R-12"] == "The model could not decide which one ticket the request is about."
        handed_over = section(report, "Handed over to a person")
        assert "the television box that freezes" in handed_over
        assert "It works again, thank you for the quick help." in handed_over

    def test_a_request_that_is_decided_carries_no_correspondence_into_the_report(self, outcome) -> None:
        _, _, response = outcome

        assert "the connection drops every evening" not in report_of(response)

    def test_the_model_is_shown_one_message_more_at_every_pass_and_nothing_before_it_is_read(self, outcome) -> None:
        _, _, response = outcome
        prompts = prompts_of(response)
        first_of_r05 = sum(len(REPLIES[request.name]) for request in REQUESTS[:4])

        first, second, third = prompts[first_of_r05 : first_of_r05 + 3]
        assert "the move is next Friday now" in first
        assert "Monday morning is fine" not in first
        assert "Monday morning is fine" in second
        assert "TCK-47650" not in second
        assert "TCK-47650" in third

    def test_the_model_never_sees_the_list_of_known_tickets_or_another_request(self, outcome) -> None:
        _, _, response = outcome
        first_prompt = prompts_of(response)[0]

        assert "TCK-45102" not in first_prompt
        assert "Tomas Vrana" not in first_prompt

    def test_the_route_of_the_run_is_the_same_twice(self, tmp_path, capsys, provider_seat_guard, outcome) -> None:
        ws, _, response = outcome
        (tmp_path / "again").mkdir()
        again = workspace(tmp_path / "again", scripted())

        _, second = run(again, capsys)

        assert nodes_of(again, second) == nodes_of(ws, response)


class TestAModelThatFails:
    def test_a_failed_call_hands_the_request_over_and_the_run_goes_on(self, tmp_path, capsys, provider_seat_guard):
        ws = workspace(tmp_path, scripted(R_02=[{"error": "permanent", "message": "refused"}]))

        code, response = run(ws, capsys)

        assert code == 0, response
        report = report_of(response)
        assert handed_over_in(report)["R-02"] == (
            "The call of the model failed; the record of the visit names the error class."
        )
        assert "R-02" not in confirmed_in(report)
        assert confirmed_in(report)["R-03"] == "TCK-50177"

    def test_a_reply_that_cannot_be_read_is_answered_with_more_of_the_correspondence(
        self, tmp_path, capsys, provider_seat_guard
    ):
        ws = workspace(tmp_path, scripted(R_04=["the ticket is in the earlier message", found("TCK-49921")]))

        code, response = run(ws, capsys)

        assert code == 0, response
        nodes = nodes_of(ws, response)
        at = nodes.index("NOTE_REPLY_UNREAD")
        assert nodes[at - 1 : at + 2] == ["FIND", "NOTE_REPLY_UNREAD", "MORE"]
        assert confirmed_in(report_of(response))["R-04"] == "TCK-49921"

    def test_a_reply_that_cannot_be_read_with_nothing_left_to_read_is_handed_over(
        self, tmp_path, capsys, provider_seat_guard
    ):
        ws = workspace(tmp_path, scripted(R_01=["no json here"]))

        _, response = run(ws, capsys)

        assert handed_over_in(report_of(response))["R-01"] == (
            "The reply of the model could not be read as the declared answer. No earlier message is left to read."
        )

    def test_a_decision_outside_the_declared_four_is_handed_over(self, tmp_path, capsys, provider_seat_guard):
        ws = workspace(tmp_path, scripted(R_09=[decided("maybe")]))

        _, response = run(ws, capsys)

        assert handed_over_in(report_of(response))["R-09"] == (
            "The model answered 'maybe', which is none of the declared decisions."
        )

    def test_a_model_that_picks_the_order_number_is_refused_by_the_list_of_known_tickets(
        self, tmp_path, capsys, provider_seat_guard
    ):
        ws = workspace(tmp_path, scripted(R_08=[found("ORD-77120")]))

        _, response = run(ws, capsys)

        report = report_of(response)
        assert "R-08" not in confirmed_in(report)
        assert handed_over_in(report)["R-08"].startswith("The model named 'ORD-77120', which stands in the messages")

    def test_a_model_that_invents_a_known_ticket_is_refused_by_the_text(self, tmp_path, capsys, provider_seat_guard):
        ws = workspace(tmp_path, scripted(R_09=[found("TCK-45102")]))

        _, response = run(ws, capsys)

        report = report_of(response)
        assert "R-09" not in confirmed_in(report)
        assert handed_over_in(report)["R-09"].startswith("The model named 'TCK-45102', which does not stand")

    def test_a_decision_written_with_a_capital_is_read(self, tmp_path, capsys, provider_seat_guard):
        ws = workspace(tmp_path, scripted(R_01=[json.dumps({"decision": "Found", "ticket": "TCK-48213"})]))

        _, response = run(ws, capsys)

        assert confirmed_in(report_of(response))["R-01"] == "TCK-48213"


class TestARunThatCannotBeAnalyzed:
    def copy_of_the_data(self, tmp_path: Path) -> Path:
        target = tmp_path / "data"
        shutil.copytree(DATA_DIR, target)
        return target

    def test_a_missing_list_of_known_tickets_ends_the_run_before_any_model_is_called(
        self, tmp_path, capsys, provider_seat_guard
    ):
        data = self.copy_of_the_data(tmp_path)
        (data / TICKETS_FILE_NAME).unlink()
        ws = workspace(tmp_path, scripted(), data)

        code, response = run(ws, capsys)

        assert code == 0, response
        report = report_of(response)
        assert "not analyzed" in report
        assert "The list of known tickets could not be read." in report
        assert "FIND" not in nodes_of(ws, response)

    def test_an_empty_list_of_known_tickets_ends_the_run_the_same_way(self, tmp_path, capsys, provider_seat_guard):
        data = self.copy_of_the_data(tmp_path)
        (data / TICKETS_FILE_NAME).write_text("\n\n", encoding="utf-8")
        ws = workspace(tmp_path, scripted(), data)

        code, response = run(ws, capsys)

        assert code == 0, response
        assert "The list of known tickets holds no ticket." in report_of(response)
        assert "FIND" not in nodes_of(ws, response)

    def test_a_missing_folder_of_requests_fails_the_run_under_its_own_code(self, tmp_path, capsys, provider_seat_guard):
        data = self.copy_of_the_data(tmp_path)
        shutil.rmtree(data / REQUESTS_DIR_NAME)
        ws = workspace(tmp_path, scripted(), data)

        code, response = run(ws, capsys)

        assert code == 3, response
        assert cast(dict, response["data"])["error_code"] == "requests_dir_not_found"
