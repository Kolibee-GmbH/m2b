"""The radar's entries: one file each, ``radar/<id>.md``, the owner's own list like the markdown tasks.

An entry is a promise the owner made (``promise``), something that waits on him (``ask``) or
something he waits on (``wait``), with the words it stands on. Its id comes from its kind and its
quote, normalised for case, spaces and typographic quotes, and not from where the quote was read:
the same words read in a mail and in a chat are one entry. One file per entry keeps machines that
sync the store from writing the same file.

The frontmatter holds the fields, the body the entry's text on its first line and below it each
quote it stands on, every line of a quote behind ``> `` and the quotes apart by an empty line. The
first quote is the one the id comes from; a later one is further evidence, added with ``same_as``.
An entry the owner confirmed without a quote is ``confirmed``; its id comes from its text.

Like the markdown tasks, ``radar/`` is changed directly by its commands, not through a curation
run: closing, reopening and editing an entry rewrite its file. Nothing here deletes an entry.
"""

from __future__ import annotations

import datetime
import hashlib
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace

from m2b.notes import layout
from m2b.notes.characters import can_be_written, unsafe_characters
from m2b.notes.frontmatter import Note, NoteFormatError, parse_time
from m2b.store.base import Store, StoreError

PROMISE, ASK, WAIT = "promise", "ask", "wait"
KINDS = (PROMISE, ASK, WAIT)
QUOTED, CONFIRMED = "quoted", "confirmed"
LEVELS = (QUOTED, CONFIRMED)
OPEN, CLOSED = "open", "closed"
# The source of words a session holds: what the owner typed there, or what the session met.
SESSION = "session"
# The other side of an entry whose words do not name them, as a kept commitment's often do not.
SOMEONE = "someone"
# The longest name of the other side that code takes from words a model gave, as a reading's.
MAX_WHO = 80
STATES = (OPEN, CLOSED)
# A wait not held against its source for this long is due to be held against it again.
UNCHECKED_DAYS = 3

_ID = re.compile(r"(promise|ask|wait)-[0-9a-f]{12}\Z")
_ID_LENGTH = 12
_QUOTE_LINE = "> "
_TYPOGRAPHIC = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201c": '"', "\u201d": '"', "\u201e": '"'})
# Fields in the order a file names them.
_ORDER = (
    "kind",
    "topic",
    "who",
    "source",
    "at",
    "level",
    "state",
    "due",
    "follow_up",
    "task",
    "checked",
    "closed",
    "outcome",
    "evidence",
    "evidence_at",
)


class RadarError(Exception):
    """A radar command could not do what it was asked."""


class UnknownEntryError(RadarError):
    """No entry has this id."""


class EntryExistsError(RadarError):
    """An open entry of the same kind, with the same other side and from the same day, is there already."""

    def __init__(self, entry_id: str) -> None:
        self.entry_id = entry_id
        super().__init__(
            f"exists as {entry_id}: an open entry of the same kind, with the same person, from the same day; "
            f"add the quote to it with --same-as {entry_id}, or add a new entry with --new"
        )


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str
    who: str
    text: str
    source: str
    at: datetime.datetime
    level: str
    state: str = OPEN
    quotes: tuple[str, ...] = ()
    topic: str | None = None
    due: datetime.date | None = None
    follow_up: datetime.date | None = None
    task: str | None = None
    checked: datetime.datetime | None = None
    closed: datetime.datetime | None = None
    outcome: str | None = None
    evidence: str | None = None
    evidence_at: datetime.datetime | None = None


@dataclass(frozen=True)
class Added:
    """The entry an add stands for, and whether it wrote a new one."""

    id: str
    added: bool


def normalized(text: str) -> str:
    """The words, for comparing: case, every run of white space and typographic quotes do not count."""
    return " ".join(unicodedata.normalize("NFC", text).translate(_TYPOGRAPHIC).casefold().split())


