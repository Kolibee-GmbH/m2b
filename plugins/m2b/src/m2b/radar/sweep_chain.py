"""The driver of a sweep: fenced runs one after another until every source is read to its moment.

One run reads at most 30 items a source, so a week away needs several. The driver starts them one
after another (``sweep_run``) and decides from the cursors, not from the model's answer, whether
another is needed: a source whose cursor says ``more`` items wait gets another run; one whose
cursor says ``failed``, whose ``Tools:`` line was refused, or whose tool the fence denied stops with
that reason, and the others go on. A later run neither reads a stopped source nor has its tools:
they leave the allow list, and ``m2b radar sweep`` marks the source ``refused`` with the reason it
finds in ``M2B_RADAR_SWEEP_STOPPED``, so the skill names it instead of trying it.

The chain ends

- ``done`` when no source that is still read has items left;
- ``behind`` after ``MAX_RUNS`` runs or ``CHAIN_SECONDS``, naming each source with items left and
  how far it was read; a run is not started with less than ``MIN_RUN_SECONDS`` left;
- ``failed`` when a run fails (a usage limit, no login, a fence that did not hold), when a run moved
  no source (a run that changes nothing would be repeated to the bound), or when no source can be
  read at all.

One chain at a time on a machine, held by ``radar-sweep.lock`` (``fcntl.flock``, as the curation run's
lock, but its own: a sweep and a curation run may run side by side). The progress file
``radar-sweep.json`` in m2b's state folder is written atomically at the start and after each run, for
every surface that shows how a sweep goes. Each run leaves one event file under
``radar-sweep-events/``: when, how long, how it ended, turns, cost, and the open entries before and
after.

A run's transcript holds the mails and chats it read. After a run that ended well the driver removes
it with its folder of long tool results, before the next run starts; a failed run's stays for a look
at what went wrong, and a chain starts by removing those older than seven days. With
``radar.keep_sweep_transcripts`` on, the driver removes none (``sweep_run`` says where they lie).
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from m2b import launcher
from m2b.atomic_file import replace_atomically
from m2b.curate.machine_state import RunLock
from m2b.paths import MachinePaths
from m2b.radar import sweep_run
from m2b.radar.entries import Radar
from m2b.radar.sources import Cursor, Source, Sources, SourcesError
from m2b.radar.sweep_run import SweepRun
from m2b.store.base import Store

LOCK_FILE = "radar-sweep.lock"
ERRORS_FILE = "radar-sweep.err"
PROGRESS_FILE = "radar-sweep.json"
EVENTS_FOLDER = "radar-sweep-events"
STOPPED_VARIABLE = "M2B_RADAR_SWEEP_STOPPED"
# How a chain that was killed before it said how it ended reads: its file still says running.
STOPPED_UNSAID = "the sweep stopped without saying how it ended"
MAX_RUNS = 6
CHAIN_SECONDS = 15 * 60
MIN_RUN_SECONDS = 120
# How old the last chain's start is before a session start begins the next, where radar.sweep is daily.
DAILY_AFTER = datetime.timedelta(hours=8)
RUNNING = "running"
DONE = "done"
BEHIND = "behind"
FAILED = "failed"

# A run: its command, environment, time and the descriptors to hand it (the chain's lock).
RunOne = Callable[[Sequence[str], Mapping[str, str], float, Sequence[int]], SweepRun]


class ChainRunningError(Exception):
    """A sweep is already running on this machine."""


@dataclass
class ChainEnd:
    state: str
    reason: str | None
    runs: int
    stopped: dict[str, str] = field(default_factory=dict)


def lock_path(machine: MachinePaths) -> Path:
    return machine.state_dir / LOCK_FILE


def chain_lock(machine: MachinePaths) -> RunLock:
    return RunLock(machine, lock_path(machine))


def progress_file(machine: MachinePaths) -> Path:
    return machine.state_dir / PROGRESS_FILE


def events_folder(machine: MachinePaths) -> Path:
    return machine.state_dir / EVENTS_FOLDER


@dataclass(frozen=True)
class Start:
    started: bool
    message: str


def start_detached(machine: MachinePaths, environ: Mapping[str, str]) -> Start:
    """Starts the chain in the background and returns at once; where a chain runs, it starts none
    and says where that one's progress is. Two starts at the same moment can both pass the check;
    the later chain then finds the lock held and ends at once, its reason in ``radar-sweep.err``."""
    if _lock_is_held(machine):
        return Start(False, f"a sweep is already running on this machine; {progress_file(machine)} shows how it goes")
    machine.state_dir.mkdir(parents=True, exist_ok=True)
    errors = os.open(machine.state_dir / ERRORS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        process = subprocess.Popen(
            launcher.core_command(["radar", "sweep", "--chain"]),
            cwd=machine.state_dir,
            env=dict(environ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=errors,
            start_new_session=True,
        )
    finally:
        os.close(errors)
    return Start(
        True, f"a sweep started in the background (process {process.pid}); {progress_file(machine)} shows how it goes"
    )


def is_due(machine: MachinePaths, now: datetime.datetime) -> bool:
    """Whether the last chain started more than ``DAILY_AFTER`` before ``now``, or none ever did. The
    start counts, not how it ended: a chain that failed, for a usage limit or a source signed out, is
    not tried again at every session start, and one that runs is not started twice."""
    try:
        started = json.loads(progress_file(machine).read_text(encoding="utf-8")).get("started")
        last = datetime.datetime.fromisoformat(started)
    except FileNotFoundError:
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        # A progress file that cannot be read says nothing of when the last chain started.
        return True
    if last.utcoffset() is None:
        return True
    return now - last > DAILY_AFTER


def sweep_state(machine: MachinePaths) -> dict[str, object]:
    """How the sweep on this machine stands, for every surface that shows it: whether a chain runs now,
    and how the last one ended and when, as its progress file says. ``running`` rests on the lock, not
    on the file, which a chain killed before its end leaves at ``running``: that one reads as ``failed``
    with ``STOPPED_UNSAID``. The lock is probed only where the file says ``running``, so a read beside
    a chain that is just starting does not take the lock from it. None everywhere where no chain ever
    ran or its file cannot be read."""
    state: dict[str, object] = {"running": False, "state": None, "reason": None, "started": None, "updated": None}
    try:
        found = json.loads(progress_file(machine).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return state
    if not isinstance(found, dict) or not isinstance(found.get("state"), str):
        return state
    for key in ("state", "reason", "started", "updated"):
        value = found.get(key)
        state[key] = value if isinstance(value, str) else None
    if state["state"] == RUNNING:
        if _lock_is_held(machine):
            state["running"] = True
        else:
            state["state"], state["reason"] = FAILED, STOPPED_UNSAID
    return state


def _lock_is_held(machine: MachinePaths) -> bool:
    probe = chain_lock(machine)
    if probe.acquire():
        probe.release()
        return False
    return True


def run_chain(
    store: Store,
    machine: MachinePaths,
    environ: Mapping[str, str],
    executable: str,
    run_one: RunOne,
    clock: Callable[[], float],
    now: Callable[[], datetime.datetime],
    keep_transcripts: bool = False,
) -> ChainEnd:
    """Runs the chain under its lock; a ``ChainRunningError`` where another holds it."""
    lock = chain_lock(machine)
    if not lock.acquire():
        raise ChainRunningError("a sweep is already running on this machine")
    try:
        context = _RunContext(store, machine, environ, executable, run_one, clock, now, lock.pass_fds, keep_transcripts)
        return _chain(context)
    finally:
        lock.release()


def _chain(context: _RunContext) -> ChainEnd:
    """The chain; a chain stopped by anything at all leaves its progress ``failed`` with what stopped it,
    since a progress file left at ``running`` would claim a sweep long after the lock was free."""
    machine, now = context.machine, context.now
    sources = Sources(context.store)
    listed = sources.listed() or []
    stopped = {
        source.slug: "it is turned off" if source.off else f"its Tools: line was refused: {source.refused}"
        for source in listed
        if source.refused
    }
    started_at, started = now(), context.clock()
    end = ChainEnd(RUNNING, None, 0, stopped)
    try:
        _write_progress(machine, sources, listed, end, started_at, now())
        if not context.keep_transcripts:
            sweep_run.remove_old_transcripts(machine, context.environ, started_at)
        return _runs(context, sources, listed, end, started, started_at)
    except BaseException as error:
        with contextlib.suppress(Exception):
            reason = f"the sweep was stopped: {type(error).__name__}{f': {error}' if str(error) else ''}"
            _finish(end, FAILED, reason, machine, sources, listed, started_at, now())
        raise


@dataclass(frozen=True)
class _RunContext:
    store: Store
    machine: MachinePaths
    environ: Mapping[str, str]
    executable: str
    run_one: RunOne
    clock: Callable[[], float]
    now: Callable[[], datetime.datetime]
    pass_fds: Sequence[int]
    keep_transcripts: bool


def _runs(
    context: _RunContext,
    sources: Sources,
    listed: Sequence[Source],
    end: ChainEnd,
    started: float,
    started_at: datetime.datetime,
) -> ChainEnd:
    store, machine, now, clock = context.store, context.machine, context.now, context.clock
    stopped = end.stopped
    while True:
        active = [source for source in listed if source.slug not in stopped]
        if not active:
            return _finish(end, FAILED, "no source can be read", machine, sources, listed, started_at, now())
        left = CHAIN_SECONDS - (clock() - started)
        if end.runs >= MAX_RUNS or left < MIN_RUN_SECONDS:
            return _finish(end, BEHIND, _behind(sources, active), machine, sources, listed, started_at, now())
        before = {source.slug: sources.cursor(source.slug) for source in active}
        open_before = _open_entries(store)
        command = sweep_run.sweep_command(
            context.executable,
            sweep_run.plugin_root(),
            active,
            sweep_run.MODEL,
            sweep_run.MAX_TURNS,
            sweep_run.MAX_BUDGET_USD,
        )
        run_at = now()
        timeout = min(left, sweep_run.TIMEOUT_SECONDS)
        environment = {**context.environ, STOPPED_VARIABLE: json.dumps(stopped)}
        run = context.run_one(command, environment, timeout, context.pass_fds)
        end.runs += 1
        _write_event(machine, run_at, end.runs, run, open_before, _open_entries(store))
        if run.error is None and run.session is not None and not context.keep_transcripts:
            sweep_run.remove_transcript(machine, context.environ, run.session)
        if run.error:
            return _finish(end, FAILED, run.error, machine, sources, listed, started_at, now())
        after = {source.slug: sources.cursor(source.slug) for source in active}
        for source in active:
            denied = [tool for tool in run.denials if tool in source.tools]
            if after[source.slug].failed:
                stopped[source.slug] = f"it could not be read: {after[source.slug].failed}"
            elif denied:
                stopped[source.slug] = f"the fence denied {', '.join(denied)}"
        if all(after[slug] == before[slug] for slug in before):
            return _finish(end, FAILED, "a run moved no source", machine, sources, listed, started_at, now())
        if all(source.slug in stopped for source in active):
            return _finish(end, FAILED, "no source can be read", machine, sources, listed, started_at, now())
        if not any(after[source.slug].more for source in active if source.slug not in stopped):
            return _finish(end, DONE, None, machine, sources, listed, started_at, now())
        _write_progress(machine, sources, listed, end, started_at, now())


def _finish(
    end: ChainEnd,
    state: str,
    reason: str | None,
    machine: MachinePaths,
    sources: Sources,
    listed: Sequence[Source],
    started_at: datetime.datetime,
    at: datetime.datetime,
) -> ChainEnd:
    end.state, end.reason = state, reason
    _write_progress(machine, sources, listed, end, started_at, at)
    return end


def _behind(sources: Sources, active: Sequence[Source]) -> str:
    left = []
    for source in active:
        cursor = sources.cursor(source.slug)
        if cursor.more:
            since = _text(cursor.read_until) or "never"
            left.append(f"{source.slug} ({cursor.more} items left, read until {since})")
    return f"the bound of {MAX_RUNS} runs or {CHAIN_SECONDS // 60} minutes was reached; behind: " + ", ".join(left)


def _open_entries(store: Store) -> int | None:
    try:
        return len(Radar(store).entries())
    except Exception:
        return None


def _write_progress(
    machine: MachinePaths,
    sources: Sources,
    listed: Sequence[Source],
    end: ChainEnd,
    started_at: datetime.datetime,
    at: datetime.datetime,
) -> None:
    rows: dict[str, dict[str, object]] = {}
    for source in listed:
        try:
            cursor = sources.cursor(source.slug)
        except SourcesError as error:
            # Written all the same: a chain that cannot read a cursor still keeps when it started, so a
            # daily sweep does not start it again at every session start, and says why.
            rows[source.slug] = {
                "read_until": None,
                "more": 0,
                "failed": str(error),
                "stopped": end.stopped.get(source.slug),
            }
            continue
        rows[source.slug] = _source_row(cursor, end.stopped.get(source.slug))
    payload = {
        "state": end.state,
        "reason": end.reason,
        "started": _text(started_at),
        "updated": _text(at),
        "runs": end.runs,
        "sources": rows,
    }
    machine.state_dir.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
    replace_atomically(progress_file(machine), data, machine.state_dir)


def _source_row(cursor: Cursor, stopped: str | None) -> dict[str, object]:
    return {
        "read_until": _text(cursor.read_until),
        "more": cursor.more,
        "failed": cursor.failed,
        "stopped": stopped,
    }


def _write_event(
    machine: MachinePaths, at: datetime.datetime, number: int, run: SweepRun, before: int | None, after: int | None
) -> None:
    folder = events_folder(machine)
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "at": _text(at),
        "seconds": round(run.seconds, 1),
        "outcome": "ok" if run.error is None else "failed",
        "error": run.error,
        "turns": run.turns,
        "cost_usd": run.cost_usd,
        "denials": list(run.denials),
        "open_entries_before": before,
        "open_entries_after": after,
    }
    stamp = at.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    name = f"{stamp}-run{number}.json"
    replace_atomically(folder / name, (json.dumps(payload, indent=2) + "\n").encode("utf-8"), machine.state_dir)


def _text(value: datetime.datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None
