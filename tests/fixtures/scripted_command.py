"""A scripted process standing in for a command-line agent, started by the `claude_cli` tests.

Started as ``python scripted_command.py <script.json> <the adapter's arguments...>``. It writes down
what it was started with beside the script file, so a test reads back the arguments, the standard
input, the directory and the environment the adapter gave it, and then does what the script says:
print a document, write to standard error, sleep, exit with a code. See ADR 028 §9.
"""

import json
import os
import sys
import time
from pathlib import Path

CAPTURED_VARIABLES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def main() -> int:
    script_file = Path(sys.argv[1])
    arguments = sys.argv[2:]
    script = json.loads(script_file.read_text(encoding="utf-8"))
    if arguments == ["--version"]:
        version = script.get("version")
        if version is None:
            return 1
        sys.stdout.write(f"{version}\n")
        return 0

    system_prompt = None
    if "--system-prompt-file" in arguments:
        system_prompt = Path(arguments[arguments.index("--system-prompt-file") + 1]).read_text(encoding="utf-8")
    capture = {
        "arguments": arguments,
        "stdin": sys.stdin.buffer.read().decode("utf-8"),
        "cwd": Path.cwd().as_posix(),
        "cwd_entries": sorted(entry.name for entry in Path.cwd().iterdir()),
        "system_prompt": system_prompt,
        "environment": {name: os.environ[name] for name in CAPTURED_VARIABLES if name in os.environ},
    }
    calls_file = script_file.with_suffix(".calls.json")
    calls = json.loads(calls_file.read_text(encoding="utf-8")) if calls_file.exists() else []
    calls.append(capture)
    calls_file.write_text(json.dumps(calls), encoding="utf-8")

    if script.get("sleep"):
        time.sleep(script["sleep"])
    stdout = script.get("stdout")
    if stdout is not None:
        sys.stdout.write(stdout if isinstance(stdout, str) else json.dumps(stdout))
    if script.get("stderr"):
        sys.stderr.write(script["stderr"])
    return int(script.get("exit", 0))


if __name__ == "__main__":
    sys.exit(main())
