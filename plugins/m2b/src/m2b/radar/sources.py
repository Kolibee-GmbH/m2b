"""The radar's sources: the owner's list in ``radar/sources.md`` and how far each was read.

The list is text the owner writes, one ``## `` heading per source, and below it how a session
reads that source with its own tools, where the owner's outgoing messages are and what is noise.
m2b names no service; it takes from the list only the headings, each as a slug, and whether a
source has an outgoing side. A source has one unless its section says ``Outgoing: none``: where
nothing is said, an answer the owner sent there has to be looked for before anything is his to
answer.

How far a source was read lies beside the list, one file per source,
``radar/checked/<slug>.json``: ``read_until``, the time up to which the source was read, and
``outgoing_until``, the time up to which the owner's own messages in it were read. Each is the
time of the reading, not of the last message found: a source with nothing new, read today, was
read until today. Both only move forward. Beside them ``more``, how many items the reading left for
the next one, and ``failed``, why the last attempt could not read the source; the driver of a sweep
reads both to know whether another run is needed.

A window a reading could not read (a search that returned fewer messages than there were, a part a
tool could not open) is kept beside the cursor as a gap, ``gaps``: its start, its end and why. It
stays until that window is read again or the owner dismisses it (``m2b radar checked --gap-done``,
the same two times); a reading of another window, or the cursor moving on, leaves it.

A sweep reads a source from its cursor; one never read it reads from ``FIRST_LOOK_DAYS`` back
(``read_from``), and the owner's own messages in it from their own cursor, else from that day back
or the source's own start, whichever is earlier (``outgoing_from``): an answer sent before the
source's cursor still ends an ask, however long the source rested.
Where a month holds more than a run reads, the cursor moves to the last item read and ``more`` says
how many wait, so the runs that follow catch up.

A source whose section says ``Off: yes`` is kept with its text and not read: it is ``refused``,
with ``turned off`` as the reason, so a sweep leaves it and its tools. The settings turn a source off
and on by that line alone (``turned``): off writes it below the heading, on removes every such line of
that section, and nothing else of the list changes, as the owner wrote it.

Four sources need no list: the sessions, the tasks and the pull requests, which code reads, and the
captures of the inbox, from which the filing adds with `m2b radar add --capture`.

A source names the tools of a connector it is read with on a line ``Tools:``; a sweep that runs
unattended gets those and no others (Read, Glob and Grep it has anyway). Such a sweep reads mail and
chat anyone can write, so every name is checked before it is given: a wildcard would let in a
tool nobody looked at, a tool that is not a connector's (``Bash``, ``WebFetch``) reaches beyond
reading a source, and a tool whose name says it sends, posts, replies, forwards, drafts, creates,
updates, moves, deletes, archives, uploads, shares, invites or reacts writes in the owner's name.
Trashing, marking, labelling, renaming, answering an invitation and setting an auto-reply are
writing too, and a word that begins with a verb of four letters or more counts (``sendmail``). One
such name leaves the whole source unread, with why: a source half read would look read. The check
goes by the words of a name, so it holds for any service, and it errs on the side of refusing: it
refuses ``sharepoint_search`` for its "share", and ``list_drafts``, since a sweep has no reason to read
a draft that was never sent. A refusal only leaves a source unread and names the word; a writing tool
let through would act in the owner's name. A writing tool with a harmless name is beyond any list,
which is why every tool is named and none comes by a pattern.

A source with no line ``Tools:`` is read with Read, Glob and Grep alone. Where its text names a
connector's tool, or its last reading failed on one, it says so in m2b's words (``tools_missing``): a
sweep that runs unattended is refused every other tool, and Claude Code's refusal names the tool and
not the line that would let it in. A failure that names no connector's tool, such as a folder that
cannot be opened, is no sign of a missing line and says nothing of tools.
"""

from __future__ import annotations

import dataclasses
import datetime
import json
import re
import unicodedata
from dataclasses import dataclass

from m2b.notes import layout
from m2b.notes.frontmatter import NoteFormatError, parse_time
from m2b.store.base import Store, StoreError

SOURCES_FILE = f"{layout.RADAR}/sources.md"
# How far back a sweep reads a source it never read: a month of mail and chat holds what is still open.
FIRST_LOOK_DAYS = 30
CHECKED_FOLDER = f"{layout.RADAR}/checked"
# `capture`: a capture of the inbox the filing read, for an entry ingest adds with `m2b radar add --capture`.
BUILT_IN = ("session", "tasks", "github", "capture")

