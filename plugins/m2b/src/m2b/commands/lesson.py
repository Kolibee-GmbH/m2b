"""``lesson add``: keep a lesson the owner said in a session, for the next curation run to file.

It reads one JSON object from standard input: ``text`` (the lesson as one sentence), ``kind``
(``knowledge`` or ``action``), optionally ``title``, for an action ``words`` (what a command holds
when the lesson applies), ``unless`` (what keeps it silent) and ``ask`` (Claude Code asks the owner
before the command every time, instead of stopping only the first call of a session), ``replaces``
(the file's name of a standing lesson this one takes the place of, removed when it is filed), and ``for``:
``every project`` (the default) or ``this project``, the repository of the working folder by its
remote. A lesson for this project in a folder without a remote is refused, as is one that is no
lesson; both end with exit 2."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from m2b import kept_lessons, session_remotes
from m2b.commands import Context, UsageError
from m2b.commands.backends import configured_store
from m2b.commands.settings import CLAUDE_CODE_VARIABLE
from m2b.config.machine import load_machine_config
from m2b.config.store_settings import require_store_writable
from m2b.lessons import EVERY_PROJECT, KNOWLEDGE, THIS_PROJECT
from m2b.store.base import Store

ADD = "add"
DROP = "drop"
REWRITE = "rewrite"
INPUT_LENGTH = 8 * 1024


def lesson_command(arguments: argparse.Namespace, context: Context) -> int:
    given = _read_input()
    lesson = _lesson(given, context)
    config = load_machine_config(context.machine)
    store = configured_store(config, context.machine)
    require_store_writable(store)
    try:
        is_new = kept_lessons.keep(store, lesson)
    except kept_lessons.LessonRefusedError as error:
        raise UsageError(str(error)) from error
    where = "every project" if lesson.target == EVERY_PROJECT else f"the repository {lesson.target}"
    instead = "" if lesson.replaces is None else f" in place of {lesson.replaces}"
    print(("Kept" if is_new else "Kept before") + f": a lesson for {where}; the next curation run files it{instead}.")
    return 0


def lesson_drop_command(arguments: argparse.Namespace, context: Context) -> int:
    """The owner drops a lesson that does not work: the next run removes it."""
    store = _owners_store(context, DROP)
    try:
        is_new = kept_lessons.drop(store, arguments.name)
    except kept_lessons.LessonRefusedError as error:
        raise UsageError(str(error)) from error
    print(("Dropped" if is_new else "Dropped before") + f": {arguments.name}; the next curation run removes it.")
    return 0


def lesson_rewrite_command(arguments: argparse.Namespace, context: Context) -> int:
    """The owner asks to word a lesson anew: for a few days a lesson kept with ``replaces`` naming it
    takes its place at the next run."""
    store = _owners_store(context, REWRITE)
    try:
        kept_lessons.permit_rewrite(store, arguments.name, datetime.date.today().isoformat())
    except kept_lessons.LessonRefusedError as error:
        raise UsageError(str(error)) from error
    print(
        f"Rewrite of {arguments.name}: for {kept_lessons.REWRITE_DAYS} days a lesson kept with "
        f'"replaces": "{arguments.name}" takes its place at the next curation run.'
    )
    return 0


def _owners_store(context: Context, verb: str) -> Store:
    """The store for a command that is the owner's word alone. From a session's shell, whose commands
    Claude Code starts with ``CLAUDECODE`` set, it is refused: a session could otherwise remove what it
    was told to. This keeps a session's own shell out; it is no lock against a process that clears the
    variable, as a radar entry's close is none."""
    if context.environ.get(CLAUDE_CODE_VARIABLE):
        raise UsageError(f"m2b lesson {verb} is refused inside Claude Code; run it in a terminal of your own")
    config = load_machine_config(context.machine)
    store = configured_store(config, context.machine)
    require_store_writable(store)
    return store


def _read_input() -> dict[str, object]:
    written = sys.stdin.buffer.read(INPUT_LENGTH + 1)
    try:
        if len(written) > INPUT_LENGTH:
            raise ValueError("longer than a lesson")
        given = json.loads(written.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise UsageError("m2b lesson add reads one JSON object from standard input") from error
    if not isinstance(given, dict):
        raise UsageError("m2b lesson add reads one JSON object from standard input")
    return given


def _lesson(given: dict[str, object], context: Context) -> kept_lessons.KeptLesson:
    text, kind, title = given.get("text"), given.get("kind", KNOWLEDGE), given.get("title", "")
    words, unless, ask, target, replaces = (
        given.get("words", []),
        given.get("unless", []),
        given.get("ask", False),
        given.get("for"),
        given.get("replaces"),
    )
    if replaces is not None and not isinstance(replaces, str):
        raise UsageError("a lesson's replaces names a lesson by its file's name")
    if not isinstance(text, str) or not isinstance(kind, str) or not isinstance(title, str):
        raise UsageError("a lesson gives text, kind and title as text")
    if not _texts(words) or not _texts(unless) or not isinstance(ask, bool):
        raise UsageError("a lesson gives words and unless as lists of text, and ask as true or false")
    if target not in (None, EVERY_PROJECT, THIS_PROJECT):
        raise UsageError(f"a lesson is for {EVERY_PROJECT!r} or {THIS_PROJECT!r}")
    return kept_lessons.KeptLesson(
        title,
        text,
        kind,
        _repository_here(context) if target == THIS_PROJECT else EVERY_PROJECT,
        datetime.date.today().isoformat(),
        tuple(words),  # type: ignore[arg-type]
        tuple(unless),  # type: ignore[arg-type]
        ask,
        replaces=replaces,
    )


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _repository_here(context: Context) -> str:
    folder = Path(os.getcwd())
    try:
        return session_remotes.repository_of(folder, context.environ).addresses[0]
    except session_remotes.RepositoryNotKnownError as error:
        raise UsageError(
            f"a lesson for this project names its repository by its remote, and {folder} has none m2b can read; "
            "nothing was kept"
        ) from error
