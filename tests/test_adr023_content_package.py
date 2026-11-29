"""The content add-on package of ADR 023: fetching a page, the text of an HTML page and its sections.

Nothing here reaches a network. The fetch speaks HTTP, so it is tested against HTTP: a scripted server
on a loopback port answers each path the way the test needs, which is the only way to prove that a
status, a redirect or a slow answer becomes the error code the graph routes on.
"""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from workflow_engine.bootstrap.component_loader import ComponentLoader
from workflow_engine.bootstrap.config_loader import WorkflowEngineConfiguration
from workflow_engine.exceptions import FunctionRuntimeError
from workflow_engine.models.state import ActionParameter, StateModel, StateReadOnlyView
from workflow_engine.output import WorkflowArtifact
from workflow_engine.registry.function_registry import FUNCTION_REGISTRY
from workflow_engine_content.fetch import (
    FETCH_BODY_NOT_TEXT,
    FETCH_BODY_TOO_LARGE,
    FETCH_CONNECTION_ERROR,
    FETCH_HTTP_STATUS,
    FETCH_SCHEME_REFUSED,
    FETCH_TIMEOUT,
    FETCH_TOO_MANY_REDIRECTS,
    USER_AGENT,
    fetch_url_to_artifact,
)
from workflow_engine_content.html_sections import (
    HTML_SECTIONS_INVALID,
    HTML_SECTIONS_NONE_CHOSEN,
    HTML_SECTIONS_OUT_OF_RANGE,
    html_outline_to_artifact,
    html_sections_to_artifact,
    html_sections_to_params,
)
from workflow_engine_content.html_text import (
    HTML_TEXT_EMPTY,
    HTML_TEXT_INVALID_TAGS,
    HTML_TEXT_NO_TAG,
    extract_html_text,
    html_text_to_artifact,
)

PACKAGE_NAME = "workflow_engine_content"
PACKAGE_FUNCTIONS = (
    "fetch_url_to_artifact",
    "html_text_to_artifact",
    "html_outline_to_artifact",
    "html_sections_to_artifact",
    "html_sections_to_params",
)

PAGE = "<html><head><title>T</title></head><body><main><p>Caf\xe9 \u2014 \u201cquoted\u201d</p></main></body></html>"

# path -> (status, headers, body, delay in seconds)
ROUTES: dict[str, tuple[int, dict[str, str], bytes, float]] = {
    "/page": (200, {"Content-Type": "text/html; charset=utf-8"}, PAGE.encode("utf-8"), 0.0),
    "/latin": (200, {"Content-Type": "text/html; charset=iso-8859-1"}, "<p>caf\xe9</p>".encode("latin-1"), 0.0),
    "/no-charset": (200, {"Content-Type": "text/html"}, "<p>caf\xe9</p>".encode(), 0.0),
    "/bad-bytes": (200, {"Content-Type": "text/html; charset=utf-8"}, b"<p>\xff\xfe\xfa</p>", 0.0),
    "/missing": (404, {"Content-Type": "text/plain"}, b"not here", 0.0),
    "/broken": (500, {"Content-Type": "text/plain"}, b"broken", 0.0),
    "/big": (200, {"Content-Type": "text/plain"}, b"x" * 2048, 0.0),
    "/slow": (200, {"Content-Type": "text/plain"}, b"late", 1.0),
    "/to-page": (302, {"Location": "/page"}, b"", 0.0),
    "/to-to-page": (301, {"Location": "/to-page"}, b"", 0.0),
    "/loop": (302, {"Location": "/loop"}, b"", 0.0),
    "/to-ftp": (302, {"Location": "ftp://example.invalid/file"}, b"", 0.0),
    "/redirect-without-location": (302, {}, b"", 0.0),
}


class _RoutedHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def do_GET(self) -> None:
        self.server.user_agents.append(self.headers.get("User-Agent"))
        status, headers, body, delay = ROUTES[self.path]
        if delay:
            time.sleep(delay)
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class _UndeclaredLengthHandler(_RoutedHandler):
    """Answer a big body with no Content-Length, so only reading it can find it too large."""

    def do_GET(self) -> None:
        self.server.user_agents.append(self.headers.get("User-Agent"))
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"y" * 4096)