_HEADING = re.compile(r"## +(?P<name>\S.*?)\s*\Z")
_NO_OUTGOING = re.compile(r"\s*outgoing\s*:\s*none\s*\Z", re.IGNORECASE)
_OFF = re.compile(r"\s*off\s*:\s*yes\s*\Z", re.IGNORECASE)
TURNED_OFF = "turned off"
_TOOLS_LINE = re.compile(r"\s*tools\s*:(?P<names>.*)\Z", re.IGNORECASE)
_TOOL_NAME_PARTS = re.compile(r"[\s,`'\"]+")
# A connector's tool as Claude Code names it: mcp__<server>__<tool>.
_CONNECTOR_TOOL = re.compile(r"mcp__[A-Za-z0-9_.-]+?__(?P<tool>[A-Za-z0-9_.-]+)\Z")
_WILDCARD = re.compile(r"[*?\[\]]")
_WORD = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])")
WRITING_VERBS = (
    "send", "post", "reply", "forward", "draft", "create", "update", "move", "delete", "archive",
    "upload", "share", "invite", "react", "trash", "mark", "label", "modify", "remove", "rename",
    "respond", "copy", "set", "add", "edit", "write", "accept", "decline", "apply",
)  # fmt: skip
# A verb this long is also refused at the start of a longer word (``sendmail``, ``replyall``); a shorter
# one would refuse ``address`` or ``settings``.
PREFIX_LENGTH = 4


class SourcesError(Exception):
    """The list of sources or a cursor could not be read or written."""


@dataclass(frozen=True)
class Source:
    slug: str
    name: str
    text: str
    outgoing: bool
    # The tools its line ``Tools:`` names, and why the source is not read where one of them is refused.
    tools: tuple[str, ...] = ()
    refused: str | None = None
    # ``Off: yes``: kept and not read; ``refused`` then says ``turned off``.
    off: bool = False


@dataclass(frozen=True)
class Gap:
    """A window of a source a reading could not read, and why."""

    start: datetime.datetime
    until: datetime.datetime
    reason: str


@dataclass(frozen=True)
class Cursor:
    read_until: datetime.datetime | None = None
    outgoing_until: datetime.datetime | None = None
    # How many items the last reading left for the next (0: read to its moment), and why the last
    # attempt could not read the source at all, which a later reading clears.
    more: int = 0
    failed: str | None = None
    gaps: tuple[Gap, ...] = ()


def slug(name: str) -> str:
    """The heading as a source's name: lower case letters and digits of any script, a dash for the rest."""
    return re.sub(r"[\W_]+", "-", unicodedata.normalize("NFKC", name).casefold()).strip("-")


def parse_sources(text: str) -> tuple[list[Source], list[str]]:
    """The sources a list names, in its order, and the headings left out: one that gives no name,
    and one that gives the name of a heading above it."""
    sources: list[Source] = []
    dropped: list[str] = []
    current: tuple[str, list[str]] | None = None

    def close() -> None:
        if current is None:
            return
        name, lines = current
        key = slug(name)
        if not key or key in {source.slug for source in sources}:
            dropped.append(name)
            return
        body = "\n".join(lines).strip()
        outgoing = not any(_NO_OUTGOING.match(line) for line in lines)
        tools = _tools_named(lines)
        off = any(_OFF.match(line) for line in lines)
        refused = TURNED_OFF if off else tools_refusal(tools)
        sources.append(Source(key, name, body, outgoing, tools, refused, off))

    for line in text.split("\n"):
        heading = _HEADING.match(line.rstrip("\r"))
        if heading:
            close()
            current = (heading.group("name"), [])
        elif line.startswith("# "):
            close()
            current = None
        elif current is not None:
            current[1].append(line.rstrip("\r"))
    close()
    return sources, dropped


def tools_refusal(tools: tuple[str, ...]) -> str | None:
    """Why a source whose line ``Tools:`` names these cannot be read by an unattended sweep, or None."""
    for tool in tools:
        if _WILDCARD.search(tool):
            return f"Tools: names {tool!r}, a wildcard; name every tool the source is read with"
        connector_tool = _CONNECTOR_TOOL.match(tool)
        if connector_tool is None:
            return (
                f"Tools: names {tool!r}, which is no tool of a connector (mcp__<server>__<tool>); "
                "a sweep reads files with Read, Glob and Grep anyway"
            )
        word = _writing_word(connector_tool.group("tool"))
        if word is not None:
            return f"Tools: names {tool!r}, a tool that writes ({word!r}); a sweep only reads"
    return None


