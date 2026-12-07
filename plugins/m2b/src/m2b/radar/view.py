"""What ``m2b radar`` shows: the open entries in three lists per topic, then the sources not read.

An ``ask`` is the owner's to answer only once every source with an outgoing side was read past
the time it was asked: before that he may have answered where nobody looked. Until then it names
those sources. One he confirmed himself counts as checked. Code keeps this comparison; the times
come from whoever read the source.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field

from m2b.radar.entries import ASK, CONFIRMED, PROMISE, WAIT, Entry
from m2b.radar.pulls import PullRequest
from m2b.radar.sessions import SessionRecord
from m2b.radar.sources import TURNED_OFF, Cursor, Source

# A listed source whose cursor is older than this many days is named as not read.
STALE_DAYS = 3
NOT_SET_UP = "not set up"
NEVER_CHECKED = "never checked"
SESSIONS_NOT_CHECKED = "could not check which still run"


@dataclass(frozen=True)
class Shown:
    entry: Entry
    # The sources with an outgoing side not yet read past an ask: whether the owner answered there is not known.
    not_checked: tuple[str, ...] = ()


@dataclass
class TopicView:
    topic: str | None
    lists: dict[str, list[Shown]] = field(default_factory=lambda: {PROMISE: [], ASK: [], WAIT: []})
    # The sessions that wait on the owner, which "Waits on you" lists after the entries.
    sessions: list[SessionRecord] = field(default_factory=list)
    # The pull requests that wait on the owner's review ("Waits on you") and his own ("You wait on").
    review_requested: list[PullRequest] = field(default_factory=list)
    authored: list[PullRequest] = field(default_factory=list)


@dataclass(frozen=True)
class NotRead:
    source: str
    reason: str


@dataclass(frozen=True)
class RadarView:
    topics: list[TopicView]
    not_read: list[NotRead]


def build(
    open_entries: list[Entry],
    sources: list[Source] | None,
    cursors: dict[str, Cursor],
    today: datetime.date,
    topic: str | None = None,
    sessions: list[tuple[str | None, SessionRecord]] | None = None,
    pulls: list[tuple[str | None, PullRequest, bool]] | None = None,
) -> RadarView:
    """The view of ``open_entries``, the waiting ``sessions`` and the ``pulls``, each with its topic
    (a pull request also with whether it waits on the owner's review), by topic in the order the
    topics first appear, what has none last."""
    by_topic: dict[str | None, TopicView] = {}
    wanted = topic.casefold() if topic is not None else None
    for entry in open_entries:
        if wanted is not None and (entry.topic or "").casefold() != wanted:
            continue
        view = by_topic.setdefault(entry.topic, TopicView(entry.topic))
        view.lists[entry.kind].append(Shown(entry, _not_checked(entry, sources or [], cursors)))
    for session_topic, session in sessions or []:
        if wanted is not None and (session_topic or "").casefold() != wanted:
            continue
        by_topic.setdefault(session_topic, TopicView(session_topic)).sessions.append(session)
    for pull_topic, pull, review_requested in pulls or []:
        if wanted is not None and (pull_topic or "").casefold() != wanted:
            continue
        shown = by_topic.setdefault(pull_topic, TopicView(pull_topic))
        (shown.review_requested if review_requested else shown.authored).append(pull)
    ordered = [view for key, view in by_topic.items() if key is not None]
    if None in by_topic:
        ordered.append(by_topic[None])
    return RadarView(ordered, _not_read(sources, cursors, today))


def _not_checked(entry: Entry, sources: list[Source], cursors: dict[str, Cursor]) -> tuple[str, ...]:
    if entry.kind != ASK or entry.level == CONFIRMED:
        return ()
    unread: list[str] = []
    for source in sources:
        outgoing_until = cursors.get(source.slug, Cursor()).outgoing_until
        # A source turned off is not read, so it cannot hold an answer that would be looked for.
        if source.outgoing and not source.off and (outgoing_until is None or outgoing_until <= entry.at):
            unread.append(source.slug)
    return tuple(unread)


def _not_read(sources: list[Source] | None, cursors: dict[str, Cursor], today: datetime.date) -> list[NotRead]:
    if not sources:
        return [NotRead("sources", NOT_SET_UP)]
    stale = today - datetime.timedelta(days=STALE_DAYS)
    found: list[NotRead] = []
    for source in sources:
        read_until = cursors.get(source.slug, Cursor()).read_until
        if source.off:
            found.append(NotRead(source.slug, TURNED_OFF))
        elif read_until is None:
            found.append(NotRead(source.slug, NEVER_CHECKED))
        elif read_until.date() <= stale:
            found.append(NotRead(source.slug, f"not checked since {read_until.date().isoformat()}"))
    return found