def _serve(handler: type[BaseHTTPRequestHandler]) -> Iterator[ThreadingHTTPServer]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    server.user_agents = []
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _url(server: ThreadingHTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def routed_server() -> Iterator[ThreadingHTTPServer]:
    yield from _serve(_RoutedHandler)


@pytest.fixture
def base_url(routed_server) -> str:
    return _url(routed_server)


@pytest.fixture
def undeclared_length_url() -> Iterator[str]:
    for server in _serve(_UndeclaredLengthHandler):
        yield _url(server)


@pytest.fixture
def build_state(tmp_path):
    def build(artifacts: dict[str, WorkflowArtifact] | None = None) -> StateReadOnlyView:
        state = StateModel(
            timestamp=datetime.now(tz=UTC),
            work_dir=tmp_path,
            schema_version="1",
            flow_id="test",
            session_id="test-session-id",
            params={"unused": ActionParameter.create(name="unused", value="", source_node_id="test_node_id")},
            artifacts=artifacts or {},
            current_node_id="test_node_id",
        )
        return StateReadOnlyView.from_state(state)

    return build


def html_artifact(tmp_path: Path, html: str, name: str = "page") -> dict[str, WorkflowArtifact]:
    relative = Path(f"{name}.html")
    target = tmp_path / "artifacts" / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    return {name: WorkflowArtifact(relative, datetime.now(tz=UTC), description="source")}


def artifact_text(tmp_path: Path, relative: str) -> str:
    return (tmp_path / "artifacts" / relative).read_text(encoding="utf-8")


class TestFetch:
    def test_the_body_is_written_to_an_artifact_and_never_to_a_parameter(self, base_url, build_state, tmp_path):
        result = fetch_url_to_artifact(url=f"{base_url}/page", artifact_name="page", state=build_state())

        assert result.error_code is None
        assert result.param_writes is None or result.param_writes == {}
        assert result.artifacts["page"].relative_path == Path("page.html")
        assert artifact_text(tmp_path, "page.html") == PAGE

    def test_the_output_is_the_address_the_body_finally_came_from(self, base_url, build_state):
        result = fetch_url_to_artifact(url=f"{base_url}/to-to-page", artifact_name="page", state=build_state())

        assert result.error_code is None
        assert result.output_text == f"{base_url}/page"

    def test_the_declared_charset_decodes_the_body_written_as_utf8(self, base_url, build_state, tmp_path):
        fetch_url_to_artifact(url=f"{base_url}/latin", artifact_name="latin", state=build_state())

        assert artifact_text(tmp_path, "latin.html") == "<p>caf\xe9</p>"

    def test_a_body_without_a_charset_is_read_as_utf8(self, base_url, build_state, tmp_path):
        fetch_url_to_artifact(url=f"{base_url}/no-charset", artifact_name="plain", state=build_state())

        assert artifact_text(tmp_path, "plain.html") == "<p>caf\xe9</p>"

    def test_the_request_names_the_engine_as_its_agent(self, routed_server, build_state):
        fetch_url_to_artifact(url=f"{_url(routed_server)}/page", artifact_name="page", state=build_state())

        assert routed_server.user_agents == [USER_AGENT]

    @pytest.mark.parametrize(
        ("path", "code"),
        [
            ("/missing", FETCH_HTTP_STATUS),
            ("/broken", FETCH_HTTP_STATUS),
            ("/redirect-without-location", FETCH_HTTP_STATUS),
            ("/bad-bytes", FETCH_BODY_NOT_TEXT),
            ("/to-ftp", FETCH_SCHEME_REFUSED),
        ],
    )
    def test_each_failure_arrives_under_its_own_code(self, base_url, build_state, tmp_path, path, code):
        result = fetch_url_to_artifact(url=f"{base_url}{path}", artifact_name="page", state=build_state())

        assert result.error_code == code
        assert result.error_msg
        assert not result.artifacts
        assert not (tmp_path / "artifacts" / "page.html").exists()

    def test_a_body_declared_over_its_bound_fails_and_is_never_cut(self, base_url, build_state, tmp_path):
        result = fetch_url_to_artifact(url=f"{base_url}/big", artifact_name="big", state=build_state(), max_bytes=1024)

        assert result.error_code == FETCH_BODY_TOO_LARGE
        assert not (tmp_path / "artifacts" / "big.html").exists()

    def test_a_body_over_its_bound_without_a_declared_length_fails(self, undeclared_length_url, build_state):
        result = fetch_url_to_artifact(
            url=f"{undeclared_length_url}/any", artifact_name="big", state=build_state(), max_bytes=1024
        )

        assert result.error_code == FETCH_BODY_TOO_LARGE

    def test_a_body_exactly_at_its_bound_is_accepted(self, base_url, build_state):
        result = fetch_url_to_artifact(url=f"{base_url}/big", artifact_name="big", state=build_state(), max_bytes=2048)

        assert result.error_code is None

    def test_a_slow_answer_is_a_timeout(self, base_url, build_state):
        result = fetch_url_to_artifact(
            url=f"{base_url}/slow", artifact_name="slow", state=build_state(), timeout_seconds=0.2
        )

        assert result.error_code == FETCH_TIMEOUT

    def test_a_redirect_loop_stops_at_the_bound(self, base_url, build_state):
        result = fetch_url_to_artifact(url=f"{base_url}/loop", artifact_name="loop", state=build_state())

        assert result.error_code == FETCH_TOO_MANY_REDIRECTS

    def test_the_redirect_bound_counts_the_redirects_followed(self, base_url, build_state):
        two_redirects = f"{base_url}/to-to-page"

        refused = fetch_url_to_artifact(url=two_redirects, artifact_name="a", state=build_state(), max_redirects=1)
        accepted = fetch_url_to_artifact(url=two_redirects, artifact_name="b", state=build_state(), max_redirects=2)

        assert refused.error_code == FETCH_TOO_MANY_REDIRECTS
        assert accepted.error_code is None

    @pytest.mark.parametrize("url", ["file:///etc/hosts", "ftp://example.invalid/file", "data:text/plain,hi"])
    def test_a_scheme_other_than_http_is_refused_before_any_request(self, build_state, url):
        result = fetch_url_to_artifact(url=url, artifact_name="page", state=build_state())

        assert result.error_code == FETCH_SCHEME_REFUSED

    def test_a_host_that_cannot_be_reached_is_a_connection_error(self, build_state):
        with ThreadingHTTPServer(("127.0.0.1", 0), _RoutedHandler) as probe:
            closed_port = probe.server_address[1]

        result = fetch_url_to_artifact(url=f"http://127.0.0.1:{closed_port}/", artifact_name="p", state=build_state())

        assert result.error_code == FETCH_CONNECTION_ERROR

    def test_an_existing_artifact_name_is_refused(self, base_url, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<p>old</p>", name="page"))

        result = fetch_url_to_artifact(url=f"{base_url}/page", artifact_name="page", state=state)

        assert result.error_code == "artifact_overwritten"

    def test_allow_overwrite_rewrites_the_artifact_the_name_registers(self, base_url, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<p>old</p>", name="page"))

        result = fetch_url_to_artifact(url=f"{base_url}/page", artifact_name="page", state=state, allow_overwrite=True)

        assert result.error_code is None
        assert result.artifacts["page"].relative_path == Path("page.html")
        assert artifact_text(tmp_path, "page.html") == PAGE

    def test_allow_overwrite_does_not_move_a_name_to_another_path(self, base_url, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<p>old</p>", name="page"))

        result = fetch_url_to_artifact(
            url=f"{base_url}/page", artifact_name="page", state=state, artifact_path="other.html", allow_overwrite=True
        )

        assert result.error_code == "artifact_overwritten"
        assert not (tmp_path / "artifacts" / "other.html").exists()

    def test_allow_overwrite_does_not_take_the_path_of_another_artifact(self, base_url, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<p>old</p>", name="page"))

        result = fetch_url_to_artifact(
            url=f"{base_url}/page", artifact_name="other", state=state, artifact_path="page.html", allow_overwrite=True
        )

        assert result.error_code == "artifact_path_conflict"
        assert artifact_text(tmp_path, "page.html") == "<p>old</p>"

    @pytest.mark.parametrize(
        "bounds", [{"timeout_seconds": 0}, {"max_bytes": 0}, {"max_redirects": -1}], ids=["timeout", "bytes", "hops"]
    )
    def test_a_bound_that_is_not_positive_fails_the_run(self, build_state, bounds):
        with pytest.raises(FunctionRuntimeError):
            fetch_url_to_artifact(url="http://127.0.0.1/", artifact_name="page", state=build_state(), **bounds)


class TestHtmlText:
    def test_the_first_listed_tag_that_occurs_gives_the_text(self):
        html = "<body><nav>Menu</nav><article><p>Story</p></article><main><p>Content</p></main></body>"

        assert extract_html_text(html, ("main", "article", "body")) == ("main", "Content")

    def test_the_default_falls_back_to_the_whole_body(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<html><body><p>One</p><p>Two</p></body></html>"))

        result = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state)

        assert result.error_code is None
        assert result.output_text == "body"
        assert artifact_text(tmp_path, "text.txt") == "One\n\nTwo\n"

    def test_a_page_without_body_tags_is_read_from_its_implied_body(self, build_state, tmp_path):
        html = "<head><title>RFC 1</title><style>p{}</style></head><pre>Request for Comments: 1\n\n   Text.</pre>"
        state = build_state(html_artifact(tmp_path, html))

        result = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state)

        assert result.error_code is None
        assert result.output_text == "body"
        assert artifact_text(tmp_path, "text.txt") == "Request for Comments: 1\n\n   Text.\n"

    def test_the_implied_body_leaves_out_a_title_outside_a_head(self):
        assert extract_html_text("<title>Title</title><p>Text</p>", ("body",)) == ("body", "Text")

    def test_a_head_without_its_end_tag_ends_at_the_first_element_that_cannot_sit_in_it(self):
        assert extract_html_text("<html><head><title>T</title><p>Hello world", ("body",)) == ("body", "Hello world")
        html = "<head><meta charset=utf-8><title>T</title>\n<pre>RFC text</pre>"
        assert extract_html_text(html, ("main", "article", "body")) == ("body", "RFC text")

    def test_a_head_without_its_end_tag_ends_at_visible_text(self):
        assert extract_html_text("<head><title>T</title>Loose text", ("body",)) == ("body", "Loose text")

    def test_a_listed_body_always_occurs_so_a_tag_after_it_is_never_reached(self):
        assert extract_html_text("<pre>code</pre>", ("main", "body", "pre")) == ("body", "code")

    def test_a_body_in_the_markup_is_read_as_before(self):
        html = "<html><head><title>T</title></head><body><p>Inside</p></body></html>"

        assert extract_html_text(html, ("body",)) == ("body", "Inside")

    def test_a_list_without_body_does_not_imply_one(self):
        assert extract_html_text("<p>fragment</p>", ("main", "article")) == (None, "")

    def test_every_occurrence_is_kept_in_document_order_and_a_nested_one_once(self):
        html = "<body><article>First<article>Inner</article></article><p>between</p><article>Last</article></body>"

        tag, text = extract_html_text(html, ("article",))

        assert tag == "article"
        assert text == "First\n\nInner\n\nLast"

    def test_scripts_styles_and_markup_are_dropped(self):
        html = (
            "<main><style>p{color:red}</style><script>var x = '<p>no</p>';</script>"
            "<noscript>enable js</noscript><p>Kept <b>bold</b> and <a href='/x'>linked</a>.</p></main>"
        )

        assert extract_html_text(html, ("main",)) == ("main", "Kept bold and linked.")

    def test_blocks_separate_paragraphs_lines_break_and_whitespace_collapses(self):
        html = "<main><h1>Title</h1>\n  <p>one\n   two</p><ul><li>a</li><li>b</li></ul><p>x<br>y</p></main>"

        assert extract_html_text(html, ("main",)) == ("main", "Title\n\none two\n\na\n\nb\n\nx\ny")

    def test_pre_keeps_its_whitespace(self):
        html = "<main><pre>def f():\n    return 1</pre></main>"

        assert extract_html_text(html, ("main",)) == ("main", "def f():\n    return 1")

    def test_entities_are_decoded(self):
        assert extract_html_text("<main><p>a &amp; b &mdash; &#8220;c&#8221;</p></main>", ("main",)) == (
            "main",
            "a & b \u2014 \u201cc\u201d",
        )

    def test_tag_names_are_matched_without_regard_to_case(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<BODY><MAIN><p>Upper</p></MAIN></BODY>"))

        result = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state, tags=["Main"])

        assert result.output_text == "main"
        assert artifact_text(tmp_path, "text.txt") == "Upper\n"

    def test_a_list_none_of_whose_tags_occurs_is_an_error(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<div><p>fragment</p></div>"))

        result = html_text_to_artifact(
            source_artifact_name="page", artifact_name="text", state=state, tags=["main", "article"]
        )

        assert result.error_code == HTML_TEXT_NO_TAG
        assert not (tmp_path / "artifacts" / "text.txt").exists()

    def test_a_tag_with_no_visible_text_is_an_error_not_an_empty_text(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<body><main> <script>x()</script> </main></body>"))

        result = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state)

        assert result.error_code == HTML_TEXT_EMPTY
        assert not (tmp_path / "artifacts" / "text.txt").exists()

    @pytest.mark.parametrize("tags", [[], ["div.content"], ["#main"], [""], [3], "main"])
    def test_anything_but_a_list_of_tag_names_is_refused(self, build_state, tmp_path, tags):
        state = build_state(html_artifact(tmp_path, "<main>x</main>"))

        result = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state, tags=tags)

        assert result.error_code == HTML_TEXT_INVALID_TAGS

    def test_an_unknown_source_artifact_is_refused(self, build_state):
        result = html_text_to_artifact(source_artifact_name="absent", artifact_name="text", state=build_state())

        assert result.error_code == "artifact_not_found"

    def test_an_existing_text_artifact_is_refused_unless_overwrite_is_allowed(self, build_state, tmp_path):
        artifacts = html_artifact(tmp_path, "<main>New</main>")
        artifacts["text"] = WorkflowArtifact(Path("text.txt"), datetime.now(tz=UTC), description="old text")
        (tmp_path / "artifacts" / "text.txt").write_text("Old\n", encoding="utf-8")
        state = build_state(artifacts)

        refused = html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state)
        rewritten = html_text_to_artifact(
            source_artifact_name="page", artifact_name="text", state=state, allow_overwrite=True
        )

        assert refused.error_code == "artifact_overwritten"
        assert rewritten.error_code is None
        assert artifact_text(tmp_path, "text.txt") == "New\n"


SECTIONED = (
    "<html><head><title>Guide</title></head><body><nav><h2>Menu</h2></nav><main>"
    "<p>Read this first.</p>"
    "<h2>Overview</h2><p>What it is.</p>"
    "<h2>Request <code>Methods</code></h2><p>GET and POST.</p><h3>Safe methods</h3><p>GET is safe.</p>"
    "<h1>Part two</h1><p>Between.</p>"
    "<h2>Status Codes</h2><p>200 and 404.</p>"
    "</main></body></html>"
)
SECTIONED_OUTLINE = (
    "0. (text before the first heading)\n1. Overview\n2. Request Methods\n3. Part two\n4. Status Codes\n"
)


class TestHtmlOutline:
    def test_the_outline_numbers_the_sections_and_its_output_is_their_count(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert result.error_code is None
        assert result.output_text == "4"
        assert artifact_text(tmp_path, "outline.txt") == SECTIONED_OUTLINE

    def test_section_0_is_listed_only_when_it_carries_text(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main> <h2>Only</h2><p>x</p></main>"))

        result = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert result.output_text == "1"
        assert artifact_text(tmp_path, "outline.txt") == "1. Only\n"

    def test_a_page_with_no_headings_has_0_sections_and_lists_its_text_as_section_0(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<pre>legacy text</pre>"))

        result = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert result.error_code is None
        assert result.output_text == "0"
        assert artifact_text(tmp_path, "outline.txt") == "0. (text before the first heading)\n"

    def test_the_heading_tag_sets_the_level_and_lower_headings_stay_inside(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        h1 = html_outline_to_artifact(
            source_artifact_name="page", artifact_name="h1", state=state, heading_tag="H1", artifact_path="h1.txt"
        )
        h3 = html_outline_to_artifact(
            source_artifact_name="page", artifact_name="h3", state=state, heading_tag="h3", artifact_path="h3.txt"
        )

        assert h1.output_text == "1"
        assert artifact_text(tmp_path, "h1.txt") == "0. (text before the first heading)\n1. Part two\n"
        assert h3.output_text == "5"
        assert "3. Safe methods\n" in artifact_text(tmp_path, "h3.txt")

    def test_a_heading_without_text_is_listed_as_such(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><h2><img src='x'></h2><p>body</p></main>"))

        html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert artifact_text(tmp_path, "outline.txt") == "1. (heading without text)\n"

    def test_an_empty_heading_the_markup_never_closes_is_a_section_of_its_own(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><h2><h2>B</h2><p>x</p></main>"))

        result = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert result.output_text == "2"
        assert artifact_text(tmp_path, "outline.txt") == "1. (heading without text)\n2. B\n"

    def test_a_heading_the_markup_never_closes_ends_its_title_at_the_next_block(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><h2>Open<p>text</p><h2>Next</h2></main>"))

        html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert artifact_text(tmp_path, "outline.txt") == "1. Open\n2. Next\n"

    def test_the_container_is_chosen_as_for_the_text_and_its_codes_are_shared(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<div><h2>A</h2></div>"))

        no_tag = html_outline_to_artifact(
            source_artifact_name="page", artifact_name="outline", state=state, tags=["main"]
        )
        invalid = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state, tags=[])
        absent = html_outline_to_artifact(source_artifact_name="absent", artifact_name="outline", state=state)
        implied = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert no_tag.error_code == HTML_TEXT_NO_TAG
        assert invalid.error_code == HTML_TEXT_INVALID_TAGS
        assert absent.error_code == "artifact_not_found"
        assert implied.error_code is None
        assert artifact_text(tmp_path, "outline.txt") == "1. A\n"

    def test_a_container_with_no_visible_text_is_an_error(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><script>x()</script></main>"))

        result = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)

        assert result.error_code == HTML_TEXT_EMPTY

    @pytest.mark.parametrize("heading_tag", ["h7", "p", "", 2])
    def test_a_heading_tag_other_than_h1_to_h6_fails_the_run(self, build_state, tmp_path, heading_tag):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        with pytest.raises(FunctionRuntimeError):
            html_outline_to_artifact(
                source_artifact_name="page", artifact_name="outline", state=state, heading_tag=heading_tag
            )

    def test_an_existing_outline_is_refused_unless_overwrite_is_allowed(self, build_state, tmp_path):
        artifacts = html_artifact(tmp_path, SECTIONED)
        artifacts["outline"] = WorkflowArtifact(Path("outline.txt"), datetime.now(tz=UTC), description="old")
        (tmp_path / "artifacts" / "outline.txt").write_text("Old\n", encoding="utf-8")
        state = build_state(artifacts)

        refused = html_outline_to_artifact(source_artifact_name="page", artifact_name="outline", state=state)
        rewritten = html_outline_to_artifact(
            source_artifact_name="page", artifact_name="outline", state=state, allow_overwrite=True
        )

        assert refused.error_code == "artifact_overwritten"
        assert rewritten.error_code is None
        assert artifact_text(tmp_path, "outline.txt") == SECTIONED_OUTLINE


class TestHtmlSections:
    def test_the_chosen_sections_are_written_in_document_order_under_their_headings(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[4, 2, 4], state=state
        )

        assert result.error_code is None
        assert result.output_text == "2, 4"
        assert artifact_text(tmp_path, "text.txt") == (
            "Request Methods\n\nGET and POST.\n\nSafe methods\n\nGET is safe.\n\nStatus Codes\n\n200 and 404.\n"
        )

    def test_a_higher_heading_ends_a_section_and_starts_its_own(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        html_sections_to_artifact(source_artifact_name="page", artifact_name="text", sections=[3], state=state)

        assert artifact_text(tmp_path, "text.txt") == "Part two\n\nBetween.\n"

    def test_section_0_is_the_text_before_the_first_heading(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        html_sections_to_artifact(source_artifact_name="page", artifact_name="text", sections=[0], state=state)

        assert artifact_text(tmp_path, "text.txt") == "Read this first.\n"

    def test_the_text_is_rendered_as_by_html_text(self, build_state, tmp_path):
        html = "<main><h2>Code</h2><pre>def f():\n    return 1</pre><p>a &amp; b<br>c</p></main>"
        state = build_state(html_artifact(tmp_path, html))

        html_sections_to_artifact(source_artifact_name="page", artifact_name="text", sections=[1], state=state)

        assert artifact_text(tmp_path, "text.txt") == extract_html_text(html, ("main",))[1] + "\n"

    def test_the_heading_tag_cuts_as_in_the_outline(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[3], state=state, heading_tag="h3"
        )

        assert artifact_text(tmp_path, "text.txt") == "Safe methods\n\nGET is safe.\n"

    @pytest.mark.parametrize("sections", [["2"], [True], [1.0], [None], "2", 2, {"sections": [2]}, None, [[2]]])
    def test_anything_but_a_list_of_integers_is_invalid(self, build_state, tmp_path, sections):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=sections, state=state
        )

        assert result.error_code == HTML_SECTIONS_INVALID
        assert not (tmp_path / "artifacts" / "text.txt").exists()

    @pytest.mark.parametrize("sections", [[5], [-1], [1, 9]])
    def test_a_number_outside_the_outline_is_out_of_range(self, build_state, tmp_path, sections):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=sections, state=state
        )

        assert result.error_code == HTML_SECTIONS_OUT_OF_RANGE
        assert not (tmp_path / "artifacts" / "text.txt").exists()

    def test_section_0_without_text_is_out_of_range(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><h2>Only</h2><p>x</p></main>"))

        result = html_sections_to_artifact(source_artifact_name="page", artifact_name="text", sections=[0], state=state)

        assert result.error_code == HTML_SECTIONS_OUT_OF_RANGE

    def test_an_empty_choice_is_none_chosen(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_sections_to_artifact(source_artifact_name="page", artifact_name="text", sections=[], state=state)

        assert result.error_code == HTML_SECTIONS_NONE_CHOSEN
        assert not (tmp_path / "artifacts" / "text.txt").exists()

    def test_the_container_codes_are_shared(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<div><h2>A</h2></div>"))

        no_tag = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[1], state=state, tags=["main"]
        )
        absent = html_sections_to_artifact(
            source_artifact_name="absent", artifact_name="text", sections=[1], state=state
        )

        assert no_tag.error_code == HTML_TEXT_NO_TAG
        assert absent.error_code == "artifact_not_found"

    def test_an_existing_text_artifact_is_refused_unless_overwrite_is_allowed(self, build_state, tmp_path):
        artifacts = html_artifact(tmp_path, SECTIONED)
        artifacts["text"] = WorkflowArtifact(Path("text.txt"), datetime.now(tz=UTC), description="old text")
        (tmp_path / "artifacts" / "text.txt").write_text("Old\n", encoding="utf-8")
        state = build_state(artifacts)

        refused = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[1], state=state
        )
        rewritten = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[1], state=state, allow_overwrite=True
        )

        assert refused.error_code == "artifact_overwritten"
        assert rewritten.error_code is None
        assert artifact_text(tmp_path, "text.txt") == "Overview\n\nWhat it is.\n"


NAVIGATED = (
    "<html><body><div><nav class='menu'><p>Theme</p><nav class='inner'><ul><li><a href='#a'>Removed</a></li>"
    "</ul></div>"
    "<p>Intro.</p>"
    "<ul><li><a href='#removed'>Removed</a><ul><li><a href='#optparse'><code>optparse</code></a></li></ul></li>"
    "<li><a href='#new'>New</a></li></ul>"
    "<h2>Removed</h2><ul><li><code>aifc</code> is removed, see <a href='#pep'>PEP 594</a>.</li></ul>"
    "<ul><li><a href='https://example.org/'>External</a></li></ul>"
    "</body></html>"
)


class TestDroppingNavigation:
    def test_nav_and_lists_of_in_page_links_are_left_out_on_request(self):
        _, text = extract_html_text(NAVIGATED, ("body",), drop_navigation=True)

        assert text == "Intro.\n\nRemoved\n\naifc is removed, see PEP 594.\n\nExternal"

    def test_the_page_reads_as_before_by_default(self):
        _, text = extract_html_text(NAVIGATED, ("body",))

        assert "Theme" in text and "optparse" in text

    def test_a_nav_the_markup_never_closes_ends_with_its_parent(self):
        """A page whose menus leave 'nav' open must not lose its content to them."""

        html = "<body><div><nav><a href='/'>Home</a></div><main><p>Content.</p></main></body>"

        assert extract_html_text(html, ("main",), drop_navigation=True) == ("main", "Content.")

    def test_a_list_the_markup_never_closes_is_kept(self):
        html = "<body><p>Before.</p><ul><li><a href='#x'>X</a>"

        assert extract_html_text(html, ("body",), drop_navigation=True)[1] == "Before.\n\nX"

    def test_the_text_function_takes_the_option(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, NAVIGATED))

        html_text_to_artifact(source_artifact_name="page", artifact_name="text", state=state, drop_navigation=True)

        assert "optparse" not in artifact_text(tmp_path, "text.txt")

    def test_the_outline_and_the_sections_take_the_option(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, NAVIGATED))

        html_outline_to_artifact(
            source_artifact_name="page", artifact_name="outline", state=state, drop_navigation=True
        )
        html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=[0], state=state, drop_navigation=True
        )

        assert artifact_text(tmp_path, "outline.txt") == "0. (text before the first heading)\n1. Removed\n"
        assert artifact_text(tmp_path, "text.txt") == "Intro.\n"


class TestHtmlSectionsToParams:
    def test_the_numbers_and_the_texts_are_written_in_the_same_order(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))

        result = html_sections_to_params(
            source_artifact_name="page", numbers_param_name="numbers", texts_param_name="texts", state=state
        )

        assert result.error_code is None
        assert result.output_text == "5"
        numbers, texts = result.param_writes["numbers"], result.param_writes["texts"]
        assert numbers.value == deque([0, 1, 2, 3, 4])
        assert texts.value == deque(
            [
                "Read this first.",
                "Overview\n\nWhat it is.",
                "Request Methods\n\nGET and POST.\n\nSafe methods\n\nGET is safe.",
                "Part two\n\nBetween.",
                "Status Codes\n\n200 and 404.",
            ]
        )
        assert numbers.allow_overwrite is True and texts.allow_overwrite is True

    def test_the_numbers_are_those_the_sections_function_accepts(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, SECTIONED))
        numbers = html_sections_to_params(
            source_artifact_name="page", numbers_param_name="numbers", texts_param_name="texts", state=state
        ).param_writes["numbers"]

        result = html_sections_to_artifact(
            source_artifact_name="page", artifact_name="text", sections=list(numbers.value), state=state
        )

        assert result.error_code is None

    def test_a_page_with_no_heading_is_one_section_0(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><p>Only text.</p></main>"))

        result = html_sections_to_params(
            source_artifact_name="page", numbers_param_name="numbers", texts_param_name="texts", state=state
        )

        assert result.output_text == "1"
        assert result.param_writes["numbers"].value == deque([0])

    def test_a_section_with_no_text_is_left_out(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main><h2></h2><h2>Full</h2><p>x</p></main>"))

        result = html_sections_to_params(
            source_artifact_name="page", numbers_param_name="numbers", texts_param_name="texts", state=state
        )

        assert result.param_writes["numbers"].value == deque([2])

    def test_an_empty_container_is_the_error_of_the_text_function(self, build_state, tmp_path):
        state = build_state(html_artifact(tmp_path, "<main> </main>"))

        result = html_sections_to_params(
            source_artifact_name="page", numbers_param_name="numbers", texts_param_name="texts", state=state
        )

        assert result.error_code == HTML_TEXT_EMPTY
        assert result.param_writes == {}


class TestItLoadsAsAnExternalModule:
    def test_the_package_registers_its_functions_only_when_the_configuration_names_it(self) -> None:
        """The package is a plugin, not a core component: a bare install must not carry it.

        The registration is an import side effect, so proving it takes unregistering the functions and
        dropping the package from the import cache first - otherwise this test would only observe that
        the imports at the top of this module ran. See ADR 005.
        """
        saved = {name: FUNCTION_REGISTRY.pop(name) for name in PACKAGE_FUNCTIONS if name in FUNCTION_REGISTRY}
        cached = {name: module for name, module in sys.modules.items() if name.startswith(PACKAGE_NAME)}
        for name in cached:
            del sys.modules[name]
        try:
            bare = ComponentLoader(WorkflowEngineConfiguration()).load_all()
            assert not set(PACKAGE_FUNCTIONS) & set(bare["Core components"]["Functions"])
            assert not any(name.startswith(PACKAGE_NAME) for name in sys.modules)

            configured = ComponentLoader(WorkflowEngineConfiguration(external_modules=(PACKAGE_NAME,))).load_all()
            assert set(PACKAGE_FUNCTIONS) <= set(configured["External components"]["Functions"])
            assert not set(PACKAGE_FUNCTIONS) & set(configured["Core components"]["Functions"])
        finally:
            FUNCTION_REGISTRY.update(saved)
            sys.modules.update(cached)
