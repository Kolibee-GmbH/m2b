"""How the Cockpit is used on this machine, counted for the owner's own verdict, never sent anywhere.

One file an event in ``cockpit-events/`` in m2b's state folder: the tab opened (``m2b radar --json --day
--opened``, which the tab asks once an opening) and each jump to the Cockpit (``m2b cockpit go``, with
how it went and whether the tab, ``/cockpit`` or a terminal asked). The core writes them, as part of
the commands the tab and ``/cockpit`` run anyway, so the mod writes no file and starts no process of
its own for a count. A sweep's runs leave their events in ``radar-sweep-events/`` already.

``m2b status`` reads both folders for the last 14 days, a day as the owner's clock has it. An event
file that cannot be read is counted as such, never as nothing; a folder that takes no file costs the
command that writes nothing.
"""

from __future__ import annotations

import datetime
import json
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from m2b.atomic_file import replace_atomically
from m2b.paths import MachinePaths
from m2b.radar import sweep_chain

EVENTS_FOLDER = "cockpit-events"
OPENED = "opened"
GO = "go"
DAYS = 14
# What the jump says where something stood in the way of it: the owner had to act.
IN_THE_WAY = frozenset({"trust", "busy", "failed"})
BY_COMMAND = "command"


def events_folder(machine: MachinePaths) -> Path:
    return machine.state_dir / EVENTS_FOLDER


def write_event(machine: MachinePaths, kind: str, at: datetime.datetime, **fields: str) -> None:
    """Writes one event; a state folder that takes no file costs the command nothing."""
    payload = {"at": at.astimezone().isoformat(timespec="seconds"), "kind": kind, **fields}
    stamp = at.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = events_folder(machine)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        data = (json.dumps(payload) + "\n").encode("utf-8")
        # A part of chance in the name: two presses in one moment are two events, not one written over.
        replace_atomically(folder / f"{stamp}-{kind}-{secrets.token_hex(4)}.json", data, machine.temp_dir)
    except OSError:
        pass


@dataclass
class Day:
    day: datetime.date
    opened: int = 0
    jumps: int = 0
    by_command: int = 0
    in_the_way: int = 0
    sweep_runs: int = 0
    sweep_seconds: float = 0.0
    sweep_failed: int = 0
    entries: int = 0

    def as_json(self) -> dict[str, Any]:
        return {
            "day": self.day.isoformat(),
            "opened": self.opened,
            "jumps": self.jumps,
            "by_command": self.by_command,
            "in_the_way": self.in_the_way,
            "sweep_runs": self.sweep_runs,
            "sweep_seconds": round(self.sweep_seconds, 1),
            "sweep_failed": self.sweep_failed,
            "entries": self.entries,
        }


def last_days(machine: MachinePaths, now: datetime.datetime) -> dict[str, Any]:
    """The last ``DAYS`` days up to ``now``'s, newest first, each day with something counted; and how
    many event files could not be read. ``entries`` is how many more entries were open after the
    day's sweep runs than before them, counted where a run knew both."""
    first = now.date() - datetime.timedelta(days=DAYS - 1)
    days: dict[datetime.date, Day] = {}
    unreadable = 0

    def day_of(event: dict[str, Any]) -> Day | None:
        at = datetime.datetime.fromisoformat(str(event["at"]))
        local = at.astimezone(now.tzinfo).date() if at.utcoffset() is not None else at.date()
        if not first <= local <= now.date():
            return None
        return days.setdefault(local, Day(local))

    # The file names begin with the moment in UTC: older files are not read, a day earlier for the offset.
    since = (first - datetime.timedelta(days=1)).strftime("%Y%m%d")
    for event in _read(events_folder(machine), since):
        if event is None:
            unreadable += 1
            continue
        try:
            day = day_of(event)
        except (KeyError, ValueError, TypeError):
            unreadable += 1
            continue
        if day is None:
            continue
        if event.get("kind") == OPENED:
            day.opened += 1
        elif event.get("kind") == GO:
            day.jumps += 1
            day.by_command += event.get("via") == BY_COMMAND
            day.in_the_way += event.get("state") in IN_THE_WAY
    for run in _read(sweep_chain.events_folder(machine), since):
        if run is None:
            unreadable += 1
            continue
        try:
            day = day_of(run)
            seconds = float(run.get("seconds") or 0.0)
        except (KeyError, ValueError, TypeError):
            unreadable += 1
            continue
        if day is None:
            continue
        day.sweep_runs += 1
        day.sweep_seconds += seconds
        day.sweep_failed += run.get("outcome") != "ok"
        before, after = run.get("open_entries_before"), run.get("open_entries_after")
        if isinstance(before, int) and isinstance(after, int):
            day.entries += after - before
    each = [days[day].as_json() for day in sorted(days, reverse=True)]
    return {"days": DAYS, "each": each, "unreadable": unreadable}


def _read(folder: Path, since: str) -> list[dict[str, Any] | None]:
    """Each event file of the folder whose name begins on or after the day ``since`` (``YYYYMMDD``,
    UTC), as its object; None for one that cannot be read as one. The files stay: a count reads only
    what it shows, however many there are."""
    try:
        paths = sorted(path for path in folder.iterdir() if path.suffix == ".json" and path.name[:8] >= since)
    except OSError:
        return []
    events: list[dict[str, Any] | None] = []
    for path in paths:
        try:
            event = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            events.append(None)
            continue
        events.append(event if isinstance(event, dict) else None)
    return events


def text_lines(counts: dict[str, Any]) -> list[str]:
    """The lines of ``m2b status``: none while nothing was counted; a day as ``2026-12-08: tab opened
    3 times, 2 jumps (1 by /cockpit, 1 stood in the way), 2 sweep runs in 62 s (1 failed, open entries
    +2)``, each part left out where it is 0."""
    head = f"cockpit, last {counts['days']} days:"
    lines = [f"  {_day_line(each)}" for each in counts["each"]]
    unreadable = counts["unreadable"]
    if unreadable:
        said = f"{unreadable} event {'file' if unreadable == 1 else 'files'} could not be read"
        return [f"{head} {said}", *lines]
    return [head, *lines] if lines else []


def _day_line(each: dict[str, Any]) -> str:
    parts = []
    if each["opened"]:
        parts.append(f"tab opened {_times(each['opened'])}")
    if each["jumps"]:
        how = [f"{each['by_command']} by /cockpit"] if each["by_command"] else []
        how += [f"{each['in_the_way']} stood in the way"] if each["in_the_way"] else []
        jumps = f"{each['jumps']} {'jump' if each['jumps'] == 1 else 'jumps'}"
        parts.append(jumps + (f" ({', '.join(how)})" if how else ""))
    if each["sweep_runs"]:
        how = [f"{each['sweep_failed']} failed"] if each["sweep_failed"] else []
        how += [f"open entries {each['entries']:+d}"] if each["entries"] else []
        noun = "run" if each["sweep_runs"] == 1 else "runs"
        runs = f"{each['sweep_runs']} sweep {noun} in {round(each['sweep_seconds'])} s"
        parts.append(runs + (f" ({', '.join(how)})" if how else ""))
    return f"{each['day']}: {', '.join(parts)}"


def _times(number: int) -> str:
    return "1 time" if number == 1 else f"{number} times"
