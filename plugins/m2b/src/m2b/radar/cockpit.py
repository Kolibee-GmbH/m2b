"""The last answer of ``m2b radar --json --day``, kept in the machine's state folder for the Cockpit.

The tab draws its first lines from it the moment it is turned to, with when it was read, and replaces
them when its own read comes: the read waits on ``gh``, the task list and the calendar, and takes
seconds. The file holds who and what as the store does, so it is the owner's alone (0600) and lies on
this machine, never in the store. The core writes it, the mod only reads it.
"""

from __future__ import annotations

import datetime
import json
import os
from collections.abc import Mapping
from pathlib import Path

from m2b.atomic_file import replace_atomically
from m2b.paths import MachinePaths

COCKPIT_FILE = "radar-day.json"


def cockpit_file(machine: MachinePaths) -> Path:
    return machine.state_dir / COCKPIT_FILE


def keep(machine: MachinePaths, answer: Mapping[str, object], at: datetime.datetime) -> None:
    """Keeps the whole answer with when it was read. A state folder that takes no file costs the
    answer nothing: the tab then waits for its own read."""
    path = cockpit_file(machine)
    try:
        machine.state_dir.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            # Created empty for the owner alone first: the atomic write keeps the mode it finds.
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600))
        data = json.dumps({"written": at.isoformat(timespec="seconds"), "answer": answer}, ensure_ascii=False)
        replace_atomically(path, (data + "\n").encode("utf-8"), machine.temp_dir)
    except OSError:
        pass
