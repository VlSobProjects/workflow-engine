"""The pages of the published site, written by `.github/scripts/pages_index.py`.

The demonstration names its run reports in `demo.json`; every documentation digest run leaves a folder
`digest/<run>/` with a `run.json`, its digest and its run report. The script computes the showcase from
the fact model every report embeds: it must list both kinds of page, newest digest run first, group
the ways one digest was made, escape what a run's inputs carry - a goal and its pages are typed by
whoever starts the workflow - and leave every address it did not write alone.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "scripts" / "pages_index.py"
START = "2026-11-29T10:00:00+00:00"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pages_index", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def record(node: str, second: float, action: str = "function", **extra: object) -> dict:
    """One node record of a report model, `second` seconds after the start of the run."""
    return {
        "timestamp": f"2026-11-29T10:00:{second:06.3f}+00:00",
        "node_id": node,
        "action": action,
        "function": "echo_value" if action == "function" else None,
        "status": "completed",
        "writes": [{"name": "out", "codec": "builtins.str", "mode": "SET"}],
        "transition": {"kind": "node", "target": extra.pop("target", "")},
        "details": extra,
    }


def model_call(node: str, second: float, model: str, target: str = "") -> dict:
    usage = {"prompt_tokens": 100, "completion_tokens": 7}
    return record(node, second, "llm", model=model, usage=usage, target=target)


def report(path: Path, flow_id: str, records: list[dict], status: str = "completed", **more: object) -> None:
    """A file shaped like the engine's report: a page that embeds the fact model of its run."""
    ending = {"status": status, "node_id": records[-1]["node_id"] if records else ""}
    model = {
        "session": {"flow_id": flow_id, "status": status, "started_at": START, "ending": ending},
        "definition": {"flow_id": flow_id, "inputs": []},
        "path": records,
        "parameters": [],
        "artifacts": [],
        "pending": None,
        **more,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(model).replace("<", "\\u003c")
    path.write_text(
        f'<!doctype html><title>report</title><script type="application/json" id="report-data">{data}</script>',
        encoding="utf-8",
    )


def digest_run(site: Path, folder: str, written: str, goal: str, flow_id: str = "", scenario: str = "judged") -> Path:
    run = site / "digest" / folder
    run.mkdir(parents=True)
    details = {
        "title": f"Digest {folder}",
        "scenario": scenario,
        "goal": goal,
        "pages": ["https://example.org/a"],
        "models": {"judge": "small", "worker": "large"},
        "seconds": 60,
        "written": written,
    }
    (run / "run.json").write_text(json.dumps(details), encoding="utf-8")
    (run / "digest.md").write_text(f"# Digest {folder}\n\nAn opening.\n\n## A page\n\nIts entry.\n", encoding="utf-8")
    (run / "digest.pdf").write_bytes(b"%PDF-1.4")
    if flow_id:
        records = [record("FETCH", 1), model_call("JUDGE", 3, "small", "ADD_NUM"), record("WRITE_PDF", 3.5)]
        report(run / "report.html", flow_id, records)
    else:
        (run / "report.html").write_text("<!doctype html><title>report</title>", encoding="utf-8")
    return run


def demo(site: Path, *hrefs: str) -> None:
    items = [{"href": href, "title": href.removesuffix(".html")} for href in hrefs]
    (site / "demo.json").write_text(json.dumps({"items": items}), encoding="utf-8")


def write_index(site: Path) -> None:
    subprocess.run(
        [sys.executable, str(SCRIPT), str(site), "https://github.com/o/r", "0123456789abcdef", "development"],
        check=True,
    )


def test_both_kinds_of_page_are_listed_and_the_newest_run_comes_first(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    demo(site, "folder-inventory-to-csv.html")
    report(site / "folder-inventory-to-csv.html", "folder-inventory-to-csv", [record("INIT_QUEUE", 0.1)])
    digest_run(site, "2026-11-29-1000-judged-old", "2026-11-29 10:00 UTC", "Old goal")
    digest_run(site, "2026-11-29-1200-judged-new", "2026-11-29 12:00 UTC", "New goal")

    write_index(site)

    root = (site / "index.html").read_text(encoding="utf-8")
    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert 'href="folder-inventory-to-csv.html"' in root
    assert 'href="folder-inventory-to-csv/"' in root
    assert root.index("New goal") < root.index("Old goal")
    listed = gallery[gallery.index('id="runs"') :]
    assert listed.index("New goal") < listed.index("Old goal")
    assert 'href="digest/2026-11-29-1200-judged-new/digest.pdf"' in root
    assert 'href="2026-11-29-1000-judged-old/report.html"' in gallery
    assert "0123456" in root


def test_what_a_run_s_inputs_carry_is_escaped(tmp_path: Path) -> None:
    site = tmp_path / "site"
    digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "<script>alert(1)</script>")

    write_index(site)

    for name in ("index.html", "digest/index.html", "digest/2026-11-29-1200-judged-x/index.html"):
        written = (site / name).read_text(encoding="utf-8")
        assert "<script>" not in written
        assert "&lt;script&gt;" in written


def test_what_a_report_carries_cannot_end_the_script_of_the_playable_run(tmp_path: Path) -> None:
    site = tmp_path / "site"
    run = digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "A goal")
    report(run / "report.html", "some-flow", [model_call("N</script><b>", 2, "</script><i>model")])

    write_index(site)

    root = (site / "index.html").read_text(encoding="utf-8")
    assert "data-player" in root
    assert "</script><" not in root.replace("</script></div>", "").replace("</script>\n</body>", "")
    assert "\\u003c/script\\u003e\\u003ci\\u003emodel" in root


