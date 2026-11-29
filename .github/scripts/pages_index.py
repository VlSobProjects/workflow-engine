"""Write the index pages of the published site from what the site folder holds.

usage: python .github/scripts/pages_index.py <site folder> <repository url> <commit> <ref>

The site is the checkout of the `gh-pages` branch. The demonstration of the shipped examples
(`demo.yml`) writes its pages at the root and records them in `demo.json`; every digest run
(`digest.yml`) writes a folder `digest/<run>/` with a `run.json` of its parameters. This script reads
both and rewrites `index.html` (the demonstration and the latest digest runs) and `digest/index.html`
(every digest run, newest first). It names nothing it did not read from those two kinds of files.
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

STYLE = """
:root { --bg: #fbfbfa; --fg: #1d1d1b; --muted: #5f5f5a; --line: #deddd8; --link: #1f5fbf; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #171716; --fg: #ecebe6; --muted: #a3a29c; --line: #34332f; --link: #8ab4f8; }
}
body { margin: 0; background: var(--bg); color: var(--fg);
       font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 48rem; margin: 0 auto; padding: 2.5rem 16px; }
h1 { font-size: 1.6rem; margin: 0 0 .5rem; }
h2 { font-size: 1.2rem; margin: 2rem 0 .25rem; }
p { margin: .5rem 0 1rem; }
a { color: var(--link); }
ul { list-style: none; padding: 0; margin: 1rem 0; border-top: 1px solid var(--line); }
li { padding: .9rem 0; border-bottom: 1px solid var(--line); }
li a { font-weight: 600; }
li span { display: block; color: var(--muted); overflow-wrap: anywhere; }
ul.text { list-style: disc; padding-left: 1.4rem; border-top: 0; }
ul.text li { padding: .2rem 0; border-bottom: 0; }
.facts { color: var(--muted); overflow-wrap: anywhere; }
footer { color: var(--muted); font-size: .9rem; margin-top: 2rem; }
code { font-size: .9em; }
"""

LATEST = 5

INLINE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\]]+)\]\((https?://[^)\s]+)\)")


def inline(text: str) -> str:
    """The inline Markdown the digest writes - code, bold, italics, links - as HTML, everything else escaped."""
    out, last = [], 0
    for match in INLINE.finditer(text):
        out.append(html.escape(text[last : match.start()]))
        code, bold, italic, label, url = match.groups()
        if code is not None:
            out.append(f"<code>{html.escape(code)}</code>")
        elif bold is not None:
            out.append(f"<strong>{html.escape(bold)}</strong>")
        elif italic is not None:
            out.append(f"<em>{html.escape(italic)}</em>")
        else:
            out.append(f'<a href="{html.escape(url)}">{html.escape(label)}</a>')
        last = match.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def markdown(text: str) -> str:
    """The Markdown subset of a digest - headings, paragraphs, bullet lists - as HTML."""
    parts = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        heading = re.match(r"^(#{1,6}) (.*)$", lines[0])
        if heading and len(lines) == 1:
            level = len(heading.group(1))
            parts.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif all(re.match(r"^\s*[-*] ", line) for line in lines):
            items = "".join(f"<li>{inline(re.sub(r'^\s*[-*] ', '', line))}</li>" for line in lines)
            parts.append(f'<ul class="text">{items}</ul>')
        else:
            parts.append(f"<p>{inline(' '.join(line.strip() for line in lines))}</p>")
    return "\n".join(parts)


def run_page(run: dict, folder: Path, footer: str) -> None:
    """The digest of one run as a page of its own, with its parameters and its files."""
    e = html.escape
    body = markdown((folder / "digest.md").read_text(encoding="utf-8"))
    models = "; ".join(f"{e(role)}: <code>{e(model)}</code>" for role, model in run.get("models", {}).items())
    facts = (
        '<p class="facts"><a href="../">Every digest run</a> · <a href="digest.pdf">PDF</a> · '
        '<a href="digest.md">Markdown</a> · <a href="report.html">run report</a></p>'
        f'<p class="facts">Goal: {e(run.get("goal", ""))}<br><code>{e(run.get("scenario", ""))}</code> · '
        f"{e(run.get('written', ''))} · {e(str(run.get('seconds', '')))} s · {models}</p>"
    )
    title = run.get("title") or folder.name
    (folder / "index.html").write_text(page(title, facts + "\n" + body, footer), encoding="utf-8")


def page(title: str, body: str, footer: str) -> str:
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n"
        f"{body}\n<footer>{footer}</footer>\n</main>\n</body>\n</html>\n"
    )


def digest_runs(site: Path) -> list[dict]:
    runs = []
    for record in sorted((site / "digest").glob("*/run.json")):
        data = json.loads(record.read_text(encoding="utf-8"))
        data["folder"] = record.parent.name
        runs.append(data)
    return sorted(runs, key=lambda run: run.get("written", ""), reverse=True)


def run_item(run: dict, prefix: str) -> str:
    e = html.escape
    folder = f"{prefix}{run['folder']}/"
    pages = ", ".join(f'<a href="{e(url)}">{e(url)}</a>' for url in run.get("pages", []))
    models = "; ".join(f"{e(role)}: <code>{e(model)}</code>" for role, model in run.get("models", {}).items())
    files = (
        f'<a href="{folder}">page</a>, <a href="{folder}digest.pdf">PDF</a>, <a href="{folder}digest.md">Markdown</a>, '
        f'<a href="{folder}report.html">run report</a>'
    )
    return (
        f'<li><a href="{folder}">{e(run.get("title") or run["folder"])}</a>'
        f"<span>Goal: {e(run.get('goal', ''))}</span>"
        f"<span><code>{e(run.get('scenario', ''))}</code> · {e(run.get('written', ''))} · "
        f"{e(str(run.get('seconds', '')))} s · {models}</span>"
        f"<span>Pages: {pages}</span><span>{files}</span></li>"
    )


def main() -> None:
    site, repo_url, commit, ref = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    e = html.escape
    written = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    footer = (
        f'Indexed {written} from <a href="{e(repo_url)}/commit/{e(commit)}"><code>{e(commit[:7])}</code></a> '
        f'on <code>{e(ref)}</code> · <a href="{e(repo_url)}">source</a>'
    )
    demo_file = site / "demo.json"
    demo = json.loads(demo_file.read_text(encoding="utf-8")) if demo_file.exists() else {"items": []}
    runs = digest_runs(site)
    for run in runs:
        folder = site / "digest" / run["folder"]
        if (folder / "digest.md").exists():
            run_page(run, folder, footer)

    demo_items = "".join(
        f'<li><a href="{e(item["href"])}">{e(item["title"])}</a><span>{item["text"]}</span></li>'
        for item in demo["items"]
    )
    digest_items = "".join(run_item(run, "digest/") for run in runs[:LATEST])
    root = (
        "<h1>workflow-engine demonstration</h1>\n"
        "<h2>Shipped examples without a model</h2>\n"
        "<p>Each page is the report the engine's <code>report</code> command wrote for one session of a "
        "shipped example, run in CI on demand, beside the files the run delivered.</p>\n"
        f"<ul>{demo_items or '<li><span>Not published yet.</span></li>'}</ul>\n"
        "<h2>Documentation digests with a model</h2>\n"
        "<p>Each entry is one run of a shipped documentation digest, started by hand in CI with its pages "
        "and its goal: public pages fetched, read by a model on the owner's server, delivered as a PDF.</p>\n"
        f"<ul>{digest_items or '<li><span>No run published yet.</span></li>'}</ul>\n"
        f'<p><a href="digest/">Every digest run</a></p>'
    )
    (site / "index.html").write_text(page("workflow-engine demonstration", root, footer), encoding="utf-8")

    (site / "digest").mkdir(exist_ok=True)
    every = "".join(run_item(run, "") for run in runs)
    gallery = (
        '<h1>Documentation digests</h1>\n<p><a href="../">Back to the demonstration</a></p>\n'
        f"<ul>{every or '<li><span>No run published yet.</span></li>'}</ul>"
    )
    (site / "digest" / "index.html").write_text(page("Documentation digests", gallery, footer), encoding="utf-8")


if __name__ == "__main__":
    main()
