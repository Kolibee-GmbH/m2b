"""The ``m2b`` command: argument parsing and exit codes, nothing else.

Exit codes: 0 success, including "nothing to do"; 1 the command ran and found a problem the
user must act on; 2 usage or configuration error; 3 a backend could not be reached; 4 a capture
could not be written, so nothing was saved. Hook commands always exit 0. The handlers live in
``m2b.commands``.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any, TextIO

from m2b import hooks, launcher
from m2b.calendar.base import (
    CalendarChoiceError,
    CalendarError,
    CalendarUnreachableError,
    EventMismatchError,
)
from m2b.capture import NotSavedError
from m2b.commands import Context, ProblemError, UsageError, settings, store, tasks
from m2b.commands import addons as addons_commands
from m2b.commands import band as band_commands
from m2b.commands import calendar as calendar_commands
from m2b.commands import candidates as candidate_commands
from m2b.commands import capture as capture_commands
from m2b.commands import cockpit as cockpit_commands
from m2b.commands import curate as curate_commands
from m2b.commands import distillate as distillate_commands
from m2b.commands import doctor as doctor_command
from m2b.commands import fixes as fix_commands
from m2b.commands import ingest as ingest_commands
from m2b.commands import launcher as launcher_commands
from m2b.commands import lesson as lesson_commands
from m2b.commands import lint as lint_commands
from m2b.commands import proposals as proposals_commands
from m2b.commands import radar as radar_commands
from m2b.commands import rediscover as rediscover_commands
from m2b.commands import refresh as refresh_commands
from m2b.commands import search as search_commands
from m2b.commands import setup as setup_commands
from m2b.commands import source as source_commands
from m2b.commands import status as status_commands
from m2b.commands import todos as todos_commands
from m2b.config.errors import ConfigError, NotSetUpError, StoreUnreachableError
from m2b.config.machine import MachineConfig, load_machine_config
from m2b.curate import model, report
from m2b.curate.take_over import RunInProgressError
from m2b.hook_input import HookInput, read_hook_input
from m2b.notes.frontmatter import NoteFormatError
from m2b.paths import MachinePaths, machine_paths
from m2b.radar.entries import RadarError
from m2b.store.base import StoreError, UnsupportedStoreError
from m2b.tasks import markers
from m2b.tasks.base import (
    TasksError,
    TaskStateError,
    TasksUnreachableError,
    UnconfirmedTaskError,
    UnknownTaskError,
)

EXIT_OK = 0
EXIT_PROBLEM = 1
EXIT_USAGE = 2
EXIT_UNREACHABLE = 3
EXIT_NOT_SAVED = 4

Hook = Callable[[MachineConfig, MachinePaths, Mapping[str, str], HookInput], None]
Handler = Callable[[argparse.Namespace, Context], int]

# Session-start hooks by name.
HOOKS: Mapping[str, Hook] = {
    "distillate": hooks.distillate,
    "start-notes": hooks.start_notes,
    "cockpit": hooks.cockpit,
    "nudge": hooks.nudge,
    "launcher": hooks.launcher_hook,
}
# Set on the curation run's model runs: hooks run in ``claude -p`` too, and without it a model step
# would load the distillate again or start a second run.
CURATION_RUN_VARIABLE = model.CURATION_RUN_VARIABLE

# Most specific first: the first matching class decides the exit code.
_EXIT_CODES: tuple[tuple[type[BaseException], int], ...] = (
    (NotSavedError, EXIT_NOT_SAVED),
    (UsageError, EXIT_USAGE),
    (ConfigError, EXIT_USAGE),
    (UnsupportedStoreError, EXIT_USAGE),
    (model.FenceError, EXIT_USAGE),
    (report.NoRunError, EXIT_USAGE),
    (report.FindingError, EXIT_USAGE),
    (ProblemError, EXIT_PROBLEM),
    (RunInProgressError, EXIT_PROBLEM),
    (UnknownTaskError, EXIT_PROBLEM),
    (RadarError, EXIT_PROBLEM),
    (TaskStateError, EXIT_PROBLEM),
    (UnconfirmedTaskError, EXIT_PROBLEM),
    (NoteFormatError, EXIT_PROBLEM),
    (CalendarChoiceError, EXIT_PROBLEM),
    (EventMismatchError, EXIT_PROBLEM),
    (StoreUnreachableError, EXIT_UNREACHABLE),
    (StoreError, EXIT_UNREACHABLE),
    (TasksUnreachableError, EXIT_UNREACHABLE),
    (TasksError, EXIT_UNREACHABLE),
    (CalendarUnreachableError, EXIT_UNREACHABLE),
    (CalendarError, EXIT_UNREACHABLE),
    (model.ModelUnreachableError, EXIT_UNREACHABLE),
)
_HANDLED = tuple(error_type for error_type, _ in _EXIT_CODES)


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None, stdin: TextIO | None = None
) -> int:
    """``stdin`` carries a hook's input; run from the command line (no ``argv``), it is the process's own."""
    environ = os.environ if environ is None else environ
    if stdin is None and argv is None:
        stdin = sys.stdin
    _print_what_cannot_be_encoded_as_question_marks()
    try:
        arguments = _parser().parse_args(argv)
    except SystemExit as exit_request:
        return exit_request.code if isinstance(exit_request.code, int) else EXIT_USAGE

    if getattr(arguments, "curator", False) and environ.get(CURATION_RUN_VARIABLE) != "1":
        command = " ".join(part for part in (arguments.command, getattr(arguments, "action", None)) if part)
        print(f"m2b: {command} runs only inside a curation run; start one with m2b curate --force", file=sys.stderr)
        return EXIT_USAGE
    machine = machine_paths(environ)
    if arguments.command == "hook":
        if environ.get(CURATION_RUN_VARIABLE) == "1":
            return EXIT_OK
        return _run_hook(arguments.name, machine, environ, stdin)
    try:
        handler: Handler = arguments.handler
        return handler(arguments, Context(machine, environ))
    except _HANDLED as error:
        print(f"m2b: {error}", file=sys.stderr)
        return next(code for error_type, code in _EXIT_CODES if isinstance(error, error_type))


def _print_what_cannot_be_encoded_as_question_marks() -> None:
    """Keeps a command from failing while it prints. What a command prints can name a file or quote a
    program whose bytes are no UTF-8, and such a byte is half a character in the text, which a
    terminal's stream refuses with an error."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")


