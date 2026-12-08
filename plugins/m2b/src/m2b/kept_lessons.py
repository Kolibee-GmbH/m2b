"""A lesson the owner keeps by hand, on its way into ``memory/lessons/``.

"Merk dir als Lehre: ..., wenn du scripts/check startest" in a session is the owner keeping a
lesson, so it needs no proposal and no answer. A client only adds to the store and only the
curation run writes ``memory/``, and no model step may write ``memory/lessons/`` (B261): so the
session's ``m2b lesson add`` writes one file, ``state/core/lessons-kept/<name>.json``, created
exclusively, and the run's harvest, in code, turns each into a lesson file and removes it.

A lesson that does not work is rewritten or dropped the same way, each on the owner's own word: both
commands that give it, ``m2b lesson drop`` and ``m2b lesson rewrite``, are refused from a session's
shell, as a radar entry's close is. A drop writes ``state/core/lessons-dropped/<hash>.json`` naming the
lesson, and the harvest removes the lesson and the file. A rewrite writes a permit,
``state/core/lessons-rewrite/<hash>.json`` with the lesson and the day: for ``REWRITE_DAYS`` a kept
lesson may name it as the lesson it ``replaces``, which the harvest removes once the new one is filed,
and the permit with it. Without a permit ``replaces`` is refused: a session steered by what it read
could otherwise remove any lesson by keeping another. A lesson is named by its file exactly, letter
case too, as the folder lists it.
"""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from m2b.lessons import ACTION, EVERY_PROJECT, KINDS, KNOWLEDGE, Lesson, read_all, render
from m2b.lessons import FOLDER as LESSONS_FOLDER
from m2b.notes.characters import CONTROL, unsafe_characters, without_hidden
from m2b.notes.layout import STATE
from m2b.store.base import Store, StoreError

FOLDER = f"{STATE}/core/lessons-kept"
DROPS_FOLDER = f"{STATE}/core/lessons-dropped"
PERMITS_FOLDER = f"{STATE}/core/lessons-rewrite"
# How many days after the owner's press on rewrite a kept lesson may replace that lesson.
REWRITE_DAYS = 2
# A lesson's file under memory/lessons/, as `replaces`, a drop and a rewrite name it: a file of that
# folder, no folder, not hidden and nothing a command line reads as an option.
_LESSON_NAME = re.compile(r"[^/\\\x00.\-][^/\\\x00]*\.md")
MAX_TEXT = 500
MAX_WORDS = 5
_LINE_BREAK = re.compile("[\r\n\u2028\u2029\x85]")
_NOT_A_SLUG = re.compile(r"[^a-z0-9]+")
MAX_NAME = 40
# German writes these out when the marks are dropped; any other mark is dropped alone (é is e).
# Letters whose stroke or ligature is part of the letter have no mark Unicode splits off, so they
# are written out here too, else they would be hyphens.
_WRITTEN_OUT = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ħ": "h", "\u0131": "i"}
)
_FILE = re.compile(r"[0-9a-f]{12}\.json")


class LessonRefusedError(ValueError):
    """What was given is no lesson; nothing was kept."""


@dataclass(frozen=True)
class KeptLesson:
    title: str
    text: str
    kind: str
    target: str
    day: str
    words: tuple[str, ...] = ()
    unless: tuple[str, ...] = ()
    ask: bool = False
    # The file that states the lesson already, where a reading found it there: the lesson only counts.
    kept_at: str | None = None
    # The standing lesson this one takes the place of, by its file's name: the harvest removes it.
    replaces: str | None = None


@dataclass
class Filed:
    lessons: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # The lessons a kept lesson took the place of, and those the owner dropped, by name.
    replaced: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)


