"""``m2b cockpit go``: to the session in the owner's Cockpit folder (``cockpit.folder``), through herdr.

The Cockpit is the Claude Code session whose pane runs in that folder: herdr's ``pane list`` names
each pane's folder and its agent, so the jump finds it by the folder, whatever the pane or the
session is called, and focuses it (``herdr agent focus``). Where none runs, it makes one workspace
in the folder (``herdr workspace create``), starts Claude in its first pane (``herdr agent start``)
and focuses it. Two presses at once make one: the making runs under a lock of the machine
(``cockpit-go.lock`` in the state folder), and the second finds the lock held and makes nothing.

In a folder Claude Code has not been told to trust, Claude asks first, and only the person may
answer; herdr then says ``agent_not_ready``. The jump focuses the new workspace, so the question
is in front of the owner, says why, and keeps its pane (``cockpit-pane.json`` in the state folder).
herdr 0.9.3 names Claude in that pane, ``blocked``, while the question stands: a second press goes
there and says Claude waits for an answer, as for any question Claude asks (``blocked`` tells the
trust question from a permission prompt by nothing). Where Claude ended at the question, the pane is
listed without it, and a press starts Claude in that pane again rather than making another workspace.
A start that fails for any other reason closes the workspace it made, so no press leaves an empty
one behind.

Only a session inside herdr jumps (``HERDR_PANE_ID``): from anywhere else herdr could make a
workspace, but nothing would take the owner there. Outside herdr the answer names the folder and
says that the jump needs herdr. herdr's commands answer JSON, an error as ``{"error": {"code",
"message"}}``, which herdr 0.9.3 prints on standard error with exit 1; it is read from either.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from m2b.curate.machine_state import RunLock
from m2b.paths import MachinePaths
from m2b.radar import sessions

NOT_SET, NO_HERDR, FOCUSED, STARTED, TRUST, BUSY, FAILED, NO_PANE = (
    "not_set",
    "no_herdr",
    "focused",
    "started",
    "trust",
    "busy",
    "failed",
    "no_pane",
)
# The workspace's label in herdr: what the owner sees in its sidebar.
LABEL = "Cockpit"
# The agent's name: herdr takes a lowercase letter, then lowercase letters, digits, - and _, at most 32,
# unique among its agents, so the workspace's id is part of it.
AGENT_PREFIX = "cockpit-"
LOCK_FILE = "cockpit-go.lock"
KEPT_FILE = "cockpit-pane.json"
# Set by herdr in every pane it runs; a session without it is not in herdr.
HERDR_PANE_VARIABLE = "HERDR_PANE_ID"
CLAUDE = "claude"
# One herdr call at most: Claude in a trusted folder is ready after about 4 seconds. herdr's own wait
# for a start is shorter, so its coded answer comes before this call gives up on it.
CALL_SECONDS = 30
START_MS = 20_000
NOT_READY = "agent_not_ready"
# herdr's ``agent_status`` of a pane whose agent waits for an answer: the trust question or a prompt.
BLOCKED = "blocked"
# What herdr answers a start in a pane whose program still runs, as Claude does at the trust question.
STILL_ASKING = frozenset({NOT_READY, "agent_pane_busy", "agent_launch_pending"})


class HerdrError(Exception):
    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Went:
    """How a jump ended: its state, one sentence for the owner, the folder, and the pane it focused."""

    state: str
    message: str
    folder: str | None = None
    pane: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {"state": self.state, "message": self.message, "folder": self.folder, "pane": self.pane}


def go_lock(machine: MachinePaths) -> RunLock:
    return RunLock(machine, machine.state_dir / LOCK_FILE)


def go(folder: Path | None, herdr: str, environ: Mapping[str, str], machine: MachinePaths) -> Went:
    """Takes the owner to the Cockpit, starting it where none runs; never two."""
    if folder is None:
        return Went(NOT_SET, "No Cockpit folder is set: m2b config set cockpit.folder <folder>")
    named = str(folder)
    if not environ.get(HERDR_PANE_VARIABLE):
        return Went(NO_HERDR, f"The jump to {named} needs herdr: this session does not run in it.", named)
    if not folder.is_dir():
        return Went(FAILED, f"The Cockpit folder {named} does not exist.", named)
    try:
        found = _claude_pane(_panes(herdr, environ), folder)
        if found is not None:
            return _went_to(herdr, found, environ, machine, named)
        lock = go_lock(machine)
        try:
            if not lock.acquire():
                return Went(BUSY, "Another press is starting the Cockpit.", named)
        except OSError as error:
            return Went(FAILED, f"could not take the lock {LOCK_FILE}: {error.strerror or error}", named)
        try:
            # Again under the lock: a press that held it a moment ago may have made it.
            panes = _panes(herdr, environ)
            found = _claude_pane(panes, folder)
            if found is not None:
                return _went_to(herdr, found, environ, machine, named)
            waiting = _kept(machine, panes, folder)
            if waiting is not None:
                again = _started_again(herdr, waiting, environ, machine, named)
                if again is not None:
                    return again
            return _started(herdr, folder, environ, machine, named)
        finally:
            lock.release()
    except HerdrError as error:
        return Went(FAILED, f"herdr: {error}", named)


def go_to_session(state_dir: Path, session: str, herdr: str, environ: Mapping[str, str]) -> Went:
    """Takes the owner to the herdr pane of a session m2b has a file of, by the pane the band wrote
    into it: two sessions in one folder are two panes, which the folder cannot tell apart. The pane is
    only a hint: a file can outlive its session and herdr gives a pane's id again, so the jump goes
    only where herdr still lists the pane and, where herdr names the Claude session in it
    (``agent_session``, herdr 0.9.3), names this one. Nothing is started or made."""
    if not environ.get(HERDR_PANE_VARIABLE):
        return Went(NO_HERDR, "The jump to a session needs herdr: this session does not run in it.")
    record = sessions.read_session(state_dir, session)
    if record is None:
        return Went(FAILED, "That session no longer waits: m2b has no file of it.")
    named = record.folder
    if record.pane is None:
        return Went(NO_PANE, "That session does not run in herdr, so there is no pane to go to.", named)
    try:
        listed = next((pane for pane in _panes(herdr, environ) if pane.get("pane_id") == record.pane), None)
        if listed is None or _session_in(listed) not in (None, session):
            return Went(FAILED, f"That session no longer runs in herdr's pane {record.pane}.", named, record.pane)
        _call(herdr, ["agent", "focus", record.pane], environ)
    except HerdrError as error:
        return Went(FAILED, f"herdr: {error}", named, record.pane)
    return Went(FOCUSED, "Went to the session.", named, record.pane)


def _session_in(pane: Mapping[str, Any]) -> str | None:
    """The Claude Code session herdr names in a pane, or None where it names none."""
    named = pane.get("agent_session")
    value = named.get("value") if isinstance(named, dict) else None
    return value if isinstance(value, str) and value else None


def _waits(named: str) -> str:
    return f"Claude Code asks whether to trust {named}: answer it in the workspace {LABEL}."


def _went_to(
    herdr: str, pane: Mapping[str, Any], environ: Mapping[str, str], machine: MachinePaths, named: str
) -> Went:
    """Goes to the pane where Claude runs in the folder. Where herdr says it is ``blocked``, Claude waits
    for an answer there, the trust question or a prompt, and the answer says so; the pane a jump kept
    at the question stays kept until Claude runs there unblocked, so a Claude that ends at the question
    is started in it again."""
    pane_id = str(pane["pane_id"])
    if pane.get("agent_status") == BLOCKED:
        _call(herdr, ["agent", "focus", pane_id], environ)
        return Went(FOCUSED, "Went to the Cockpit: Claude Code there waits for your answer.", named, pane_id)
    _forget(machine)
    return _focused(herdr, pane_id, environ, named)


def _focused(herdr: str, pane: str, environ: Mapping[str, str], named: str) -> Went:
    _call(herdr, ["agent", "focus", pane], environ)
    return Went(FOCUSED, "Went to the Cockpit.", named, pane)


def _started(herdr: str, folder: Path, environ: Mapping[str, str], machine: MachinePaths, named: str) -> Went:
    created = _call(herdr, ["workspace", "create", "--cwd", str(folder), "--label", LABEL], environ)
    root = created.get("root_pane")
    pane = root.get("pane_id") if isinstance(root, dict) else None
    workspace = root.get("workspace_id") if isinstance(root, dict) else None
    if not isinstance(pane, str) or not isinstance(workspace, str):
        raise HerdrError("workspace create named no pane")
    start = ["agent", "start", agent_name(workspace), "--kind", CLAUDE, "--pane", pane, "--timeout", str(START_MS)]
    try:
        _call(herdr, start, environ)
    except HerdrError as error:
        if error.code != NOT_READY:
            _close(herdr, workspace, environ)
            raise
        _keep(machine, pane, workspace, folder)
        _call(herdr, ["workspace", "focus", workspace], environ)
        return Went(TRUST, _waits(named), named, pane)
    _call(herdr, ["agent", "focus", pane], environ)
    return Went(STARTED, "Started the Cockpit and went there.", named, pane)


def _started_again(
    herdr: str, kept: tuple[str, str], environ: Mapping[str, str], machine: MachinePaths, named: str
) -> Went | None:
    """Claude started again in the pane a jump left at the trust question: the owner may have declined
    it, or quit the Claude he trusted it for. herdr refuses a pane that is not at its shell prompt, so
    one where the question still stands stays `trust`; for any other refusal the pane is forgotten and
    None says to make a new workspace."""
    pane, workspace = kept
    start = ["agent", "start", agent_name(workspace), "--kind", CLAUDE, "--pane", pane, "--timeout", str(START_MS)]
    try:
        _call(herdr, start, environ)
    except HerdrError as error:
        if error.code in STILL_ASKING:
            _call(herdr, ["workspace", "focus", workspace], environ)
            return Went(TRUST, _waits(named), named, pane)
        _forget(machine)
        return None
    _forget(machine)
    _call(herdr, ["agent", "focus", pane], environ)
    return Went(STARTED, "Started the Cockpit and went there.", named, pane)


def agent_name(workspace: str) -> str:
    """The Cockpit's agent name in the workspace with this id, as herdr takes a name."""
    return (AGENT_PREFIX + re.sub(r"[^a-z0-9_-]", "-", workspace.lower()))[:32]


