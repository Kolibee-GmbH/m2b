"""What a session adds to the radar and closes through its tool, checked at the call.

The session's tool hands ``m2b radar from-session -`` one JSON object on standard input:
``{"action": "add", "kind", "who", "text", "quote" or "confirmed": true, "topic", "due",
"follow_up", "source", "at", "session"}`` or ``{"action": "close", "id", "outcome", "evidence" or
"confirmed": true, "source", "at", "session"}``.

- Off until ``radar.add`` is true in the machine config, as handing in is: an entry is filed at
  once and comes into every session of its topic. A curation run adds nothing. A sweep run m2b
  started adds whatever the switch says: it is marked, and its session worked only in m2b's folder
  for sweeps (``sweep_run.is_sweep_session``).
- The session has its transcript on this machine and worked nowhere m2b does not read, with or
  without the person's yes: what such work holds stays out of the store (``handed_in``).
- Text, quote and evidence have the form a handed-in proposal has: one line, a quote of at least
  three words, nothing that hides text, no credential.
- An entry with a quote is ``quoted`` only where the words stand in this session in what the person
  typed or pasted or in a tool's result, by the check handing in uses (``handed_in.locate``). Words
  that stand only in Claude's own answer give no entry: a session that writes out a screenshot and
  quotes itself would stand on nothing. A quote the check does not find is answered with the line
  that asks the session to put the entry to the person and call again with their yes.
- ``confirmed`` is the person's yes. The mod sends it only after Claude Code asked them; a shell of
  a session, which Claude Code starts with ``CLAUDECODE`` set, is refused. A close with the yes
  keeps no evidence: no check found it.
- At most ``PER_SESSION`` entries of one session on this machine, each taking one of as many slots
  that are created exclusively, so calls at the same moment cannot pass the limit: a document
  planted to make a session add a hundred, each with a real quote, adds no more. A session's slots
  are removed ``KEEP_SLOTS_FOR`` after they were last taken.
- A close needs words that show what became of the entry and pass the same check, or the yes.
- A sweep that reads a source of the owner's list names it, a slug of ``radar/sources.md``, with
  ``at``, when the words were written there (a time with its offset, no later than the session read
  them). The entry's source is then that one and its time that one, which the radar holds against
  how far the owner's own messages in the source were read; a close keeps it as the evidence's
  time. Without a source the words are the session's own, at the time they stand in it.
- A sweep runs unattended, and an answer that asks the owner is read by nobody. In a sweep run, what
  the tool would refuse for a reason the owner can settle waits for their yes in ``radar/pending/``
  instead (``pending``): words that stand only in Claude's answer, an entry past the limit, an item
  whose words hold what looks like a credential (only its source and time are kept), and an item the
  run calls with ``unsure``, which only a sweep run may. The answer is ``pending <id>``, or
  ``answered <id>`` where the owner kept or dropped the same item before.
"""

from __future__ import annotations

import contextlib
import datetime
import shutil
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from m2b import handed_in, session_places
from m2b.config.errors import ConfigError
from m2b.config.machine import MachineConfig
from m2b.config.store_settings import load_store_settings
from m2b.glean import AGENT
from m2b.handed_in import RefusedError, form_problem, locate, refuse_left_out
from m2b.notes.characters import without_hidden
from m2b.notes.frontmatter import NoteFormatError, parse_time
from m2b.paths import MachinePaths
from m2b.prompt_hook import CURATION_RUN_VARIABLE
from m2b.radar import pending, sweep_run, task_link
from m2b.radar.entries import KINDS, SESSION, Entry, EntryExistsError, Radar, RadarError
from m2b.radar.sources import BUILT_IN, Sources, SourcesError
from m2b.redaction import redact
from m2b.store.base import Store, StoreError
from m2b.tasks.base import Tasks, TasksError
from m2b.tasks.factory import open_tasks

SWITCH = "radar.add"
PER_SESSION = 10
# What one sweep session may put in the pending list: a planted mail varying its words gets no more.
PENDING_PER_SESSION = 10
KEEP_SLOTS_FOR = datetime.timedelta(days=30)
SOURCE = SESSION
SLOTS_FOLDER = "radar-added"
ADD, CLOSE = "add", "close"
REFUSED = {ADD: "no entry added", CLOSE: "entry not closed"}
CLAUDE_CODE_VARIABLE = "CLAUDECODE"
TEXT_LENGTH = 300


def ask_instead(field: str) -> str:
    """What a refused quote or evidence is answered with: the way that needs no words."""
    return (
        "ask the person whether it holds, in your answer, and with their yes call the tool again with "
        f"confirmed: true and no {field}"
    )


class FromSessionError(Exception):
    """The call was not carried out; the text is the one line that says why, never the quote."""


