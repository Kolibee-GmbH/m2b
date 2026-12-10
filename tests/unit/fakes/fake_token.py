"""A stand-in for the command that prints an access token, such as a keychain's.

The state is ``{"token": "...", "exit": 0, "sleep": 0, "prints": null}``. It prints ``token``, or
``prints`` as it stands where that is set; ``sleep`` seconds pass first, as with a command that
waits for a password nobody types. A failing one writes the token to standard error, as a careless
script might, so a test can hold that it reaches nobody. Every call is counted in ``calls``.

Usage: python3 fake_token.py <state file>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path


def main(state_path: Path) -> int:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["calls"] = int(state.get("calls", 0)) + 1
    state_path.write_text(json.dumps(state), encoding="utf-8")
    time.sleep(float(state.get("sleep", 0)))
    exit_code = int(state.get("exit", 0))
    if exit_code:
        print(f"could not unlock the keychain for {state['token']}", file=sys.stderr)
        return exit_code
    printed = state.get("prints")
    sys.stdout.write(printed if isinstance(printed, str) else f"{state['token']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