def test_an_empty_site_says_nothing_is_published(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()

    write_index(site)

    root = (site / "index.html").read_text(encoding="utf-8")
    assert root.startswith("<!doctype html>") and root.rstrip().endswith("</html>")
    assert "No run published yet." in root
    assert "data-player" not in root and "<dialog" not in root
    assert "No run published yet." in (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert (site / "assets" / "showcase.css").is_file() and (site / "assets" / "showcase.js").is_file()


def test_every_run_gets_a_page_of_its_digest(tmp_path: Path) -> None:
    site = tmp_path / "site"
    run = digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "A goal")
    (run / "digest.md").write_text(
        "# A digest\n\nAn opening.\n\n## A page\n\nIt states `limit()` and **this**, not <b>that</b>.\n\n"
        "- one\n- two\n\nSource: [https://example.org/a](https://example.org/a)\n",
        encoding="utf-8",
    )

    write_index(site)

    run_page = (run / "index.html").read_text(encoding="utf-8")
    assert "<h1>A digest</h1>" in run_page and "<h2>A page</h2>" in run_page
    assert "<code>limit()</code>" in run_page and "<strong>this</strong>" in run_page
    assert "&lt;b&gt;that&lt;/b&gt;" in run_page
    assert '<ul class="text"><li>one</li><li>two</li></ul>' in run_page
    assert 'Source: <a href="https://example.org/a">https://example.org/a</a>' in run_page
    assert 'href="digest.pdf"' in run_page and 'href="report.html"' in run_page
    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert '<a href="2026-11-29-1200-judged-x/">Digest 2026-11-29-1200-judged-x</a>' in gallery


def test_a_link_is_written_only_to_a_file_the_site_holds(tmp_path: Path) -> None:
    site = tmp_path / "site"
    run = digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "A goal")
    (run / "digest.pdf").unlink()
    (run / "report.html").unlink()

    write_index(site)

    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    assert 'href="2026-11-29-1200-judged-x/"' in gallery
    assert "digest.pdf" not in gallery and "report.html" not in gallery


