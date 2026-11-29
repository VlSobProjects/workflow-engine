"""The report viewer checked in a real browser, over reports of real runs of shipped examples. See ADR 022.

The model under the viewer is covered by `tests/test_adr022_report.py`; these tests cover what only a
browser shows: which tab is on screen, what folds, what opens, what the themes, a narrow screen and
printing do, and that the page says what it needs when scripts are off.
"""

import json
import re
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, expect

from tests.browser.conftest import BUDGET, Report
from workflow_engine.report.document import data_block

pytestmark = pytest.mark.browser

CASES = ["completed", "failed", "budget", "question"]
TABS = ["graph", "path", "parameters", "artifacts", "journal"]

Opener = Callable[..., Page]


@pytest.fixture
def open_report(page: Page, reports: dict[str, Report]) -> Iterator[Opener]:
    """Open a report by case, optionally at an anchor; no test ends with an error in the console."""
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

    def open_(case: str, anchor: str = "") -> Page:
        page.goto(reports[case].url + (f"#{anchor}" if anchor else ""))
        expect(page.locator("header.run h1")).to_be_visible()
        return page

    yield open_
    assert errors == []


def shown_panels(page: Page) -> list[str]:
    return [panel.get_attribute("id") or "" for panel in page.locator('section[role="tabpanel"]:visible').all()]


@pytest.mark.parametrize("case", CASES)
def test_the_report_opens_on_the_graph_with_one_panel_shown(open_report: Opener, case: str):
    page = open_report(case)

    assert shown_panels(page) == ["graph"]
    expect(page.locator("#tab-graph")).to_have_attribute("aria-selected", "true")
    expect(page.locator(".diagram svg a.gn").first).to_be_visible()


@pytest.mark.parametrize(
    ("case", "ending"),
    [
        ("completed", "Completed at WRITE_REPORT after 18 node visits."),
        ("failed", "Failed at WRITE_TABLE under pretty_table_no_data"),
        ("budget", f"the session budget of {BUDGET} node visits is spent."),
        ("question", "Paused at ASK_APPROVAL, waiting for an answer."),
    ],
)
def test_the_header_states_the_ending(open_report: Opener, case: str, ending: str):
    expect(open_report(case).locator("header.run .ending")).to_contain_text(ending)


@pytest.mark.parametrize(
    ("case", "heading"), [("budget", "session budget spent"), ("question", "waiting for an answer")]
)
def test_a_paused_session_shows_its_pending_block_with_the_command(open_report: Opener, case: str, heading: str):
    page = open_report(case)

    pending = page.locator("#pending")
    expect(pending.locator("h2")).to_contain_text(heading)
    expect(pending.locator(".cmd pre")).to_contain_text(reports_session(page))


@pytest.mark.parametrize("case", ["completed", "failed"])
def test_a_concluded_session_has_no_pending_block(open_report: Opener, case: str):
    expect(open_report(case).locator("#pending")).to_have_count(0)


def test_the_question_switches_between_as_presented_and_as_written(open_report: Opener):
    page = open_report("question")
    presented = page.get_by_role("button", name="As presented")
    written = page.get_by_role("button", name="As written")
    expect(presented).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#pending .tmpl .ref")).to_have_count(0)

    written.click()

    expect(written).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#pending .tmpl .ref").first).to_be_visible()


def test_every_tab_shows_its_own_panel_alone(open_report: Opener):
    page = open_report("completed")

    for tab in TABS:
        page.locator(f"#tab-{tab}").click()
        expect(page.locator(f"#tab-{tab}")).to_have_attribute("aria-selected", "true")
        assert shown_panels(page) == [tab]


def test_the_arrow_keys_move_between_tabs(open_report: Opener):
    page = open_report("completed")
    page.locator("#tab-graph").focus()

    page.keyboard.press("ArrowRight")
    expect(page.locator("#tab-path")).to_be_focused()
    assert shown_panels(page) == ["path"]

    page.keyboard.press("ArrowLeft")
    expect(page.locator("#tab-graph")).to_be_focused()
    assert shown_panels(page) == ["graph"]


