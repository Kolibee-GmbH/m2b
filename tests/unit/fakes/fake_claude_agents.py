"""A stand-in for ``claude agents --json`` that prints the sessions a JSON state file lists.

The state is ``{"agents": [...], "fails": false}``: each agent as ``claude agents --json`` prints
it (``sessionId``, ``kind``, ``status``, ``cwd``); with ``fails`` it exits 1 as a CLI that cannot
reach its sessions does. Every call is appended to ``calls`` in the state.

Usage: python3 fake_claude_agents.py <state file> agents --json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(state_path: Path, arguments: list[str]) -> int:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.setdefault("calls", []).append(arguments)
    state_path.write_text(json.dumps(state), encoding="utf-8")
    if arguments != ["agents", "--json"]:
        print(f"error: unknown arguments {arguments}", file=sys.stderr)
        return 2
    if state.get("fails"):
        print("Error: could not reach the sessions", file=sys.stderr)
        return 1
    print(json.dumps(state.get("agents", [])))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
