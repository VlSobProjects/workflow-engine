"""The documentation-digest example: the class 4 evidence of ADR 023.

The shipped definition is run end to end through the CLI with the content add-on named in
`external_modules`, its pages served by a loopback server and its model steps answered by the `fake`
adapter, so the run reaches no network. One run covers the three ways a page reaches the digest: read
and summarized at once, refused by the model as too large and summarized part by part, and skipped
because its address answers with an error. The headings-first variant is run the same way over the
ways it adds or changes: the sections chosen by number from the outline and only their text read, a
page with no headings read whole, a page left out as off the topic, a page skipped on an error, a
choice outside the outline degrading to the whole page, and chosen sections still too large split
part by part. In both, every entry and its
source line is written by the engine from the entry template, and the editor writes only the title and
the opening paragraph.
"""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast

import pytest

import workflow_engine.providers.fake_provider  # noqa: F401 - registers the `fake` adapter before any test runs
from workflow_engine.cli.main import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TEMPLATE = EXAMPLES / "documentation-digest.json"
HEADINGS_FIRST = EXAMPLES / "documentation-digest-headings-first.json"

SMALL_PAGE = "<html><body><nav>Menu</nav><main><h1>Release one</h1><p>The first release.</p></main></body></html>"
# Two paragraphs of 5000 characters: two parts of the 6000 character budget the definition declares.
BIG_PAGE = f"<html><body><main><p>{'A' * 5000}</p><p>{'B' * 5000}</p></main></body></html>"

# A page whose outline is '1. Releases', '2. New features', '3. Credits'; the scripted plan chooses 2.
SECTIONED_PAGE = (
    "<html><body><main><h1>Releases</h1><h2>New features</h2><p>A faster parser.</p>"
    "<h2>Credits</h2><p>Thanks to everyone.</p></main></body></html>"
)
# A legacy page: a bare 'pre' fragment with no 'body' tags, no 'main' and no heading, read from its implied body.
LEGACY_PAGE = "<pre>Request for Comments: 1\n\n   The legacy text.</pre>"
OFF_TOPIC_PAGE = "<html><body><main><h2>Opening hours</h2><p>Nine to five.</p></main></body></html>"

PAGES = {
    "/one": SMALL_PAGE,
    "/two": BIG_PAGE,
    "/sections": SECTIONED_PAGE,
    "/legacy": LEGACY_PAGE,
    "/off": OFF_TOPIC_PAGE,
}

OVERFLOW = {"error": "context_overflow", "message": "exceeds the available context size"}
NO_SUCH_MODEL = {"error": "permanent", "message": "no such model"}


def page_reply(title: str, summary: str) -> str:
    return json.dumps({"page_title": title, "page_summary": summary})


EDITOR_REPLY = json.dumps({"digest_title": "A digest", "digest_intro": "Two releases."})
REPLIES: list[object] = [
    page_reply("Release one", "The first release."),
    OVERFLOW,
    "A part of A.",
    "A part of B.",
    page_reply("Releases A and B", "A release of A and B."),
    EDITOR_REPLY,
]


def entry(url: str, title: str, summary: str) -> str:
    """One entry as the engine writes it from the template beside the definition."""
    return f"## {title}\n\n{summary}\n\nSource: [{url}]({url})"


def digest_of(*entries: str) -> str:
    return "# A digest\n\nTwo releases.\n\n" + "\n\n".join(entries) + "\n"


class _PageHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def do_GET(self) -> None:
        page = PAGES.get(self.path)
        body = (page if page is not None else "not here").encode("utf-8")
        self.send_response(200 if page is not None else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8" if page is not None else "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def site() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PageHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def build_workspace(tmp_path: Path, replies: list[object]) -> dict[str, str]:
    """A workspace naming the content add-on and scripting the `fake` adapter under the provider name `local`."""
    config = tmp_path / "workflow_engine_config.json"
    config.write_text(
        json.dumps(
            {
                "work_dir": (tmp_path / "runtime").as_posix(),
                "external_modules": ["workflow_engine_content", "workflow_engine_content.pdf"],
                "storage": {},
                "providers": {"local": {"adapter": "fake", "model": "small-1", "options": {"replies": replies}}},
            }
        ),
        encoding="utf-8",
    )
    return {"config": config.as_posix(), "runtime": (tmp_path / "runtime").as_posix()}


def run_digest(
    workspace: dict[str, str], pages: list[str], capsys, template: Path = TEMPLATE
) -> tuple[int, dict[str, object]]:
    argv = [
        "run",
        "--workflow-file",
        template.as_posix(),
        "--config",
        workspace["config"],
        "--json",
        "--input",
        f"pages:list={json.dumps(pages)}",
        "--input",
        "topic:str=release notes",
    ]
    with pytest.raises(SystemExit) as exc_info:
        main(argv)
    return cast(int, exc_info.value.code), cast(dict[str, object], json.loads(capsys.readouterr().out))


def artifacts_of(response: dict[str, object]) -> dict[str, dict[str, str]]:
    return cast(dict[str, dict[str, str]], cast(dict[str, object], response["data"])["artifacts"])


def text_of(response: dict[str, object], name: str) -> str:
    return Path(artifacts_of(response)[name]["path"]).read_text(encoding="utf-8")


def called_nodes(workspace: dict[str, str], response: dict[str, object]) -> list[str]:
    """The node of every visit that made a model call, in the order the calls were made."""
    path = Path(workspace["runtime"]) / "json-storage" / cast(str, response["session_id"]) / "records.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [
        record["node_id"]
        for record in records
        if isinstance(record.get("details"), dict) and "provider" in record["details"]
    ]


