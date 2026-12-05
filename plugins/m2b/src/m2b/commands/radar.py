"""``radar list / add / close / reopen / edit / due`` over the radar's entries in the store."""

from __future__ import annotations

import argparse
import datetime
import sys
from typing import Any

from m2b.commands import Context, ProblemError, UsageError
from m2b.commands.backends import configured_store
from m2b.commands.output import iso, print_json
from m2b.commands.settings import CLAUDE_CODE_VARIABLE
from m2b.commands.times import parse_day
from m2b.config.machine import load_machine_config
from m2b.config.store_settings import require_store_writable
from m2b.notes.frontmatter import NoteFormatError, parse_time
from m2b.notes.layout import MEMORY, MEMORY_INDEX
from m2b.notes.memory_index import split_topics
from m2b.radar import entries
from m2b.radar.entries import CONFIRMED, QUOTED, Entry, EntryExistsError, Radar
from m2b.store.base import Store

NONE = "none"


def _store(context: Context) -> Store:
    return configured_store(load_machine_config(context.machine), context.machine)


def _refuse_inside_claude_code(context: Context, what: str) -> None:
    """The owner's yes and a close come from the owner, never from a session's Bash, whose every command
    Claude Code starts with ``CLAUDECODE`` set: a session could otherwise close what it was told to."""
    if context.environ.get(CLAUDE_CODE_VARIABLE):
        raise UsageError(f"{what} is refused inside Claude Code; run it in a terminal of your own")


def radar_list(arguments: argparse.Namespace, context: Context) -> int:
    radar = Radar(_store(context))
    found = radar.entries(include_closed=arguments.include_closed)
    _name_unreadable(radar)
    if arguments.json:
        print_json([entry_json(entry) for entry in found])
        return 0
    for entry in found:
        state = f"  [closed: {entry.outcome}]" if entry.state == entries.CLOSED else ""
        print(f"{entry.id}  {entry.kind}  {entry.who}: {entry.text}{state}")
    return 0


def radar_add(arguments: argparse.Namespace, context: Context) -> int:
    if arguments.confirmed:
        _refuse_inside_claude_code(context, "an entry with your yes (--confirmed)")
    if arguments.quote is None and not arguments.confirmed:
        raise UsageError("an entry stands on --quote, the words as written, or on your yes with --confirmed")
    if arguments.same_as is not None and arguments.new:
        raise UsageError("--same-as and --new exclude each other")
    store = _store(context)
    require_store_writable(store)
    entry = Entry(
        id="",
        kind=arguments.kind,
        who=arguments.who,
        text=arguments.text,
        source=arguments.source,
        at=_time(arguments.at, "--at"),
        level=CONFIRMED if arguments.confirmed else QUOTED,
        quotes=(arguments.quote,) if arguments.quote is not None else (),
        topic=_topic(store, arguments.topic),
        due=_day(arguments.due, "--due"),
        follow_up=_day(arguments.follow_up, "--follow-up"),
    )
    try:
        added = Radar(store).add(entry, same_as=arguments.same_as, new=arguments.new)
    except EntryExistsError as error:
        raise ProblemError(str(error)) from error
    except ValueError as error:
        raise UsageError(str(error)) from error
    if arguments.json:
        print_json({"id": added.id, "added": added.added})
    else:
        print(added.id)
    return 0


def radar_close(arguments: argparse.Namespace, context: Context) -> int:
    _refuse_inside_claude_code(context, "closing an entry")
    if (arguments.evidence is None) != (arguments.evidence_at is None):
        raise UsageError("--evidence and --evidence-at come together")
    store = _store(context)
    require_store_writable(store)
    evidence_at = _time(arguments.evidence_at, "--evidence-at") if arguments.evidence_at is not None else None
    try:
        Radar(store).close(arguments.id, arguments.outcome, arguments.evidence, evidence_at)
    except ValueError as error:
        raise UsageError(str(error)) from error
    return 0


def radar_reopen(arguments: argparse.Namespace, context: Context) -> int:
    store = _store(context)
    require_store_writable(store)
    Radar(store).reopen(arguments.id)
    return 0


def radar_edit(arguments: argparse.Namespace, context: Context) -> int:
    store = _store(context)
    require_store_writable(store)
    changes: dict[str, object] = {}
    for name in ("text", "who"):
        if getattr(arguments, name) is not None:
            changes[name] = getattr(arguments, name)
    if arguments.topic is not None:
        changes["topic"] = None if arguments.topic == NONE else _topic(store, arguments.topic)
    for name, option in (("due", "--due"), ("follow_up", "--follow-up")):
        value = getattr(arguments, name)
        if value is not None:
            changes[name] = None if value == NONE else parse_day(value, option)
    if not changes:
        raise UsageError("an edit names what changes: --text, --who, --topic, --due or --follow-up")
    try:
        Radar(store).edit(arguments.id, **changes)
    except ValueError as error:
        raise UsageError(str(error)) from error
    return 0


def radar_due(arguments: argparse.Namespace, context: Context) -> int:
    today = parse_day(arguments.today, "--today") if arguments.today else datetime.date.today()
    radar = Radar(_store(context))
    found = radar.due(today)
    _name_unreadable(radar)
    if arguments.json:
        print_json([entry_json(entry) for entry in found])
        return 0
    for entry in found:
        follow_up = f"  (follow up {entry.follow_up.isoformat()})" if entry.follow_up else ""
        print(f"{entry.id}  {entry.who}: {entry.text}{follow_up}")
    return 0


def _name_unreadable(radar: Radar) -> None:
    """Could not read is never nothing there: each entry file a list leaves out is named."""
    for _, problem in radar.unreadable():
        print(f"m2b: {problem}; it is left out until the file is fixed", file=sys.stderr)


def entry_json(entry: Entry) -> dict[str, Any]:
    return {
        "id": entry.id,
        "kind": entry.kind,
        "topic": entry.topic,
        "who": entry.who,
        "text": entry.text,
        "quotes": list(entry.quotes),
        "source": entry.source,
        "at": iso(entry.at),
        "level": entry.level,
        "state": entry.state,
        "due": iso(entry.due),
        "follow_up": iso(entry.follow_up),
        "task": entry.task,
        "checked": iso(entry.checked),
        "closed": iso(entry.closed),
        "outcome": entry.outcome,
        "evidence": entry.evidence,
        "evidence_at": iso(entry.evidence_at),
    }


def _time(text: str, option: str) -> datetime.datetime:
    try:
        value = parse_time(text)
    except (NoteFormatError, ValueError) as error:
        raise UsageError(
            f"{option} takes a time with its offset, like 2026-11-28T14:02:00+01:00, not {text!r}"
        ) from error
    if value.utcoffset() is None:
        raise UsageError(f"{option} takes a time with its offset, like 2026-11-28T14:02:00+01:00, not {text!r}")
    return value


def _day(text: str | None, option: str) -> datetime.date | None:
    return parse_day(text, option) if text is not None else None


def _topic(store: Store, name: str | None) -> str | None:
    """The topic as the distillate names it; one the distillate lacks is refused, so an entry never
    waits under a topic no session is ever given."""
    if name is None:
        return None
    try:
        text = store.read_bytes(f"{MEMORY}/{MEMORY_INDEX}").decode("utf-8")
    except FileNotFoundError:
        text = ""
    wanted = name.strip().casefold()
    for block in split_topics(text).blocks:
        if block.topic.name.casefold() == wanted:
            return block.topic.name
    raise UsageError(f"the distillate has no topic {name!r}; an entry names a topic as its heading does, or none")