@dataclass(frozen=True)
class Done:
    entry_id: str
    # False where the same words were added before and this call added nothing.
    is_new: bool
    # Set where the call waits in the pending list instead: ``pending``, or ``answered`` where the
    # owner kept or dropped the same item before; ``entry_id`` is then the item's id.
    pending: str | None = None


def take(
    store: Store,
    config: MachineConfig,
    machine: MachinePaths,
    environ: Mapping[str, str],
    raw: object,
    now: datetime.datetime,
    topics: tuple[str, ...] = (),
) -> tuple[str, Done]:
    """Carries out one call of the tool: the action and what it did, or a ``FromSessionError``.
    ``topics`` are the distillate's topic names, one of which an entry may name."""
    action = raw.get("action") if isinstance(raw, dict) else None
    refused = REFUSED.get(action, REFUSED[ADD]) if isinstance(action, str) else REFUSED[ADD]
    in_a_sweep = _from_a_sweep_run(environ, machine, raw)
    if not config.radar.add and not in_a_sweep:
        raise FromSessionError(f"{refused}: sessions add nothing to the radar on this machine ({SWITCH})")
    if environ.get(CURATION_RUN_VARIABLE) == "1":
        raise FromSessionError(f"{refused}: a curation run adds nothing")
    if not isinstance(raw, dict) or action not in REFUSED:
        raise FromSessionError(f"{refused}: a call is a JSON object whose action is add or close")
    session = raw.get("session")
    if not isinstance(session, str) or not session_places.is_session_id(session):
        raise FromSessionError(f"{refused}: session is the id of the session that calls")
    confirmed = raw.get("confirmed") is True
    if confirmed and environ.get(CLAUDE_CODE_VARIABLE):
        raise FromSessionError(f"{refused}: the person's yes comes through the tool, never from a session's shell")
    try:
        refuse_left_out(store, config, machine, environ, session, now)
    except RefusedError as error:
        raise FromSessionError(f"{refused}: {_reason(error)}") from error
    unsure = raw.get("unsure") is True
    if unsure and (not in_a_sweep or action != ADD or confirmed):
        raise FromSessionError(f"{refused}: unsure is for an entry a sweep run adds; ask the person instead")
    call = _Call(store, config, machine, environ, session, confirmed, now, refused, in_a_sweep, unsure)
    if action == ADD:
        return action, _add(call, raw, topics)
    return action, _close(call, raw)


def _from_a_sweep_run(environ: Mapping[str, str], machine: MachinePaths, raw: object) -> bool:
    if environ.get(CLAUDE_CODE_VARIABLE) or environ.get(sweep_run.SWEEP_RUN_VARIABLE) != "1":
        return False
    if not isinstance(raw, dict):
        return False
    session = raw.get("session")
    if not isinstance(session, str) or not session_places.is_session_id(session):
        return False
    try:
        folders = handed_in.folders_of(environ, session)
    except RefusedError:
        return False
    return sweep_run.is_sweep_session(environ, folders, machine)


@dataclass(frozen=True)
class _Call:
    store: Store
    config: MachineConfig
    machine: MachinePaths
    environ: Mapping[str, str]
    session: str
    confirmed: bool
    now: datetime.datetime
    refused: str
    in_a_sweep: bool = False
    unsure: bool = False