def name_of(value: object) -> str | None:
    """``value`` as the other side of an entry where it can be one: one line, its spaces collapsed, at
    most ``MAX_WHO`` characters and no character that draws nothing; None for anything else."""
    if not isinstance(value, str) or "\n" in value or "\r" in value:
        return None
    name = " ".join(value.split())
    if not name or len(name) > MAX_WHO or unsafe_characters(name) or not can_be_written(name):
        return None
    return name


def _holds(text: str, words: str) -> bool:
    """Whether ``text`` holds ``words`` as whole words: "call sam" is not in "call samantha"."""
    return bool(words) and re.search(rf"(?<!\w){re.escape(words)}(?!\w)", text) is not None


def entry_id(kind: str, words: str) -> str:
    """``<kind>-<12 hex>``, from the kind and the normalised words: the quote, or the text of a confirmed entry."""
    digest = hashlib.sha256(f"{kind}\n{normalized(words)}".encode()).hexdigest()
    return f"{kind}-{digest[:_ID_LENGTH]}"


def is_entry_id(text: str) -> bool:
    return _ID.match(text) is not None


class Radar:
    def __init__(
        self, store: Store, now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now().astimezone()
    ) -> None:
        self._store = store
        self._now = now

    def entries(self, include_closed: bool = False) -> list[Entry]:
        """Every entry that can be read, open ones alone unless asked, oldest first; see ``unreadable``."""
        found = [entry for _, entry, _ in self._each() if entry is not None]
        return sorted(
            (entry for entry in found if include_closed or entry.state == OPEN), key=lambda entry: (entry.at, entry.id)
        )

    def unreadable(self) -> list[tuple[str, str]]:
        """The entry files left out of every list, by store path, with the reason, a sync service's
        conflict copy of an entry among them: two machines that changed one entry leave one, and
        what the other machine wrote, a close for one, stands in the copy alone."""
        problems = [(path, problem) for path, _, problem in self._each() if problem is not None]
        try:
            copies = self._store.conflict_copies(layout.RADAR)
        except StoreError as error:
            raise RadarError(f"the radar could not be read: {error}") from error
        return problems + [
            (
                copy.path,
                f"{copy.path} is a conflict copy of {copy.original}; keep what holds in the entry and remove the copy",
            )
            for copy in copies
            if copy.original.rpartition("/")[0] == layout.RADAR
            and is_entry_id(copy.original.rpartition("/")[2].removesuffix(".md"))
        ]

    def get(self, entry_id: str) -> Entry:
        path = _path(entry_id)
        try:
            return _parse(entry_id, self._store.read_bytes(path).decode("utf-8"))
        except FileNotFoundError as error:
            raise UnknownEntryError(f"no radar entry {entry_id}") from error
        except (UnicodeDecodeError, NoteFormatError) as error:
            raise RadarError(f"{path} cannot be read as an entry: {error}") from error

    def add(self, entry: Entry, same_as: str | None = None, new: bool = False) -> Added:
        """Writes ``entry`` under the id its words give, unless it is there already.

        The same words of the same kind are the entry that has them, open or closed; where that
        entry names its other side only as ``someone`` and this one names them, it takes the name.
        An open entry of the same kind with the same other side from the same day is refused as a
        likely second wording (``EntryExistsError``) unless ``new`` says it is another, or
        ``same_as`` names the entry whose further evidence the quote is.
        """
        _check(entry)
        words = entry.quotes[0] if entry.quotes else entry.text
        entry = replace(entry, id=entry_id(entry.kind, words))
        if same_as is not None:
            return self._add_evidence(same_as, entry)
        if self._store.exists(_path(entry.id)):
            self.name_who(entry.id, entry.who)
            return Added(entry.id, False)
        holder = self._holder_of(entry.kind, words) if entry.quotes else None
        if holder is not None:
            self.name_who(holder.id, entry.who)
            return Added(holder.id, False)
        if not new:
            twin = self._near_duplicate(entry)
            if twin is not None:
                raise EntryExistsError(twin.id)
        try:
            self._store.create_exclusive(_path(entry.id), _render(entry).encode("utf-8"))
        except FileExistsError:
            # Added by another session meanwhile: the same words, so the same entry.
            return Added(entry.id, False)
        except StoreError as error:
            raise RadarError(f"the entry could not be written: {error}") from error
        return Added(entry.id, True)

    def name_who(self, entry_id: str, who: str) -> None:
        """Gives an entry that names its other side only as ``someone`` the name ``who``; an entry that
        names them already, and ``who`` that is ``someone`` too, stay as they are."""
        entry = self.get(entry_id)
        if normalized(entry.who) == SOMEONE and normalized(who) != SOMEONE:
            named = replace(entry, who=who)
            _check(named)
            self._write(named)

    def open_holding(self, kind: str, words: str, who: str | None = None) -> Entry | None:
        """An open entry of this kind one of whose quotes holds these words, or whose words hold one
        of its quotes: the same thing said, though the stretch quoted differs. Where ``who`` names
        the other side, an entry that names another is not it: one message can hold two promises."""
        wanted = normalized(words)
        sides = None if who is None else {SOMEONE, normalized(who)}

        def holds(quote: str) -> bool:
            said = normalized(quote)
            return _holds(said, wanted) or _holds(wanted, said)

        return next(
            (
                entry
                for entry in self.entries()
                if entry.kind == kind
                and (sides is None or normalized(entry.who) in sides)
                and any(map(holds, entry.quotes))
            ),
            None,
        )

    def close(
        self,
        entry_id: str,
        outcome: str,
        evidence: str | None = None,
        evidence_at: datetime.datetime | None = None,
    ) -> None:
        """Closes an open entry with what became of it; an outcome of blanks alone is refused."""
        if not outcome.strip() or "\n" in outcome:
            raise ValueError("an entry closes with an outcome: one line that says what became of it")
        if (evidence is None) != (evidence_at is None):
            raise ValueError("evidence and the time it was written come together")
        entry = self.get(entry_id)
        if entry.state == CLOSED:
            raise RadarError(f"the entry {entry_id} is closed already ({entry.outcome}); reopen it first")
        self._write(
            replace(
                entry,
                state=CLOSED,
                closed=self._now().replace(microsecond=0),
                outcome=outcome.strip(),
                evidence=_one_line(evidence) if evidence is not None else None,
                evidence_at=evidence_at,
            )
        )

    def link_task(self, entry_id: str, task_id: str | None) -> None:
        """Names the task of an entry, or none: a promise with a day has one, and the link lies in the
        entry alone."""
        if task_id is not None and (not task_id or any(character.isspace() for character in task_id)):
            raise ValueError(f"a task id is one word, got {task_id!r}")
        self._write(replace(self.get(entry_id), task=task_id))

    def reopen(self, entry_id: str) -> None:
        """Undoes a close: the entry is open again, without its outcome."""
        entry = self.get(entry_id)
        self._write(replace(entry, state=OPEN, closed=None, outcome=None, evidence=None, evidence_at=None))

    def edit(self, entry_id: str, **changes: object) -> None:
        """Changes ``text``, ``who``, ``topic``, ``due`` or ``follow_up``; ``at``, the quotes and the id stay."""
        allowed = {"text", "who", "topic", "due", "follow_up"}
        unknown = set(changes) - allowed
        if unknown:
            raise ValueError(f"an edit changes only {', '.join(sorted(allowed))}, not {', '.join(sorted(unknown))}")
        entry = replace(self.get(entry_id), **changes)  # type: ignore[arg-type]
        _check(entry)
        self._write(entry)

    def held(self, entry_id: str, when: datetime.datetime) -> None:
        """Notes that an open wait was held against its source at ``when`` and is still open; the time
        only moves forward."""
        entry = self.get(entry_id)
        if entry.kind != WAIT or entry.state != OPEN:
            raise ValueError("only an open wait is held against its source; a promise or an ask is closed or kept")
        if entry.checked is not None and entry.checked >= when:
            return
        self._write(replace(entry, checked=when))

    def due(self, today: datetime.date) -> list[Entry]:
        """The open waits to hold against their source: their follow-up day came and nobody held them
        since, or nobody held them against it for ``UNCHECKED_DAYS`` days (counted from the day the
        words were written while nobody has)."""
        stale = today - datetime.timedelta(days=UNCHECKED_DAYS)
        return [
            entry
            for entry in self.entries()
            if entry.kind == WAIT
            and (
                (
                    entry.follow_up is not None
                    and entry.follow_up <= today
                    and (entry.checked is None or entry.checked.date() < entry.follow_up)
                )
                or (entry.checked or entry.at).date() <= stale
            )
        ]

    def _add_evidence(self, same_as: str, entry: Entry) -> Added:
        target = self.get(same_as)
        if target.kind != entry.kind:
            raise ValueError(f"--same-as names a {target.kind}, not a {entry.kind}")
        if not entry.quotes:
            raise ValueError("--same-as adds a quote as further evidence; give it with --quote")
        known = {normalized(quote) for quote in target.quotes}
        fresh = tuple(quote for quote in entry.quotes if normalized(quote) not in known)
        if fresh:
            self._write(replace(target, quotes=target.quotes + fresh))
        return Added(target.id, False)

    def _holder_of(self, kind: str, words: str) -> Entry | None:
        """The entry of this kind whose further evidence holds these words: no file name carries their hash."""
        wanted = normalized(words)
        return next(
            (
                entry
                for entry in self.entries(include_closed=True)
                if entry.kind == kind and any(normalized(quote) == wanted for quote in entry.quotes[1:])
            ),
            None,
        )

    def _near_duplicate(self, entry: Entry) -> Entry | None:
        """An open entry of the same kind, with the same other side, whose words were written the same day."""
        who = normalized(entry.who)
        return next(
            (
                other
                for other in self.entries()
                if other.kind == entry.kind and normalized(other.who) == who and other.at.date() == entry.at.date()
            ),
            None,
        )

    def _write(self, entry: Entry) -> None:
        try:
            self._store.replace(_path(entry.id), _render(entry).encode("utf-8"))
        except StoreError as error:
            raise RadarError(f"the entry {entry.id} could not be written: {error}") from error

    def _each(self) -> list[tuple[str, Entry | None, str | None]]:
        found: list[tuple[str, Entry | None, str | None]] = []
        try:
            paths = [path for path in self._store.list_files(layout.RADAR) if path.endswith(".md")]
        except FileNotFoundError:
            return []
        except StoreError as error:
            raise RadarError(f"the radar could not be read: {error}") from error
        for path in paths:
            name = path.rsplit("/", 1)[-1][: -len(".md")]
            if not is_entry_id(name):
                continue
            try:
                found.append((path, _parse(name, self._store.read_bytes(path).decode("utf-8")), None))
            except FileNotFoundError:
                continue
            except (UnicodeDecodeError, NoteFormatError, StoreError) as error:
                found.append((path, None, f"{path}: {error}"))
        return found


