"""The generator of the requests the `support-ticket-triage` example runs on.

The data is invented and kept in the repository under `examples/data/support-requests/`, so a run of
the example is the same run for every reader. This module is what wrote it: run it to write the data
again, and the test suite checks that the kept files are what it writes.

    uv run python -m tests.fixtures.support_requests

A request is one file under `requests/`, named by the request and nothing else. The messages that
came before it are under `earlier/<the same name>/`, numbered from the newest, and a request that
has none has no folder there.

Every request plants one thing a person does when they write to a support desk, and the reason a
pattern cannot settle it: two identifiers of which one is meant, an identifier that stands only in
the reply quoted below, a mistyped one, an order number that looks like a ticket, a reference to "my
last message" with no identifier at all. `expected.json` states what each request should end as; the
workflow never reads it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "examples" / "data" / "support-requests"
REQUESTS_DIR_NAME = "requests"
EARLIER_DIR_NAME = "earlier"
TICKETS_FILE_NAME = "known-tickets.txt"
EXPECTED_FILE_NAME = "expected.json"

DESK = "Northwind Fibre support <support@northwind-fibre.example>"

CONFIRMED = "confirmed"
NEW_REQUEST = "new_request"
HANDED_OVER = "handed_over"

KNOWN_TICKETS = (
    "TCK-45102",
    "TCK-46208",
    "TCK-46377",
    "TCK-47650",
    "TCK-48213",
    "TCK-48302",
    "TCK-49921",
    "TCK-50177",
    "TCK-50433",
    "TCK-51790",
    "TCK-52064",
    "TCK-53318",
)


@dataclass(frozen=True)
class Message:
    sender: str
    subject: str
    body: str

    def text(self) -> str:
        return f"From: {self.sender}\nSubject: {self.subject}\n\n{self.body.strip()}\n"


@dataclass(frozen=True)
class Request:
    """One request: the message that arrived, the earlier ones newest first, and what it should end as."""

    name: str
    plants: str
    message: Message
    outcome: str
    ticket: str | None = None
    earlier: tuple[Message, ...] = field(default_factory=tuple)


def _customer(name: str, address: str) -> str:
    return f"{name} <{address}@mail.example>"


REQUESTS: tuple[Request, ...] = (
    Request(
        name="R-01",
        plants="one identifier, written plainly",
        message=Message(
            _customer("Ilse Brandt", "ilse.brandt"),
            "Still no connection in the evenings",
            """
Hello,

my ticket TCK-48213 is still open and nothing has changed: the connection drops every evening
between eight and ten. Could somebody look at it this week?

Ilse Brandt
""",
        ),
        outcome=CONFIRMED,
        ticket="TCK-48213",
    ),
    Request(
        name="R-02",
        plants="two identifiers, one of them a matter already closed",
        message=Message(
            _customer("Tomas Vrana", "t.vrana"),
            "Invoice shows the old tariff",
            """
Good morning,

I am writing about TCK-51790: the invoice for this month still shows the old tariff. To be clear,
this is not the router problem from spring, TCK-48302, which you solved and which is fine now.

Please correct the invoice.

Tomas Vrana
""",
        ),
        outcome=CONFIRMED,
        ticket="TCK-51790",
    ),
    Request(
        name="R-03",
        plants="the identifier stands only in the reply quoted below the request",
        message=Message(
            _customer("Maren Okafor", "maren.okafor"),
            "Re: Your request has been registered",
            """
Any news on this? It has been nine days.

Maren

> Dear Ms Okafor,
> your request about the static address has been registered as TCK-50177.
> We will come back to you within five working days.
> Northwind Fibre support
""",
        ),
        outcome=CONFIRMED,
        ticket="TCK-50177",
    ),
    Request(
        name="R-04",
        plants="no identifier in the request; the message before it carries one",
        message=Message(
            _customer("Jonas Lind", "jonas.lind"),
            "Router reboots again",
            """
Hi,

as I wrote last week, the router still reboots by itself several times a day. The technician you
promised has not called. What is the state of my case?

Jonas Lind
""",
        ),
        earlier=(
            Message(
                DESK,
                "Your request has been registered",
                """
Dear Mr Lind,

thank you for your message about the router that reboots. We registered it as TCK-49921 and a
technician will call you to arrange a visit.

Northwind Fibre support
""",
            ),
        ),
        outcome=CONFIRMED,
        ticket="TCK-49921",
    ),
    Request(
        name="R-05",
        plants="no identifier in the request or in the message before it; the one before that carries it",
        message=Message(
            _customer("Petra Novak", "petra.novak"),
            "Re: Re: Moving the connection",
            """
Hello, the move is next Friday now, not Monday. Can the appointment be changed in my case?

Petra Novak
""",
        ),
        earlier=(
            Message(
                _customer("Petra Novak", "petra.novak"),
                "Re: Moving the connection",
                """
Thank you, Monday morning is fine. I will wait for the technician.