TOOLS_MISSING = (
    "names no tools: a sweep that runs on its own reads it with Read, Glob and Grep alone; "
    f"add a line Tools: to {SOURCES_FILE} with the tools of the connector it is read with"
)
# A connector's tool named anywhere in a source's text, as the sessions that write the list name them.
_CONNECTOR_NAMED = re.compile(r"\bmcp__[A-Za-z0-9_.-]+?__[A-Za-z0-9_.-]+")


def tools_missing(source: Source, cursor: Cursor | None) -> str | None:
    """Why a source that names no tools may not be read by an unattended sweep, or None: its text
    names a connector's tool, or its last reading failed on one, as Claude Code's refusal names it."""
    if source.tools or source.refused is not None:
        return None
    failed_on_tool = cursor is not None and cursor.failed is not None and _CONNECTOR_NAMED.search(cursor.failed)
    return TOOLS_MISSING if failed_on_tool or _CONNECTOR_NAMED.search(source.text) else None


def _tools_named(lines: list[str]) -> tuple[str, ...]:
    names: list[str] = []
    for line in lines:
        found = _TOOLS_LINE.match(line)
        if found:
            names += [name for name in _TOOL_NAME_PARTS.split(found.group("names")) if name]
    return tuple(dict.fromkeys(names))


def _writing_word(tool: str) -> str | None:
    """The word of a tool's name that is a writing verb in one of its forms (``drafts``, ``reaction``)."""
    for part in re.split(r"[_.-]+", tool):
        for match in _WORD.finditer(part):
            word = match.group(0).lower()
            if _writes(word) or (word.startswith("un") and _writes(word[2:])):
                return word
    return None


def _forms(verb: str) -> set[str]:
    forms = {verb, f"{verb}s", f"{verb}es", f"{verb}ed", f"{verb}d", f"{verb}ing", f"{verb}ion", f"{verb}ions"}
    if verb.endswith("e"):
        stem = verb[:-1]
        forms |= {f"{stem}ing", f"{stem}ion", f"{stem}ions", f"{stem}ation", f"{stem}ations"}
    if verb.endswith("y"):
        stem = verb[:-1]
        forms |= {f"{stem}ies", f"{stem}ied"}
    return forms


def _writes(word: str) -> bool:
    return word in _WRITING_FORMS or any(word.startswith(verb) for verb in WRITING_VERBS if len(verb) >= PREFIX_LENGTH)


def turned(text: str, source_slug: str, on: bool) -> str | None:
    """The list with the source ``source_slug`` turned on or off by its lines ``Off: yes`` and nothing
    else changed; the list as it is where the source already is so, None where it names no such source.

    The source is the first heading with that name, as ``parse_sources`` reads it; its section ends at
    the next heading or a line ``# ``. Off writes the line right below the heading, with the heading's
    own line ending. An empty name names no source: a heading that gives none is no source.
    """
    if not source_slug:
        return None
    lines = text.split("\n")
    start = next(
        (
            at
            for at, line in enumerate(lines)
            if (heading := _HEADING.match(line.rstrip("\r"))) and slug(heading.group("name")) == source_slug
        ),
        None,
    )
    if start is None:
        return None
    end = next(
        (
            at
            for at in range(start + 1, len(lines))
            if _HEADING.match(lines[at].rstrip("\r")) or lines[at].startswith("# ")
        ),
        len(lines),
    )
    section = lines[start + 1 : end]
    is_off = any(_OFF.match(line) for line in section)
    if is_off != on:
        return text
    if on:
        section = [line for line in section if not _OFF.match(line)]
    else:
        section = [f"Off: yes{chr(13) if lines[start].endswith(chr(13)) else ''}", *section]
    return "\n".join([*lines[: start + 1], *section, *lines[end:]])


_WRITING_FORMS = frozenset(form for verb in WRITING_VERBS for form in _forms(verb))