def _path(entry_id: str) -> str:
    if not is_entry_id(entry_id):
        raise UnknownEntryError(f"no radar entry {entry_id}: an id is a kind and twelve hex characters")
    return f"{layout.RADAR}/{entry_id}.md"


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _check(entry: Entry) -> None:
    """The fields a file can hold, and the day that fits the kind."""
    if entry.kind not in KINDS:
        raise ValueError(f"kind is one of {', '.join(KINDS)}, not {entry.kind!r}")
    for name, value in (("text", entry.text), ("who", entry.who), ("source", entry.source)):
        if not value.strip() or "\n" in value or "\r" in value:
            raise ValueError(f"{name} is one non-empty line")
    if entry.topic is not None and (not entry.topic.strip() or "\n" in entry.topic):
        raise ValueError("topic is one non-empty line")
    if entry.at.utcoffset() is None:
        raise ValueError("at carries its offset, like 2026-11-28T14:02:00+01:00")
    if entry.level not in LEVELS:
        raise ValueError(f"level is one of {', '.join(LEVELS)}")
    if entry.level == QUOTED and not entry.quotes:
        raise ValueError("an entry stands on a quote, or on the owner's yes (confirmed)")
    if any(not quote.strip() for quote in entry.quotes):
        raise ValueError("a quote holds words")
    if entry.due is not None and entry.kind != PROMISE:
        raise ValueError("a day it is due is for a promise; a wait has a follow-up day")
    if entry.follow_up is not None and entry.kind != WAIT:
        raise ValueError("a follow-up day is for a wait; a promise has a day it is due")


