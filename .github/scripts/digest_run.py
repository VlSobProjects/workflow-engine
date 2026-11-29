"""Run one shipped documentation digest in CI and write its folder of the published site.

Read from the environment, never from the command line, so no input reaches a shell:
  DIGEST_BASE_URL  the /v1 root of the OpenAI-compatible model server (a repository secret)
  SCENARIO         judged | refined | simple
  PAGES            the addresses of the pages, separated by spaces or new lines
  GOAL             what the digest collects
  LABEL            a short name for the run's folder (optional)
  JUDGE_MODEL, WORKER_MODEL   models overriding the measured defaults (optional)
  WORK_DIR, SITE_DIR          the engine's working folder and the checkout of the published site

The run's folder `digest/<date>-<scenario>[-<label>]/` gets the digest as PDF and Markdown, the
engine's report of the session and `run.json` with the parameters, the models and the time, never the
server's address. Before anything is kept the folder is searched for the address; a hit fails the job.
Exit codes: the engine's for a failed run, 5 for an address found, 4 for a bad input.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

DEFINITIONS = {
    "simple": "examples/documentation-digest.json",
    "judged": "examples/documentation-digest-judged.json",
    "refined": "examples/documentation-digest-refined.json",
}
# The assignment measured best on a 36 GB GPU server, session 2026-11-29-investigation-1.
DEFAULTS = {
    "simple": {"local": "gemma4:26b-a4b-it-q8_0"},
    "judged": {"judge": "qwen3:4b-instruct-2507-q8_0", "worker": "gemma4:31b"},
    "refined": {"judge": "qwen3:4b-instruct-2507-q8_0", "worker": "gemma4:31b"},
}
LABEL = re.compile(r"[^a-z0-9-]+")


def fail(message: str, code: int = 4) -> None:
    print(message, file=sys.stderr)
    sys.exit(code)


def engine(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["uv", "run", "workflow-engine", *args], capture_output=True, text=True, encoding="utf-8")


def main() -> None:
    env = os.environ
    base_url = env.get("DIGEST_BASE_URL", "").strip()
    scenario = env.get("SCENARIO", "").strip()
    pages = env.get("PAGES", "").split()
    goal = " ".join(env.get("GOAL", "").split())
    if not base_url:
        fail("The secret DIGEST_BASE_URL is not set.")
    if scenario not in DEFINITIONS:
        fail(f"Unknown scenario {scenario!r}.")
    if not pages or any(not page.startswith(("http://", "https://")) for page in pages):
        fail("PAGES must list one or more http(s) addresses.")
    if not goal:
        fail("GOAL is empty.")

    models = dict(DEFAULTS[scenario])
    if env.get("JUDGE_MODEL", "").strip() and "judge" in models:
        models["judge"] = env["JUDGE_MODEL"].strip()
    if env.get("WORKER_MODEL", "").strip():
        models["worker" if "worker" in models else "local"] = env["WORKER_MODEL"].strip()
    options = {"timeout": 900, "body_fields": {"reasoning_effort": "none"}}
    providers = {
        role: {"adapter": "openai_compatible", "base_url": base_url, "model": model, "options": options}
        for role, model in models.items()
    }
    work = Path(env["WORK_DIR"])
    work.mkdir(parents=True, exist_ok=True)
    config = work / "digest_config.json"
    config.write_text(
        json.dumps(
            {
                "work_dir": work.as_posix(),
                "external_modules": [
                    "workflow_engine_content",
                    "workflow_engine_content.pdf",
                    "workflow_engine_providers",
                ],
                "providers": providers,
                "hard_max_nodes_visited": 20000,
            }
        ),
        encoding="utf-8",
    )

    written = datetime.now(tz=UTC)
    label = LABEL.sub("-", env.get("LABEL", "").lower()).strip("-")[:40]
    folder_name = f"{written:%Y-%m-%d-%H%M}-{scenario}" + (f"-{label}" if label else "")
    folder = Path(env["SITE_DIR"]) / "digest" / folder_name
    export = work / "export"
    started = time.monotonic()
    run = engine(
        "run", "--json", "--config", config.as_posix(), "--workflow-file", DEFINITIONS[scenario],
        "--export-dir", export.as_posix(),
        "--input", f"pages:list={json.dumps(pages)}", "--input", f"goal:str={goal}",
    )  # fmt: skip
    seconds = round(time.monotonic() - started)
    try:
        result = json.loads(run.stdout)
    except json.JSONDecodeError:
        fail(f"The engine gave no result (exit {run.returncode}).", run.returncode or 4)
    status = result.get("workflow_status")
    print(f"{scenario}: {status} in {seconds} s, exit {run.returncode}")
    if status != "completed":
        fail(f"The digest did not complete: {result.get('error_code')}", run.returncode or 3)

    folder.mkdir(parents=True)
    report = engine(
        "report", "--config", config.as_posix(), "--session-id", result["session_id"],
        "--output", (folder / "report.html").as_posix(),
    )  # fmt: skip
    if report.returncode != 0:
        fail(f"The report was not written (exit {report.returncode}).", report.returncode)
    for name in ("digest.md", "digest.pdf"):
        shutil.copy(next(export.rglob(name)), folder / name)
    title = (folder / "digest.md").read_text(encoding="utf-8").partition("\n")[0].lstrip("# ").strip()
    (folder / "run.json").write_text(
        json.dumps(
            {
                "title": title,
                "scenario": scenario,
                "goal": goal,
                "pages": pages,
                "models": models,
                "seconds": seconds,
                "written": f"{written:%Y-%m-%d %H:%M} UTC",
                "commit": env.get("GITHUB_SHA", ""),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    address = urlsplit(base_url)
    needles = {needle for needle in (address.hostname or "", address.netloc) if needle}
    for path in folder.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            if any(needle.encode() in data for needle in needles):
                shutil.rmtree(folder)
                fail(f"The server's address appears in {path.name}; nothing is published.", 5)
    print(f"written: digest/{folder_name}/")


if __name__ == "__main__":
    main()
