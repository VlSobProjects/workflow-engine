"""The start page of the published site checked in a real browser, at the width of a phone.

What the site generator writes is covered by `tests/test_pages_index.py`; this covers what only a
browser shows: that the page fits a narrow screen, that the run plays, and that a step and a tile open
their dialogs without an error in the console.
"""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, expect

from tests.test_pages_index import demo, digest_run, record, report, write_index

pytestmark = pytest.mark.browser


def test_the_start_page_fits_a_phone_and_its_run_plays(browser: Browser, tmp_path: Path) -> None:
    site = tmp_path / "site"
    for name, flow_id in (("simple", "documentation-digest"), ("judged", "documentation-digest-judged")):
        digest_run(site, f"2026-11-29-1200-{name}", "2026-11-29 12:00 UTC", "A goal", flow_id, name)
    report(site / "inventory.html", "folder-inventory-to-csv", [record("INIT_QUEUE", 0.1), record("WRITE_TABLE", 0.2)])
    demo(site, "inventory.html")
    write_index(site)
    context = browser.new_context(viewport={"width": 400, "height": 800})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

    page.goto((site / "index.html").as_uri())

    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    first = page.locator("#play-0")
    first.locator("[data-play]").click()
    expect(first.locator(".strip button.cur")).to_have_count(1)
    expect(first.locator('[data-now="title"]')).to_contain_text("Step 1 of 3")
    first.locator("[data-play]").click()
    first.locator(".strip button").nth(1).click()
    expect(page.locator("#dlg-step")).to_contain_text("Asks the judge model one question")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.locator("#dlg-step [data-close]").click()
    # The second run of the page plays in the same place, and the dialog of a step follows it.
    first.locator("[data-play]").click()
    page.locator(".plays > .seg button").nth(1).click()
    expect(first).to_be_hidden()
    second = page.locator("#play-1")
    second.locator(".strip button").nth(1).click()
    expect(page.locator('#dlg-step [data-step="title"]')).to_have_text("Step 2 of 2")
    expect(page.locator('#dlg-step [data-step="report"]')).to_have_attribute("href", "inventory.html")
    page.locator("#dlg-step [data-close]").click()
    page.locator("a.tile").first.click()
    expect(page.locator("#dlg-digest")).to_be_visible()
    expect(page.locator("#way-1")).to_be_visible()
    page.locator("#dlg-digest .seg button").first.click()
    expect(page.locator("#dlg-digest .seg button").first).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#way-0")).to_be_visible()
    expect(page.locator("#way-1")).to_be_hidden()
    assert errors == []
    context.close()