def test_the_loop_of_the_path_folds_and_unfolds(open_report: Opener):
    page = open_report("completed")
    page.locator("#tab-path").click()
    head = page.locator(".loop-head")
    body = page.locator(".loop-body")
    expect(head).to_contain_text("Loop at POP_NEXT")
    expect(body).to_be_hidden()

    head.click()
    expect(page.locator(".loop-head")).to_have_attribute("aria-expanded", "true")
    expect(page.locator(".loop-body")).to_be_visible()
    expect(page.locator(".pass-body").first).to_be_hidden()

    page.locator(".pass-head").first.click()
    expect(page.locator(".pass-body").first).to_be_visible()

    page.locator(".loop-head").click()
    expect(page.locator(".loop-body")).to_be_hidden()


def test_a_node_opens_in_its_dialog_with_both_views_and_closes_by_keyboard(open_report: Opener):
    page = open_report("completed")

    page.locator("a.gn", has_text="WRITE_TABLE").click()

    dialog = page.locator("#node-dlg")
    expect(dialog).to_be_visible()
    expect(dialog.locator("h3")).to_have_text("WRITE_TABLE")
    expect(dialog.get_by_text("As written")).to_be_visible()
    expect(dialog.get_by_text("As built · effective transitions in order")).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page).not_to_have_url(re.compile(r"#node-"))


def test_the_graph_list_view_opens_the_same_dialog(open_report: Opener):
    page = open_report("completed")
    page.get_by_role("button", name="List").click()

    page.locator(".graph a.node", has_text="POP_NEXT").click()

    expect(page.locator("#node-dlg h3")).to_have_text("POP_NEXT")


def test_a_node_anchor_opens_its_dialog(open_report: Opener):
    page = open_report("question", "node-ask-approval")

    expect(page.locator("#node-dlg")).to_be_visible()
    expect(page.locator("#node-dlg h3")).to_have_text("ASK_APPROVAL")


def test_a_visit_anchor_inside_the_loop_opens_the_path_at_that_visit(open_report: Opener):
    page = open_report("completed")
    visit = page.locator(".loop .visit").last.get_attribute("id")
    assert visit

    page = open_report("completed", visit)

    expect(page.locator("#tab-path")).to_have_attribute("aria-selected", "true")
    expect(page.locator(f"#{visit}")).to_be_visible()


def test_a_parameter_anchor_opens_the_parameters_at_that_row(open_report: Opener):
    page = open_report("completed", "param-scan-root")

    assert shown_panels(page) == ["parameters"]
    expect(page.locator("#param-scan-root")).to_be_visible()
    expect(page.locator("#param-scan-root")).to_contain_text("input")


@pytest.mark.parametrize(("scheme", "background"), [("light", "rgb(246, 247, 249)"), ("dark", "rgb(18, 21, 28)")])
def test_the_page_follows_the_colour_scheme(open_report: Opener, page: Page, scheme: str, background: str):
    page.emulate_media(color_scheme=scheme)

    expect(open_report("completed").locator("body")).to_have_css("background-color", background)


@pytest.mark.parametrize("case", CASES)
def test_a_narrow_screen_scrolls_no_panel_sideways(open_report: Opener, page: Page, case: str):
    page.set_viewport_size({"width": 360, "height": 800})
    page = open_report(case)

    for tab in TABS:
        page.locator(f"#tab-{tab}").click()
        expect(page.locator(f"section#{tab}")).to_be_visible()
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"{tab} is {overflow}px wider than the screen"


def test_printing_shows_every_panel_and_no_navigation(open_report: Opener, page: Page):
    page = open_report("completed")

    page.emulate_media(media="print")

    assert shown_panels(page) == ["path", "graph", "parameters", "artifacts", "journal"]
    expect(page.locator("nav.sections")).to_be_hidden()
    expect(page.locator(".loop-body")).to_be_visible()
    expect(page.locator(".print-only .nodecard")).to_have_count(9)