def _render(entry: Entry) -> str:
    values: dict[str, str | None] = {
        "kind": entry.kind,
        "topic": entry.topic,
        "who": entry.who.strip(),
        "source": entry.source.strip(),
        "at": entry.at.isoformat(timespec="seconds"),
        "level": entry.level,
        "state": entry.state,
        "due": entry.due.isoformat() if entry.due else None,
        "follow_up": entry.follow_up.isoformat() if entry.follow_up else None,
        "task": entry.task,
        "checked": _time_text(entry.checked),
        "closed": _time_text(entry.closed),
        "outcome": entry.outcome,
        "evidence": entry.evidence,
        "evidence_at": _time_text(entry.evidence_at),
    }
    quotes = "\n\n".join("\n".join(_QUOTE_LINE + line for line in quote.strip().split("\n")) for quote in entry.quotes)
    body = f"{entry.text.strip()}\n{quotes}\n" if quotes else f"{entry.text.strip()}\n"
    return Note.new({key: values[key] for key in _ORDER if values[key] is not None}, body).render()  # type: ignore[misc]


def _time_text(value: datetime.datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None


def _parse(entry_id: str, text: str) -> Entry:
    note = Note.parse(text)
    fields = note.frontmatter
    if fields is None:
        raise NoteFormatError("an entry starts with its frontmatter")

    def required(key: str) -> str:
        value = fields.get(key)
        if not value:
            raise NoteFormatError(f"{key} is missing")
        return value

    title, _, rest = note.body.partition("\n")
    entry = Entry(
        id=entry_id,
        kind=required("kind"),
        who=required("who"),
        text=title.strip(),
        source=required("source"),
        at=parse_time(required("at")),
        level=required("level"),
        state=required("state"),
        quotes=_quotes(rest),
        topic=fields.get("topic") or None,
        due=_day(fields.get("due")),
        follow_up=_day(fields.get("follow_up")),
        task=fields.get("task") or None,
        checked=_time(fields.get("checked")),
        closed=_time(fields.get("closed")),
        outcome=fields.get("outcome") or None,
        evidence=fields.get("evidence") or None,
        evidence_at=_time(fields.get("evidence_at")),
    )
    if entry.state not in STATES:
        raise NoteFormatError(f"state is {entry.state!r}; allowed: {', '.join(STATES)}")
    try:
        _check(entry)
    except ValueError as error:
        raise NoteFormatError(str(error)) from error
    return entry


def _quotes(text: str) -> tuple[str, ...]:
    """The quotes below the text: runs of ``> `` lines, apart by empty lines."""
    quotes: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        if line.startswith(_QUOTE_LINE) or line == ">":
            current.append(line[len(_QUOTE_LINE) :])
        elif line.strip() == "":
            if current:
                quotes.append("\n".join(current))
                current = []
        else:
            raise NoteFormatError(f"below its text an entry holds only quotes, each line behind '> ': {line[:80]!r}")
    if current:
        quotes.append("\n".join(current))
    return tuple(quotes)


def _day(text: str | None) -> datetime.date | None:
    if not text:
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError as error:
        raise NoteFormatError(f"a day is written like 2026-12-03, got {text!r}") from error


def _time(text: str | None) -> datetime.datetime | None:
    return parse_time(text) if text else None