def checked(given: KeptLesson) -> KeptLesson:
    """The lesson as it is kept, or ``LessonRefusedError`` for one that could not be."""
    text, title = " ".join(given.text.split()), " ".join(given.title.split())
    # A text that begins with # would read back as a heading, and the lesson would be lost.
    if not text or len(text) > MAX_TEXT or _LINE_BREAK.search(given.text.strip()) or text.startswith("#"):
        raise LessonRefusedError(f"a lesson is one sentence of at most {MAX_TEXT} characters")
    if given.kind not in KINDS:
        raise LessonRefusedError(f"a lesson's kind is {' or '.join(KINDS)}")
    if given.kind == KNOWLEDGE and given.target != EVERY_PROJECT and given.kept_at is None:
        raise LessonRefusedError(
            "a knowledge lesson for one project belongs in that project's CLAUDE.md: keep it as a fix with m2b fix add"
        )
    words = tuple(word.strip() for word in given.words if word.strip())
    unless = tuple(word.strip() for word in given.unless if word.strip())
    if given.kind == ACTION and not words:
        raise LessonRefusedError("an action lesson names the words a command holds when it applies")
    for word in (*words, *unless):
        if "," in word or "[" in word or "]" in word or _LINE_BREAK.search(word):
            raise LessonRefusedError(f"{word!r} is no word of a command: no comma, bracket or line break")
    # Harvest writes these into memory/, where no model step's check runs: a character that hides or
    # reorders text would read one way to the owner and another to the model.
    for part in (given.text, given.title, *words, *unless, given.kept_at or ""):
        if (
            unsafe_characters(part)
            or CONTROL.sub("", part.replace("\n", "")) != part.replace("\n", "")
            or without_hidden(part) != part
        ):
            raise LessonRefusedError("a lesson holds no character that hides or reorders text or steers a terminal")
    if len(words) > MAX_WORDS or len(unless) > MAX_WORDS:
        raise LessonRefusedError(f"a lesson names at most {MAX_WORDS} words of each kind")
    kept_at = " ".join(given.kept_at.split()) if given.kept_at else None
    if given.replaces is not None and not _LESSON_NAME.fullmatch(given.replaces):
        raise LessonRefusedError(f"replaces names a lesson by its file's name, such as proof.md: {given.replaces!r}")
    return KeptLesson(
        title or text[:60], text, given.kind, given.target, given.day, words, unless, given.ask, kept_at, given.replaces
    )


def keep(store: Store, lesson: KeptLesson) -> bool:
    """Adds the lesson for the next run; False when the same lesson waits already."""
    lesson = checked(lesson)
    if lesson.replaces is not None:
        if not _stands(store, lesson.replaces):
            raise LessonRefusedError(f"replaces names no lesson that stands: {lesson.replaces}")
        if not _permitted(store, lesson.replaces, lesson.day):
            raise LessonRefusedError(
                f"replaces needs the owner's press on rewrite of {lesson.replaces} in the last {REWRITE_DAYS} days: "
                "keep the lesson without replaces, or ask the owner to press rewrite on it in the m2b pane"
            )
    raw = {
        "title": lesson.title,
        "text": lesson.text,
        "kind": lesson.kind,
        "target": lesson.target,
        "day": lesson.day,
        "words": list(lesson.words),
        "unless": list(lesson.unless),
        "ask": lesson.ask,
    }
    if lesson.kept_at is not None:
        raw["kept_at"] = lesson.kept_at
    if lesson.replaces is not None:
        raw["replaces"] = lesson.replaces
    drawn = json.dumps(
        [lesson.text, lesson.kind, lesson.target, raw["words"], raw["unless"], lesson.ask, lesson.kept_at]
        + ([lesson.replaces] if lesson.replaces is not None else []),
        ensure_ascii=False,
    )
    name = hashlib.sha256(drawn.encode("utf-8")).hexdigest()[:12]
    try:
        store.create_exclusive(f"{FOLDER}/{name}.json", (json.dumps(raw, ensure_ascii=False) + "\n").encode("utf-8"))
    except FileExistsError:
        return False
    return True