def _close(herdr: str, workspace: str, environ: Mapping[str, str]) -> None:
    """Closes a workspace the jump made and could not start Claude in; a close that fails says nothing
    more than the start's own failure, which is what the owner is told."""
    with contextlib.suppress(HerdrError):
        _call(herdr, ["workspace", "close", workspace], environ)


def _panes(herdr: str, environ: Mapping[str, str]) -> list[dict[str, Any]]:
    panes = _call(herdr, ["pane", "list"], environ).get("panes")
    return [pane for pane in panes if isinstance(pane, dict)] if isinstance(panes, list) else []


def _in_folder(pane: Mapping[str, Any], folder: Path) -> bool:
    wanted = _real(str(folder))
    return any(isinstance(pane.get(key), str) and _real(pane[key]) == wanted for key in ("cwd", "foreground_cwd"))


def _claude_pane(panes: Sequence[Mapping[str, Any]], folder: Path) -> Mapping[str, Any] | None:
    """The first pane that runs Claude in the folder, by the folder of its shell or of its program."""
    for pane in panes:
        if pane.get("agent") == CLAUDE and isinstance(pane.get("pane_id"), str) and _in_folder(pane, folder):
            return pane
    return None


def _keep(machine: MachinePaths, pane: str, workspace: str, folder: Path) -> None:
    try:
        machine.state_dir.mkdir(parents=True, exist_ok=True)
        payload = {"pane": pane, "workspace": workspace, "folder": str(folder)}
        (machine.state_dir / KEPT_FILE).write_text(json.dumps(payload) + "\n", encoding="utf-8")
    except OSError:
        # Without it a second press makes a second workspace; the first still has the question.
        pass


