"""A topic's open entries for a session: under the topic, at the session start and before a prompt.

Where a topic comes into a session, its open entries come below it under ``#### Radar``, one line
each: what kind, the other side, what, and a day. The quote never comes: it can hold someone
else's words, and the session gets the topic inside the framing that says the distillate is data.
At most ``MAX_LINES`` lines, then ``+N more``. The radar's lines are cut first: a topic with them
is never larger than ``MAX_TOPIC_BYTES``, the most the prompt hook adds before a prompt, so an
entry never keeps a topic's facts out. A closed entry does not come; a running session that got
the topic before the close keeps what it got, since a topic comes once per session.
"""

from __future__ import annotations

import contextlib
import datetime
from collections.abc import Mapping, Sequence

from m2b.notes.characters import without_hidden
from m2b.notes.memory_index import RADAR_IN_TOPIC, TopicBlock
from m2b.radar.entries import ASK, PROMISE, Entry, Radar
from m2b.store.base import Store

MAX_LINES = 8
MAX_TOPIC_BYTES = 4 * 1024


def open_by_topic(store: Store) -> dict[str, list[Entry]]:
    """The open entries with a topic, by the topic's name in lower case; none where they cannot be read."""
    found: dict[str, list[Entry]] = {}
    # A hook never fails a session: what cannot be read leaves the topic as it was.
    with contextlib.suppress(Exception):
        for entry in Radar(store).entries():
            if entry.topic is not None:
                found.setdefault(entry.topic.casefold(), []).append(entry)
    return found


def with_radar(block: TopicBlock, by_topic: Mapping[str, Sequence[Entry]]) -> TopicBlock:
    """The block with its topic's open entries below it, as many as fit."""
    entries = sorted(by_topic.get(block.topic.name.casefold(), ()), key=day_of)
    if not entries:
        return block
    text = block.text if block.text.endswith("\n") else block.text + "\n"
    lines = [line(entry) for entry in entries]
    for shown in range(min(len(lines), MAX_LINES), -1, -1):
        rest = len(lines) - shown
        radar = f"{RADAR_IN_TOPIC}\n" + "".join(lines[:shown]) + (f"+{rest} more\n" if rest else "")
        if len((text + radar).encode("utf-8")) <= MAX_TOPIC_BYTES:
            return TopicBlock(block.topic, text + radar)
    return block


def line(entry: Entry) -> str:
    """``- you promised Kim Lee: the slides (due 2026-12-04)``: kind, the other side, what, and a day."""
    return f"- {said(entry)} ({day_text(entry)})\n"


def said(entry: Entry, who_at_most: int | None = None, text_at_most: int | None = None) -> str:
    """``you promised Kim Lee: the slides``: the kind, the other side and what, on one line, each cut
    with ``…`` past its limit where one is given."""
    who = at_most(_one_line(without_hidden(entry.who)), who_at_most)
    what = at_most(_one_line(without_hidden(entry.text)), text_at_most)
    if entry.kind == PROMISE:
        return f"you promised {who}: {what}"
    if entry.kind == ASK:
        return f"{who} asked you: {what}"
    return f"you wait on {who}: {what}"


def day_text(entry: Entry) -> str:
    """``due <day>``, else ``follow up <day>``, else ``since <day>`` it was found."""
    if entry.due is not None:
        return f"due {entry.due.isoformat()}"
    if entry.follow_up is not None:
        return f"follow up {entry.follow_up.isoformat()}"
    return f"since {entry.at.date().isoformat()}"


def day_of(entry: Entry) -> datetime.date:
    """The day an entry is ordered by: its due day, else its follow-up day, else the day it was found."""
    return entry.due or entry.follow_up or entry.at.date()


def at_most(text: str, limit: int | None) -> str:
    """``text`` as it is, or cut to ``limit`` characters with ``…`` as the last."""
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


def _one_line(text: str) -> str:
    return " ".join(text.split())