def _add(call: _Call, raw: Mapping[str, Any], topics: tuple[str, ...]) -> Done:
    kind, who, text = raw.get("kind"), _words(raw.get("who")), _words(raw.get("text"))
    if kind not in KINDS:
        raise FromSessionError(f"{call.refused}: kind is one of {', '.join(KINDS)}")
    if not who or not text or len(text) > TEXT_LENGTH or len(who) > TEXT_LENGTH:
        raise FromSessionError(f"{call.refused}: who and text are each one line of at most {TEXT_LENGTH} characters")
    quote = _words(raw.get("quote"))
    if call.in_a_sweep and _holds_a_credential(f"{who} {text}", quote):
        source, written = _source(call, raw)
        found = written or call.now
        item = pending.Item(pending.item_id(source, found, None), source, found, pending.CREDENTIAL, call.now)
        return _held(call, item)
    _check_form(call, f"{who} {text}", (quote or None) if call.confirmed else quote, "quote")
    topic = _topic(raw.get("topic"), topics, call.refused)
    due, follow_up = _day(raw.get("due"), "due", call.refused), _day(raw.get("follow_up"), "follow_up", call.refused)
    source, written = _source(call, raw)

    def waiting(why: str, at: datetime.datetime) -> pending.Item:
        return pending.Item(
            pending.item_id(source, at, quote),
            source,
            at,
            why,
            call.now,
            str(kind),
            who,
            text,
            quote,
            topic,
            due,
            follow_up,
        )

    if call.unsure:
        return _held(call, waiting(pending.UNSURE, _no_later(call, written, call.now)))
    if call.confirmed:
        quotes: tuple[str, ...] = (quote,) if quote else ()
        at, level = _no_later(call, written, call.now), "confirmed"
    else:
        located = _located(call, quote, "quote") if call.in_a_sweep else _where(call, quote, "quote")
        if located is None:
            return _held(call, waiting(pending.CLAUDES_OWN, _no_later(call, written, call.now)))
        at, quotes, level = _no_later(call, written, located), (quote,), "quoted"
    entry = Entry(
        id="",
        kind=str(kind),
        who=who,
        text=text,
        source=source,
        at=at,
        level=level,
        quotes=quotes,
        topic=topic,
        due=due,
        follow_up=follow_up,
    )
    slot = _take_slot(call)
    if slot is None:
        return _held(call, waiting(pending.PAST_LIMIT, at))
    try:
        added = Radar(call.store).add(entry)
    except EntryExistsError as error:
        # An open entry of that kind with that person from that day: the session meets it again.
        _free(slot)
        return Done(error.entry_id, False)
    except (ValueError, RadarError) as error:
        _free(slot)
        raise FromSessionError(f"{call.refused}: {error}") from error
    except BaseException:
        _free(slot)
        raise
    if not added.added:
        _free(slot)
    tasks = _tasks(call)
    if tasks is not None:
        task_link.link(call.store, tasks, Radar(call.store).get(added.id))
    return Done(added.id, added.added)


def _close(call: _Call, raw: Mapping[str, Any]) -> Done:
    entry_id, outcome = raw.get("id"), _words(raw.get("outcome"))
    if not isinstance(entry_id, str) or not entry_id:
        raise FromSessionError(f"{call.refused}: id is the entry's id as m2b radar gives it")
    if not outcome or len(outcome) > TEXT_LENGTH:
        raise FromSessionError(f"{call.refused}: outcome says in one line what became of it")
    evidence: str | None = None
    evidence_at: datetime.datetime | None = None
    if not call.confirmed:
        evidence = _words(raw.get("evidence"))
        _check_form(call, outcome, evidence, "evidence")
        _, written = _source(call, raw)
        evidence_at = _no_later(call, written, _where(call, evidence, "evidence"))
    else:
        _check_form(call, outcome, None, "evidence")
    radar = Radar(call.store)
    try:
        radar.close(entry_id, outcome, evidence, evidence_at)
    except (ValueError, RadarError) as error:
        raise FromSessionError(f"{call.refused}: {error}") from error
    tasks = _tasks(call)
    if tasks is not None:
        task_link.complete(tasks, radar.get(entry_id))
    return Done(entry_id, True)


def _tasks(call: _Call) -> Tasks | None:
    """The task list a promise's task goes to, or None where it cannot be opened: the entry stands,
    and its task waits for the next read of the radar."""
    try:
        return open_tasks(load_store_settings(call.store, for_writing=True).tasks, call.store, call.config.executables)
    except (TasksError, ConfigError, StoreError):
        return None


def _check_form(call: _Call, text: str, quote: str | None, field: str) -> None:
    if quote is not None and not quote:
        raise FromSessionError(f"{call.refused}: give the words it stands on as {field}, or {ask_instead(field)}")
    problem = form_problem(text, quote)
    if problem is not None:
        raise FromSessionError(f"{call.refused}: {problem.replace('the quote', f'the {field}')}")


def _where(call: _Call, quote: str, field: str) -> datetime.datetime:
    """When the words were written in this session; refused where they stand only in Claude's answer."""
    located = _located(call, quote, field)
    if located is None:
        raise FromSessionError(f"{call.refused}: the words stand only in your own answer; {ask_instead(field)}")
    return located


def _located(call: _Call, quote: str, field: str) -> datetime.datetime | None:
    """When the words were written in this session, or None where they stand only in Claude's answer."""
    try:
        place, source = locate(call.store, call.config, call.machine, call.environ, call.session, quote, call.now)
    except RefusedError as error:
        raise FromSessionError(f"{call.refused}: {_reason(error)}; or {ask_instead(field)}") from error
    if source == AGENT:
        return None
    return place.time.astimezone(call.now.tzinfo or datetime.timezone.utc)


def _holds_a_credential(text: str, quote: str) -> bool:
    return redact(text) != text or redact(quote) != quote


