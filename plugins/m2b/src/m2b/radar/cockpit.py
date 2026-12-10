"""The last answer of ``m2b radar --json --day``, kept in the machine's state folder for the Cockpit.

The tab draws its first lines from it the moment it is turned to, with when it was read, and replaces
them when its own read comes: the read waits on ``gh``, on a Bitbucket Data Center where one is named,
on the task list and on the calendar, and takes seconds. The file holds who and what as the store
does, so it is the owner's alone (0600) and lies on this machine, never in the store. The core writes
it, the mod only reads it.
"""

from __future__ import annotations

import copy
import datetime
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from m2b.atomic_file import replace_atomically
from m2b.paths import MachinePaths
from m2b.radar import bitbucket, pulls
from m2b.radar.view import SESSIONS_NOT_CHECKED

COCKPIT_FILE = "radar-day.json"
NO_CALENDAR = "no calendar is set up"
PULL_REQUESTS = "pull_requests"
# The reads that fail for a moment (no network, a lock, a timeout), by the source `not_read` names and
# the reasons it gives, with the key each topic holds them under. A gh that is missing or logged out, a
# token the server refuses, a part turned off, says how things are, not that they could not be read
# now: those keep nothing.
PASSING_FAILURES: Mapping[str, tuple[tuple[str, ...], str]] = {
    pulls.GITHUB: ((pulls.FAILED,), PULL_REQUESTS),
    bitbucket.BITBUCKET: (bitbucket.PASSING, PULL_REQUESTS),
    "sessions": ((SESSIONS_NOT_CHECKED,), "sessions"),
}
DAY_PARTS = (("tasks", "tasks_not_read"), ("events", "events_not_read"))
EMPTY_TOPIC: Mapping[str, Any] = {
    "promise": [],
    "ask": [],
    "wait": [],
    "sessions": [],
    PULL_REQUESTS: {"review_requested": [], "authored": []},
}
Kept = tuple[Mapping[str, Any], datetime.datetime]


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


def read_kept(machine: MachinePaths) -> Kept | None:
    """The answer kept last and when it was read, or None where there is none or it cannot be read."""
    try:
        data = json.loads(cockpit_file(machine).read_text(encoding="utf-8"))
        answer, written = data["answer"], datetime.datetime.fromisoformat(data["written"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(answer, dict) or written.utcoffset() is None:
        return None
    return answer, written


def read_at(at: datetime.datetime, now: datetime.datetime) -> str:
    """When a part was read, in the local zone: the time alone on the day of ``now``, else with its date."""
    local = at.astimezone(now.tzinfo)
    return local.strftime("%H:%M") if local.date() == now.date() else local.strftime("%Y-%m-%d %H:%M")


def with_last_good(answer: Mapping[str, Any], kept: Kept | None, now: datetime.datetime) -> dict[str, Any]:
    """The answer with each part that failed to read now taken from the answer kept last, where that one
    had it: pull requests and waiting sessions under their topics, and the day's tasks and events where it
    was read for the same day. The reason the part was not read stays, with when the part shown was read;
    ``kept`` names each such part with that time, so a part carried over twice keeps its first time. A
    failed read thus never replaces one that was read, and "could not look" is still said."""
    merged = copy.deepcopy(dict(answer))
    carried: dict[str, str] = {}
    if kept is not None:
        before, written = kept
        found = before.get("kept")
        earlier: Mapping[str, Any] = found if isinstance(found, dict) else {}
        missing_before = {item.get("source") for item in before.get("not_read") or [] if isinstance(item, dict)}

        def first_read(part: str) -> str | None:
            if part in earlier:
                return str(earlier[part])
            return written.isoformat(timespec="seconds") if part not in missing_before else None

        for item in merged.get("not_read") or []:
            failure = PASSING_FAILURES.get(item.get("source"))
            at = first_read(item["source"]) if failure is not None and item.get("reason") in failure[0] else None
            if failure is None or at is None:
                continue
            _carry_topics(merged, before, failure[1], item["source"])
            item["reason"] = f"{item['reason']}; shown as read at {read_at(datetime.datetime.fromisoformat(at), now)}"
            carried[item["source"]] = at
        day, day_before = merged.get("day"), before.get("day")
        if isinstance(day, dict) and isinstance(day_before, dict) and day.get("date") == day_before.get("date"):
            for part, reason in DAY_PARTS:
                at = first_read(part) if part in earlier or day_before.get(reason) is None else None
                if day.get(reason) in (None, NO_CALENDAR) or at is None:
                    continue
                day[part] = day_before.get(part, [])
                day[reason] = f"{day[reason]}; shown as read at {read_at(datetime.datetime.fromisoformat(at), now)}"
                carried[part] = at
    merged["kept"] = carried
    return merged


def _carry_topics(merged: dict[str, Any], before: Mapping[str, Any], key: str, source: str) -> None:
    """Puts each topic's ``key`` of ``before`` into the same topic of ``merged``, adding a topic it lacks.
    Of the pull requests it carries those of ``source`` alone, beside the ones another source gave now:
    a server out of reach must not put the last read of GitHub in place of this one."""
    topics = merged.setdefault("topics", [])
    by_name = {topic.get("topic"): topic for topic in topics}
    for old in before.get("topics") or []:
        if not isinstance(old, dict):
            continue
        carried = _pulls_of(old.get(key), source) if key == PULL_REQUESTS else old.get(key)
        if not carried:
            continue
        topic = by_name.get(old.get("topic"))
        if topic is None:
            topic = {"topic": old.get("topic"), **copy.deepcopy(dict(EMPTY_TOPIC))}
            topics.append(topic)
            by_name[topic["topic"]] = topic
        if key != PULL_REQUESTS:
            topic[key] = copy.deepcopy(carried)
            continue
        now = topic.setdefault(key, {})
        for name, listed in carried.items():
            now[name] = [*now.get(name, []), *copy.deepcopy(listed)]


def _pulls_of(pull_requests: object, source: str) -> dict[str, list[Any]]:
    """A topic's pull requests that came from ``source``, by their list; none where it has none of that
    source. One kept before a pull request named its source came from GitHub."""
    if not isinstance(pull_requests, dict):
        return {}
    found = {
        name: [pull for pull in listed if isinstance(pull, dict) and pull.get("source", pulls.GITHUB) == source]
        for name, listed in pull_requests.items()
        if isinstance(listed, list)
    }
    return found if any(found.values()) else {}
