"""Write the pages of the published site from what the site folder holds.

usage: python .github/scripts/pages_index.py <site folder> <repository url> <commit> <ref>

The site is the checkout of the `gh-pages` branch. The demonstration of the shipped examples
(`demo.yml`) writes its run reports at the root and names them in `demo.json`; every digest run
(`digest.yml`) writes a folder `digest/<run>/` with a `run.json` of its parameters, its digest and its
run report. Every run report embeds the facts of its run as JSON, and this script computes the whole
showcase from those facts:

  index.html                 the start page: a playable run, the ideas, one tile per demonstration
  digest/index.html          the digest demonstration: the ways compared, then every run, newest first
  digest/<run>/index.html    one digest run: its numbers and the digest itself
  <flow id>/index.html       one demonstration without a digest, for every flow `demo.json` leads to
  assets/                    the stylesheet and the script kept beside this file

The words a report cannot contain - what a demonstration is for, the names of its stages, a plain
sentence per node - come from `showcase_texts.json` beside this file, keyed by flow id and node id. A
flow or a node without a text is shown under its own identifier. The script names nothing it did not
read from the site folder or from that file, and it never touches a report or a deliverable.
"""

from __future__ import annotations

import csv
import html
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ASSETS = ("showcase.css", "showcase.js")
LATEST = 5
REPORT_DATA = re.compile(r'<script type="application/json" id="report-data">(.*?)</script>', re.DOTALL)
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RESERVED = {"digest", "assets"}
KINDS = {"llm": "m", "ask": "h"}
KIND_WORDS = {"c": "code", "m": "model", "h": "person"}
KIND_ICONS = {"c": "code", "m": "model", "h": "human"}
NUMBER_WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}
INLINE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\]]+)\]\((https?://[^)\s]+)\)")
e = html.escape

SPRITE = (HERE / "showcase_icons.svg").read_text(encoding="utf-8").strip()
ICONS = set(re.findall(r'<symbol id="i-([\w-]+)"', SPRITE))
# The picture of a tile, chosen by name in the texts, with its label; a demonstration without one shows its strip.
PICTURES = dict(re.findall(r'<symbol id="p-([\w-]+)"[^>]*>\s*<title>([^<]*)</title>', SPRITE))
MARK = (
    '<svg class="mark" width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">'
    '<rect class="c" x="2" y="9" width="6" height="6" rx="1.5"/>'
    '<rect class="m" x="9" y="9" width="6" height="6" rx="1.5"/>'
    '<rect class="h" x="16" y="9" width="6" height="6" rx="1.5"/></svg>'
)


def picture(name: object, fallback: str) -> str:
    if name not in PICTURES:
        return fallback
    return f'<svg viewBox="0 0 320 120" role="img" aria-label="{e(PICTURES[name])}"><use href="#p-{name}"/></svg>'


# ---- Markdown: the subset a digest and the texts use ----------------------------------------------------------------


def inline(text: str) -> str:
    """The inline Markdown the digest writes - code, bold, italics, links - as HTML, everything else escaped."""
    out, last = [], 0
    for match in INLINE.finditer(text):
        out.append(e(text[last : match.start()]))
        code, bold, italic, label, url = match.groups()
        if code is not None:
            out.append(f"<code>{e(code)}</code>")
        elif bold is not None:
            out.append(f"<strong>{e(bold)}</strong>")
        elif italic is not None:
            out.append(f"<em>{e(italic)}</em>")
        else:
            out.append(f'<a href="{e(url)}">{e(label)}</a>')
        last = match.end()
    out.append(e(text[last:]))
    return "".join(out)


def markdown(text: str, shift: int = 0) -> str:
    """The Markdown subset of a digest - headings, paragraphs, bullet lists - as HTML, headings lowered by `shift`."""
    parts = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        heading = re.match(r"^(#{1,6}) (.*)$", lines[0]) if lines else None
        if heading and len(lines) == 1:
            level = min(6, len(heading.group(1)) + shift)
            parts.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif lines and all(re.match(r"^\s*[-*] ", line) for line in lines):
            items = "".join(f"<li>{inline(re.sub(r'^\s*[-*] ', '', line))}</li>" for line in lines)
            parts.append(f'<ul class="text">{items}</ul>')
        elif lines:
            parts.append(f"<p>{inline(' '.join(line.strip() for line in lines))}</p>")
    return "\n".join(parts)


def excerpt(text: str, limit: int = 420) -> str:
    """The opening of a digest: its title, its first paragraph and its first entry, long paragraphs cut."""
    kept, headings = [], 0
    for block in re.split(r"\n\s*\n", text.strip()):
        if block.startswith("#"):
            headings += 1
            if headings > 2:
                break
        elif len(block) > limit:
            block = block[:limit].rsplit(" ", 1)[0] + " …"
        kept.append(block)
    return markdown("\n\n".join(kept), shift=2)


# ---- The facts of one run, read from the model its report embeds -------------------------------------------------


@dataclass(frozen=True)
class Step:
    node: str
    kind: str  # c: code, m: a model, h: a person
    ms: int
    function: str
    writes: tuple[str, ...]
    model: str
    prompt_tokens: int
    answer_tokens: int
    target: str


@dataclass(frozen=True)
class Run:
    """What a report states about its run; a step lasts from the record before it, or from the start, to its own."""

    flow_id: str
    status: str
    ending: str
    steps: tuple[Step, ...]
    model: dict

    def count(self, kind: str) -> int:
        return sum(step.kind == kind for step in self.steps)

    def ms(self, kind: str | None = None) -> int:
        return sum(step.ms for step in self.steps if kind is None or step.kind == kind)

    @property
    def pending(self) -> dict:
        pending = self.model.get("pending")
        return pending if isinstance(pending, dict) else {}

    @property
    def waits(self) -> bool:
        return bool(self.pending) or self.count("h") > 0


def moment(text: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text))
    except ValueError:
        return None


def number(value: object) -> int:
    return int(value) if isinstance(value, int | float) else 0


def embedded_model(path: Path) -> dict | None:
    """The fact model a report embeds, or nothing when the file is no report this script can read."""
    if not path.is_file():
        return None
    match = REPORT_DATA.search(path.read_text(encoding="utf-8", errors="replace"))
    if not match:
        return None
    try:
        model = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    return model if isinstance(model, dict) else None


def read_run(path: Path) -> Run | None:
    model = embedded_model(path)
    if model is None:
        return None
    session = model.get("session") if isinstance(model.get("session"), dict) else {}
    ending = session.get("ending") if isinstance(session.get("ending"), dict) else {}
    previous = moment(session.get("started_at"))
    steps = []
    for record in model.get("path") or []:
        if not isinstance(record, dict):
            continue
        at = moment(record.get("timestamp"))
        ms = max(0, round((at - previous).total_seconds() * 1000)) if at and previous else 0
        previous = at or previous
        details = record.get("details") if isinstance(record.get("details"), dict) else {}
        usage = details.get("usage") if isinstance(details.get("usage"), dict) else {}
        transition = record.get("transition") if isinstance(record.get("transition"), dict) else {}
        writes = tuple(str(w.get("name", "")) for w in record.get("writes") or [] if isinstance(w, dict))
        steps.append(
            Step(
                node=str(record.get("node_id") or ""),
                kind=KINDS.get(str(record.get("action")), "c"),
                ms=ms,
                function=str(record.get("function") or ""),
                writes=writes,
                model=str(details.get("model") or ""),
                prompt_tokens=number(usage.get("prompt_tokens")),
                answer_tokens=number(usage.get("completion_tokens")),
                target=str(transition.get("target") or ""),
            )
        )
    return Run(
        flow_id=str(session.get("flow_id") or ""),
        status=str(session.get("status") or ""),
        ending=str(ending.get("node_id") or ""),
        steps=tuple(steps),
        model=model,
    )


# ---- The texts no report contains ---------------------------------------------------------------------------------


class Texts:
    """`showcase_texts.json`: every lookup answers with something empty when the file says nothing."""

    def __init__(self, data: object) -> None:
        self.data = data if isinstance(data, dict) else {}

    def section(self, name: str) -> dict:
        value = self.data.get(name)
        return value if isinstance(value, dict) else {}

    def flow(self, flow_id: str) -> dict:
        value = self.section("flows").get(flow_id)
        return value if isinstance(value, dict) else {}

    def node(self, flow_id: str, node_id: str) -> str:
        flow = self.flow(flow_id)
        for source in (flow, self.flow(str(flow.get("extends", "")))):
            nodes = source.get("nodes")
            if isinstance(nodes, dict) and isinstance(nodes.get(node_id), str):
                return nodes[node_id]
        return ""

    def stages(self, flow_id: str) -> list[dict]:
        stages = self.flow(flow_id).get("stages")
        return [stage for stage in stages if isinstance(stage, dict)] if isinstance(stages, list) else []

    def stage_name(self, flow_id: str, node_id: str) -> str:
        for stage in self.stages(flow_id):
            if node_id in (stage.get("nodes") or []):
                return str(stage.get("name") or node_id)
        return node_id

    def outcome(self, flow_id: str, step: Step) -> str:
        outcomes = self.flow(flow_id).get("outcomes")
        by_target = outcomes.get(step.node) if isinstance(outcomes, dict) else None
        return str(by_target.get(step.target, "")) if isinstance(by_target, dict) else ""


@dataclass(frozen=True)
class Context:
    site: Path
    repo_url: str
    commit: str
    ref: str
    texts: Texts
    built: str

    @property
    def name(self) -> str:
        return self.repo_url.rstrip("/").rsplit("/", 1)[-1] or "workflow-engine"

    @property
    def version(self) -> str:
        return re.sub(r"[^0-9A-Za-z]", "", self.commit)[:7]

    def source(self, path: object) -> str:
        """The address of a repository file a text names, on the line the site was built from."""
        return e(f"{self.repo_url}/blob/{self.ref}/{path}")


@dataclass
class Digest:
    """One published digest run: its folder, its `run.json`, the facts of its report and the files beside them."""

    folder: str
    record: dict
    run: Run | None
    files: set[str]

    @property
    def title(self) -> str:
        return str(self.record.get("title") or self.folder)

    @property
    def written(self) -> str:
        return str(self.record.get("written", ""))

    @property
    def goal(self) -> str:
        return str(self.record.get("goal", ""))

    @property
    def pages(self) -> list[str]:
        pages = self.record.get("pages")
        return [str(page) for page in pages] if isinstance(pages, list) else []

    @property
    def way(self) -> str:
        """What tells this run's way from the others: the flow its report names, else the scenario it was started as."""
        return (self.run.flow_id if self.run else "") or str(self.record.get("scenario", ""))

    @property
    def took(self) -> str:
        return duration(self.run.ms()) if self.run and self.run.steps else f"{e(str(self.record.get('seconds', '')))} s"


@dataclass
class Demo:
    """One demonstration without a digest: every report `demo.json` names for one flow, in the order named."""

    flow_id: str
    reports: list[tuple[str, Run]] = field(default_factory=list)

    @property
    def primary(self) -> tuple[str, Run]:
        completed = [item for item in self.reports if item[1].status == "completed"]
        return max(completed or self.reports, key=lambda item: len(item[1].steps))

    @property
    def waiting(self) -> tuple[str, Run] | None:
        return next((item for item in self.reports if item[1].pending), None)


# ---- Small pieces ---------------------------------------------------------------------------------------------------


def duration(ms: int) -> str:
    if ms < 1000:
        return f"{ms} ms"
    seconds = ms / 1000
    return f"{round(seconds)} s" if seconds >= 10 else f"{seconds:.1f} s"


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def icon(name: object) -> str:
    return f'<svg aria-hidden="true"><use href="#i-{name if name in ICONS else "code"}"/></svg>'


def host_path(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url)


def safe_relative(path: object) -> str:
    """A site-relative address written by a run, or nothing when it could leave the site folder."""
    text = str(path or "")
    parts = PurePosixPath(text).parts
    if not text or text.startswith(("/", "\\")) or ":" in text or "\\" in text or ".." in parts:
        return ""
    return text


def strip(run: Run, *, mini: bool = True, texts: Texts | None = None) -> str:
    """A run as a strip of its steps, one cell per step, coloured by who did it; a waiting question is dashed."""
    cells = []
    for index, step in enumerate(run.steps, start=1):
        said = (texts.node(run.flow_id, step.node) if texts else "") or step.node
        title = f' title="{e(f"Step {index}: {said}")}"' if texts else ""
        cells.append(f"<i{'' if step.kind == 'c' else f' class="{step.kind}"'}{title}></i>")
    if run.pending:
        cells.append('<i class="w"></i>')
    cls = "strip mini" if mini else "strip"
    return f'<div class="{cls}" role="img" aria-label="{e(strip_label(run))}">{"".join(cells)}</div>'


def strip_label(run: Run) -> str:
    parts = [
        f"{run.count(kind)} by {word}"
        for kind, word in (("c", "code"), ("m", "a model"), ("h", "a person"))
        if run.count(kind)
    ]
    waiting = ", waiting for a person" if run.pending else ""
    return f"{plural(len(run.steps), 'step')}: {', '.join(parts)}{waiting}"


def tags(run: Run | None) -> str:
    """Who did the steps of a run, computed from its records."""
    if run is None:
        return ""
    found = []
    if run.count("m"):
        found.append(f'<span class="tag m">Calls a model at {plural(run.count("m"), "step")}</span>')
    if run.waits:
        found.append('<span class="tag h">Waits for a person</span>')
    if not found:
        found.append('<span class="tag c">No model</span>')
    return f'<div class="tags">{"".join(found)}</div>'


def nums(pairs: list[tuple[str, str]]) -> str:
    return (
        '<div class="nums">'
        + "".join(f"<div><b>{e(value)}</b><span>{e(label)}</span></div>" for value, label in pairs)
        + "</div>"
    )


def time_bar(run: Run) -> str:
    """Where the time of a run with a model went, between code and the model."""
    total = run.ms("c") + run.ms("m")
    if not total or not run.count("m"):
        return ""
    spans = "".join(
        f'<span class="{kind}" style="width:{run.ms(kind) / total * 100:.1f}%"></span>'
        for kind in ("c", "m")
        if run.ms(kind)
    )
    words = " · ".join(f"{KIND_WORDS[kind]} {duration(run.ms(kind))}" for kind in ("c", "m") if run.count(kind))
    return f'<div class="tl"><div class="time" role="img" aria-label="{e(words)}">{spans}</div>{e(words)}</div>'


LEGEND = (
    '<div class="legend"><span><i class="dot c"></i>code</span><span><i class="dot m"></i>model</span>'
    '<span><i class="dot h"></i>person</span>{note}</div>'
)


def stage_facts(ctx: Context, run: Run) -> tuple[list[dict], list[int]]:
    """The stages the texts name for a flow, with what this run did in each, and the stage of every step.

    A step whose node no stage names stays in the stage of the step before it; a stage this run never
    entered is left out.
    """
    stages = ctx.texts.stages(run.flow_id)
    by_node = {node: index for index, stage in enumerate(stages) for node in stage.get("nodes") or []}
    current, of_step = 0, []
    for step in run.steps:
        current = by_node.get(step.node, current)
        of_step.append(current)
    facts, renumbered = [], {}
    for index, stage in enumerate(stages):
        mine = [step for step, at in zip(run.steps, of_step, strict=True) if at == index]
        if not mine:
            continue
        kind = "m" if any(step.kind == "m" for step in mine) else "h" if any(step.kind == "h" for step in mine) else "c"
        renumbered[index] = len(facts)
        facts.append(
            {
                "name": str(stage.get("name") or ""),
                "text": str(stage.get("text") or ""),
                "icon": stage.get("icon") or KIND_ICONS[kind],
                "kind": kind,
                "who": str(stage.get("who") or KIND_WORDS[kind]),
                "calls": sum(step.kind == "m" for step in mine),
                "steps": len(mine),
            }
        )
    return facts, [renumbered.get(index, 0) for index in of_step]


def stage_list(ctx: Context, run: Run) -> str:
    facts, _ = stage_facts(ctx, run)
    items = []
    for stage in facts:
        by = stage["who"] + (
            f" · {plural(stage['calls'], 'call')}" if stage["calls"] else f" · {plural(stage['steps'], 'step')}"
        )
        cls = "" if stage["kind"] == "c" else f' class="{stage["kind"]}"'
        items.append(
            f'<li{cls}><span class="by">{e(by)}</span><h3>{e(stage["name"])}</h3><p>{e(stage["text"])}</p></li>'
        )
    return f'<ol class="steps">{"".join(items)}</ol>' if items else ""


def how_it_runs(ctx: Context, shown: list[tuple[str, Run, str, str]]) -> str:
    """The stages of a demonstration in words, over its run or runs played step by step."""
    shown = [item for item in shown if item[1].steps]
    if not shown:
        return ""
    bar = time_bar(shown[0][1]) if len(shown) == 1 else ""
    return f'<section class="sec"><h2>How it runs</h2>{players(ctx, "how", shown, described=True)}{bar}</section>'


def deeper(items: list[tuple[str, str, str]]) -> str:
    rows = "".join(f'<li><a href="{href}">{e(label)}</a><span>{e(text)}</span></li>' for href, label, text in items)
    return f'<section class="sec"><h2>Go deeper</h2><ul class="deeper">{rows}</ul></section>'


def dialog(ident: str, title: str, text: str, body: str, narrow: bool = False) -> str:
    return (
        f'<dialog id="{e(ident)}"{" class=narrow" if narrow else ""} aria-label="{e(title)}">'
        '<div class="dlg"><header><div>'
        f"<h2>{e(title)}</h2><p>{e(text)}</p></div>"
        '<button class="x" type="button" data-close aria-label="Close">✕</button></header>'
        f'<div class="in">{body}</div></div></dialog>'
    )


def switch(cls: str, choices: list[tuple[str, str]], chosen: str) -> str:
    """A row of buttons showing one panel each; without scripts every panel is simply not switched."""
    buttons = "".join(
        f'<button type="button" aria-pressed="{str(ident == chosen).lower()}" data-show="{e(ident)}">'
        f"{e(label)}</button>"
        for ident, label in choices
    )
    return f'<div class="{cls}" data-switch>{buttons}</div>'


# ---- The playable run of the start page ---------------------------------------------------------------------------


def script_json(data: object) -> str:
    """JSON that cannot end the script element it is written into, whatever a run's values hold."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def player(ctx: Context, run: Run, title: str, report: str = "", *, described: bool = False) -> str:
    """One run that can be played step by step; `described` shows the stages with their texts, not as tiles."""
    facts, of_step = stage_facts(ctx, run)
    tiles = "".join(
        f'<div class="stage{"" if stage["kind"] == "c" else " " + stage["kind"]}">{icon(stage["icon"])}'
        f"<b>{e(stage['name'])}</b><span>{e(stage['who'])}</span></div>"
        for stage in facts
    )
    stages = stage_list(ctx, run) if described else f"<div class=stages>{tiles}</div>" if tiles else ""
    cells, steps = [], []
    for index, (step, stage) in enumerate(zip(run.steps, of_step, strict=True), start=1):
        said = ctx.texts.node(run.flow_id, step.node) or step.node
        cls = "" if step.kind == "c" else f' class="{step.kind}"'
        cells.append(f'<button type="button"{cls} aria-label="{e(f"Step {index}: {said}")}"></button>')
        steps.append(
            [
                step.node,
                step.kind,
                step.ms,
                step.function,
                list(step.writes),
                step.model,
                step.prompt_tokens,
                step.answer_tokens,
                stage,
                ctx.texts.outcome(run.flow_id, step),
            ]
        )
    said = {step.node: ctx.texts.node(run.flow_id, step.node) for step in run.steps}
    data = {"steps": steps, "texts": {node: text for node, text in said.items() if text}}
    counts = [plural(len(run.steps), "step"), duration(run.ms())]
    counts += [plural(run.count("m"), "model call")] if run.count("m") else []
    note = f"Code took {duration(run.ms('c'))} of the {duration(run.ms())}." + (
        " The model took the rest." if run.count("m") and not run.count("h") else ""
    )
    if not run.count("m") and not run.count("h"):
        note = "Every step is code."
    return (
        f'<div class="player{" flat" if described else ""}" data-player data-report="{e(report)}" '
        'aria-label="A real run, playable step by step">'
        f'<div class="bar"><b>{e(title)}</b><span>{e(" · ".join(counts))}</span></div>'
        f"{stages}"
        f'<div class="strip">{"".join(cells)}</div>'
        f'<div class="now"><div class="who">{icon("code")}</div><div class="txt">'
        '<b data-now="title">Every cell is one step of the run</b>'
        '<span data-now="sub">In the order it happened, coloured by who did it.</span></div>'
        '<button class="btn small ghost" type="button" data-now="more" hidden>Details</button></div>'
        '<div class="ctl" hidden data-js><button class="btn small" type="button" data-play>'
        '<svg aria-hidden="true"><use href="#i-play"/></svg><span>Play</span></button>'
        f'<input type="range" min="0" max="{len(run.steps) - 1}" value="0" aria-label="Step of the run"></div>'
        f"{LEGEND.format(note=f'<span>{e(note)}</span>')}"
        f'<script type="application/json">{script_json(data)}</script></div>'
    )


def players(ctx: Context, ident: str, shown: list[tuple[str, Run, str, str]], *, described: bool = False) -> str:
    """The runs of `shown` - label, run, title, report - each playable, one at a time behind a row of buttons."""
    shown = [item for item in shown if item[1].steps]
    if not shown:
        return ""
    if len(shown) == 1:
        _, run, title, report = shown[0]
        return player(ctx, run, title, report, described=described)
    panels = "".join(
        f'<div class="panel" id="{ident}-{index}"{"" if index == 0 else " hidden"}>'
        f"{player(ctx, run, title, report, described=described)}{time_bar(run) if described else ''}</div>"
        for index, (_, run, title, report) in enumerate(shown)
    )
    choices = [(f"{ident}-{index}", label) for index, (label, _, _, _) in enumerate(shown)]
    return f'<div class="plays">{switch("seg", choices, f"{ident}-0")}{panels}</div>'


def step_dialog() -> str:
    """The dialog of one step, shared by every playable run of a page; the script fills it."""
    body = (
        '<p data-step="what"></p><dl class="kv" data-step="facts"></dl><div class="links">'
        '<button class="btn small ghost" type="button" data-step="previous">← Previous</button>'
        '<button class="btn small ghost" type="button" data-step="next">Next →</button>'
        '<a data-step="report" href="" hidden>Open the full record</a></div>'
    )
    return (
        '<dialog id="dlg-step" class="narrow" aria-label="One step of the run"><div class="dlg"><header><div>'
        '<h2 data-step="title"></h2><p data-step="by"></p></div>'
        '<button class="x" type="button" data-close aria-label="Close">✕</button></header>'
        f'<div class="in">{body}</div></div></dialog>'
    )


# ---- The digest demonstration -------------------------------------------------------------------------------------


def digest_runs(site: Path) -> list[Digest]:
    runs = []
    for record in sorted((site / "digest").glob("*/run.json")):
        data = json.loads(record.read_text(encoding="utf-8"))
        folder = record.parent
        files = {name for name in ("digest.md", "digest.pdf", "report.html") if (folder / name).is_file()}
        runs.append(
            Digest(folder.name, data if isinstance(data, dict) else {}, read_run(folder / "report.html"), files)
        )
    return sorted(runs, key=lambda run: run.written, reverse=True)


def featured_digest(ctx: Context, runs: list[Digest]) -> Digest | None:
    """The run the site leads with: the newest of the first way the texts prefer, else the newest of all."""
    preferred = ctx.texts.data.get("featured")
    for flow_id in preferred if isinstance(preferred, list) else []:
        for run in runs:
            if run.run and run.run.flow_id == flow_id:
                return run
    return runs[0] if runs else None


def ways(ctx: Context, runs: list[Digest], lead: Digest) -> list[Digest]:
    """The runs compared with `lead`: same pages, same goal, the newest of each way, in the order the texts give."""
    newest: dict[str, Digest] = {}
    for run in runs:
        if run.pages == lead.pages and run.goal == lead.goal:
            newest.setdefault(run.way, run)
    newest[lead.way] = lead
    order = ctx.texts.section("digest").get("order")
    order = order if isinstance(order, list) else []
    return sorted(newest.values(), key=lambda run: (order.index(run.way) if run.way in order else len(order), run.way))


def way_label(ctx: Context, run: Digest) -> str:
    way = ctx.texts.flow(run.way).get("way")
    return str((way.get("label") if isinstance(way, dict) else "") or run.record.get("scenario") or run.way)


def way_how(ctx: Context, run: Digest) -> str:
    way = ctx.texts.flow(run.way).get("way")
    return str(way.get("how", "")) if isinstance(way, dict) else ""


def models_line(ctx: Context, run: Digest) -> str:
    roles = ctx.texts.flow(run.way).get("roles")
    roles = roles if isinstance(roles, dict) else {}
    models = run.record.get("models")
    models = models if isinstance(models, dict) else {}
    named = (f"{e(str(roles.get(role, role)))} <code>{e(str(model))}</code>" for role, model in models.items())
    return " · ".join(named)


def digest_numbers(run: Digest) -> list[tuple[str, str]]:
    if run.run is None:
        return [(run.took, "run time")]
    return [(str(len(run.run.steps)), "steps"), (str(run.run.count("m")), "model calls"), (run.took, "run time")]


def digest_links(run: Digest, prefix: str, *, lead: str = "page") -> str:
    """The addresses of one run that exist, the first as a button."""
    folder = f"{prefix}{e(run.folder)}/"
    links = [(folder, "Read the digest")] if "digest.md" in run.files else []
    links += [
        (f"{folder}{name}", label)
        for name, label in (("digest.pdf", "PDF"), ("report.html", "Every step"))
        if name in run.files
    ]
    if lead == "report":
        links.sort(key=lambda link: link[1] != "Every step")
    out = [
        f'<a{' class="btn small"' if index == 0 else ""} href="{href}">{label}</a>'
        for index, (href, label) in enumerate(links)
    ]
    return f'<div class="links">{"".join(out)}</div>'


def way_card(ctx: Context, run: Digest, prefix: str, *, heading: bool = True, lead: str = "page") -> str:
    """One way of making the digest: how, its strip, its numbers, the title it wrote, its models, its addresses."""
    parts = [f"<h3>{e(way_label(ctx, run))}</h3>"] if heading else []
    if way_how(ctx, run):
        parts.append(f'<p class="how">{e(way_how(ctx, run))}</p>')
    if run.run:
        parts.append(strip(run.run))
    parts.append(nums(digest_numbers(run)))
    if run.run:
        parts.append(time_bar(run.run))
    parts.append(f'<p class="cap"><span>Title it wrote</span>{e(run.title)}</p>')
    if models_line(ctx, run):
        parts.append(f'<p class="models">{models_line(ctx, run)}</p>')
    parts.append(digest_links(run, prefix, lead=lead))
    return "".join(parts)


def compare_bars(ctx: Context, compared: list[Digest]) -> str:
    timed = [run for run in compared if run.run and run.run.ms()]
    if len(timed) < 2:
        return ""
    longest = max(run.run.ms() for run in timed)
    rows = []
    for run in timed:
        spans = "".join(
            f'<span class="{kind}" style="width:{run.run.ms(kind) / longest * 100:.1f}%"></span>'
            for kind in ("c", "m")
            if run.run.ms(kind)
        )
        rows.append(
            f'<div class="r"><span>{e(way_label(ctx, run))}</span><div class="time">{spans}</div>'
            f"<span>{run.took}</span></div>"
        )
    count = NUMBER_WORDS.get(len(timed), str(len(timed))).lower()
    return f'<div class="cmp"><b>Run time, the {count} ways</b>{"".join(rows)}</div>'


def given(ctx: Context, run: Digest, *, process: bool = False) -> str:
    """What a digest run was given: its pages, its goal, when it ran."""
    pages = "<br>".join(f'<a href="{e(url)}">{e(host_path(url))}</a>' for url in run.pages)
    started = str(ctx.texts.section("digest").get("started", ""))
    rows = [("Pages", pages), ("Goal", e(run.goal)), ("Run", e(f"{run.written}. {started}".strip()))]
    definition = ctx.texts.flow(run.way).get("definition")
    if process and definition:
        name = PurePosixPath(str(definition)).name
        rows.append(("Process", f'<a href="{ctx.source(definition)}">{e(name)}</a>, the graph as a file'))
    return '<dl class="kv">' + "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows) + "</dl>"


def pdf_link(run: Digest, prefix: str, label: str, *, button: bool = False) -> str:
    if "digest.pdf" not in run.files:
        return ""
    cls = ' class="btn small"' if button else ""
    return f'<a{cls} href="{prefix}{e(run.folder)}/digest.pdf">{label}</a>'


def digest_excerpt(ctx: Context, run: Digest) -> str:
    if "digest.md" not in run.files:
        return ""
    text = (ctx.site / "digest" / run.folder / "digest.md").read_text(encoding="utf-8")
    return f'<div class="excerpt">{excerpt(text)}</div>'


def run_item(ctx: Context, run: Digest, prefix: str) -> str:
    """One published run as a card of a list: its way and day, its title, goal, steps, numbers, pages, addresses."""
    folder = f"{prefix}{e(run.folder)}/"
    title = f'<a href="{folder}">{e(run.title)}</a>' if "digest.md" in run.files else e(run.title)
    parts = [
        f'<div class="row"><span class="tag m">{e(way_label(ctx, run))}</span>'
        f'<span class="when">{e(run.written)}</span></div><h3>{title}</h3>'
    ]
    if run.goal:
        parts.append(f'<p class="cap"><span>Goal</span>{e(run.goal)}</p>')
    if run.run:
        parts.append(strip(run.run))
    parts.append(nums(digest_numbers(run)))
    if run.pages:
        pages = "".join(f'<a href="{e(url)}">{e(host_path(url))}</a>' for url in run.pages)
        parts.append(f'<p class="cap pages"><span>Pages</span>{pages}</p>')
    if models_line(ctx, run):
        parts.append(f'<p class="models">{models_line(ctx, run)}</p>')
    links = digest_links(run, prefix)
    if "digest.md" in run.files:
        links = links.replace("</div>", f'<a href="{folder}digest.md">Markdown</a></div>')
    parts.append(links)
    return f'<li class="var">{"".join(parts)}</li>'


def digest_page(ctx: Context, runs: list[Digest]) -> str:
    words = ctx.texts.section("digest")
    title = str(words.get("title") or "Digest runs")
    lead = featured_digest(ctx, runs)
    head = '<p class="crumb"><a href="../">All demonstrations</a></p>'
    head += f'<div class="head">{tags(lead.run) if lead else ""}<h1>{e(title)}</h1>'
    head += f'<p class="lead">{e(str(words.get("lead") or words.get("purpose") or ""))}</p>'
    if lead is None:
        return head + '</div><section class="sec"><h2>Every run</h2><p class="sub">No run published yet.</p></section>'
    compared = ways(ctx, runs, lead)
    body = [head + f'<div class="given">{given(ctx, lead)}</div></div>']
    played = [lead] + [run for run in compared if run is not lead]
    body.append(
        how_it_runs(
            ctx,
            [
                (
                    way_label(ctx, run),
                    run.run,
                    f"The “{way_label(ctx, run)}” run",
                    f"{run.folder}/report.html" if "report.html" in run.files else "",
                )
                for run in played
                if run.run
            ],
        )
    )
    count = NUMBER_WORDS.get(len(compared), str(len(compared)))
    heading = f"{count} ways, same pages, same goal" if len(compared) > 1 else "The run"
    cards = "".join(f'<article class="var">{way_card(ctx, run, "")}</article>' for run in compared)
    sub = f'<p class="sub">{e(str(words.get("ways", "")))}</p>' if len(compared) > 1 and words.get("ways") else ""
    body.append(
        f'<section class="sec"><h2>{heading}</h2>{sub}<div class="variants">{cards}</div>'
        f"{compare_bars(ctx, compared)}</section>"
    )
    if digest_excerpt(ctx, lead):
        body.append(
            '<section class="sec"><h2>The result</h2>'
            f'<p class="sub">The opening of the “{e(way_label(ctx, lead))}” digest, as delivered. '
            f"{e(str(words.get('result', '')))}</p>{digest_excerpt(ctx, lead)}"
            f'<div class="links"><a class="btn small ghost" href="{e(lead.folder)}/">Read all of it</a>'
            f"{pdf_link(lead, '', 'Open the PDF')}</div></section>"
        )
    every = "".join(run_item(ctx, run, "") for run in runs)
    body.append(
        '<section class="sec" id="runs"><h2>Every run</h2>'
        f'<p class="sub">{plural(len(runs), "run")} published, newest first.</p>'
        f'<ul class="variants listed">{every}</ul></section>'
    )
    links = []
    if "report.html" in lead.files:
        links.append(
            (
                f"{e(lead.folder)}/report.html",
                "The run, step by step",
                "The graph, the path taken, every prompt sent and every answer.",
            )
        )
    definition = ctx.texts.flow(lead.way).get("definition")
    if definition:
        links.append((ctx.source(definition), "The process as a file", "The graph this run executed, written as JSON."))
    if words.get("walkthrough"):
        links.append(
            (ctx.source(words["walkthrough"]), "Walkthrough and measurements", str(words.get("walkthrough_text", "")))
        )
    links.append(("../", "All demonstrations", "The start page and the other processes."))
    body.append(deeper(links))
    return "".join(body)


def digest_dialog(ctx: Context, runs: list[Digest], lead: Digest) -> str:
    """The preview of the digest demonstration on the start page: how it ran, the result, what it was given."""
    words = ctx.texts.section("digest")
    compared = ways(ctx, runs, lead)
    panels = "".join(
        f'<div class="panel" id="way-{index}"{"" if run is lead else " hidden"}>'
        f"{way_card(ctx, run, 'digest/', heading=False, lead='report')}</div>"
        for index, run in enumerate(compared)
    )
    choices = [(f"way-{index}", way_label(ctx, run)) for index, run in enumerate(compared)]
    chooser = switch("seg", choices, f"way-{compared.index(lead)}") if len(compared) > 1 else ""
    how = f'<div class="panel" id="d-how">{chooser}{panels}{compare_bars(ctx, compared)}</div>'
    tabs = [("d-how", "How it ran")]
    result = ""
    if digest_excerpt(ctx, lead):
        tabs.append(("d-result", "The result"))
        result = (
            f'<div class="panel" id="d-result" hidden>{digest_excerpt(ctx, lead)}<div class="links">'
            f"{pdf_link(lead, 'digest/', 'Open the PDF', button=True)}"
            f'<a href="digest/{e(lead.folder)}/">Read all of it</a></div>'
            f'<p class="note">{e(str(words.get("result", "")))}</p></div>'
        )
    tabs.append(("d-given", "What it was given"))
    was_given = f'<div class="panel" id="d-given" hidden>{given(ctx, lead, process=True)}</div>'
    pages = plural(len(lead.pages), "page")
    text = (
        f"{pages}, one goal, run {NUMBER_WORDS.get(len(compared), str(len(compared))).lower()} ways."
        if len(compared) > 1
        else f"{pages}, one goal."
    )
    body = (
        f"{switch('tabs', tabs, 'd-how')}{how}{result}{was_given}"
        '<div class="links"><a class="btn small ghost" href="digest/">Open the page</a></div>'
    )
    return dialog("dlg-digest", str(words.get("title") or "Digest runs"), text, body)


def run_page(ctx: Context, run: Digest) -> str:
    """One digest run as a page of its own: what it was given, its numbers, its addresses, then the digest."""
    text = (ctx.site / "digest" / run.folder / "digest.md").read_text(encoding="utf-8")
    label = f'<span class="tag m">{e(way_label(ctx, run))}</span>'
    facts = [f'<div class="tags">{label}</div>', f'<div class="given">{given(ctx, run)}</div>']
    if way_how(ctx, run):
        facts.append(f'<p class="sub">{e(way_how(ctx, run))}</p>')
    if run.run:
        report = "report.html" if "report.html" in run.files else ""
        facts.append(player(ctx, run.run, f"The “{way_label(ctx, run)}” run", report))
    facts.append(nums(digest_numbers(run)))
    if run.run:
        facts.append(time_bar(run.run))
    if models_line(ctx, run):
        facts.append(f'<p class="models">{models_line(ctx, run)}</p>')
    links = [
        f'<a class="btn small" href="{name}">{label}</a>'
        for name, label in (("digest.pdf", "PDF"),)
        if name in run.files
    ]
    links.append('<a href="digest.md">Markdown</a>')
    links += ['<a href="report.html">Every step</a>'] if "report.html" in run.files else []
    links.append('<a href="../">Every digest run</a>')
    return (
        '<p class="crumb"><a href="../">Every digest run</a></p>'
        f'<div class="head">{"".join(facts)}<div class="links">{"".join(links)}</div></div>'
        f'<section class="sec"><article class="paper">{markdown(text)}</article></section>'
    )


# ---- A demonstration without a digest -----------------------------------------------------------------------------


def demo_flows(ctx: Context, demo: dict) -> tuple[list[Demo], list[tuple[str, str]]]:
    """The demonstrations `demo.json` leads to, by the flow each report names, and the pages that are no report."""
    demos: dict[str, Demo] = {}
    others = []
    for item in demo.get("items") or []:
        if not isinstance(item, dict):
            continue
        href = safe_relative(item.get("href"))
        if not href:
            continue
        run = read_run(ctx.site / href)
        if run is None or not SAFE_NAME.match(run.flow_id) or run.flow_id in RESERVED:
            others.append((href, str(item.get("title") or href)))
        else:
            demos.setdefault(run.flow_id, Demo(run.flow_id)).reports.append((href, run))
    return list(demos.values()), others


def flow_title(ctx: Context, flow_id: str) -> str:
    return str(ctx.texts.flow(flow_id).get("title") or flow_id)


def answers(ctx: Context, demo: Demo) -> list[tuple[str, dict, str, Run]]:
    """The answers of the waiting question that a published run really took: option, its texts, that run."""
    waiting = demo.waiting
    known = ctx.texts.flow(demo.flow_id).get("answers")
    if waiting is None or not isinstance(known, dict):
        return []
    lists = (waiting[1].pending.get("presented") or {}).get("lists") or waiting[1].pending.get("lists") or {}
    found = []
    for option in lists.get("options") or []:
        words = known.get(option)
        if not isinstance(words, dict):
            continue
        for href, run in demo.reports:
            if run.status == "completed" and run.ending and run.ending == words.get("ending"):
                found.append((str(option), words, href, run))
                break
    return found


def state_label(ctx: Context, demo: Demo, run: Run) -> tuple[str, str, str]:
    """How one report of a demonstration is named: tone, state, a line about it."""
    if run.pending:
        return "wait", "Waiting", "Stopped on its question"
    for option, words, _, answered in answers(ctx, demo):
        if answered is run:
            return str(words.get("tone") or "ok"), option.capitalize(), str(words.get("state") or "")
    return (
        ("ok", "Completed", "Ran to its end")
        if run.status == "completed"
        else ("stop", run.status.capitalize() or "Run", "")
    )


def route(ctx: Context, flow_id: str, state: str, cells: list[tuple[str, str, str]], hidden: bool) -> str:
    tiles = "".join(
        f'<div class="f4 {cls}"><b>{e(ctx.texts.stage_name(flow_id, node))}</b><span>{KIND_WORDS[kind]}</span></div>'
        for node, kind, cls in cells
    )
    return f'<div class="route" data-state="{e(state)}"{" hidden" if hidden else ""}>{tiles}</div>'


def question(ctx: Context, demo: Demo, up: str, level: str = "h3") -> str:
    """The question of the waiting run as a card, and the route each published answer took.

    The card and the routes are the real runs': the question is the paused report's, every outcome a
    report that was answered that way. An answer nobody published a run for gets no button.
    """
    waiting = demo.waiting
    if waiting is None:
        return ""
    run = waiting[1]
    pending = run.pending
    fields = (pending.get("presented") or {}).get("fields") or pending.get("presentation") or {}
    asked = str(pending.get("node_id") or "")
    taken = answers(ctx, demo)
    after = taken[0][3].steps[len(run.steps) + 1 :] if taken else ()
    done = [(step.node, step.kind, "done") for step in run.steps]
    routes = [
        route(
            ctx,
            demo.flow_id,
            "waiting",
            [*done, (asked, "h", "wait"), *((s.node, s.kind, "todo") for s in after)],
            False,
        )
    ]
    outcomes = [
        '<div class="out idle" data-state="waiting">Nothing has run since the question. '
        "The state is saved, and the run can wait as long as it takes.</div>"
    ]
    names = [str(item.get("name")) for item in pending.get("answer") or [] if isinstance(item, dict)]
    buttons = []
    for option, words, _, answered in taken:
        tone = str(words.get("tone") or "ok")
        cells = [
            (s.node, s.kind, "done" if index <= len(run.steps) else tone) for index, s in enumerate(answered.steps)
        ]
        routes.append(route(ctx, demo.flow_id, option, cells, True))
        said = re.sub(
            r"\{(\w+)\}",
            lambda match: (
                f'<span data-fill="{match.group(1)}">someone</span>' if match.group(1) in names else match.group(0)
            ),
            e(str(words.get("outcome") or "")),
        )
        outcomes.append(f'<div class="out {e(tone)}" data-state="{e(option)}" hidden>{said}</div>')
        buttons.append(
            f'<button class="btn small {e(tone)}" type="button" data-answer="{e(option)}">'
            f"{e(str(words.get('button') or option))}</button>"
        )
    inputs = "".join(
        f"<label>{e(str(item.get('description') or item.get('name')))}"
        f'<input data-field="{e(str(item.get("name")))}" value="visitor"></label>'
        for item in pending.get("answer") or []
        if isinstance(item, dict)
    )
    acts = (
        f'<div class="panel" hidden data-js>{inputs}<div class="acts">{"".join(buttons)}'
        '<button class="btn small ghost" type="button" data-answer="">Start over</button></div></div>'
        if buttons
        else ""
    )
    goal = f'<p class="note">Goal of the step: {e(str(fields.get("goal")))}</p>' if fields.get("goal") else ""
    card = (
        '<div class="q"><span class="lab">The run is waiting for a person</span>'
        f"<{level}>{e(str(fields.get('title') or asked))}</{level}>"
        f"<p>{e(str(fields.get('instruction') or ''))}</p>{goal}{acts}</div>"
    )
    states = "".join(
        f'<a class="state {tone}" href="{up}{e(href)}"><b>{e(state)}</b>'
        f"The real run: {e(line[:1].lower() + line[1:])}</a>"
        for href, published in demo.reports
        for tone, state, line in [state_label(ctx, demo, published)]
    )
    note = (
        '<p class="note">This card replays the question of a real run. '
        "The real run is answered from the command line.</p>"
    )
    return (
        f'<div class="panel" data-question>{"".join(routes)}{card}{"".join(outcomes)}{note}'
        f'<div class="states">{states}</div></div>'
    )


def deliverables(ctx: Context, demo: Demo, up: str) -> list[tuple[str, str]]:
    """The files the run delivered that the site really holds, under the folder named after the flow."""
    found = []
    for artifact in demo.primary[1].model.get("artifacts") or []:
        path = safe_relative(artifact.get("path")) if isinstance(artifact, dict) and artifact.get("deliverable") else ""
        if path and (ctx.site / demo.flow_id / path).is_file():
            found.append((f"{up}{e(demo.flow_id)}/{e(path)}", PurePosixPath(path).name))
    return found


def preview(ctx: Context, demo: Demo) -> str:
    """The first rows of the table a run delivered, when the texts name one and the site holds it."""
    words = ctx.texts.flow(demo.flow_id).get("preview")
    path = safe_relative(words.get("file")) if isinstance(words, dict) else ""
    source = ctx.site / demo.flow_id / path
    if not path or not source.is_file():
        return ""
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if len(rows) < 2:
        return ""
    wanted = [name for name in words.get("columns") or [] if name in rows[0]] or rows[0][:6]
    cut = words.get("cut") if isinstance(words.get("cut"), dict) else {}
    body = []
    for row in rows[1 : 1 + number(words.get("rows") or 5)]:
        cells = []
        for name in wanted:
            value = row[rows[0].index(name)] if rows[0].index(name) < len(row) else ""
            short = number(cut.get(name))
            cells.append(f"<td>{e(value[:short] + '…' if short and len(value) > short else value)}</td>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    head = "".join(f"<th>{e(name)}</th>" for name in wanted)
    title = f"<b>{e(str(words.get('title')))}</b>" if words.get("title") else ""
    return (
        f'{title}<div class="tblwrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
    )


def demo_numbers(ctx: Context, demo: Demo, up: str) -> list[tuple[str, str]]:
    run = demo.primary[1]
    pairs = [(str(len(run.steps)), "steps")]
    if demo.waiting or run.count("h"):
        endings = len({published.ending for _, published in demo.reports if published.status == "completed"})
        pairs += [("1", "question"), (str(endings), "endings" if endings != 1 else "ending")]
    else:
        pairs.append((duration(run.ms()), "run time"))
    files = len(deliverables(ctx, demo, up))
    return pairs + ([(str(files), "files written" if files != 1 else "file written")] if files else [])


def report_links(ctx: Context, demo: Demo, up: str) -> list[tuple[str, str]]:
    if len(demo.reports) == 1:
        return [(f"{up}{e(demo.reports[0][0])}", "Every step of this run")]
    return [(f"{up}{e(href)}", f"Every step, {state_label(ctx, demo, run)[1].lower()}") for href, run in demo.reports]


def inputs_given(run: Run) -> str:
    """The inputs a run was started with, under the description its definition gives each."""
    definition = run.model.get("definition") if isinstance(run.model.get("definition"), dict) else {}
    described = {
        str(item.get("name")): str(item.get("description") or "")
        for item in definition.get("inputs") or []
        if isinstance(item, dict)
    }
    rows = "".join(
        f"<dt>{e(described.get(str(item.get('name'))) or str(item.get('name')))}</dt>"
        f"<dd><code>{e(str(item.get('value')))}</code></dd>"
        for item in run.model.get("parameters") or []
        if isinstance(item, dict) and item.get("is_input")
    )
    return f'<div class="given"><dl class="kv">{rows}</dl></div>' if rows else ""


def flow_page(ctx: Context, demo: Demo) -> str:
    words = ctx.texts.flow(demo.flow_id)
    up = "../"
    run = demo.primary[1]
    lead = str(words.get("lead") or words.get("purpose") or "")
    body = [
        '<p class="crumb"><a href="../">All demonstrations</a></p>'
        f'<div class="head">{tags(run)}<h1>{e(flow_title(ctx, demo.flow_id))}</h1>'
        f'<p class="lead">{e(lead)}</p>{inputs_given(run)}</div>'
    ]
    if demo.waiting:
        body.append(
            '<section class="sec"><h2>The question</h2><p class="sub">The run stopped here and waited. '
            f"Answer the question and see which way the run goes.</p>{question(ctx, demo, up)}</section>"
        )
    primary = demo.primary
    ordered = [primary] + [item for item in demo.reports if item is not primary and not item[1].pending]
    states = [(href, played, state_label(ctx, demo, played)[1]) for href, played in ordered]
    body.append(
        how_it_runs(ctx, [(state, played, f"The run: {state.lower()}", up + href) for href, played, state in states])
    )
    files = deliverables(ctx, demo, up)
    if files or preview(ctx, demo):
        links = "".join(f'<a href="{href}">{e(name)}</a>' for href, name in files)
        body.append(
            f'<section class="sec"><h2>The result</h2>{preview(ctx, demo)}<div class="links">{links}</div></section>'
        )
    links = [
        (href, label, "The graph, the path taken, what every step read and wrote.")
        for href, label in report_links(ctx, demo, up)
    ]
    if words.get("definition"):
        links.append(
            (ctx.source(words["definition"]), "The process as a file", "The graph this run executed, written as JSON.")
        )
    if words.get("walkthrough"):
        links.append((ctx.source(words["walkthrough"]), "Walkthrough", str(words.get("walkthrough_text", ""))))
    links.append(("../", "All demonstrations", "The start page and the other processes."))
    body.append(deeper(links))
    return "".join(body)


def flow_dialog(ctx: Context, demo: Demo) -> str:
    """The preview of one demonstration on the start page."""
    words = ctx.texts.flow(demo.flow_id)
    run = demo.primary[1]
    if demo.waiting:
        body = question(ctx, demo, "", level="h4")
    else:
        body = (
            f"<p>{e(str(words.get('lead') or words.get('purpose') or ''))}</p>{strip(run)}"
            f"{nums(demo_numbers(ctx, demo, ''))}{preview(ctx, demo)}"
        )
    links = [f'<a class="btn small" href="{href}">{e(label)}</a>' for href, label in report_links(ctx, demo, "")[:1]]
    links += [f'<a href="{href}">{e(label)}</a>' for href, label in report_links(ctx, demo, "")[1:] if not demo.waiting]
    links += [f'<a href="{href}">{e(name)}</a>' for href, name in deliverables(ctx, demo, "")]
    links.append(f'<a class="btn small ghost" href="{e(demo.flow_id)}/">Open the page</a>')
    text = str(words.get("dialog") or " · ".join(f"{value} {label}" for value, label in demo_numbers(ctx, demo, "")))
    return dialog(
        f"dlg-{demo.flow_id}", flow_title(ctx, demo.flow_id), text, f'{body}<div class="links">{"".join(links)}</div>'
    )


# ---- The start page -------------------------------------------------------------------------------------------------


def tile(href: str, opens: str, picture: str, run: Run | None, title: str, text: str, numbers: str, call: str) -> str:
    return (
        f'<a class="tile" href="{e(href)}" data-open="{e(opens)}"><div class="pic">{picture}</div>'
        f'<div class="body">{tags(run)}'
        f'<h3>{e(title)}</h3><p>{e(text)}</p>{numbers}<span class="open">{e(call)} →</span></div></a>'
    )


def start_page(ctx: Context, runs: list[Digest], demos: list[Demo], others: list[tuple[str, str]]) -> tuple[str, str]:
    """The start page and the dialogs it opens."""
    site = ctx.texts.section("site")
    words = ctx.texts.section("digest")
    lead = featured_digest(ctx, runs)
    dialogs, tiles = [], []

    shown = []
    if lead and lead.run:
        name = str(words.get("title") or "A digest")
        report = f"digest/{lead.folder}/report.html" if "report.html" in lead.files else ""
        shown.append((name, lead.run, f"A real run: {name}, {plural(len(lead.pages), 'page')}", report))
    for demo in demos:
        name = flow_title(ctx, demo.flow_id)
        shown.append((name, demo.primary[1], f"A real run: {name}", demo.primary[0]))
    played = players(ctx, "play", shown)
    if played:
        dialogs.append(step_dialog())

    if lead:
        compared = ways(ctx, runs, lead)
        numbers = digest_numbers(lead)[:1] + digest_numbers(lead)[-1:] if lead.run else digest_numbers(lead)
        numbers += [(str(len(compared)), "ways compared")] if len(compared) > 1 else []
        shown_picture = picture(words.get("picture"), strip(lead.run, mini=False) if lead.run else "")
        tiles.append(
            tile(
                "digest/",
                "dlg-digest",
                shown_picture,
                lead.run,
                str(words.get("title") or "Digest runs"),
                str(words.get("purpose") or lead.goal),
                nums(numbers),
                "Open the demonstration",
            )
        )
        dialogs.append(digest_dialog(ctx, runs, lead))
    for demo in demos:
        flow = ctx.texts.flow(demo.flow_id)
        run = demo.waiting[1] if demo.waiting else demo.primary[1]
        shown_picture = picture(flow.get("picture"), strip(demo.primary[1], mini=False))
        tiles.append(
            tile(
                f"{demo.flow_id}/",
                f"dlg-{demo.flow_id}",
                shown_picture,
                run,
                flow_title(ctx, demo.flow_id),
                str(flow.get("purpose") or ""),
                nums(demo_numbers(ctx, demo, "")),
                str(flow.get("open") or "Open the demonstration"),
            )
        )
        dialogs.append(flow_dialog(ctx, demo))

    ideas = "".join(
        f'<div class="idea {str(idea.get("kind"))[:1] if idea.get("kind") != "person" else "h"}">'
        f'<div class="ic">{icon({"person": "human"}.get(idea.get("kind"), idea.get("kind")))}</div>'
        f"<h3>{e(str(idea.get('title', '')))}</h3><p>{e(str(idea.get('text', '')))}</p></div>"
        for idea in site.get("ideas") or []
        if isinstance(idea, dict)
    )
    count = len(site.get("ideas") or [])
    hero = (
        f'<section class="hero{"" if played else " alone"}"><div class="say">'
        f"<h1>{inline(str(site.get('headline') or ctx.name))}</h1>"
        f'<p class="lead">{e(str(site.get("lead") or ""))}</p>'
        '<div class="cta"><a class="btn" href="#demos">See the demonstrations</a>'
        f'<a class="btn ghost" href="{e(ctx.repo_url)}">Source on GitHub</a></div></div>{played}</section>'
    )
    body = [hero]
    if ideas:
        body.append(
            f'<section class="sec"><h2>{NUMBER_WORDS.get(count, count)} ideas</h2>'
            f'<div class="ideas">{ideas}</div></section>'
        )

    demonstrations = [f'<h2>Demonstrations</h2><p class="sub">{e(str(site.get("demonstrations") or ""))}</p>']
    demonstrations.append(f'<div class="tiles">{"".join(tiles)}</div>' if tiles else "")
    if others:
        listed = "".join(f'<li><a href="{e(href)}">{e(title)}</a></li>' for href, title in others)
        demonstrations.append(f'<ul class="runs">{listed}</ul>')
    if not tiles and not others:
        demonstrations.append('<p class="sub">No run published yet.</p>')
    if runs:
        latest = "".join(run_item(ctx, run, "digest/") for run in runs[:LATEST])
        demonstrations.append(
            f'<h3 class="over">Latest digest runs</h3><ul class="variants listed">{latest}</ul>'
            '<p><a class="btn small ghost" href="digest/#runs">Every published digest run</a></p>'
        )
    body.append(f'<section class="sec" id="demos">{"".join(demonstrations)}</section>')

    run_words = site.get("run") if isinstance(site.get("run"), dict) else {}
    command = "\n".join(str(line) for line in run_words.get("command") or [])
    command = command.replace("{clone_url}", f"{ctx.repo_url}.git").replace("{name}", ctx.name)
    more = [
        f'<a href="{ctx.source(site[key])}">{label}</a>'
        for key, label in (("motivation", "Why this exists"), ("examples", "All shipped examples"))
        if site.get(key)
    ]
    more.append(f'<a href="{e(ctx.repo_url)}#readme">README</a>')
    if command:
        body.append(
            '<section class="sec" id="run"><h2>Run it yourself</h2>'
            f'<p class="sub">{e(str(run_words.get("text") or ""))}</p>'
            f'<div class="cmd"><pre id="cmd-text">{e(command)}</pre>'
            '<button class="btn small ghost" type="button" data-copy="cmd-text" hidden data-js>Copy</button></div>'
            f'<p class="sub">{" · ".join(more)}</p></section>'
        )
    return "".join(body), "".join(dialogs)


# ---- The document every page shares ---------------------------------------------------------------------------------


def page(ctx: Context, title: str, body: str, up: str = "", dialogs: str = "") -> str:
    site = ctx.texts.section("site")
    nav = [(f"{up}#demos", "Demonstrations"), (f"{up}#run", "Run it yourself"), (f"{e(ctx.repo_url)}#readme", "README")]
    if site.get("motivation"):
        nav.append((ctx.source(site["motivation"]), "Why it exists"))
    nav.append((e(ctx.repo_url), "GitHub"))
    licence = f" · {e(str(site['licence']))}" if site.get("licence") else ""
    footer = (
        f'Built {e(ctx.built)} from <a href="{e(ctx.repo_url)}/commit/{e(ctx.commit)}">'
        f"<code>{e(ctx.commit[:7])}</code></a> "
        f'on <code>{e(ctx.ref)}</code> · <a href="{e(ctx.repo_url)}">source</a>{licence}'
    )
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{e(title)}</title>\n<link rel="stylesheet" href="{up}assets/showcase.css?v={ctx.version}">\n'
        "</head>\n<body>\n"
        f'{SPRITE}\n<div class="wrap">\n<header class="top"><a class="name" href="{up or "./"}">{MARK}{e(ctx.name)}</a>'
        f"<nav>{''.join(f'<a href="{href}">{label}</a>' for href, label in nav)}</nav></header>\n"
        f"<main>\n{body}\n</main>\n<footer>{footer}</footer>\n</div>\n"
        f"{dialogs or (step_dialog() if 'data-player' in body else '')}\n"
        f'<script src="{up}assets/showcase.js?v={ctx.version}" defer></script>\n</body>\n</html>\n'
    )


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    site = Path(sys.argv[1])
    texts_file = HERE / "showcase_texts.json"
    texts = Texts(json.loads(texts_file.read_text(encoding="utf-8")) if texts_file.is_file() else {})
    built = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
    ctx = Context(site, sys.argv[2].rstrip("/"), sys.argv[3], sys.argv[4], texts, built)

    demo_file = site / "demo.json"
    demo = json.loads(demo_file.read_text(encoding="utf-8")) if demo_file.exists() else {}
    demos, others = demo_flows(ctx, demo if isinstance(demo, dict) else {})
    runs = digest_runs(site)
    digest_title = str(texts.section("digest").get("title") or "Digest runs")

    (site / "assets").mkdir(parents=True, exist_ok=True)
    for name in ASSETS:
        shutil.copyfile(HERE / name, site / "assets" / name)
    body, dialogs = start_page(ctx, runs, demos, others)
    write(site / "index.html", page(ctx, ctx.name, body, dialogs=dialogs))
    write(site / "digest" / "index.html", page(ctx, f"{digest_title} · {ctx.name}", digest_page(ctx, runs), up="../"))
    for run in runs:
        if "digest.md" in run.files:
            write(site / "digest" / run.folder / "index.html", page(ctx, run.title, run_page(ctx, run), up="../../"))
    for found in demos:
        title = f"{flow_title(ctx, found.flow_id)} · {ctx.name}"
        write(site / found.flow_id / "index.html", page(ctx, title, flow_page(ctx, found), up="../"))


if __name__ == "__main__":
    main()
