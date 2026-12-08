"""A stand-in for the few ``herdr`` commands ``m2b cockpit go`` runs, answering as herdr 0.9.3 does.

The state is ``{"panes": [...], "start": "ok"}``: each pane as ``herdr pane list`` prints it (``pane_id``,
``workspace_id``, ``cwd``, ``foreground_cwd``, ``agent``, and ``agent_session`` where a test names the
Claude session in it). ``workspace create --cwd <folder> --label
<label>`` adds a workspace whose root pane runs a shell in that folder; ``agent start <name> --kind
claude --pane <id>`` makes that pane's agent ``claude``, or, with ``start`` ``agent_not_ready``, fails
as herdr does while Claude Code asks whether to trust the folder (the pane then names Claude with
``agent_status`` ``blocked``), with ``busy`` as it does for a
pane whose program still runs, and with ``failed`` as it does for
a pane that is not at a shell prompt. ``agent focus`` finds a pane by its
id, ``workspace focus`` a workspace. An error is herdr's JSON on standard error, nothing on standard
output, and exit 1, as herdr 0.9.3 answers a command that failed. Every
call is appended to ``calls`` in the state.

Usage: python3 fake_herdr.py <state file> <command> ...
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any


def _error(command: str, code: str, message: str) -> int:
    print(json.dumps({"error": {"code": code, "message": message}, "id": f"cli:{command}"}), file=sys.stderr)
    return 1


def _ok(command: str, result: dict[str, Any]) -> int:
    print(json.dumps({"id": f"cli:{command}", "result": result}))
    return 0


def _option(arguments: list[str], name: str) -> str | None:
    return arguments[arguments.index(name) + 1] if name in arguments else None


def main(state_path: Path, arguments: list[str]) -> int:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.setdefault("calls", []).append(arguments)
    panes: list[dict[str, Any]] = state.setdefault("panes", [])
    try:
        return _answer(state, panes, arguments)
    finally:
        state_path.write_text(json.dumps(state), encoding="utf-8")


def _answer(state: dict[str, Any], panes: list[dict[str, Any]], arguments: list[str]) -> int:
    if state.get("down"):
        print("error: could not connect to the herdr server", file=sys.stderr)
        return 1
    if arguments[:2] == ["pane", "list"]:
        return _ok("pane:list", {"panes": panes})
    if arguments[:2] == ["agent", "focus"]:
        found = [pane for pane in panes if pane["pane_id"] == arguments[2] and pane.get("agent")]
        if not found:
            return _error("agent:focus", "agent_not_found", f"agent target {arguments[2]} not found")
        return _ok("agent:focus", {"type": "agent_info", "agent": found[0]})
    if arguments[:2] == ["workspace", "focus"]:
        if not any(pane["workspace_id"] == arguments[2] for pane in panes):
            return _error("workspace:focus", "workspace_not_found", f"workspace {arguments[2]} not found")
        return _ok("workspace:focus", {"type": "workspace_info", "workspace": {"workspace_id": arguments[2]}})
    if arguments[:2] == ["workspace", "create"]:
        workspace = f"w{len({pane['workspace_id'] for pane in panes}) + 1}"
        folder = _option(arguments, "--cwd")
        pane = {
            "pane_id": f"{workspace}:p1",
            "workspace_id": workspace,
            "cwd": folder,
            "foreground_cwd": folder,
            "agent": None,
        }
        panes.append(pane)
        info = {"workspace_id": workspace, "label": _option(arguments, "--label")}
        return _ok("workspace:create", {"type": "workspace_created", "workspace": info, "tab": {}, "root_pane": pane})
    if arguments[:2] == ["workspace", "close"]:
        state["panes"] = [pane for pane in panes if pane["workspace_id"] != arguments[2]]
        return _ok("workspace:close", {"type": "ok"})
    if arguments[:2] == ["agent", "start"]:
        target = _option(arguments, "--pane")
        found = [pane for pane in panes if pane["pane_id"] == target]
        if not found:
            return _error("agent:start", "pane_not_found", f"pane {target} not found")
        name = arguments[2]
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            return _error("agent:start", "invalid_agent_name", "agent name must start with a lowercase letter")
        if any(pane.get("name") == name for pane in panes):
            return _error("agent:start", "agent_name_taken", f"agent name {name} is taken")
        if state.get("start") == "agent_not_ready":
            # As herdr 0.9.3: the pane names Claude, blocked at the question, and the start fails.
            found[0].update({"agent": _option(arguments, "--kind"), "agent_status": "blocked", "name": name})
            message = f"agent {name} is blocked during startup and is not ready for prompts"
            return _error("agent:start", "agent_not_ready", message)
        if state.get("start") == "busy":
            return _error("agent:start", "agent_pane_busy", "pane is busy")
        if state.get("start") == "failed":
            return _error("agent:start", "pane_not_at_prompt", "pane is not at an interactive shell prompt")
        found[0]["agent"] = _option(arguments, "--kind")
        found[0]["name"] = name
        return _ok("agent:start", {"type": "agent_started", "agent": found[0], "argv": ["claude"]})
    print(f"unknown command {arguments}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
