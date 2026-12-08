"""The sessions that wait on the owner, from the files the band writes into this machine's state.

The band, a mod in each session, writes ``sessions/<session id>.json`` under the machine's state
folder at each change of what the session does and at the end of each of its turns: its folder,
its status (``busy``, ``waiting``, ``idle``), what it waits on, since when, the last 300
characters of its last answer, and in herdr the pane it runs in (``HERDR_PANE_ID``), which the
Cockpit's ``go`` focuses. A session waits on the owner while it is ``waiting`` (a permission
prompt, a question in a dialog) and while it is ``idle`` after an answer that ends in a question.

A session that ended leaves its file: Claude Code's own list, ``claude agents --json``, says which
still run, and a file of one it does not list is removed at once, so a crashed session does not
wait for days. Where that list cannot be had, every file is shown as it is, and that is said.

A run of a sweep is a session too, headless and unattended, and its last answer may end in a
question: a session that worked in m2b's folder for sweeps is never listed.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from m2b.radar.sweep_run import SWEEP_FOLDER

FOLDER = "sessions"
# A session's id as the band names its file: letters, digits, `.`, `_` and `-`, not first a dot, so
# nothing that leads elsewhere.
SESSION_ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")
# A herdr pane as `HERDR_PANE_ID` names it (`w2:p1`); anything else, a value that begins with `-`
# among it, never reaches herdr's command line.
PANE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_-]*")
AGENTS_TIMEOUT_SECONDS = 15
WAITING, IDLE = "waiting", "idle"


@dataclass(frozen=True)
class SessionRecord:
    session: str
    folder: str | None
    status: str
    waiting_for: str | None
    since: datetime.datetime
    answer: str
    ends_in_question: bool
    pane: str | None = None

    @property
    def waits_on_owner(self) -> bool:
        return self.status == WAITING or (self.status == IDLE and self.ends_in_question)


@dataclass(frozen=True)
class WaitingSessions:
    sessions: list[SessionRecord]
    # False where Claude Code could not say which sessions still run: the files are shown as they are.
    checked: bool
    unreadable: list[str]


def waiting_sessions(state_dir: Path, claude: Sequence[str]) -> WaitingSessions:
    """The sessions that wait on the owner, the files of ended sessions removed on the way."""
    folder = state_dir / FOLDER
    records, unreadable = _read(folder)
    if not records and not unreadable:
        return WaitingSessions([], True, [])
    # A run's file is removed with the others once the run ended, and never shown.
    shown = [record for record in records if record.waits_on_owner and not _is_a_sweep_run(record, state_dir)]
    running = _running(claude)
    if running is None:
        return WaitingSessions(shown, False, list(unreadable.values()))
    # A file the band left half written for a session that ended since is removed with the others.
    for session in [record.session for record in records] + list(unreadable):
        if session not in running:
            (folder / f"{session}.json").unlink(missing_ok=True)
    kept = [record for record in shown if record.session in running]
    return WaitingSessions(kept, True, [problem for session, problem in unreadable.items() if session in running])


def _is_a_sweep_run(record: SessionRecord, state_dir: Path) -> bool:
    own = state_dir / SWEEP_FOLDER
    return record.folder is not None and os.path.realpath(record.folder) == os.path.realpath(own)


def read_session(state_dir: Path, session: str) -> SessionRecord | None:
    """The file of one session by its id, or None where there is none or it cannot be read."""
    if not SESSION_ID.fullmatch(session):
        return None
    try:
        return _record(state_dir / FOLDER / f"{session}.json")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _read(folder: Path) -> tuple[list[SessionRecord], dict[str, str]]:
    """The files that can be read, and the others by their session's id, with why not."""
    records: list[SessionRecord] = []
    unreadable: dict[str, str] = {}
    if not folder.is_dir():
        return records, unreadable
    for path in sorted(folder.glob("*.json")):
        try:
            records.append(_record(path))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError) as error:
            unreadable[path.stem] = f"{path}: {error}"
    return records, unreadable


def _record(path: Path) -> SessionRecord:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("session") != path.stem:
        raise ValueError("not a session's file: its session is not its name")
    # The band writes JavaScript's `toISOString`, with milliseconds and a `Z`.
    since = datetime.datetime.fromisoformat(str(data["since"]).replace("Z", "+00:00"))
    if since.utcoffset() is None:
        raise ValueError("since carries no offset")
    folder = data.get("folder")
    waiting_for = data.get("waitingFor")
    pane = data.get("pane")
    return SessionRecord(
        session=path.stem,
        folder=folder if isinstance(folder, str) and folder else None,
        status=str(data["status"]),
        waiting_for=waiting_for if isinstance(waiting_for, str) and waiting_for else None,
        since=since,
        answer=str(data.get("answer") or ""),
        ends_in_question=data.get("endsInQuestion") is True,
        pane=pane.strip() if isinstance(pane, str) and PANE_ID.fullmatch(pane.strip()) else None,
    )


def _running(claude: Sequence[str]) -> set[str] | None:
    """The ids of the sessions Claude Code lists as running, or None where it cannot say."""
    try:
        result = subprocess.run(
            [*claude, "agents", "--json"], capture_output=True, text=True, timeout=AGENTS_TIMEOUT_SECONDS
        )
        listed = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    if not isinstance(listed, list):
        return None
    return {str(agent["sessionId"]) for agent in listed if isinstance(agent, dict) and agent.get("sessionId")}