def test_with_scripts_disabled_the_page_says_it_needs_javascript(browser: Browser, reports: dict[str, Report]):
    context = browser.new_context(java_script_enabled=False)
    try:
        page = context.new_page()
        page.goto(reports["completed"].url)

        # The text engine of Playwright does not search inside <noscript>; the body's text is what shows.
        assert "Open it with JavaScript enabled" in page.inner_text("body")
        expect(page.locator("#app")).to_be_empty()
    finally:
        context.close()


def reports_session(page: Page) -> str:
    return page.locator("header.run .facts .sid").text_content() or ""


def rewritten(report: Report, target: Path, change: Callable[[dict[str, Any]], None]) -> str:
    """A copy of a written report with its model changed, for a fact no run of a shipped example gives."""
    head, rest = report.path.read_text(encoding="utf-8").split('id="report-data">', 1)
    block, tail = rest.split("</script>", 1)
    model = json.loads(block)
    change(model)
    target.write_text(f'{head}id="report-data">{data_block(model)}</script>{tail}', encoding="utf-8")
    return target.as_uri()


def test_the_title_row_holds_the_flow_and_the_status_and_the_session_id_is_a_detail(
    open_report: Opener, reports: dict[str, Report]
):
    page = open_report("completed")

    expect(page.locator("header.run .title-row")).to_have_text("folder-inventory-to-csvcompleted")
    expect(page.locator("header.run .facts .sid")).to_have_text(reports["completed"].session_id)


def test_the_header_names_the_duration_in_plain_words(open_report: Opener):
    facts = open_report("completed").locator("header.run .facts").first

    expect(facts).not_to_contain_text("Last event")
    expect(facts.locator("div", has_text="Duration").locator(".v")).to_have_text(re.compile(r"^\d+ ms$|^\d+\.\d s$"))


@pytest.mark.parametrize(
    ("milliseconds", "shown"),
    [(112, "112 ms"), (2_500, "2.5 s"), (95_000, "1 min 35 s"), (7_500_000, "2 h 5 min")],
)
def test_a_duration_reads_in_the_unit_of_its_length(
    open_report: Opener, page: Page, reports: dict[str, Report], tmp_path: Path, milliseconds: int, shown: str
):
    def change(model: dict[str, Any]) -> None:
        session = model["session"]
        started = datetime.fromisoformat(session["started_at"])
        session["last_event_at"] = (started + timedelta(milliseconds=milliseconds)).isoformat()

    page.goto(rewritten(reports["completed"], tmp_path / "report.html", change))

    expect(page.locator("header.run .facts div", has_text="Duration").locator(".v")).to_have_text(shown)


def test_a_type_shows_its_short_name_and_keeps_the_full_one_in_a_tooltip(
    open_report: Opener, page: Page, reports: dict[str, Report], tmp_path: Path
):
    def change(model: dict[str, Any]) -> None:
        model["definition"]["inputs"][0]["type"] = "pathlib._local.Path"
        for parameter in model["parameters"]:
            if parameter["name"] == "scan_root":
                parameter["codec"] = "pathlib._local.Path"

    page.goto(rewritten(reports["completed"], tmp_path / "report.html", change) + "#parameters")

    label = page.locator("header.run .facts .label .ty")
    expect(label).to_have_text("Path")
    expect(label).to_have_attribute("title", "pathlib._local.Path")
    expect(label).to_have_css("text-transform", "none")
    codecs = {
        row.locator("td").first.inner_text(): (
            row.locator(".ty").inner_text(),
            row.locator(".ty").get_attribute("title"),
        )
        for row in page.locator("#parameters tbody tr").all()
    }
    assert codecs["scan_root"] == ("Path", "pathlib._local.Path")
    assert codecs["scan_queue"] == ("deque", "collections.deque")
    assert codecs["cur_path"] == ("str", "builtins.str")