def test_the_numbers_of_a_run_come_from_the_model_its_report_embeds(tmp_path: Path) -> None:
    pages = load_script()
    path = tmp_path / "report.html"
    records = [
        record("FETCH", 0.25),
        model_call("JUDGE", 2.25, "small", "ADD_NUM"),
        record("ASK", 5.25, "ask"),
        record("WRITE", 5.75, "functions"),
    ]
    report(path, "some-flow", records)

    run = pages.read_run(path)

    assert run.flow_id == "some-flow" and run.status == "completed" and run.ending == "WRITE"
    assert [step.kind for step in run.steps] == ["c", "m", "h", "c"]
    assert [step.ms for step in run.steps] == [250, 2000, 3000, 500]
    assert (run.count("c"), run.count("m"), run.count("h")) == (2, 1, 1)
    assert (run.ms("c"), run.ms("m"), run.ms()) == (750, 2000, 5750)
    judge = run.steps[1]
    assert (judge.model, judge.prompt_tokens, judge.answer_tokens, judge.target) == ("small", 100, 7, "ADD_NUM")
    assert judge.writes == ("out",) and run.steps[0].function == "echo_value"
    assert pages.read_run(tmp_path / "absent.html") is None
    (tmp_path / "plain.html").write_text("<p>No model here.</p>", encoding="utf-8")
    assert pages.read_run(tmp_path / "plain.html") is None


def test_the_ways_of_one_digest_are_grouped_and_set_side_by_side(tmp_path: Path) -> None:
    site = tmp_path / "site"
    for stamp, name, flow_id in (
        ("1000", "simple", "documentation-digest"),
        ("1100", "judged", "documentation-digest-judged"),
        ("1200", "refined", "documentation-digest-refined"),
        ("1300", "judged", "documentation-digest-judged"),
    ):
        goal = "Another goal" if stamp == "1300" else "Same goal"
        digest_run(site, f"2026-11-29-{stamp}-{name}", f"2026-11-29 {stamp[:2]}:00 UTC", goal, flow_id, name)
    older = digest_run(
        site, "2026-11-29-0900-judged", "2026-11-29 09:00 UTC", "Same goal", "documentation-digest-judged"
    )

    write_index(site)

    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    compared = gallery[gallery.index('<div class="variants">') : gallery.index('id="runs"')]
    # The newest judged run leads; it was run alone on its goal, so nothing stands beside it.
    assert compared.count('<article class="var">') == 1 and "2026-11-29-1300-judged/" in compared

    for late in site.glob("digest/2026-11-29-1300-judged"):
        (late / "run.json").unlink()
    write_index(site)

    gallery = (site / "digest" / "index.html").read_text(encoding="utf-8")
    compared = gallery[gallery.index('<div class="variants">') : gallery.index('id="runs"')]
    assert "Three ways, same pages, same goal" in gallery
    assert compared.count('<article class="var">') == 3
    assert compared.index("Whole page") < compared.index("Judged") < compared.index("Refined")
    # One run per way, the newest: the older judged run is listed below, not compared.
    assert "2026-11-29-1100-judged/" in compared and older.name not in compared
    every = gallery[gallery.index('id="runs"') :]
    assert older.name in every and every.index("2026-11-29-1200-refined") < every.index("2026-11-29-1100-judged")
    root = (site / "index.html").read_text(encoding="utf-8")
    assert 'id="dlg-digest"' in root and root.count('data-show="way-') == 3
    assert "Calls a model at 1 step" in root and "Asks the judge model one question" in root
    assert "Section kept" in root


