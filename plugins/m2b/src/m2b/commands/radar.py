"""``radar`` (the view), ``radar list / add / close / reopen / edit / due / sources / checked``."""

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
from m2b.radar import entries, view
from m2b.radar.entries import ASK, CONFIRMED, PROMISE, QUOTED, WAIT, Entry, EntryExistsError, Radar
from m2b.radar.sources import BUILT_IN, SOURCES_FILE, Sources, SourcesError
from m2b.store.base import Store

NONE = "none"


def _store(context: Context) -> Store:
    return configured_store(load_machine_config(context.machine), context.machine)


def _refuse_inside_claude_code(context: Context, what: str) -> None:
    """The owner's yes and a close come from the owner, never from a session's Bash, whose every command
    Claude Code starts with ``CLAUDECODE`` set: a session could otherwise close what it was told to."""
    if context.environ.get(CLAUDE_CODE_VARIABLE):
        raise UsageError(f"{what} is refused inside Claude Code; run it in a terminal of your own")


LIST_TITLES = ((PROMISE, "You promised"), (ASK, "Waits on you"), (WAIT, "You wait on"))


def radar_view(arguments: argparse.Namespace, context: Context) -> int:
    """The open entries in three lists per topic, then the sources not read and why."""
    store = _store(context)
    radar = Radar(store)
    today = parse_day(arguments.today, "--today") if arguments.today else datetime.date.today()
    try:
        sources = Sources(store)
        listed = sources.listed()
        cursors = {source.slug: sources.cursor(source.slug) for source in listed or []}
        problems = sources.problems()
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    shown = view.build(radar.entries(), listed, cursors, today, topic=arguments.topic)
    _name_unreadable(radar)
    _name_problems(problems)
    if arguments.json:
        print_json(
            {
                "topics": [
                    {
                        "topic": topic.topic,
                        **{
                            kind: [
                                {**entry_json(one.entry), "not_checked": list(one.not_checked)}
                                for one in topic.lists[kind]
                            ]
                            for kind, _ in LIST_TITLES
                        },
                    }
                    for topic in shown.topics
                ],
                "not_read": [{"source": item.source, "reason": item.reason} for item in shown.not_read],
            }
        )
        return 0
    if not shown.topics:
        print("Nothing open on the radar.")
    for topic in shown.topics:
        print(topic.topic or "No topic")
        for kind, title in LIST_TITLES:
            if topic.lists[kind]:
                print(f"  {title}")
                for one in topic.lists[kind]:
                    print(f"    {_line(one)}")
    if shown.not_read:
        print(f"Sources not read: {_not_read_text(shown.not_read)}")
    return 0


def _line(one: view.Shown) -> str:
    entry = one.entry
    day = (
        f"  (due {entry.due.isoformat()})"
        if entry.due
        else f"  (follow up {entry.follow_up.isoformat()})"
        if entry.follow_up
        else ""
    )
    unchecked = f"  (not checked whether you answered: {', '.join(one.not_checked)})" if one.not_checked else ""
    return f"{entry.id}  {entry.who}: {entry.text}{day}{unchecked}"


def _not_read_text(items: list[view.NotRead]) -> str:
    if len(items) == 1 and items[0].reason == view.NOT_SET_UP:
        return f"{view.NOT_SET_UP} ({SOURCES_FILE} names none)"
    return ", ".join(f"{item.source} ({item.reason})" for item in items)


def radar_sources(arguments: argparse.Namespace, context: Context) -> int:
    """The sources the owner's list names, with their cursors, and the built-in ones."""
    sources = Sources(_store(context))
    try:
        listed = sources.listed()
        rows = [(source, sources.cursor(source.slug)) for source in listed or []]
        problems = sources.problems()
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    _name_problems(problems)
    if arguments.json:
        print_json(
            {
                "sources": [
                    {
                        "slug": source.slug,
                        "name": source.name,
                        "text": source.text,
                        "outgoing": source.outgoing,
                        "read_until": iso(cursor.read_until),
                        "outgoing_until": iso(cursor.outgoing_until),
                    }
                    for source, cursor in rows
                ],
                "not_set_up": not listed,
                "built_in": list(BUILT_IN),
            }
        )
        return 0
    if not listed:
        print(f"no source is set up: {SOURCES_FILE} names none")
    for source, cursor in rows:
        outgoing = "" if source.outgoing else ", nothing goes out"
        print(f"{source.slug}  ({source.name}{outgoing})  read until {iso(cursor.read_until) or 'never'}")
    print(f"built in: {', '.join(BUILT_IN)}")
    return 0


def radar_checked(arguments: argparse.Namespace, context: Context) -> int:
    """Moves a source's cursor forward; a time earlier than the one it holds leaves it where it is."""
    store = _store(context)
    require_store_writable(store)
    until = _time(arguments.until, "--until")
    outgoing = _time(arguments.outgoing_until, "--outgoing-until") if arguments.outgoing_until is not None else None
    try:
        _, stayed = Sources(store).check(arguments.source, until, outgoing)
    except ValueError as error:
        raise UsageError(str(error)) from error
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    for line in stayed:
        print(
            f"m2b: {arguments.source}: {line}, later than the time given; a cursor only moves forward", file=sys.stderr
        )
    return 0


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
    _check_source(store, arguments.source)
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


def _name_problems(problems: list[str]) -> None:
    for problem in problems:
        print(f"m2b: {problem}", file=sys.stderr)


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


def _check_source(store: Store, source: str) -> None:
    """An entry names a source of the owner's list or a built-in one, so the view can tell where it was read."""
    if source in BUILT_IN:
        return
    try:
        known = Sources(store).known()
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    if source not in known:
        raise UsageError(
            f"--source is one of {', '.join(known)}: the headings of {SOURCES_FILE} and the built-in ones, "
            f"not {source!r}"
        )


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
