"""The index pages of the published site, written by `.github/scripts/pages_index.py`.

The demonstration records its pages in `demo.json`; every documentation digest run leaves a folder
`digest/<run>/` with a `run.json`. The script must list both, newest digest run first, and escape what a
run's inputs carry, since a goal and its pages are typed by whoever starts the workflow.
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "pages_index.py"


def digest_run(site: Path, folder: str, written: str, goal: str) -> None:
    run = site / "digest" / folder
    run.mkdir(parents=True)
    record = {
        "title": f"Digest {folder}",
        "scenario": "judged",
        "goal": goal,
        "pages": ["https://example.org/a"],
        "models": {"judge": "small", "worker": "large"},
        "seconds": 60,
        "written": written,
    }
    (run / "run.json").write_text(json.dumps(record), encoding="utf-8")


def write_index(site: Path) -> None:
    subprocess.run(
        [sys.executable, str(SCRIPT), str(site), "https://github.com/o/r", "0123456789abcdef", "development"],
        check=True,
    )


def test_both_kinds_of_page_are_listed_and_the_newest_run_comes_first(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    (site / "demo.json").write_text(
        json.dumps(
            {"items": [{"href": "folder-inventory-to-csv.html", "title": "folder-inventory-to-csv", "text": "A scan."}]}
        ),
        encoding="utf-8",
    )
    digest_run(site, "2026-11-29-1000-judged-old", "2026-11-29 10:00 UTC", "Old goal")
    digest_run(site, "2026-11-29-1200-judged-new", "2026-11-29 12:00 UTC", "New goal")

    write_index(site)

    root = (site / "index.html").read_text(encoding="utf-8")
    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert 'href="folder-inventory-to-csv.html"' in root
    assert root.index("New goal") < root.index("Old goal")
    assert 'href="digest/2026-11-29-1200-judged-new/digest.pdf"' in root
    assert 'href="2026-11-29-1000-judged-old/report.html"' in gallery
    assert "0123456" in root


def test_what_a_run_s_inputs_carry_is_escaped(tmp_path: Path) -> None:
    site = tmp_path / "site"
    digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "<script>alert(1)</script>")

    write_index(site)

    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in gallery
    assert "&lt;script&gt;" in gallery


def test_an_empty_site_says_nothing_is_published(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()

    write_index(site)

    assert "No run published yet." in (site / "index.html").read_text(encoding="utf-8")


def test_every_run_gets_a_page_of_its_digest(tmp_path: Path) -> None:
    site = tmp_path / "site"
    digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "A goal")
    (site / "digest" / "2026-11-29-1200-judged-x" / "digest.md").write_text(
        "# A digest\n\nAn opening.\n\n## A page\n\nIt states `limit()` and **this**, not <b>that</b>.\n\n"
        "- one\n- two\n\nSource: [https://example.org/a](https://example.org/a)\n",
        encoding="utf-8",
    )

    write_index(site)

    run_page = (site / "digest" / "2026-11-29-1200-judged-x" / "index.html").read_text(encoding="utf-8")
    assert "<h1>A digest</h1>" in run_page and "<h2>A page</h2>" in run_page
    assert "<code>limit()</code>" in run_page and "<strong>this</strong>" in run_page
    assert "&lt;b&gt;that&lt;/b&gt;" in run_page
    assert '<ul class="text"><li>one</li><li>two</li></ul>' in run_page
    assert 'Source: <a href="https://example.org/a">https://example.org/a</a>' in run_page
    assert 'href="digest.pdf"' in run_page and 'href="report.html"' in run_page
    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert '<a href="2026-11-29-1200-judged-x/">Digest 2026-11-29-1200-judged-x</a>' in gallery
