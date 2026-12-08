"""What a sweep run found but could not file, waiting for the owner's yes: ``radar/pending/``.

A sweep runs unattended, so what its tool refuses would be said in an answer nobody reads. In a
sweep run the tool puts it here instead:

- words that stand only in Claude's own answer (``CLAUDES_OWN``), which give no entry on their own;
- an item the run was unsure of and called with ``unsure`` (``UNSURE``), its words not checked;
- an entry past the limit of entries a session adds (``PAST_LIMIT``);
- an item whose text, other side or words hold what looks like a credential (``CREDENTIAL``): it
  keeps only its source and when the message was written, so the owner can look at it there, and
  nothing of what it said.

Each item is one file ``radar/pending/<id>.json``; its id is the first twelve hex characters of a
hash of its source, its time and its words (for a credential, its source and time alone), so the
same message found again is the same item. The owner answers in the tab `Cockpit` or with
``m2b radar pending keep`` and ``drop``: ``keep`` files the entry as ``confirmed``, with the words
as its quote; ``drop`` removes it. Either way ``<id>.answered`` stays, a line with the answer and
its time and nothing the message said, so an item the owner answered never comes back.
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json
from dataclasses import dataclass

from m2b.notes import layout
from m2b.notes.frontmatter import NoteFormatError, parse_time
from m2b.radar.entries import Entry, Radar
from m2b.store.base import Store, StoreError

FOLDER = f"{layout.RADAR}/pending"
CLAUDES_OWN = "the words stand only in Claude's answer in the sweep"
UNSURE = "the sweep was unsure whether it is an entry"
PAST_LIMIT = "past the limit of entries one session adds"
CREDENTIAL = "the message held what looks like a credential; only where and when it was written is kept"
KEPT, DROPPED = "kept", "dropped"
ID_LENGTH = 12


class PendingError(Exception):
    """The list could not be read or written, or an item cannot be answered as asked."""


class UnknownItemError(PendingError):
    pass


@dataclass(frozen=True)
class Item:
    id: str
    source: str
    at: datetime.datetime
    why: str
    found: datetime.datetime
    # None for an item kept for a credential near it: nothing the message said is kept.
    kind: str | None = None
    who: str | None = None
    text: str | None = None
    words: str | None = None
    topic: str | None = None
    due: datetime.date | None = None
    follow_up: datetime.date | None = None

    def as_json(self) -> dict[str, object]:
        return {
            "id": self.id,
            "kind": self.kind,
            "who": self.who,
            "text": self.text,
            "source": self.source,
            "at": self.at.isoformat(),
            "words": self.words,
            "topic": self.topic,
            "due": self.due.isoformat() if self.due else None,
            "follow_up": self.follow_up.isoformat() if self.follow_up else None,
            "why": self.why,
            "found": self.found.isoformat(),
        }


def item_id(source: str, at: datetime.datetime, words: str | None) -> str:
    key = "\n".join((source, at.isoformat(), " ".join((words or "").split())))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:ID_LENGTH]


def is_item_id(text: str) -> bool:
    return len(text) == ID_LENGTH and all(character in "0123456789abcdef" for character in text)


@dataclass(frozen=True)
class Held:
    id: str
    # True where the owner answered this item before: nothing was written.
    answered: bool


class Pending:
    def __init__(self, store: Store) -> None:
        self._store = store

    def knows(self, item_id: str) -> bool:
        """Whether the item waits already or the owner answered it."""
        return self._store.exists(_path(item_id)) or self._store.exists(_answered_path(item_id))

    def hold(self, item: Item) -> Held:
        """Writes the item unless it waits already or the owner answered it before."""
        if self._store.exists(_answered_path(item.id)):
            return Held(item.id, True)
        if not self._store.exists(_path(item.id)):
            try:
                self._store.replace(_path(item.id), _encode(item.as_json()))
            except (OSError, StoreError) as error:
                raise PendingError(f"the pending item could not be written: {error}") from error
        return Held(item.id, False)

    def items(self) -> list[Item]:
        """Every item that waits, oldest message first; a file that cannot be read is left out."""
        try:
            paths = [path for path in self._store.list_files(FOLDER) if path.endswith(".json")]
        except FileNotFoundError:
            return []
        except StoreError as error:
            raise PendingError(f"the pending list could not be read: {error}") from error
        found = []
        for path in paths:
            name = path.rsplit("/", 1)[-1][: -len(".json")]
            if not is_item_id(name):
                continue
            try:
                found.append(_parse(name, self._store.read_bytes(path)))
            except (FileNotFoundError, PendingError, StoreError):
                # Evicted to the cloud or broken: the next read finds it, the others are shown now.
                continue
        return sorted(found, key=lambda item: (item.at, item.id))

    def get(self, item_id: str) -> Item:
        if not is_item_id(item_id):
            raise UnknownItemError(f"no pending item {item_id}: an id is twelve hex characters")
        try:
            return _parse(item_id, self._store.read_bytes(_path(item_id)))
        except FileNotFoundError as error:
            raise UnknownItemError(f"no pending item {item_id}") from error

    def keep(self, item_id: str, now: datetime.datetime) -> str:
        """Files the item as a ``confirmed`` entry with its words as the quote; the entry's id."""
        item = self.get(item_id)
        if item.kind is None or item.who is None or item.text is None or item.words is None:
            raise PendingError(
                f"pending item {item_id} keeps no words to file, as a credential stood near them; "
                "look at the message in its source and add the entry yourself, then drop this item"
            )
        entry = Entry(
            id="",
            kind=item.kind,
            who=item.who,
            text=item.text,
            source=item.source,
            at=item.at,
            level="confirmed",
            quotes=(item.words,),
            topic=item.topic,
            due=item.due,
            follow_up=item.follow_up,
        )
        added = Radar(self._store).add(entry, new=True)
        self._answer(item_id, KEPT, now, added.id)
        return added.id

    def drop(self, item_id: str, now: datetime.datetime) -> None:
        self.get(item_id)
        self._answer(item_id, DROPPED, now, None)

    def _answer(self, item_id: str, answer: str, now: datetime.datetime, entry_id: str | None) -> None:
        line = " ".join(part for part in (answer, now.isoformat(timespec="seconds"), entry_id) if part) + "\n"
        try:
            self._store.replace(_answered_path(item_id), line.encode("utf-8"))
            self._store.delete(_path(item_id))
        except (OSError, StoreError) as error:
            raise PendingError(f"pending item {item_id} could not be answered: {error}") from error


def _path(item_id: str) -> str:
    return f"{FOLDER}/{item_id}.json"


def _answered_path(item_id: str) -> str:
    return f"{FOLDER}/{item_id}.answered"


def _encode(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _parse(item_id: str, raw: bytes) -> Item:
    try:
        data = json.loads(raw.decode("utf-8"))
        item = Item(
            id=item_id,
            source=str(data["source"]),
            at=parse_time(str(data["at"])),
            why=str(data["why"]),
            found=parse_time(str(data["found"])),
        )
        return dataclasses.replace(
            item,
            kind=_text(data.get("kind")),
            who=_text(data.get("who")),
            text=_text(data.get("text")),
            words=_text(data.get("words")),
            topic=_text(data.get("topic")),
            due=_day(data.get("due")),
            follow_up=_day(data.get("follow_up")),
        )
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, NoteFormatError) as error:
        raise PendingError(f"{_path(item_id)} cannot be read: {error}") from error


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _day(value: object) -> datetime.date | None:
    return datetime.date.fromisoformat(value) if isinstance(value, str) and value else None
