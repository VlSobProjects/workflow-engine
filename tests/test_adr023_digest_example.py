"""The documentation-digest examples: the class 4 evidence of ADR 023.

The shipped definitions are run end to end through the CLI with the content add-on named in
`external_modules`, their pages served by a loopback server and their model steps answered by the
`fake` adapter, so no run reaches a network. The whole-page digest covers the ways a page reaches it:
read and summarized at once, refused by the model as too large or over the bound of the graph and
summarized part by part, and skipped because its address answers with an error. The judged and the
refined digests are run over the ways they add: every section judged by its text on the `judge`
provider in a phase over all pages before any summary, a page with no headings judged whole, a page
left out as holding nothing for the goal, a section over the judge's bound judged part by part, and
the chosen text summarized at once (judged) or section by section (refined) on the `worker`
provider. In all three, every entry and its source line is written by the engine from the entry
template, and the editor writes only the title and the opening paragraph.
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
JUDGED = EXAMPLES / "documentation-digest-judged.json"
REFINED = EXAMPLES / "documentation-digest-refined.json"

SMALL_PAGE = "<html><body><nav>Menu</nav><main><h1>Release one</h1><p>The first release.</p></main></body></html>"
# Two paragraphs of 5000 characters: two parts of the 6000 character budget the definition declares.
BIG_PAGE = f"<html><body><main><p>{'A' * 5000}</p><p>{'B' * 5000}</p></main></body></html>"

# A page whose outline is '1. Releases', '2. New features', '3. Credits'.
SECTIONED_PAGE = (
    "<html><body><main><h1>Releases</h1><h2>New features</h2><p>A faster parser.</p>"
    "<h2>Credits</h2><p>Thanks to everyone.</p></main></body></html>"
)
# A legacy page: a bare 'pre' fragment with no 'body' tags, no 'main' and no heading, read from its implied body.
LEGACY_PAGE = "<pre>Request for Comments: 1\n\n   The legacy text.</pre>"
OFF_TOPIC_PAGE = "<html><body><main><h2>Opening hours</h2><p>Nine to five.</p></main></body></html>"
# One section of 30000 characters: over the 20000 character bound of the judge, judged in two parts.
LONG_SECTION_PAGE = f"<html><body><main><h2>Long</h2><p>{'A' * 15000}</p><p>{'B' * 15000}</p></main></body></html>"
# Eleven paragraphs of 5600 characters: over the 60000 character bound of one summary call.
HUGE_PAGE = (
    "<html><body><main>" + "".join(f"<p>{letter * 5600}</p>" for letter in "CDEFGHIJKLM") + "</main></body></html>"
)

PAGES = {
    "/one": SMALL_PAGE,
    "/two": BIG_PAGE,
    "/sections": SECTIONED_PAGE,
    "/legacy": LEGACY_PAGE,
    "/off": OFF_TOPIC_PAGE,
    "/long": LONG_SECTION_PAGE,
    "/huge": HUGE_PAGE,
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


def build_workspace(tmp_path: Path, replies: list[object], judge: list[object] | None = None) -> dict[str, str]:
    """A workspace naming the content add-on and scripting the `fake` adapter.

    `local` and `worker` answer from `replies`, each from its own copy, and `judge` from `judge`.
    """
    providers = {
        "local": {"adapter": "fake", "model": "small-1", "options": {"replies": list(replies)}},
        "worker": {"adapter": "fake", "model": "worker-1", "options": {"replies": list(replies)}},
        "judge": {"adapter": "fake", "model": "judge-1", "options": {"replies": list(judge or [])}},
    }
    config = tmp_path / "workflow_engine_config.json"
    config.write_text(
        json.dumps(
            {
                "work_dir": (tmp_path / "runtime").as_posix(),
                "external_modules": ["workflow_engine_content", "workflow_engine_content.pdf"],
                "storage": {},
                "providers": providers,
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
        "goal:str=release notes",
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
    return prompt.split("Entries:\n")[1].split("\n\nWrite a title of at most ten words")[0]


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

    def test_a_page_over_the_bound_of_one_call_is_split_before_any_call(self, site, tmp_path, capsys):
        """A model server may truncate an overlong prompt and answer it, so the graph bounds the text first."""

        parts = [f"Part {number}." for number in range(11)]
        workspace = build_workspace(tmp_path, [*parts, page_reply("Huge", "Eleven parts."), EDITOR_REPLY])
        huge = f"{site}/huge"

        code, response = run_digest(workspace, [huge], capsys)

        assert code == 0, response
        assert called_nodes(workspace, response) == [*["SUMMARIZE_CHUNK"] * 11, "SUMMARIZE_PARTS", "COMPOSE"]
        assert text_of(response, "digest_md") == digest_of(entry(huge, "Huge", "Eleven parts."))

    def test_the_page_text_leaves_out_its_navigation(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, list(REPLIES))

        _, response = run_digest(workspace, [f"{site}/one"], capsys)

        assert "Menu" not in text_of(response, "page_text")


# /sections: 'Releases', 'New features', 'Credits'; /legacy is judged whole; /off holds nothing for the goal.
JUDGE_REPLIES: list[object] = ["no", "yes", "No.", "Yes, it does.", "no"]
NOTHING = "This page holds nothing for the goal."


def judged_entries(site: str) -> list[str]:
    sections, legacy, off, missing = (f"{site}/{name}" for name in ("sections", "legacy", "off", "missing"))
    return [
        entry(sections, "New features", "A faster parser."),
        entry(legacy, "Request for Comments 1", "The legacy text."),
        entry(off, off, NOTHING),
        entry(missing, missing, "This page could not be read."),
    ]


def four_pages(site: str) -> list[str]:
    return [f"{site}/sections", f"{site}/legacy", f"{site}/off", f"{site}/missing"]


JUDGED_REPLIES: list[object] = [
    page_reply("New features", "A faster parser."),
    page_reply("Request for Comments 1", "The legacy text."),
    EDITOR_REPLY,
]


class TestDocumentationDigestJudged:
    def test_the_run_delivers_the_assembled_markdown_and_its_pdf(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, JUDGED_REPLIES, JUDGE_REPLIES)

        code, response = run_digest(workspace, four_pages(site), capsys, JUDGED)

        assert code == 0, response
        assert text_of(response, "digest_md") == digest_of(*judged_entries(site))
        assert Path(artifacts_of(response)["digest_pdf"]["path"]).read_bytes().startswith(b"%PDF-")

    def test_every_section_is_judged_before_any_page_is_summarized(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, JUDGED_REPLIES, JUDGE_REPLIES)

        _, response = run_digest(workspace, four_pages(site), capsys, JUDGED)

        assert called_nodes(workspace, response) == [*["JUDGE"] * 5, "SUMMARIZE", "SUMMARIZE", "COMPOSE"]
        assert editor_entries(response) == "\n\n".join(judged_entries(site))

    def test_the_judge_reads_a_section_by_its_text_and_the_summary_only_the_chosen_ones(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, JUDGED_REPLIES, JUDGE_REPLIES)

        _, response = run_digest(workspace, four_pages(site), capsys, JUDGED)

        judged = text_of(response, "JUDGE.prompt.2.1")
        assert "Section:\nNew features\n\nA faster parser.\n" in judged
        assert "Thanks to everyone." not in judged
        summary = text_of(response, "SUMMARIZE.prompt.1.1")
        assert "Text:\nNew features\n\nA faster parser.\n" in summary
        assert "Thanks to everyone." not in summary

    def test_a_section_over_the_judge_s_bound_is_judged_part_by_part(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, [page_reply("Long", "Two letters."), EDITOR_REPLY], ["no", "yes"])
        long = f"{site}/long"

        code, response = run_digest(workspace, [long], capsys, JUDGED)

        assert code == 0, response
        assert called_nodes(workspace, response) == ["JUDGE_PART", "JUDGE_PART", "SUMMARIZE", "COMPOSE"]
        assert "B" * 100 in text_of(response, "JUDGE_PART.prompt.2.1")
        assert "A" * 100 in text_of(response, "SUMMARIZE.prompt.1.1")
        assert text_of(response, "digest_md") == digest_of(entry(long, "Long", "Two letters."))

    def test_a_judge_that_cannot_answer_fails_the_run(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, [EDITOR_REPLY], [NO_SUCH_MODEL])

        code, response = run_digest(workspace, [f"{site}/off"], capsys, JUDGED)

        assert code == 3
        assert "judge_unavailable" in cast(dict[str, str], response["errors"])["JUDGE"]


REFINED_REPLIES: list[object] = [
    "A faster parser.",
    page_reply("New features", "A faster parser."),
    "The legacy text.",
    page_reply("Request for Comments 1", "The legacy text."),
    EDITOR_REPLY,
]


class TestDocumentationDigestRefined:
    def test_the_run_delivers_the_assembled_markdown_and_its_pdf(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, REFINED_REPLIES, JUDGE_REPLIES)

        code, response = run_digest(workspace, four_pages(site), capsys, REFINED)

        assert code == 0, response
        assert text_of(response, "digest_md") == digest_of(*judged_entries(site))
        assert Path(artifacts_of(response)["digest_pdf"]["path"]).read_bytes().startswith(b"%PDF-")

    def test_the_chosen_sections_are_read_one_by_one_after_every_page_is_judged(self, site, tmp_path, capsys):
        workspace = build_workspace(tmp_path, REFINED_REPLIES, JUDGE_REPLIES)

        _, response = run_digest(workspace, four_pages(site), capsys, REFINED)

        assert called_nodes(workspace, response) == [*["JUDGE"] * 5, "REFINE", "FINAL", "REFINE", "FINAL", "COMPOSE"]

    def test_every_rewrite_carries_the_text_collected_so_far(self, site, tmp_path, capsys):
        replies: list[object] = [
            "Collected from A.",
            "Collected from A and B.",
            page_reply("Long", "A and B."),
            EDITOR_REPLY,
        ]
        workspace = build_workspace(tmp_path, replies, ["yes", "yes"])

        code, response = run_digest(workspace, [f"{site}/long"], capsys, REFINED)

        assert code == 0, response
        assert called_nodes(workspace, response) == ["JUDGE_PART", "JUDGE_PART", "REFINE", "REFINE", "FINAL", "COMPOSE"]
        first, second = text_of(response, "REFINE.prompt.1.1"), text_of(response, "REFINE.prompt.2.1")
        assert "(nothing yet)" in first and "A" * 100 in first and "B" * 100 not in first
        assert "Collected from A." in second and "B" * 100 in second
        assert "Collected from A and B." in text_of(response, "FINAL.prompt.1.1")