def _run_hook(name: str, machine: MachinePaths, environ: Mapping[str, str], stdin: TextIO | None) -> int:
    """Runs a hook; it never fails a session, and it prints nothing when nothing is set up.

    Anything else that keeps it from looking is one line for the session to show.
    """
    try:
        config = load_machine_config(machine)
        hook = HOOKS.get(name)
        if hook is not None:
            hook(config, machine, environ, read_hook_input(stdin))
    except NotSetUpError:
        pass
    # A hook must never block a session start, whatever went wrong.
    except Exception as error:
        print(f"m2b: {error}")
    return EXIT_OK


class _Once(argparse.Action):
    """An option that may be given once; a second value is refused instead of silently winning."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} given twice")
        setattr(namespace, self.dest, values)


class _Version(argparse.Action):
    """Prints the version of the plugin this command belongs to; read only when asked for."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        print(f"{parser.prog} {launcher.core_version()}")
        parser.exit()


def _command(
    group: Any,
    name: str,
    handler: Handler,
    help_text: str,
    json_flag: bool = False,
    curator: bool = False,
    listed: bool = True,
) -> argparse.ArgumentParser:
    """``curator``: the command moves, renames or edits store files, which only the curation run may
    do (clients only add); ``listed``: it appears in ``--help``."""
    command: argparse.ArgumentParser = group.add_parser(name, **_help(help_text, listed))
    command.set_defaults(handler=handler, curator=curator)
    if json_flag:
        command.add_argument("--json", action="store_true")
    return command


class _GroupHelp:
    """The handler of a command that only groups actions: named without one, it prints its help."""

    def __init__(self, group: argparse.ArgumentParser) -> None:
        self._group = group

    def __call__(self, arguments: argparse.Namespace, context: Context) -> int:
        self._group.print_help()
        return EXIT_OK


def _group(commands: Any, name: str, help_text: str, listed: bool = True) -> Any:
    group: argparse.ArgumentParser = commands.add_parser(name, **_help(help_text, listed))
    group.set_defaults(handler=_GroupHelp(group), curator=False)
    return group.add_subparsers(dest="action")