class Sources:
    def __init__(self, store: Store) -> None:
        self._store = store

    def listed(self) -> list[Source] | None:
        """The sources the owner's list names, or None where there is no list."""
        try:
            text = self._store.read_bytes(SOURCES_FILE).decode("utf-8")
        except FileNotFoundError:
            return None
        except (StoreError, UnicodeDecodeError) as error:
            raise SourcesError(f"{SOURCES_FILE} could not be read: {error}") from error
        return parse_sources(text)[0]

    def problems(self) -> list[str]:
        """What the list and the cursors hold that no source can be read from: a heading left out,
        and a sync service's conflict copy of the list or of a cursor."""
        try:
            text = self._store.read_bytes(SOURCES_FILE).decode("utf-8")
        except FileNotFoundError:
            text = ""
        except (StoreError, UnicodeDecodeError) as error:
            raise SourcesError(f"{SOURCES_FILE} could not be read: {error}") from error
        found = [
            f"{SOURCES_FILE}: the heading {name!r} gives no name, or the name of a heading above it; "
            "it is no source until it is renamed"
            for name in parse_sources(text)[1]
        ]
        try:
            copies = self._store.conflict_copies(layout.RADAR)
        except StoreError as error:
            raise SourcesError(f"the radar could not be read: {error}") from error
        for copy in copies:
            if copy.original == SOURCES_FILE or copy.original.startswith(f"{CHECKED_FOLDER}/"):
                found.append(
                    f"{copy.path} is a conflict copy of {copy.original}; "
                    "keep what holds in that file and remove the copy"
                )
        return found

    def known(self) -> list[str]:
        """Every name an entry's source can have: the list's slugs, then the built-in sources."""
        return [source.slug for source in self.listed() or []] + list(BUILT_IN)

    def cursor(self, source_slug: str) -> Cursor:
        path = _cursor_path(source_slug)
        try:
            data = json.loads(self._store.read_bytes(path).decode("utf-8"))
        except FileNotFoundError:
            return Cursor()
        except (StoreError, UnicodeDecodeError, ValueError) as error:
            raise SourcesError(f"{path} could not be read: {error}") from error
        if not isinstance(data, dict):
            raise SourcesError(f"{path} holds no cursor")
        more = data.get("more")
        failed = data.get("failed")
        return Cursor(
            _time(data.get("read_until"), path),
            _time(data.get("outgoing_until"), path),
            more if isinstance(more, int) and more > 0 else 0,
            failed if isinstance(failed, str) and failed else None,
            _gaps(data.get("gaps"), path),
        )

    def check(
        self,
        source_slug: str,
        until: datetime.datetime,
        outgoing_until: datetime.datetime | None = None,
        more: int = 0,
    ) -> tuple[Cursor, list[str]]:
        """Moves the cursor of a listed source forward and answers it, with what stayed because it was later already."""
        self.require_listed(source_slug)
        before = self.cursor(source_slug)
        stayed: list[str] = []
        read_until = _later(before.read_until, until, "read_until", stayed)
        outgoing = before.outgoing_until
        if outgoing_until is not None:
            outgoing = _later(before.outgoing_until, outgoing_until, "outgoing_until", stayed)
        after = Cursor(read_until, outgoing, more, None, before.gaps)
        self._write(source_slug, after)
        return after, stayed

    def fail(self, source_slug: str, reason: str) -> Cursor:
        """Notes why a listed source could not be read; its times stay where they were."""
        self.require_listed(source_slug)
        before = self.cursor(source_slug)
        reason = " ".join(reason.split()) or "no reason"
        after = Cursor(before.read_until, before.outgoing_until, before.more, reason, before.gaps)
        self._write(source_slug, after)
        return after

    def gap(self, source_slug: str, start: datetime.datetime, until: datetime.datetime, reason: str) -> Cursor:
        """Keeps a window a reading could not read beside the cursor, once; the times stay."""
        self.require_listed(source_slug)
        if until <= start:
            raise ValueError("a gap's start is before its end")
        reason = " ".join(reason.split())
        if not reason:
            raise ValueError("a gap says why with --reason")
        before = self.cursor(source_slug)
        kept = [gap for gap in before.gaps if (gap.start, gap.until) != (start, until)]
        after = dataclasses.replace(before, gaps=(*kept, Gap(start, until, reason)))
        self._write(source_slug, after)
        return after

    def gap_done(self, source_slug: str, start: datetime.datetime, until: datetime.datetime) -> Cursor:
        """Removes the gap of exactly this window: it was read again, or the owner dismisses it."""
        self.require_listed(source_slug)
        before = self.cursor(source_slug)
        after = dataclasses.replace(
            before, gaps=tuple(gap for gap in before.gaps if (gap.start, gap.until) != (start, until))
        )
        if after.gaps == before.gaps:
            raise ValueError(
                f"{source_slug} has no gap from {_text(start)} to {_text(until)}; m2b radar names its gaps"
            )
        self._write(source_slug, after)
        return after

    def turn(self, source_slug: str, on: bool) -> None:
        """Turns the source on or off in the owner's list (``turned``); a list that names no such source
        is a ValueError, and the list is written only where it changes."""
        try:
            text = self._store.read_bytes(SOURCES_FILE).decode("utf-8")
        except FileNotFoundError:
            text = ""
        except (StoreError, UnicodeDecodeError) as error:
            raise SourcesError(f"{SOURCES_FILE} could not be read: {error}") from error
        changed = turned(text, source_slug, on)
        if changed is None:
            self.require_listed(source_slug)
            raise ValueError(f"{SOURCES_FILE} names no source {source_slug!r}")
        if changed == text:
            return
        try:
            self._store.replace(SOURCES_FILE, changed.encode("utf-8"))
        except StoreError as error:
            raise SourcesError(f"{SOURCES_FILE} could not be written: {error}") from error

    def require_listed(self, source_slug: str) -> None:
        listed = self.listed() or []
        if source_slug not in {source.slug for source in listed}:
            names = ", ".join(source.slug for source in listed) or "none"
            raise ValueError(f"{SOURCES_FILE} names no source {source_slug!r}; it names {names}")

    def _write(self, source_slug: str, cursor: Cursor) -> None:
        payload = {
            "read_until": _text(cursor.read_until),
            "outgoing_until": _text(cursor.outgoing_until),
            "more": cursor.more,
            "failed": cursor.failed,
            "gaps": [
                {"from": _text(gap.start), "until": _text(gap.until), "reason": gap.reason} for gap in cursor.gaps
            ],
        }
        try:
            self._store.replace(_cursor_path(source_slug), (json.dumps(payload, indent=2) + "\n").encode("utf-8"))
        except StoreError as error:
            raise SourcesError(f"the cursor of {source_slug} could not be written: {error}") from error

    def check_all(
        self,
        source_slugs: list[str],
        until: datetime.datetime,
        outgoing_until: datetime.datetime | None = None,
        more: int = 0,
    ) -> list[tuple[str, list[str]]]:
        """Moves the cursors of several listed sources to the same times, each with what stayed. A
        source the list does not name, or a cursor that cannot be read, moves none of them."""
        listed = {source.slug for source in self.listed() or []}
        unknown = [name for name in source_slugs if name not in listed]
        if unknown:
            names = ", ".join(sorted(listed)) or "none"
            raise ValueError(f"{SOURCES_FILE} names no source {', '.join(unknown)}; it names {names}; nothing moved")
        named = list(dict.fromkeys(source_slugs))
        for name in named:
            self.cursor(name)
        return [(name, self.check(name, until, outgoing_until, more)[1]) for name in named]