def _forget(machine: MachinePaths) -> None:
    with contextlib.suppress(OSError):
        (machine.state_dir / KEPT_FILE).unlink()


def _kept(machine: MachinePaths, panes: Sequence[Mapping[str, Any]], folder: Path) -> tuple[str, str] | None:
    """The pane and workspace a jump made and left at the trust question, where herdr still lists that
    pane in this folder; one it no longer lists, or kept for another folder, is forgotten."""
    try:
        kept = json.loads((machine.state_dir / KEPT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(kept, dict) and kept.get("folder") == str(folder):
        for pane in panes:
            if (
                pane.get("pane_id") == kept.get("pane")
                and isinstance(pane.get("workspace_id"), str)
                and _in_folder(pane, folder)
            ):
                return str(pane["pane_id"]), str(pane["workspace_id"])
    _forget(machine)
    return None


def _real(folder: str) -> str:
    return os.path.realpath(folder)


def _call(herdr: str, arguments: Sequence[str], environ: Mapping[str, str]) -> dict[str, Any]:
    """One herdr command's ``result``; its error, or why it gave none, as a ``HerdrError``."""
    try:
        done = subprocess.run(
            [herdr, *arguments],
            capture_output=True,
            text=True,
            timeout=CALL_SECONDS,
            env=dict(environ),
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise HerdrError(f"herdr {arguments[0]} {arguments[1]} took longer than {CALL_SECONDS} s") from error
    except OSError as error:
        raise HerdrError(f"could not start {herdr}: {error.strerror or error}") from error
    answer = _json_of(done.stdout)
    # herdr 0.9.3 prints a command's error as JSON on standard error, with nothing on standard output.
    if not isinstance(answer, dict):
        answer = _json_of(done.stderr)
    if isinstance(answer, dict) and isinstance(answer.get("error"), dict):
        failure = answer["error"]
        raise HerdrError(str(failure.get("message") or failure.get("code")), str(failure.get("code") or "") or None)
    if done.returncode != 0 or not isinstance(answer, dict) or not isinstance(answer.get("result"), dict):
        said = next((line.strip() for line in (done.stderr or done.stdout).splitlines() if line.strip()), None)
        raise HerdrError(said or f"herdr {' '.join(arguments[:2])} ended with exit {done.returncode}")
    result: dict[str, Any] = answer["result"]
    return result


def _json_of(text: str | None) -> Any:
    try:
        return json.loads(text or "")
    except ValueError:
        return None