def test_a_node_box_shows_its_function_name_whole(open_report: Opener):
    page = open_report("completed")

    names = page.locator(".diagram a.gn text.fn").all_text_contents()

    assert "set_param_from_deque" in names
    assert "dict_list_to_pretty_table" in names
    assert not [name for name in names if "…" in name]


def test_an_error_route_not_taken_is_marked_apart_from_a_failure(open_report: Opener):
    page = open_report("completed")

    expect(page.locator(".diagram .term.fail")).to_have_count(2)
    expect(page.locator(".diagram .term.fail.taken")).to_have_count(0)
    assert page.locator(".diagram .term.fail text").all_text_contents() == ["○ own code", "○ own code"]
    expect(page.locator(".legend")).to_contain_text("error route declared, not taken in this run")
    expect(page.locator(".legend")).to_contain_text("failed in this run under this code")

    page.get_by_role("button", name="List").click()
    expect(page.locator(".graph .to.fail")).to_have_count(0)
    expect(page.locator(".graph .to.declared")).to_have_count(2)
    expect(page.locator(".legend")).to_contain_text("error route declared, not taken in this run")


def test_the_error_route_a_failed_run_took_carries_the_failure_mark(open_report: Opener):
    page = open_report("failed")

    expect(page.locator(".diagram .term.fail.taken text")).to_have_text("✕ own code")
    assert sorted(page.locator(".diagram .term.fail text").all_text_contents()) == ["○ own code", "✕ own code"]

    page.get_by_role("button", name="List").click()
    expect(page.locator(".graph .to.fail")).to_have_text("✕ fail (own code)")
    expect(page.locator(".graph .to.declared")).to_have_text("○ fail (own code)")

    page.locator(".graph a.node", has_text="WRITE_TABLE").click()
    expect(page.locator("#node-dlg .to.fail")).to_have_count(1)
    page.keyboard.press("Escape")

    page.locator("#tab-path").click()
    expect(page.locator("#path .visit.failed .to.fail")).to_contain_text("✕ fail")


def test_a_registered_deliverable_links_to_its_row_under_artifacts(open_report: Opener):
    page = open_report("completed")

    page.locator("header.run .facts a", has_text="file_scan_table").click()

    expect(page.locator("#tab-artifacts")).to_have_attribute("aria-selected", "true")
    assert shown_panels(page) == ["artifacts"]
    expect(page.locator("#artifact-file-scan-table")).to_contain_text("reports/file_scan_table.csv")


def test_a_deliverable_the_run_did_not_register_is_no_link(open_report: Opener):
    page = open_report("failed")

    deliverables = page.locator("header.run .facts div", has_text="Deliverables").locator(".v")
    expect(deliverables).to_have_text("file_scan_table, file_scan_report")
    expect(deliverables.locator("a")).to_have_count(0)


def test_at_phone_width_the_transitions_of_a_node_keep_their_codes_whole(open_report: Opener, page: Page):
    page.set_viewport_size({"width": 400, "height": 800})
    page = open_report("completed", "node-write-table")

    codes = page.locator("#node-dlg .codes code")
    expect(codes).to_have_count(3)
    for code in codes.all():
        box = code.bounding_box()
        assert box and box["height"] < 30, f"{code.inner_text()} is broken over lines"


def test_at_phone_width_the_copy_button_stands_beside_the_command(open_report: Opener, page: Page):
    page.set_viewport_size({"width": 400, "height": 800})
    page = open_report("question")

    command = page.locator("#pending .cmd pre").bounding_box()
    button = page.locator("#pending .cmd button").bounding_box()
    assert command and button
    assert button["x"] >= command["x"] + command["width"]


def test_the_failed_visits_checkbox_stands_by_its_label(open_report: Opener):
    page = open_report("completed", "path")

    box = page.locator("#f-failed").bounding_box()
    assert box and box["width"] < 30