def _cursor_path(source_slug: str) -> str:
    return f"{CHECKED_FOLDER}/{source_slug}.json"


def _later(
    before: datetime.datetime | None, given: datetime.datetime, name: str, stayed: list[str]
) -> datetime.datetime:
    if before is not None and given < before:
        stayed.append(f"{name} stays at {_text(before)}")
        return before
    return given


def _time(value: object, path: str) -> datetime.datetime | None:
    """A time of a cursor file, which carries its offset: one without could not be compared with an entry's."""
    if value is None or value == "":
        return None
    try:
        parsed = parse_time(value) if isinstance(value, str) else None
    except NoteFormatError as error:
        raise SourcesError(f"{path} holds a time that cannot be read: {error}") from error
    if parsed is None or parsed.utcoffset() is None:
        raise SourcesError(f"{path} holds {value!r}, not a time with its offset like 2026-11-29T18:00:00+01:00")
    return parsed


def _gaps(value: object, path: str) -> tuple[Gap, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise SourcesError(f"{path} holds gaps that are no list")
    found = []
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("reason"), str):
            raise SourcesError(f"{path} holds a gap without its window and reason")
        start, until = _time(item.get("from"), path), _time(item.get("until"), path)
        if start is None or until is None:
            raise SourcesError(f"{path} holds a gap without its window and reason")
        found.append(Gap(start, until, item["reason"]))
    return tuple(found)


def _text(value: datetime.datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value is not None else None
