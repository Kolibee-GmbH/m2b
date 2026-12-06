"""A promise with a day and its one task.

A promise the owner made with a day gets exactly one task, linked in the entry alone (``task:
<id>``). The task keeps its own marker: one the radar makes carries ``m2b:radar <entry id>``, one a
capture made keeps ``m2b:capture``, so ingest still finds a follow-up task as before. Before an entry
makes its task it looks for one it may already have: an open task marked with its id (an add whose
answer was lost, or a link that could not be written, made one), then an open task whose capture
holds the entry's words and that no other entry names (a note with a follow-up and the radar tool
for the same promise give one task).

Closing the entry completes its task, and reopening it reopens the task; a close the list could not
take is completed at the next read, and a reopen it could not take unlinks the task, so the next
read gives the entry a task again instead of closing it. A task the owner ticked or
dropped closes its entry at the next read, with the outcome ``task completed`` or ``task dropped``.
A linked task that is gone from a list that lists every task (Apple Reminders gives a task a new id
when its day changes) is found again by its marker, or the link is cleared and the next read makes a
new one. A day changed on the entry goes to its task. A task list that cannot be reached leaves the
entry as it is, and the next read tries again: the radar never fails for its tasks.

Ticking a task closes its entry without evidence, as the owner's word. A session's Bash could tick
one, but only through ``m2b tasks``, which no radar skill may run without asking: the sweep's skill
allows ``m2b radar`` alone, and the todos skill ticks a task on what the owner said.
"""

from __future__ import annotations

import datetime
from pathlib import PurePosixPath

from m2b.notes.layout import CORPUS, INBOX
from m2b.radar.entries import OPEN, PROMISE, Entry, Radar, RadarError, normalized
from m2b.store.base import Store, StoreError
from m2b.tasks import markers
from m2b.tasks.base import Tasks, TasksError, UnknownTaskError

TASK_COMPLETED = "task completed"
TASK_DROPPED = "task dropped"
_FAILED = (TasksError, StoreError, RadarError, ValueError)


def needs_task(entry: Entry) -> bool:
    return entry.kind == PROMISE and entry.state == OPEN and entry.due is not None and entry.task is None


def link(store: Store, tasks: Tasks, entry: Entry) -> str | None:
    """Gives an open promise with a day its task, linked in the entry: one it already has, an open
    task whose capture holds its words, or a new one. None where the entry needs none, or the task
    list or the store cannot be reached; the next read tries again."""
    if not needs_task(entry):
        return None
    try:
        task_id = (
            _own_task(tasks, entry)
            or _capture_task(store, tasks, entry)
            or tasks.add(entry.text, notes=markers.marker_line(markers.RADAR, entry.id), due=entry.due)
        )
        Radar(store).link_task(entry.id, task_id)
    except _FAILED:
        return None
    return task_id


def settle(store: Store, tasks: Tasks) -> None:
    """Holds the open entries against their tasks: a task ticked or dropped closes its entry, a task
    gone is found again or unlinked, and a promise with a day and no task gets one. Nothing changes
    where the task list cannot be read."""
    radar = Radar(store)
    entries = [entry for entry in radar.entries(include_closed=True) if entry.task or needs_task(entry)]
    if not entries:
        return
    try:
        by_id = {task.id: task for task in tasks.items(include_completed=True)}
        lists_every_task = tasks.lists_every_task()
    except TasksError:
        return
    for entry in entries:
        try:
            if entry.task is None:
                link(store, tasks, entry)
                continue
            task = by_id.get(entry.task)
            if entry.state != OPEN:
                # A close the task list could not take when it happened.
                if task is not None and not task.completed:
                    tasks.complete(task.id)
                continue
            if task is None:
                if lists_every_task:
                    found = _own_task(tasks, entry)
                    radar.link_task(entry.id, found)
                    if found is None:
                        link(store, tasks, radar.get(entry.id))
                continue
            if task.completed:
                radar.close(entry.id, TASK_DROPPED if task.dropped else TASK_COMPLETED)
        except _FAILED:
            continue


def complete(tasks: Tasks, entry: Entry) -> None:
    """Completes the task of an entry that closed; a task already done or gone stays as it is."""
    if entry.task is None:
        return
    try:
        tasks.complete(entry.task)
    except _FAILED:
        return


def reopen(store: Store, tasks: Tasks, entry: Entry) -> None:
    """Reopens the task of an entry that was reopened, so the next read does not close it again;
    where the list does not take it, the task is unlinked and the next read gives the entry one."""
    if entry.task is None:
        return
    try:
        tasks.uncomplete(entry.task)
    except UnknownTaskError:
        return
    except _FAILED:
        try:
            Radar(store).link_task(entry.id, None)
        except _FAILED:
            return


def redate(store: Store, tasks: Tasks, entry: Entry, due: datetime.date | None) -> None:
    """Gives the task of an entry whose day changed the new day; a promise that has no day any more
    has no task, so its task is unlinked, and removed where the radar made it, never ticked, which
    would close the entry."""
    try:
        if entry.task is None:
            link(store, tasks, entry)
            return
        if due is None:
            # Only a task the radar made goes; a capture's task is the owner's own reminder.
            own = _own_task(tasks, entry)
            Radar(store).link_task(entry.id, None)
            if own == entry.task:
                tasks.delete(entry.task)
            return
        Radar(store).link_task(entry.id, tasks.set_due(entry.task, due))
    except _FAILED:
        return


def _own_task(tasks: Tasks, entry: Entry) -> str | None:
    """The open task the radar made for this entry, found by its marker."""
    for task in tasks.items(marker=markers.RADAR, include_completed=False):
        if markers.marker_of(task.notes) == (markers.RADAR, (entry.id,)):
            return task.id
    return None


def _capture_task(store: Store, tasks: Tasks, entry: Entry) -> str | None:
    """The open task whose capture holds the entry's words and that no other entry names."""
    words = [normalized(quote) for quote in entry.quotes if quote.strip()]
    if not words:
        return None
    taken = {other.task for other in Radar(store).entries(include_closed=True) if other.task}
    archived: dict[str, str] | None = None
    for task in tasks.items(marker=markers.CAPTURE, include_completed=False):
        found = markers.marker_of(task.notes)
        if task.id in taken or found is None or not found[1]:
            continue
        name = found[1][0]
        path = f"{INBOX}/{name}"
        try:
            if not store.exists(path):
                if archived is None:
                    archived = {PurePosixPath(each).name: each for each in store.scan(CORPUS).files}
                path = archived.get(name, "")
            text = store.read_text(path) if path else None
        except (StoreError, UnicodeDecodeError):
            continue
        if text is not None and any(quote in normalized(text) for quote in words):
            return task.id
    return None