def _help(help_text: str, listed: bool) -> dict[str, str]:
    """argparse lists a subcommand in ``--help`` only when it is given ``help``."""
    return {"help": help_text} if listed else {"description": help_text}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="m2b")
    parser.add_argument("--version", action=_Version, nargs=0, help="print the version of m2b and exit")
    commands = parser.add_subparsers(dest="command", required=True)

    config = _group(commands, "config", "the machine config")
    _command(config, "get", settings.config_get, "print the config or one key of it", json_flag=True).add_argument(
        "key", nargs="?", help="a dotted key such as store.path"
    )
    config_set = _command(config, "set", settings.config_set, "set one key; the config is validated first")
    config_set.add_argument("key")
    config_set.add_argument("value", help="JSON, or plain text for a string")

    every_setting = _command(
        commands, "settings", settings.settings_command, "every setting of this machine, the store and the owner", True
    )
    switch = _command(
        every_setting.add_subparsers(dest="action"),
        "set",
        settings.settings_set,
        "change a switch to one of its values",
    )
    switch.add_argument("key", help="a switch, as m2b settings names it, such as curation.paused")
    switch.add_argument("value", help="one of the switch's values, such as true")

    distillate_group = _group(commands, "distillate", "the distillate at session start, per project")
    for name, handler, help_text in (
        ("off", distillate_commands.distillate_off, "no distillate in sessions in this folder and below"),
        ("on", distillate_commands.distillate_on, "the distillate again in this folder"),
    ):
        _command(distillate_group, name, handler, help_text).add_argument(
            "folder", nargs="?", help="the project folder; the current folder without it"
        )
    _command(
        distillate_group,
        "topic",
        distillate_commands.distillate_topic,
        "the facts and current items of one topic, as the distillate holds them now",
        json_flag=True,
    ).add_argument("name", help="the topic's name, as its heading in the distillate has it")
    _command(
        distillate_group,
        "topics",
        distillate_commands.distillate_topics,
        "what every session starts with, and each topic with its counts",
        json_flag=True,
    )

    addons_group = _group(commands, "addons", "the add-ons of m2b on this machine")
    _command(addons_group, "list", addons_commands.addons_list, "each add-on and whether it is on", json_flag=True)
    for name, handler, help_text in (
        ("on", addons_commands.addons_on, "turn an add-on on; its setup skill does this once the add-on is set up"),
        ("off", addons_commands.addons_off, "turn an add-on off; its settings stay"),
    ):
        _command(addons_group, name, handler, help_text).add_argument("addon")

    profile = _group(commands, "profile", "the owner's profile")
    _command(profile, "get", settings.profile_get, "print the profile or one key of it", json_flag=True).add_argument(
        "key", nargs="?"
    )
    profile_set = _command(profile, "set", settings.profile_set, "set one key; other keys stay")
    profile_set.add_argument("key")
    profile_set.add_argument("value", help="JSON, or plain text for a string")
    _command(profile, "merge", settings.profile_merge, "merge a JSON object; spheres by id").add_argument(
        "patch", help="a JSON object, or - to read it from standard input"
    )

    capture = _command(commands, "capture", capture_commands.capture_command, "write a new note into the inbox", True)
    capture.add_argument("text", nargs="?", help="the text; - or nothing reads it from standard input")
    capture.add_argument(
        "--source", default=capture_commands.DEFAULT_SOURCE, help="claude from the skill, cli otherwise"
    )
    capture.add_argument("--quiet", action="store_true", help="keep it out of everything proactive")
    capture.add_argument("--follow-up", help="YYYY-MM-DD: also create a task due that day")
    capture.add_argument(
        "--project", action="store_true", help="make the working folder's project known, named by its git remote"
    )
    capture.add_argument("--about", help="the fact file of memory/ the text corrects, by its name (dana.md)")
    capture_file = _command(
        commands, "capture-file", capture_commands.capture_file_command, "copy a file into the inbox, with words"
    )
    capture_file.add_argument("path", help="the file's absolute path")
    capture_file.add_argument("words", nargs="?", help="what to keep with it; - reads them from standard input")
    capture_file.add_argument(
        "--source", default=capture_commands.DEFAULT_SOURCE, help="claude from a session, cli otherwise"
    )

    search = _command(commands, "search", search_commands.search_command, "full text over archive, memory, inbox", True)
    search.add_argument("terms", nargs="+", help="one phrase; with --any, one phrase per term")
    search.add_argument("--any", action="store_true", help="each term on its own; a line holding one of them is a hit")
    search.add_argument("--word", action="store_true", help="whole words only, not parts of words")

    source = _command(
        commands, "source", source_commands.source_command, "one fact file or note, read whole by its name", True
    )
    source.add_argument("name", help="the name a distillate line ends with, or a note's name; never a path")
    source.add_argument(
        "--viewer", action="store_true", help="with --json: whether `m2b store open` opens the file, and where it lies"
    )

    again = _command(commands, "rediscover", rediscover_commands.rediscover_command, "old notes back into view", True)
    again.add_argument("--count", type=int, default=3, help="at most this many notes; 3 without it")
    again.add_argument("--today", help="YYYY-MM-DD: the day that counts as today")
    again.add_argument("--month", help="YYYY-MM or YYYY-MM..YYYY-MM: notes from these months only")

    proposed = _command(
        commands, "proposals", proposals_commands.proposals_command, "what the sessions proposed, to keep or drop", True
    )
    # No answer named: the listing. The answers set no handler of their own, the command reads ``action``.
    answers = proposed.add_subparsers(dest="action")
    for answer, help_text in (
        ("keep", "file these proposals with the next curation run"),
        ("drop", "forget these proposals"),
    ):
        given = answers.add_parser(answer, help=help_text)
        given.add_argument("ids", nargs="*", metavar="id")
        given.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        given.set_defaults(all=False)
        given.set_defaults(every_project=False)
        if answer == "keep":
            given.add_argument("--all", action="store_true", help="every proposal that waits for an answer")
            given.add_argument(
                "--every-project", action="store_true", help="keep these lessons for one project for every project"
            )
    add = answers.add_parser(proposals_commands.ADD, help="hand in a proposal of a session, as JSON on standard input")
    add.add_argument("input", nargs="?", choices=("-",), default="-", help="-: read standard input")

    fix_group = _group(commands, "fix", "fixes kept for a file Claude reads, applied there by a session")
    fix_add = _command(
        fix_group, fix_commands.ADD, fix_commands.fix_command, "keep a fix, read as JSON from standard input"
    )
    fix_add.add_argument("input", nargs="?", choices=("-",), default="-", help="-: read standard input")
    _command(fix_group, fix_commands.LIST, fix_commands.fix_command, "the kept fixes and what became of them", True)
    _command(fix_group, fix_commands.SHOW, fix_commands.fix_command, "one fix, whole, by its name").add_argument("name")
    for name, help_text in (("done", "the fix is applied, as the owner confirmed"), ("drop", "give the fix up")):
        _command(fix_group, name, fix_commands.fix_command, help_text).add_argument("name")

    lesson_group = _group(commands, "lesson", "lessons the owner keeps for how Claude works")
    lesson_add = _command(
        lesson_group,
        lesson_commands.ADD,
        lesson_commands.lesson_command,
        "keep a lesson, read as JSON from standard input",
    )
    lesson_add.add_argument("input", nargs="?", choices=("-",), default="-", help="-: read standard input")
    lesson_drop = _command(
        lesson_group,
        lesson_commands.DROP,
        lesson_commands.lesson_drop_command,
        "drop a lesson that does not work: the next curation run removes it",
    )
    lesson_drop.add_argument("name", help="the lesson's file name, such as proof.md, as m2b status names it")
    lesson_rewrite = _command(
        lesson_group,
        lesson_commands.REWRITE,
        lesson_commands.lesson_rewrite_command,
        "let a lesson kept with replaces take this one's place, for two days",
    )
    lesson_rewrite.add_argument("name", help="the lesson's file name, such as proof.md, as m2b status names it")

    refresh_group = _group(commands, "refresh", "memory lines past their day or gone quiet")
    refresh_due = _command(refresh_group, "due", refresh_commands.refresh_due, "what is due, for the refresh", True)
    refresh_due.add_argument("--today", help="YYYY-MM-DD: the day that counts as today")

    todos = _command(commands, "todos", todos_commands.todos_command, "open tasks by due date, today's events", True)
    todos.add_argument("--today", help="YYYY-MM-DD: the day to count from; today without it")

    task_group = _group(commands, "tasks", "the owner's task list")
    tasks_list = _command(task_group, "list", tasks.tasks_list, "open tasks", json_flag=True)
    tasks_list.add_argument("--marker", choices=markers.KINDS, help="only curator tasks with this marker")
    tasks_list.add_argument("--include-completed", action="store_true")
    tasks_add = _command(task_group, "add", tasks.tasks_add, "add a task and print its id", json_flag=True)
    tasks_add.add_argument("title")
    tasks_add.add_argument("--notes", default="")
    tasks_add.add_argument("--due", help="YYYY-MM-DD or YYYY-MM-DD HH:MM, local time")
    tasks_add.add_argument("--candidate", action="store_true", help="a memory candidate; the title is its text")
    for name, handler, help_text in (
        ("complete", tasks.tasks_complete, "complete a task"),
        ("drop", tasks.tasks_drop, "mark a task dropped and complete it"),
        ("delete", tasks.tasks_delete, "delete a task"),
    ):
        _command(task_group, name, handler, help_text).add_argument("id")
    tasks_notes = _command(task_group, "notes", tasks.tasks_notes, "replace a task's notes")
    tasks_notes.add_argument("id")
    tasks_notes.add_argument("notes")
    tasks_rename = _command(task_group, "rename", tasks.tasks_rename, "give an open task a new title")
    tasks_rename.add_argument("id")
    tasks_rename.add_argument("title")
    tasks_due = _command(
        task_group, "due", tasks.tasks_due, "give an open task a new day and print the id it has then", json_flag=True
    )
    tasks_due.add_argument("id")
    tasks_due.add_argument("due", help="YYYY-MM-DD, YYYY-MM-DD HH:MM in local time, or none")

    cockpit = _group(commands, "cockpit", "the session in your Cockpit folder")
    cockpit_go = _command(
        cockpit,
        "go",
        cockpit_commands.cockpit_go_command,
        "go to the Cockpit through herdr, starting it",
        json_flag=True,
    )
    # A jump to a session is not counted, so what asked for it means nothing there.
    cockpit_target = cockpit_go.add_mutually_exclusive_group()
    cockpit_target.add_argument(
        "--via",
        choices=("tab", "command", "terminal"),
        default="terminal",
        help="what asked for the jump, for the counts m2b status shows",
    )
    cockpit_target.add_argument(
        "--session", help="go instead to this session that waits on you, by its id, in the pane it runs in"
    )

    # Named alone, `m2b radar` shows the radar rather than its help: what it is for.
    radar = commands.add_parser("radar", help="what you promised, what waits on you and what you wait on")
    radar.set_defaults(handler=radar_commands.radar_view, curator=False)
    radar.add_argument("--json", action="store_true")
    radar.add_argument("--topic", help="one topic of the distillate alone")
    radar.add_argument("--today", help="YYYY-MM-DD: the day to count from; today without it")
    radar.add_argument(
        "--day", action="store_true", help="with --json: the tasks due, the day's events and the follow-ups due"
    )
    radar.add_argument(
        "--opened", action="store_true", help="with --json --day: count the Cockpit tab opened, for m2b status"
    )
    radar_group = radar.add_subparsers(dest="action")
    radar_list = _command(radar_group, "list", radar_commands.radar_list, "the open entries", json_flag=True)
    radar_list.add_argument("--include-closed", action="store_true")
    radar_add = _command(radar_group, "add", radar_commands.radar_add, "add an entry and print its id", json_flag=True)
    radar_add.add_argument("--kind", required=True, choices=("promise", "ask", "wait"))
    radar_add.add_argument("--who", required=True, help="the other side: a person, a role or a session")
    radar_add.add_argument("--text", required=True, help="what it is about, one line")
    radar_add.add_argument("--quote", help="the words it stands on, as written")
    radar_add.add_argument("--source", help="where the words were read; needed without --capture")
    radar_add.add_argument(
        "--at", help="when they were written, with offset: 2026-11-28T14:02:00+01:00; needed without --capture"
    )
    radar_add.add_argument(
        "--capture", help="a capture of the inbox the words stand in, by its file name: its source and time"
    )
    radar_add.add_argument("--topic", help="a topic of the distillate, as its heading names it")
    radar_add.add_argument("--due", help="YYYY-MM-DD: the day a promise is due")
    radar_add.add_argument("--follow-up", help="YYYY-MM-DD: the day to look whether a wait came")
    radar_add.add_argument("--confirmed", action="store_true", help="your yes in place of a quote")
    radar_add.add_argument("--same-as", help="the id of the entry this quote is further evidence of")
    radar_add.add_argument("--new", action="store_true", help="a new entry beside an open one of the same day")
    radar_close = _command(radar_group, "close", radar_commands.radar_close, "close an entry with what became of it")
    radar_close.add_argument("id")
    radar_close.add_argument("--outcome", required=True, help="what became of it, one line")
    radar_close.add_argument("--evidence", help="the words that show it")
    radar_close.add_argument("--evidence-at", help="when they were written, with offset")
    _command(radar_group, "reopen", radar_commands.radar_reopen, "undo the close of an entry").add_argument("id")
    radar_edit = _command(radar_group, "edit", radar_commands.radar_edit, "change an entry's text, who, topic or day")
    radar_edit.add_argument("id")
    radar_edit.add_argument("--text")
    radar_edit.add_argument("--who")
    radar_edit.add_argument("--topic", help="a topic of the distillate, or none")
    radar_edit.add_argument("--due", help="YYYY-MM-DD or none")
    radar_edit.add_argument("--follow-up", help="YYYY-MM-DD or none")
    radar_due = _command(
        radar_group, "due", radar_commands.radar_due, "the waits to hold against their source", json_flag=True
    )
    radar_due.add_argument("--today", help="YYYY-MM-DD: the day to count from; today without it")
    _command(
        radar_group,
        "sources",
        radar_commands.radar_sources,
        "the sources the list names and how far each was read",
        json_flag=True,
    )
    radar_sweep = _command(
        radar_group,
        "sweep",
        radar_commands.radar_sweep,
        "what a sweep starts from, as JSON: the time, the sources with how far each was read, the waits to hold",
    )
    radar_sweep.add_argument(
        "--run", action="store_true", help="start one fenced sweep run in the foreground and say how it ended"
    )
    radar_sweep.add_argument(
        "--chain", action="store_true", help="fenced runs one after another until every source is read, at most 6"
    )
    radar_sweep.add_argument(
        "--detach", action="store_true", help="start the chain in the background, or name the one that runs"
    )
    radar_from = _command(
        radar_group, "from-session", radar_commands.radar_from_session, "add or close an entry for a session's tool"
    )
    radar_from.add_argument("input", choices=("-",), help="- : one JSON object on standard input")
    radar_pending = _command(
        radar_group,
        "pending",
        radar_commands.radar_pending,
        "what a sweep found and could not file, waiting for your yes; keep or drop one",
        json_flag=True,
    )
    radar_pending.add_argument("answer", nargs="?", choices=("keep", "drop"), help="keep files it, drop removes it")
    radar_pending.add_argument("id", nargs="?", help="the item's id as m2b radar pending gives it")
    radar_held = _command(
        radar_group, "held", radar_commands.radar_held, "note that an open wait was held against its source"
    )
    radar_held.add_argument("id")
    radar_held.add_argument("--at", help="when it was held, with offset; now without it")
    radar_checked = _command(radar_group, "checked", radar_commands.radar_checked, "move a source's cursor forward")
    radar_checked.add_argument("source", nargs="+", help="one or more sources' names as `m2b radar sources` gives them")
    radar_checked.add_argument("--until", help="the time up to which the source was read, with offset, or now")
    radar_checked.add_argument(
        "--outgoing-until", help="the time up to which your own messages in it were read, with offset, or now"
    )
    radar_checked.add_argument(
        "--more", type=int, default=0, help="how many items this reading left for the next one (0: read to its time)"
    )
    radar_checked.add_argument("--failed", help="why the source could not be read; its times stay")
    radar_checked.add_argument(
        "--gap", nargs=2, metavar=("FROM", "UNTIL"), help="a window the reading could not read, with offsets"
    )
    radar_checked.add_argument("--reason", help="with --gap: why the window could not be read")
    radar_checked.add_argument(
        "--gap-done", nargs=2, metavar=("FROM", "UNTIL"), help="that window was read again, or you dismiss it"
    )
    radar_checked.add_argument("--show", action="store_true", help="then show the radar, as m2b radar does")

    calendar = _group(commands, "calendar", "calendar access")
    _command(calendar, "list", calendar_commands.calendar_list, "the calendars", json_flag=True).add_argument(
        "--writable", action="store_true", help="only the calendars an event can be added to"
    )
    events = _command(calendar, "events", calendar_commands.calendar_events, "events of some days", json_flag=True)
    events.add_argument("--from", dest="first", help="first day, YYYY-MM-DD; today without it")
    events.add_argument("--to", dest="last", help="last day, included; the first day without it")
    add = _command(
        calendar, "add", calendar_commands.calendar_add, "create an event in a named calendar", json_flag=True
    )
    add.add_argument("--calendar", required=True, action=_Once, help="name, account/name or name (account)")
    add.add_argument("--title", required=True, action=_Once)
    add.add_argument("--start", required=True, action=_Once, help="YYYY-MM-DD HH:MM, or YYYY-MM-DD with --all-day")
    add.add_argument("--end", action=_Once, help="an hour after the start without it; with --all-day the last day")
    add.add_argument("--all-day", action="store_true")

    store_group = _group(commands, "store", "the store's files")
    _command(store_group, "check-local", store.store_check_local, "list evicted files", json_flag=True).add_argument(
        "paths", nargs="+"
    )
    fetch = _command(store_group, "fetch", store.store_fetch, "download evicted files")
    fetch.add_argument("paths", nargs="+")
    fetch.add_argument("--timeout", type=float, default=store.DEFAULT_FETCH_TIMEOUT_SECONDS)
    opener = _command(store_group, "open", store.store_open, "open a PDF or a picture of the archive in its viewer")
    opener.add_argument("name", help="the file's name, as a note or an evidence link names it; never a path")
    editor = _command(
        store_group,
        "edit",
        store.store_edit,
        "edit a copy of a fact file, then keep it for the next curation run",
        True,
    )
    editor.add_argument("name", help="the fact file's name, as a distillate line ends with it; never a path")
    choice = editor.add_mutually_exclusive_group()
    choice.add_argument("--keep", action="store_true", help="hand the copy to the inbox and remove it")
    choice.add_argument("--discard", action="store_true", help="remove the copy and keep nothing")

    ingest_group = _group(commands, "ingest", "the curator's steps on inbox captures", listed=False)
    _command(
        ingest_group, "normalize", ingest_commands.ingest_normalize, "schema names, bundles, copies", True, curator=True
    )
    _command(ingest_group, "list", ingest_commands.ingest_list, "the captures waiting, for the model", True)
    ingest_task = _command(
        ingest_group, "task", ingest_commands.ingest_task, "a task for a capture", True, curator=True
    )
    ingest_task.add_argument("file", help="the capture's file name in the inbox")
    ingest_task.add_argument("--key", help="one word that keeps this task apart from the capture's others")
    ingest_task.add_argument("--title", help="the task's title")
    ingest_task.add_argument("--due", help="YYYY-MM-DD or YYYY-MM-DD HH:MM, local time")
    ingest_task.add_argument("--follow-up", action="store_true", help="the task the capture's follow_up asks for")
    ingest_ref = _command(ingest_group, "ref", ingest_commands.ingest_ref, "add a ref to a capture", curator=True)
    ingest_ref.add_argument("file")
    ingest_ref.add_argument("ref", help="an archive file name or a URL")
    ingest_note = _command(
        ingest_group, "note", ingest_commands.ingest_note, "add a line to the curation trailer", curator=True
    )
    ingest_note.add_argument("file")
    ingest_note.add_argument("text", help="the note, or - to read it from standard input")
    ingest_outline = _command(
        ingest_group, "outline", ingest_commands.ingest_outline, "add a document's outline to its note", curator=True
    )
    ingest_outline.add_argument("file", help="the note of the document in the inbox")
    ingest_outline.add_argument(
        "lines", nargs="+", help="p. 3: …, pp. 6-9: …, outline: pages 1-60 of 75; - reads them from standard input"
    )
    _command(
        ingest_group,
        "topics",
        ingest_commands.ingest_topics,
        "name the distillate's topic headings out of form",
        curator=True,
    )
    _command(
        ingest_group,
        "facts-filed",
        ingest_commands.ingest_facts_filed,
        "mark the capture's facts as filed",
        curator=True,
    ).add_argument("file")
    _command(
        ingest_group, "finish", ingest_commands.ingest_finish, "move a capture into the archive", True, curator=True
    ).add_argument("file")

    curate_parser = commands.add_parser("curate", help="the curation run")
    curate_parser.set_defaults(handler=curate_commands.curate_run)
    curate_parser.add_argument("--force", action="store_true", help="run even when no run is due")
    curate_parser.add_argument("--detach", action="store_true", help="start the run in the background")
    curate_parser.add_argument("--json", action="store_true", help="with --detach: answer the start as JSON")
    curate_parser.add_argument(
        "--today", help="YYYY-MM-DD: run as on that day, for a test that lets days pass; not with --detach"
    )
    curate_parser.add_argument(
        "--after-answers",
        action="store_true",
        help="with --detach: start the run only when every proposal is answered and one is kept",
    )
    curate_parser.add_argument(
        "--refresh-all",
        action="store_true",
        help="run now and also date the memory lines written without until or since, once",
    )
    curate_parser.add_argument(
        "--sort-facts",
        action="store_true",
        help="run now and also sort the facts of a distillate written before topics into topics, once",
    )
    curate = curate_parser.add_subparsers(dest="action")
    _command(curate, "take-over", curate_commands.curate_take_over, "make this machine the curating machine")
    curate_model = _command(curate, "model", curate_commands.curate_model, "run one model step, fenced")
    curate_model.add_argument("--skill", required=True, action=_Once, help="plugin:skill, such as m2b:ingest")
    curate_model.add_argument(
        "--allow", required=True, action="append", help="a tool rule; <store> starts a path in the store; repeatable"
    )
    curate_report = _command(curate, "report", curate_commands.curate_report, "hand a finding to the run")
    curate_report.add_argument("--step", required=True, action=_Once, help="the step's name, such as lint")
    curate_report.add_argument("--kind", required=True, action=_Once, help="action: the owner must act; info")
    curate_report.add_argument(
        "--text", required=True, action=_Once, help="the finding, or - to read it from standard input"
    )

    _command(
        commands,
        "harvest",
        candidate_commands.harvest_command,
        "ticked candidates and kept proposals into the inbox",
        True,
        curator=True,
        listed=False,
    )
    _command(
        commands,
        "journal",
        candidate_commands.journal_command,
        "completed tasks into the month's journal",
        True,
        curator=True,
        listed=False,
    )

    lint_group = _group(commands, "lint", "findings about the store, and the safe fixes")
    lint_scan = _command(lint_group, "scan", lint_commands.lint_scan, "findings: action or info", json_flag=True)
    lint_scan.add_argument("--report", action="store_true", help="hand every finding to the curation run")
    _command(
        lint_group,
        "fix",
        lint_commands.lint_fix,
        "remove identical conflict copies, old temp files",
        True,
        curator=True,
    )

    setup_group = _group(commands, "setup", "set this machine up, for a new store or one that exists")
    inspect = _command(setup_group, "inspect", setup_commands.setup_inspect, "what the store holds", json_flag=True)
    inspect.add_argument("--store-backend", choices=setup_commands.STORE_BACKENDS)
    inspect.add_argument("--store-path", help="the store folder; the configured store without it")
    _command(setup_group, "apply", setup_commands.setup_apply, "write the answers", json_flag=True).add_argument(
        "--answers", required=True, action=_Once, help="a JSON object, or - to read it from standard input"
    )
    _command(commands, "doctor", doctor_command.doctor, "check every backend", json_flag=True)
    _command(commands, "status", status_commands.status_command, "inbox, curation run, backends", json_flag=True)
    band_command = _command(
        commands, "band", band_commands.band_command, "what the band above the prompt shows, as JSON", json_flag=True
    )
    band_command.add_argument("--tasks-only", action="store_true", help="only the curator tasks, nothing else")
    band_command.add_argument(
        "--session", metavar="ID", action=_Once, help="also what m2b gave the session with this id"
    )
    band_command.add_argument(
        "--session-only", action="store_true", help="only what m2b gave the session --session names"
    )

    launcher = _group(commands, "launcher", "the launcher in ~/.local/bin")
    _command(launcher, "install", launcher_commands.launcher_install, "write or refresh the launcher")
    _command(launcher, "resolve", launcher_commands.launcher_resolve, "print a plugin's install path").add_argument(
        "plugin"
    )

    hook = commands.add_parser("hook", description="run a session hook; always exits 0")
    hook.add_argument("name")
    commands.metavar = "{" + ",".join(_listed(commands)) + "}"
    return parser


def command_paths() -> list[str]:
    """Every command ``--help`` lists, as its words after ``m2b``: ``capture``, ``tasks list``.

    A command that only groups actions is named by its actions alone; one that also runs without
    an action (``curate``, ``proposals``) is named both ways. The page of commands is held to this.
    """
    paths: list[str] = []
    commands = _actions_of(_parser())
    for name in _listed(commands):
        command: argparse.ArgumentParser = commands.choices[name]
        if not isinstance(command.get_default("handler"), _GroupHelp):
            paths.append(name)
        actions = _actions_of(command)
        if actions is not None:
            paths.extend(f"{name} {action}" for action in _listed(actions))
    return paths


def _actions_of(parser: argparse.ArgumentParser) -> Any:
    return next((action for action in parser._actions if isinstance(action, argparse._SubParsersAction)), None)


def _listed(subcommands: Any) -> list[str]:
    """The subcommands given ``help``, which are the ones ``--help`` shows."""
    return [action.dest for action in subcommands._choices_actions]


if __name__ == "__main__":
    sys.exit(main())