def drop(store: Store, name: str) -> bool:
    """Asks the next run to remove the standing lesson ``name``; False when that drop waits already."""
    if not _LESSON_NAME.fullmatch(name) or not _stands(store, name):
        raise LessonRefusedError(f"{name!r} names no lesson that stands")
    raw = (json.dumps({"name": name}, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        store.create_exclusive(f"{DROPS_FOLDER}/{_key(name)}.json", raw)
    except FileExistsError:
        return False
    return True


def permit_rewrite(store: Store, name: str, day: str) -> None:
    """The owner's press on rewrite: for ``REWRITE_DAYS`` from ``day`` a kept lesson may replace ``name``."""
    if not _LESSON_NAME.fullmatch(name) or not _stands(store, name):
        raise LessonRefusedError(f"{name!r} names no lesson that stands")
    raw = (json.dumps({"name": name, "day": day}, ensure_ascii=False) + "\n").encode("utf-8")
    store.replace(f"{PERMITS_FOLDER}/{_key(name)}.json", raw)


def _permitted(store: Store, name: str, today: str) -> bool:
    try:
        raw = json.loads(store.read_bytes(f"{PERMITS_FOLDER}/{_key(name)}.json").decode("utf-8"))
        given = datetime.date.fromisoformat(str(raw.get("day")))
        days = (datetime.date.fromisoformat(today) - given).days
    except (OSError, StoreError, ValueError, AttributeError):
        return False
    return raw.get("name") == name and 0 <= days <= REWRITE_DAYS


def _key(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]


def waiting_drops(store: Store) -> list[str]:
    """The lessons a drop waits for the next run to remove, by name; one that cannot be read is left out."""
    return sorted(name for _, name in _drops(store))


def waiting_replaces(store: Store) -> list[str]:
    """The lessons a kept lesson waits to take the place of, by name."""
    found: list[str] = []
    for path in _files(store, FOLDER):
        # Only a lesson the harvest can file waits: one it refuses stays a problem, and replaces nothing.
        try:
            replaces = _read(store, path).replaces
        except (OSError, StoreError, ValueError, KeyError, TypeError):
            continue
        if replaces is not None:
            found.append(replaces)
    return sorted(found)


def _drops(store: Store) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in _files(store, DROPS_FOLDER):
        try:
            name = json.loads(store.read_bytes(path).decode("utf-8")).get("name")
        except (OSError, StoreError, ValueError, AttributeError):
            continue
        if isinstance(name, str) and _LESSON_NAME.fullmatch(name):
            found.append((path, name))
    return found


def _files(store: Store, folder: str) -> list[str]:
    try:
        return sorted(path for path in store.scan(folder).files if _FILE.fullmatch(PurePosixPath(path).name))
    except (OSError, StoreError):
        return []


def _stands(store: Store, name: str) -> bool:
    """Whether the folder lists a lesson's file of exactly that name: a store on a disk that ignores
    letter case would otherwise find proof.md for Proof.md."""
    try:
        return name in {PurePosixPath(path).name for path in store.scan(LESSONS_FOLDER).files}
    except (OSError, StoreError):
        return False


def _file_drops(store: Store, filed: Filed) -> None:
    """Removes each lesson the owner dropped, then its waiting file; one gone meanwhile only clears the file."""
    for path, name in _drops(store):
        try:
            if _stands(store, name):
                store.delete(f"{LESSONS_FOLDER}/{name}")
                filed.dropped.append(name)
            store.delete(path)
        except (OSError, StoreError) as error:
            filed.problems.append(f"the drop of the lesson {name} waits: {error}")


def file_kept(store: Store) -> Filed:
    """Harvest's part: each kept lesson becomes a file under ``memory/lessons/`` and its waiting file
    goes, and a lesson it replaces goes with it; each lesson the owner dropped goes first. One that
    cannot be read or is no lesson stays and is a problem for the review."""
    filed = Filed()
    _file_drops(store, filed)
    try:
        paths = sorted(path for path in store.scan(FOLDER).files if _FILE.fullmatch(PurePosixPath(path).name))
    except (OSError, StoreError) as error:
        filed.problems.append(f"the lessons kept by hand wait for the next run: {error}")
        return filed
    for path in paths:
        try:
            lesson = _read(store, path)
            name = _place(store, lesson)
            # Never one filed in this run, which took a name a drop or an earlier replace freed.
            replaced = lesson.replaces
            if replaced is not None and replaced != name and replaced not in filed.lessons and _stands(store, replaced):
                store.delete(f"{LESSONS_FOLDER}/{replaced}")
                filed.replaced.append(replaced)
            if replaced is not None:
                with contextlib.suppress(FileNotFoundError, StoreError):
                    store.delete(f"{PERMITS_FOLDER}/{_key(replaced)}.json")
            store.delete(path)
        except (OSError, StoreError, ValueError, KeyError, TypeError) as error:
            filed.problems.append(f"a lesson kept by hand ({PurePosixPath(path).name}) waits: {error}")
            continue
        filed.lessons.append(name)
    return filed


def _read(store: Store, path: str) -> KeptLesson:
    raw = json.loads(store.read_bytes(path).decode("utf-8"))
    return checked(
        KeptLesson(
            str(raw["title"]),
            str(raw["text"]),
            str(raw["kind"]),
            str(raw.get("target") or EVERY_PROJECT),
            str(raw["day"]),
            tuple(str(word) for word in raw.get("words", ())),
            tuple(str(word) for word in raw.get("unless", ())),
            raw.get("ask") is True,
            str(raw["kept_at"]) if raw.get("kept_at") is not None else None,
            str(raw["replaces"]) if raw.get("replaces") is not None else None,
        )
    )


def _file_name(title: str) -> str:
    """The name a new lesson's file draws from its title, without ``.md``: ``Über Prüfungen`` is
    ``ueber-pruefungen``. Umlauts are written out, ß is ss (``casefold`` does that), a letter with
    another mark loses the mark, anything else between letters is one hyphen. A name longer than
    ``MAX_NAME`` ends at the last whole word before it, one long word at the limit. A title with nothing
    left of a to z or 0 to 9 is ``lesson``. Only new files are named here: a lesson that stands keeps the
    name it has, whatever this function made of its title then."""
    folded = unicodedata.normalize("NFC", title).casefold().translate(_WRITTEN_OUT)
    plain = "".join(c for c in unicodedata.normalize("NFKD", folded) if not unicodedata.combining(c))
    slug = _NOT_A_SLUG.sub("-", plain).strip("-")
    if len(slug) > MAX_NAME:
        cut = slug[: MAX_NAME + 1]
        slug = cut[: cut.rfind("-")] if "-" in cut else slug[:MAX_NAME]
    return slug or "lesson"


def _place(store: Store, lesson: KeptLesson) -> str:
    """Writes the lesson under a name drawn from its title; a name taken by another lesson gets a number.
    A lesson that stands already, kept on another day, is not written twice."""
    wanted = (lesson.text, lesson.kind, lesson.target, lesson.words, lesson.unless, lesson.ask, lesson.kept_at)
    for standing in read_all(store):
        held = (standing.text, standing.kind, standing.target, standing.words, standing.unless, standing.ask)
        if (*held, standing.kept_at) == wanted:
            return standing.name
    slug = _file_name(lesson.title)
    for number in range(1, 100):
        name = f"{slug}.md" if number == 1 else f"{slug}-{number}.md"
        text = render(
            Lesson(
                name,
                lesson.text,
                lesson.kind,
                lesson.target,
                lesson.day,
                lesson.kept_at,
                lesson.words,
                lesson.unless,
                lesson.ask,
            ),
            lesson.title,
            [],
        ).encode("utf-8")
        try:
            store.create_exclusive(f"{LESSONS_FOLDER}/{name}", text)
        except FileExistsError:
            if store.read_bytes(f"{LESSONS_FOLDER}/{name}") == text:
                return name
            continue
        return name
    raise ValueError(f"no free name for the lesson {slug}")