def editor_entries(response: dict[str, object]) -> str:
    """The entries the editor was given, cut out of its recorded prompt."""
    prompt = text_of(response, "COMPOSE.prompt.1.1")
    return prompt.split("Entries:\n")[1].split("\n\nWrite the title of the digest")[0]


class TestDocumentationDigest:
    def test_the_run_delivers_the_assembled_markdown_and_its_pdf(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(REPLIES))
        one, two, missing = f"{site}/one", f"{site}/two", f"{site}/missing"

        code, response = run_digest(workspace, [one, two, missing], capsys)

        assert code == 0, response
        assert response["workflow_status"] == "completed"
        assert text_of(response, "digest_md") == digest_of(
            entry(one, "Release one", "The first release."),
            entry(two, "Releases A and B", "A release of A and B."),
            entry(missing, missing, "This page could not be read."),
        )
        assert Path(artifacts_of(response)["digest_pdf"]["path"]).read_bytes().startswith(b"%PDF-")

    def test_every_page_reaches_the_editor_summarized_split_or_marked_not_read(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(REPLIES))
        one, two, missing = f"{site}/one", f"{site}/two", f"{site}/missing"

        _, response = run_digest(workspace, [one, two, missing], capsys)

        assert editor_entries(response) == "\n\n".join(
            [
                entry(one, "Release one", "The first release."),
                entry(two, "Releases A and B", "A release of A and B."),
                entry(missing, missing, "This page could not be read."),
            ]
        )
        assert called_nodes(workspace, response) == [
            "SUMMARIZE",
            "SUMMARIZE",
            "SUMMARIZE_CHUNK",
            "SUMMARIZE_CHUNK",
            "SUMMARIZE_PARTS",
            "COMPOSE",
        ]

    def test_the_model_reads_the_text_of_the_page_not_its_markup(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(REPLIES))

        _, response = run_digest(workspace, [f"{site}/one", f"{site}/two"], capsys)

        prompt = text_of(response, "SUMMARIZE.prompt.1.1")
        assert "Release one\n\nThe first release." in prompt
        assert "Menu" not in prompt
        assert "<main>" not in prompt

    def test_one_working_artifact_serves_every_page(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(REPLIES))

        _, response = run_digest(workspace, [f"{site}/one", f"{site}/two", f"{site}/missing"], capsys)

        own = sorted(name for name in artifacts_of(response) if "." not in name)
        assert own == ["digest_md", "digest_pdf", "page_html", "page_text"]
        assert "B" * 100 in text_of(response, "page_text")

    def test_the_source_lines_are_the_engine_s_whatever_the_editor_answers(self, site, tmp_path, capsys):
        editor = json.dumps({"digest_title": "A digest", "digest_intro": "Two releases, see [x](https://x)."})
        workspace = build_workspace(tmp_path, [page_reply("Release one", "The first release."), editor])
        one = f"{site}/one"

        code, response = run_digest(workspace, [one], capsys)

        assert code == 0, response
        opening = "# A digest\n\nTwo releases, see [x](https://x).\n\n"
        assert text_of(response, "digest_md") == opening + entry(one, "Release one", "The first release.") + "\n"

    def test_a_digest_the_model_cannot_compose_fails_the_run_and_writes_no_document(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, [page_reply("Release one", "The first release."), NO_SUCH_MODEL])

        code, response = run_digest(workspace, [f"{site}/one"], capsys)

        assert code == 3
        assert cast(dict[str, object], response["data"])["current_node"] == "COMPOSE"
        assert "digest_unavailable" in cast(dict[str, str], response["errors"])["COMPOSE"]
        assert "digest_pdf" not in artifacts_of(response)


def plan_reply(*numbers: object) -> str:
    return json.dumps({"sections": list(numbers)})