def _held(call: _Call, item: pending.Item) -> Done:
    """The item put in the pending list, or found there or answered before. It names the source and
    time it was read at, so the same message read again is the same item; a new item takes one of
    the session's slots for the list."""
    if item.source == SOURCE:
        raise FromSessionError(f"{call.refused}: in a sweep, give the source and at the words were read in")
    waiting = pending.Pending(call.store)
    slot = None if waiting.knows(item.id) else _take_slot(call, pending_slot=True)
    try:
        held = waiting.hold(item)
    except pending.PendingError as error:
        if slot is not None:
            _free(slot)
        raise FromSessionError(f"{call.refused}: {error}") from error
    return Done(held.id, False, "answered" if held.answered else "pending")


def _source(call: _Call, raw: Mapping[str, Any]) -> tuple[str, datetime.datetime | None]:
    """The source the words come from and when they were written there; the session itself and no
    time where the call names no source."""
    name, written = raw.get("source"), raw.get("at")
    if name is None:
        if written is not None:
            raise FromSessionError(f"{call.refused}: at goes with its source, the one the words were read in")
        return SOURCE, None
    try:
        listed = [source.slug for source in Sources(call.store).listed() or []]
    except SourcesError as error:
        raise FromSessionError(f"{call.refused}: {error}") from error
    if not isinstance(name, str) or name in BUILT_IN or name not in listed:
        raise FromSessionError(f"{call.refused}: source is a source of radar/sources.md, as m2b radar sources names it")
    if not isinstance(written, str):
        raise FromSessionError(f"{call.refused}: at says when the words were written in {name}")
    try:
        time = parse_time(written)
    except NoteFormatError as error:
        raise FromSessionError(f"{call.refused}: at is a time like 2026-03-02T14:02:00+01:00") from error
    if time.utcoffset() is None:
        raise FromSessionError(f"{call.refused}: at is a time with its offset, like 2026-03-02T14:02:00+01:00")
    return name, time


def _no_later(call: _Call, written: datetime.datetime | None, read: datetime.datetime) -> datetime.datetime:
    """When the words were written: the source's time where the call names one, else when they stand
    in the session. Words are not written after the session read them."""
    if written is None:
        return read
    if written > read:
        raise FromSessionError(
            f"{call.refused}: at is after the session read the words; it is when they were written in the source"
        )
    return written


def _reason(error: RefusedError) -> str:
    """A refusal of the handing-in check without its own opening words."""
    return str(error).split(": ", 1)[-1]


def _take_slot(call: _Call, pending_slot: bool = False) -> Path | None:
    """One of the session's slots, created exclusively, or a refusal where all are taken; in a sweep
    run None there for an entry, which then waits for the owner. ``pending_slot`` takes one of the
    slots for the pending list instead, which no sweep passes either."""
    root = call.machine.state_dir / SLOTS_FOLDER
    _remove_old_slots(root)
    folder = root / call.session
    folder.mkdir(parents=True, exist_ok=True)
    prefix, most = ("p", PENDING_PER_SESSION) if pending_slot else ("", PER_SESSION)
    for number in range(1, most + 1):
        slot = folder / f"{prefix}{number:02d}"
        try:
            slot.open("x").close()
        except FileExistsError:
            continue
        return slot
    if pending_slot:
        raise FromSessionError(f"{call.refused}: this sweep put {most} items in the pending list, the most one puts")
    if call.in_a_sweep:
        return None
    raise FromSessionError(f"{call.refused}: this session added {PER_SESSION} entries, the most one session adds")


def _free(slot: Path) -> None:
    with contextlib.suppress(OSError):
        slot.unlink()


def _remove_old_slots(root: Path) -> None:
    oldest = time.time() - KEEP_SLOTS_FOR.total_seconds()
    with contextlib.suppress(OSError):
        for folder in root.iterdir():
            newest = max((slot.stat().st_mtime for slot in folder.iterdir()), default=folder.stat().st_mtime)
            if newest < oldest:
                shutil.rmtree(folder, ignore_errors=True)


def _words(value: object) -> str:
    """Words as one line, every other character kept, so the form check sees what would hide text."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def _line(value: object) -> str:
    return " ".join(without_hidden(value).split()) if isinstance(value, str) else ""


def _topic(value: object, topics: tuple[str, ...], refused: str) -> str | None:
    """The topic as the distillate names it; one it lacks is refused, so no entry waits under a topic
    no session is ever given."""
    named = _line(value)
    if not named:
        return None
    found = next((topic for topic in topics if topic.casefold() == named.casefold()), None)
    if found is None:
        raise FromSessionError(f"{refused}: topic is a topic of the distillate as its heading names it, or none")
    return found


def _day(value: object, name: str, refused: str) -> datetime.date | None:
    if value is None:
        return None
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        raise FromSessionError(f"{refused}: {name} is a day as YYYY-MM-DD") from None