def test_a_flow_and_a_node_without_a_text_are_shown_under_their_own_names(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    demo(site, "unknown.html", "not-a-report.html", "../outside.html")
    report(site / "unknown.html", "flow-nobody-described", [record("NODE_A", 1), record("NODE_B", 2)])
    (site / "not-a-report.html").write_text("<p>Something else.</p>", encoding="utf-8")

    write_index(site)

    root = (site / "index.html").read_text(encoding="utf-8")
    page = (site / "flow-nobody-described" / "index.html").read_text(encoding="utf-8")
    assert "<h3>flow-nobody-described</h3>" in root and "No model" in root
    assert "Step 1: NODE_A" in root and '"echo_value"' in root
    assert "<h1>flow-nobody-described</h1>" in page and 'aria-label="Step 2: NODE_B"' in page
    assert "data-player" in page and 'id="dlg-step"' in page
    assert 'href="../unknown.html"' in page
    assert '<a href="not-a-report.html">not-a-report</a>' in root
    assert "outside" not in root


def test_the_question_of_a_waiting_run_offers_only_the_answers_a_published_run_took(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    fields = {"title": "Approve the copy", "instruction": "Decide whether <it> may be copied.", "goal": "No copy."}
    pending = {
        "node_id": "ASK_APPROVAL",
        "presented": {"fields": fields, "lists": {"options": ["approved", "rejected"]}},
        "answer": [{"name": "reviewer", "required": True, "description": "Who made the decision"}],
    }
    asked = [record("READ_SIZE", 0.1), record("ASK_APPROVAL", 0.4, "ask", target="COPY")]
    report(site / "paused.html", "approve-and-copy", asked[:1], status="paused", pending=pending)
    report(site / "approved.html", "approve-and-copy", [*asked, record("COPY", 0.5), record("REPORT_COPY", 0.6)])
    demo(site, "paused.html", "approved.html")

    write_index(site)

    page = (site / "approve-and-copy" / "index.html").read_text(encoding="utf-8")
    assert "Decide whether &lt;it&gt; may be copied." in page and "Waits for a person" in page
    assert 'data-answer="approved"' in page and 'data-answer="rejected"' not in page
    assert 'href="../paused.html"' in page and 'href="../approved.html"' in page
    assert "replays the question of a real run" in page

    declined = [
        *asked[:1],
        record("ASK_APPROVAL", 0.4, "ask", target="REPORT_REJECTION"),
        record("REPORT_REJECTION", 0.5),
    ]
    report(site / "rejected.html", "approve-and-copy", declined)
    demo(site, "paused.html", "approved.html", "rejected.html")
    write_index(site)

    page = (site / "approve-and-copy" / "index.html").read_text(encoding="utf-8")
    assert 'data-answer="approved"' in page and 'data-answer="rejected"' in page
    assert 'data-state="rejected" hidden' in page and "Report the rejection" in page


def test_the_deliverables_a_run_exported_are_linked_and_previewed(tmp_path: Path) -> None:
    site = tmp_path / "site"
    table = site / "folder-inventory-to-csv" / "reports" / "file_scan_table.csv"
    table.parent.mkdir(parents=True)
    table.write_text(
        "Folder,Name,Size,MIME,Modified,MD5\n/x,<a>.md,1 KB,text/markdown,now,0123456789abcdef\n", encoding="utf-8"
    )
    artifacts = [
        {"name": "file_scan_table", "path": "reports/file_scan_table.csv", "deliverable": True},
        {"name": "gone", "path": "reports/gone.txt", "deliverable": True},
        {"name": "escaping", "path": "../demo.json", "deliverable": True},
    ]
    report(site / "inventory.html", "folder-inventory-to-csv", [record("INIT_QUEUE", 0.1)], artifacts=artifacts)
    demo(site, "inventory.html")

    write_index(site)

    page = (site / "folder-inventory-to-csv" / "index.html").read_text(encoding="utf-8")
    assert 'href="../folder-inventory-to-csv/reports/file_scan_table.csv"' in page
    assert "gone.txt" not in page and "demo.json" not in page
    assert "<td>&lt;a&gt;.md</td>" in page and "<td>01234567…</td>" in page and "<td>/x</td>" not in page


def test_the_addresses_the_site_already_had_are_left_as_they_were(tmp_path: Path) -> None:
    site = tmp_path / "site"
    run = digest_run(site, "2026-11-29-1200-judged-x", "2026-11-29 12:00 UTC", "A goal", "documentation-digest-judged")
    report(site / "folder-inventory-to-csv.html", "folder-inventory-to-csv", [record("INIT_QUEUE", 0.1)])
    deliverable = site / "folder-inventory-to-csv" / "reports" / "file_scan_report.txt"
    deliverable.parent.mkdir(parents=True)
    deliverable.write_text("a report", encoding="utf-8")
    demo(site, "folder-inventory-to-csv.html")
    kept = [site / "demo.json", site / "folder-inventory-to-csv.html", deliverable]
    kept += [run / name for name in ("run.json", "digest.md", "digest.pdf", "report.html")]
    before = {path: path.read_bytes() for path in kept}

    write_index(site)

    assert {path: path.read_bytes() for path in kept} == before
    written = {path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()} - {
        path.relative_to(site).as_posix() for path in kept
    }
    assert written == {
        "index.html",
        "digest/index.html",
        "digest/2026-11-29-1200-judged-x/index.html",
        "folder-inventory-to-csv/index.html",
        "assets/showcase.css",
        "assets/showcase.js",
    }