HEADINGS_REPLIES: list[object] = [
    plan_reply(2),
    page_reply("New features", "A faster parser."),
    page_reply("Request for Comments 1", "The legacy text."),
    plan_reply(),
    EDITOR_REPLY,
]


def headings_first_entries(site: str) -> list[str]:
    sections, legacy, off, missing = (f"{site}/{name}" for name in ("sections", "legacy", "off", "missing"))
    return [
        entry(sections, "New features", "A faster parser."),
        entry(legacy, "Request for Comments 1", "The legacy text."),
        entry(off, off, "This page was left out as not relevant to the topic."),
        entry(missing, missing, "This page could not be read."),
    ]


class TestDocumentationDigestHeadingsFirst:
    def test_the_run_delivers_the_assembled_markdown_and_its_pdf(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(HEADINGS_REPLIES))
        pages = [f"{site}/sections", f"{site}/legacy", f"{site}/off", f"{site}/missing"]

        code, response = run_digest(workspace, pages, capsys, HEADINGS_FIRST)

        assert code == 0, response
        assert text_of(response, "digest_md") == digest_of(*headings_first_entries(site))
        assert Path(artifacts_of(response)["digest_pdf"]["path"]).read_bytes().startswith(b"%PDF-")

    def test_every_page_reaches_the_editor_focused_read_whole_left_out_or_not_read(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(HEADINGS_REPLIES))
        pages = [f"{site}/sections", f"{site}/legacy", f"{site}/off", f"{site}/missing"]

        _, response = run_digest(workspace, pages, capsys, HEADINGS_FIRST)

        assert editor_entries(response) == "\n\n".join(headings_first_entries(site))
        assert called_nodes(workspace, response) == ["PLAN", "SUMMARIZE", "SUMMARIZE", "PLAN", "COMPOSE"]

    def test_the_plan_reads_the_outline_and_the_summary_only_the_chosen_sections(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(HEADINGS_REPLIES))

        _, response = run_digest(workspace, [f"{site}/sections", f"{site}/legacy"], capsys, HEADINGS_FIRST)

        plan = text_of(response, "PLAN.prompt.1.1")
        assert "Outline:\n1. Releases\n2. New features\n3. Credits\n" in plan
        assert "A faster parser." not in plan
        summary = text_of(response, "SUMMARIZE.prompt.1.1")
        assert "Text:\nNew features\n\nA faster parser.\n" in summary
        assert "Thanks to everyone." not in summary

    def test_a_page_with_no_headings_is_read_whole_from_its_implied_body(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, [*HEADINGS_REPLIES[:3], EDITOR_REPLY])

        _, response = run_digest(workspace, [f"{site}/sections", f"{site}/legacy"], capsys, HEADINGS_FIRST)

        assert called_nodes(workspace, response) == ["PLAN", "SUMMARIZE", "SUMMARIZE", "COMPOSE"]
        summary = text_of(response, "SUMMARIZE.prompt.2.1")
        assert "Text:\nRequest for Comments: 1\n\n   The legacy text.\n" in summary

    @pytest.mark.parametrize("choice", [plan_reply(9), plan_reply("2"), plan_reply(True)])
    def test_a_choice_outside_the_outline_reads_the_page_whole(self, site, tmp_path, capsys, choice):
        workspace = build_workspace(tmp_path, [choice, page_reply("Releases", "Two sections."), EDITOR_REPLY])
        sections = f"{site}/sections"

        code, response = run_digest(workspace, [sections], capsys, HEADINGS_FIRST)

        assert code == 0, response
        assert called_nodes(workspace, response) == ["PLAN", "SUMMARIZE", "COMPOSE"]
        summary = text_of(response, "SUMMARIZE.prompt.1.1")
        assert "A faster parser." in summary
        assert "Thanks to everyone." in summary
        assert text_of(response, "digest_md") == digest_of(entry(sections, "Releases", "Two sections."))

    def test_chosen_sections_still_too_large_are_split_part_by_part(self, site, tmp_path, capsys):
        replies: list[object] = [
            plan_reply(2),
            OVERFLOW,
            "A part of the new features.",
            page_reply("New features", "A faster parser."),
            EDITOR_REPLY,
        ]
        workspace = build_workspace(tmp_path, replies)
        sections = f"{site}/sections"

        code, response = run_digest(workspace, [sections], capsys, HEADINGS_FIRST)

        assert code == 0, response
        assert called_nodes(workspace, response) == [
            "PLAN",
            "SUMMARIZE",
            "SUMMARIZE_CHUNK",
            "SUMMARIZE_PARTS",
            "COMPOSE",
        ]
        part = text_of(response, "SUMMARIZE_CHUNK.prompt.1.1")
        assert "A faster parser." in part
        assert "Thanks to everyone." not in part
        assert text_of(response, "digest_md") == digest_of(entry(sections, "New features", "A faster parser."))