Petra Novak
""",
            ),
            Message(
                DESK,
                "Moving the connection",
                """
Dear Ms Novak,

we planned the move of your connection to the new address for Monday morning. Your case number is
TCK-47650; please name it when you write to us.

Northwind Fibre support
""",
            ),
        ),
        outcome=CONFIRMED,
        ticket="TCK-47650",
    ),
    Request(
        name="R-06",
        plants="a mistyped identifier in the request; the desk's earlier message carries the right one",
        message=Message(
            _customer("Rui Castro", "rui.castro"),
            "Speed is half of what I pay for",
            """
Hello,

regarding TCK-52046: the speed test from yesterday again shows half of the contracted speed. I
attached nothing this time because the numbers are the same as before.

Rui Castro
""",
        ),
        earlier=(
            Message(
                DESK,
                "Your request has been registered",
                """
Dear Mr Castro,

we registered your report about the connection speed as TCK-52064. Please run the speed test over
a cable and send us the result.

Northwind Fibre support
""",
            ),
        ),
        outcome=CONFIRMED,
        ticket="TCK-52064",
    ),
    Request(
        name="R-07",
        plants="a mistyped identifier and no earlier message to correct it from",
        message=Message(
            _customer("Hanna Weiss", "hanna.weiss"),
            "Second request about the television box",
            """
Good afternoon,

I already have a case open, TCK-49912, about the television box that freezes. Nobody has answered.
Please tell me what happens next.

Hanna Weiss
""",
        ),
        outcome=HANDED_OVER,
    ),
    Request(
        name="R-08",
        plants="an order number that looks like a ticket, and no ticket",
        message=Message(
            _customer("Emil Sorensen", "emil.sorensen"),
            "Where is my router?",
            """
Hello,

I ordered a second router three weeks ago, order ORD-77120, and it has not arrived. I have not
contacted you about this before. Can you find out where it is?

Emil Sorensen
""",
        ),
        outcome=NEW_REQUEST,
    ),
    Request(
        name="R-09",
        plants="a new request with nothing to look for",
        message=Message(
            _customer("Lucia Ferrand", "lucia.ferrand"),
            "Change of tariff",
            """
Good morning,

I would like to move to the tariff with the faster upload from the first of next month. What do
you need from me?

Lucia Ferrand
""",
        ),
        outcome=NEW_REQUEST,
    ),
    Request(
        name="R-10",
        plants="a reference to an earlier report, and no identifier anywhere in the correspondence",
        message=Message(
            _customer("Oskar Nyman", "oskar.nyman"),
            "The problem I reported is back",
            """
Hello,

the problem I reported to you in the summer is back since Tuesday. You know the details from my
case, please continue from there.

Oskar Nyman
""",
        ),
        earlier=(
            Message(
                _customer("Oskar Nyman", "oskar.nyman"),
                "Thank you",
                """
It works again, thank you for the quick help.

Oskar Nyman
""",
            ),
        ),
        outcome=HANDED_OVER,
    ),
    Request(
        name="R-11",
        plants="the identifier written the way a person says it, without its prefix",
        message=Message(
            _customer("Greta Holm", "greta.holm"),
            "Ticket 50433",
            """
Hi,

about my ticket 50433: the replacement cable arrived, but it is the wrong length. Can you send the
five metre one?

Greta Holm
""",
        ),
        earlier=(
            Message(
                DESK,
                "Your request has been registered",
                """
Dear Ms Holm,

we registered your request for a replacement cable as TCK-50433 and will send the cable this week.

Northwind Fibre support
""",
            ),
        ),
        outcome=CONFIRMED,
        ticket="TCK-50433",
    ),
    Request(
        name="R-12",
        plants="two open tickets asked about in one request",
        message=Message(
            _customer("Viktor Adler", "viktor.adler"),
            "Two open cases",
            """
Good morning,

please give me an update on both of my cases, TCK-46208 and TCK-46377. I need to know about each
of them before the end of the week.

Viktor Adler
""",
        ),
        outcome=HANDED_OVER,
    ),
)


def dataset() -> dict[str, str]:
    """Every file of the data set by its path under the data directory, with its content."""
    files: dict[str, str] = {TICKETS_FILE_NAME: "\n".join(KNOWN_TICKETS) + "\n"}
    expected: dict[str, dict[str, object]] = {}
    for request in REQUESTS:
        files[f"{REQUESTS_DIR_NAME}/{request.name}"] = request.message.text()
        for number, message in enumerate(request.earlier, start=1):
            files[f"{EARLIER_DIR_NAME}/{request.name}/{number}.txt"] = message.text()
        expected[request.name] = {"outcome": request.outcome, "ticket": request.ticket, "plants": request.plants}
    files[EXPECTED_FILE_NAME] = json.dumps(expected, indent=2) + "\n"
    return files


def write_dataset(target: Path = DATA_DIR) -> None:
    for relative, content in dataset().items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as file:
            file.write(content)


if __name__ == "__main__":
    write_dataset()
